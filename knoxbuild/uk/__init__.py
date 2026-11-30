"""The British layout: an optional extra for maps of Great Britain (Settings.uk_layout).

Off by default. On, and only on a map that is British (region "gb", knoxbuild/regional.py),
Build hands this package a few of its steps. regional.py's GB profile works by rule of
thumb on KnoxMap's own footprints and stays in charge of what a British house looks
like; this works out from the survey where each building and garden really is.

What Generate wrote is not touched: everything here is worked out again at each Build,
so the map comes back as it was when the setting is switched off.
"""
from __future__ import annotations

from . import lidar
from .mapdata import MapData

SCALE_SLACK = 0.01       # the rules count a square as a metre


class Layout:
    """One map's British layout, for the length of a Build."""

    def __init__(self, data: MapData, heights):
        self.data = data
        self.heights = heights
        self.outlines = data.outlines()

    def bng(self, poly):
        """A shape in the real map's tiles, in British National Grid metres."""
        from shapely.ops import transform
        return transform(lambda xs, ys: tuple(zip(*map(self.bng_point, xs, ys))), poly)

    def bng_point(self, x: float, y: float) -> tuple[float, float]:
        lat, lon = self.data.proj.to_latlon(x, y)
        return lidar.TO_BNG(lon, lat)


def start(out_dir: str, map_name: str, info: dict, geo: dict, proj, settings,
          region: str | None, should_stop=None, part_of_map: bool = False):
    """(this map's Layout, its buildings), or (None, `geo` as it was) when the British
    layout is not for it."""
    if not settings.uk_layout or region != "gb":
        return None, geo
    why = None
    if part_of_map:
        why = "the map is too big (it is built in parts)"
    elif abs(float(info["meters_per_tile"]) - 1.0) > SCALE_SLACK:
        why = "it needs 1 m per tile"
    elif not settings.true_map:
        why = "True map generation is off"
    elif settings.terrain_only:
        why = "the map has no buildings"
    data = MapData(out_dir, info, map_name, proj) if why is None else None
    if data is not None and not data.real:
        why = "there is no OpenStreetMap download beside the map"
    if why:
        print(f"British layout        : not used, {why}")
        return None, geo
    layout = Layout(data, lidar.heights(proj, should_stop))
    geo, counted = storeys(layout, geo)
    print("British layout        : on, " + (f"{counted} buildings' storeys from the LiDAR"
                                            if layout.heights else "no LiDAR here"))
    return layout, geo


def storeys(layout: Layout, geo: dict) -> tuple[dict, int]:
    """The buildings OSM gives no height given the LiDAR's: (the buildings, how many)."""
    if layout.heights is None:
        return geo, 0
    feats, n = [], 0
    for ft in geo["features"]:
        tags = ft.get("properties") or {}
        outline = layout.outlines.get(str(tags.get("osm_id")))
        if outline is not None and not any(tags.get(k) for k in ("building:levels", "height")):
            high = layout.heights.storeys(layout.bng(outline))
            if high:
                ft = {**ft, "properties": {**tags, "building:levels": str(high)}}
                n += 1
        feats.append(ft)
    return {**geo, "features": feats}, n
