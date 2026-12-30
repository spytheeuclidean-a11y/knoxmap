"""Player-controlled loot distribution, firearms policy, and building quotas.

Project Zomboid stores no items inside `.tbx` files — container contents come
from `ProceduralDistributions.list` keyed on room names and container types.
This module handles five levers KnoxMap controls:

1. **Firearms policy** (`Settings.firearms_policy`):
   - `auto`: keep existing KnoxMap behavior (US supercenters get gun counters).
   - `realistic`: US keeps full gun counter; non-US disables supercenter gun
     counters and halves weapon/ammo spawn weights.
   - `vanilla`: PZ Kentucky rules everywhere (gun counters allowed worldwide).
   - `scarce`: melee-focused (no gun counters, weapons/ammo x0.25).
   - `armed`: heavy arms (gun counters worldwide, weapons/ammo x2.0).

2. **Per-category loot multipliers** (`Settings.loot_*`):
   Emitted as a small idempotent server-side Lua file
   (`media/lua/server/KnoxMap/KnoxMapLoot_<id>.lua`) that adjusts matching
   `ProceduralDistributions.list` item weights during `OnPostDistributionMerge`.

3. **Per-item utility & paint balancing** (`loot_paint`, `loot_vehicle_parts`,
   `loot_generators`, `trim_filler`):
   Dials down `Base.Paint*` outside paint/hardware stores and boosts scarce
   car batteries, battery chargers, auto tools, generators, and generator
   magazines in the specific garage/mechanic/gas/warehouse tables where players
   expect to find them.

4. **Smart building-to-room specialization** (`specialize_rows`):
   Maps real OSM names/tags to specific vanilla PZ room names (`mechanic`,
   `garagestorage`, `gasstorage`, `toolstore`, `pharmacystorage`, `bakery`,
   `cafe`, `butcher`, `bar`, `camping`, `sportstore`, `hunting`).

5. **Minimum essential building quotas & loot sanity audit** (`apply_quotas`,
   `audit_loot`):
   Promotes generic commercial buildings when a real OSM map lacks key supply
   types (`pharmacy`, `hardware`, `bookstore`, `clinic`, `mechanic`,
   `gas_station`) and writes a summary/warnings report (`<map>_loot_audit.json`).
"""
from __future__ import annotations

import os
import re

import knoxfiles

CATEGORIES = (
    "food",
    "weapons",
    "medical",
    "tools",
    "mechanics",
    "books",
    "clothing",
    "survival",
)

QUOTA_TYPES = ("pharmacy", "hardware", "bookstore", "clinic", "mechanic", "gas_station")

# Lowercase substrings matched against ProceduralDistributions.list keys.
CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "food": (
        "grocery", "supermarket", "fridge", "freezer", "kitchen", "pantry",
        "bakery", "butcher", "produce", "cafe", "restaurant", "diner",
        "pizza", "spiffo", "convenience", "bar_", "bartender", "cereal",
    ),
    "weapons": (
        "gunstore", "armysurplus", "armyhangar", "armystorage", "police",
        "ammobox", "ammo", "weapon", "firearm", "hunting", "swat",
        "prison", "guard", "security",
    ),
    "medical": (
        "medical", "hospital", "clinic", "pharmacy", "doctor", "nurse",
        "medicine", "firstaid", "ambulance", "dentist", "vet",
    ),
    "tools": (
        "tool", "hardware", "carpentry", "construction", "wood", "shed",
        "workshop", "warehouse", "factory", "metalwork", "electrical",
        "plumbing", "logging", "lumber",
    ),
    "mechanics": (
        "mechanic", "garage", "gasstore", "gasstorage", "auto", "car",
        "tire", "vehicle", "engine", "gasoline",
    ),
    "books": (
        "book", "library", "school", "classroom", "office", "magazine",
        "newspaper", "comic", "university", "college",
    ),
    "clothing": (
        "cloth", "wardrobe", "dresser", "laundry", "boutique", "shoe",
        "apparel", "tailor", "locker", "bedroom",
    ),
    "survival": (
        "camping", "survival", "fishing", "garden", "farm", "seed",
        "tent", "backpack", "ranger", "hiking", "outdoor",
    ),
}

