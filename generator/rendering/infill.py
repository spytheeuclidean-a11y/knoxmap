"""Buildings for the gaps along a street that has buildings either side of them.

OpenStreetMap is traced by hand, so a high street can have its first six shops
drawn, the seventh missing and the next four drawn again. The generated map
then has a hole in the row where anyone can see a building belongs. This fills
those holes, and only those: it looks at what stands along each street, finds
a stretch of frontage with nothing on it between buildings that are there, and
puts buildings in it that are built like their neighbours.

What "like their neighbours" means is measured, not assumed, from the
buildings on either side of the gap:

    width      how much street each one takes up
    depth      how far back it goes
    set back   how far its front wall stands from the edge of the pavement
    kind       house, shop, flats ... and how many storeys

A street wall (shops standing on the pavement) is filled wall to wall; a row
of houses with gardens is filled with houses with a gap between. A lot is
dropped rather than squeezed in wherever it would touch a building, a road,
water, a park, a wood or the edge of the drawn map, and a stretch with a
building on neither side is left alone: this extends a street that is there, it
does not found a town. `houses_from_addresses` (buildings.py) and Overture
(generator/overture.py) are the other two ways a map gets buildings OSM does
not have; this one needs no data from anywhere.
"""
from __future__ import annotations

import os
import random
import statistics
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from ..osm import OSMFeature, classify
from .buildings import ADDRESS_AVOIDS_ROADS
from .geometry import _feature_coords_px, _is_polygon
from .landcover import WATERWAY_WIDTH_M
from .projection import Projector
from .roads import RU_COUNTRIES
from .widths import _sidewalk_width_m, _way_width_m, road_width_tiles

# Streets that get frontage looked at. Service lanes and drives do not: a
# building beside one is a shed or a back door, not a street front.
FRONTAGE_ROADS = ("road_major", "road_medium", "road_minor")

STEP_M = 2.0               # how often the frontage is looked at
REACH_BUILDING_M = 20.0    # a building this close behind the pavement fronts the street
REACH_M = 40.0             # how far back the probe looks for anything at all
MIN_DEPTH_M = 7.0          # less room than this and nothing fits
REAR_CLEAR_M = 2.5         # kept clear behind a new building

MIN_NEIGHBOUR_M2 = 40.0    # sheds and garages say nothing about the street
MIN_LOT_M = 5.0            # narrowest new building
MAX_LOT_M = 28.0           # widest; a longer gap is cut into more lots
SIDE_STEPS = 4             # stations of side gap a row is carried across
SIDE_GAP_M = 3.0           # between detached houses
EDGE_SLACK_M = 0.05        # so a side gap never rounds to under SIDE_GAP_M
                           # on its way through lat/lon and back
STREET_WALL_M = 3.5        # set back less than this and the row is a street wall
MAX_GAP_BOTH_M = 140.0     # longest gap filled with a building on both sides
MAX_GAP_ONE_M = 45.0       # and with one: the row is carried a little further
MAX_PER_GAP = 12
MAX_INFILL = 20000
FIRST_ID = -2_000_000_000  # below Overture's (generator/overture.py)

# What may be copied from a neighbour. Anything else beside the gap - a church,
# a school, a warehouse, a garage - does not say what stands next to it.
FILL_KINDS = {"yes", "house", "detached", "semidetached_house", "terrace",
              "residential", "apartments", "retail", "commercial", "office",
              "hotel", "dormitory", "mixed_use"}

# Ground that is not for building on, drawn as areas.
BLOCKING_AREAS = {"water", "pool", "park", "sports", "playground", "cemetery",
                  "wetland", "track", "parking", "plaza", "sand", "orchard",
                  "farmland", "pier", "breakwater", "drainage", "military",
                  "schoolyard", "worship_grounds",
                  "hospital_grounds", "pedestrian", "industrial", "railway"}
BLOCKING_VEGETATION = {"forest", "scrub"}
PATH_AVOID_CATS = {"railway", "footway", "cycleway", "path", "bridleway",
                   "steps", "pedestrian"}


def _polys(feat: OSMFeature, proj: Projector, scale: float):
    """A feature's outlines as shapely polygons in metres."""
    from shapely.geometry import Polygon

    out = []
    for ring in _feature_coords_px(feat, proj):
        if len(ring) < 3:
            continue
        poly = Polygon([(x * scale, y * scale) for x, y in ring])
        if not poly.is_valid:
            poly = poly.buffer(0)
        for part in getattr(poly, "geoms", [poly]):
            if part.geom_type == "Polygon" and part.area > 0:
                out.append(part)
    return out


CHOP_M = 200.0


