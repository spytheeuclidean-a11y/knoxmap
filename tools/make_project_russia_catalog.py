"""Build ``knoxbuild/data/project_russia_catalog.json.gz`` from Project Russia Tiles (workshop 3832384016).

The mod is 604 MB and mostly not Russian: it bundles asian-style, Dylan's, SimonMD's and
placeholder_perts' packs. What goes in the catalog is decided by hand, from contact sheets of
every wall, door, roof and furniture sheet the mod adds, and recorded in the tables below.
The builder only checks those choices against the mod: a sprite is kept when the ``.tiles``
definitions give the tile the property the table says it has and a pack holds its pixels.

    python tools/make_project_russia_catalog.py

Sprite names are ``<sheet>_<index:03d>``, as in the Melos catalog.
"""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import knoxpaths
from tools.extract_tiles import PackReader, read_tiles_bin

OUT = ROOT / "knoxbuild" / "data" / "project_russia_catalog.json.gz"

# A game facing is the way the piece looks; the catalog keys furniture by the wall or side it
# stands on, which is the opposite (a piece facing S stands against the north wall).
FACING_TO_ORIENT = {"S": "N", "E": "W", "N": "S", "W": "E"}

# Exterior walls. Each number is the first tile of a set laid out like the game's own:
#   +0 West, +1 North, +2 NorthWest corner, +3 SouthEast post,
#   +8/+9 window wall W/N, +10/+11 door wall W/N.
# One set is one entry, so one material and one window shape. Sets that share a wall but differ
# only in the window cut (podjezd 16 and 32 against 0, say) are left out.
EXTERIOR_SETS: dict[str, list[tuple[str, list[int]]]] = {
    # Soviet precast block: grey concrete slabs with joints, and the tile-faced panels in cream,
    # pink, green and blue. RUS_Walls_house_08 and _09 may be bathroom tile as easily as
    # a facade; they read as the tiled pastel panels of 1970s blocks and are kept as such.
    "panel": [
        ("podjezd_walls_outside_1", [4, 20]),
        ("podjezd_walls_outside_2", [4, 20]),
        ("RUS_Walls_house_08", [0, 16, 32, 48, 64, 80, 96, 112]),
        ("RUS_Walls_house_09", [16, 40, 56]),
    ],
    # Silicate (white and cream), red and the two-tone red-and-cream stair-hall brick.
    "brick": [
        ("podjezd_walls_outside_1", [0, 64, 68, 80]),
        ("podjezd_walls_outside_2", [0, 68, 80]),
        ("RUS_Walls_house_04", [0]),
        ("RUS_Walls_house_69", [0, 16, 36]),
        ("walls_extr_loz", [16]),
        ("more_walls_ddd_01", [0, 24]),
        ("RUS_Rybinsk02", [48]),
    ],
    # Roughcast and painted render.
    "plaster": [
        ("podjezd_walls_outside_2", [64]),
        ("walls_extr_loz", [0]),
        ("walls_ext6r_loz", [16, 20]),
        ("RUS_Rybinsk01", [24, 28]),
        ("RUS_Rybinsk02", [74, 90]),
        ("RUS_Walls_house_04", [40]),
    ],
    # Log, plank and board cladding.
    "timber": [
        ("RUS_Exterior_Walls_22", [0, 16, 32, 48, 64, 80, 96, 112]),
        ("walls_extr_loz", [32, 48]),
        ("walls_ext6r_loz", [0, 4]),
        ("walls_wood_extr_loz", [0, 16]),
        ("RUS_Walls_house_69", [80, 96]),
        ("more_walls_ddd_01", [72, 76]),
    ],
}

# Interior walls: wallpaper and the stair-hall walls painted to shoulder height.
INTERIOR_SETS: list[tuple[str, list[int]]] = [
    ("RUS_Interior_Walls_21", list(range(0, 128, 16))),
    ("RUS_Interior_Walls_22", list(range(0, 128, 16))),
    ("RUS_Interior_Walls_23", list(range(0, 128, 16))),
    ("edit_ddd_RUS_Walls_house", [0, 4, 16, 20, 32, 36, 48, 52]),
    ("walls_interior_house_ddd_01", [0, 4, 16, 20, 32, 36, 48, 52, 64, 68]),
    ("podjezd_walls_loz", [0, 4, 16, 20, 32, 36, 48, 52]),
    ("RUS_Walls_house_01", [16, 32, 48]),
    ("RUS_Walls_house_02", [0, 16, 32, 48, 64, 68, 80, 84]),
]

