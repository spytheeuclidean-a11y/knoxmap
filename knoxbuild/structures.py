"""Write the bridges, overpasses and monuments generator/structures.py planned.

The renderer leaves a list of tiles, each on a storey and a layer. They go into
buildings with no rooms, one per map cell, the way fences do (see fences.py),
drawn as the building's user tiles: BuildingEd keeps a grid of those per layer
name per floor, and WorldEd lays them over the ground when it compiles the lots.
"""
from __future__ import annotations

import json
import os
from xml.sax.saxutils import escape, quoteattr

import knoxfiles

from . import catalog as C

CELL = 300
CAMPANILE_SIDE = 3
CAMPANILE_SHIFT = 3
CAMPANILE_FLOOR = "floors_exterior_tilesandstone_01_7"


def ru_monument_rows(rows: list) -> list:
    """Project Russia's monuments in place of the generic ones.

    generator/structures.py draws a mapped statue as a cemetery angel and a mapped
    memorial stone as a ramp block. On a Russian map with the mod these become a
    bust on a plinth or a round mosaic panel on a post (statues_loz 0, 2), and a
    stele (statues_loz 1). There is no Lenin statue, eternal flame or star
    obelisk in the mod, so those are the nearest. Obelisks and columns stay blocks.
    """
    from generator.structures import STATUES, ramp_tile

    have = set(C.RUS_OBJECTS.get("rus_monument", ()))
    bust, stele, panel = ("statues_loz_%03d" % n for n in (0, 1, 2))
    if not {bust, stele, panel} <= have:
        return rows
    stone = ramp_tile("N", 10)
    out = []
    for x, y, z, layer, tile in rows:
        if layer == "Furniture" and tile in STATUES:
            tile = panel if (x * 3 + y) % 4 == 0 else bust
        elif layer == "Floor" and z == 0 and tile == stone:
            layer, tile = "Furniture", stele
        out.append([x, y, z, layer, tile])
    return out


def campanile(cx: int, cy: int, storeys: int) -> list[tuple[int, int, int, str, str]]:
    """An Italian bell tower round (cx, cy): four stone walls three squares
    long, an arch in each side of the belfry and a low clay roof.

    A wall stands on the west or north edge of its square, so the east and
    south sides are on the squares just past the tower.
    """
    from .regional import it_house_styles

    style = next(s for s in it_house_styles() if s["name"].startswith("it_pietra"))
    wall, slopes = style["exterior"]["tiles"], style["roof"]["slopes"]["tiles"]
    x0, y0, n = cx - 1, cy - 1, CAMPANILE_SIDE
    rows = []
    for z in range(storeys):
        # The arch of BuildingEd's window cut-out 10: a hole in the wall, no window.
        west, north = ((wall["WestWindow10"], wall["NorthWindow10"]) if z == storeys - 1
                       else (wall["West"], wall["North"]))
        for i in range(n):
            mid = i == n // 2
            for far in (0, n):
                if far or i:          # the near corner is one piece, both ways
                    rows.append((x0 + far, y0 + i, z, "Walls", west if mid else wall["West"]))
                    rows.append((x0 + i, y0 + far, z, "Walls", north if mid else wall["North"]))
        rows.append((x0, y0, z, "Walls", wall["NorthWest"]))
        rows.append((x0 + n, y0 + n, z, "Walls", wall["SouthEast"]))
        if z in (0, storeys - 1):     # the belfry's floor shows through its arches
            rows += [(x0 + i, y0 + j, z, "Floor", CAMPANILE_FLOOR) for i in range(n) for j in range(n)]
    names = (("OuterSlope30NW1", "Slope30N1", "OuterSlope30NE1"),
             ("Slope30W1", "Peak30Quad2", "Slope30E1"),
             ("OuterSlope30SW1", "Slope30S1", "OuterSlope30SE1"))
    rows += [(x0 + i, y0 + j, storeys, "Roof", slopes[name])
             for j, line in enumerate(names) for i, name in enumerate(line)]
    return rows


