"""Real building blocks carried into the map whole, before Build's own footprints.

The straightened roads move every corner of every building by the road's move at that
corner, then Build squares each building up on its own and nudges it off the road. A
terrace or a row of shops came out as separate boxes with gaps and forecourts. Here it
is decided on the real outlines, and each block is moved as one piece.

On the real outlines:
  1. Outlines that touch (TOUCH_M) are one block: a terrace, a row of shops with their
     back ranges. Two under GAP_M apart whose sliver is mostly roof in the LiDAR
     (GAP_ROOF) are too, and the sliver is shared out between them.
  2. Each block is registered onto the LiDAR: the shift (up to REG_M) that best lays it
     on what stands above the ground, if clearly better (REG_GAIN) than none.

Into the game, biggest block first:
  3. A block on a street with a frontage (`frontage_streets`) is carried along it: every
     point keeps its distance along the street, pinned at every junction, and its offset
     from the midline between the two frontages. Each building then takes the turn and
     shift that best fit that, squared to the squares. Any other block is turned square
     about its centre and moved as KnoxMap moved its buildings.
  4. It goes on square edges, and is moved up to NUDGE squares off the roads it really
     stands off, off other buildings, a square from those it really stands apart from.
     Squares still on a carriageway are cut off. A service lane never cuts a building.
  5. Each building is made of rectangles at least RECT squares each way.
  6. The game builds each building on a rectangle no other may overlap: one whose
     rectangle would take in a neighbour's squares is cut into pieces whose do not.
  7. A row drawn as one outline is cut into its homes where OSM has their addresses.

Each piece comes out as an outline on square edges marked `uk:placed`, which Build takes
as it is. `move_points` takes the shops and other points inside a building with it.
"""
from __future__ import annotations

import math
from collections import Counter, namedtuple

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box, mapping
from shapely.ops import linemerge
from shapely.strtree import STRtree

from generator.octilinear import ROAD_CATEGORIES
from generator.renderer import _is_polygon, classify
from generator.rendering.widths import _sidewalk_width_m, road_width_tiles

from ..footprint import MIN_TILES, _clear_box, _hug
from ..uses import USE_KEYS
from .grid import holes, label

TOUCH_M = 0.3          # outlines this close are one block
GAP_M = 2.5            # outlines closer than this may be one row with a sliver between
GAP_ROOF = 0.5         # ...and are, when this share of the sliver is roof in the LiDAR
REG_M, REG_STEP = 2.0, 0.5
REG_GAIN = 0.03        # a shift must raise the overlap by this much to be used
REG_RES = 0.5
NUDGE = 4              # squares a block may move to stand off the road
STEP_BACK = 2          # ...and one on its street, back from it (a pinch point)
ROAD_NEAR = 20         # roads this near a block in reality are kept their distance
REPEL = 0.5            # ...at least this clear of the carriageway
GAP_KEEP = 0.8         # blocks this far apart in reality stay a square apart
RECT = 2               # every building is rectangles at least this many squares each way
SETBACK_NEAR = 30      # a block moved rigidly is drawn to its real distance from the street this near
MIN_SIDE = 3           # Build's own least
CLOSE = 0.6            # gaps this wide (each side) between a block's buildings close
COURT_MIN = MIN_TILES  # a hole in a building this big is a courtyard, left open
FRONT_M = 45           # blocks this near a street (and nearest it) are carried along it
FRONT_NEAR_M = 15      # ...and any this near its centre line, whatever lane runs closer behind
END_REACH = 8          # a street carries nothing further than this past its ends
MID_WINDOW_M = 15      # the midline between frontages, smoothed over this much street
STREET_MIN_M = 40      # a street shorter than this carries nothing
STREET_ROWS = 3        # ...nor one with fewer rows (blocks of ROW_MIN or more buildings) along it
ROW_MIN = 3
HOME_MIN = 4           # a home cut from a row is at least this many squares wide
HOME_MAX = 150         # ...and the middle one of a row no more ground than this: an address or two in a
                       # block are not its homes (terraced ones are 35 to 110)
HOME_TAGS = {"yes", "house", "terrace", "terraced", "semidetached_house", "residential"}

Road = namedtuple("Road", "name real drawn half pave minor under")


def fold(angle: float) -> float:
    """Angle to the nearest grid axis, -45..45."""
    return (angle + 45) % 90 - 45


def union(shapes):
    """All of them as one, on a millimetre grid (outlines that nearly coincide break it off one)."""
    return shapely.union_all(list(shapes), grid_size=1e-3)


def parts_of(g) -> list[Polygon]:
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]


def wall_angle(poly) -> float:
    """The direction its walls run, -45..45 degrees from the grid: the length-weighted mean of
    its edges' angles on the 90-degree circle (the tightest rectangle round an L can sit at 45)."""
    z = 0j
    for g in parts_of(poly):
        pts = list(g.exterior.coords)
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            a = 4 * math.atan2(y1 - y0, x1 - x0)
            z += math.hypot(x1 - x0, y1 - y0) * complex(math.cos(a), math.sin(a))
    return fold(math.degrees(math.atan2(z.imag, z.real)) / 4) if abs(z) > 0 else 0.0


def closing(poly, r):
    return poly.buffer(r, join_style=2).buffer(-r, join_style=2)


