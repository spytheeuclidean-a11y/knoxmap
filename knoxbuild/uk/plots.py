"""Garden plots, and the boundaries between them.

Every square of a street block that is no street, footpath, water, railway, car park or
open land is some property's:

  1. Each block is cut on the grid, through the widest gaps between its buildings, until
     each piece holds one property (`cut`). Houses that share a wall part along it.
  2. Outside land mapped as residential a plot reaches OPEN squares from its house at most.
  3. A bit cut off from its building goes to the plot it borders most, as does a gap of
     up to GAP squares between plots.
  4. Every edge between two plots, or a plot and what is beside it, is a boundary if a
     home is on either side of it. A street's run of fronts is all of one kind and one
     style, and so is a block of gardens backing onto each other (BLOCK_PLOTS at most): a
     hedge where the LiDAR shows one along the whole of it, else a fence, low at the front.

The fences are the game's (knoxbuild/fences.py) and a hedge is bushes, as in the GB
profile's front gardens.
"""
from __future__ import annotations

import zlib
from collections import Counter

import numpy as np
import shapely
from shapely.geometry import LineString, Polygon

from generator import pz_colors as C
from generator.renderer import _is_polygon, classify

from .. import yards
from ..bitmaps import same_colour
from .grid import box_mean, dilate, label, nearest, opened

OPEN = 30                 # squares a plot reaches past its house off residential land
GAP = 4                   # land this wide or less between plots goes to one of them
OUTBUILDING = 30          # a building this small or less (square metres) has no plot of its own
VERGE = 3                 # open ground this near the street is the street's: a boundary behind it is a front
PAVEMENT = 4              # slabs this near a carriageway are its pavement
PATH_HALF = 1.0           # squares either side of a footpath's line
MIN_GARDEN = 4            # a plot with fewer squares than this beyond its house has no back fence
BLOCK_PLOTS = 12
FRONT_JOIN = 2            # a run of fronts carries on across a gap this wide (a drive's mouth)
FRONT_MARGIN = 0.5        # a side this much nearer the street than both houses parts front gardens: low
HEDGE_SHARE = 0.35        # of a group's length showing hedge in the LiDAR: it is hedge
HEDGE_M = (1.0, 5.0)      # ...this high, and lower HEDGE_FLANK metres to either side
HEDGE_FLANK = 3.0
DENSITY = 20              # squares round a plot its built-up share is measured over
TOWN = 0.22               # ...this much of them under buildings: in town, its front open onto the street
NOT_GARDEN_PATH = {"sidewalk", "crossing", "traffic_island"}
# Land that is no one's garden.
OPEN_LAND = {
    "landuse": {"farmland", "meadow", "orchard", "vineyard", "allotments", "recreation_ground", "village_green",
                "greenfield", "plant_nursery", "forest", "cemetery", "construction", "brownfield", "railway"},
    "leisure": {"park", "pitch", "playground", "recreation_ground", "golf_course", "nature_reserve", "common",
                "sports_centre", "track"},
    "natural": {"wood", "scrub", "grassland", "heath", "wetland"},
    "amenity": {"parking"},
}
RESIDENTIAL = {"residential", "commercial"}
NOT_HOME_TAGS = {"church", "chapel", "cathedral", "mosque", "synagogue", "temple", "school", "college", "university",
                 "kindergarten", "hospital", "civic", "public", "government", "industrial", "warehouse",
                 "train_station", "transportation", "sports_hall", "fire_station", "garage", "garages", "retail",
                 "commercial", "supermarket", "office", "hotel"}
SHED_TAGS = {"shed", "garage", "garages", "hut", "service", "toilets", "boathouse", "greenhouse", "carport", "roof"}
NOT_HOME_AREAS = {"schoolyard", "cemetery", "hospital_grounds", "worship_grounds", "industrial", "military"}
HEDGE = "hedge"


def raster(poly, shape):
    """The squares whose middle is inside a shape: (rows, columns)."""
    none = np.zeros(0, int)
    if poly.is_empty:
        return none, none
    minx, miny, maxx, maxy = poly.bounds
    x0, y0 = max(0, int(np.floor(minx))), max(0, int(np.floor(miny)))
    x1, y1 = min(shape[1], int(np.ceil(maxx))), min(shape[0], int(np.ceil(maxy)))
    if x1 <= x0 or y1 <= y0:
        return none, none
    xs, ys = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    r, c = np.nonzero(shapely.contains_xy(poly, xs, ys))
    return r + y0, c + x0