def _chopped(geoms):
    """The same ground in pieces no bigger than CHOP_M across.

    A wood or a lake can have a thousand vertices and the extent of the map,
    and every probe that lands in its bounding box is tested against all of
    them: minutes on a county. In squares each test is against a few.
    """
    import numpy as np
    import shapely

    out = []
    for g in shapely.simplify(np.array(geoms, dtype=object), 0.5):
        x0, y0, x1, y1 = g.bounds
        if (x1 - x0 <= CHOP_M and y1 - y0 <= CHOP_M) or g.geom_type != "Polygon":
            out.append(g)
            continue
        shapely.prepare(g)
        cx, cy = (c.ravel() for c in np.meshgrid(
            np.arange(int(x0 // CHOP_M), int(x1 // CHOP_M) + 1),
            np.arange(int(y0 // CHOP_M), int(y1 // CHOP_M) + 1), indexing="ij"))
        squares = shapely.box(cx * CHOP_M, cy * CHOP_M, (cx + 1) * CHOP_M, (cy + 1) * CHOP_M)
        pieces = shapely.intersection(g, squares[shapely.intersects(g, squares)])
        out.extend(p for piece in pieces for p in getattr(piece, "geoms", [piece])
                   if p.geom_type == "Polygon" and not p.is_empty)
    return np.array(out, dtype=object)


class _Grid:
    """New lots, found again by where they are, so a lot is only checked
    against the ones near it."""
    CELL = 40.0

    def __init__(self):
        self.cells: dict[tuple[int, int], list] = {}

    def near(self, poly):
        x0, y0, x1, y1 = poly.bounds
        seen, out = set(), []
        for cx in range(int(x0 // self.CELL), int(x1 // self.CELL) + 1):
            for cy in range(int(y0 // self.CELL), int(y1 // self.CELL) + 1):
                for p in self.cells.get((cx, cy), ()):
                    if id(p) not in seen:
                        seen.add(id(p))
                        out.append(p)
        return out

    def add(self, poly):
        x0, y0, x1, y1 = poly.bounds
        for cx in range(int(x0 // self.CELL), int(x1 // self.CELL) + 1):
            for cy in range(int(y0 // self.CELL), int(y1 // self.CELL) + 1):
                self.cells.setdefault((cx, cy), []).append(poly)


def _side_scan(line, half_edge, sign, buildings, b_tree, hard_geoms, hard_tree):
    """Look along one side of a street, every STEP_M.

    Returns the stations (position, tangent, normal) and, for each, its state:
    ("B", building index, distance) where a building stands in front of it,
    ("E", free depth) where nothing does, and ("X",) where it is blocked.
    """
    import numpy as np
    import shapely

    length = line.length
    s = np.arange(STEP_M / 2, length, STEP_M)
    if len(s) < 3:
        return None
    pts = shapely.line_interpolate_point(line, s)
    ahead = shapely.line_interpolate_point(line, np.minimum(s + 1.0, length))
    behind = shapely.line_interpolate_point(line, np.maximum(s - 1.0, 0.0))
    px, py = shapely.get_x(pts), shapely.get_y(pts)
    tx = shapely.get_x(ahead) - shapely.get_x(behind)
    ty = shapely.get_y(ahead) - shapely.get_y(behind)
    norm = np.hypot(tx, ty)
    norm[norm == 0] = 1.0
    tx, ty = tx / norm, ty / norm
    nx, ny = -ty * sign, tx * sign            # out from the road, on this side
    ax, ay = px + nx * half_edge, py + ny * half_edge
    anchors = shapely.points(ax, ay)
    probes = shapely.linestrings(np.stack(
        [np.stack([ax, ay], axis=1),
         np.stack([ax + nx * REACH_M, ay + ny * REACH_M], axis=1)], axis=1))

    n = len(s)
    hard = np.full(n, REACH_M)
    if hard_tree is not None:
        pi, gi = hard_tree.query(probes, predicate="intersects")
        if len(pi):
            d = shapely.distance(anchors[pi], hard_geoms[gi])
            np.minimum.at(hard, pi, d)
    near_b = np.full(n, np.inf)
    which = np.full(n, -1)
    if b_tree is not None:
        pi, gi = b_tree.query(probes, predicate="intersects")
        if len(pi):
            d = shapely.distance(anchors[pi], buildings[gi])
            order = np.lexsort((d, pi))
            pi, gi, d = pi[order], gi[order], d[order]
            first = np.unique(pi, return_index=True)[1]
            near_b[pi[first]] = d[first]
            which[pi[first]] = gi[first]
    return {"s": s, "x": px, "y": py, "tx": tx, "ty": ty, "nx": nx, "ny": ny,
            "ax": ax, "ay": ay, "hard": hard, "near_b": near_b, "which": which}


def _states(scan):
    """B (built on), E (free, with room), X (no room) for each station."""
    out = []
    for hard, nb in zip(scan["hard"], scan["near_b"]):
        if nb <= REACH_BUILDING_M and nb < hard:
            out.append("B")
        elif min(hard, nb) < MIN_DEPTH_M:
            out.append("X")
        else:
            out.append("E")
    return out


def _neighbours(scan, states, i, step, info, limit=3):
    """The buildings (up to `limit`) in the unbroken stretch of built frontage
    that starts next to station `i` and goes in direction `step`, and whether
    that stretch is more than one building: a row joined wall to wall."""
    seen: list[int] = []
    joined = False
    j = i
    while 0 <= j < len(states):
        if states[j] != "B":
            # The side gap between two detached houses is not the end of the
            # row: step over it to the next building.
            k = j
            while (0 <= k < len(states) and states[k] != "B"
                   and abs(k - j) <= SIDE_STEPS):
                k += step
            if not (0 <= k < len(states) and states[k] == "B" and seen):
                break
            j = k
            continue
        b = int(scan["which"][j])
        if b not in seen:
            if len(seen) == limit:
                break
            if seen and states[j - step] == "B":
                joined = True       # wall to wall, no gap between
            seen.append(b)
        j += step
    return ([info[b] for b in seen
             if info[b] and info[b]["area"] >= MIN_NEIGHBOUR_M2], joined)


NOTCH_FILL = (0.55, 0.93)   # of its box: less is not a house, more is a rectangle
NOTCH_AXIS_DEGREES = 8.0    # how true to the street its walls must run
MAX_OUTLINE_CORNERS = 12


def _outline(poly, frame):
    """A neighbour's outline as corners in 0..1 along the street and out from
    it, if it is a notched box - an L, a T, a house with a wing - with every
    wall running along or across the street. None for a plain box or anything
    else, so only a shape a row really has is copied."""
    import math

    ox, oy, tx, ty, nx, ny = frame
    ring = list(poly.simplify(0.6).exterior.coords)[:-1]
    pts = [((x - ox) * tx + (y - oy) * ty, (x - ox) * nx + (y - oy) * ny) for x, y in ring]
    u0, u1 = min(p[0] for p in pts), max(p[0] for p in pts)
    v0, v1 = min(p[1] for p in pts), max(p[1] for p in pts)
    w, d = u1 - u0, v1 - v0
    if w < MIN_LOT_M or d < MIN_DEPTH_M:
        return None
    if not NOTCH_FILL[0] <= poly.area / (w * d) <= NOTCH_FILL[1]:
        return None
    if not 6 <= len(pts) <= MAX_OUTLINE_CORNERS:
        return None          # a box has four corners; a notched one at least six
    for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
        angle = abs(math.degrees(math.atan2(by - ay, bx - ax))) % 90
        if min(angle, 90 - angle) > NOTCH_AXIS_DEGREES:
            return None
    return [((u - u0) / w, (v - v0) / d) for u, v in pts]


def _describe(scan, states, bi, poly, tags):
    """How one neighbouring building sits on the street: the metres of
    frontage it takes up, how deep it is, how far back it stands."""
    idx = [k for k, (st, w) in enumerate(zip(states, scan["which"]))
           if st == "B" and int(w) == bi]
    if not idx:
        return None
    width = (idx[-1] - idx[0] + 1) * STEP_M
    k = idx[len(idx) // 2]
    nx, ny = scan["nx"][k], scan["ny"][k]
    tx, ty = scan["tx"][k], scan["ty"][k]
    ox, oy = scan["ax"][k], scan["ay"][k]
    proj_d = [(x - ox) * nx + (y - oy) * ny for x, y in poly.exterior.coords]
    # Where its side walls are along the street. The stations are STEP_M
    # apart, so one can land on a side wall and fall either way by rounding;
    # a gap is measured from these instead.
    proj_s = [(x - ox) * tx + (y - oy) * ty for x, y in poly.exterior.coords]
    return {"width": width, "depth": max(proj_d) - min(proj_d),
            "shape": _outline(poly, (ox, oy, tx, ty, nx, ny)),
            "setback": max(0.0, min(proj_d)), "area": poly.area,
            "s_lo": scan["s"][k] + min(proj_s), "s_hi": scan["s"][k] + max(proj_s),
            "kind": (tags.get("building") or "yes").lower(),
            "levels": tags.get("building:levels")}


def _modal_kind(near):
    kinds = Counter(n["kind"] for n in near)
    return max(kinds, key=lambda k: (kinds[k], k != "yes"))


def _levels(near):
    vals = []
    for n in near:
        try:
            v = int(float(str(n["levels"]).split(";")[0]))
        except (TypeError, ValueError):
            continue
        if 0 < v < 60:
            vals.append(v)
    return str(int(round(statistics.median(vals)))) if vals else None


def _neighbour_gap(left, right) -> float:
    """Median side gap between adjacent neighbours on the same street."""
    gaps: list[float] = []
    for side in (left, right):
        ordered = sorted((n for n in side if "s_lo" in n and "s_hi" in n),
                         key=lambda n: n["s_lo"])
        for a, b in zip(ordered, ordered[1:]):
            g = b["s_lo"] - a["s_hi"]
            if 0.5 < g <= 20.0:
                gaps.append(g)
    if not gaps:
        return SIDE_GAP_M
    return min(max(statistics.median(gaps), SIDE_GAP_M), 14.0)


class _Lot(list):
    """A lot's four corners, as a plain list, with the street's tangent and
    outward normal where it stands and the outline of the neighbour it copies."""
    t = n = template = None


MANSION_LOT_M2 = 400       # square metres of lot from which a neighbour's wings are copied
SNAP_DEGREES = 8.0        # a lot this near the tile axes is turned square to them
MIN_SIDE_TILES = 4         # the build refuses a building with less than this
                           # on its short side: a 3x4 shed has nowhere for a door
MIN_AREA_TILES = 16        # and one of fewer tiles (footprint.MIN_TILES)


def _squared(corners, k):
    """A lot laid out along a street, as a rectangle on the tile axes.

    Roads are on the game's lattice, so a street runs at a multiple of 45
    degrees, and a lot at 45 degrees is drawn as a staircase: its walls are
    steps and its exterior is all corners. A lot within SNAP_DEGREES of an axis
    is turned square to it about its middle. A lot further off is replaced by
    the biggest rectangle on the axes that fits inside it, which gives up some
    of its ground to keep a straight wall. None when what is left is smaller
    than a building the build would accept (MIN_SIDE_TILES, MIN_AREA_TILES).
    """
    import math

    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = corners
    cx, cy = (x0 + x2) / 2, (y0 + y2) / 2
    w = math.hypot(x1 - x0, y1 - y0)
    d = math.hypot(x3 - x0, y3 - y0)
    heading = math.atan2(y1 - y0, x1 - x0)
    angle = heading % (math.pi / 2)
    dev = min(angle, math.pi / 2 - angle)
    # half the lot's extent along the x axis, and along y: its width lies along
    # whichever it is nearer
    near_x = abs(math.cos(heading)) >= abs(math.sin(heading))
    p, q = (w / 2, d / 2) if near_x else (d / 2, w / 2)
    if math.degrees(dev) <= SNAP_DEGREES:
        a, b = p, q
    else:
        c, sn = math.cos(dev), math.sin(dev)
        t = min(p / (p * c + q * sn), q / (p * sn + q * c))
        a, b = p * t, q * t
    if min(a, b) * 2 < MIN_SIDE_TILES * k or 4 * a * b < MIN_AREA_TILES * k * k:
        return None
    return [(cx - a, cy - b), (cx + a, cy - b), (cx + a, cy + b), (cx - a, cy + b)]


def _note(report, reason):
    """Count `reason` in `report` (a Counter, or None for no report) and return
    [] so a drop point can say why and give up in one line."""
    if report is not None:
        report[reason] += 1
    return []


TRIM_STEPS = (0.15, 0.3, 0.45)   # of a side, taken off a lot that would not clear


def _trimmed(box, k):
    """Smaller boxes inside `box`, biggest first, with one or two of its sides
    pulled in: for a lot that runs into a corner, a neighbour or the side
    street, so the row is carried up to it instead of stopping short."""
    (x0, y0), (_, _), (x1, y1), (_, _) = box
    w, h = x1 - x0, y1 - y0
    out = []
    steps = (0.0,) + TRIM_STEPS
    for lo_x in steps:
        for hi_x in steps:
            for lo_y in steps:
                for hi_y in steps:
                    if (lo_x > 0) + (hi_x > 0) + (lo_y > 0) + (hi_y > 0) not in (1, 2):
                        continue
                    ax0, ax1 = x0 + w * lo_x, x1 - w * hi_x
                    ay0, ay1 = y0 + h * lo_y, y1 - h * hi_y
                    cw, ch = ax1 - ax0, ay1 - ay0
                    if min(cw, ch) < MIN_SIDE_TILES * k or cw * ch < MIN_AREA_TILES * k * k:
                        continue
                    out.append((cw * ch, [(ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1)]))
    out.sort(key=lambda c: -c[0])
    return [c for _, c in out]


def _shaped(box, t, n, template, k):
    """`box` (on the tile axes) with the neighbour's outline copied into it, the
    template's along-the-street axis on the axis the street runs nearest to and
    its out-from-the-street axis facing away from the road. None if the copy
    is not a building the build would accept."""
    from shapely.geometry import Polygon

    (x0, y0), (_, _), (x1, y1), (_, _) = box
    cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    if abs(n[0]) >= abs(n[1]):
        v = (1 if n[0] >= 0 else -1, 0)
        u = (0, 1 if t[1] >= 0 else -1)
        hu, hv = b, a
    else:
        v = (0, 1 if n[1] >= 0 else -1)
        u = (1 if t[0] >= 0 else -1, 0)
        hu, hv = a, b
    pts = [(cx + u[0] * (uu - 0.5) * 2 * hu + v[0] * (vv - 0.5) * 2 * hv,
            cy + u[1] * (uu - 0.5) * 2 * hu + v[1] * (vv - 0.5) * 2 * hv)
           for uu, vv in template]
    poly = Polygon(pts)
    if not poly.is_valid or poly.area < MIN_AREA_TILES * k * k:
        return None
    return pts


def _lots_for_gap(scan, i0, i1, left, right, hard_free, joined=False,
                  lo=None, hi=None, extend_ends=True, report=None):
    """Footprints (as lists of four metre corners) for the free frontage
    between stations i0 and i1, built like the buildings beside it.

    `joined` says the row beside it stands wall to wall; `lo` and `hi` are
    the side walls of the buildings at either end, along the street, where
    there are any. `report`, a Counter, is told why a gap or a lot was not filled."""
    near = left + right
    # One side only is a row carried on, and a row is two buildings at least;
    # a lone house in the country does not found a street.
    if not near or (not (left and right) and (not extend_ends or len(near) < 2)):
        return _note(report, "gap: only one building beside it, so not a row")
    kinds = {n["kind"] for n in near}
    if not kinds <= FILL_KINDS:
        return _note(report, "gap: beside a church, school, garage or the like")
    width = statistics.median(n["width"] for n in near)
    depth = statistics.median(n["depth"] for n in near)
    setback = statistics.median(n["setback"] for n in near)
    # Close to the pavement is not enough: detached houses can stand there
    # too, and a hole in their row gets their side gaps, not a terrace.
    wall = setback <= STREET_WALL_M and joined
    gap = 0.0 if wall else _neighbour_gap(left, right)

    length = (i1 - i0 + 1) * STEP_M
    both = bool(left and right)
    limit = min(MAX_GAP_BOTH_M, max(40.0, 10 * width)) if both else \
        min(MAX_GAP_ONE_M, max(20.0, 2.5 * width))
    if length < MIN_LOT_M:
        return _note(report, "gap: too short for a building")
    if length > limit:
        if not extend_ends:
            return _note(report, "gap: too long to fill (row ends are not extended)")
        # Too long to fill whole: carry the row on from each neighbour as far
        # as a row is carried (half the limit from each end when both stand),
        # and leave the middle as it is.
        reach = int((limit / 2 if both else limit) // STEP_M)
        done = []
        for part in ((i0, i0 + reach - 1, left, [], lo, None) if left else None,
                     (i1 - reach + 1, i1, [], right, None, hi) if right else None):
            if part is None or reach < 1:
                continue
            got = _lots_for_gap(scan, part[0], part[1], part[2], part[3],
                                hard_free, joined, part[4], part[5], extend_ends, report)
            if got:
                done.append(got)
        if not done:
            return _note(report, "gap: too long to fill, and nothing fits at its ends")
        return ([lot for g in done for lot in g[0]], done[0][1], done[0][2])

    # The pavement edge of the gap; ends against a neighbour keep a garden's
    # width from it, ends against a road or nothing keep a little less.
    inset_l = 0.4 if wall else (gap + EDGE_SLACK_M if left else 1.5)
    inset_r = 0.4 if wall else (gap + EDGE_SLACK_M if right else 1.5)
    # A neighbour's wall is trusted only within a station of the gap's end:
    # that is the rounding it is there to settle. Further off, the building
    # meets the street at a corner - a bend, a slanted outline - and its wall
    # can lie twenty metres past the gap.
    edge0, edge1 = i0 * STEP_M, (i1 + 1) * STEP_M
    if lo is not None and abs(lo - edge0) <= STEP_M:
        edge0 = lo
    if hi is not None and abs(hi - edge1) <= STEP_M:
        edge1 = hi
    start = edge0 + inset_l
    end = edge1 - inset_r
    span = end - start
    if span < MIN_LOT_M:
        return _note(report, "gap: no room between the buildings beside it")

    target = min(max(width, 6.0), MAX_LOT_M)
    # Room for a building about as wide as its neighbours or it is a yard, not
    # a gap: the garden between two houses is not a house that was not drawn.
    if span < 0.7 * target:
        return _note(report, "gap: a yard between two houses, not a missing house")
    n = max(1, int(round((span + gap) / (target + gap))))
    n = min(n, MAX_PER_GAP)
    while n > 1 and (span - (n - 1) * gap) / n < MIN_LOT_M:
        n -= 1
    while (span - (n - 1) * gap) / n > MAX_LOT_M and n < MAX_PER_GAP:
        n += 1
    bw = (span - (n - 1) * gap) / n
    if bw < MIN_LOT_M:
        return _note(report, "gap: lots would be too narrow")

    out = []
    for k in range(n):
        a = start + k * (bw + gap)
        b = a + bw
        # which stations this lot spans, for the room behind it and the angle
        k0 = min(max(i0, int(a // STEP_M)), i1)
        k1 = max(min(i1, int(b // STEP_M)), k0)
        room = min(hard_free[k0:k1 + 1])
        lot_w = bw
        lot_setback = setback
        lot_shift = 0.0
        d = min(depth, room - lot_setback - REAR_CLEAR_M)
        if not wall:
            rng = random.Random(
                f"{round(scan['ax'][i0], 1)}:{round(scan['ay'][i0], 1)}:{k}")
            lot_w = max(MIN_LOT_M, bw * rng.uniform(0.88, 1.0))
            lot_setback = max(0.3, setback + rng.uniform(-0.7, 0.7))
            d = min(depth * rng.uniform(0.90, 1.08),
                    room - lot_setback - REAR_CLEAR_M)
            lot_shift = (bw - lot_w) * rng.uniform(-0.4, 0.4)
        if d < MIN_DEPTH_M:
            _note(report, "lot: too shallow, a road, water or building close behind")
            continue
        mid = min(max(int(((a + b) / 2) // STEP_M), i0), i1)
        tx, ty = scan["tx"][mid], scan["ty"][mid]
        nx, ny = scan["nx"][mid], scan["ny"][mid]
        # the pavement point opposite the lot's middle
        off = (a + b) / 2 + lot_shift - scan["s"][mid]
        cx = scan["ax"][mid] + tx * off
        cy = scan["ay"][mid] + ty * off
        cx += nx * (max(lot_setback, 0.3) + d / 2)
        cy += ny * (max(lot_setback, 0.3) + d / 2)
        hw, hd = lot_w / 2, d / 2
        lot = _Lot([(cx - tx * hw - nx * hd, cy - ty * hw - ny * hd),
                    (cx + tx * hw - nx * hd, cy + ty * hw - ny * hd),
                    (cx + tx * hw + nx * hd, cy + ty * hw + ny * hd),
                    (cx - tx * hw + nx * hd, cy - ty * hw + ny * hd)])
        lot.t, lot.n = (float(tx), float(ty)), (float(nx), float(ny))
        # Houses are boxes, mostly: a gap in a row of Ls gets a box. Only a lot
        # big enough for a mansion copies its neighbour's wings; a street wall
        # is filled wall to wall whatever its neighbours' wings.
        if not wall and lot_w * d >= MANSION_LOT_M2:
            lot.template = next((n_["shape"] for n_ in near if n_.get("shape")), None)
        out.append(lot)
    return out, _modal_kind(near), _levels(near)


def _world(buckets: dict, vegetation_feats: list, building_feats: list,
           proj: Projector, ground: tuple | None = None):
    """What stands, what cannot be built on and which streets are looked along,
    or None when there is nothing to look at. `ground` is `_ground` for the same
    map, when it is already to hand."""
    import numpy as np
    from shapely.strtree import STRtree

    k = proj.meters_per_tile

    # Everything already standing.
    b_polys, b_tags = [], []
    for f in building_feats:
        for poly in _polys(f, proj, k):
            b_polys.append(poly)
            b_tags.append(f.tags)
    if not b_polys:
        return None
    b_geoms = np.array(b_polys, dtype=object)
    b_tree = STRtree(b_geoms)
    hard_geoms, hard_tree, fronts = ground or _ground(buckets, vegetation_feats, proj)
    if not fronts:
        return None

    return (k, b_polys, b_tags, b_geoms, b_tree, hard_geoms, hard_tree, fronts)


def _ground(buckets: dict, vegetation_feats: list, proj: Projector) -> tuple:
    """(what cannot be built on, a tree of it, the streets looked along): the
    half of `_world` no new building changes, so the passes can share it."""
    from shapely.geometry import LineString
    from shapely.strtree import STRtree

    k = proj.meters_per_tile
    # Everything a building cannot stand on: the roads' own width and pavement
    # (every kind of street, not only the ones looked along), railways, water,
    # parks and woods.
    hard: list = []
    fronts = []
    # In one order: a set of names comes out in another each run, and the streets
    # filled first decide what fits beside them, so no two runs made one town.
    for cat in sorted(ADDRESS_AVOIDS_ROADS | PATH_AVOID_CATS):
        for f in buckets.get(cat, []):
            if _is_polygon(f):
                continue
            # As wide as the road is drawn, which is never under the game's own
            # minimum (road_width_tiles), not as wide as the street really is:
            # a lot that cleared the real road stood on the tiles of the drawn one.
            half = road_width_tiles(f, cat, k, extra_m=_sidewalk_width_m(f, cat)) * k / 2
            for ring in _feature_coords_px(f, proj):
                if len(ring) < 2:
                    continue
                line = LineString([(x * k, y * k) for x, y in ring])
                if line.length < 0.5:
                    continue
                hard.append(line.buffer(half, cap_style="flat"))
                if (cat in FRONTAGE_ROADS and line.length >= 3 * STEP_M
                        and not f.tags.get("bridge") and not f.tags.get("tunnel")
                        and f.tags.get("access") != "private"):
                    fronts.append((line, half))
    for cat in sorted(BLOCKING_AREAS):
        for f in buckets.get(cat, []):
            if _is_polygon(f):
                hard.extend(_polys(f, proj, k))
            elif cat == "water":
                reach = WATERWAY_WIDTH_M.get(f.tags.get("waterway"), 3.0) / 2 + 1
                for ring in _feature_coords_px(f, proj):
                    if len(ring) >= 2:
                        hard.append(LineString([(x * k, y * k) for x, y in ring]).buffer(reach))
    for f in vegetation_feats:
        if _is_polygon(f) and classify(f.tags, True) in BLOCKING_VEGETATION:
            hard.extend(_polys(f, proj, k))
    hard_geoms = _chopped(hard) if hard else None
    hard_tree = STRtree(hard_geoms) if hard else None
    return hard_geoms, hard_tree, fronts


def _infill_frontage(buckets: dict, vegetation_feats: list, building_feats: list,
                     proj: Projector, clip=None,
                     extend_ends: bool = True,
                     report: Counter | None = None,
                     ground: tuple | None = None) -> list[OSMFeature]:
    """New buildings for the gaps along streets. See the module docstring.

    `report` is filled with why gaps and lots were left empty ("gap: ...",
    "lot: ...") and how many were made, trimmed and shaped, so a hole that is
    still there can be explained."""
    from shapely.geometry import Polygon

    from .projection import _inside

    world = _world(buckets, vegetation_feats, building_feats, proj, ground)
    if world is None:
        return []
    k, b_polys, b_tags, b_geoms, b_tree, hard_geoms, hard_tree, fronts = world

    width_m, height_m = proj.width * k, proj.height * k
    grid = _Grid()
    made: list[OSMFeature] = []
    ident = FIRST_ID

    # What lies along each side of each street does not depend on what is put
    # in the gaps, so threads look ahead: it is mostly shapely's work.
    def look(side):
        (line, half), sign = side
        return _side_scan(line, half + 0.3, sign, b_geoms, b_tree, hard_geoms, hard_tree)

    with ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
        for scan in pool.map(look, [(front, sign) for front in fronts for sign in (1, -1)]):
            if len(made) >= MAX_INFILL:
                break
            if scan is None:
                continue
            states = _states(scan)
            if "E" not in states or "B" not in states:
                continue
            info: dict[int, dict | None] = {}
            for bi in {int(w) for st, w in zip(states, scan["which"]) if st == "B"}:
                info[bi] = _describe(scan, states, bi, b_polys[bi], b_tags[bi])
            free = [min(h, nb) for h, nb in zip(scan["hard"], scan["near_b"])]

            i = 0
            while i < len(states):
                if states[i] != "E":
                    i += 1
                    continue
                j = i
                while j + 1 < len(states) and states[j + 1] == "E":
                    j += 1
                left, joined_l = (_neighbours(scan, states, i - 1, -1, info)
                                  if i > 0 else ([], False))
                right, joined_r = (_neighbours(scan, states, j + 1, 1, info)
                                   if j + 1 < len(states) else ([], False))
                # the side walls of the buildings at either end of the gap
                end_l = info.get(int(scan["which"][i - 1])) if i > 0 else None
                end_r = info.get(int(scan["which"][j + 1])) if j + 1 < len(states) else None
                lo = end_l["s_hi"] if end_l and states[i - 1] == "B" else None
                hi = end_r["s_lo"] if end_r and states[j + 1] == "B" else None
                run = (i, j)
                i = j + 1
                if not (left or right):
                    _note(report, "gap: no building on either side")
                    continue
                got = _lots_for_gap(scan, run[0], run[1], left, right, free,
                                    joined_l or joined_r, lo, hi, extend_ends, report)
                if not got:
                    continue
                lots, kind, levels = got
                def clear(cand):
                    """(the polygon of `cand`, None) if it stands on free ground,
                    else (None, why not)."""
                    poly = Polygon(cand)
                    if not poly.is_valid or poly.is_empty:
                        return None, "lot: not a valid shape"
                    x0, y0, x1, y1 = poly.bounds
                    if x0 < 0 or y0 < 0 or x1 > width_m or y1 > height_m:
                        return None, "lot: off the edge of the map"
                    core = poly.buffer(-0.4)
                    if core.is_empty:
                        return None, "lot: not a valid shape"
                    if b_tree.query(core, predicate="intersects").size:
                        return None, "lot: would stand on a building"
                    if hard_tree is not None and hard_tree.query(core, predicate="intersects").size:
                        return None, "lot: would stand on a road, water, a park or a wood"
                    if any(core.intersects(p) for p in grid.near(poly)):
                        return None, "lot: would stand on another new building"
                    return poly, None

                for lot in lots:
                    box = _squared(lot, k)
                    if box is None:
                        _note(report, "lot: too small to build once squared to the tile grid")
                        continue
                    # As drawn if it clears; else the biggest of its trims that
                    # does, which carries the row up to a corner, a neighbour
                    # or the side street.
                    poly = corners = None
                    first_why = None
                    for n_cand, cand in enumerate([box] + _trimmed(box, k)):
                        poly, why = clear(cand)
                        if n_cand == 0:
                            first_why = why
                        if poly is not None:
                            corners = cand
                            if n_cand:
                                _note(report, "lot: trimmed to fit")
                            break
                    if corners is None:
                        _note(report, first_why)
                        continue
                    if lot.template and lot.t:
                        copy = _shaped(corners, lot.t, lot.n, lot.template, k)
                        # only ever less ground than the box it was cut from
                        if copy is not None and Polygon(copy).within(poly.buffer(1e-6)):
                            corners, poly = copy, Polygon(copy)
                            _note(report, "lot: outline copied from a neighbour")
                    tags = {"building": kind}
                    if levels:
                        tags["building:levels"] = levels
                    feat = OSMFeature(
                        osm_id=ident, kind="way", tags=tags,
                        geometry=[proj.to_latlon(x / k, y / k)
                                  for x, y in corners + [corners[0]]])
                    if clip is not None and not _inside(feat, proj, clip):
                        _note(report, "lot: outside the area being made")
                        continue
                    grid.add(poly)
                    made.append(feat)
                    _note(report, "lot: made")
                    ident -= 1
    return made


def _report_lines(report: Counter) -> list[str]:
    """A report as lines for a log: the makings first, then the reasons, most
    common first."""
    if not report:
        return []
    made = [(r, n) for r, n in report.items() if r in KEPT]
    left = sorted(((r, n) for r, n in report.items() if r not in KEPT), key=lambda rn: -rn[1])
    return [f"  {n:>6}  {r}" for r, n in made + left]


# What a report counts that did not leave something out.
KEPT = {"lot: made", "lot: trimmed to fit", "lot: outline copied from a neighbour"}


# Buildings that came from a footprint file (Microsoft, Overture) are drawn by a
# machine that knows nothing of the roads, and the roads have since been moved
# onto the game's 45-degree lattice, so some stand right across one. The build
# moves a footprint off the road where it can (footprint._clear_of) and refuses
# one that is still more than ROAD_SHARE_MAX road; here the ones that cannot be
# moved out are dropped up front, while the roads are still lines with a width.
# Overture's and Microsoft's (generator/overture.FIRST_ID down), not the
# infill's below them nor the drawn ones above (-1 down, knoxbuild/build.py
# _is_user_drawn): a house drawn across a road is the mapper's to keep.
GAP_FILL_IDS = (-2 * 10**9, -10**9 + 1)
ROAD_DROP_SHARE = 0.5              # of its own area on a carriageway


def _drop_on_roads(buckets: dict, building_feats: list, proj: Projector
                   ) -> tuple[list, int]:
    """`building_feats` without the footprint-file buildings that are mostly on
    a carriageway, and how many were dropped."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from shapely.strtree import STRtree

    k = proj.meters_per_tile
    lo, hi = GAP_FILL_IDS
    candidates = [f for f in building_feats
                  if isinstance(f.osm_id, int) and lo < f.osm_id < hi]
    if not candidates:
        return building_feats, 0
    roads = []
    for cat in ADDRESS_AVOIDS_ROADS:
        for f in buckets.get(cat, []):
            if _is_polygon(f):
                continue
            half = _way_width_m(f, cat) / 2
            for ring in _feature_coords_px(f, proj):
                if len(ring) >= 2:
                    line = LineString([(x * k, y * k) for x, y in ring])
                    if line.length >= 0.5:
                        roads.append(line.buffer(half, cap_style="flat"))
    if not roads:
        return building_feats, 0
    tree = STRtree(roads)
    gone: set[int] = set()
    for f in candidates:
        for poly in _polys(f, proj, k):
            hits = tree.query(poly, predicate="intersects")
            if not hits.size:
                continue
            on_road = poly.intersection(unary_union([roads[i] for i in hits])).area
            if on_road > ROAD_DROP_SHARE * poly.area:
                gone.add(id(f))
                break
    if not gone:
        return building_feats, 0
    return [f for f in building_feats if id(f) not in gone], len(gone)


# Sheds and garages behind the houses along a street: what a yard has in it.
SHED_HOUSE_KINDS = {"house", "detached", "semidetached_house", "residential", "yes"}
SHED_HOUSE_M2 = (70.0, 300.0)   # smaller is a shed already, bigger is not a house
SHED_NEAR_STREET_M = 30.0       # a house this close to a street stands on it
SHED_SHARE = 35                 # per cent of the houses that have one
SHED_SIZE_M = ((3.0, 6.0), (3.0, 5.0))    # across, deep
SHED_SETBACKS = (6, 5, 4)       # preferred to minimum clearance, in tiles at 1 m/tile
SHED_CLEAR_M = 3.0              # kept clear of any outbuilding already there
MAX_SHEDS = 20000
# A British back garden is a long narrow strip with a small shed at the far
# end of it (docs/REGIONAL_PROFILES.md, GB step 4). Terraced houses stand on
# 40-60 m2, so the smallest house that gets one comes down from 70 m2, and the
# shed stays inside the house's own width: the strip is the garden.
GB_SHED_HOUSE_M2 = (35.0, 300.0)
GB_SHED_SHARE = 50
GB_SHED_SIZE_M = ((2.0, 3.0), (2.0, 3.0))
GB_SHED_SETBACKS = (11, 9, 7)
# A Russian plot has a bigger outbuilding well back from the house, on most
# plots, from the smallest houses up (spec step 4).
RU_SHED_HOUSE_M2 = (35.0, 300.0)
RU_SHED_SHARE = 70
RU_SHED_SIZE_M = ((3.0, 5.0), (3.0, 4.0))
RU_SHED_BACK_M = (8, 14)         # nearest and furthest behind the house, in metres
RU_SHED_SETBACKS = (RU_SHED_BACK_M[1], sum(RU_SHED_BACK_M) // 2, RU_SHED_BACK_M[0])


def _back_sheds(buckets: dict, vegetation_feats: list, building_feats: list,
                proj: Projector, clip=None, country: str | None = None,
                ground: tuple | None = None) -> list[OSMFeature]:
    """A shed or garage behind some of the houses on each street.

    Only where there is room: nothing on it, nothing within SHED_CLEAR_M of it
    that is a building already, no road, water, park or wood. Which houses get
    one is a function of where they stand, so the same map comes out the same.
    In Great Britain (`country` "GB") a small shed at the end of the garden;
    in Russia, Belarus and Kazakhstan a bigger one, well back on most plots.
    """
    british = country == "GB"
    in_metres = country in RU_COUNTRIES       # RU setbacks are metres; the others tiles at 1 m/tile
    if in_metres:
        house_m2, share, size_m, setbacks = (RU_SHED_HOUSE_M2, RU_SHED_SHARE,
                                             RU_SHED_SIZE_M, RU_SHED_SETBACKS)
    else:
        house_m2 = GB_SHED_HOUSE_M2 if british else SHED_HOUSE_M2
        share = GB_SHED_SHARE if british else SHED_SHARE
        size_m = GB_SHED_SIZE_M if british else SHED_SIZE_M
        setbacks = GB_SHED_SETBACKS if british else SHED_SETBACKS
    import numpy as np
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree

    from .projection import _inside

    world = _world(buckets, vegetation_feats, building_feats, proj, ground)
    if world is None:
        return []
    k, b_polys, b_tags, b_geoms, b_tree, hard_geoms, hard_tree, fronts = world
    lines = np.array([line for line, _half in fronts], dtype=object)
    line_tree = STRtree(lines)
    width_m, height_m = proj.width * k, proj.height * k
    grid = _Grid()
    made: list[OSMFeature] = []
    ident = FIRST_ID - MAX_INFILL - 1      # below the lots' ids

    for me, (poly, tags) in enumerate(zip(b_polys, b_tags)):
        if len(made) >= MAX_SHEDS:
            break
        if (tags.get("building") or "yes").lower() not in SHED_HOUSE_KINDS:
            continue
        if not house_m2[0] <= poly.area <= house_m2[1]:
            continue
        c = poly.centroid
        # which way is the street, and which way is back
        near = line_tree.nearest(c)
        line = lines[near]
        at = line.interpolate(line.project(c))
        dx, dy = c.x - at.x, c.y - at.y
        dist = (dx * dx + dy * dy) ** 0.5
        if dist == 0 or dist - 0.5 * poly.length / 4 > SHED_NEAR_STREET_M:
            continue
        nx, ny = dx / dist, dy / dist
        tx, ty = -ny, nx
        # a function of the house's place: 35% of them, and the shape
        h = (int(c.x * 10) * 73856093) ^ (int(c.y * 10) * 19349663)
        if h % 100 >= share:
            continue
        r1, r2, r3 = (h >> 7) % 100 / 100, (h >> 14) % 100 / 100, (h >> 21) % 100 / 100
        w = size_m[0][0] + r1 * (size_m[0][1] - size_m[0][0])
        d = size_m[1][0] + r2 * (size_m[1][1] - size_m[1][0])
        back = max((x - c.x) * nx + (y - c.y) * ny for x, y in poly.exterior.coords)
        if british:
            # Inside the house's own width, which is its garden's.
            along = [(x - c.x) * tx + (y - c.y) * ty for x, y in poly.exterior.coords]
            side = (r3 - 0.5) * max(0.0, min(-min(along), max(along)) * 2 - w)
        else:
            side = (r3 - 0.5) * min(poly.length / 4, 8.0)
        # Allow for the house and shed footprints snapping to the tile grid.
        # On coarse maps keep the clearance in tiles, so it cannot shrink to a single tile.
        for setback in setbacks:
            depth = back + (setback if in_metres else setback * max(1.0, k))
            x = c.x + nx * depth + tx * side
            y = c.y + ny * depth + ty * side
            corners = [(x - tx * w / 2, y - ty * w / 2),
                       (x + tx * w / 2, y + ty * w / 2),
                       (x + tx * w / 2 + nx * d, y + ty * w / 2 + ny * d),
                       (x - tx * w / 2 + nx * d, y - ty * w / 2 + ny * d)]
            shed = Polygon(corners)
            x0, y0, x1, y1 = shed.bounds
            if x0 < 0 or y0 < 0 or x1 > width_m or y1 > height_m:
                continue
            if any(i != me for i in b_tree.query(shed.buffer(SHED_CLEAR_M),
                                                 predicate="intersects")):
                continue
            if hard_tree is not None and hard_tree.query(shed.buffer(0.4),
                                                         predicate="intersects").size:
                continue
            if any(shed.intersects(p) for p in grid.near(shed)):
                continue
            feat = OSMFeature(
                osm_id=ident, kind="way",
                tags={"building": "garage" if w >= 5.0 else "shed"},
                geometry=[proj.to_latlon(x / k, y / k)
                          for x, y in corners + [corners[0]]])
            if clip is not None and not _inside(feat, proj, clip):
                continue
            grid.add(shed)
            made.append(feat)
            ident -= 1
            break
    return made
