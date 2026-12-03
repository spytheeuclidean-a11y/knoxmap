"""The British layout: survey- and LiDAR-driven layout for Great Britain
(enabled by the "gb" regional profile in knoxbuild/regional.py).

When active (region "gb", 1 m per tile, True map generation, single-piece build),
Build hands this package a few of its steps. regional.py's GB profile stays in
charge of what a British house looks like; this works out from the survey where
each building and garden really is.

What Generate wrote is not touched: everything here is worked out again at each Build,
so turning regional architecture off (arch_style="off") builds the map as before.
"""
from __future__ import annotations

import os

import numpy as np
from PIL import Image

import knoxfiles
from generator import pz_colors as C

from ..areas import AreaIndex
from ..bitmaps import read_rgb, same_colour
from ..fences import mapped_fence_lines
from ..street_context import _road_weight
from ..structures import pack_loose
from . import gardens, lidar, placement, plots, rooms
from .mapdata import MapData

CARRIAGE = (C.MEDIUM_ASPHALT, C.DARKEST_ASPHALT, C.DARK_POTHOLE, C.LIGHT_POTHOLE)
RAIL = 8                 # street_context._road_weight's railway
SCALE_SLACK = 0.01       # the rules count a square as a metre


class Layout:
    """One map's British layout, for the length of a Build."""

    def __init__(self, data: MapData, heights):
        self.data = data
        self.heights = heights
        self.outlines = data.outlines()
        self.placed = None       # placement.Placed
        self.rail = None         # where the railway is, with the square round it
        self.plots = None        # plots.Plots
        self.job_feature: list[int] = []     # each of Build's jobs' building in the geojson

    def bng(self, poly):
        """A shape in the real map's tiles, in British National Grid metres."""
        from shapely.ops import transform
        return transform(lambda xs, ys: tuple(zip(*map(self.bng_point, xs, ys))), poly)

    def bng_point(self, x: float, y: float) -> tuple[float, float]:
        lat, lon = self.data.proj.to_latlon(x, y)
        return lidar.TO_BNG(lon, lat)


def start(out_dir: str, map_name: str, info: dict, geo: dict, proj, settings,
          region: str | None, hierarchy=None, should_stop=None, part_of_map: bool = False):
    """(this map's Layout, its buildings), or (None, `geo` as it was) when the active
    regional profile does not enable the survey layout."""
    from .. import regional
    if not regional.profile(region).survey_layout:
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
    ground = read_rgb(_ground(out_dir, map_name), crop=(proj.height, proj.width))
    carriage = np.any([same_colour(ground, c) for c in CARRIAGE], axis=0)
    layout.rail = _road_weight(out_dir, map_name, proj) >= RAIL
    geo, layout.placed = placement.place(layout, geo, carriage | layout.rail)
    layout.plots = plots.Plots(layout, geo, ground, hierarchy, AreaIndex.load(out_dir, map_name, proj))
    print(f"  garden plots        : {int(layout.plots.homes.sum())} homes'")
    return layout, geo


def plan_rooms(layout: Layout, geo: dict, jobs: list, sites) -> list:
    """Build's jobs, the shops and pubs among them marked for their own plans."""
    jobs, businesses = rooms.mark(layout, geo, jobs, sites)
    jobs, planned = rooms.plan(jobs)
    print(f"  businesses          : {businesses} shops and pubs, {planned} planned by the room solver")
    return jobs


def finish(layout: Layout, out_dir: str, map_name: str, bdir: str, rows: list, occupied,
           structures: list, pitches=None, should_stop=None) -> tuple[list, list, list]:
    """After Build's paths, drives and sports pitches: the gardens and the boundaries, laid on them.
    (the mapped fences left, ours as build_fences takes them, the lots of loose tiles)"""
    bmp, veg_bmp = (os.path.join(out_dir, f"{map_name}{s}.bmp") for s in ("", "_veg"))
    ground, veg = read_rgb(bmp).copy(), read_rgb(veg_bmp).copy()
    if pitches:                                   # no garden, nor a garden's fence, on one
        layout.plots.plot[pitches.mask] = 0
        layout.plots.closed |= pitches.mask
    placements = []
    taken = np.zeros(occupied.shape, bool)        # squares with a loose piece on them already
    for x, y, w, h, *_rest in structures:         # a porch, a carport
        taken[max(0, y):y + h, max(0, x):x + w] = True
    before = ground.copy()
    if gardens.ready():
        tiles, kinds = gardens.lay(layout.plots, rows, out_dir, occupied, ground, veg, taken, should_stop)
        placements += pack_loose(bdir, map_name, "gardens", tiles)
        print(f"gardens               : {sum(kinds.values())} laid out ("
              + ", ".join(f"{n} {k}" for k, n in kinds.most_common()) + ")")
    else:
        print("gardens               : lawn, OR-Tools is not installed")
    ours, hedged = plots.lay(layout.plots, before, veg)      # (a patio is no way through a fence)
    print(f"garden boundaries     : {len(ours)} runs of fence, {hedged} squares of hedge")
    knoxfiles.save(Image.fromarray(ground), bmp, format="BMP")
    knoxfiles.save(Image.fromarray(veg), veg_bmp, format="BMP")
    mapped = plots.mapped_lines(layout.plots, mapped_fence_lines(out_dir, map_name, layout.data.proj))
    return mapped, ours, placements


def _ground(out_dir: str, map_name: str) -> str:
    """The ground as Generate drew it, before any Build painted paths on it."""
    base = os.path.join(out_dir, f"{map_name}_ground_base.bmp")
    return base if os.path.exists(base) else os.path.join(out_dir, f"{map_name}.bmp")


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