# Doors, four tiles each: closed W, closed N, open W, open N. 0 to 68 are panelled interior
# doors in nine colours (half of them glazed); 72 to 92 are the metal and carved entrance doors.
DOOR_SHEET = "edit_ddd_RUS_Doors_house_01"
DOOR_BASES = list(range(0, 96, 4))

# Roofs. These sheets share the layout of the game's roofs_01: the slopes, corners and flat top
# of one roof in the first 32 tiles, a second colour 32 tiles on. Slot name -> offset in a set.
ROOF_SLOTS = {
    "SlopeS1": 0, "SlopeS2": 1, "SlopeS3": 2, "SlopeE3": 3, "SlopeE2": 4, "SlopeE1": 5,
    "Outer1": 8, "Outer2": 9, "Outer3": 10, "Inner1": 11, "Inner2": 12, "Inner3": 13,
    "SlopePt5E": 14, "SlopePt5S": 15, "SlopeOnePt5E": 14, "SlopeOnePt5S": 15,
    "CornerSW1": 24, "CornerSW2": 25, "CornerSW3": 26,
    "CornerNE3": 27, "CornerNE2": 28, "CornerNE1": 29,
}
ROOF_TOP_OFFSET = 22
ROOF_SETS: list[tuple[str, int]] = [
    ("roofs_ddd_03", 0),   # wood shingle
    ("roofs_ddd_04", 0),   # corrugated asbestos-cement sheet ("shifer")
    ("roofs_loz", 0),      # light grey sheet
    ("roofs_loz", 32),     # mid grey sheet
    ("roofs_loz_2", 0),    # blue sheet
    ("roofs_loz_2", 32),   # green-grey sheet
    ("roofs_loz_3", 0),    # black sheet
    ("roofs_loz_3", 32),   # dark sheet
]

# Furniture. role -> (layer, sheet, {facing: tile}); every facing needs a full set and the
# tile definitions must agree with the facing given here. A wall piece hangs on the N or W wall
# only, so it carries the S and E facings.
FURNITURE_SETS: dict[str, tuple[str, str, dict[str, int]]] = {
    "rus_stove_iron_0": ("Furniture", "edit_ddd_RUS_House_Furnace", {"S": 6, "N": 7, "E": 14, "W": 15}),
    "rus_stove_iron_1": ("Furniture", "edit_ddd_RUS_House_Furnace", {"S": 27, "N": 28, "E": 35, "W": 36}),
    "rus_stove_iron_2": ("Furniture", "edit_ddd_RUS_House_Furnace", {"S": 41, "N": 43, "E": 40, "W": 42}),
    # Lobby mailbox cabinets, blue and green; the tile definitions call them bedroom drawers.
    "rus_mailboxes_blue": ("Furniture", "edit_ddd_RUS_decor_house_01", {"S": 0, "E": 1, "N": 2, "W": 3}),
    "rus_mailboxes_green": ("Furniture", "edit_ddd_RUS_decor_house_01", {"S": 8, "E": 9, "N": 10, "W": 11}),
    # RusDispenser .. RusDispenser4 of RusMovables.txt (grey, blue, yellow, green).
    "rus_water_dispenser_0": ("WallFurniture", "RUS_fixtures_kitchenware_02", {"S": 0, "E": 1}),
    "rus_water_dispenser_1": ("WallFurniture", "RUS_fixtures_kitchenware_02", {"S": 16, "E": 17}),
    "rus_water_dispenser_2": ("WallFurniture", "RUS_fixtures_kitchenware_02", {"S": 24, "E": 25}),
    "rus_water_dispenser_3": ("WallFurniture", "RUS_fixtures_kitchenware_02", {"S": 32, "E": 33}),
}

