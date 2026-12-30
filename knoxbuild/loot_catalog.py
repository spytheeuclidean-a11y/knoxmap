"""Parse Project Zomboid's `ProceduralDistributions.lua` for the Loot Editor.

Reads the installed game's `media/lua/server/Items/ProceduralDistributions.lua`
directly so KnoxMap never has to hardcode thousands of Build 42 items. Results
are cached in memory by `(path, mtime)` and grouped into POI categories matching
`knoxbuild/loot.py`. If Project Zomboid is not installed locally, a compact
built-in fallback index is returned so the UI still works.
"""
from __future__ import annotations

import re
from pathlib import Path

import knoxpaths
from knoxbuild.loot import CATEGORY_KEYWORDS

CATEGORY_LABELS: dict[str, str] = {
    "industrial": "Industrial",
    "medical": "Medical",
    "food": "Restaurant & Food",
    "weapons": "Weapons & Security",
    "retail": "Retail",
    "residential": "Residential",
    "books": "School & Office",
    "survival": "Survival",
    "other": "Other",
}

# Map our UI category ids to keyword tuples for classifying distribution keys.
_CAT_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("medical", CATEGORY_KEYWORDS["medical"]),
    ("weapons", CATEGORY_KEYWORDS["weapons"]),
    ("industrial", CATEGORY_KEYWORDS["mechanics"] + CATEGORY_KEYWORDS["tools"]),
    ("food", CATEGORY_KEYWORDS["food"]),
    ("books", CATEGORY_KEYWORDS["books"]),
    ("survival", CATEGORY_KEYWORDS["survival"]),
    ("retail", ("store", "shop", "mall", "boutique", "comic", "sport", "music",
                "electronics", "jewel", "pawn", "video", "hobby", "art", "pet",
                "florist", "gift", "clothing", "shoe", "apparel")),
    ("residential", ("kitchen", "bedroom", "bathroom", "livingroom", "wardrobe",
                     "dresser", "closet", "laundry", "garage", "shed", "attic",
                     "basement", "cabinet", "shelf")),
)