# Keywords in building kind / name / style to count already-present quota roles.
QUOTA_MATCHERS: dict[str, tuple[str, ...]] = {
    "pharmacy": ("pharmacy", "chemist", "drugstore", "apothecary", "farmacia"),
    "hardware": ("hardware", "diy", "tool", "ironmonger", "ferramenta", "brico"),
    "bookstore": ("bookstore", "bookshop", "books", "library", "libreria", "libri"),
    "clinic": ("clinic", "hospital", "medical", "doctor", "health", "clinica", "ospedale"),
    "mechanic": ("mechanic", "auto repair", "autorepair", "tire", "tyre", "garage",
                 "car wash", "officina", "gommista", "meccanico", "carrozzeria"),
    "gas_station": ("gas station", "petrol", "fuel", "service station", "benzina",
                    "distributore", "eni", "q8", "agip", "shell", "bp ", "esso"),
}

# Specific vanilla PZ room names for real-world OSM building names/tags.
ROOM_SPECIALIZATIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("mechanic", ("auto repair", "autorepair", "mechanic", "tire", "tyre",
                  "officina", "gommista", "meccanico", "carrozzeria", "motori")),
    ("gasstorage", ("gas station", "petrol", "fuel", "benzina", "distributore",
                    "service station", "eni", "q8", "agip")),
    ("toolstore", ("hardware", "ironmonger", "ferramenta", "brico", "diy",
                   "tool", "lumber", "timber", "paint")),
    ("pharmacystorage", ("pharmacy", "chemist", "drugstore", "apothecary", "farmacia")),
    ("medicalstorage", ("clinic", "hospital", "medical", "dentist", "vet",
                        "clinica", "ospedale", "medico")),
    ("bakery", ("bakery", "bakehouse", "panificio", "forno", "pasticceria", "patisserie")),
    ("cafe", ("cafe", "coffee", "espresso", "bar ", "gelateria", "caffetteria")),
    ("butcher", ("butcher", "macelleria", "meat")),
    ("bar", ("pub", "tavern", "brewery", "birreria", "enoteca", "wine bar")),
    ("camping", ("camping", "outdoor", "hiking", "scout")),
    ("sportstore", ("sport", "fitness", "gym", "palestra", "athletic")),
    ("hunting", ("hunting", "caccia", "archery", "tackle")),
)

# Item-level tuning lists for KnoxMapLoot_<id>.lua.
VEHICLE_ITEMS = (
    "Base.CarBattery1",
    "Base.CarBattery2",
    "Base.CarBattery3",
    "Base.CarBatteryCharger",
    "Base.TirePump",
    "Base.Jack",
    "Base.LugWrench",
    "Base.Wrench",
)
GENERATOR_ITEMS = (
    "Base.Generator",
    "Base.ElectronicsMag4",
    "Base.PetrolCan",
)
VEHICLE_DIST_KEYWORDS = ("mechanic", "garage", "gasstorage", "gasstore", "auto", "car")
GENERATOR_DIST_KEYWORDS = ("garage", "shed", "warehouse", "industrial", "electric", "gasstorage")
PAINT_HOME_KEYWORDS = ("paint", "hardware", "toolstore")