# Every item of media/scripts/RusMovables.txt and where it went. None: not catalogued, and why.
MOVABLES: dict[str, str | None] = {
    "RUS_ElectricS1": None,  # hot plate, sits on a counter (no Facing in its tile definitions)
    "RUS_ElectricS2": None,
    "RusDispenser": "rus_water_dispenser_0",
    "RusDispenser2": "rus_water_dispenser_1",
    "RusDispenser3": "rus_water_dispenser_2",
    "RusDispenser4": "rus_water_dispenser_3",
    "RusSink": None,  # IsTableTop sink insert
    # The four ovens use the game's own appliances_cooking_01 tiles, so they are the existing
    # stove roles and nothing in this mod's packs.
    "Mov_GreyOven": "stove", "Mov_ModernOven": "stove",
    "Mov_GreenOven": "stove", "Mov_RedOven": "stove",
}

# Sheets looked at and left out, and why.
REJECTED: dict[str, str] = {
    "walls_exterior_roofs_ddd_01": "gable-end pieces of rusty and grey sheet, not walls",
    "roofs_ddd_01": "low-pitch sets in a layout that is not roofs_01's; no slot map to trust",
    "roofs_ddd_02": "same layout as roofs_ddd_01",
    "Rus_roofs_02": "tiles 0 to 5 (the slopes) are empty",
    "RUS_Roofs_01": "own layout, no flat top",
    "RUS_Roofs_Garage_01": "garage roofs, own layout",
    "MV_RUS_roof_02_Lite": "own layout",
    "Dolgopa_01": "posters, 4 tiles of ads; no Facing or MoveType in the definitions",
    "Dwalls_01": "empty in the pack",
    "RUS_Walls_house_bort_01": "parapet and bort strips, no wall set",
    "RUS_Walls_house_05": "curtain and flag pieces",
    "RUS_Walls_house_06": "curtain and gable pieces",
    "RUS_Walls_house_07": "wall frames only",
    "RUS_Walls_house_10": "single strips and trims",
    "RUS_Walls_house_03": "ceramic tile for bathrooms",
    "podjezd_walls_outside_1/2 (48, 52, 112, 116)": "no window wall",
    "RUS_Doors_house_01": "same doors as edit_ddd_RUS_Doors_house_01",
    "RUS_Doors_garage_01": "garage leaf pieces, not W/N/open sets",
    "RUS_fixtures_kitchenware_01": "tabletop appliances",
}


def _scan(media: Path, sheets: set[str]) -> tuple[set[str], dict[str, dict[int, dict[str, str]]]]:
    """(sprites a pack holds, tile properties) for the given sheets."""
    present: set[str] = set()
    for pack in sorted((media / "texturepacks").glob("*.pack")):
        r = PackReader(str(pack))
        try:
            for _pn, entries, read_png in r.pages():
                for ename, _x, _y, w, h, *_ in entries:
                    if w > 0 and h > 0 and "_" in ename:
                        sh, idx_s = ename.rsplit("_", 1)
                        if sh in sheets and idx_s.isdigit():
                            present.add(f"{sh}_{int(idx_s):03d}")
                read_png()
        finally:
            r.f.close()
    props: dict[str, dict[int, dict[str, str]]] = {}
    for path in sorted(media.glob("*.tiles")):
        for name, _fname, _cols, _rows, tiles in read_tiles_bin(str(path)):
            if name in sheets:
                props[name] = tiles
    return present, props


def _all_sheets() -> set[str]:
    sheets = {s for sets in EXTERIOR_SETS.values() for s, _ in sets}
    sheets |= {s for s, _ in INTERIOR_SETS}
    sheets |= {DOOR_SHEET} | {s for s, _ in ROOF_SETS} | {s for _, s, _ in FURNITURE_SETS.values()}
    return sheets


