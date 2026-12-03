"""A back garden laid out by CP-SAT (OR-Tools) from its type, gardens.json.

Each of the type's zones is a rectangle placed among its candidates: every position and
size inside the garden, clear of its trees and paving and the doorway, where the zone's
'at' says. The model takes the candidates with the best score, none overlapping, each
zone within its count. What is left is the type's ground. The beds are a band round the
inside of the fences and the small pieces stand in them; the paths run straight, with few
turns, from the patio to every zone a path leads to.
"""
from __future__ import annotations

import heapq
import json
import os
import random
import zlib
from dataclasses import dataclass, field

import numpy as np

from .grid import dilate, nearest

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gardens.json"), encoding="utf-8") as _f:
    TABLES = json.load(_f)
TOP_K = 250          # candidates kept a zone (best scored)
BED2_MIN = 120       # a garden smaller than this has beds one square deep at most
PATH_TO = ("veg", "compost", "bench", "play", "pond")
LAWN, BED, PATH, BED_FRONT = 1, 2, 3, 4
STEP = {LAWN: 1.0, BED: 5.0, BED_FRONT: 4.0, PATH: 0.3}      # what a path costs a square
TURN = 3.0                                                   # ...and a turn: straight runs, L-bends


@dataclass
class Plan:
    kind: str
    zones: list = field(default_factory=list)      # (zone, x, y, w, h)
    ground: np.ndarray | None = None               # 0 outside, LAWN, BED (by the fence), PATH, BED_FRONT


def seed_of(key: str) -> int:
    return zlib.crc32(key.encode())


def choose_type(g: dict) -> str:
    rng = random.Random(seed_of(g["key"]) ^ 0x6A5D)
    types = TABLES["types"]
    for rule in TABLES["choose"]:
        if not rule.get("area_min", 0) <= g["area"] <= rule.get("area_max", 10 ** 9):
            continue
        if "form" in rule and g["form"] not in rule["form"]:
            continue
        fit = {}
        for k, w in rule["weights"].items():
            least, most = types[k].get("area", (0, 10 ** 9))
            if least <= g["area"] <= most:
                fit[k] = w
        if fit:
            return rng.choices(list(fit), weights=list(fit.values()))[0]
    return "family"