def cuts_on(members, box, axis):
    """Straight cuts across one axis that pass through no member: (gap, position, members
    before, members after), one per gap between them (a party wall is a gap of 0)."""
    lo, hi = (0, 2) if axis == 0 else (1, 3)
    spans = sorted((box[m][lo], box[m][hi]) for m in members)
    end = spans[0][1]
    for a, b in spans[1:]:
        if a >= end:
            c = (end + a) // 2
            before = [m for m in members if box[m][hi] <= c]
            after = [m for m in members if box[m][lo] >= c]
            if len(before) + len(after) == len(members):
                yield a - end, c, before, after
        end = max(end, b)


def cut(members, box, area):
    """[(member, (x0, y0, x1, y1))]: `area` shared out between its members by straight cuts
    along the grid through the widest gaps, so each gets a rectangle of it."""
    out, stack = [], [(members, area)]
    while stack:
        mem, (x0, y0, x1, y1) = stack.pop()
        if len(mem) == 1:
            out.append((mem[0], (x0, y0, x1, y1)))
            continue
        ways = [(gap, -abs(len(a) - len(b)), -axis, c, a, b)
                for axis in (0, 1) for gap, c, a, b in cuts_on(mem, box, axis)]
        if ways:
            _gap, _even, axis, c, before, after = max(ways, key=lambda w: w[:4])
            axis = -axis
        else:                                     # none: straight through, between the two middle ones
            mids = {m: ((box[m][0] + box[m][2]) / 2, (box[m][1] + box[m][3]) / 2) for m in mem}
            axis = max((0, 1), key=lambda a: max(mids[m][a] for m in mem) - min(mids[m][a] for m in mem))
            order = sorted(mem, key=lambda m: (mids[m][axis], m))
            h = len(order) // 2
            c = round((mids[order[h - 1]][axis] + mids[order[h]][axis]) / 2)
            before, after = order[:h], order[h:]
        stack.append((before, (x0, y0, c, y1) if axis == 0 else (x0, y0, x1, c)))
        stack.append((after, (c, y0, x1, y1) if axis == 0 else (x0, c, x1, y1)))
    return out