_DIST_HEAD = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*\{\s*$")
_ITEMS_OPEN = re.compile(r"^\s*items\s*=\s*\{\s*$")
_ITEM_PAIR = re.compile(r'"([^"]+)"\s*,\s*([0-9]+(?:\.[0-9]+)?)')
_CAMEL_SPLIT = re.compile(r"([a-z0-9])([A-Z])")

_CACHE: dict[str, object] = {"key": None, "data": None}


def _human_subtype(dist_id: str) -> str:
    text = dist_id.replace("_", " ")
    text = _CAMEL_SPLIT.sub(r"\1 \2", text)
    return text.strip() or dist_id


def _human_item(item_id: str) -> str:
    base = item_id.split(".", 1)[-1]
    base = base.replace("_", " ")
    base = _CAMEL_SPLIT.sub(r"\1 \2", base)
    return base.strip() or item_id


def _classify_dist(dist_id: str) -> str:
    lower = dist_id.lower()
    for cat_id, kws in _CAT_RULES:
        if any(kw in lower for kw in kws):
            return cat_id
    return "other"


def _dist_file() -> Path | None:
    try:
        media = knoxpaths.pz_media_dir()
    except Exception:
        media = None
    if media:
        cand = Path(media) / "lua" / "server" / "Items" / "ProceduralDistributions.lua"
        if cand.is_file():
            return cand
    try:
        game = knoxpaths.pz_install_dir()
    except Exception:
        return None
    if not game:
        return None
    cand = Path(game) / "media" / "lua" / "server" / "Items" / "ProceduralDistributions.lua"
    return cand if cand.is_file() else None


def parse_procedural_lua(text: str) -> dict[str, list[dict]]:
    """Parse `ProceduralDistributions.list = { ... }` into `{dist_id: [{id, name, weight}]}`."""
    tables: dict[str, list[dict]] = {}
    in_list = False
    cur_dist: str | None = None
    in_items = False
    items_depth = 0
    seen_in_dist: dict[str, float] = {}

    for raw in text.splitlines():
        line = raw.split("--", 1)[0]
        if not line.strip():
            continue
        if not in_list:
            if "ProceduralDistributions.list" in line and "{" in line:
                in_list = True
            continue
        if cur_dist is None:
            m = _DIST_HEAD.match(line)
            if m:
                cur_dist = m.group(1)
                seen_in_dist = {}
                in_items = False
                items_depth = 0
            continue
        if not in_items:
            if _ITEMS_OPEN.match(line):
                in_items = True
                items_depth = 1
            elif line.strip().startswith("}"):
                cur_dist = None
            continue

        # Inside items = { ... }
        for item_id, w_str in _ITEM_PAIR.findall(line):
            norm = item_id if "." in item_id else f"Base.{item_id}"
            try:
                w = float(w_str)
            except ValueError:
                continue
            # Keep the highest listed weight if a table repeats an item.
            if norm not in seen_in_dist or w > seen_in_dist[norm]:
                seen_in_dist[norm] = w

        items_depth += line.count("{") - line.count("}")
        if items_depth <= 0:
            if seen_in_dist:
                tables[cur_dist] = [
                    {"id": iid, "name": _human_item(iid), "weight": round(w, 4)}
                    for iid, w in sorted(seen_in_dist.items(), key=lambda kv: _human_item(kv[0]).lower())
                ]
            in_items = False
            cur_dist = None
    return tables


def _fallback_tables() -> dict[str, list[dict]]:
    raw = {
        "GarageTools": [
            ("Base.CarBattery1", 1.5), ("Base.CarBatteryCharger", 0.4),
            ("Base.Generator", 0.6), ("Base.ElectronicsMag4", 0.25),
            ("Base.PetrolCan", 2.0), ("Base.Jack", 1.2),
            ("Base.LugWrench", 1.4), ("Base.Wrench", 2.2),
            ("Base.PaintRed", 4.0), ("Base.Hammer", 3.0), ("Base.Crowbar", 1.0),
        ],
        "MechanicShelfTools": [
            ("Base.CarBattery2", 1.2), ("Base.CarBattery3", 0.8),
            ("Base.CarBatteryCharger", 1.0), ("Base.TirePump", 2.5),
            ("Base.Jack", 2.0), ("Base.Wrench", 3.0), ("Base.BlowTorch", 1.1),
        ],
        "WarehouseTools": [
            ("Base.Sledgehammer", 0.2), ("Base.Generator", 0.5),
            ("Base.WoodAxe", 0.8), ("Base.NailsBox", 3.5), ("Base.Saw", 2.0),
        ],
        "MedicalStorageDrugs": [
            ("Base.Bandage", 6.0), ("Base.Disinfectant", 4.0),
            ("Base.Antibiotics", 1.5), ("Base.SutureNeedle", 2.0), ("Base.Pills", 4.5),
        ],
        "PharmacyDrugs": [
            ("Base.Antibiotics", 2.2), ("Base.PillsBeta", 3.8),
            ("Base.AlcoholWipes", 4.5), ("Base.Bandage", 5.0),
        ],
        "RestaurantKitchen": [
            ("Base.Pasta", 4.0), ("Base.OliveOil", 2.0),
            ("Base.TinnedSoup", 3.5), ("Base.KitchenKnife", 2.5), ("Base.Pot", 1.8),
        ],
        "GunStoreCounter": [
            ("Base.Pistol", 3.0), ("Base.Bullets9mmBox", 5.0),
            ("Base.Shotgun", 2.2), ("Base.ShotgunShellsBox", 4.5),
        ],
        "BookstoreBooks": [
            ("Base.BookCarpentry1", 2.0), ("Base.BookMechanic1", 1.8),
            ("Base.BookElectrician1", 1.6), ("Base.ElectronicsMag4", 0.6),
        ],
    }
    return {
        dist: [
            {"id": iid, "name": _human_item(iid), "weight": w}
            for iid, w in sorted(items, key=lambda kv: _human_item(kv[0]).lower())
        ]
        for dist, items in raw.items()
    }


def _build_response(tables: dict[str, list[dict]], source: str) -> dict:
    grouped: dict[str, list[dict]] = {}
    all_items_map: dict[str, str] = {}

    for dist_id, items in sorted(tables.items(), key=lambda kv: _human_subtype(kv[0]).lower()):
        cat_id = _classify_dist(dist_id)
        grouped.setdefault(cat_id, []).append({
            "id": dist_id,
            "label": _human_subtype(dist_id),
            "item_count": len(items),
            "items": items,
        })
        for it in items:
            all_items_map.setdefault(it["id"], it["name"])

    cat_order = ("industrial", "medical", "food", "weapons", "retail",
                 "residential", "books", "survival", "other")
    categories = [
        {"id": cid, "label": CATEGORY_LABELS[cid], "subtypes": grouped[cid]}
        for cid in cat_order
        if cid in grouped
    ]
    all_items = [
        {"id": iid, "name": name}
        for iid, name in sorted(all_items_map.items(), key=lambda kv: (kv[1].lower(), kv[0].lower()))
    ]
    return {
        "source": source,
        "categories": categories,
        "all_items": all_items,
        "distribution_count": len(tables),
        "item_count": len(all_items),
    }


def load_catalog(force: bool = False) -> dict:
    """Return the cached loot catalog from the installed PZ game (or fallback)."""
    dist_path = _dist_file()
    if dist_path is not None:
        try:
            st = dist_path.stat()
            key = (str(dist_path), st.st_mtime_ns, st.st_size)
            if not force and _CACHE["key"] == key and _CACHE["data"] is not None:
                return _CACHE["data"]  # type: ignore[return-value]
            text = dist_path.read_text(encoding="utf-8", errors="replace")
            tables = parse_procedural_lua(text)
            if tables:
                data = _build_response(tables, str(dist_path))
                _CACHE["key"] = key
                _CACHE["data"] = data
                return data
        except OSError:
            pass

    if not force and _CACHE["key"] == "fallback" and _CACHE["data"] is not None:
        return _CACHE["data"]  # type: ignore[return-value]
    data = _build_response(_fallback_tables(), "builtin-fallback")
    _CACHE["key"] = "fallback"
    _CACHE["data"] = data
    return data