def effective_multipliers(settings, country: str | None = None) -> dict[str, float]:
    """Compute final per-category multipliers combining density, sliders, and firearms_policy."""
    density = max(0.0, min(3.0, float(getattr(settings, "loot_density", 1.0))))
    out: dict[str, float] = {}
    for cat in CATEGORIES:
        raw = float(getattr(settings, f"loot_{cat}", 1.0)) * density
        out[cat] = max(0.0, min(3.0, raw))

    policy = (getattr(settings, "firearms_policy", "auto") or "auto").lower()
    if policy == "scarce":
        out["weapons"] *= 0.25
    elif policy == "armed":
        out["weapons"] *= 2.0
    elif policy == "realistic" and (country or "").upper() != "US":
        out["weapons"] *= 0.5

    out["weapons"] = max(0.0, min(3.0, round(out["weapons"], 3)))
    for cat in CATEGORIES:
        out[cat] = round(out[cat], 3)
    return out


def effective_item_tuning(settings) -> dict[str, float | bool]:
    """Compute item-level utility & paint tuning settings."""
    trim = bool(int(getattr(settings, "trim_filler", 0) or 0))
    paint = max(0.0, min(2.0, float(getattr(settings, "loot_paint", 1.0))))
    veh = max(0.0, min(3.0, float(getattr(settings, "loot_vehicle_parts", 1.0))))
    gen = max(0.0, min(3.0, float(getattr(settings, "loot_generators", 1.0))))
    if trim:
        paint = min(paint, 0.25)
        veh = max(veh, 1.75)
        gen = max(gen, 1.75)
    return {
        "trim_filler": trim,
        "paint": round(paint, 3),
        "vehicle_parts": round(veh, 3),
        "generators": round(gen, 3),
    }


