"""The map's OSM download, as it really is and as Generate drew it."""
from __future__ import annotations

import os

from shapely.geometry import Polygon
from shapely.ops import unary_union

from generator import osm
from generator.octilinear import replay
from generator.renderer import _is_polygon, classify


class MapData:
    """Every feature twice: where it is (`real`) and where the straightened or routed
    roads took it (`drawn`). Coordinates in tiles, through `proj`."""

    def __init__(self, out_dir: str, info: dict, map_name: str, proj):
        self.proj = proj
        cache = (os.path.join(out_dir, info["osm_cache"]) if info.get("osm_cache")
                 else osm.cache_path(out_dir, map_name))
        box = info.get("bbox") or {}
        wanted = (tuple(info["osm_bbox"]) if info.get("osm_bbox")
                  else tuple(box.get(k) for k in ("south", "west", "north", "east")))

        def load():
            feats = osm.load_cache(cache, wanted, filters=None) or []
            return osm.proposed_roads(feats, info.get("include_proposed_roads", 0))
        self.real = load()
        self.drawn = load()
        if info.get("straight_roads"):
            replay(self.drawn, proj, classify, _is_polygon, info, out_dir, map_name)

    def px(self, points) -> list[tuple[float, float]]:
        return [self.proj.to_px(lat, lon) for lat, lon in points]

    def rings(self, f) -> tuple[list, list]:
        """A feature's (outer, inner) rings, in tiles."""
        if f.kind == "way":
            return ([self.px(f.geometry)] if len(f.geometry) >= 4 else []), []
        rings = [(role, self.px(ring)) for role, ring in f.role_geoms if len(ring) >= 4]
        return [r for role, r in rings if role != "inner"], [r for role, r in rings if role == "inner"]

    def outlines(self) -> dict[str, Polygon]:
        """{OSM id: each mapped building's real outline in tiles, courtyards open}."""
        out = {}
        for f in self.real:
            if "building" not in f.tags or f.kind not in ("way", "relation"):
                continue
            outer, inner = self.rings(f)
            if not outer:
                continue
            shape = unary_union([Polygon(r).buffer(0) for r in outer])
            if inner:
                shape = shape.difference(unary_union([Polygon(r).buffer(0) for r in inner]))
            parts = [g for g in getattr(shape, "geoms", [shape]) if g.geom_type == "Polygon" and not g.is_empty]
            if parts:
                out[str(f.osm_id)] = max(parts, key=lambda g: g.area)
        return out
