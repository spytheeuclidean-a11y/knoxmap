"""Sports pitches, courts and playgrounds from OSM, with the game's own kit.

Generate paints a pitch as grass and a playground as sand, and nothing stands on them.
Build squares each to the grid, shrinks it off the streets, paths, water and buildings,
and builds it with what the game's own sports park and playgrounds are built with:

- Tennis: the court inside its surround, white lines on the square edges, the net, tall
  chain-link with a gate. As many courts side by side as the pitch holds.
- Soccer: lines on the grass and goals, the areas and the circle to 105 x 68 m.
- Basketball, netball, multi-sport: a tarmac court with faded lines and a hoop each end.
- Cricket nets: matting in chain-link lanes, the bowlers' end open.
- Playgrounds: swings, slides, frames and roundabouts, each on a pad of sand, inside
  railings with a gate.
- Any other pitch (baseball, softball, American football, cricket, bowls, one for several
  sports, one with no sport): a lawn, the ground Generate painted with its trees off. The
  game has no kit for it, and another sport's lines would be wrong.

They are laid before the yards, the props and the rest, which keep off them. A pitch there
is no room for is left as Generate painted it. The pieces are loose tiles of their own lots.
"""
from __future__ import annotations

import math
import os
from collections import Counter

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

import knoxfiles
from generator import pz_colors as C

from .bitmaps import read_rgb

SPORTS = "recreational_sports_01_"
PARK = "location_community_park_01_"
LINES_BRIGHT = 8           # street_trafficlines_01: W NW N NE E SE S SW from here
LINES_FADED = 0
EDGE_ORDER = ("W", "NW", "N", "NE", "E", "SE", "S", "SW")
# A square can carry more than one line piece: they go on these layers in turn.
LINE_LAYERS = ("FloorOverlay", "FloorGrime", "FloorGrime2")
GREEN, RED = SPORTS + "22", SPORTS + "23"
TARMAC = "blends_street_01_64"    # Rules.txt street3, the smooth tarmac
SAND = "blends_natural_01_0"      # Rules.txt sand, as under vanilla's playgrounds

COURT_W, COURT_L = 10, 24          # tennis: doubles width, length
SERVICE = 6                        # tennis: service line from the net
MIN_MODULE_W = 14                  # tennis: a court and its run-off, across
MIN_COURT_W, MIN_COURT_L = 10, 16  # a pitch smaller than this holds no court (mini tennis: a lawn)
MIN_SIDE = 6                       # a pitch squared smaller than this either way is left out
SHRINK_KEEP = 0.6                  # ...or shrunk below this share of its size

KINDS = {"tennis": "tennis", "soccer": "football", "basketball": "court", "netball": "court", "multi": "court",
         "cricket_nets": "nets"}
LOOSE = {"sand", "dirt", "earth", "ground", "gravel", "fine_gravel", "woodchips"}
SOFT = LOOSE | {"grass", "artificial_turf"}

# Playground kit as vanilla puts it together: (x, y) -> tiles bottom up.
KIT = {
    "swings_x": {(0, 0): [1], (0, 1): [0], (1, 0): [3], (2, 0): [4], (3, 0): [2, 1], (3, 1): [0]},
    "swings_y": {(0, 0): [13], (1, 0): [14], (0, 1): [11], (0, 2): [10], (0, 3): [12, 13], (1, 3): [14]},
    "frame": {(0, 0): [51], (1, 0): [52], (0, 1): [49], (1, 1): [50]},
    "roundabout": {(0, 0): [23], (1, 0): [22], (0, 1): [20], (1, 1): [21]},
    "slide_x": {(0, 0): [18], (1, 0): [19]},
    "slide_y": {(0, 0): [17], (0, 1): [16]},
    "tower_x": {(0, 0): [38], (1, 0): [39]},
    "tower_y": {(0, 0): [31], (0, 1): [30]},
}
KIT_ORDER = ("swings_x", "frame", "roundabout", "slide_y", "swings_y", "tower_x", "slide_x", "tower_y")
KIT_AREA = 60                    # squares of playground to a piece of kit...
KIT_MOST = 16                    # ...up to this many
KIT_LAYERS = ("Furniture", "Furniture2")