def campanile_squares(cx: int, cy: int) -> list[tuple[int, int]]:
    return [(cx + dx, cy + dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]


def italian_steeples(rows: list, steeples: list, occupied=None) -> list:
    """Each mapped bell tower as a campanile in place of its concrete needle,
    moved off the church it stands against by up to CAMPANILE_SHIFT squares.
    One with no room even then stays as it was mapped."""
    from generator.structures import BLOCK, PLINTH

    def fits(x, y):
        # The far walls stand on the squares past the tower.
        return occupied is None or (
            1 <= x < occupied.shape[1] - 2 and 1 <= y < occupied.shape[0] - 2
            and not occupied[y - 1:y + 2, x - 1:x + 2].any())

    raised, gone = [], set()
    reach = range(-CAMPANILE_SHIFT, CAMPANILE_SHIFT + 1)
    for cx, cy, storeys in steeples:
        spots = [(dx * dx + dy * dy, cx + dx, cy + dy) for dx in reach for dy in reach
                 if fits(cx + dx, cy + dy)]
        if not spots:
            continue
        _far, tx, ty = min(spots)
        gone.update(campanile_squares(cx, cy))
        raised += [list(t) for t in campanile(tx, ty, storeys)]
    return [r for r in rows if (r[0], r[1]) not in gone or r[4] not in (BLOCK, PLINTH)] + raised


def build_structures(out_dir: str, map_name: str, bdir: str,
                     ru_monuments: bool = False, region: str | None = None,
                     occupied=None) -> tuple[list, dict]:
    from .world import Placement

    path = os.path.join(out_dir, f"{map_name}_structures.json")
    data = knoxfiles.read(path, "the bridges and monuments")
    if not data:
        return [], {"bridges": 0, "monuments": 0, "tiles": 0}
    rows = data.get("tiles") or []
    if ru_monuments:
        rows = ru_monument_rows(rows)
    if region == "it":
        rows = italian_steeples(rows, data.get("steeples") or [], occupied)
    try:
        with open(os.path.join(out_dir, f"{map_name}_info.json"), encoding="utf-8") as f:
            info = json.load(f)
        width, height = info["width_tiles"], info["height_tiles"]
    except (OSError, ValueError, KeyError):
        width = height = None

    by_cell: dict[tuple[int, int], list] = {}
    for x, y, z, layer, tile in rows:
        # Only what lies on the map. A railing along the far edge of a bridge
        # at the map's bottom row stood on the tile below it - in a cell the
        # map does not have, and WorldEd refused the whole project: "error
        # reading world, invalid cell coordinates".
        if x < 0 or y < 0 or z < 0:
            continue
        if width is not None and (x >= width or y >= height):
            continue
        by_cell.setdefault((x // CELL, y // CELL), []).append((x, y, z, layer, tile))

    placements = []
    for (cx, cy), tiles in sorted(by_cell.items()):
        x0 = min(t[0] for t in tiles)
        y0 = min(t[1] for t in tiles)
        w = max(t[0] for t in tiles) - x0 + 1
        h = max(t[1] for t in tiles) - y0 + 1
        fname = f"{map_name}_structures_{cx}_{cy}.tbx"
        with open(os.path.join(bdir, fname), "w", encoding="utf-8") as f:
            f.write(render_tiles_tbx(w, h, [(x - x0, y - y0, z, layer, tile)
                                            for x, y, z, layer, tile in tiles]))
        placements.append(Placement(f"buildings/{fname}", x0, y0, w, h))
    return placements, {"bridges": data.get("bridges", 0),
                        "monuments": data.get("monuments", 0), "tiles": len(rows)}


def pack_loose(bdir: str, map_name: str, tag: str, tiles: list,
               on_top: bool = False) -> list:
    """Loose (x, y, level, layer, tile) squares written as one .tbx per cell.

    A lot spanning cells is refused by WorldEd, so they are grouped by the
    cell they fall in and each group placed at its own corner.
    """
    from .world import Placement

    by_cell: dict[tuple[int, int], list] = {}
    for t in tiles:
        by_cell.setdefault((t[0] // CELL, t[1] // CELL), []).append(t)
    placements = []
    for (cx, cy), group in sorted(by_cell.items()):
        gx0 = min(t[0] for t in group)
        gy0 = min(t[1] for t in group)
        gw = max(t[0] for t in group) - gx0 + 1
        gh = max(t[1] for t in group) - gy0 + 1
        fname = f"{map_name}_{tag}_{cx}_{cy}.tbx"
        with open(os.path.join(bdir, fname), "w", encoding="utf-8") as f:
            f.write(render_tiles_tbx(gw, gh, [(x - gx0, y - gy0, z, layer, tile)
                                              for x, y, z, layer, tile in group]))
        placements.append(Placement(f"buildings/{fname}", gx0, gy0, gw, gh,
                                    on_top=on_top))
    return placements


def pack_roofed_structures(bdir: str, map_name: str, tag: str,
                           items: list) -> list:
    """Write individual roofed open structures (carports, covered porches) as
    .tbx buildings placed on top of the terrain.

    Each item is ``(gx0, gy0, width, height, tiles, roof_type, roof_depth)``
    where ``tiles`` are ``(lx, ly, z, layer, tile_name)`` local to the box.
    """
    from .world import Placement

    placements = []
    for i, (gx0, gy0, gw, gh, tiles, roof_type, roof_depth) in enumerate(items):
        fname = f"{map_name}_{tag}_{i}.tbx"
        with open(os.path.join(bdir, fname), "w", encoding="utf-8") as f:
            f.write(render_tiles_tbx(gw, gh, tiles, roof_type=roof_type,
                                     roof_depth=roof_depth))
        placements.append(Placement(f"buildings/{fname}", gx0, gy0, gw, gh,
                                    on_top=True))
    return placements


def render_tiles_tbx(width: int, height: int, tiles: list,
                     roof_type: str | None = None,
                     roof_depth: str = "Zero") -> str:
    """A building with no rooms whose floors hold only user-drawn tiles,
    optionally topped with a roof object (e.g. Peak30Quad for carports/porches)."""
    from .tbx import _roomless_tbx_header

    names = sorted({t[4] for t in tiles})
    number = {n: i + 1 for i, n in enumerate(names)}
    levels = max((t[2] for t in tiles), default=0) + 1
    if roof_type:
        levels = max(levels, 2)
    grids: dict[int, dict[str, dict]] = {}
    for x, y, z, layer, tile in tiles:
        grids.setdefault(z, {}).setdefault(layer, {})[(x, y)] = number[tile]

    extra_entries = []
    roof_cap_idx = C.ROOF_CAP
    roof_slope_idx = C.ROOF_SLOPE
    roof_top_idx = C.ROOF_TOP
    if roof_type:
        # C.ROOF_SLOPE is the 45-degree default; Peak30Quad needs 30-degree
        # Slope30* / Peak30Quad* tiles from HOUSE_STYLES[0]["roof"].
        kit = C.HOUSE_STYLES[0]["roof"]
        base_idx = len(C.TILE_ENTRIES)
        extra_entries = [kit["caps"], kit["slopes"], kit["tops"]]
        roof_cap_idx = base_idx + 1
        roof_slope_idx = base_idx + 2
        roof_top_idx = base_idx + 3

    out = _roomless_tbx_header(width, height, extra_entries,
                              (roof_cap_idx, roof_slope_idx, roof_top_idx))
    out.append(" <user_tiles>")
    out.extend(f"  <tile tile={quoteattr(n)}/>" for n in names)
    out.append(" </user_tiles>")
    out.append(" <used_tiles>" + " ".join(str(i) for i in range(1, len(C.TILE_ENTRIES) + 1))
               + "</used_tiles>")
    out.append(" <used_furniture></used_furniture>")

    rooms = "\n" + "\n".join(",".join("0" for _ in range(width)) + ("," if y < height - 1 else "")
                             for y in range(height)) + "\n"
    # BuildingFloor's tile layers include one extra row and column for edges.
    columns, rows = width + 1, height + 1
    blank_row = ["0"] * columns
    blank_text = ",".join(blank_row)
    for z in range(levels):
        out.append(" <floor>")
        roof_z = 0 if roof_type == "FlatTop" else 1
        if z == roof_z and roof_type:
            out.append(
                f'  <object type="roof" width="{width}" height="{height}" '
                f'RoofType={quoteattr(roof_type)} Depth={quoteattr(roof_depth)} '
                f'cappedW="false" cappedN="false" cappedE="false" cappedS="false" '
                f'CapTiles="{roof_cap_idx}" SlopeTiles="{roof_slope_idx}" '
                f'TopTiles="{roof_top_idx}" x="0" y="0"/>'
            )
        out.append("  <rooms>" + rooms + "</rooms>")
        for layer, cells in sorted(grids.get(z, {}).items()):
            text = ["\n"]
            if len(cells) * 4 <= columns * rows:
                # Bridges and props often leave most of the layer empty.
                painted = {}
                for (x, y), tile_index in cells.items():
                    if not (0 <= x < columns and 0 <= y < rows):
                        continue
                    col, row = int(x), int(y)
                    if (col, row) != (x, y):
                        continue
                    values = painted.get(row)
                    if values is None:
                        values = painted[row] = blank_row.copy()
                    values[col] = str(tile_index)
                for y in range(rows):
                    row_text = ",".join(painted[y]) if y in painted else blank_text
                    text.append(row_text + (",\n" if y < height else "\n"))
            else:
                for y in range(rows):
                    row = [str(cells.get((x, y), 0)) for x in range(columns)]
                    text.append(",".join(row) + (",\n" if y < height else "\n"))
            out.append(f'  <tiles layer={quoteattr(layer)}>' + escape("".join(text)) + "</tiles>")
        out.append(" </floor>")
    out.append("</building>")
    return "\n".join(out) + "\n"
