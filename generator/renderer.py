"""Rasterize OSM features into Project Zomboid bitmaps.

Output contract (per the Mapping Guide):
  <name>.bmp              — landscape (11 palette colors)
  <name>_veg.bmp          — vegetation (must be same size as landscape)
    <name>_road_hierarchy.bmp — grayscale OSM road class across right-of-way
  <name>_ZombieSpawnMap.bmp — grayscale, 1/10th resolution

Dimensions are snapped up to the next multiple of 300 (PZ cell size). The
requested real-world bbox is expanded symmetrically to fit that grid so the
meters-per-tile scale stays consistent.
"""
from __future__ import annotations

from collections import Counter
import logging
import math
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Iterable

import numpy as np
from PIL import Image, ImageDraw

import knoxfiles
import knoxlog
import knoxstop

from . import pz_colors as C
from . import structures
from .osm import (FENCE_BARRIERS, GATE_BARRIERS, OSMFeature,  # noqa: F401
                  ROAD_HIERARCHY_BY_CODE, ROAD_HIERARCHY_CODES, classify,
                  rail_is_disused, road_hierarchy)

# Everything that moved out is still importable from here: the tests, the
# tools and knoxbuild reach into this module by name.
from .rendering.buildings import (ADDRESS_APART_M, ADDRESS_AVOIDS_ROADS,
                                  ADDRESS_CLEAR_M, ADDRESS_HOUSE_M,
                                  ADDRESS_PUSH_M, ADDRESS_SETBACK_M,
                                  BUILDING_TAGS, MAX_ADDRESS_HOUSES,
                                  _buildings_geojson, _houses_from_addresses,
                                  _off_the_road)  # noqa: F401
from .rendering.infill import _back_sheds, _drop_on_roads, _ground, _infill_frontage, _report_lines
from .rendering.furniture import (CRACK_SHARE, DRAIN_EVERY,
                                  EDGE_LINE_MIN_WIDTH, GRIME_SHARE,
                                  HYDRANT_EVERY, LAMP_EVERY, LITTER_SHARE,
                                  ROAD_FURNITURE_INTERVALS, SPEED_BY_WIDTH,
                                  SPEED_SIGN_EVERY, _mod_tiles_ready,
                                  _paint_street_furniture, kerb_mailboxes)  # noqa: F401
from .rendering.geometry import (_draw_line, _draw_roads, _draw_polygon, _feature_coords_px,
                                 _paint_roads, _road_surfaces,
                                 _is_polygon, _paint_multipolygon,
                                 _pixel_width)  # noqa: F401
from .rendering.gridangle import (ALIGN_MIN_STRENGTH, DISTRICT_CELL_M,
                                  DISTRICT_CLUSTER_DEG, DISTRICT_MIN_ROAD_M,
                                  GRID_ROADS, _grid_delta, dominant_road_angle)  # noqa: F401
from .rendering.landcover import (AREA_CATEGORIES, DENSE_COVERAGE,
                                  DISUSED_RAIL_FILL, GREEN_CATEGORIES,
                                  LANDSCAPE_FILL, LANDSCAPE_ORDER,
                                  VEG_CATEGORIES, WATERWAY_WIDTH_M, built_sites,
                                  paint_markers,
                                  grid_for_map, refine_owned, resized_grid,
                                  settle_markers)  # noqa: F401
from .rendering.fields import paint_fields, paint_pools, paint_rocks
from .rendering.homesteads import clear_homesteads, keep_yards_clear
from .rendering.landcover_veg import plant_landcover
from .rendering.outputs import (AREA_TAGS, LINE_TAGS, OPENING_PATHS,
                                _areas_geojson, _build_preview,
                                _build_spawn_map, _lines_geojson,
                                _openings_geojson, _places)  # noqa: F401
from .rendering.projection import (Projector, _ceil_to, _inside, cover_bbox,
                                   shape_px)  # noqa: F401
from .rendering.roads import (_paint_road_details, _pave_dense_ground,
                              _real_kerbs, _road_hierarchy_image,
                              _smooth_road_edges, _weather_roads,
                              paint_rails)  # noqa: F401
from .rendering.sea import sea_polygons  # noqa: F401
from .rendering.shape import THROUGH_ROADS, _clip_to_shape  # noqa: F401
from .rendering.vegetation import (BOX_STRIP_ROWS, GARDEN_CLEAR_OF_HOUSE,
                                   GARDEN_CLEAR_OF_PAVING, GARDEN_REACH_TILES,
                                   GARDEN_TREE_CHANCE, GARDEN_TREE_EVERY,
                                   GRASS_COLOURS, LONG_GRASS_SHARE,
                                   PARK_EDGE_M, SHORT_GRASS_SHARE, SHRUB_CHANCE,
                                   WILD_BUSH_SHARE, WILD_CLEAR_OF_PAVING,
                                   WILD_CLUMP_M, WILD_GROUND, WILD_TREE_CHANCE,
                                   WILD_TREE_EVERY_M, _box_any,
                                   _clear_building_vegetation,
                                   _clear_road_vegetation, _paint_gardens,
                                   _paint_groves, _paint_parks,
                                   _paint_plaza_planters, _paint_vegetation,
                                   _paint_vegetation_extras, _paint_wild_growth,
                                   _paint_woodland, _plant_big_trees,
                                   tree_rules_ready)  # noqa: F401
from .rendering.widths import (ROAD_WIDTHS_BY_HIERARCHY_M, ROAD_WIDTHS_M,
                               RUNWAY_SHOULDER_M,
                               SIDEWALK_BY_HIERARCHY_M, SIDEWALK_M,
                               VERGE_BY_HIERARCHY_M, VERGE_M, _road_markings,
                               road_width_tiles,
                               _sidewalk_width_m, _verge_width_m, _way_width_m)  # noqa: F401


# --- main entry point ------------------------------------------------------

@dataclass
class RenderResult:
    landscape_path: str
    vegetation_path: str
    spawn_map_path: str
    preview_path: str
    buildings_geojson_path: str
    meta_path: str
    width: int
    height: int
    cells_x: int
    cells_y: int


_log = logging.getLogger("knoxmap.renderer")


# The Road layout setting (straight_roads) past Knox County's straight runs (1):
# routed on vanilla's lattice (roadgraph/modes.py).
ROAD_LAYOUTS = {2: "graph", 3: "cost"}


# Ground tint multipliers per NOAA climate class: a gentle shift, never a
# repaint. Project Zomboid's art is Kentucky-themed, so this only leans it.
CLIMATE_TINT = {
    "arid": (1.10, 1.02, 0.80),
    "cold continental": (0.95, 1.00, 1.06),
    "humid": (0.95, 1.04, 0.95),
    "temperate": (1.0, 1.0, 1.0),
}
_WINTER_GROUND = (210, 214, 218)