def kind_of(tags: dict) -> str | None:
    """What a leisure feature is built as, or None to leave it. A sport is only built where its
    own lines and kit can be: baseball, softball, American football and the rest are lawns."""
    if tags.get("leisure") == "playground":
        kind = "playground"
    elif tags.get("leisure") == "pitch":
        sports = {p.strip().lower() for p in str(tags.get("sport") or "").split(";") if p.strip()}
        kinds = {KINDS.get(sport, "lawn") for sport in sports}
        if not sports:
            kinds = {"tennis" if "tennis" in str(tags.get("name") or "").lower() else "lawn"}
        # marked for several kinds, it is none of them - but a hard court is still a court
        kind = kinds.pop() if len(kinds) == 1 else "court" if "court" in kinds and hard(tags) else "lawn"
        if tags.get("surface") in LOOSE or (kind == "court" and tags.get("surface") in SOFT):
            kind = "lawn"                         # a beach court, a grass netball court
    else:
        return None
    if (tags.get("building") not in (None, "no") or tags.get("indoor") == "yes" or tags.get("covered") == "yes"
            or tags.get("location") in ("underground", "roof", "rooftop", "indoor")
            or str(tags.get("layer") or tags.get("level") or "0") != "0"):
        return None                               # in a hall, under something or on a roof
    return kind


def hard(tags: dict) -> bool:
    return (tags.get("surface") or "") in {"asphalt", "concrete", "paved", "tartan", "acrylic"}


# --- the frame of a pitch ----------------------------------------------------------------
class Frame:
    """A rectangle x0..x1, y0..y1 with its own axes: u along its length, v
    across. Lines and kit are laid out in (u, v) and turned onto the map."""

    def __init__(self, x0, y0, x1, y1, along_x=None):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.along_x = (x1 - x0) >= (y1 - y0) if along_x is None else along_x
        self.L = (x1 - x0) if self.along_x else (y1 - y0)
        self.W = (y1 - y0) if self.along_x else (x1 - x0)

    def tile(self, u, v):
        return (self.x0 + u, self.y0 + v) if self.along_x else (self.x0 + v, self.y0 + u)

    def across(self, u, v):
        """The edge across the length at u (u fixed), beside v: (x, y, 'V'|'H')."""
        return (self.x0 + u, self.y0 + v, "V") if self.along_x else (self.x0 + v, self.y0 + u, "H")

    def along(self, u, v):
        """The edge along the length at v (v fixed), beside u."""
        return (self.x0 + u, self.y0 + v, "H") if self.along_x else (self.x0 + v, self.y0 + u, "V")

    def corner(self, u, v):
        return self.tile(u, v)


def rect_lines(f: Frame, u0, v0, u1, v1, edges: set):
    for v in range(v0, v1):
        edges.add(f.across(u0, v))
        edges.add(f.across(u1, v))
    for u in range(u0, u1):
        edges.add(f.along(u, v0))
        edges.add(f.along(u, v1))


def line_pieces(edges: set, box, base: int) -> list:
    """Line pieces for edges on tile corners: (x, y, 'V') is the line down
    x from y to y+1, (x, y, 'H') along y from x to x+1. Each goes to the tile
    inside the box (x0, y0, x1, y1) - west and north edges of the tile past
    it, the east and south edges of the last row and column - and a tile's
    edges become as few pieces as the sheet has (corners first)."""
    _x0, _y0, x1, y1 = box
    sides: dict[tuple[int, int], set] = {}
    for x, y, d in edges:
        if d == "V":
            key, side = ((x - 1, y), "E") if x >= x1 else ((x, y), "W")
        else:
            key, side = ((x, y - 1), "S") if y >= y1 else ((x, y), "N")
        sides.setdefault(key, set()).add(side)
    out = []
    for (x, y), s in sides.items():
        pieces = []
        for pair in ("NW", "NE", "SE", "SW"):
            if set(pair) <= s:
                pieces.append(pair)
                s = s - set(pair)
        pieces += sorted(s)
        for layer, p in zip(LINE_LAYERS, pieces):
            out.append((x, y, 0, layer, f"street_trafficlines_01_{base + EDGE_ORDER.index(p)}"))
    return out


