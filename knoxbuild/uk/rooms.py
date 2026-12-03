"""Shops and pubs: which of Build's jobs are planned here, and as what.

A shop or a pub with one use is laid out whole by the room solver (room_solver.py, whose
commercial programmes no other map reaches): the business on the ground floor and, over
it, a home, or as many flats as OSM has addresses for. A big grocery store is knoxbuild/grocery_stores.py's.
Everything else, and what the solver cannot fit (or everything, without OR-Tools), keeps
Build's own layout.

The plans are made before Build's workers start: each is given roomy stairs and doors
between its parts (shop_stairs.py), from up to SEEDS more of the solver's layouts of it if
the first will not take them. What was settled on is kept in cache/uk_shops.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import replace

from .. import room_solver
from . import shop_stairs

SEEDS = 6                   # other layouts of a shop tried for its stairs

BUSINESSES = {"shop", "restaurant", "apartment"}


def mark(layout, geo: dict, jobs: list, sites) -> tuple[list, int]:
    """(the jobs, the planned ones marked in their style; how many).
    `sites`: the jobs that are apartment sites already."""
    out, businesses = [], 0
    for j, job in enumerate(jobs):
        tags = geo["features"][layout.job_feature[j]]["properties"]
        levels, kind, style, street, uses = job[2], job[5], job[8], job[11], job[13]
        planned = None
        if kind in BUSINESSES and street and not job[14] and not job[19] and j not in sites \
                and not style.get("superstore"):
            if room_solver.shop_use_of(uses):
                homes = layout.placed.homes.get(tags.get("uk:placed"), 0)
                # a pub's licensee lives over it, and so does someone over most shops
                info = {"dwelling": "shop_flats" if levels > 1 else "shop", "homes": max(1, homes),
                        "osm_id": str(tags.get("osm_id") or "")}
                planned = (job[:7] + (replace(job[7], room_solver=1, apartment_layout="classic"),
                                      dict(style, uk_rooms=info)) + job[9:])
                businesses += 1
        out.append(planned or job)
    return out, businesses


def _problems(job: tuple):
    """What knoxbuild/audit.py finds wrong with a plan for this job, as Build would build it."""
    from ..audit import audit

    def found(lay) -> list:
        return sorted(k for k, v in audit(_building(job, lay), job[5]).items() if v and not k.startswith("stat:"))
    return found


def _building(job: tuple, lay):
    info, uses = job[8]["uk_rooms"], job[13]
    return room_solver.to_building(lay, seed=job[4], profile=job[16], party=job[20] or {}, uses=uses,
                                   converted=room_solver.conversion(info, room_solver.shop_use_of(uses)),
                                   homes=info["dwelling"] == "shop_flats",
                                   apartment_furnishing=bool(job[7].apartment_furnishing))


def _settle(work: tuple) -> dict | None:
    """One business's plan: the solver's first layout, its stairs made roomy, or another of its layouts."""
    job, house, programme, first = work
    problems = _problems(job)
    best = None
    for seed in range(SEEDS + 1):
        lay = room_solver._from_json(first, house) if seed == 0 else room_solver.solve(
            house, programme, workers=1, seed=seed)
        if lay is None:
            continue
        lay = shop_stairs.roomy(lay, problems)
        n = len(problems(lay))
        if best is None or n < best[0]:
            best = (n, lay)
        if n == 0:
            break
    best[1].seconds = 0.0                         # (no part of what is built)
    return room_solver._to_json(best[1])


def _code() -> str:
    with open(shop_stairs.__file__, "rb") as f:
        return hashlib.sha1(f.read() + bytes([SEEDS])).hexdigest()[:12]


def plan(jobs: list) -> tuple[list, int]:
    """(the jobs, each business the solver has a layout for carrying its plan; how many do)."""
    import importlib.util

    import knoxpaths
    marked = [j for j, job in enumerate(jobs) if (job[8] or {}).get("uk_rooms")]
    if not marked:
        return jobs, 0
    room_solver.prepare([jobs[j] for j in marked])
    layouts = room_solver.LayoutCache()
    kept = room_solver.LayoutCache(os.path.join(str(knoxpaths.BASE_DIR), "cache", "uk_shops"))
    plans, todo, code = {}, {}, _code()
    for j in marked:
        got = room_solver.house_from_job(jobs[j])
        lay = got and room_solver.layout_for(*got, layouts, solve_missing=False)
        if lay is None:
            continue
        house, programme, _bid = got
        first = room_solver._to_json(lay)
        key = f"{code}-{room_solver.house_key(house, programme)}-{hashlib.sha1(repr(first).encode()).hexdigest()[:12]}"
        plans[j] = (key, programme)
        if key not in kept.data:
            todo[key] = (jobs[j], house, programme, first)
    made = dict(zip(todo, _settle_all(list(todo.values()))))
    if importlib.util.find_spec("ortools"):       # (without it there were no other layouts to try)
        for key, d in made.items():
            kept.store(key, todo[key][2], [d])
        kept.save()
    out = list(jobs)
    for j in marked:
        style = dict(jobs[j][8])
        if j in plans:
            key = plans[j][0]
            style["uk_rooms"] = dict(style["uk_rooms"], plan=made.get(key) or kept.data[key]["layouts"][0])
        else:
            style.pop("uk_rooms")                 # Build's own
        out[j] = jobs[j][:7] + (replace(jobs[j][7], room_solver=0),) + (style,) + jobs[j][9:]
    return out, len(plans)


def _settle_all(work: list) -> list:
    workers = int(os.environ.get("KNOXBUILD_WORKERS") or max(1, (os.cpu_count() or 4) // 2))
    if workers < 2 or len(work) < 4:
        return [_settle(w) for w in work]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(max_workers=min(workers, len(work))) as pool:
        return list(pool.map(_settle, work))


def plan_for_job(job: tuple):
    """A planned business's Building (Build's _make_one), or None."""
    try:
        house = room_solver.house_from_job(job[:7] + (replace(job[7], room_solver=1),) + job[8:])[0]
        return _building(job, room_solver._from_json(job[8]["uk_rooms"]["plan"], house))
    except Exception:      # noqa: BLE001 - that one keeps Build's own layout
        return None
