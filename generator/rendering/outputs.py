"""What a render writes besides the two bitmaps: place names, area, line and opening GeoJSON, the
zombie spawn map and the preview picture."""
from __future__ import annotations

from PIL import Image

from .. import pz_colors as C
from ..osm import OSMFeature
from .geometry import _is_polygon
from .landcover import AREA_CATEGORIES
from .noise import block_ids, global_origin, hash01
from .projection import Projector
from .widths import _way_width_m


def _places(feats: list[OSMFeature], proj: Projector) -> list[dict]:
    """Named places with an official population, and where they sit."""
    out = []
    for f in feats:
        raw = str(f.tags.get("population", "")).replace(",", "").replace(" ", "")
        try:
            population = int(float(raw.split(";")[0]))
        except (ValueError, OverflowError):      # OverflowError: "inf", "1e999"
            continue
        la, lo = f.geometry[0]
        x, y = proj.to_px(la, lo)
        out.append({"name": f.tags.get("name", ""), "place": f.tags.get("place"),
                    "population": population, "tile_x": round(x), "tile_y": round(y),
                    "inside": 0 <= x < proj.width and 0 <= y < proj.height})
    return out


AREA_TAGS = {"landuse", "amenity", "leisure", "name", "religion"}


def _areas_geojson(buckets: dict[str, list[OSMFeature]]) -> dict:
    """Land-use polygons, with the category each was painted as."""
    features = []
    for cat in sorted(AREA_CATEGORIES):         # the same file every run
        for f in buckets.get(cat, []):
            if not _is_polygon(f):
                continue
            if f.kind == "way":
                rings = [[[lon, lat] for lat, lon in f.geometry]]
            else:
                rings = [[[lon, lat] for lat, lon in ring]
                         for role, ring in f.role_geoms if role != "inner"]
            polys = [[r] for r in rings if len(r) >= 3]
            if not polys:
                continue
            features.append({
                "type": "Feature",
                "properties": {"category": cat,
                               **{k: v for k, v in f.tags.items() if k in AREA_TAGS}},
                "geometry": {"type": "MultiPolygon", "coordinates": polys},
            })
    return {"type": "FeatureCollection", "features": features}


LINE_TAGS = {"barrier", "fence_type", "material", "height", "est_height", "wall"}


def _lines_geojson(feats: list[OSMFeature], proj: Projector | None = None, clip=None) -> dict:
    """Fence and wall lines for knoxbuild to turn into fence tiles."""
    from shapely.geometry import LineString

    features = []
    for f in feats:
        if f.kind != "way" or len(f.geometry) < 2:
            continue
        runs = [f.geometry]
        if clip is not None:
            line = LineString([proj.to_px(lat, lon) for lat, lon in f.geometry])
            if not clip.covers(line):
                trimmed = line.intersection(clip)
                runs = [[proj.to_latlon(x, y) for x, y in part.coords]
                        for part in getattr(trimmed, "geoms", [trimmed])
                        if part.geom_type == "LineString" and not part.is_empty]
        for run in runs:
            features.append({
                "type": "Feature",
                "properties": {k: v for k, v in f.tags.items() if k in LINE_TAGS},
                "geometry": {"type": "LineString",
                             "coordinates": [[lon, lat] for lat, lon in run]},
            })
    return {"type": "FeatureCollection", "features": features}


# Ways people walk through a fence on: the path to the playing field, the
# track to the yard. A fence drawn across one is drawn with a gap.
OPENING_PATHS = {"paved_path", "dirt_path", "pedestrian"}
OPENING_ROADS = {"road_major", "road_medium", "road_minor", "road_service"}


def _openings_geojson(gates: list[OSMFeature], buckets: dict) -> dict:
    """Where a fence should have a way through it: gates, and the paths that
    cross one. The crossing itself is worked out where the fence is built
    (knoxbuild/fences.py), which is the only place that knows where the line
    ended up on the grid."""
    features = []
    for f in gates:
        if not f.geometry:
            continue
        lat, lon = f.geometry[0]
        features.append({
            "type": "Feature",
            "properties": {"opening": "gate", "barrier": f.tags.get("barrier") or "gate",
                           **{key: f.tags[key] for key in ("access", "foot", "locked") if key in f.tags}},
            "geometry": {"type": "Point", "coordinates": [lon, lat]},
        })
    for cat in sorted(OPENING_PATHS | OPENING_ROADS):
        for f in buckets.get(cat, ()):
            if f.kind != "way" or len(f.geometry) < 2 or _is_polygon(f):
                continue
            props = {"opening": "path", "category": cat,
                     **{key: f.tags[key] for key in ("access", "foot") if key in f.tags}}
            if cat in OPENING_ROADS:
                if any(f.tags.get(tag) not in (None, "", "no") for tag in ("bridge", "tunnel")):
                    continue
                props = {"opening": "road", "category": cat, "width_m": _way_width_m(f, cat)}
            features.append({
                "type": "Feature",
                "properties": props,
                "geometry": {"type": "LineString",
                             "coordinates": [[lon, lat] for lat, lon in f.geometry]},
            })
    return {"type": "FeatureCollection", "road_geometry": True, "features": features}