def groups_of(n: int, pairs, size) -> list[list[int]]:
    """Groups of 0..n-1 joined by `pairs`, biggest first."""
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, j in pairs:
        parent[find(i)] = find(j)
    out: dict = {}
    for i in range(n):
        out.setdefault(find(i), []).append(i)
    return sorted(out.values(), key=lambda m: -sum(size(i) for i in m))


# ---- the LiDAR ---------------------------------------------------------------

def _raster(poly, bounds, res):
    minx, miny, maxx, maxy = bounds
    xs, ys = np.meshgrid(np.arange(minx, maxx, res) + res / 2, np.arange(maxy, miny, -res) - res / 2)
    return shapely.contains_xy(poly, xs, ys)


def register(heights, block) -> tuple[float, float]:
    """The shift (metres) laying the block (British National Grid) on the LiDAR's buildings."""
    if heights is None:
        return 0.0, 0.0
    pad = REG_M + 1
    minx, miny, maxx, maxy = block.bounds
    bounds = (minx - pad, miny - pad, maxx + pad, maxy + pad)
    lid = heights.window(bounds, REG_RES)

    def overlap(sx, sy):
        m = _raster(affinity.translate(block, sx, sy), bounds, REG_RES)
        return (m & lid).sum() / max(1, (m | lid).sum())
    steps = np.arange(-REG_M, REG_M + 1e-9, REG_STEP)
    best = max((round(overlap(sx, sy), 4), -(abs(sx) + abs(sy)), sx, sy) for sx in steps for sy in steps)
    return (float(best[2]), float(best[3])) if best[0] - overlap(0.0, 0.0) >= REG_GAIN else (0.0, 0.0)


def neighbours(shapes, heights) -> tuple[list, list]:
    """Pairs of outlines (British National Grid) that are one block, and the slivers
    of roof between those drawn apart: [(i, j)], [(i, j, sliver)]."""
    tree = STRtree(shapes)
    pairs, slivers = [], []
    for i, a in enumerate(shapes):
        for j in sorted(int(k) for k in tree.query(a.buffer(GAP_M))):
            if j <= i:
                continue
            b = shapes[j]
            d = a.distance(b)
            if d <= TOUCH_M:
                pairs.append((i, j))
            elif d < GAP_M and heights is not None:
                r = d / 2 + 0.25
                gap = closing(union([a, b]), r).difference(closing(a, r)).difference(closing(b, r))
                if gap.area < 0.5:
                    pairs.append((i, j))
                    continue
                m = _raster(gap, gap.bounds, 0.25)
                if m.any() and (m & heights.window(gap.bounds, 0.25)).sum() >= GAP_ROOF * m.sum():
                    pairs.append((i, j))
                    slivers.append((i, j, gap))
    return pairs, slivers


# ---- the roads -----------------------------------------------------------------

def roads_of(data) -> list[Road]:
    """Every road: its line where it is and where it is drawn, and how wide that is."""
    def lines(feats):
        return {f.osm_id: f for f in feats if f.kind == "way" and len(f.geometry) >= 2
                and not _is_polygon(f) and classify(f.tags) in ROAD_CATEGORIES}
    drawn = lines(data.drawn)
    scale = data.proj.meters_per_tile
    out = []
    for osm_id, f in lines(data.real).items():
        g = drawn.get(osm_id)
        if g is None:
            continue
        cat = classify(f.tags)
        minor = cat == "road_service"
        layer = str(f.tags.get("layer", "0"))
        out.append(Road(f.tags.get("name") or "", LineString(data.px(f.geometry)), LineString(data.px(g.geometry)),
                        road_width_tiles(g, cat, scale) / 2,
                        0.0 if minor else _sidewalk_width_m(g, cat) / scale, minor,
                        layer.startswith("-") or f.tags.get("tunnel") in ("building_passage", "yes")
                        or f.tags.get("covered") == "yes"))
    return [r for r in out if r.real.length > 0 and r.drawn.length > 0]