def _paint_climate(landscape: Image.Image, climate: dict,
                   winter_look: str = "auto") -> None:
    """Tint the ground for its real climate: dry, cold, lush or default."""
    import numpy as np

    climate = climate or {}
    klass = str(climate.get("class") or "").strip().lower()
    mult = CLIMATE_TINT.get(klass)
    cold = klass == "cold continental" or float(climate.get("jan_c") or 0) < -3
    winter = winter_look == "on" or (winter_look == "auto" and cold)
    if mult is None and not winter:
        return
    arr = np.asarray(landscape, dtype="float32")
    if mult:
        arr = arr * np.array(mult, dtype="float32")
    if winter:
        arr = arr * 0.80 + np.array(_WINTER_GROUND, dtype="float32") * 0.20
    landscape.paste(Image.fromarray(np.clip(arr, 0, 255).astype("uint8"), "RGB"),
                    (0, 0))


MIN_RELIEF_M = 30.0
SNOW_RELIEF_M = 400.0


def _paint_relief(landscape: Image.Image, metres, span=None,
                  strength: float = 0.30) -> None:
    """Compressed relief: a hillshade and rock/snow bands, no z channel.

    The metres grid is one sample per tile (or a coarse DEM window); it is
    stretched to the ground image. Flat areas are left alone, so a map with
    no relief looks exactly as before.
    """
    import numpy as np

    m = np.asarray(metres, dtype="float32")
    if m.ndim != 2 or m.size == 0:
        return
    if (m.shape[1], m.shape[0]) != landscape.size:
        m = np.asarray(Image.fromarray(m).resize(landscape.size, Image.BILINEAR))
    if not np.isfinite(m).any():
        return
    lo, hi = span if span else (float(np.nanmin(m)), float(np.nanmax(m)))
    relief = float(hi) - float(lo)
    if relief < MIN_RELIEF_M:
        return
    m = np.nan_to_num(m, nan=float(np.nanmin(m)))
    # Hillshade from the north-west, so slopes read the way paper maps do.
    gy, gx = np.gradient(m)
    shade = -(gx + gy)
    scale = float(np.percentile(np.abs(shade), 95)) or 1.0
    shade = np.clip(shade / scale, -1.0, 1.0) * strength
    arr = np.asarray(landscape, dtype="float32") * (1.0 + shade[..., None])
    rock = m >= np.percentile(m, 75)
    arr[rock] = arr[rock] * 0.85 + np.array([120, 110, 96], "float32") * 0.15
    if relief >= SNOW_RELIEF_M:
        snow = m >= np.percentile(m, 92)
        arr[snow] = arr[snow] * 0.55 + np.array([238, 240, 244], "float32") * 0.45
    landscape.paste(Image.fromarray(np.clip(arr, 0, 255).astype("uint8"), "RGB"),
                    (0, 0))


def _paint_climate_ground(landscape: Image.Image, climate: dict,
                          winter_look: str = "auto") -> None:
    """Shift grass palette colours for climate while keeping exact Rules.txt RGBs."""
    import numpy as np

    climate = climate or {}
    klass = str(climate.get("class") or "").strip().lower()
    cold = klass == "cold continental" or float(climate.get("jan_c") or 0) < -3
    winter = winter_look == "on" or (winter_look == "auto" and cold)
    if klass not in ("arid", "humid") and not winter:
        return
    arr = np.array(landscape, dtype="uint8", copy=True)
    dark = ((arr[:, :, 0] == C.DARK_GRASS[0])
            & (arr[:, :, 1] == C.DARK_GRASS[1])
            & (arr[:, :, 2] == C.DARK_GRASS[2]))
    med = ((arr[:, :, 0] == C.MEDIUM_GRASS[0])
           & (arr[:, :, 1] == C.MEDIUM_GRASS[1])
           & (arr[:, :, 2] == C.MEDIUM_GRASS[2]))
    light = ((arr[:, :, 0] == C.LIGHT_GRASS[0])
             & (arr[:, :, 1] == C.LIGHT_GRASS[1])
             & (arr[:, :, 2] == C.LIGHT_GRASS[2]))
    if klass == "arid":
        arr[dark] = C.MEDIUM_GRASS
        arr[med] = C.LIGHT_GRASS
        arr[light] = C.DIRT_GRASS
    elif klass == "humid":
        arr[light] = C.MEDIUM_GRASS
    if winter:
        arr[dark & ~med] = C.MEDIUM_GRASS
    landscape.paste(Image.fromarray(arr, "RGB"), (0, 0))


def _paint_relief_ground(landscape: Image.Image, metres, span=None) -> None:
    """Map relief bands to valid Rules.txt ground colours under OSM.

    `metres` covers the whole map, and `landscape` may be only a chunk of it
    (noise.global_tile_offset says which): the part of the grid under the
    chunk is the part read, and the band cuts are percentiles of the whole
    grid, so every chunk bands the ground as the whole map would.
    """
    import numpy as np

    from .rendering.noise import global_origin, map_extent

    src = np.asarray(metres, dtype="float32")
    if src.ndim != 2 or src.size == 0:
        return
    if not np.isfinite(src).any():
        return
    lo, hi = span if span else (float(np.nanmin(src)), float(np.nanmax(src)))
    relief = float(hi) - float(lo)
    if relief < MIN_RELIEF_M:
        return
    src = np.nan_to_num(src, nan=float(np.nanmin(src)))
    w, h = landscape.size
    ox, oy = global_origin()
    whole_w, whole_h = map_extent((w, h))
    grid_h, grid_w = src.shape
    box = (ox / whole_w * grid_w, oy / whole_h * grid_h,
           (ox + w) / whole_w * grid_w, (oy + h) / whole_h * grid_h)
    if (grid_w, grid_h) == (w, h) and box == (0, 0, grid_w, grid_h):
        m = src
    else:
        m = np.asarray(Image.fromarray(src).resize((w, h), Image.BILINEAR, box=box))
    p65, p88, p95 = np.percentile(src, (65, 88, 95))
    arr = np.array(landscape, dtype="uint8", copy=True)
    upper = m >= p65
    rock = m >= p88
    arr[upper] = C.MEDIUM_GRASS
    arr[rock] = C.GRAVEL_DIRT
    if relief >= SNOW_RELIEF_M:
        arr[m >= p95] = C.LIGHT_GRASS
    landscape.paste(Image.fromarray(arr, "RGB"), (0, 0))


# OSM wetland that gets pools: marsh, swamp, bog, reed bed, or untyped. Not
# wet meadow, which is a field that floods.
POOL_WETLANDS = {None, "marsh", "swamp", "bog", "reedbed"}
# WorldCover classes relief may band: tree cover, shrubland, grassland,
# built-up - grass ground that stays grass.
RELIEF_CLASSES = (10, 20, 30, 50)


