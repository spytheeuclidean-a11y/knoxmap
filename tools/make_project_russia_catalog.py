"""Build ``knoxbuild/data/project_russia_catalog.json.gz`` from Project Russia Tiles (workshop 3832384016).

The mod is 604 MB and mostly not Russian: it bundles asian-style, Dylan's, SimonMD's and
placeholder_perts' packs. What goes in the catalog is decided by hand, from contact sheets of
every wall, door, roof and furniture sheet the mod adds, and recorded in the tables below.
The builder only checks those choices against the mod: a sprite is kept when the ``.tiles``
definitions give the tile the property the table says it has and a pack holds its pixels.

    python tools/make_project_russia_catalog.py

Sprite names are ``<sheet>_<index:03d>``, as in the Melos catalog.

The survey of everything else the mod holds (and what was left out) is
docs/RUSSIA_TILE_SURVEY.md; the tables from TABLETOP_SETS down are the part of it that the
Russian profile can draw on in the overhaul (docs/RUSSIA_OVERHAUL_PLAN.md, steps 9 to 13).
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
    # CLH.Mov_Woodpile and Mov_Woodpile1 (CLH_WoodpileItem.txt). The four facings of each are
    # the pack's low stacks of split logs; the tall piles in the same sheet have no tile
    # definitions and are listed under rus_firewood_pile below.
    "rus_woodpile_0": ("Furniture", "CLH_firewood", {"W": 16, "N": 17, "E": 18, "S": 19}),
    "rus_woodpile_1": ("Furniture", "CLH_firewood", {"W": 20, "N": 21, "E": 22, "S": 23}),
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

# Things that stand on a surface (IsTableTop in the tile definitions): kept apart from
# FURNITURE_SETS because a role there is placed on the floor. Same shape as FURNITURE_SETS
# (the layer is unused), and the output has the same {orientation: {"0,0": sprite}} form.
TABLETOP_SETS: dict[str, tuple[str, str, dict[str, int]]] = {
    "rus_tv_rassvet": ("Furniture", "appliances_rassvet_01", {"E": 8, "S": 9, "W": 10, "N": 11}),
}

# Wall sets that are not one of the four building groups above: a kiosk, a plywood hut,
# corrugated sheet (grey and blue), a church wall and a white plaster wall. Same layout as
# EXTERIOR_SETS.
SPECIAL_WALL_SETS: dict[str, list[tuple[str, list[int]]]] = {
    "kiosk": [("RUS_Kiosk01", [36])],
    "hut": [("RUS_Pobednoe_1", [0, 24])],
    "sheet": [("RUS_Walls_street_decor_01", [0, 16])],
    "church": [("walls_church_loz", [32])],
    "white": [("Dwalls_01", [0])],
}

# Fence sets in the layout of the game's own fencing_01 rows (and of knoxbuild.fences.STYLES):
# +0/+1 west edge, +2/+3 north edge, +4 corner, a post at +5 to +7. One row of eight is one
# colour. A row is kept when each piece is a fence piece of the right edge in the tile
# definitions and a pack holds its pixels; the post is optional.
FENCE_SHEETS = ["MV_RUS_village_fence_high_01", "MV_RUS_village_fence_high_02",
                "MV_RUS_village_fence_small_01"]
FENCE_WEST = ("WallW", "HoppableW", "TallHoppableW")
FENCE_NORTH = ("WallN", "HoppableN", "TallHoppableN")

# Wall overlays that hang on a wall: the Soviet mosaic panels, split by the edge they are for
# (attachedN / attachedW in the tile definitions).
MOSAIC_SHEET = "RUS_Walls_mosaic_01"

# Single-sprite objects, role -> [(sheet, indices)]; None is every sprite the packs hold for
# that sheet. A sprite is kept when a pack holds its pixels; the survey says which sheets also
# have tile definitions (a sprite without one draws, but blocks and lights nothing). Which way
# each piece faces is not decoded here: a step that places one looks at it first.
OBJECT_SETS: dict[str, list[tuple[str, list[int] | None]]] = {
    # Playground from a Russian kids' park: climbing frames, swings, see-saws, slides with
    # their ladders, and a sandpit in two colours.
    "rus_playground_climber": [("MV_RUS_kids_park_playgrounds_01", None)],
    "rus_playground_seesaw": [("MV_RUS_kids_park_playgrounds_02", None)],
    "rus_playground_swing": [("MV_RUS_kids_park_playgrounds_03", None)],
    "rus_playground_slide": [("MV_RUS_kids_park_playgrounds_05", None)],
    "rus_playground_sandpit": [("MV_RUS_kids_park_playgrounds_06", None)],
    "rus_playground_frame": [("MV_RUS_kids_park_playgrounds_04", None),
                             ("RUS_kids_park_playground_1", None)],
    # Bus stop: green shelter panels, roof, wooden bench slats, blue bus signs, a bin.
    "rus_bus_stop": [("RUS_Road_Stop_01", None)],
    # Concrete blocks and rings, kerbs, tyres, a green skip, rubble, a well head.
    "rus_street_clutter": [("RUS_Street_01", None)],
    # Round brick and concrete chimneys (eight colours).
    "rus_chimney": [("RUS_Street_03", None)],
    # Wooden power poles, cross arms and wires; a pole-mounted transformer.
    "rus_power_line": [("RUS_Street_LEP_01", None), ("RUS_Street_LEP_02", None)],
    # Transformer-substation doors and walls (a substation is a small windowless building).
    "rus_substation": [("RUS_TP", None)],
    "rus_traffic_light": [("RUS_russian_SVETOFOR", None)],
    "rus_road_warning_sign": [("RUS_PDD_Predup", None)],
    # Dbarrier: stop and no-entry signs, bollards, hydrant, manhole, street lamps, mail boxes,
    # barriers, level-crossing booms. 56, 63, 64 and 71 are the pieces with barrier definitions.
    "rus_street_objects": [("Dbarrier", None)],
    "rus_crossing_barrier": [("Dbarrier", [56, 63, 64, 71])],
    # Blue and green direction signs in Cyrillic, "KARANTIN" boards, large dark letters.
    "rus_sign_direction": [("RUS_SignCity", None)],
    # Street-name plates on a post: blue (street) and white (house number). The first two
    # sheets are lettered with real towns' street names, the other two say "Russia".
    "rus_sign_street_name": [("RUS_namesigns_01", None), ("RUS_namesigns_02", None),
                             ("RUS_namesigns_03", None), ("RUS_namesigns_04", None)],
    # Shop fascias in Cyrillic: PRODUKTY, APTEKA, UNIVERMAG, POCHTA, POLIKLINIKA, OBUV, MEBEL,
    # TKANI, PIVO RYBA, OVOSHCHI, ATELE, PIROZHKI, MILITSIYA and others. Each reads on two
    # faces (north and west wall) in adjacent sprites. A few are brand logos (a sandwich chain
    # at D_signs 0, a car maker at 84 to 87): the step that picks signs picks by index.
    "rus_sign_shop": [("D_signs", None), ("D_signs_2", None)],
    # Park bench, two tiles wide: S 0-1, E 2-3, N 4-5, W 6-7, and a second kind at 32-35
    # (S, E only). All carry the "Park Bench" name in the tile definitions.
    "rus_park_bench": [("furniture_seating_loz", [0, 1, 2, 3, 4, 5, 6, 7, 32, 33, 34, 35])],
    # Bust on a plinth, a stele, a round mosaic panel on a post.
    "rus_monument": [("statues_loz", [0, 1, 2])],
    # Graves: headstones, wooden crosses, wreaths, grave mounds.
    "rus_grave": [("graveyard_loz", None)],
    # Orthodox church: cream walls with arched windows and doors, a gilt cross, domes.
    "rus_church": [("RUS_Church_01", None), ("RUS_Church_02", None), ("walls_church_loz", None)],
    # Greenhouse: glazed wall pieces with doors, gable ends, and the glass roof in white,
    # brown and green frames; and a polytunnel (arched cover with end doors).
    "rus_greenhouse_wall": [("walls_greenhouse_01", None)],
    "rus_greenhouse_gable": [("roof_walls_greenhouse_01", None)],
    "rus_greenhouse_roof": [("roofs_greenhouse_01", None)],
    "rus_polytunnel": [("MV_RUS_village_hydroponic_ogorod_01", None)],
    # Industry: large grey tank walls and lids; brick pipe segments, concrete columns and
    # guard rails. None of these sheets has tile definitions.
    "rus_tank": [("RUS_reservoirs", None)],
    "rus_industry_tube": [("RUS_industry_tube_01", None), ("RUS_Industry01", None)],
    # Blue-grey pipes in pairs on low supports, straight and cornering. Named for radiator
    # pipes, so the only candidate for a heating run; no tile definitions.
    "rus_heating_pipe": [("MV_RUS_temperature_heating_radiator_pipes_01", None)],
    # Tall stacks of firewood, in four sizes. No tile definitions; see rus_woodpile_*.
    "rus_firewood_pile": [("CLH_firewood", [0, 1, 8, 9, 10, 11, 12, 13, 14, 15, 24, 25])],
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
    "Dolgopa_01": "dark billboard posters and ads; no Facing or MoveType in the definitions",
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
    # Looked at for the overhaul (docs/RUSSIA_TILE_SURVEY.md) and left out:
    "Dsigns": "posters and brand adverts (a burger chain, a sandwich chain, a sports club)",
    "Dmemes": "framed pictures and jokes, not street furniture",
    "Gerb": "framed pictures and flags in the Dmemes layout",
    "Djapan": "Japanese-style ads",
    "ng": "one New Year tree; the other four tiles are empty",
    "Dfloor": "defined but not in any pack",
    "Dolgopa_roadsigns_01": "defined but not in any pack",
    "industry_tk_01": "plain white walls with doors and windows, meant to be tinted",
    "industry_tk_02": "defined but not in any pack",
    "RUS_ChesOil_01": "a petrol-station shop front in the game's Fossoil style, not Russian",
    "appliances_radio_01": "the mod redefines the game's own sheet of this name, so a lot that uses "
                           "it cannot be told from a vanilla one (see PROJECT_RUSSIA_SHEETS)",
    "vegetation_indoor_01": "same: the game has a sheet of this name (pot plants, a raised bed)",
    "appliances_com_01": "ham radios, walkie-talkies and a rifle prop; nothing domestic",
    "MV_RUS_fence_high_01": "see-through wire and board fences in a four-tile layout (W 0-3, N 4-7)",
    "RUS_fencing_01": "brick posts and iron rails in a different layout from the fence rows",
    "rus_fence_krest": "metal rails with a post, a different layout from the fence rows",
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
    sheets |= {s for _, s, _ in TABLETOP_SETS.values()}
    sheets |= {s for sets in SPECIAL_WALL_SETS.values() for s, _ in sets}
    sheets |= set(FENCE_SHEETS) | {MOSAIC_SHEET}
    sheets |= {s for parts in OBJECT_SETS.values() for s, _ in parts}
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
    special_walls = {group: walls(sets, "exterior_walls")
                     for group, sets in SPECIAL_WALL_SETS.items()}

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

    def facing_set(sheet: str, facings: dict[str, int]) -> dict | None:
        if all(has(sheet, idx, "Facing") and props[sheet][idx]["Facing"] == facing
               for facing, idx in facings.items()):
            used.add(sheet)
            return {FACING_TO_ORIENT[f]: {"0,0": f"{sheet}_{idx:03d}"} for f, idx in facings.items()}
        return None

    furniture: dict[str, dict] = {}
    layers: dict[str, str] = {}
    for role, (layer, sheet, facings) in FURNITURE_SETS.items():
        found = facing_set(sheet, facings)
        if found:
            furniture[role] = found
            layers[role] = layer
    tabletop = {role: found for role, (_layer, sheet, facings) in TABLETOP_SETS.items()
                if (found := facing_set(sheet, facings))}

    def fence_piece(sheet: str, idx: int, keys: tuple[str, ...]) -> bool:
        return f"{sheet}_{idx:03d}" in present and any(k in props.get(sheet, {}).get(idx, {})
                                                      for k in keys)

    fences: dict[str, dict] = {}
    for sheet in FENCE_SHEETS:
        for base in range(0, 1024, 8):
            if not (fence_piece(sheet, base, FENCE_WEST) and fence_piece(sheet, base + 1, FENCE_WEST)
                    and fence_piece(sheet, base + 2, FENCE_NORTH)
                    and fence_piece(sheet, base + 3, FENCE_NORTH)
                    and fence_piece(sheet, base + 4, FENCE_WEST) and fence_piece(sheet, base + 4, FENCE_NORTH)):
                continue
            row = {"west1": base, "west2": base + 1, "north1": base + 2, "north2": base + 3,
                   "nw": base + 4}
            post = next((base + o for o in (5, 6, 7) if has(sheet, base + o, "WallSE")), None)
            if post is not None:
                row["post"] = post
            fences[f"{sheet}_{base:03d}"] = {k: f"{sheet}_{v:03d}" for k, v in row.items()}
            used.add(sheet)

    mosaic: dict[str, list[str]] = {"N": [], "W": []}
    for sprite in sorted(present):
        sheet, idx = sprite.rsplit("_", 1)
        if sheet == MOSAIC_SHEET:
            for edge, key in (("N", "attachedN"), ("W", "attachedW")):
                if key in props.get(sheet, {}).get(int(idx), {}):
                    mosaic[edge].append(sprite)
    if mosaic["N"] or mosaic["W"]:
        used.add(MOSAIC_SHEET)

    objects: dict[str, list[str]] = {}
    for role, parts in OBJECT_SETS.items():
        sprites: list[str] = []
        for sheet, indices in parts:
            if indices is None:
                held = sorted((s for s in present if s.rsplit("_", 1)[0] == sheet),
                              key=lambda s: int(s.rsplit("_", 1)[1]))
            else:
                held = [f"{sheet}_{i:03d}" for i in indices if f"{sheet}_{i:03d}" in present]
            if held:
                used.add(sheet)
            sprites += held
        if sprites:
            objects[role] = sprites

    return {
        "PROJECT_RUSSIA_SHEETS": sorted(used),
        "RUS_EXTERIOR_WALLS": exterior,
        "RUS_INTERIOR_WALLS": interior,
        "RUS_DOORS": doors,
        "RUS_ROOFS": roofs,
        "FURNITURE": furniture,
        "FURNITURE_LAYERS": layers,
        "RUS_TABLETOP": tabletop,
        "RUS_SPECIAL_WALLS": special_walls,
        "RUS_FENCES": fences,
        "RUS_MOSAICS": mosaic,
        "RUS_OBJECTS": objects,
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
        f", tabletop={len(data['RUS_TABLETOP'])}, special walls="
        + "/".join(f"{g}={len(v)}" for g, v in data["RUS_SPECIAL_WALLS"].items())
        + f", fences={len(data['RUS_FENCES'])}, objects={len(data['RUS_OBJECTS'])}"
        f", sheets={len(data['PROJECT_RUSSIA_SHEETS'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