class Street:
    """A street's centre line as it is and as it is drawn, to carry buildings along it. A
    point keeps its place along the street and its offset from the midline between the
    street's frontages (`mid`). Its place along is pinned at every junction: the straightened
    street is not stretched evenly, so the distance is interpolated between where each
    side street meets it, really and as drawn (`pins`)."""

    def __init__(self, name, real, drawn, mid, pins):
        self.name, self.real, self.drawn, self.mid = name, real, drawn, mid
        s_real, s_drawn = zip(*pins)
        self.s_real, self.s_drawn = np.array(s_real), np.array(s_drawn)

    def along(self, s: float) -> float:
        """Distance along the drawn street for a real distance along."""
        if s <= self.s_real[0]:
            return float(self.s_drawn[0] + (s - self.s_real[0]))
        if s >= self.s_real[-1]:
            return float(self.s_drawn[-1] + (s - self.s_real[-1]))
        return float(np.interp(s, self.s_real, self.s_drawn))

    @staticmethod
    def way(line, s: float):
        """(where, along, across) at a distance along a line."""
        s = max(0.0, min(line.length, s))
        a, b = line.interpolate(max(0.0, s - 1.0)), line.interpolate(min(line.length, s + 1.0))
        t = np.array([b.x - a.x, b.y - a.y])
        t /= max(1e-9, np.hypot(*t))
        p = line.interpolate(s)
        return np.array([p.x, p.y]), t, np.array([-t[1], t[0]])

    def locate(self, x, y) -> tuple[float, float]:
        """(distance along, offset across) of a real point."""
        s = self.real.project(Point(x, y))
        foot, t, n = self.way(self.real, s)
        d = np.array([x, y]) - foot
        return s + float(d @ t), float(d @ n)

    def map(self, x, y) -> tuple[float, float]:
        s, off = self.locate(x, y)
        at = self.along(s)
        foot, t, n = self.way(self.drawn, at)
        q = foot + t * (at - max(0.0, min(self.drawn.length, at))) + n * (off - self.mid(s))
        return float(q[0]), float(q[1])

    def turn_at(self, x, y) -> float:
        """Degrees the street turns between the real map and the drawn one here."""
        s, _off = self.locate(x, y)
        _p, a, _n = self.way(self.real, s)
        _p, b, _n = self.way(self.drawn, self.along(s))
        return (math.degrees(math.atan2(b[1], b[0]) - math.atan2(a[1], a[0])) + 180) % 360 - 180

    def carry(self, poly):
        poly = shapely.segmentize(poly, 2.0)
        return Polygon([self.map(x, y) for x, y in poly.exterior.coords]).buffer(0)

    def fit(self, poly):
        """One building moved rigidly to the turn and shift that best fit where the carry puts
        its outline (least squares), squared to the grid. (outline, turn, its frame's centre,
        where that went)"""
        pts = np.array(shapely.segmentize(poly, 2.0).exterior.coords[:-1])
        to = np.array([self.map(x, y) for x, y in pts])
        pc, qc = pts.mean(0), to.mean(0)
        a, b = pts - pc, to - qc
        turn = math.degrees(math.atan2((a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]).sum(), (a * b).sum()))
        turn -= fold(wall_angle(poly) + turn)
        out = affinity.translate(affinity.rotate(poly, turn, origin=tuple(pc)), qc[0] - pc[0], qc[1] - pc[1])
        return out, turn, tuple(pc), tuple(qc)


def _midline(line, tree, polys):
    """The midline between the frontages either side of a line, off the line itself."""
    samples = []
    for d in np.arange(0.0, line.length, 5.0):
        foot, _t, n = Street.way(line, d)
        sides = []
        for sign in (1, -1):
            ray = LineString([tuple(foot), tuple(foot + sign * 30 * n)])
            hits = [Point(foot).distance(h) for h in (ray.intersection(polys[k]) for k in tree.query(ray))
                    if not h.is_empty]
            sides.append(min(hits) if hits else None)
        if None not in sides:
            samples.append((d, (sides[0] - sides[1]) / 2))
    if not samples:
        return lambda s: 0.0
    at, off = np.array(samples).T
    middle = float(np.median(off))

    def mid(s):
        near = np.abs(at - s) <= MID_WINDOW_M
        return float(np.median(off[near])) if near.sum() >= 3 else middle
    return mid


def frontage_streets(roads, blocks, polys) -> list[Street]:
    """The streets with rows of buildings along them, to carry those along."""
    named = [r for r in roads if r.name and not r.minor and not r.under]
    if not named:
        return []
    by_tree = STRtree([r.real for r in named])
    rows: Counter = Counter()
    for members in blocks:
        if len(members) >= ROW_MIN:
            whole = union([polys[i] for i in members])
            r = named[int(by_tree.nearest(whole))]
            if r.real.distance(whole) <= FRONT_NEAR_M:
                rows[r.name] += 1
    tree = STRtree(polys)
    out = []
    for name, n in rows.most_common():
        if n < STREET_ROWS:
            break
        mine = [r for r in named if r.name == name]
        real, drawn = linemerge([r.real for r in mine]), linemerge([r.drawn for r in mine])
        if real.geom_type == "LineString" and drawn.geom_type == "LineString":
            start = Point(real.coords[0])
            if start.distance(Point(drawn.coords[-1])) < start.distance(Point(drawn.coords[0])):
                drawn = LineString(list(drawn.coords)[::-1])
            lines = [(real, drawn)]
        else:                                     # a street that forks: each of its ways on its own
            lines = [(r.real, r.drawn) for r in mine]
        for real, drawn in lines:
            if real.length < STREET_MIN_M:
                continue
            # Junctions: the nodes this street shares with each other road, shared as drawn too.
            pins = []
            for r in roads:
                if r.name == name:
                    continue
                a = sorted(real.project(Point(p)) for p in set(_shared(real, r.real)))
                b = sorted(drawn.project(Point(p)) for p in set(_shared(drawn, r.drawn)))
                if a and len(a) == len(b):
                    pins += list(zip(a, b))
            kept: list = []
            for p in sorted([(0.0, 0.0)] + pins + [(real.length, drawn.length)]):
                if not kept or (p[0] > kept[-1][0] + 1.0 and p[1] > kept[-1][1] + 1.0):
                    kept.append(p)
            out.append(Street(name, real, drawn, _midline(real, tree, polys), kept))
    return out


def _shared(a, b) -> list:
    nodes = {(round(x, 3), round(y, 3)) for x, y in a.coords}
    return [q for q in ((round(x, 3), round(y, 3)) for x, y in b.coords) if q in nodes]


# ---- one block -------------------------------------------------------------------