def _either(a, b):
    """The union of two optional bool masks."""
    if a is None:
        return b
    return a if b is None else a | b


def _polygon_mask(feats, proj):
    """Bool array, True inside any of the features' polygons."""
    mask = Image.new("L", (proj.width, proj.height), 0)
    draw = ImageDraw.Draw(mask)
    for feat in feats:
        if not _is_polygon(feat):
            continue
        for ring in _feature_coords_px(feat, proj):
            if len(ring) >= 3:
                draw.polygon(ring, fill=255)
    return np.asarray(mask) > 0


# Everything inside the aerodrome fence, plus the concrete itself where the
# field is not mapped as an aerodrome at all - a bare strip in a field is
# still a strip, and the trees have to keep off the length of it.
AIRSIDE_CLEAR_M = 60.0


def _strips_mask(buckets, proj, clear_m: float | None):
    """The runways and taxiways, each stroked `clear_m` wider than it is.

    With no `clear_m` each is stroked its own width plus its shoulder and a
    little over: what an aircraft stands on, rather than the ground round it.
    """
    lines = [(cat, f) for cat in ("runway", "taxiway")
             for f in buckets.get(cat, []) if not _is_polygon(f)]
    if not lines:
        return None
    reach = Image.new("L", (proj.width, proj.height), 0)
    draw = ImageDraw.Draw(reach)
    for cat, feat in lines:
        if clear_m is not None:
            metres = clear_m
        else:
            metres = _way_width_m(feat, cat) + 2 * RUNWAY_SHOULDER_M + 4
        width = max(3, int(round(metres / proj.meters_per_tile)))
        for ring in _feature_coords_px(feat, proj):
            if len(ring) >= 2:
                draw.line(ring, fill=255, width=width, joint="curve")
    return np.asarray(reach) > 0


def _airside_mask(buckets, proj):
    """Bool array over the aerodrome and its concrete, or None where there is none."""
    feats = (buckets.get("airfield", []) + buckets.get("apron", []))
    mask = _polygon_mask(feats, proj) if feats else None
    # A runway or taxiway drawn as a line: keep the trees a wingspan clear of
    # it even where nobody mapped the aerodrome round it.
    return _either(mask, _strips_mask(buckets, proj, AIRSIDE_CLEAR_M))


def _paint_landcover(landscape: Image.Image, grid) -> None:
    """Paint the WorldCover base, one class per tile, under the OSM features.

    OSM is painted afterwards, so anything it knows wins; this only colours
    ground nothing else claimed.
    """
    import numpy as np

    from .rendering.landcover import WORLDCOVER_PAINT

    height, width = grid.shape
    rgb = np.zeros((height, width, 3), dtype="uint8")
    for code, colour in WORLDCOVER_PAINT.items():
        rgb[grid == code] = colour
    base = Image.fromarray(rgb, "RGB")
    if base.size != landscape.size:
        base = base.resize(landscape.size, Image.NEAREST)
    landscape.paste(base, (0, 0))


def _collect_global_features(features: list[OSMFeature], proj, clip,
                             include_proposed_roads: int = 0):
    buckets: dict[str, list[OSMFeature]] = {}
    building_feats: list[OSMFeature] = []
    indoor_feats: list[OSMFeature] = []
    fence_feats: list[OSMFeature] = []
    gate_feats: list[OSMFeature] = []
    place_feats: list[OSMFeature] = []
    for feat in features:
        if feat.kind == "node" and "population" in feat.tags and "place" in feat.tags:
            place_feats.append(feat)
            continue
        if feat.kind == "node" and feat.tags.get("barrier") in GATE_BARRIERS:
            gate_feats.append(feat)
        if feat.kind == "node" and "natural" not in feat.tags:
            continue
        if feat.kind == "way" and feat.tags.get("indoor") in ("room", "corridor"):
            indoor_feats.append(feat)
            continue
        barrier = feat.tags.get("barrier")
        if barrier in FENCE_BARRIERS and feat.kind == "way":
            fence_feats.append(feat)
        cat = classify(feat.tags, _is_polygon(feat))
        if cat is None or cat in {"fence", "hedge"}:
            continue
        if cat == "building":
            if clip is not None and not _inside(feat, proj, clip):
                continue
            building_feats.append(feat)
            continue
        if cat == "road_proposed" and not include_proposed_roads:
            continue
        buckets.setdefault(cat, []).append(feat)
    return buckets, building_feats, indoor_feats, fence_feats, gate_feats, place_feats


def _prepare_roads(features, proj, road_layout: int, shape, output_dir: str,
                   map_name: str, *, should_stop=None, progress=None) -> None:
    """Apply the selected road layout once for the full map."""
    knoxstop.check(should_stop, "the roads")
    if road_layout == 0:
        from .mapped_roads import clean_mapped_roads
        clean_mapped_roads(features, proj, classify, _is_polygon)
    elif road_layout == 5:
        from .vanilla_grid import apply_vanilla_grid
        apply_vanilla_grid(features, proj, classify, _is_polygon)
    elif road_layout in (1, 4):
        from .octilinear import straighten_roads
        straighten_roads(features, proj, classify, _is_polygon, clean=True)
    elif road_layout in ROAD_LAYOUTS:
        # Build and the paper map read the graph back rather than routing again.
        from .octilinear import apply_road_graph, graph_path
        from .roadgraph.route import route

        def tick(done, total):
            knoxstop.check(should_stop, "the roads")
            if progress:
                progress(done, total)

        graph = route(features, proj, ROAD_LAYOUTS[road_layout], shape,
                      log=knoxlog.log.info, tick=tick)
        knoxstop.check(should_stop, "the roads")
        knoxfiles.write(graph_path(output_dir, map_name), graph)
        apply_road_graph(features, graph, proj)

    knoxstop.check(should_stop, "the roads")