class Plots:
    """`plot`: each square's plot, from 1 (0: none); `homes[k]`: whether plot k is a home's."""

    def __init__(self, layout, geo: dict, ground, hierarchy, areas):
        self.layout = layout
        data = layout.data
        H, W = ground.shape[:2]
        self.shape = (H, W)
        self._buildings(geo, areas)
        carriage = np.any([same_colour(ground, c) for c in (C.MEDIUM_ASPHALT, C.DARKEST_ASPHALT, C.DARK_POTHOLE,
                                                             C.LIGHT_POTHOLE)], axis=0)
        self.street = carriage | (same_colour(ground, C.PALE_CONCRETE) & dilate(carriage, PAVEMENT))
        if hierarchy is not None:                 # a street's verge, between its kerb and its pavement
            self.street |= hierarchy[:H, :W] >= 2
        self.street &= self.bid == 0
        self.path = np.zeros((H, W), bool)
        water = same_colour(ground, C.WATER)
        self.closed = water.copy()                # a river's bank, a pitch: no boundary along it
        taken = water | opened(same_colour(ground, C.DARK_ASPHALT), 2)
        taken |= layout.rail
        for f in data.drawn:
            cls = classify(f.tags)
            if f.kind == "way" and not _is_polygon(f) and len(f.geometry) >= 2:
                if (cls in ("dirt_path", "paved_path") and f.tags.get("footway") not in NOT_GARDEN_PATH
                        and f.tags.get("highway") != "steps"):
                    self.path[raster(LineString(data.px(f.geometry)).buffer(PATH_HALF), (H, W))] = True
            elif any(f.tags.get(k) in vals for k, vals in OPEN_LAND.items()):
                for ring in data.rings(f)[0]:
                    taken[raster(Polygon(ring).buffer(0), (H, W))] = True
        self.path &= ~self.street & (self.bid == 0)
        land = (~(self.street | self.path | taken)) | (self.bid > 0)
        self._cut(land, areas)
        self._tidy(land)
        self._measure()

    def _buildings(self, geo, areas):
        data = self.layout.data
        self.bid = np.zeros(self.shape, np.int32)     # 1 + index into blds
        self.blds: list[dict] = []
        for ft in geo["features"]:
            tags = ft.get("properties") or {}
            geom = ft.get("geometry") or {}
            if geom.get("type") != "Polygon":
                continue
            poly = Polygon([data.proj.to_px(lat, lon) for lon, lat in geom["coordinates"][0]]).buffer(0)
            rr, cc = raster(poly, self.shape)
            free = self.bid[rr, cc] == 0
            rr, cc = rr[free], cc[free]
            if not len(rr):
                continue
            btag = (tags.get("building") or "").lower()
            x0, y0, x1, y1 = int(cc.min()), int(rr.min()), int(cc.max()) + 1, int(rr.max()) + 1
            i = tags.get("uk:placed")
            # pieces of one building are one property, unless it is a row cut into homes
            prop = (i, tags["uk:piece"] if tags.get("uk:home") else 0) if i is not None else len(self.blds)
            shop = bool(tags.get("shop") or tags.get("amenity") or i in self.layout.placed.in_use)
            self.blds.append({
                "i": i, "prop": prop, "box": (x0, y0, x1, y1), "shop": shop,
                "out": len(rr) <= OUTBUILDING or btag in SHED_TAGS,
                "home": not (btag in NOT_HOME_TAGS or tags.get("amenity") or tags.get("office")
                             or areas.category_at((x0 + x1) / 2, (y0 + y1) / 2) in NOT_HOME_AREAS)})
            self.bid[rr, cc] = len(self.blds)

    def _cut(self, land, areas):
        """Steps 1 and 2."""
        self.plot = np.zeros(self.shape, np.int32)
        self.owner: list[int] = [-1]              # plot -> its property's main building
        residential = areas.mask(RESIDENTIAL, self.shape[1], self.shape[0])
        blocks, _n = label(land)
        members: dict[int, dict] = {}
        for j, b in enumerate(self.blds):
            if b["out"]:
                continue
            rr, cc = np.nonzero(self.bid[b["box"][1]:b["box"][3], b["box"][0]:b["box"][2]] == j + 1)
            k = int(blocks[rr[0] + b["box"][1], cc[0] + b["box"][0]])
            members.setdefault(k, {}).setdefault(b["prop"], []).append(j)
        for k, props in members.items():
            box, main = {}, []
            for js in props.values():
                js.sort(key=lambda j: (-int((self.blds[j]["box"][2] - self.blds[j]["box"][0])
                                            * (self.blds[j]["box"][3] - self.blds[j]["box"][1])), j))
                bs = [self.blds[j]["box"] for j in js]
                box[js[0]] = (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs))
                main.append(js[0])
            for j, (x0, y0, x1, y1) in cut(main, box, (0, 0, self.shape[1], self.shape[0])):
                bx0, by0, bx1, by1 = box[j]
                if not residential[min(self.shape[0] - 1, (by0 + by1) // 2), min(self.shape[1] - 1, (bx0 + bx1) // 2)]:
                    x0, y0, x1, y1 = max(x0, bx0 - OPEN), max(y0, by0 - OPEN), min(x1, bx1 + OPEN), min(y1, by1 + OPEN)
                sl = np.s_[max(0, y0):max(0, y1), max(0, x0):max(0, x1)]
                self.owner.append(j)
                here = self.plot[sl]
                here[blocks[sl] == k] = len(self.owner) - 1

    def _tidy(self, land):
        """Step 3."""
        for k in range(1, len(self.owner)):
            x0, y0, x1, y1 = self._extent(k)
            if x1 <= x0:
                continue
            here = self.plot[y0:y1, x0:x1]
            lab, n = label(here == k)
            if n < 2:
                continue
            mine = np.bincount(lab[(self.bid[y0:y1, x0:x1] == self.owner[k] + 1)], minlength=n + 1)
            mine[0] = -1
            keep = int(np.argmax(mine))
            for p in range(1, n + 1):
                if p != keep:
                    bit = lab == p
                    here[bit] = self._bordering(y0, x0, bit, k)
        # gaps: land in no plot, too thin to be open ground
        bare = land & (self.plot == 0)
        pieces, n = label(bare)
        wide = np.zeros(n + 1, bool)              # ...the edges of open ground are not
        wide[np.unique(pieces[opened(bare, GAP // 2)])] = True
        thin = bare & ~wide[pieces]
        if thin.any():
            dist, iy, ix = nearest(self.plot > 0, GAP)
            fill = thin & (dist <= GAP)
            self.plot[fill] = self.plot[iy[fill], ix[fill]]

    def _extent(self, k):
        j = self.owner[k]
        x0, y0, x1, y1 = self.blds[j]["box"]
        r = 150
        sl = np.s_[max(0, y0 - r):y1 + r, max(0, x0 - r):x1 + r]
        ys, xs = np.nonzero(self.plot[sl] == k)
        if not len(ys):
            return 0, 0, 0, 0
        ox, oy = sl[1].start, sl[0].start
        return ox + int(xs.min()), oy + int(ys.min()), ox + int(xs.max()) + 1, oy + int(ys.max()) + 1

    def _bordering(self, y0, x0, bit, k) -> int:
        """The plot a bit of land borders most, not k (0: none)."""
        ys, xs = np.nonzero(bit)
        ys, xs = ys + y0, xs + x0
        seen: Counter = Counter()
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            yy, xx = ys + dy, xs + dx
            on = (yy >= 0) & (xx >= 0) & (yy < self.shape[0]) & (xx < self.shape[1])
            seen.update(self.plot[yy[on], xx[on]].tolist())
        seen.pop(0, None)
        seen.pop(k, None)
        return min(seen, key=lambda p: (-seen[p], p)) if seen else 0

    def _measure(self):
        n = len(self.owner)
        self.homes = np.array([False] + [self.blds[j]["home"] for j in self.owner[1:]])
        self.shop = np.array([False] + [self.blds[j]["shop"] for j in self.owner[1:]])
        garden = np.bincount(self.plot[(self.bid == 0)], minlength=n)
        self.bare = garden < MIN_GARDEN
        built = box_mean(self.bid > 0, DENSITY)
        mid = [self.blds[j]["box"] for j in self.owner[1:]]
        self.town = np.array([False] + [built[min(self.shape[0] - 1, (b[1] + b[3]) // 2),
                                             min(self.shape[1] - 1, (b[0] + b[2]) // 2)] >= TOWN for b in mid])
        self.to_street = nearest(self.street, 60)[0]
        # how near the street each house comes
        self.house_at = np.full(n, np.inf)
        ys, xs = np.nonzero((self.bid > 0) & (self.plot > 0))
        np.minimum.at(self.house_at, self.plot[ys, xs], self.to_street[ys, xs])

    # ---- step 4 ----------------------------------------------------------------------

    def edges(self) -> list:
        """Every boundary square edge: (x, y, side, home's plot, other plot or 0, front), `side` the
        edge of square (x, y) it is on: "W" or "N"."""
        out = []
        verge = (self.plot == 0) & (self.bid == 0) & ~self.path & (self.to_street <= VERGE)
        for side, a, b in (("W", np.s_[:, :-1], np.s_[:, 1:]), ("N", np.s_[:-1, :], np.s_[1:, :])):
            pa, pb = self.plot[a], self.plot[b]
            here = (pa != pb) & (self.homes[pa] | self.homes[pb])
            for beside in (self.bid > 0, self.closed):    # (nor along a house's own wall)
                here &= ~(beside[a] | beside[b])
            for y, x in zip(*np.nonzero(here)):
                y, x = int(y), int(x)
                (y1, x1) = (y, x + 1) if side == "W" else (y + 1, x)
                first, second = int(pa[y, x]), int(pb[y, x])
                inside, beyond, at = (first, second, (y1, x1)) if self.homes[first] else (second, first, (y, x))
                front = beyond == 0 and bool(self.street[at] or verge[at])
                if front and (self.shop[inside] or (self.town[inside] and self.house_at[inside] <= VERGE)):
                    continue                      # a shop's forecourt, a town house on its pavement
                if not front and self.bare[inside] and (beyond == 0 or self.bare[beyond]):
                    continue
                out.append((x1, y1, side, inside, beyond, front))
        return out

    def _hedge_at(self, x, y, side, k) -> bool:
        """Whether the LiDAR shows a hedge where this edge really is."""
        i = self.blds[self.owner[k]]["i"]
        heights = self.layout.heights
        if heights is None or i is None or i not in self.layout.placed.ground.frames:
            return False
        mid = (x, y + 0.5) if side == "W" else (x + 0.5, y)
        step = (1.0, 0.0) if side == "W" else (0.0, 1.0)
        pts = [(mid[0] + step[0] * d, mid[1] + step[1] * d)
               for d in (-HEDGE_FLANK, -1.0, 0.0, 1.0, HEDGE_FLANK)]
        real = [self.layout.placed.real(i, *p) for p in pts]
        e, n = zip(*[self.layout.bng_point(*p) for p in real])
        z = heights.at(e, n)
        return bool(HEDGE_M[0] <= z[1:4].max() <= HEDGE_M[1] and min(z[0], z[4]) < HEDGE_M[0])

    def boundaries(self) -> list:
        """The edges with the style of each: [(x, y, side, home's plot, front, style)]."""
        edges = self.edges()
        parent = list(range(len(self.owner)))

        def root(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a
        shared: Counter = Counter()
        for _x, _y, _s, k, o, front in edges:
            if o and not front:
                shared[(min(k, o), max(k, o))] += 1
        size = [1] * len(parent)
        for (a, b), _n in sorted(shared.items(), key=lambda kv: (-kv[1], kv[0])):
            ra, rb = root(a), root(b)
            if ra != rb and size[ra] + size[rb] <= BLOCK_PLOTS:
                parent[ra] = rb
                size[rb] += size[ra]
        runs = np.zeros(self.shape, bool)
        for x, y, _s, _k, _o, front in edges:
            if front:
                runs[y, x] = True
        runs, _n = label(dilate(runs, FRONT_JOIN), corners=True)
        votes: dict = {}
        group_of = []
        for x, y, side, k, o, front in edges:
            g = ("front", int(runs[y, x])) if front else ("back", root(k))
            group_of.append(g)
            v = votes.setdefault(g, [0, 0])
            v[0] += 1
            v[1] += self._hedge_at(x, y, side, k)
        out = []
        for (x, y, side, k, o, front), g in zip(edges, group_of):
            low = front or (o > 0 and self.to_street[y, x] < min(self.house_at[k], self.house_at[o]) - FRONT_MARGIN)
            n, hedge = votes[g]
            if hedge >= HEDGE_SHARE * n:
                style = HEDGE
            else:
                styles, weights = ((yards.GB_FRONT_STYLES, yards.GB_FRONT_WEIGHTS) if low
                                   else (yards.GB_YARD_FENCE_STYLES, yards.GB_YARD_FENCE_WEIGHTS))
                at = zlib.crc32(repr(g).encode()) % sum(weights)
                for style, w in zip(styles, weights):
                    at -= w
                    if at < 0:
                        break
                if style == HEDGE and not front:
                    style = yards.GB_FRONT_STYLES[0]  # a hedge the LiDAR has not seen: only along the street
            out.append((x, y, side, k, front, style))
        return out


def lay(plots: Plots, ground, veg) -> tuple[list, int]:
    """The boundaries laid once the paths and drives are painted: the fences as build_fences
    takes them [(points, style)], and how many squares of hedge went into `veg`. A front is
    left open where a path or drive crosses it."""
    paved = np.any([same_colour(ground, c) for c in yards.LAWNLESS], axis=0)
    lines: dict = {}
    hedged = 0
    for x, y, side, k, front, style in plots.boundaries():
        a = (y, x - 1) if side == "W" else (y - 1, x)
        b = (y, x)
        inside = b if plots.plot[b] == k else a
        if paved[inside] and (front or paved[a if inside == b else b]):
            continue
        if style == HEDGE:
            if veg is not None and not paved[inside] and tuple(ground[inside]) in yards.CROSSABLE:
                veg[inside] = C.BUSHES
                hedged += 1
            continue
        lines.setdefault((side, x if side == "W" else y, style), []).append(y if side == "W" else x)
    fences = []
    for (side, at, style), spots in sorted(lines.items()):
        spots.sort()
        start = last = spots[0]
        for s in spots[1:] + [None]:
            if s is not None and s == last + 1:
                last = s
                continue
            ends = [(at, start), (at, last + 1)] if side == "W" else [(start, at), (last + 1, at)]
            fences.append((ends, style))
            start = last = s
    return fences, hedged


def mapped_lines(plots: Plots, lines: list) -> list:
    """OSM's own fences and walls, less those mostly on plot land, whose boundary is laid here."""
    out = []
    for pts, tags in lines:
        line = LineString(pts)
        at = [line.interpolate(d) for d in np.arange(0.5, line.length, 1.0)]
        on = sum(1 for p in at if 0 <= p.x < plots.shape[1] and 0 <= p.y < plots.shape[0]
                 and plots.homes[plots.plot[int(p.y), int(p.x)]])
        if on * 2 <= len(at):
            out.append((pts, tags))
    return out
