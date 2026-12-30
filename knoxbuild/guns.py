"""One military rifle, somewhere, whatever the map turned out to be.

Knox County is a county under martial law: there are checkpoints on the roads,
an army surplus store, a gun shop in most towns and a police armoury, and the
game's loot tables lean on all of them. A real town does not have any of that.
Generate Reading, or Antalya, or a Dutch suburb, and the map may contain no
army building at all and no gun shop, so `Base.AssaultRifle` - the M16, which
spawns from army and police loot and almost nowhere else - has no container on
the whole map it could ever appear in. Players read that as the map being
broken rather than as the town being peaceful.

So one is placed by hand. Where it goes follows what the map actually has:

    an army building, if the map has one - a barracks, an armoury, a bunker
    the police station, whose gun locker is where the town's rifles were
    the gun shop, if somebody mapped one
    a house out on the edge of town, as the survivor who had it

The choice is written to <map>_guncache.json and shipped as a Lua file with
the mod (knoxbuild/lua/guncache.lua), which puts the rifle into the first
container the game fills inside that building and then never does it again.
It has to be done at fill time rather than baked into the .tbx, because a
.tbx has walls, floors and furniture in it and no items: what is inside a
container is rolled by the game the first time anybody walks in.
"""
from __future__ import annotations

import math
import os

import knoxfiles

# The M16 and enough to fire it. Checked against the game's own scripts:
# AssaultRifle takes MagazineType Base.556Clip and AmmoType base:bullets_556
# (media/scripts/generated/items/weapon.txt).
ITEMS = ["Base.AssaultRifle", "Base.556Clip", "Base.556Clip", "Base.556Box"]

# Where to look, best first. A kind from the placements CSV; "gunshop" is not
# a kind but a use, and is matched separately.
PRIORITY = ("military", "police", "gunshop", "house")

# Additional opt-in guaranteed starter/landmark caches (knoxbuild/settings.py).
CACHE_SPECS: dict[str, dict] = {
    "rifle": {
        "setting": "guaranteed_rifle",
        "priority": PRIORITY,
        "items": ITEMS,
    },
    "medical": {
        "setting": "cache_medical",
        "priority": ("medical", "hospital", "pharmacy", "house"),
        "items": ["Base.FirstAidKit", "Base.Bandage", "Base.Bandage",
                  "Base.Antibiotics", "Base.SutureNeedle", "Base.Disinfectant"],
    },
    "generator": {
        "setting": "cache_generator",
        "priority": ("garage", "industrial", "shed", "house"),
        "items": ["Base.Generator", "Base.PetrolCan", "Base.ElectronicsMag4",
                  "Base.Wrench"],
    },
    "tools": {
        "setting": "cache_tools",
        "priority": ("hardware", "industrial", "shed", "house"),
        "items": ["Base.Sledgehammer", "Base.Saw", "Base.Hammer",
                  "Base.NailsBox", "Base.Crowbar"],
    },
    "survival": {
        "setting": "cache_survival",
        "priority": ("school", "office", "house"),
        "items": ["Base.Bag_ALICEpack", "Base.WalkieTalkie4",
                  "Base.BookFarming1", "Base.BookCarpentry1", "Base.WaterBottleFull"],
    },
}

# A survivor's house is on the edge of town, not in the middle of the high
# street: of the houses big enough to be worth the walk, the one furthest out.
# This is the share of houses, by size, considered at all.
SURVIVOR_TOP_SHARE = 0.25
SURVIVOR_MIN_HOUSES = 8


def _centre(rows: list[dict]) -> tuple[float, float]:
    if not rows:
        return 0.0, 0.0
    xs = sum(r["tile_x"] + r["width"] / 2 for r in rows) / len(rows)
    ys = sum(r["tile_y"] + r["height"] / 2 for r in rows) / len(rows)
    return xs, ys


def _biggest(candidates: list[dict]) -> dict:
    """The largest, and the same one every time two are the same size."""
    return max(candidates, key=lambda r: (r["width"] * r["height"], r["file"]))


def _survivor(rows: list[dict]) -> dict | None:
    """A house on the edge of town, big enough to be somebody's home."""
    houses = [r for r in rows if r["kind"] in ("house", "apartment")]
    if not houses:
        return None
    houses.sort(key=lambda r: (-(r["width"] * r["height"]), r["file"]))
    top = houses[:max(SURVIVOR_MIN_HOUSES,
                      int(len(houses) * SURVIVOR_TOP_SHARE))]
    cx, cy = _centre(rows)
    return max(top, key=lambda r: (
        math.dist((r["tile_x"] + r["width"] / 2, r["tile_y"] + r["height"] / 2),
                  (cx, cy)), r["file"]))