def render(features: Iterable[OSMFeature], south: float, west: float,
           north: float, east: float, meters_per_tile: float,
           output_dir: str, map_name: str,
           spawn_density: int = 10,
           tree_density: float = 1.0,
           forest_density: float = 1.0,
           forest_stand_m: float = 60,
           forest_edge_m: float = 30,
           forest_params=None,
           rotation: float = 0.0,
           osm_cache: str | None = None,
           osm_bbox: tuple[float, float, float, float] | None = None,
           shape: dict | None = None,
           straight_roads: int = 0,
           include_proposed_roads: int = 0,
           fill_frontage: int = 0,
           terrain_only: int = 0,
           landcover_for=None,
           climate=None,
           country: str | None = None,
           winter_look: str = "auto",
           elevation=None,
           elevation_span=None,
           should_stop=None, progress=None, render_progress=None,
           _proj_override=None,
           _skip_road_layout: bool = False,
           _skip_infill: bool = False,
           _rail_override: list[tuple[int, int, int]] | None = None,
           _rail_offset: tuple[int, int] = (0, 0),
           _write_geojson: bool = True,
           _chunk_out: dict | None = None, *, road_progress=None) -> RenderResult:
    """Render a map. Road links go to road_progress and chunks to progress.

    For a single render, progress also works as the road callback if
    road_progress is omitted.
    """
    proj = _proj_override or Projector.build(south, west, north, east, meters_per_tile, rotation)
    if (country or "").upper() not in ("RU", "BY", "KZ"):
        from .osm import is_ru_street_only
        features = [f for f in features if not is_ru_street_only(f.tags, f.kind)]
    if country == "GB" and _proj_override is None:
        # Once for the whole map, before it is cut into chunks: added as
        # ordinary service=alley ways, everything below draws them as mapped.
        from .rendering.alleys import back_alleys
        features = list(features)
        features += back_alleys(features, proj)
    from .chunked import CHUNK_MIN_CELLS, render_chunked
    cx_cells, cy_cells = proj.cell_grid()
    if _proj_override is None and cx_cells * cy_cells > CHUNK_MIN_CELLS:
        return render_chunked(
            features, south, west, north, east, meters_per_tile,
            output_dir, map_name,
            spawn_density=spawn_density, tree_density=tree_density,
            forest_density=forest_density, forest_stand_m=forest_stand_m,
            forest_edge_m=forest_edge_m, forest_params=forest_params,
            rotation=rotation, osm_cache=osm_cache, osm_bbox=osm_bbox,
            shape=shape, straight_roads=straight_roads,
            include_proposed_roads=include_proposed_roads,
            fill_frontage=fill_frontage, terrain_only=terrain_only,
            landcover_for=landcover_for, climate=climate, country=country,
            winter_look=winter_look, elevation=elevation,
            elevation_span=elevation_span, should_stop=should_stop,
            progress=progress, render_progress=render_progress,
            road_progress=road_progress,
        )
    from .rendering.forest_params import ForestParams
    # The Forest card's knobs. Callers that only know Stand size and Edge
    # softness (tools/regression_maps.py, the tests) get the rest at default.
    fp = forest_params or ForestParams(stand_m=forest_stand_m, edge_m=forest_edge_m)
    # Read more than once below - the buildings pass goes back over the
    # address points - and road layout passes rewrite feat.geometry, so copy
    # the feature wrappers rather than mutating the caller's list in-place.
    import copy
    features = [copy.copy(f) for f in features]
    road_layout = int(straight_roads or 0)
    if not _skip_road_layout:
        _prepare_roads(features, proj, road_layout, shape, output_dir, map_name,
                       should_stop=should_stop,
                       progress=road_progress if road_progress is not None else progress)
        from .rendering.parking import square_parking_lots
        square_parking_lots(features, proj, classify, _is_polygon)
    t_render0 = time.perf_counter()
    if render_progress:
        render_progress(0.15, "Drawing ground")
    # A drawn polygon, circle or real outline rather than a rectangle: the map
    # still covers its bounding box in whole cells, but only what lies inside
    # the shape is built.
    clip = shape_px(shape, proj)
    landscape = Image.new("RGB", (proj.width, proj.height), C.DARK_GRASS)
    landcover_grid = None
    if landcover_for is not None:
        # Optional WorldCover ground under everything OSM paints (knoxdata),
        # in marker colours until OSM has painted, so what OSM left blank can
        # be told apart (generator/rendering/landcover.py).
        try:
            # What the image covers, turned with the map if it is turned.
            landcover_grid = grid_for_map(landcover_for, proj)
            if landcover_grid is not None:
                landcover_grid = resized_grid(landcover_grid, landscape.size)
                paint_markers(landscape, landcover_grid)
        except Exception as exc:        # noqa: BLE001 - optional, never fatal
            _log.warning("worldcover skipped: %s: %s", type(exc).__name__, exc)
            landcover_grid = None
    if elevation is not None and landcover_grid is None:
        # Optional 3DEP relief (knoxdata): compressed into the ground under
        # OSM, since Project Zomboid's outdoor ground is flat by format.
        try:
            _paint_relief_ground(landscape, elevation, elevation_span)
        except Exception:               # noqa: BLE001 - optional, never fatal
            pass
    vegetation = Image.new("RGB", (proj.width, proj.height), C.VEG_NOTHING)
    l_draw = ImageDraw.Draw(landscape)

    # Bucket features so we paint in a deterministic order.
    buckets: dict[str, list[OSMFeature]] = {}
    vegetation_feats: list[OSMFeature] = []
    building_feats: list[OSMFeature] = []
    indoor_feats: list[OSMFeature] = []
    fence_feats: list[OSMFeature] = []
    gate_feats: list[OSMFeature] = []
    place_feats: list[OSMFeature] = []
    monument_feats: list[OSMFeature] = []
    for feat in features:
        # Fences and hedges are collected from any outline that carries one,
        # before and independently of what the outline is: the fence around a
        # schoolyard is still a fence when the way is also the schoolyard.
        if feat.kind == "node" and "population" in feat.tags and "place" in feat.tags:
            place_feats.append(feat)
            continue
        if structures.monument_kind(feat.tags):
            monument_feats.append(feat)
        if feat.kind == "node" and feat.tags.get("barrier") in GATE_BARRIERS:
            gate_feats.append(feat)
        if feat.kind == "node" and "natural" not in feat.tags:
            continue      # shops and cafes inside buildings: knoxbuild/uses.py
        # Rooms a mapper drew inside a building. classify() has no colour for
        # them - they are walls, not ground - so they are taken aside here and
        # attached to their building when the geojson is written.
        if feat.kind == "way" and feat.tags.get("indoor") in ("room", "corridor"):
            indoor_feats.append(feat)
            continue
        barrier = feat.tags.get("barrier")
        if barrier in FENCE_BARRIERS and feat.kind == "way":
            fence_feats.append(feat)
        elif barrier == "hedge" and feat.kind == "way":
            vegetation_feats.append(feat)
        cat = classify(feat.tags, _is_polygon(feat))
        if cat is None:
            continue
        if cat in {"fence", "hedge"}:
            continue          # the line itself is collected below
        if cat in VEG_CATEGORIES:
            vegetation_feats.append(feat)
            if cat in {"forest", "scrub", "tree_single", "hedge"}:
                continue
        if cat == "building":
            if clip is not None and not _inside(feat, proj, clip):
                continue
            building_feats.append(feat)
        buckets.setdefault(cat, []).append(feat)

    # Bridges lifted over the roads they cross, and monuments. See
    # generator/structures.py; what they leave out of the ground is cut here.
    lifted = structures.Plan()
    structures.plan_bridges(buckets, proj, meters_per_tile, _way_width_m, lifted)
    structures.plan_piers(buckets, proj, meters_per_tile, _way_width_m, lifted)
    structures.plan_monuments(monument_feats, proj, meters_per_tile, lifted)
    if lifted.not_buildings:
        building_feats = [f for f in building_feats if id(f) not in lifted.not_buildings]
        buckets["building"] = [f for f in buckets.get("building", [])
                               if id(f) not in lifted.not_buildings]

    # A building site whose houses are already up and mapped is a
    # neighbourhood, not bare dirt. From the mapped buildings only: a gap the
    # infill below fills is no sign anything was built there.
    built = {id(f) for f in built_sites(buckets.get("dirt", []), building_feats, proj)}
    if built:
        buckets["residential"] = buckets.get("residential", []) + [
            f for f in buckets["dirt"] if id(f) in built]
        buckets["dirt"] = [f for f in buckets["dirt"] if id(f) not in built]

    # Streets where every home is an address point and not a drawn building.
    addressed: list[OSMFeature] = []
    infilled: list[OSMFeature] = []
    infill_report: Counter = Counter()
    sheds: list[OSMFeature] = []
    if terrain_only:
        building_feats = []
        buckets["building"] = []
    elif not _skip_infill:
        # Footprint-file buildings that stand across a road, now that the roads
        # are where the game will have them.
        kept, dropped = _drop_on_roads(buckets, building_feats, proj)
        if dropped:
            keep = {id(f) for f in kept}
            building_feats = kept
            buckets["building"] = [f for f in buckets.get("building", []) if id(f) in keep]
        addressed = _houses_from_addresses(features, building_feats, proj)
        if addressed:
            building_feats = building_feats + addressed
            buckets["building"] = buckets.get("building", []) + addressed

        # Buildings for the gaps in a row, from the ones beside them
        # (generator/rendering/infill.py). After the addresses, so a numbered
        # house that was just put down is a neighbour like any other.
        ground = _ground(buckets, vegetation_feats, proj)
        if fill_frontage:
            infilled = _infill_frontage(
                buckets, vegetation_feats, building_feats,
                proj, clip, extend_ends=(int(fill_frontage) != 2), report=infill_report,
                ground=ground)
            if infill_report:
                print("street infill (what was made, and why gaps stayed empty):")
                print(chr(10).join(_report_lines(infill_report)))
            if infilled:
                building_feats = building_feats + infilled
                buckets["building"] = buckets.get("building", []) + infilled
        # A shed or garage behind some of the houses, whether or not the gaps are
        # filled: a yard has one either way.
        sheds = _back_sheds(buckets, vegetation_feats, building_feats, proj, clip,
                            country=country, ground=ground)
        if sheds:
            building_feats = building_feats + sheds
            buckets["building"] = buckets.get("building", []) + sheds

    def ground_rings(feat: OSMFeature) -> list[list[tuple[float, float]]]:
        rings = _feature_coords_px(feat, proj)
        cut = lifted.cut.get(id(feat))
        if cut is None:
            return rings
        from shapely.geometry import LineString as _Line
        left = _Line(rings[0]).difference(cut)
        return [list(g.coords) for g in getattr(left, "geoms", [left])
                if g.geom_type == "LineString" and not g.is_empty]

    # The sea first, under everything: a pier or a beach mapped over it
    # paints on top.
    seas = sea_polygons(buckets.get("coastline", []), proj)
    for sea in seas:
        for part in getattr(sea, "geoms", None) or [sea]:
            if hasattr(part, "exterior"):
                l_draw.polygon(list(part.exterior.coords), fill=C.WATER)
                for hole in part.interiors:
                    l_draw.polygon(list(hole.coords), fill=C.DARK_GRASS)

    # What the roads cover is worked out ahead on threads, every class at once,
    # and painted when its turn comes: one after another it was a third of the
    # time a town's ground took.
    shapes = ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2))
    crisp = road_layout == 5

    def surfaces(strokes):
        return shapes.submit(_road_surfaces, strokes, crisp)

    def pavements(is_sidewalk: bool) -> list:
        strokes = []
        for road in ("road_service", "road_minor", "road_medium", "road_major"):
            for feat in buckets.get(road, []):
                if _is_polygon(feat):
                    continue
                w_road = road_width_tiles(feat, road, meters_per_tile)
                v_m = _verge_width_m(feat, road)
                verge_side = max(1, int(v_m / meters_per_tile + 0.49)) if v_m > 0 else 0
                if not is_sidewalk:
                    if verge_side <= 0:
                        continue
                    w_stroke = w_road + 2 * verge_side
                else:
                    s_m = _sidewalk_width_m(feat, road)
                    if s_m <= v_m:
                        continue
                    pave_side = max(1, round((s_m - v_m) / meters_per_tile))
                    r_v = (w_road + 2 * verge_side - 1) / 2.0
                    r_s = r_v + pave_side
                    if int(r_s * 1.41421356) - int((r_v * 1.41421356) + 0.999999) + 1 < 4:
                        pave_side += 1
                    w_stroke = w_road + 2 * (verge_side + pave_side)
                strokes.append((w_stroke, ground_rings(feat)))
        return strokes

    paved = [(C.PALE_CONCRETE, surfaces(pavements(True))),
             (C.DARK_GRASS, surfaces(pavements(False)))]
    roads = {cat: surfaces([(road_width_tiles(feat, cat, meters_per_tile), ground_rings(feat))
                            for feat in buckets.get(cat, []) if not _is_polygon(feat)])
             for cat in LANDSCAPE_ORDER if cat in ROAD_WIDTHS_M}
    # The classes over the right of way, for the passes that furnish the streets.
    hierarchy = shapes.submit(_road_hierarchy_image, buckets, proj)
    shapes.shutdown(wait=False)

    for cat in LANDSCAPE_ORDER:
        if cat == "railway":
            # Pavements, as one pass over every road class and after the land
            # use: painted first, a park or a lawn mapped up to the kerb erased
            # the pavement and the tarmac met the grass. One pass so a side
            # street's pavement cannot cut across the high street it joins.
            for fill, covered in paved:
                _paint_roads(landscape, covered.result(), fill)
        fill = LANDSCAPE_FILL.get(cat)
        if fill is None:
            continue
        if cat == "runway":
            # The pale shoulder either side, laid before the asphalt and wider
            # than it, as the game's own airfield has it. Without it thirty
            # metres of plain tarmac in a field is a very wide road, which is
            # what every runway looked like: RUNWAY_SHOULDER_M was written
            # down and never painted.
            shoulder = 2 * RUNWAY_SHOULDER_M
            _draw_roads(landscape,
                        [(_pixel_width(_way_width_m(feat, cat) + shoulder,
                                       meters_per_tile), ground_rings(feat))
                         for feat in buckets.get(cat, []) if not _is_polygon(feat)],
                        C.PALE_CONCRETE, crisp=(road_layout == 5))
        if cat in ROAD_WIDTHS_M:
            _paint_roads(landscape, roads[cat].result(), fill)
            if cat == "railway":
                # A track carrying no trains keeps its bed and loses its steel:
                # the ballast is overgrown rather than bare, and paint_rails
                # lays no tile on it.
                #
                # Painted over the ballast rather than in place of it, so every
                # way of the category still shares one beveled join: drawn as
                # two runs, a disused stretch abutting a working one met it at
                # a seam. Nothing is drawn at all when no track is disused, so
                # a map without one is unchanged.
                overgrown = [
                    (road_width_tiles(feat, cat, meters_per_tile), ground_rings(feat))
                    for feat in buckets.get(cat, [])
                    if not _is_polygon(feat) and rail_is_disused(feat.tags)]
                if overgrown:
                    _draw_roads(landscape, overgrown, DISUSED_RAIL_FILL,
                                crisp=(road_layout == 5))
        for feat in buckets.get(cat, []):
            if cat == "railway" and not _is_polygon(feat):
                continue  # the continuous track pass supplies its own ballast
            # Its own name, not the loop's: reassigning fill here left the
            # disused bed's colour on every later polygon of the category,
            # so a working railway mapped as an area came out overgrown
            # depending on the order the features arrived in.
            feat_fill = (DISUSED_RAIL_FILL
                         if cat == "railway" and rail_is_disused(feat.tags) else fill)
            rings = _feature_coords_px(feat, proj)
            if cat in ROAD_WIDTHS_M and not _is_polygon(feat):
                continue  # Painted together so split ways share the same beveled join.
            elif feat.kind == "relation":
                _paint_multipolygon(landscape, feat, proj, feat_fill)
            elif _is_polygon(feat):
                _draw_polygon(l_draw, rings, feat_fill)
            else:
                # A river or canal mapped only as its centre line.
                metres = WATERWAY_WIDTH_M.get(feat.tags.get("waterway"), 3.0)
                _draw_line(l_draw, rings, feat_fill,
                           _pixel_width(metres, meters_per_tile))

    # Bridges over water squared to the tiles (generator/structures.py).
    # Painted over the tiles the deck covers, not over its bounds: PIL fills
    # the last row and column of a rectangle too, which laid the deck a tile
    # into the water on its south and east sides and hid the rails there.
    for deck, cat in lifted.straight:
        x0, y0, x1, y1 = deck.bounds
        l_draw.rectangle((math.floor(x0), math.floor(y0),
                          math.ceil(x1) - 1, math.ceil(y1) - 1),
                         fill=LANDSCAPE_FILL.get(cat, C.MEDIUM_ASPHALT))

    # A bridge off square over water keeps its real angle: its tarmac is laid
    # along the way, the verges having been cut out of the ground so the river
    # shows beside the deck instead of a street-wide band crossing it.
    for coords, width, cat in lifted.decks:
        _draw_roads(landscape, [(width, [coords])],
                    LANDSCAPE_FILL.get(cat, C.MEDIUM_ASPHALT))

    # Track and ballast share the same continuous route; painted after water and
    # straight bridge decks so railroads always cut uninterrupted across water.
    paint_rails(l_draw, buckets, proj, should_stop,
                sections_override=_rail_override, offset=_rail_offset)
    owned = None
    if landcover_grid is not None:
        # OSM has painted: what is still a marker is WorldCover's.
        owned = settle_markers(landscape, landcover_grid)
        # Woods and scrub OSM maps paint no ground, only trees, so they are
        # claimed here.
        owned &= ~_polygon_mask(
            [f for f in vegetation_feats
             if classify(f.tags, _is_polygon(f)) in {"forest", "scrub"}], proj)
    # No field or lake under a building or in its yard: WorldCover's 10 m grid
    # does not know the farmyard is there (generator/rendering/homesteads.py).
    footprints = [ring for f in building_feats if _is_polygon(f)
                  for ring in _feature_coords_px(f, proj) if len(ring) >= 3]
    building_mask = Image.new("L", (proj.width, proj.height), 0)
    mask_draw = ImageDraw.Draw(building_mask)
    for ring in footprints:
        mask_draw.polygon(ring, fill=255)
    building_bool = np.asarray(building_mask) > 0
    yards = None
    try:
        yards = keep_yards_clear(landscape, landcover_grid, owned, footprints,
                                 proj.meters_per_tile)
    except Exception as exc:            # noqa: BLE001 - never lose a map to it
        _log.warning("building yards skipped: %s: %s", type(exc).__name__, exc)
    _pave_dense_ground(landscape, building_feats, buckets, proj, country=country)
    for paved in lifted.paving:
        l_draw.polygon(list(paved.exterior.coords), fill=C.PAVING)
    if clip is not None:
        _clip_to_shape(landscape, clip, buckets, proj)
    _weather_roads(landscape, proj)
    if owned is not None:
        refine_owned(landscape, landcover_grid, owned)
        if elevation is not None:
            # Relief bands the ground OSM left blank, as it does the whole
            # ground without WorldCover - but only the grassy classes: its
            # bands are flat ground colours, and would turn a hillside lake,
            # marsh or rock field into grass, and cropland past being
            # ploughed (fields only take light grass).
            try:
                banded = landscape.copy()
                _paint_relief_ground(banded, elevation, elevation_span)
                grassy = owned & np.isin(landcover_grid, RELIEF_CLASSES)
                landscape.paste(banded, (0, 0),
                                Image.fromarray(grassy.astype("uint8") * 255))
            except Exception:           # noqa: BLE001 - optional, never fatal
                pass

    # Ground that is more than a colour: fields on farmland and cropland, rock
    # fields on bare ground (generator/rendering/fields.py).
    try:
        farm_rings = [ring for f in buckets.get("farmland", [])
                      if f.tags.get("landuse") == "farmland" and _is_polygon(f)
                      for ring in _feature_coords_px(f, proj) if len(ring) >= 3]
        cropland = owned & (landcover_grid == 40) if owned is not None else None
        paint_fields(landscape, vegetation, proj, farm_rings, cropland, blocked=yards)
        if owned is not None:
            paint_rocks(landscape, vegetation, proj, landcover_grid, owned)
    except Exception as exc:            # noqa: BLE001 - never lose a map to it
        _log.warning("fields skipped: %s: %s", type(exc).__name__, exc)
    forest = None
    if owned is not None:
        try:
            forest, _counts = plant_landcover(vegetation, landscape, landcover_grid,
                                              owned, proj,
                                              density=tree_density * fp.shrubland)
        except Exception as exc:        # noqa: BLE001 - optional, never fatal
            _log.warning("worldcover planting skipped: %s: %s", type(exc).__name__, exc)
            owned = None

    t_ground = time.perf_counter()
    knoxstop.check(should_stop, "the terrain")
    if render_progress:
        render_progress(0.55, "Drawing vegetation")
    # The woods the mapper drew take both dials; the gardens and the scrub
    # over open ground take the overall one only.
    _paint_vegetation(vegetation, landscape, vegetation_feats, proj,
                      density=tree_density * forest_density, should_stop=should_stop,
                      extra_forest=forest, stand_m=fp.stand_m, edge_m=fp.edge_m, params=fp)
    # A building in the woods gets a clearing and a drive to the road.
    homes = None
    try:
        drive_roads = [line for road in ("road_service", "road_minor", "road_medium",
                                         "road_major")
                       for f in buckets.get(road, []) if not _is_polygon(f)
                       for line in _feature_coords_px(f, proj) if len(line) >= 2]
        homes, _home_counts = clear_homesteads(vegetation, landscape, footprints,
                                               drive_roads, proj.meters_per_tile,
                                               clear_max_m=fp.house_clearing_m)
    except Exception as exc:            # noqa: BLE001 - never lose a map to it
        _log.warning("clearings skipped: %s: %s", type(exc).__name__, exc)
    # Pools in the marsh, after its reeds (generator/rendering/fields.py).
    try:
        wet = _polygon_mask([f for f in buckets.get("wetland", [])
                             if f.tags.get("wetland") in POOL_WETLANDS], proj)
        if owned is not None:
            wet |= owned & np.isin(landcover_grid, (90, 95))
        if wet.any():
            pool_blocked = building_bool
            rail_feats = [f for f in buckets.get("railway", []) if not _is_polygon(f)]
            if rail_feats:
                rail_mask = Image.new("L", (proj.width, proj.height), 0)
                rail_draw = ImageDraw.Draw(rail_mask)
                for rf in rail_feats:
                    for ring in _feature_coords_px(rf, proj):
                        if len(ring) >= 2:
                            rail_draw.line(ring, fill=255, width=5)
                pool_blocked = building_bool | (np.asarray(rail_mask) > 0)
            paint_pools(landscape, vegetation, proj, wet, pool_blocked)
    except Exception as exc:            # noqa: BLE001 - never lose a map to it
        _log.warning("pools skipped: %s: %s", type(exc).__name__, exc)
    _paint_plaza_planters(vegetation, landscape, buckets.get("plaza", []), proj,
                          building_bool)
    _paint_parks(vegetation, landscape, buckets.get("park", []), proj,
                 density=tree_density)
    _paint_gardens(vegetation, landscape, building_feats, proj, density=tree_density,
                  country=country)
    # An aerodrome is mown from the fence in: between the runways there is
    # grass and nothing else, because anything taller is something an
    # aircraft can hit. The guesses below scatter trees and scrub over open
    # grass, and an airfield is the largest sheet of open grass a town has -
    # so without this the strip came out lined with trees on both sides.
    # The mapper's own woods still stand: those are read from the map, not
    # guessed, and a wooded corner inside the fence is a real one.
    airside = _airside_mask(buckets, proj)
    # Where WorldCover has a class, it says what grows; elsewhere, a guess.
    _paint_wild_growth(vegetation, landscape, proj,
                       density=tree_density * fp.wild_growth,
                       exclude=_either(_either(owned, homes), airside))
    # Made-up woods only stand in for land cover data: with WorldCover the
    # woods are the real ones, and a random one would only add woods where
    # the data says there are none. They still grow where it has no data.
    _paint_groves(vegetation, landscape, proj, density=tree_density * forest_density * fp.groves,
                  exclude=_either(_either(None if owned is None else landcover_grid > 0,
                                          homes), airside))
    # Last of the planting: some of the trees now down become the big ones,
    # which need a square of their own and so can only be chosen once it is
    # settled what stands where.
    _plant_big_trees(vegetation, landscape, vegetation_feats,
                     buckets.get("park", []), building_feats, proj,
                     density=tree_density, wood_mult=fp.big_trees, country=country)
    _clear_building_vegetation(vegetation, building_feats, proj)
    t_veg = time.perf_counter()
    if render_progress:
        render_progress(0.78, "Drawing details")
    _clear_road_vegetation(vegetation, landscape)
    _paint_road_details(vegetation, landscape, buckets, proj,
                        smooth_edges=(road_layout != 5), country=country)
    # The threshold bars go on last of all: they are pale concrete inside
    # the strip, and the kerb pass draws a kerb where concrete meets asphalt.
    try:
        from .rendering.airfield import paint_runway_markings
        paint_runway_markings(landscape, buckets, proj)
    except Exception as exc:        # noqa: BLE001 - never lose a map to it
        _log.warning("runway markings skipped: %s: %s", type(exc).__name__, exc)
    # Street furniture needs the finished details and the classes under them.
    hierarchy_image = hierarchy.result()
    # Where the buildings are, so a hydrant, a bin or a mailbox only stands
    # where it has something to serve.
    _paint_street_furniture(vegetation, landscape, hierarchy_image, building_mask,
                            airstrip=_strips_mask(buckets, proj, None),
                            hydrants=(country or "").upper() not in ("RU", "BY", "KZ"),
                            mailboxes=kerb_mailboxes(country))
    t_details = time.perf_counter()
    if render_progress:
        render_progress(0.90, "Saving bitmaps")
    if lifted.piers:
        from shapely.ops import unary_union as _union
        known = [*seas, structures._water_shape(buckets, proj, meters_per_tile)]
        known = [g for g in known if g is not None and not g.is_empty]
        from .rendering.landcover import WORLDCOVER_PAINT
        # Land use and land cover only: never a road, a bridge deck, paving or a pier.
        uses = LANDSCAPE_ORDER[:LANDSCAPE_ORDER.index("railway")]
        soft = ({LANDSCAPE_FILL[c] for c in uses if c in LANDSCAPE_FILL}
                | set(WORLDCOVER_PAINT.values()) | {C.DARK_GRASS})
        soft -= {C.WATER, C.CLAY, C.PAVING, C.PALE_CONCRETE, C.GRAVEL_DIRT}
        structures.open_water_beside_piers(lifted, landscape, _union(known) if known else None,
                                           C.WATER, soft, LANDSCAPE_FILL["pier"])
    # Nothing grows through a deck or a ramp, and no lamp stands on one.
    veg_px = vegetation.load()
    for x, y in lifted.clear_veg:
        if 0 <= x < proj.width and 0 <= y < proj.height:
            veg_px[x, y] = C.VEG_NOTHING
    structures.rail_water(lifted, landscape, C.WATER)
    ground_px = landscape.load()
    under = {C.WATER, C.MEDIUM_ASPHALT, C.DARK_ASPHALT, C.DARKEST_ASPHALT,
             C.LIGHT_ASPHALT, C.PALE_CONCRETE}
    structures.settle_posts(lifted, lambda x, y: 0 <= x < proj.width and 0 <= y < proj.height
                            and ground_px[x, y] not in under)

    if climate:
        # Optional NOAA climate tint (knoxdata): after the ground is drawn, so
        # it leans everything, and only when the layer actually ran.
        try:
            _paint_climate_ground(landscape, climate, winter_look)
        except Exception:               # noqa: BLE001 - optional, never fatal
            pass

    # --- zombie spawn map (10x smaller, grayscale) ---
    spawn_w = proj.width // C.SPAWN_MAP_SCALE
    spawn_h = proj.height // C.SPAWN_MAP_SCALE
    spawn_map = _build_spawn_map(landscape, spawn_w, spawn_h, spawn_density)

    if _chunk_out is not None:
        _chunk_out["landscape"] = landscape
        _chunk_out["vegetation"] = vegetation
        _chunk_out["hierarchy"] = hierarchy_image
        _chunk_out["spawn_map"] = spawn_map
        _chunk_out["structures"] = {
            "bridges": lifted.bridges,
            "monuments": lifted.monuments,
            "tiles": lifted.rows(),
            "steeples": lifted.steeples,
        }
        cells_x, cells_y = proj.cell_grid()
        return RenderResult(
            landscape_path="",
            vegetation_path="",
            spawn_map_path="",
            preview_path="",
            buildings_geojson_path="",
            meta_path="",
            width=proj.width,
            height=proj.height,
            cells_x=cells_x,
            cells_y=cells_y,
        )

    # --- preview (landscape + vegetation blended) ---
    preview = _build_preview(landscape, vegetation)
    if elevation is not None:
        try:
            _paint_relief(preview, elevation, elevation_span)
        except Exception:               # noqa: BLE001 - optional, never fatal
            pass
    if climate:
        try:
            _paint_climate(preview, climate, winter_look)
        except Exception:               # noqa: BLE001 - optional, never fatal
            pass

    # --- output files ---
    os.makedirs(output_dir, exist_ok=True)
    landscape_path = os.path.join(output_dir, f"{map_name}.bmp")
    veg_path = os.path.join(output_dir, f"{map_name}_veg.bmp")
    road_hierarchy_path = os.path.join(output_dir, f"{map_name}_road_hierarchy.bmp")
    spawn_path = os.path.join(output_dir, f"{map_name}_ZombieSpawnMap.bmp")
    preview_path = os.path.join(output_dir, f"{map_name}_preview.png")
    buildings_path = os.path.join(output_dir, f"{map_name}_buildings.geojson")
    meta_path = os.path.join(output_dir, f"{map_name}_info.json")

    # Every one of these is written beside itself and moved into place
    # (knoxfiles.py). A map's ground is hundreds of megabytes and the window
    # can be closed while it is going down, which used to leave half a file
    # that the build then read as the map.
    t_save0 = time.perf_counter()
    ground_base_path = os.path.join(output_dir, f"{map_name}_ground_base.bmp")
    veg_base_path = os.path.join(output_dir, f"{map_name}_veg_base.bmp")
    with ThreadPoolExecutor(max_workers=4) as pool:
        save_tasks = [
            pool.submit(knoxfiles.save, landscape, landscape_path, format="BMP"),
            pool.submit(knoxfiles.save, vegetation, veg_path, format="BMP"),
            pool.submit(knoxfiles.save, hierarchy_image, road_hierarchy_path, format="BMP"),
            pool.submit(knoxfiles.save, spawn_map, spawn_path, format="BMP"),
            pool.submit(knoxfiles.save, preview, preview_path, format="PNG"),
        ]
        for fut in save_tasks:
            fut.result()
        copy_tasks = [
            pool.submit(shutil.copy2, landscape_path, ground_base_path),
            pool.submit(shutil.copy2, veg_path, veg_base_path),
        ]
        for fut in copy_tasks:
            fut.result()
    _log.info(
        "render %s (%dx%d): ground %.2fs, veg %.2fs, details %.2fs, save %.2fs, total %.2fs",
        map_name, proj.width, proj.height,
        t_ground - t_render0, t_veg - t_ground,
        t_details - t_veg, time.perf_counter() - t_save0,
        time.perf_counter() - t_render0,
    )

    knoxfiles.write(os.path.join(output_dir, f"{map_name}_structures.json"),
                    {"bridges": lifted.bridges, "monuments": lifted.monuments,
                     "tiles": lifted.rows(), "steeples": lifted.steeples})
    cells_x, cells_y = proj.cell_grid()
    if _write_geojson:
        knoxfiles.write(buildings_path, _buildings_geojson(building_feats, indoor_feats))
        areas = _areas_geojson(buckets)
        areas["features"] += structures.pier_areas(lifted, proj)
        knoxfiles.write(os.path.join(output_dir, f"{map_name}_areas.geojson"), areas)
        knoxfiles.write(os.path.join(output_dir, f"{map_name}_fences.geojson"),
                        _lines_geojson(fence_feats, proj, clip))
        knoxfiles.write(os.path.join(output_dir, f"{map_name}_fence_openings.geojson"),
                        _openings_geojson(gate_feats, buckets))
        knoxfiles.write(os.path.join(output_dir, f"{map_name}_places.json"),
                        _places(place_feats, proj), ensure_ascii=False)

        # Last of the lot on purpose: the build looks for <name>_info.json to know
        # there is a map here at all, so it appears once everything beside it has.
        knoxfiles.write(meta_path, {
            "map_name": map_name,
            "bbox": {"south": south, "west": west, "north": north, "east": east},
            "rotation": rotation,
            "osm_cache": osm_cache,
            "straight_roads": road_layout,
            "include_proposed_roads": include_proposed_roads,
            "osm_bbox": list(osm_bbox) if osm_bbox else None,
            "shape": shape,
            "meters_per_tile": meters_per_tile,
            "width_tiles": proj.width,
            "height_tiles": proj.height,
            "cells_x": cells_x,
            "cells_y": cells_y,
            "spawn_density_max": spawn_density,
            "building_count": len(building_feats),
            "feature_count": sum(len(v) for v in buckets.values()),
            # How many homes came from an address with no building drawn for
            # it, so "it made none of mine" is a number rather than a guess.
            "houses_from_addresses": len(addressed),
            # And how many were put into gaps along a street.
            "houses_infilled": len(infilled),
            # Why gaps and lots were left empty, and what was made, trimmed and shaped.
            "street_infill_report": dict(infill_report),
            "sheds_infilled": len(sheds),
            "guide_reference": "Thuztor Mapping Guide v0.2",
        }, indent=2)

    return RenderResult(
        landscape_path=landscape_path,
        vegetation_path=veg_path,
        spawn_map_path=spawn_path,
        preview_path=preview_path,
        buildings_geojson_path=buildings_path,
        meta_path=meta_path,
        width=proj.width,
        height=proj.height,
        cells_x=cells_x,
        cells_y=cells_y,
    )