def _frame(g: dict):
    """The garden cropped to max_side round the house's side (a big one's far end stays lawn)."""
    side = TABLES["solver"]["max_side"]
    H, W = g["garden"].shape
    ys, xs = np.nonzero(g["house"])
    y0 = int(np.clip(int(ys.mean()) - side // 2, 0, max(0, H - side)))
    x0 = int(np.clip(int(xs.mean()) - side // 2, 0, max(0, W - side)))
    sl = np.s_[y0:y0 + side, x0:x0 + side]
    doors = [(x - x0, y - y0) for x, y in g["doors"] if x0 <= x < x0 + side and y0 <= y < y0 + side]
    return g["garden"][sl], g["paved"][sl], g["trees"][sl], g["house"][sl], doors, (x0, y0)


def layout(g: dict, kind: str) -> Plan:
    from ortools.sat.python import cp_model
    spec = TABLES["types"][kind]
    garden, paved, trees, house, doors, (ox, oy) = _frame(g)
    H, W = garden.shape
    H0, W0 = g["garden"].shape
    rng = random.Random(seed_of(g["key"]))
    inside = garden & ~trees
    # beyond the arrays is outside too where they end at the garden's own box, not where
    # _frame cut a big garden short (that line is lawn)
    outside = np.pad(~garden, 1, constant_values=((oy == 0, oy + H == H0), (ox == 0, ox + W == W0)))
    touching = dilate(outside)[1:-1, 1:-1]
    edge = garden & touching
    wall = garden & dilate(house)
    fence = edge & ~wall
    far = nearest(house, H + W)[0] if house.any() else np.ones((H, W))
    far = far / max(1.0, float(far[garden].max()))
    sun = far - 0.5 * dilate(trees, 2)            # out of the house's and the trees' shade
    openness = nearest(~garden, H + W)[0] if (~garden).any() else np.full((H, W), float(H + W))
    keep, door_sq = np.zeros((H, W), bool), np.zeros((H, W), bool)
    for x, y in doors:                            # the doorway: its square and those round it
        keep[max(0, y - 1):y + 2, max(0, x - 1):x + 2] = True
        door_sq[y, x] = True
    by_door = dilate(door_sq) if doors else wall
    wts = TABLES["weights"]

    deep = int(spec.get("beds", 0))
    if deep and random.Random(f"{g['key']}|beds").random() >= spec.get("beds_share", 1.0):
        deep = 0
    if deep > 1 and int(garden.sum()) < BED2_MIN:
        deep = 1
    back = touching
    within = dilate(outside, 2)[1:-1, 1:-1] if deep > 1 else back
    band = (inside & ~paved & ~keep & ~by_door & within) if deep else np.zeros((H, W), bool)
    in_bed = {z for z in spec["zones"] if TABLES["zones"][z]["at"] == "bed"} if deep else set()

    def sums(m):
        acc = np.pad(m.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        return lambda x, y, w, h: int(acc[y + h, x + w] - acc[y, x + w] - acc[y + h, x] + acc[y, x])
    n_in, n_hard, n_fence = sums(inside), sums(paved | keep), sums(dilate(fence) & garden)
    n_wall, n_door, n_shut = sums(wall), sums(by_door), sums(edge | band)
    cands = []                                    # (zone, x, y, w, h, score)
    for zone, (lo, _hi, weight) in spec["zones"].items():
        if zone in in_bed:
            continue                              # placed in the beds, below
        z = TABLES["zones"][zone]
        at = "fence" if z["at"] == "bed" else z["at"]
        mine = []
        for w, h in sorted({tuple(s) for s in z["sizes"]} | {(s[1], s[0]) for s in z["sizes"]}):
            for y in range(H - h + 1):
                for x in range(W - w + 1):
                    if n_in(x, y, w, h) != w * h:
                        continue
                    if at == "door":
                        if not n_door(x, y, w, h):
                            continue
                    elif n_hard(x, y, w, h):
                        continue
                    if (at in ("far_fence", "sunny_fence", "fence", "far_corner") and not n_fence(x, y, w, h)
                            or at == "house_wall" and not n_wall(x, y, w, h)
                            or at in ("open", "middle", "sunny_open") and n_shut(x, y, w, h)):
                        continue
                    sl = np.s_[y:y + h, x:x + w]
                    score = weight * 10 + wts["per_square"] * w * h * (3 if zone in ("patio", "yard", "veg") else 1)
                    if at in ("far_fence", "far_corner"):
                        score += wts["far"] * 10 * float(far[sl].mean())
                    if at in ("sunny", "sunny_fence", "sunny_open"):
                        score += wts["sun"] * 10 * float(sun[sl].mean())
                    if at == "middle":
                        score += wts["open"] * float(openness[sl].mean())
                    mine.append((zone, x, y, w, h, score + rng.random() * 2))
        mine.sort(key=lambda c: -c[5])
        cands += mine[:TOP_K]
    m = cp_model.CpModel()
    on = [m.new_bool_var(f"c{i}") for i in range(len(cands))]
    cover: dict = {}
    for v, (_z, x, y, w, h, _s) in zip(on, cands):
        for yy in range(y, y + h):
            for xx in range(x, x + w):
                cover.setdefault((xx, yy), []).append(v)
    for vs in cover.values():
        m.add_at_most_one(vs)
    for zone, (lo, hi, _w) in spec["zones"].items():
        vs = [v for v, c in zip(on, cands) if c[0] == zone]
        if vs:
            m.add(sum(vs) <= hi)
            m.add(sum(vs) >= (lo if len(vs) >= lo else min(lo, 1)))
    m.maximize(sum(int(c[5] * 10) * v for v, c in zip(on, cands)))
    solver = cp_model.CpSolver()
    solver.parameters.max_deterministic_time = TABLES["solver"]["seconds"]     # the same plan on any PC
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = 1
    plan = Plan(kind)
    taken = np.zeros((H, W), bool)
    if solver.solve(m) in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for v, (zone, x, y, w, h, _s) in zip(on, cands):
            if solver.value(v):
                plan.zones.append((zone, x + ox, y + oy, w, h))
                taken[y:y + h, x:x + w] = True
    gr = np.where(garden, LAWN, 0).astype(np.int8)
    gr[band & ~taken] = BED_FRONT
    gr[band & ~taken & back] = BED
    if in_bed and (band & ~taken).any():
        _bed_items(plan, spec, in_bed, gr, taken, (ox, oy), far, g, rng)
    if spec.get("path"):
        starts = [(x - ox, y - oy) for z, zx, zy, w, h in plan.zones if z in ("patio", "yard")
                  for y in range(zy, zy + h) for x in range(zx, zx + w)] or list(doors)
        goals = []
        for z, zx, zy, w, h in plan.zones:
            if z in PATH_TO:
                x0, y0 = zx - ox, zy - oy
                goals.append({(x, y) for x in range(x0 - 1, x0 + w + 1) for y in range(y0 - 1, y0 + h + 1)
                              if (x0 <= x < x0 + w) != (y0 <= y < y0 + h)})
        lawn = garden & ~taken & ~trees
        if spec.get("spine") and lawn.any():
            top = float(far[lawn].max())
            goals.append({(int(x), int(y)) for y, x in zip(*np.nonzero(lawn & (far >= top - 0.05)))})
        if starts:
            _paths(gr, taken | trees, starts, goals, far)
    plan.ground = np.where(g["garden"], LAWN, 0).astype(np.int8)
    plan.ground[oy:oy + H, ox:ox + W] = gr
    return plan


def _bed_items(plan, spec, in_bed, gr, taken, at, far, g, rng) -> None:
    """The small pieces into the beds, none beside another: shrubs and trees at the back
    (shrubs on the corners first), gnomes and the bird bath at the front, nearest the house."""
    H, W = gr.shape
    back = [(int(x), int(y)) for y, x in zip(*np.nonzero(gr == BED))]
    front = [(int(x), int(y)) for y, x in zip(*np.nonzero(gr == BED_FRONT))] or back

    def corner(c):
        x, y = c
        return sum(1 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                   if not (0 <= x + dx < W and 0 <= y + dy < H) or not gr[y + dy, x + dx])
    order = {"shrub": sorted(back, key=lambda c: (-corner(c), rng.random())),
             "fruit_tree": sorted(back, key=lambda c: rng.random()),
             "gnomes": sorted(front, key=lambda c: (far[c[1], c[0]], rng.random())),
             "bird_table": sorted(front, key=lambda c: (far[c[1], c[0]], rng.random()))}
    for zone in sorted(in_bed):
        lo, hi, _w = spec["zones"][zone]
        want = random.Random(f"{g['key']}|{zone}|n").randint(lo, hi)
        for x, y in order[zone]:
            if want <= 0:
                break
            if not taken[max(0, y - 1):y + 2, max(0, x - 1):x + 2].any():
                taken[y, x] = True
                plan.zones.append((zone, x + at[0], y + at[1], 1, 1))
                want -= 1


def _paths(gr, block, starts, goals, far) -> None:
    """Paths from the patio (or the door) to each goal, nearest first, each joining the network
    laid so far, the cheapest way with a cost on every turn."""
    H, W = gr.shape
    net = set(starts)

    def route(goal):
        best, prev, heap = {}, {}, []
        for x, y in sorted(net):
            best[(x, y, 4)] = 0.0
            heapq.heappush(heap, (0.0, x, y, 4))
        while heap:
            c, x, y, d = heapq.heappop(heap)
            if c > best[(x, y, d)]:
                continue
            if (x, y) in goal:
                out, at = [], (x, y, d)
                while at in prev:
                    out.append(at[:2])
                    at = prev[at]
                return out
            for k, (dx, dy) in enumerate(((1, 0), (-1, 0), (0, 1), (0, -1))):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < W and 0 <= ny < H) or gr[ny, nx] == 0 or block[ny, nx]:
                    continue
                nc = c + STEP[int(gr[ny, nx])] + (TURN if d not in (4, k) else 0.0)
                if nc < best.get((nx, ny, k), 1e18):
                    best[(nx, ny, k)] = nc
                    prev[(nx, ny, k)] = (x, y, d)
                    heapq.heappush(heap, (nc, nx, ny, k))
        return []
    goals = [{(x, y) for x, y in goal if 0 <= x < W and 0 <= y < H and gr[y, x] and not block[y, x]} for goal in goals]
    for goal in sorted((gl for gl in goals if gl), key=lambda gl: min(far[y, x] for x, y in gl)):
        if not goal & net:
            for x, y in route(goal):
                gr[y, x] = PATH
                net.add((x, y))