def choose(rows: list[dict], gunshops: set[str], stores: set[str] = frozenset()) -> dict | None:
    """The building to put the rifle in, or None when there is nowhere at all.

    `rows` is the placements the build just made; `gunshops` the file names of
    the buildings OSM said sell weapons; `stores` those of the grocery stores
    (knoxbuild/grocery_stores.py), which never get it.
    """
    rows = [r for r in rows if r["file"] not in stores]
    if not rows:
        return None
    for want in PRIORITY:
        if want == "gunshop":
            here = [r for r in rows if r["file"] in gunshops]
        elif want == "house":
            pick = _survivor(rows)
            here = [pick] if pick else []
        else:
            here = [r for r in rows if r["kind"] == want]
        if here:
            return dict(_biggest(here) if want != "house" else here[0],
                        _found_as=want)
    # No army base, no station, no gun shop and no house: a map of nothing but
    # warehouses still gets one, in the biggest thing standing.
    return dict(_biggest(rows), _found_as="any")


def write(out_dir: str, map_name: str, pick: dict | None,
          world_origin: tuple[int, int], cell_size: int) -> dict | None:
    """Record the choice in world coordinates, for the mod builder to ship.

    The tile coordinates in `rows` are this map's own; the game knows the map
    by where it was placed in the world (knoxbuild/world.py), so they are
    moved by the origin here, once, rather than everywhere that reads them.
    """
    path = os.path.join(out_dir, f"{map_name}_guncache.json")
    if pick is None:
        try:
            os.remove(path)      # a rebuild that found nowhere leaves nothing
        except OSError:
            pass
        return None
    ox, oy = world_origin[0] * cell_size, world_origin[1] * cell_size
    out = {
        "map": map_name,
        "kind": pick.get("_found_as", pick.get("kind")),
        "building": pick["file"],
        "name": pick.get("name") or "",
        "x": int(ox + pick["tile_x"]),
        "y": int(oy + pick["tile_y"]),
        "w": int(pick["width"]),
        "h": int(pick["height"]),
        "items": ITEMS,
    }
    knoxfiles.write(path, out, indent=2, ensure_ascii=False)
    return out


def _choose_for(rows: list[dict], priority: tuple[str, ...],
                gunshops: set[str], used: set[str]) -> dict | None:
    pool = [r for r in rows if r["file"] not in used] or rows
    if not pool:
        return None
    for want in priority:
        if want == "gunshop":
            here = [r for r in pool if r["file"] in gunshops]
        elif want == "house":
            pick = _survivor(pool)
            here = [pick] if pick else []
        else:
            here = [r for r in pool if r["kind"] == want or r.get("loot_role") == want]
        if here:
            return dict(_biggest(here) if want != "house" else here[0],
                        _found_as=want)
    return dict(_biggest(pool), _found_as="any")


def choose_caches(rows: list[dict], gunshops: set[str],
                  stores: set[str] = frozenset(),
                  settings=None) -> list[dict]:
    """Choose distinct buildings for every enabled guaranteed cache."""
    if settings is None:
        pick = choose(rows, gunshops, stores)
        return [dict(pick, _cache_key="rifle", _items=ITEMS)] if pick else []
    available = [r for r in rows if r["file"] not in stores]
    if not available:
        return []
    used: set[str] = set()
    picks: list[dict] = []
    for key, spec in CACHE_SPECS.items():
        if not int(getattr(settings, spec["setting"], 0) or 0):
            continue
        pick = _choose_for(available, spec["priority"], gunshops, used)
        if pick is None:
            continue
        used.add(pick["file"])
        picks.append(dict(pick, _cache_key=key, _items=list(spec["items"])))
    return picks


def write_caches(out_dir: str, map_name: str, picks: list[dict],
                 world_origin: tuple[int, int], cell_size: int) -> dict | None:
    """Write all chosen caches to `<map_name>_guncache.json` (backward compatible)."""
    path = os.path.join(out_dir, f"{map_name}_guncache.json")
    if not picks:
        try:
            os.remove(path)
        except OSError:
            pass
        return None
    ox, oy = world_origin[0] * cell_size, world_origin[1] * cell_size
    entries = []
    for p in picks:
        key = p.get("_cache_key", "rifle")
        entries.append({
            "cache": key,
            "map": map_name,
            "kind": p.get("_found_as", p.get("kind")),
            "building": p["file"],
            "name": p.get("name") or "",
            "x": int(ox + p["tile_x"]),
            "y": int(oy + p["tile_y"]),
            "w": int(p["width"]),
            "h": int(p["height"]),
            "items": list(p.get("_items") or ITEMS),
        })
    primary = dict(entries[0])
    if len(entries) > 1 or primary.get("cache") != "rifle":
        primary["caches"] = entries
    knoxfiles.write(path, primary, indent=2, ensure_ascii=False)
    return primary