def build_catalog(media: Path) -> dict:
    present, props = _scan(media, _all_sheets())
    used: set[str] = set()

    def has(sheet: str, idx: int, key: str) -> bool:
        return f"{sheet}_{idx:03d}" in present and key in props.get(sheet, {}).get(idx, {})

    def wall(sheet: str, base: int, category: str) -> dict | None:
        slots = {"West": (0, "WallW"), "North": (1, "WallN"), "NorthWest": (2, "WallNW"),
                 "SouthEast": (3, "WallSE"), "WestWindow": (8, "WindowW"),
                 "NorthWindow": (9, "WindowN"), "WestDoor": (10, "DoorWallW"),
                 "NorthDoor": (11, "DoorWallN")}
        if not all(has(sheet, base + off, key) for off, key in slots.values()):
            return None
        tiles = {k: f"{sheet}_{base + off:03d}" for k, (off, _key) in slots.items()}
        for n in range(1, 20):
            tiles[f"WestWindow{n}"] = tiles["WestWindow"]
            tiles[f"NorthWindow{n}"] = tiles["NorthWindow"]
        used.add(sheet)
        return {"name": f"{sheet}_{base:03d}", "entry": {"category": category, "tiles": tiles}}

    def walls(sets: list[tuple[str, list[int]]], category: str) -> list[dict]:
        found = (wall(sheet, base, category) for sheet, bases in sets for base in bases)
        return [w for w in found if w]

    exterior = {group: walls(sets, "exterior_walls") for group, sets in EXTERIOR_SETS.items()}
    interior = walls(INTERIOR_SETS, "interior_walls")

    doors = []
    for base in DOOR_BASES:
        if (has(DOOR_SHEET, base, "doorW") and has(DOOR_SHEET, base + 1, "doorN")
                and all(f"{DOOR_SHEET}_{base + k:03d}" in present for k in (2, 3))):
            doors.append({"name": f"{DOOR_SHEET}_{base:03d}", "entry": {"category": "doors", "tiles": {
                "West": f"{DOOR_SHEET}_{base:03d}", "North": f"{DOOR_SHEET}_{base + 1:03d}",
                "WestOpen": f"{DOOR_SHEET}_{base + 2:03d}", "NorthOpen": f"{DOOR_SHEET}_{base + 3:03d}"}}})
            used.add(DOOR_SHEET)

    roofs = []
    for sheet, base in ROOF_SETS:
        offsets = [*ROOF_SLOTS.values(), ROOF_TOP_OFFSET]
        if not all(f"{sheet}_{base + off:03d}" in present for off in offsets):
            continue
        top = f"{sheet}_{base + ROOF_TOP_OFFSET:03d}"
        roofs.append({"name": f"{sheet}_{base:03d}", "entry": {
            "slopes": {"category": "roof_slopes",
                       "tiles": {k: f"{sheet}_{base + off:03d}" for k, off in ROOF_SLOTS.items()}},
            "tops": {"category": "roof_tops",
                     "tiles": {f"{side}{n}": top for side in ("West", "North") for n in (1, 2, 3)}},
        }})
        used.add(sheet)

    furniture: dict[str, dict] = {}
    layers: dict[str, str] = {}
    for role, (layer, sheet, facings) in FURNITURE_SETS.items():
        if all(has(sheet, idx, "Facing") and props[sheet][idx]["Facing"] == facing
               for facing, idx in facings.items()):
            furniture[role] = {FACING_TO_ORIENT[f]: {"0,0": f"{sheet}_{idx:03d}"}
                               for f, idx in facings.items()}
            layers[role] = layer
            used.add(sheet)

    return {
        "PROJECT_RUSSIA_SHEETS": sorted(used),
        "RUS_EXTERIOR_WALLS": exterior,
        "RUS_INTERIOR_WALLS": interior,
        "RUS_DOORS": doors,
        "RUS_ROOFS": roofs,
        "FURNITURE": furniture,
        "FURNITURE_LAYERS": layers,
    }


def main() -> int:
    media = knoxpaths.project_russia_media()
    if media is None:
        print("Project Russia Tiles not found on this PC.")
        return 1
    data = build_catalog(media)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    # mtime=0 keeps the committed bytes the same on every run.
    with open(OUT, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
        f.write(json.dumps(data, separators=(",", ":")).encode("utf-8"))
    print(
        f"Wrote {OUT} ({OUT.stat().st_size} bytes): "
        + ", ".join(f"{g}={len(v)}" for g, v in data["RUS_EXTERIOR_WALLS"].items())
        + f", interior={len(data['RUS_INTERIOR_WALLS'])}, doors={len(data['RUS_DOORS'])}"
        f", roofs={len(data['RUS_ROOFS'])}, furniture={len(data['FURNITURE'])}"
        f", sheets={len(data['PROJECT_RUSSIA_SHEETS'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