def fill(f: Frame, tile: str, u0=0, v0=0, u1=None, v1=None) -> list:
    u1 = f.L if u1 is None else u1
    v1 = f.W if v1 is None else v1
    return [(*f.tile(u, v), 0, "Floor", tile) for u in range(u0, u1) for v in range(v0, v1)]


def run_along_v(f: Frame, u, v0, v1, west_mid_east, north_mid_south) -> list:
    """A row of kit across the pitch at u, v0..v1-1, ends and middle: on the
    map a row (west, middle, east) or a column (north, middle, south)."""
    ends = north_mid_south if f.along_x else west_mid_east
    out = []
    for v in range(v0, v1):
        t = ends[0] if v == v0 else ends[2] if v == v1 - 1 else ends[1]
        out.append((*f.tile(u, v), 0, "Furniture", t))
    return out


# --- what goes on each kind -------------------------------------------------------------------
def courts_across(length, width) -> int:
    """Tennis courts side by side across a pitch this long (along the
    courts) and wide: one per real module width, as many as fit at the
    least; 0 if a court does not fit this way round."""
    if length < MIN_COURT_L or width < MIN_COURT_W:
        return 0
    return max(1, min(round(width / 18.3), width // MIN_MODULE_W))


def tennis_fit(f: Frame) -> tuple[bool, int]:
    """How well courts fit a frame: full length first, then how many."""
    return f.L >= COURT_L + 4, courts_across(f.L, f.W)


def tennis(f: Frame, gate_side: str) -> tuple[list, list]:
    """Courts side by side across the pitch, each in its module."""
    tiles = fill(f, RED)
    edges = set()
    n = courts_across(f.L, f.W)
    mw = f.W // n
    cw = COURT_W if mw >= COURT_W + 4 else 8
    cl = min(COURT_L, (f.L - 4) // 2 * 2)
    s = min(SERVICE, round(cl * 6.4 / 23.77))
    u0 = (f.L - cl) // 2
    mid = u0 + cl // 2
    nets = []
    for k in range(n):
        v0 = k * mw + (mw - cw) // 2
        tiles += fill(f, GREEN, u0, v0, u0 + cl, v0 + cw)
        rect_lines(f, u0, v0, u0 + cl, v0 + cw, edges)
        for v in (v0 + 1, v0 + cw - 1):                         # singles sidelines
            for u in range(u0, u0 + cl):
                edges.add(f.along(u, v))
        for u in (mid - s, mid + s):                            # service lines
            for v in range(v0 + 1, v0 + cw - 1):
                edges.add(f.across(u, v))
        for u in range(mid - s, mid + s):                       # centre service line
            edges.add(f.along(u, v0 + cw // 2))
        nets += run_along_v(f, mid, v0, v0 + cw, (SPORTS + "49", SPORTS + "50", SPORTS + "51"),
                            (SPORTS + "54", SPORTS + "53", SPORTS + "52"))
    tiles += line_pieces(edges, (f.x0, f.y0, f.x1, f.y1), LINES_BRIGHT) + nets
    return tiles, [("tall_chainlink", ring_with_gate(f, gate_side))]


def football(f: Frame, tags: dict) -> tuple[list, list]:
    tiles = []
    if (tags.get("surface") or "") == "artificial_turf":
        tiles += fill(f, GREEN)
    elif hard(tags):
        tiles += fill(f, TARMAC)
    m = 1 if min(f.L, f.W) >= 20 else 0                          # run-off inside the mapped pitch
    L, Wd = f.L - 2 * m, f.W - 2 * m
    edges = set()
    rect_lines(f, m, m, m + L, m + Wd, edges)
    half = m + L // 2
    for v in range(m, m + Wd):
        edges.add(f.across(half, v))
    cv = m + Wd // 2
    for depth_m, width_m in ((16.5, 40.3), (5.5, 18.3)):          # penalty and goal areas
        d = max(1, round(L * depth_m / 105))
        w = min(Wd - 2, max(2, round(Wd * width_m / 68)))
        a, b = cv - w // 2, cv - w // 2 + w
        if L < 30 and depth_m < 10:
            continue
        rect_lines(f, m, a, m + d, b, edges)
        rect_lines(f, m + L - d, a, m + L, b, edges)
    r = max(2, round(Wd * 9.15 / 68))
    edges |= circle_edges(f, half, cv, r)
    tiles += line_pieces(edges, (f.x0, f.y0, f.x1, f.y1), LINES_BRIGHT)
    g = 6 if Wd >= 24 else 4
    for u in (m, m + L - 1):
        tiles += run_along_v(f, u, cv - g // 2, cv - g // 2 + g, (SPORTS + "19", SPORTS + "20", SPORTS + "21"),
                             (SPORTS + "18", SPORTS + "17", SPORTS + "16"))
    return tiles, []


def circle_edges(f: Frame, cu, cv, r) -> set:
    """A ring of radius r round the tile corner (cu, cv), stepped along tile edges."""
    inside = set()
    for u in range(cu - r - 1, cu + r + 1):
        for v in range(cv - r - 1, cv + r + 1):
            if (u + 0.5 - cu) ** 2 + (v + 0.5 - cv) ** 2 <= r * r:
                inside.add((u, v))
    edges = set()
    for u, v in inside:
        if (u - 1, v) not in inside:
            edges.add(f.across(u, v))
        if (u + 1, v) not in inside:
            edges.add(f.across(u + 1, v))
        if (u, v - 1) not in inside:
            edges.add(f.along(u, v))
        if (u, v + 1) not in inside:
            edges.add(f.along(u, v + 1))
    return edges


# Vanilla's centre circle, 4 x 4 round the tile corner (2, 2) of the stamp, as
# it lies on a court running along x; the circle is the same either way.
CIRCLE = {(0, 0): 112, (1, 0): 113, (2, 0): 114, (0, 1): 108, (2, 1): 115, (3, 1): 116,
          (0, 2): 109, (1, 2): 110, (2, 2): 118, (3, 2): 117, (1, 3): 111, (2, 3): 119}


def court(f: Frame) -> tuple[list, list]:
    tiles = fill(f, TARMAC)
    m = 1 if min(f.L, f.W) >= 9 else 0
    L, Wd = min(28, f.L - 2 * m), min(15, f.W - 2 * m)
    u0, v0 = (f.L - L) // 2, (f.W - Wd) // 2
    edges = set()
    rect_lines(f, u0, v0, u0 + L, v0 + Wd, edges)
    half, cv = u0 + L // 2, v0 + Wd // 2
    for v in range(v0, v0 + Wd):
        edges.add(f.across(half, v))
    kd, kw = max(2, round(L * 5.8 / 28)), max(2, round(Wd * 4.9 / 15))
    rect_lines(f, u0, cv - kw // 2, u0 + kd, cv - kw // 2 + kw, edges)
    rect_lines(f, u0 + L - kd, cv - kw // 2, u0 + L, cv - kw // 2 + kw, edges)
    tiles += line_pieces(edges, (f.x0, f.y0, f.x1, f.y1), LINES_FADED)
    for (a, b), t in CIRCLE.items():
        x, y = (f.tile(half - 2 + a, cv - 2 + b) if f.along_x else f.tile(half - 2 + b, cv - 2 + a))
        tiles.append((x, y, 0, "FloorGrime2", SPORTS + str(t)))
    # A hoop at each end, in the run-off past the end line where there is one.
    for u, end in ((u0 - 1 if u0 else 0, "start"), (u0 + L if u0 + L < f.L else f.L - 1, "end")):
        x, y = f.tile(u, cv)
        board = {(True, "start"): 25, (True, "end"): 27, (False, "start"): 24, (False, "end"): 26}[(f.along_x, end)]
        tiles += [(x, y, 0, "Furniture", SPORTS + "33"), (x, y, 1, "Furniture", SPORTS + str(board))]
    return tiles, []


def nets(f: Frame) -> tuple[list, list]:
    tiles = fill(f, GREEN)
    lanes = max(1, round(f.W / 3.5))
    runs = []
    pts = [f.corner(f.L, 0), f.corner(0, 0), f.corner(0, f.W), f.corner(f.L, f.W)]
    runs.append(("tall_chainlink", [pts]))
    for k in range(1, lanes):
        v = round(k * f.W / lanes)
        runs.append(("tall_chainlink", [[f.corner(0, v), f.corner(f.L, v)]]))
    return tiles, runs


def playground(f: Frame, gate_side: str) -> tuple[list, list]:
    tiles = []
    taken = np.zeros((f.y1 - f.y0, f.x1 - f.x0), bool)
    # Kit spread over the whole of it: a piece for each KIT_AREA squares, each as near the
    # middle of its share of the ground as it fits with a tile clear all round.
    H, W = taken.shape
    want = max(2, min(KIT_MOST, H * W // KIT_AREA))
    rows = max(1, min(want, round((want * H / W) ** 0.5)))
    for k in range(want):
        r = k * rows // want
        first, after = -(-r * want // rows), -(-(r + 1) * want // rows)       # this row's pieces
        stamp = KIT[KIT_ORDER[k % len(KIT_ORDER)]]
        sw = max(a for a, _ in stamp) + 1
        sh = max(b for _, b in stamp) + 1
        cx, cy = (k - first + 0.5) * W / (after - first), (r + 0.5) * H / rows
        spots = [(x, y) for y in range(1, H - sh) for x in range(1, W - sw)
                 if not taken[y - 1:y + sh + 1, x - 1:x + sw + 1].any()]
        if not spots:
            continue
        spot = min(spots, key=lambda s: ((s[0] + sw / 2 - cx) ** 2 + (s[1] + sh / 2 - cy) ** 2, s))
        x, y = spot
        taken[y - 1:y + sh + 1, x - 1:x + sw + 1] = True
        for yy in range(y - 1, y + sh + 1):            # the pad
            for xx in range(x - 1, x + sw + 1):
                tiles.append((f.x0 + xx, f.y0 + yy, 0, "Floor", SAND))
        for (a, b), ids in stamp.items():
            for layer, t in zip(KIT_LAYERS, ids):
                tiles.append((f.x0 + x + a, f.y0 + y + b, 0, layer, PARK + str(t)))
    return tiles, [("black_metal", ring_with_gate(f, gate_side))]


def ring_with_gate(f: Frame, side: str) -> list:
    """The pitch's outline as one open line, a tile left out as the gate two
    tiles in from a corner on the given side (map side: N, S, W, E)."""
    x0, y0, x1, y1 = f.x0, f.y0, f.x1, f.y1
    ring = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    start = {"N": 0, "E": 1, "S": 2, "W": 3}[side]
    a, b = ring[start], ring[(start + 1) % 4]
    dx, dy = (b[0] > a[0]) - (b[0] < a[0]), (b[1] > a[1]) - (b[1] < a[1])
    g0 = (a[0] + 2 * dx, a[1] + 2 * dy)
    g1 = (g0[0] + dx, g0[1] + dy)
    rest = [ring[(start + k) % 4] for k in range(1, 5)]
    return [[g1] + rest + [g0]]


def square_up(poly: Polygon, blocked, W, H):
    """The pitch as a grid rectangle: its own centre and size, turned to the
    nearer axis, then shrunk side by side off blocked tiles. None if it ends
    up too small."""
    mr = poly.minimum_rotated_rectangle
    xs, ys = mr.exterior.coords.xy
    e0 = math.hypot(xs[1] - xs[0], ys[1] - ys[0])
    e1 = math.hypot(xs[2] - xs[1], ys[2] - ys[1])
    ang = math.degrees(math.atan2(ys[1] - ys[0], xs[1] - xs[0])) % 180
    first_along_x = ang < 45 or ang > 135
    wx, wy = (e0, e1) if first_along_x else (e1, e0)
    c = poly.centroid
    x0, y0 = int(round(c.x - wx / 2)), int(round(c.y - wy / 2))
    x1, y1 = x0 + int(round(wx)), y0 + int(round(wy))
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    want = (x1 - x0) * (y1 - y0)
    while x1 - x0 >= MIN_SIDE and y1 - y0 >= MIN_SIDE:
        sub = blocked[y0:y1, x0:x1]
        if not sub.any():
            break
        counts = {"W": sub[:, 0].sum(), "E": sub[:, -1].sum(), "N": sub[0, :].sum(), "S": sub[-1, :].sum()}
        side = max(counts, key=counts.get)
        if counts[side] == 0:
            # Blocked only inside: take the side nearest the blocked tiles.
            ry, rx = np.nonzero(sub)
            near = {"W": rx.min(), "E": sub.shape[1] - 1 - rx.max(),
                    "N": ry.min(), "S": sub.shape[0] - 1 - ry.max()}
            side = min(near, key=near.get)
        if side == "W":
            x0 += 1
        elif side == "E":
            x1 -= 1
        elif side == "N":
            y0 += 1
        else:
            y1 -= 1
    if x1 - x0 < MIN_SIDE or y1 - y0 < MIN_SIDE or (x1 - x0) * (y1 - y0) < SHRINK_KEEP * want:
        return None
    return x0, y0, x1, y1


def gate_side(box, street) -> str:
    """The side of a box facing the nearest street."""
    x0, y0, x1, y1 = box
    H, W = street.shape
    best = None
    for side, (dx, dy), (sx, sy) in (("N", (0, -1), ((x0 + x1) // 2, y0)), ("S", (0, 1), ((x0 + x1) // 2, y1 - 1)),
                                     ("W", (-1, 0), (x0, (y0 + y1) // 2)), ("E", (1, 0), (x1 - 1, (y0 + y1) // 2))):
        for k in range(1, 80):
            x, y = sx + dx * k, sy + dy * k
            if not (0 <= x < W and 0 <= y < H):
                break
            if street[y, x]:
                if best is None or k < best[0]:
                    best = (k, side)
                break
    return best[1] if best else "S"


# --- the map ------------------------------------------------------------------------------------
SCALE_SLACK = 0.01                 # the sizes above are metres and squares alike
FENCE_CLEAR = 2                    # squares round a fenced pitch no other fence is laid in
RAIL = 8                           # street_context._road_weight's railway


def _raster(poly, shape):
    """The squares whose middle is inside a shape: (rows, columns)."""
    minx, miny, maxx, maxy = poly.bounds
    x0, y0 = max(0, int(minx)), max(0, int(miny))
    x1, y1 = min(shape[1], int(maxx) + 1), min(shape[0], int(maxy) + 1)
    if x1 <= x0 or y1 <= y0:
        return np.zeros(0, int), np.zeros(0, int)
    xs, ys = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    r, c = np.nonzero(shapely.contains_xy(poly, xs, ys))
    return r + y0, c + x0


def outlines(out_dir: str, info: dict, map_name: str, proj) -> list:
    """Every pitch and playground where Generate drew it: [(kind, tags, outline)], biggest first.
    What was drawn by hand counts, and what was taken off the map does not."""
    from generator import edits, osm
    from generator.octilinear import replay
    from generator.renderer import _is_polygon, classify

    from .street_context import _drawn_features
    bbox = info.get("bbox") or {}
    cache = (os.path.join(out_dir, info["osm_cache"]) if info.get("osm_cache")
             else osm.cache_path(out_dir, map_name))
    wanted = (tuple(info["osm_bbox"]) if info.get("osm_bbox")
              else tuple(bbox.get(k) for k in ("south", "west", "north", "east")))
    feats = [] if info.get("drawn_only") else osm.load_cache(cache, wanted, filters=None) or []
    feats = osm.proposed_roads(feats, info.get("include_proposed_roads", 0))
    changes = edits.clean(knoxfiles.read(os.path.join(out_dir, f"{map_name}_edits.json"),
                                         "the changes to the map", default=None))
    if edits.count(changes):
        feats, _used = edits.apply(feats, changes)
    feats = feats + _drawn_features(out_dir, map_name)
    if not any(kind_of(f.tags) for f in feats):
        return []
    if info.get("straight_roads"):
        replay(feats, proj, classify, _is_polygon, info, out_dir, map_name)
    out = []
    for f in feats:
        kind = kind_of(f.tags) if f.kind != "node" else None
        if not kind:
            continue
        rings = [f.geometry] if f.kind == "way" else [ring for role, ring in f.role_geoms if role != "inner"]
        shapes = [Polygon([proj.to_px(lat, lon) for lat, lon in ring]).buffer(0) for ring in rings if len(ring) >= 4]
        shapes = [g for s in shapes for g in getattr(s, "geoms", [s]) if g.area >= MIN_SIDE * MIN_SIDE]
        if shapes:
            out.append((kind, f.tags, max(shapes, key=lambda g: g.area)))
    return sorted(out, key=lambda p: (-p[2].area, p[0], p[2].bounds))


class Pitches:
    """The pitches of one map, for the length of a Build."""

    def __init__(self, shape):
        self.mask = np.zeros(shape, bool)         # what they take: no yard, prop or garden on it
        self.sand = np.zeros(shape, bool)         # a playground's sand past its railings
        self.ground: list = []                    # (box, colour)
        self.tiles: list = []                     # loose tiles, as structures.pack_loose takes them
        self.fences: list = []                    # (points, style), as build_fences takes them
        self.boxes: list = []                     # (box, whether it is fenced)
        self.count: Counter = Counter()
        self.no_room = 0

    def over(self, occupied):
        """The ground taken, for what must keep off the pitches. (Not for the fences: a pitch is
        no building, and has its own.)"""
        return occupied | self.mask

    def back(self, occupied, taken):
        """What has been claimed in `over` since, claimed in `occupied` too."""
        return occupied | (taken & ~self.mask)

    def paint(self, out_dir: str, map_name: str) -> None:
        """The pitches into the ground and vegetation Build has painted."""
        from PIL import Image
        bmp, veg_bmp = (os.path.join(out_dir, f"{map_name}{s}.bmp") for s in ("", "_veg"))
        h, w = self.mask.shape
        ground = read_rgb(bmp).copy()
        ground[:h, :w][self.sand & np.all(ground[:h, :w] == C.SAND, axis=2)] = C.MEDIUM_GRASS
        for (x0, y0, x1, y1), colour in self.ground:
            ground[y0:y1, x0:x1] = colour
        knoxfiles.save(Image.fromarray(ground), bmp, format="BMP")
        if os.path.exists(veg_bmp):
            veg = read_rgb(veg_bmp).copy()
            veg[:h, :w][self.mask] = C.VEG_NOTHING
            knoxfiles.save(Image.fromarray(veg), veg_bmp, format="BMP")

    def clear(self, lines: list) -> list:
        """Other fences (points, ...) less what would stand on a pitch, or run beside its own fence."""
        zone = unary_union([box(*b).buffer(FENCE_CLEAR if fenced else -0.5, join_style=2) for b, fenced in self.boxes])
        out = []
        for pts, *rest in lines:
            line = LineString(pts) if len(pts) >= 2 else None
            if line is None or not line.intersects(zone):
                out.append((pts, *rest))
                continue
            left = line.difference(zone)
            out += [(list(g.coords), *rest) for g in getattr(left, "geoms", [left])
                    if g.geom_type == "LineString" and g.length >= 1.0]
        return out


def plan(out_dir: str, map_name: str, info: dict, proj, settings, occupied, road_hierarchy, roads,
         part_of_map: bool = False) -> Pitches | None:
    """The map's pitches, or None: the setting is off, there are none, or they cannot be laid here.
    `roads`: street_context._road_weight, the streets and the railway."""
    if not settings.sports_pitches:
        return None
    if part_of_map:
        print("sports pitches        : left as ground, the map is too big (it is built in parts)")
        return None
    found = outlines(out_dir, info, map_name, proj)
    if not found:
        return None
    if abs(float(info["meters_per_tile"]) - 1.0) > SCALE_SLACK:
        print("sports pitches        : left as ground, they need 1 m per tile")
        return None
    if road_hierarchy is None or roads is None:
        print("sports pitches        : left as ground, the map has no record of its streets (generate it again)")
        return None
    H, W = occupied.shape
    base = os.path.join(out_dir, f"{map_name}_ground_base.bmp")
    ground = read_rgb(base if os.path.exists(base) else os.path.join(out_dir, f"{map_name}.bmp"), crop=(H, W))
    street = road_hierarchy[:H, :W] > 0
    blocked = occupied | street | (roads >= RAIL) | np.all(ground == C.WATER, axis=2)
    blocked |= np.all(ground == C.PALE_CONCRETE, axis=2)      # a pavement or a square, recorded or not
    for x, y, *_rest in (knoxfiles.read(os.path.join(out_dir, f"{map_name}_structures.json"),
                                        "the bridges and monuments", default={}) or {}).get("tiles") or ():
        if 0 <= x < W and 0 <= y < H:
            blocked[y, x] = True
    made = Pitches((H, W))
    for kind, tags, poly in found:
        if not (0 <= poly.centroid.x < W and 0 <= poly.centroid.y < H):
            continue
        place = square_up(poly, blocked, W, H) if kind != "lawn" else None
        if place is None and kind != "lawn":
            made.no_room += 1
            continue
        frame = Frame(*place) if place else None
        if kind == "tennis":
            # along the pitch, or across it where more courts fit that way; full-length ones first
            other = Frame(*place, along_x=not frame.along_x)
            frame = other if tennis_fit(other) > tennis_fit(frame) else frame
            kind = "tennis" if courts_across(frame.L, frame.W) else "lawn"
        if kind == "lawn":
            here = np.zeros((H, W), bool)
            here[_raster(poly, (H, W))] = True
            here &= ~blocked
            made.mask |= here
            blocked |= here
            made.count[kind] += bool(here.any())
            continue
        gate = gate_side(place, street)
        x0, y0, x1, y1 = place
        if kind == "tennis":
            t, rings = tennis(frame, gate)
        elif kind == "football":
            t, rings = football(frame, tags)
            if not hard(tags) and tags.get("surface") != "artificial_turf":
                made.ground.append((place, C.MEDIUM_GRASS))
        elif kind == "court":
            t, rings = court(frame)
        elif kind == "nets":
            t, rings = nets(frame)
        else:
            t, rings = playground(frame, gate)
            spill = np.zeros((H, W), bool)
            spill[_raster(poly.buffer(1), (H, W))] = True
            spill[y0:y1, x0:x1] = False
            made.sand |= spill
            made.ground.append((place, C.SAND))
        made.tiles += [piece for piece in t if 0 <= piece[0] < W and 0 <= piece[1] < H]
        made.fences += [(line, style) for style, lines in rings for line in lines]
        made.boxes.append((place, bool(rings)))
        made.mask[y0:y1, x0:x1] = True
        blocked[y0:y1, x0:x1] = True
        made.count[kind] += 1
    print("sports pitches        : " + (", ".join(f"{n} {k}" for k, n in sorted(made.count.items()) if n) or "none")
          + (f"; no room for {made.no_room}" if made.no_room else ""))
    return made if made.mask.any() else None