class Ground:
    """The map's squares as the blocks are placed on them, biggest first."""

    def __init__(self, shape, carriage):
        self.owner = np.zeros(shape, np.int32)        # 1 + index into the buildings
        self.block = np.zeros(shape, np.int32)        # 1 + index into the blocks
        self.carriage = carriage                      # painted road, which nothing stands on
        self.real: dict[int, object] = {}             # block -> its real outline
        self.frames: dict[int, tuple] = {}            # building -> (turn, centre, where it went)
        self.on_street = self.nudged = self.trimmed = 0


def front_street(streets, named, whole):
    """The street a block is carried along, or None: one of ours, the road nearest it, and only
    within the street's length and where the drawn street runs the way the real one does."""
    centre = whole.centroid

    def fits(st):
        s, _off = st.locate(centre.x, centre.y)
        return -END_REACH <= s <= st.real.length + END_REACH and abs(st.turn_at(centre.x, centre.y)) <= 90
    ours = sorted(((st.real.distance(whole), k) for k, st in enumerate(streets)
                   if st.real.distance(whole) <= FRONT_M and fits(st)))
    if not ours:
        return None
    if ours[0][0] <= FRONT_NEAR_M:
        return streets[ours[0][1]]
    nearest = min(named, key=lambda r: r.real.distance(whole)).name
    return next((streets[k] for _d, k in ours if streets[k].name == nearest), None)


def _moved_rigidly(polys, moved, gaps, whole):
    """Turned square about the block's centre, each building then about its own (two joined
    into one block can stand at different angles), and shifted by the mean of KnoxMap's moves."""
    centre, turn = whole.centroid, -fold(wall_angle(whole))
    turned, turns = [], []
    for p in polys:
        t = affinity.rotate(p, turn, origin=centre)
        off = fold(wall_angle(t))
        off = off if abs(off) > 0.5 else 0.0
        turned.append(affinity.rotate(t, -off, origin=t.centroid))
        turns.append(turn - off)
    areas = np.array([p.area for p in polys])
    d = np.array([[m.centroid.x - t.centroid.x, m.centroid.y - t.centroid.y] for m, t in zip(moved, turned)])
    tx, ty = (d * areas[:, None]).sum(0) / areas.sum()
    gaps = [affinity.translate(affinity.rotate(g, turn, origin=centre), tx, ty) for g in gaps]
    placed = [affinity.translate(t, tx, ty) for t in turned]
    frames = [(a, (p.centroid.x, p.centroid.y), (q.centroid.x, q.centroid.y))
              for a, p, q in zip(turns, polys, placed)]
    return placed, gaps, frames