def _lua_string(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def render_loot_lua(
    mod_id: str,
    multipliers: dict[str, float],
    item_tuning: dict[str, float | bool] | None = None,
) -> str | None:
    """Return server Lua adjusting ProceduralDistributions, or None if all defaults."""
    active = {k: float(v) for k, v in multipliers.items()
              if k in CATEGORY_KEYWORDS and abs(float(v) - 1.0) > 1e-6}
    tuning = item_tuning or {"trim_filler": False, "paint": 1.0,
                             "vehicle_parts": 1.0, "generators": 1.0}
    has_item_tuning = (
        bool(tuning.get("trim_filler"))
        or abs(float(tuning.get("paint", 1.0)) - 1.0) > 1e-6
        or abs(float(tuning.get("vehicle_parts", 1.0)) - 1.0) > 1e-6
        or abs(float(tuning.get("generators", 1.0)) - 1.0) > 1e-6
    )
    if not active and not has_item_tuning:
        return None

    lines = [
        "-- Generated by KnoxMap: per-category & item-level loot tuning for this map.",
        "KnoxMapLoot = KnoxMapLoot or { applied = {} }",
        f"local MOD_ID = {_lua_string(mod_id)}",
        "local MULTIPLIERS = {",
    ]
    for cat in sorted(active):
        lines.append(f"    {cat} = {active[cat]:.3f},")
    lines += [
        "}",
        "local KEYWORDS = {",
    ]
    for cat in sorted(active):
        kws = ", ".join(_lua_string(kw) for kw in CATEGORY_KEYWORDS[cat])
        lines.append(f"    {cat} = {{ {kws} }},")
    lines += [
        "}",
        f"local PAINT_MULT = {float(tuning.get('paint', 1.0)):.3f}",
        f"local VEHICLE_MULT = {float(tuning.get('vehicle_parts', 1.0)):.3f}",
        f"local GENERATOR_MULT = {float(tuning.get('generators', 1.0)):.3f}",
        "local PAINT_HOME = { " + ", ".join(_lua_string(k) for k in PAINT_HOME_KEYWORDS) + " }",
        "local VEHICLE_DISTS = { " + ", ".join(_lua_string(k) for k in VEHICLE_DIST_KEYWORDS) + " }",
        "local GENERATOR_DISTS = { " + ", ".join(_lua_string(k) for k in GENERATOR_DIST_KEYWORDS) + " }",
        "local VEHICLE_ITEMS = { " + ", ".join(_lua_string(k) for k in VEHICLE_ITEMS) + " }",
        "local GENERATOR_ITEMS = { " + ", ".join(_lua_string(k) for k in GENERATOR_ITEMS) + " }",
        "",
        "local function hasAny(lower, kws)",
        "    for _, kw in ipairs(kws) do",
        "        if string.find(lower, kw, 1, true) then return true end",
        "    end",
        "    return false",
        "end",
        "",
        "local function matchCategory(distName)",
        "    local lower = string.lower(tostring(distName or ''))",
        "    for cat, kws in pairs(KEYWORDS) do",
        "        if hasAny(lower, kws) then return cat end",
        "    end",
        "    return nil",
        "end",
        "",
        "local function boostItems(items, wanted, mult, floorWeight)",
        "    local seen = {}",
        "    for i = 1, #items - 1, 2 do",
        "        local name = items[i]",
        "        if type(name) == 'string' and wanted[name] then",
        "            seen[name] = true",
        "            if type(items[i + 1]) == 'number' then",
        "                items[i + 1] = math.max(0, items[i + 1] * mult)",
        "            end",
        "        end",
        "    end",
        "    if mult > 1.0 then",
        "        for name, _ in pairs(wanted) do",
        "            if not seen[name] then",
        "                table.insert(items, name)",
        "                table.insert(items, floorWeight * mult)",
        "            end",
        "        end",
        "    end",
        "end",
        "",
        "local function applyLootMultipliers()",
        "    if KnoxMapLoot.applied[MOD_ID] then return end",
        "    if not ProceduralDistributions or not ProceduralDistributions.list then return end",
        "    KnoxMapLoot.applied[MOD_ID] = true",
        "    local vehSet, genSet = {}, {}",
        "    for _, n in ipairs(VEHICLE_ITEMS) do vehSet[n] = true end",
        "    for _, n in ipairs(GENERATOR_ITEMS) do genSet[n] = true end",
        "    local changed = 0",
        "    for distName, entry in pairs(ProceduralDistributions.list) do",
        "        if type(entry) == 'table' and type(entry.items) == 'table' then",
        "            local lower = string.lower(tostring(distName or ''))",
        "            local items = entry.items",
        "            local touched = false",
        "            local cat = matchCategory(distName)",
        "            if cat then",
        "                local mult = MULTIPLIERS[cat]",
        "                for i = 2, #items, 2 do",
        "                    if type(items[i]) == 'number' then",
        "                        items[i] = math.max(0, items[i] * mult)",
        "                    end",
        "                end",
        "                touched = true",
        "            end",
        "            if PAINT_MULT ~= 1.0 and not hasAny(lower, PAINT_HOME) then",
        "                for i = 1, #items - 1, 2 do",
        "                    if type(items[i]) == 'string' and string.find(items[i], '^Base%.Paint') and type(items[i + 1]) == 'number' then",
        "                        items[i + 1] = math.max(0, items[i + 1] * PAINT_MULT)",
        "                        touched = true",
        "                    end",
        "                end",
        "            end",
        "            if VEHICLE_MULT ~= 1.0 and hasAny(lower, VEHICLE_DISTS) then",
        "                boostItems(items, vehSet, VEHICLE_MULT, 1.5)",
        "                touched = true",
        "            end",
        "            if GENERATOR_MULT ~= 1.0 and hasAny(lower, GENERATOR_DISTS) then",
        "                boostItems(items, genSet, GENERATOR_MULT, 0.8)",
        "                touched = true",
        "            end",
        "            if touched then changed = changed + 1 end",
        "        end",
        "    end",
        "    print('KnoxMap: applied loot tuning for ' .. MOD_ID .. ' (' .. tostring(changed) .. ' tables)')",
        "end",
        "",
        "if Events and Events.OnPostDistributionMerge then",
        "    Events.OnPostDistributionMerge.Add(applyLootMultipliers)",
        "end",
        "",
    ]
    return "\n".join(lines)


def write_loot_lua(mod_root: str, mod_id: str, settings, country: str | None = None) -> dict[str, float] | None:
    """Write or remove `KnoxMapLoot_<safe_id>.lua` inside the mod package."""
    lua_dir = os.path.join(mod_root, "common", "media", "lua", "server", "KnoxMap")
    safe_id = re.sub(r"[^A-Za-z0-9_]", "_", mod_id) or "map"
    out_path = os.path.join(lua_dir, f"KnoxMapLoot_{safe_id}.lua")
    if os.path.exists(out_path):
        os.remove(out_path)

    mults = effective_multipliers(settings, country=country)
    tuning = effective_item_tuning(settings)
    lua_src = render_loot_lua(mod_id, mults, item_tuning=tuning)
    if lua_src is None:
        return None

    os.makedirs(lua_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(lua_src)
    summary = {k: v for k, v in mults.items() if abs(v - 1.0) > 1e-6}
    for key in ("paint", "vehicle_parts", "generators"):
        val = float(tuning[key])
        if abs(val - 1.0) > 1e-6:
            summary[key] = val
    return summary


def specialize_rows(rows: list[dict]) -> dict[str, int]:
    """Assign more specific vanilla PZ `loot_role` values based on OSM name/tags."""
    counts: dict[str, int] = {}
    for row in rows:
        if row.get("loot_role"):
            continue
        hay = " ".join([
            str(row.get("name") or ""),
            str(row.get("building") or ""),
            str(row.get("kind") or ""),
        ]).lower()
        if not hay.strip():
            continue
        for room_name, keywords in ROOM_SPECIALIZATIONS:
            if any(kw in hay for kw in keywords):
                row["loot_role"] = room_name
                counts[room_name] = counts.get(room_name, 0) + 1
                break
    return counts


def _row_matches_quota(row: dict, quota: str) -> bool:
    hay = " ".join([
        str(row.get("kind") or ""),
        str(row.get("building") or ""),
        str(row.get("name") or ""),
        str(row.get("loot_role") or ""),
    ]).lower()
    if quota == "clinic" and row.get("kind") in ("medical", "hospital"):
        return True
    if quota == "mechanic" and row.get("loot_role") == "mechanic":
        return True
    if quota == "gas_station" and row.get("loot_role") == "gasstorage":
        return True
    return any(kw in hay for kw in QUOTA_MATCHERS[quota])


def apply_quotas(rows: list[dict], settings) -> dict[str, list[str]]:
    """Promote generic commercial buildings to satisfy min_* quotas."""
    promoted: dict[str, list[str]] = {}
    used_files: set[str] = set()

    candidates = [
        r for r in rows
        if r.get("kind") in ("shop", "commercial", "retail", "industrial", "garage")
        and not r.get("loot_role")
        and not any(_row_matches_quota(r, q) for q in QUOTA_TYPES)
    ]
    candidates.sort(key=lambda r: (-(r.get("width", 0) * r.get("height", 0)), str(r.get("file", ""))))

    for quota in QUOTA_TYPES:
        want = int(getattr(settings, f"min_{quota}", 0) or 0)
        if want <= 0:
            continue
        have = sum(1 for r in rows if _row_matches_quota(r, quota))
        need = want - have
        if need <= 0:
            continue
        added: list[str] = []
        for cand in candidates:
            fname = str(cand.get("file") or "")
            if fname in used_files:
                continue
            cand["loot_role"] = "gasstorage" if quota == "gas_station" else quota
            if quota == "clinic":
                cand["kind"] = "medical"
            used_files.add(fname)
            added.append(fname)
            if len(added) >= need:
                break
        if added:
            promoted[quota] = added
    return promoted


def audit_loot(rows: list[dict]) -> dict:
    """Count essential loot-bearing building roles and flag scarce categories."""
    counts = {q: sum(1 for r in rows if _row_matches_quota(r, q)) for q in QUOTA_TYPES}
    counts["police"] = sum(1 for r in rows if r.get("kind") == "police")
    counts["military"] = sum(1 for r in rows if r.get("kind") == "military")

    warnings: list[str] = []
    if counts["mechanic"] == 0:
        warnings.append("0 mechanic shops — car batteries & vehicle parts may be scarce")
    if counts["gas_station"] == 0:
        warnings.append("0 gas stations — fuel & jerry cans may be scarce")
    if counts["hardware"] == 0:
        warnings.append("0 hardware stores — generators, sledges & tools may be scarce")
    if counts["pharmacy"] == 0 and counts["clinic"] == 0:
        warnings.append("0 pharmacies/clinics — medical supplies may be scarce")
    return {"counts": counts, "warnings": warnings}


def write_audit(out_dir: str, map_name: str, rows: list[dict]) -> dict:
    """Write `<map_name>_loot_audit.json` and return the audit dict."""
    report = audit_loot(rows)
    knoxfiles.write(os.path.join(out_dir, f"{map_name}_loot_audit.json"),
                    report, indent=2, ensure_ascii=False)
    return report


ZONE_LOOT_KEYS = (
    "loot_density", "trim_filler", "loot_paint", "loot_vehicle_parts",
    "loot_generators", "loot_food", "loot_weapons", "loot_medical",
    "loot_tools", "loot_mechanics", "loot_books", "loot_clothing",
    "loot_survival",
)


def build_zone_loot_rules(zones: list[dict], proj,
                          world_origin: tuple[int, int],
                          cell_size: int) -> list[dict]:
    """Project drawn zones with non-default loot settings into world tile polygons."""
    ox, oy = world_origin[0] * cell_size, world_origin[1] * cell_size
    rules: list[dict] = []
    for idx, zone in enumerate(zones):
        zset = zone.get("settings") or {}
        if not any(k in zset for k in ZONE_LOOT_KEYS):
            continue
        density = max(0.0, min(3.0, float(zset.get("loot_density", 1.0))))
        trim = bool(int(zset.get("trim_filler", 0) or 0))
        paint = max(0.0, min(2.0, float(zset.get("loot_paint", 1.0))))
        veh = max(0.0, min(3.0, float(zset.get("loot_vehicle_parts", 1.0))))
        gen = max(0.0, min(3.0, float(zset.get("loot_generators", 1.0))))
        if trim:
            paint = min(paint, 0.25)
            veh = max(veh, 1.75)
            gen = max(gen, 1.75)
        cats = {
            c: round(max(0.0, min(3.0, float(zset.get(f"loot_{c}", 1.0)))), 3)
            for c in CATEGORIES
            if abs(float(zset.get(f"loot_{c}", 1.0)) - 1.0) > 1e-6
        }
        if (abs(density - 1.0) <= 1e-6 and abs(paint - 1.0) <= 1e-6
                and abs(veh - 1.0) <= 1e-6 and abs(gen - 1.0) <= 1e-6
                and not cats):
            continue
        ring_px = []
        for lon, lat in zone.get("ring") or ():
            px, py = proj.to_px(lat, lon)
            ring_px.append((int(round(ox + px)), int(round(oy + py))))
        if len(ring_px) < 3:
            continue
        xs = [p[0] for p in ring_px]
        ys = [p[1] for p in ring_px]
        rules.append({
            "id": f"zone_{idx}",
            "name": str(zone.get("name") or f"Zone {idx + 1}")[:60],
            "min_x": min(xs), "max_x": max(xs),
            "min_y": min(ys), "max_y": max(ys),
            "poly": ring_px,
            "density": round(density, 3),
            "paint": round(paint, 3),
            "vehicle_parts": round(veh, 3),
            "generators": round(gen, 3),
            "categories": cats,
        })
    return rules


def render_zone_loot_lua(mod_id: str, rules: list[dict]) -> str | None:
    """Return server Lua applying drawn loot zones in `OnFillContainer`."""
    if not rules:
        return None
    lines = [
        "-- Generated by KnoxMap: hand-drawn per-zone loot overrides.",
        "KnoxMapLootZones = KnoxMapLootZones or { zones = {}, done = {} }",
        f"local MOD_ID = {_lua_string(mod_id)}",
        "local VEHICLE_ITEMS = { " + ", ".join(_lua_string(i) for i in VEHICLE_ITEMS) + " }",
        "local GENERATOR_ITEMS = { " + ", ".join(_lua_string(i) for i in GENERATOR_ITEMS) + " }",
    ]
    for r in rules:
        pts = ", ".join(f"{{ {x}, {y} }}" for x, y in r["poly"])
        cat_kv = ", ".join(f"{k} = {v:.3f}" for k, v in sorted(r["categories"].items()))
        lines += [
            "table.insert(KnoxMapLootZones.zones, {",
            f"    id = {_lua_string(mod_id + '_' + r['id'])},",
            f"    name = {_lua_string(r['name'])},",
            f"    minX = {r['min_x']}, maxX = {r['max_x']},",
            f"    minY = {r['min_y']}, maxY = {r['max_y']},",
            f"    poly = {{ {pts} }},",
            f"    density = {r['density']:.3f},",
            f"    paint = {r['paint']:.3f},",
            f"    vehicleParts = {r['vehicle_parts']:.3f},",
            f"    generators = {r['generators']:.3f},",
            f"    categories = {{ {cat_kv} }},",
            "})",
        ]
    lines += [
        "",
        "if KnoxMapLootZones.wired then return end",
        "KnoxMapLootZones.wired = true",
        "",
        "local SKIP = { inventorymale = true, inventoryfemale = true, floor = true }",
        "local function inPoly(x, y, poly)",
        "    local inside = false",
        "    local j = #poly",
        "    for i = 1, #poly do",
        "        local xi, yi = poly[i][1], poly[i][2]",
        "        local xj, yj = poly[j][1], poly[j][2]",
        "        if ((yi > y) ~= (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) ~= 0 and (yj - yi) or 1e-9) + xi) then",
        "            inside = not inside",
        "        end",
        "        j = i",
        "    end",
        "    return inside",
        "end",
        "",
        "local function zoneAt(x, y)",
        "    local best = nil",
        "    local bestArea = nil",
        "    for _, z in ipairs(KnoxMapLootZones.zones) do",
        "        if x >= z.minX and x <= z.maxX and y >= z.minY and y <= z.maxY and inPoly(x, y, z.poly) then",
        "            local area = (z.maxX - z.minX + 1) * (z.maxY - z.minY + 1)",
        "            if not bestArea or area < bestArea then",
        "                best, bestArea = z, area",
        "            end",
        "        end",
        "    end",
        "    return best",
        "end",
        "",
        "local function onFillContainer(roomName, containerType, container)",
        "    if #KnoxMapLootZones.zones == 0 then return end",
        "    if container == nil or type(container) ~= 'userdata' or not instanceof(container, 'ItemContainer') then return end",
        "    local okT, kind = pcall(function() return container:getType() end)",
        "    if okT and kind and SKIP[kind] then return end",
        "    local okS, sq = pcall(function() local p = container:getParent(); return p and p:getSquare() or nil end)",
        "    if not okS or not sq then return end",
        "    local x, y = sq:getX(), sq:getY()",
        "    local z = zoneAt(x, y)",
        "    if not z then return end",
        "    local key = tostring(x) .. ',' .. tostring(y) .. ':' .. tostring(kind or '')",
        "    local done = ModData.getOrCreate('KnoxMapLootZones')",
        "    if done[key] then return end",
        "    done[key] = true",
        "    local items = container:getItems()",
        "    if not items then return end",
        "    -- Paint trimming inside the zone",
        "    if z.paint < 1.0 then",
        "        for i = items:size() - 1, 0, -1 do",
        "            local it = items:get(i)",
        "            if it and string.find(tostring(it:getFullType() or ''), '^Base%.Paint') and ZombRandFloat(0, 1) > z.paint then",
        "                container:Remove(it)",
        "            end",
        "        end",
        "    end",
        "    -- Overall density multiplier (remove when <1, duplicate within capacity when >1)",
        "    local d = z.density",
        "    if d < 1.0 then",
        "        for i = items:size() - 1, 0, -1 do",
        "            if ZombRandFloat(0, 1) > d then container:Remove(items:get(i)) end",
        "        end",
        "    elseif d > 1.0 and items:size() > 0 then",
        "        local extra = math.floor(items:size() * (d - 1.0) + 0.5)",
        "        local orig = items:size()",
        "        for _ = 1, math.min(extra, 12) do",
        "            local pick = items:get(ZombRand(orig))",
        "            if pick and container:hasRoomFor(nil, pick:getWeight()) then",
        "                container:AddItem(pick:getFullType())",
        "            end",
        "        end",
        "    end",
        "    -- Targeted vehicle parts / generator drops in garages, sheds, warehouses",
        "    local rn = string.lower(tostring(roomName or ''))",
        "    if z.vehicleParts > 1.0 and (string.find(rn, 'garage') or string.find(rn, 'mechanic') or string.find(rn, 'gas')) then",
        "        if ZombRandFloat(0, 1) < math.min(0.8, 0.25 * z.vehicleParts) then",
        "            container:AddItem(VEHICLE_ITEMS[ZombRand(#VEHICLE_ITEMS) + 1])",
        "        end",
        "    end",
        "    if z.generators > 1.0 and (string.find(rn, 'garage') or string.find(rn, 'shed') or string.find(rn, 'warehouse')) then",
        "        if ZombRandFloat(0, 1) < math.min(0.5, 0.12 * z.generators) then",
        "            container:AddItem(GENERATOR_ITEMS[ZombRand(#GENERATOR_ITEMS) + 1])",
        "        end",
        "    end",
        "end",
        "",
        "if Events and Events.OnFillContainer then",
        "    Events.OnFillContainer.Add(onFillContainer)",
        "end",
        "",
    ]
    return "\n".join(lines)


def write_zone_loot_lua(project_dir: str, mod_root: str, mod_id: str) -> int:
    """Write or remove `KnoxMapLootZones_<safe_id>.lua` from `<map>_zones.json`."""
    import json as _json
    from generator.rendering.projection import Projector
    from . import zones as _zones
    from .world import CELL_SIZE

    lua_dir = os.path.join(mod_root, "common", "media", "lua", "server", "KnoxMap")
    safe_id = re.sub(r"[^A-Za-z0-9_]", "_", mod_id) or "map"
    out_path = os.path.join(lua_dir, f"KnoxMapLootZones_{safe_id}.lua")
    if os.path.exists(out_path):
        os.remove(out_path)

    map_name = os.path.basename(project_dir)
    info_path = os.path.join(project_dir, f"{map_name}_info.json")
    place_path = os.path.join(project_dir, "placement.json")
    if not os.path.exists(info_path):
        return 0
    zlist = _zones.load(project_dir, map_name)
    if not zlist:
        return 0
    with open(info_path, encoding="utf-8") as fh:
        info = _json.load(fh)
    b = info["bbox"]
    proj = Projector.build(b["south"], b["west"], b["north"], b["east"],
                           float(info["meters_per_tile"]), float(info.get("rotation") or 0.0))
    origin = (0, 0)
    if os.path.exists(place_path):
        with open(place_path, encoding="utf-8") as fh:
            pl = _json.load(fh)
        origin = (int(pl.get("cell_x", 0)), int(pl.get("cell_y", 0)))
    rules = build_zone_loot_rules(zlist, proj, origin, CELL_SIZE)
    lua_src = render_zone_loot_lua(mod_id, rules)
    if lua_src is None:
        return 0
    os.makedirs(lua_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(lua_src)
    return len(rules)