def _build_spawn_map(landscape: Image.Image, w: int, h: int,
                     max_density: int) -> Image.Image:
    """Grayscale spawn map. Dense in built-up areas, zero over water.

    The red channel is read as a raw zombie density, and Build 42 reads it on a
    much smaller scale than you would guess from a 0-255 byte. Sampling the
    vanilla Knox County spawn map: values run 1..10 and 97% of the map is 0.
    Writing 96 here - a quarter of the byte range - buries the map in thousands
    of zombies. Everything below is expressed as a fraction of `max_density`,
    which now defaults to vanilla's ceiling of 10.
    """
    scaled = landscape.resize((w, h), Image.Resampling.BILINEAR)
    out = Image.new("RGB", (w, h), (0, 0, 0))
    sp = scaled.load()
    op = out.load()
    # Two rolls a pixel, hashes of the pixel's global position: a chunk's
    # spawn map is then the same pixels the whole map's would be. The chunk's
    # window starts on a spawn-map pixel (render_chunked sees to that).
    ox, oy = global_origin()
    ids = block_ids(oy // C.SPAWN_MAP_SCALE, h, ox // C.SPAWN_MAP_SCALE, w)
    chance_roll = hash01(ids, 0xABBA)
    level_roll = hash01(ids, 0xABBB)

    def band(x: int, y: int, chance: float, lo: float, hi: float) -> int:
        """Density between two fractions of the ceiling, `chance` of the time.

        Sparsity matters as much as the ceiling. Vanilla leaves 97% of the map
        at zero and averages about 0.06 per pixel; filling every pixel with a
        mid value - even a small one - still produces a wall of zombies. Town
        maps are denser than county-wide wilderness, but the shape should be
        the same: crowds on the streets, almost nothing in the fields.
        """
        if chance_roll[y, x] > chance:
            return 0
        return int(round(max_density * lo + level_roll[y, x] * max_density * (hi - lo)))

    for y in range(h):
        for x in range(w):
            r, g, b = sp[x, y]
            if r == C.WATER[0] and g == C.WATER[1] and b == C.WATER[2]:
                v = 0
            elif (75 <= r <= 175 and abs(r - g) < 30 and abs(g - b) < 30)                     or (r, g, b) == C.PAVING:
                # Asphalt, pavement and paved squares: where crowds belong.
                # The low end has to reach 75 now that the widest roads are
                # painted street4 at 80,80,80 - a range starting at 95 left
                # every main road through town as quiet as a field.
                v = band(x, y, 0.40, 0.4, 1.0)
            elif r > g and r > 90 and g < 110:
                # Dirt tracks, yards, building footprints.
                v = band(x, y, 0.15, 0.2, 0.5)
            elif g > r and g > 80:
                # Open grass: the odd wanderer, nothing more.
                v = band(x, y, 0.03, 0.1, 0.2)
            else:
                v = band(x, y, 0.08, 0.1, 0.3)
            op[x, y] = (v, v, v)
    return out


def _build_preview(landscape: Image.Image, vegetation: Image.Image) -> Image.Image:
    """Human-friendly PNG: landscape with trees painted dark green."""
    import numpy as np

    arr = np.array(landscape, dtype=np.uint8, copy=True)
    veg = np.asarray(vegetation, dtype=np.uint8)
    h, w = arr.shape[:2]
    key = ((veg[:, :, 0].astype(np.uint32) << 16)
           | (veg[:, :, 1].astype(np.uint32) << 8)
           | veg[:, :, 2])

    def code(c):
        return (c[0] << 16) | (c[1] << 8) | c[2]

    other_trees = [code(c) for c in (C.TREES_DARK_GRASS, C.SPARSE_TREES,
                                     C.BUSHES_TREES_DARK_GRASS, C.TREE_SMALL)]
    arr[np.isin(key, other_trees)] = (65, 95, 45)
    arr[key == code(C.TREES)] = (40, 75, 35)
    # Fields, rocks and scrub, so a field reads as a field and a marsh as a
    # marsh rather than as the bare ground under them.
    for c, rgb in ((C.CORN_1, (200, 170, 60)), (C.CORN_2, (185, 150, 55)),
                   (C.ROCKS, (150, 150, 145)), (C.BOULDERS, (115, 115, 110)),
                   (C.BUSHES, (80, 110, 50)), (C.DENSE_BUSHES_GRASS, (70, 100, 60))):
        arr[key == code(c)] = rgb
    # A big tree covers more ground than its one tile, so the preview gives it
    # the square it keeps clear - otherwise a wood of them reads as a clearing.
    for c, side in C.BIG_TREE_ROOM.items():
        ys, xs = np.nonzero(key == code(c))
        if len(xs) == 0:
            continue
        reach = side // 2 if side % 2 else 0
        for y, x in zip(ys.tolist(), xs.tolist()):
            arr[max(0, y - reach):min(h, y - reach + side),
                max(0, x - reach):min(w, x - reach + side)] = (25, 60, 25)
    return Image.fromarray(arr, "RGB")