def _onto_edges(shape) -> tuple[float, float]:
    """The shift, in tenths of a square and under half of one, that best lays the outline on
    the squares: the least area between it and the squares it would get (by their middles)."""
    fine = 20                                     # samples a square each way
    minx, miny, maxx, maxy = shape.bounds
    x0, y0 = math.floor(minx) - 1, math.floor(miny) - 1
    w, h = math.ceil(maxx) - x0 + 1, math.ceil(maxy) - y0 + 1
    xs, ys = np.meshgrid(x0 + (np.arange(w * fine) + 0.5) / fine, y0 + (np.arange(h * fine) + 0.5) / fine)
    # sums over square windows, so each shift's cover of each square is four look-ups
    acc = np.pad(shapely.contains_xy(shape, xs, ys).astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    mx, my = np.meshgrid(x0 + np.arange(w) + 0.5, y0 + np.arange(h) + 0.5)
    best = (math.inf, 0.0, 0.0)
    for ix in range(-5, 5):
        for iy in range(-5, 5):
            c = np.clip(np.arange(w + 1) * fine - ix * fine // 10, 0, w * fine)
            r = np.clip(np.arange(h + 1) * fine - iy * fine // 10, 0, h * fine)
            s = acc[np.ix_(r, c)]
            cover = (s[1:, 1:] - s[:-1, 1:] - s[1:, :-1] + s[:-1, :-1]) / (fine * fine)
            mine = shapely.contains_xy(shape, mx - ix / 10, my - iy / 10)
            if mine.any():
                err = float((1.0 - cover)[mine].sum() + cover[~mine].sum())
                if err < best[0] - 1e-6:
                    best = (err, ix / 10, iy / 10)
    return best[1], best[2]


def _tiles(polys, x0, y0, w, h):
    """Which of the shapes (from 1) each square is, by its middle."""
    xs, ys = np.meshgrid(np.arange(x0, x0 + w) + 0.5, np.arange(y0, y0 + h) + 0.5)
    own = np.zeros((h, w), np.int32)
    for k, p in enumerate(polys, 1):
        own[shapely.contains_xy(p, xs, ys) & (own == 0)] = k
    return own


def _block_tiles(placed, gaps, close, shape):
    """(which building each square is, from 1, x0, y0), the slivers' squares to the nearest
    building, the part off the map left out; or None."""
    whole = union(placed + gaps)
    if close:
        whole = closing(whole, CLOSE)
    minx, miny, maxx, maxy = whole.bounds
    x0, y0 = math.floor(minx), math.floor(miny)
    own = _tiles(placed, x0, y0, math.ceil(maxx) - x0, math.ceil(maxy) - y0)
    fill = (_tiles([whole], x0, y0, own.shape[1], own.shape[0]) > 0) & (own == 0)
    for y, x in zip(*np.nonzero(fill)):
        p = Point(x0 + x + 0.5, y0 + y + 0.5)
        own[y, x] = 1 + int(np.argmin([q.distance(p) for q in placed]))
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(shape[1], x0 + own.shape[1]), min(shape[0], y0 + own.shape[0])
    if cx1 <= cx0 or cy1 <= cy0:
        return None
    own = own[cy0 - y0:cy1 - y0, cx0 - x0:cx1 - x0]
    return (own, cx0, cy0) if own.any() else None


def mask_shape(mask, x0=0, y0=0):
    """The squares of a mask as one shape."""
    boxes = []
    for y, row in enumerate(np.asarray(mask, dtype=bool)):
        d = np.diff(np.concatenate([[0], row.astype(np.int8), [0]]))
        boxes += [box(x0 + int(a), y0 + y, x0 + int(b), y0 + y + 1)
                  for a, b in zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0])]
    return union(boxes) if boxes else Polygon()


def _roads_to_clear(near, whole, here, street) -> list:
    """The roads a block must keep off, and how far: off the carriageway always, off the
    pavement too where it really stands that far back. A road it is carried along has it
    at the right distance already."""
    need = []
    for r in near:
        real = r.real.distance(whole)
        if (r.under and real == 0) or (real > ROAD_NEAR and r.drawn.distance(here) > ROAD_NEAR):
            continue
        if real <= REPEL:                         # drawn along its wall: off the carriageway, no more
            want = 0.0 if r.minor else r.half
        elif street is not None and r.name == street.name:
            want = r.half + REPEL
        elif r.minor:
            want = min(real, r.half + REPEL)
        else:
            want = max(r.half + REPEL, min(real, r.half + r.pave))
        if want > 0:
            need.append((r, want))
    return need


def _nudge(ground, mask, x0, y0, shape, need, apart, setback, street, centre):
    """The smallest whole-square shift (up to NUDGE) that keeps the block off the roads, off
    squares taken, a square from those it is really apart from, and at its real distance
    from its street. One on its street slides along it only (STEP_BACK across at most)."""
    H, W = ground.owner.shape
    h, w = mask.shape

    def cost(ox, oy):
        ax, ay = x0 + ox, y0 + oy
        if ax < 0 or ay < 0 or ax + w > W or ay + h > H:
            return None
        sl = (slice(ay, ay + h), slice(ax, ax + w))
        moved = affinity.translate(shape, ox, oy)
        short = sum(max(0.0, want - moved.distance(r.drawn)) for r, want in need)
        off = abs(moved.distance(setback[0].drawn) - setback[1]) if setback else 0.0
        return short, int((ground.owner[sl] > 0)[mask].sum()), int(apart[sl][mask].sum()), off
    here = cost(0, 0)
    if here is None:
        return None
    if not (here[0] > 0.01 or here[1] or here[2] or here[3] > 1.0):
        return 0, 0
    along_x = False
    if street is not None:
        _p, t, _n = Street.way(street.drawn, street.drawn.project(Point(street.map(centre.x, centre.y))))
        along_x = abs(t[0]) >= abs(t[1])
    reach = NUDGE if (here[0] > 0.01 or here[3] > 1.0) else 1
    best = (here[0] * 10 + here[1] * 2 + here[2] + here[3], 0, 0)
    for dx in range(-reach, reach + 1):
        for dy in range(-reach, reach + 1):
            across = abs((dy if along_x else dx) if street is not None else 0)
            c = cost(dx, dy) if across <= STEP_BACK else None
            if c is not None:
                score = c[0] * 10 + c[1] * 2 + c[2] + c[3] + (abs(dx) + abs(dy)) * 0.5 + across * 1.5
                if score < best[0]:
                    best = (score, dx, dy)
    return best[1], best[2]


def _best_box(held, inside):
    """The rectangle, both sides at least RECT, wholly inside, holding the most `held` squares:
    (squares, y0, y1, x0, x1)."""
    h, w = inside.shape
    acc = np.pad(held.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    best = (0, 0, 0, 0, 0)
    heights = np.zeros(w, dtype=np.int32)
    for y in range(h):
        heights = np.where(inside[y], heights + 1, 0)
        stack: list[tuple[int, int]] = []
        for x, tall in enumerate(heights.tolist() + [0]):
            start = x
            while stack and stack[-1][1] >= tall:
                start, high = stack.pop()
                if high >= RECT and x - start >= RECT:
                    top = y + 1 - high
                    n = int(acc[y + 1, x] - acc[top, x] - acc[y + 1, start] + acc[top, start])
                    if n > best[0]:
                        best = (n, top, y + 1, start, x)
            stack.append((start, tall))
    return best


def rect_cover(mask):
    """The mask as rectangles at least RECT squares each way, greedily, each adding at least
    RECT x RECT; a spur or strip no such rectangle reaches is dropped."""
    keep = np.zeros_like(mask, dtype=bool)
    while True:
        n, y0, y1, x0, x1 = _best_box(mask & ~keep, mask)
        if n < RECT * RECT:
            return keep
        keep[y0:y1, x0:x1] = True


def place_block(ground, bi, members, polys, moved, gaps, streets, roads, road_tree, named):
    """Steps 3 to 5 for one block (`members`: its buildings' indexes)."""
    mine = [polys[i] for i in members]
    whole = union(mine)
    street = front_street(streets, named, whole)
    if street is not None:
        ground.on_street += 1
        # round a corner, each building along its own street
        each = [front_street(streets, named, p) or street for p in mine] if len(mine) > 1 else [street]
        fits = [st.fit(p) for st, p in zip(each, mine)]
        placed, frames = [f[0] for f in fits], [f[1:] for f in fits]
        gaps = [street.carry(g) for g in gaps]
    else:
        placed, gaps, frames = _moved_rigidly(mine, [moved[i] for i in members], gaps, whole)
    fx, fy = _onto_edges(union(placed + gaps))
    placed = [affinity.translate(p, fx, fy) for p in placed]
    gaps = [affinity.translate(g, fx, fy) for g in gaps]
    got = _block_tiles(placed, gaps, street is not None and len(placed) > 1, ground.owner.shape)
    if got is None:
        return
    own, x0, y0 = got
    mask = own > 0
    here = mask_shape(mask, x0, y0)
    near = {int(k) % len(roads) for g in (whole, here) for k in road_tree.query(g.buffer(ROAD_NEAR))}
    need = _roads_to_clear([roads[k] for k in sorted(near)], whole, here, street)
    apart = np.zeros(ground.owner.shape, bool)
    H, W = apart.shape
    pad = 3 + NUDGE
    sl = (slice(max(0, y0 - pad), min(H, y0 + mask.shape[0] + pad)),
          slice(max(0, x0 - pad), min(W, x0 + mask.shape[1] + pad)))
    for bj in np.unique(ground.block[sl]):
        if bj and GAP_KEEP <= ground.real[int(bj) - 1].distance(whole) < 3.0:
            theirs = np.pad(ground.block[sl] == bj, 1)
            apart[sl] |= (theirs[2:, 1:-1] | theirs[:-2, 1:-1] | theirs[1:-1, 2:] | theirs[1:-1, :-2])
    setback = None
    if street is None:
        by_name = [(r.real.distance(whole), k) for k, r in enumerate(named) if r.real.distance(whole) <= SETBACK_NEAR]
        if by_name:
            d, k = min(by_name)
            setback = (named[k], max(d, named[k].half + REPEL))
    shift = _nudge(ground, mask, x0, y0, here, need, apart, setback, street, whole.centroid)
    if shift is None:
        return
    ground.nudged += shift != (0, 0)
    x0, y0 = x0 + shift[0], y0 + shift[1]
    h, w = own.shape
    sl = (slice(y0, y0 + h), slice(x0, x0 + w))
    xs, ys = np.meshgrid(np.arange(x0, x0 + w) + 0.5, np.arange(y0, y0 + h) + 0.5)
    on_road = ground.carriage[sl].copy()
    for r, _want in need:
        if not r.minor:
            on_road |= shapely.contains_xy(r.drawn.buffer(r.half, cap_style=2), xs, ys)
    ground.trimmed += int((on_road & mask).sum())
    own[on_road] = 0
    free = ground.owner[sl] == 0
    for k, i in enumerate(members, 1):
        tiles = rect_cover((own == k)) & free
        ground.owner[sl][tiles] = i + 1
        ground.block[sl][tiles] = bi + 1
        turn, c, g = frames[k - 1]
        ground.frames[i] = (turn, c, (g[0] + fx + shift[0], g[1] + fy + shift[1]))
    ground.real[bi] = whole


# ---- lots, and homes ----------------------------------------------------------------

def cut_into_lots(owner) -> tuple[list, np.ndarray]:
    """Step 6: [(building, x0, y0, mask)], biggest first, and the squares each kept. A courtyard
    (COURT_MIN squares) is kept out of its building's rectangles, which go round it."""
    pieces, queue = [], []
    lots, court = np.zeros(owner.shape, bool), np.zeros(owner.shape, bool)
    ys, xs = np.nonzero(owner)
    order = np.argsort(owner[ys, xs], kind="stable")
    ys, xs = ys[order], xs[order]
    ids, starts = np.unique(owner[ys, xs], return_index=True)
    for i, a, b in zip(ids.tolist(), starts, list(starts[1:]) + [len(ys)]):
        y0, x0 = int(ys[a:b].min()), int(xs[a:b].min())
        mask = np.zeros((int(ys[a:b].max()) - y0 + 1, int(xs[a:b].max()) - x0 + 1), bool)
        mask[ys[a:b] - y0, xs[a:b] - x0] = True
        queue.append((i - 1, x0, y0, mask))
        lab, n = label(holes(mask))
        here = (slice(y0, y0 + mask.shape[0]), slice(x0, x0 + mask.shape[1]))
        for k in range(1, n + 1):
            if (lab == k).sum() >= COURT_MIN:
                court[here] |= (lab == k) & (owner[here] == 0)
    final = np.zeros_like(owner)
    while queue:
        queue.sort(key=lambda q: -q[3].sum())
        i, x0, y0, mask = queue.pop(0)
        if mask.sum() < MIN_TILES:
            continue
        sl = (slice(y0, y0 + mask.shape[0]), slice(x0, x0 + mask.shape[1]))
        blocked = ((owner[sl] > 0) & (owner[sl] != i + 1)) | lots[sl] | court[sl]
        by0, by1, bx0, bx1 = _clear_box(mask, blocked)
        part = np.zeros_like(mask)
        part[by0:by1, bx0:bx1] = mask[by0:by1, bx0:bx1]
        if not part.any():
            continue
        # one joined-up piece; what is left of the building becomes more
        lab, n = label(part)
        if n > 1:
            part = lab == 1 + int(np.argmax([(lab == k).sum() for k in range(1, n + 1)]))
        piece, px, py = _hug(part, x0, y0)
        if piece.sum() < MIN_TILES or min(piece.shape) < MIN_SIDE:
            continue
        pieces.append((i, px, py, piece))
        here = (slice(py, py + piece.shape[0]), slice(px, px + piece.shape[1]))
        lots[here] = True
        final[here][piece] = i + 1
        rest = mask.copy()
        rest[py - y0:py - y0 + piece.shape[0], px - x0:px - x0 + piece.shape[1]] &= ~piece
        lab, n = label(rest)
        for k in range(1, n + 1):
            rr, cc = np.nonzero(lab == k)
            sub = (lab == k)[rr.min():rr.max() + 1, cc.min():cc.max() + 1]
            queue.append((i, x0 + int(cc.min()), y0 + int(rr.min()), sub))
    return pieces, final


def homes_of(mask, places) -> list:
    """Step 7: a row's piece cut across its length between its addresses (`places`, squares in
    the mask's own frame): [(x0, mask)...] as (x0, y0, mask) within the piece; [] to leave it."""
    h, w = mask.shape
    along_x = w >= h
    length, deep = (w, h) if along_x else (h, w)
    at = sorted({round(p[0] if along_x else p[1], 1) for p in places})
    # addresses on top of one another are flats, not homes side by side
    at = [a for k, a in enumerate(at) if k == 0 or a - at[k - 1] >= HOME_MIN - 1]
    if len(at) < 2 or length < HOME_MIN * len(at) or at[-1] - at[0] < 0.4 * length or deep > 2.5 * length / len(at):
        return []
    cuts = [0] + [round((a + b) / 2) for a, b in zip(at, at[1:])] + [length]
    out = []
    for a, b in zip(cuts, cuts[1:]):
        part = np.zeros_like(mask)
        if along_x:
            part[:, a:b] = mask[:, a:b]
        else:
            part[a:b, :] = mask[a:b, :]
        piece, x, y = _hug(part, 0, 0) if part.any() else (part, 0, 0)
        if b - a < HOME_MIN or piece.sum() < MIN_TILES or min(piece.shape) < MIN_SIDE or label(piece)[1] != 1:
            return []
        out.append((x, y, piece))
    return out if np.median([m.sum() for _x, _y, m in out]) <= HOME_MAX else []


# ---- the map ----------------------------------------------------------------------------

class Placed:
    """Where every building went: for the points inside them, and the plots after."""

    def __init__(self, ground, polys, index):
        self.ground, self.polys, self.index = ground, polys, index     # index: osm id -> building
        self.in_use: set[int] = set()                 # the buildings with a shop, pub or office in them
        self.homes: dict[int, int] = {}               # how many home addresses OSM has in each

    def carried(self, i: int, x: float, y: float) -> tuple[float, float]:
        """A real point of building i where the building went, on one of its squares."""
        turn, (cx, cy), (gx, gy) = self.ground.frames[i]
        a = math.radians(turn)
        px = gx + (x - cx) * math.cos(a) - (y - cy) * math.sin(a)
        py = gy + (x - cx) * math.sin(a) + (y - cy) * math.cos(a)
        r = 12
        x0, y0 = max(0, int(px) - r), max(0, int(py) - r)
        ys, xs = np.nonzero(self.ground.owner[y0:int(py) + r, x0:int(px) + r] == i + 1)
        if not len(ys):
            return px, py
        k = int(np.argmin((xs + x0 + 0.5 - px) ** 2 + (ys + y0 + 0.5 - py) ** 2))
        if abs(xs[k] + x0 + 0.5 - px) <= 0.5 and abs(ys[k] + y0 + 0.5 - py) <= 0.5:
            return px, py
        return float(xs[k] + x0 + 0.5), float(ys[k] + y0 + 0.5)

    def real(self, i: int, x: float, y: float) -> tuple[float, float]:
        """Where a point beside building i really is."""
        turn, (cx, cy), (gx, gy) = self.ground.frames[i]
        a = math.radians(-turn)
        return (cx + (x - gx) * math.cos(a) - (y - gy) * math.sin(a),
                cy + (x - gx) * math.sin(a) + (y - gy) * math.cos(a))


def place(layout, geo: dict, carriage) -> tuple[dict, Placed]:
    """The buildings as they go into the map (`carriage`: the painted road and railway)."""
    from ..build import NOT_BUILDINGS
    data, proj = layout.data, layout.data.proj
    H, W = proj.height, proj.width
    keep, feats, polys, moved, index = [], [], [], [], {}
    for ft in geo["features"]:
        tags = ft.get("properties") or {}
        outline = layout.outlines.get(str(tags.get("osm_id")))
        geom = ft.get("geometry") or {}
        ring = (geom.get("coordinates") or [[]])[0]
        if geom.get("type") == "MultiPolygon":
            ring = max((p[0] for p in geom["coordinates"] if p), key=len, default=[])
        if (outline is None or len(ring) < 4 or not outline.is_valid or outline.area < MIN_TILES
                or (tags.get("building") or "").strip().lower() in NOT_BUILDINGS):
            keep.append(ft)
            continue
        there = Polygon([proj.to_px(lat, lon) for lon, lat in ring]).buffer(0)
        if there.is_empty or not there.intersects(box(0, 0, W, H)):
            keep.append(ft)
            continue
        index[str(tags["osm_id"])] = len(polys)
        feats.append(ft)
        polys.append(outline)
        moved.append(there)
    ground = Ground((H, W), carriage)
    placed = Placed(ground, polys, index)
    if not polys:
        return geo, placed
    real = [layout.bng(p) for p in polys]
    heights = layout.heights
    pairs, _none = neighbours(real, None)
    first = groups_of(len(real), pairs, lambda i: real[i].area)
    at = list(real)
    for members in first:
        shift = register(heights, union([real[i] for i in members]))
        for i in members:
            at[i] = affinity.translate(real[i], *shift)
    pairs, slivers = neighbours(at, heights)
    blocks = groups_of(len(polys), pairs, lambda i: polys[i].area)
    roads = roads_of(data)
    named = [r for r in roads if r.name and not r.under]
    streets = frontage_streets(roads, blocks, polys)
    road_tree = STRtree([r.real for r in roads] + [r.drawn for r in roads])
    gaps: dict[int, list] = {}
    for i, j, _gap in slivers:
        r = polys[i].distance(polys[j]) / 2 + 0.25
        gap = (closing(union([polys[i], polys[j]]), r)
               .difference(closing(polys[i], r)).difference(closing(polys[j], r)))
        gaps.setdefault(i, []).extend(parts_of(gap))
    for bi, members in enumerate(blocks):
        between = [g for i in members for g in gaps.get(i, ())]
        place_block(ground, bi, members, polys, moved, between, streets, roads, road_tree, named)
    pieces, ground.owner = cut_into_lots(ground.owner)
    addresses, placed.in_use = _addresses(data, placed)
    placed.homes = {i: len(set(at)) for i, at in addresses.items()}
    addresses = {i: at for i, at in addresses.items() if i not in placed.in_use}
    out, rows, homes = list(keep), 0, 0
    seen: Counter = Counter()
    for i, x0, y0, mask in pieces:
        tags = feats[i].get("properties") or {}
        units = []
        if (tags.get("building") or "yes").strip().lower() in HOME_TAGS and not any(tags.get(k) for k in USE_KEYS):
            spots = [(x - x0, y - y0) for x, y in addresses.get(i, ())
                     if x0 - 1 <= x <= x0 + mask.shape[1] + 1 and y0 - 1 <= y <= y0 + mask.shape[0] + 1]
            units = homes_of(mask, spots)
        rows += len(units) > 1
        homes += len(units)
        for x, y, part in units or [(0, 0, mask)]:
            shape = max(parts_of(mask_shape(part, x0 + x, y0 + y)), key=lambda g: g.area)
            ring = [proj.to_latlon(px, py) for px, py in Polygon(shape.exterior).simplify(0).exterior.coords]
            more = {"uk:placed": i, "uk:piece": seen[i]}
            if len(units) > 1:
                more["uk:home"] = 1
            seen[i] += 1
            out.append({"type": "Feature", "properties": {**tags, **more},
                        "geometry": mapping(Polygon([(lon, lat) for lat, lon in ring]))})
    print(f"  placed by outline   : {len(seen)} of {len(polys)} buildings in {len(blocks)} blocks, "
          f"{ground.on_street} along {len({s.name for s in streets})} streets, {ground.nudged} moved off a road "
          f"or a neighbour; {rows} rows cut into {homes} homes by their addresses")
    return {**geo, "features": out}, placed


def _addresses(data, placed) -> tuple[dict[int, list], set[int]]:
    """({building: where its addresses went}, the buildings with a shop, pub or office in them),
    from OSM's points. One with a shop in it is not a row of homes."""
    tree = STRtree(placed.polys)
    out: dict[int, list] = {}
    other = set()
    for f in data.real:
        if f.kind != "node" or not ("addr:housenumber" in f.tags or any(k in f.tags for k in USE_KEYS)):
            continue
        x, y = data.proj.to_px(*f.geometry[0])
        for k in tree.query(Point(x, y), predicate="intersects"):
            i = int(k)
            if any(u in f.tags for u in USE_KEYS):
                other.add(i)
            elif i in placed.ground.frames:
                out.setdefault(i, []).append(placed.carried(i, x, y))
    return out, other


def move_points(layout, points: dict) -> dict:
    """Build's points of use (street_context._points_of_use), those inside a building taken
    where it went."""
    data, placed = layout.data, layout.placed
    tree = STRtree(placed.polys) if placed.polys else None
    if tree is None:
        return points
    drawn = {(f.kind, f.osm_id): f for f in data.drawn}
    to: dict = {}
    for f in data.real:
        if f.kind != "node" or not (any(k in f.tags for k in USE_KEYS) or "entrance" in f.tags):
            continue
        g = drawn.get((f.kind, f.osm_id))
        x, y = data.proj.to_px(*f.geometry[0])
        hits = [int(k) for k in tree.query(Point(x, y).buffer(0.5), predicate="intersects")
                if int(k) in placed.ground.frames]
        if g is not None and hits:
            i = min(hits, key=lambda k: placed.polys[k].distance(Point(x, y)))
            to[data.proj.to_px(*g.geometry[0])] = placed.carried(i, x, y)
    out: dict = {}
    for group in points.values():
        for x, y, tags in group:
            x, y = to.get((x, y), (x, y))
            out.setdefault((int(x) // 16, int(y) // 16), []).append((x, y, tags))
    return out
