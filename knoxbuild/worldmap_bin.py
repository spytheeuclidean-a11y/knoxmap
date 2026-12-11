"""worldmap.xml.bin: the paper map in the form Build 42 actually reads.

The in-game map (M) showed street names and nothing else - no roads, no
buildings, no water. worldmap.xml was being read, but Build 42 no longer
loads that format properly: its XML reader stores each outline's length in
coordinates rather than points, reads twice as far as it wrote, and every
outline fails with an IndexOutOfBoundsException (console.txt: "Error while
parsing xml element: geometry"). The game's own maps, and every working
Build 42 map mod, ship the binary file beside the XML, and when it is there
the game reads that instead. It also uses the new 256-tile cells, where the
XML is in the old 300-tile ones.

The layout, from the game's WorldMapBinary reader and checked against
Muldraugh's own file (every byte of it parses):

    "IGMB"  int version = 2  int cell size = 256
    int width, int height                  cells, counted from cell 0, 0
    int n, n x (short length, UTF-8 bytes) the string table
    width x height cells, row by row:
        int -1                             no data in this cell, or
        int x, int y, int features, then per feature:
            short type (a string index: "Polygon")
            byte rings, per ring: short points, points x (short x, short y)
            byte properties, per property: short key, short value (indices)

Points are in tiles from the cell's corner. Everything is little-endian.

The binary is converted from worldmap.xml, so a map built before this gets
its paper map back when it is installed again.
"""
from __future__ import annotations

import os
import struct
import xml.etree.ElementTree as ET

from shapely.geometry import Polygon, box
from shapely.validation import make_valid

XML_CELL = 300
BIN_CELL = 256


def _features(xml_path: str):
    """(rings in world tiles, [(key, value)]) for every feature in the XML."""
    root = ET.parse(xml_path).getroot()
    for cell in root.iter("cell"):
        ox = int(cell.get("x")) * XML_CELL
        oy = int(cell.get("y")) * XML_CELL
        for feature in cell.iter("feature"):
            geometry = feature.find("geometry")
            if geometry is None or geometry.get("type", "Polygon") != "Polygon":
                continue
            rings = []
            for coords in geometry.iter("coordinates"):
                ring = [(ox + int(float(p.get("x"))), oy + int(float(p.get("y"))))
                        for p in coords.iter("point")]
                if len(ring) >= 3:
                    rings.append(ring)
            if not rings:
                continue
            props = [(p.get("name"), p.get("value"))
                     for p in feature.iter("property") if p.get("name")]
            yield rings, props


# A polygon smaller than this draws as nothing and is not worth the risk.
MIN_AREA = 1.0


def _polygons(shape):
    """Every polygon in whatever a clip or a repair handed back. make_valid
    can answer with a collection holding loose lines beside the shapes."""
    if shape.geom_type == "Polygon":
        if not shape.is_empty:
            yield shape
    elif hasattr(shape, "geoms"):
        for part in shape.geoms:
            yield from _polygons(part)


def _ring(points) -> list | None:
    """One ring at whole tiles, or None if rounding has collapsed it."""
    out = []
    for x, y in points:
        point = (round(x), round(y))
        if not out or point != out[-1]:
            out.append(point)
    while len(out) > 1 and out[0] == out[-1]:
        out.pop()
    return out if len(set(out)) >= 3 else None


def _clean(rings) -> list[list]:
    """Rings rounded to whole tiles, checked again after the rounding.

    Rounding is what breaks them: corners land on the same tile and the shape
    collapses, or edges cross. The game cannot triangulate either, and throws
    in WorldMapRenderer.fillPolygon when the map is zoomed out.
    """
    tidy = [r for r in (_ring(ring) for ring in rings) if r]
    if not tidy:
        return []
    try:
        shape = Polygon(tidy[0], tidy[1:])
        if not shape.is_valid:
            # make_valid over buffer(0): buffer keeps only the lobes that wind
            # the right way, so half of a crossed outline would disappear.
            shape = make_valid(shape)
    except Exception:  # noqa: BLE001 - a broken outline is left off, not fatal
        return []
    out = []
    for part in _polygons(shape):
        if part.area < MIN_AREA:
            continue
        piece = [r for r in (_ring(ring.coords)
                             for ring in [part.exterior, *part.interiors]) if r]
        if not piece:
            continue
        # A repair can put a corner on a half tile, so the rounding above may
        # have broken it again. Whatever is left is what gets written.
        try:
            final = Polygon(piece[0], piece[1:])
        except Exception:  # noqa: BLE001
            continue
        if final.is_valid and not final.is_empty and final.area >= MIN_AREA:
            out.append(piece)
    return out


def _pieces(rings, cell_x, cell_y):
    """The part of a polygon inside one 256-tile cell, as ring lists."""
    x0, y0 = cell_x * BIN_CELL, cell_y * BIN_CELL
    try:
        shape = Polygon(rings[0], rings[1:])
        if not shape.is_valid:
            shape = make_valid(shape)
        clipped = shape.intersection(box(x0, y0, x0 + BIN_CELL, y0 + BIN_CELL))
    except Exception:  # noqa: BLE001 - a broken outline is left off, not fatal
        return []
    out = []
    for part in _polygons(clipped):
        out.extend(_clean([[(x - x0, y - y0) for x, y in ring.coords]
                           for ring in [part.exterior, *part.interiors]]))
    return out


# The game keeps all of a cell's points in one buffer and remembers where each
# outline starts in it as a 16-bit number: past 32767 values - 16383 points -
# the start wraps negative and every outline after it fails to load. Knox
# County's densest cell has about 1600. A packed city centre can have more.
CELL_POINT_BUDGET = 4500
# The triangles are kept the same way: every outline's triangles go into one
# buffer per cell whose start the game also keeps as a 16-bit number
# (WorldMapGeometry.triangulate), so past 32767 indices the start wraps
# negative and WorldMapRenderer.fillPolygon throws IndexOutOfBoundsException.
# A polygon of n points is ~3n indices and can be kept/triangulated up to 6
# times across zoom levels (both highways and dense building/area layers in
# WorldMap / Spawn Selector), so all polygons count 6x against the budget.
# 24000 still crashed the paper map in Build 42 (Cambourne, cells at the cap);
# 12000 and 18000 were tested in-game and open fine; the 6x copies are a guess,
# so the real limit is unknown. Don't raise it without a new test.
CELL_INDEX_BUDGET = 18000
POLYGON_COPIES = 6
HIGHWAY_COPIES = POLYGON_COPIES
# What goes first when a cell is over it: the small things.
KEEP_ORDER = ("water", "highway", "railway", "building", "natural")
KEEP_WHOLE = {"water", "highway", "railway"}


def _points(piece) -> int:
    return sum(len(ring) for ring in piece)


def _indices(piece, props) -> int:
    """Triangle indices the game will keep for this outline (see CELL_INDEX_BUDGET)."""
    return 3 * _points(piece) * POLYGON_COPIES


def _fits(features: list) -> bool:
    return (sum(_points(p) for p, _ in features) <= CELL_POINT_BUDGET
            and sum(_indices(p, props) for p, props in features) <= CELL_INDEX_BUDGET)


def _simplified(features: list, tolerance: float) -> list:
    simpler = []
    for piece, props in features:
        try:
            shape = Polygon(piece[0], piece[1:]).simplify(tolerance, preserve_topology=True)
        except Exception:  # noqa: BLE001
            simpler.append((piece, props))
            continue
        if shape.is_empty or shape.geom_type != "Polygon" or len(shape.exterior.coords) < 4:
            continue
        for cleaned in _clean([r.coords for r in [shape.exterior, *shape.interiors]]):
            simpler.append((cleaned, props))
    return simpler


def _within_budget(features: list) -> list:
    """A cell's features, simplified and then thinned until they fit.

    Roads, rails and water are left whole while buildings and areas can give
    way: a thin road simplified at 3 tiles draws as wedges and spikes.
    """
    if _fits(features):
        return features
    lines = [f for f in features if any(k in KEEP_WHOLE for k, _ in f[1])]
    if _fits(lines):
        rest = [f for f in features if not any(k in KEEP_WHOLE for k, _ in f[1])]
        for tolerance in (0.75, 1.5, 3.0):
            rest = _simplified(rest, tolerance)
            if _fits(lines + rest):
                return lines + rest
        features = lines + rest
    else:
        for tolerance in (0.75, 1.5, 3.0):
            features = _simplified(features, tolerance)
            if _fits(features):
                return features

    def rank(item):
        piece, props = item
        keys = [k for k, _ in props]
        kind = min((KEEP_ORDER.index(k) for k in keys if k in KEEP_ORDER), default=len(KEEP_ORDER))
        xs = [x for x, _ in piece[0]]
        ys = [y for _, y in piece[0]]
        return (kind, -(max(xs) - min(xs)) * (max(ys) - min(ys)))

    kept, total, tris = [], 0, 0
    for item in sorted(features, key=rank):
        n, t = _points(item[0]), _indices(*item)
        if total + n <= CELL_POINT_BUDGET and tris + t <= CELL_INDEX_BUDGET:
            kept.append(item)
            total += n
            tris += t
    return kept


def write_bin(xml_path: str, bin_path: str) -> int:
    """Convert worldmap.xml to worldmap.xml.bin. Returns features written."""
    cells: dict[tuple[int, int], list] = {}
    for rings, props in _features(xml_path):
        xs = [x for x, _ in rings[0]]
        ys = [y for _, y in rings[0]]
        cx0, cx1 = min(xs) // BIN_CELL, max(xs) // BIN_CELL
        cy0, cy1 = min(ys) // BIN_CELL, max(ys) // BIN_CELL
        if cx0 == cx1 and cy0 == cy1:
            if cx0 < 0 or cy0 < 0:
                continue
            local = [[(x - cx0 * BIN_CELL, y - cy0 * BIN_CELL) for x, y in r] for r in rings]
            for piece in _clean(local):
                cells.setdefault((cx0, cy0), []).append((piece, props))
            continue
        for cy in range(max(0, cy0), cy1 + 1):
            for cx in range(max(0, cx0), cx1 + 1):
                for piece in _pieces(rings, cx, cy):
                    cells.setdefault((cx, cy), []).append((piece, props))

    for key in list(cells):
        cells[key] = _within_budget(cells[key])

    strings: dict[str, int] = {}

    def index(text: str) -> int:
        if text not in strings:
            strings[text] = len(strings)
        return strings[text]

    index("Polygon")
    body = bytearray()
    width = max((x for x, _ in cells), default=-1) + 1
    height = max((y for _, y in cells), default=-1) + 1
    count = 0
    for y in range(height):
        for x in range(width):
            features = cells.get((x, y))
            if not features:
                body += struct.pack("<i", -1)
                continue
            features = features[:0x7FFFFFFF]
            body += struct.pack("<iii", x, y, len(features))
            for piece, props in features:
                body += struct.pack("<hB", index("Polygon"), min(len(piece), 255))
                for ring in piece[:255]:
                    ring = ring[:32767]
                    body += struct.pack("<h", len(ring))
                    for px, py in ring:
                        body += struct.pack("<hh", max(-32768, min(32767, px)),
                                            max(-32768, min(32767, py)))
                props = props[:255]
                body += struct.pack("<B", len(props))
                for key, value in props:
                    body += struct.pack("<hh", index(key), index(value or ""))
                count += 1

    head = bytearray(b"IGMB")
    head += struct.pack("<iiii", 2, BIN_CELL, width, height)
    head += struct.pack("<i", len(strings))
    for text in sorted(strings, key=strings.get):
        raw = text.encode("utf-8")
        head += struct.pack("<h", len(raw)) + raw
    # Whole or not at all: a half-written .bin is what the game would read.
    with open(bin_path + ".tmp", "wb") as f:
        f.write(head + body)
    os.replace(bin_path + ".tmp", bin_path)
    return count


def read_bin(bin_path: str) -> dict:
    """The file read back the way the game reads it, for the self-test:
    {(cell x, cell y): [(rings, {key: value})]}."""
    with open(bin_path, "rb") as f:
        data = f.read()
    pos = 0

    def take(fmt):
        nonlocal pos
        values = struct.unpack_from(fmt, data, pos)
        pos += struct.calcsize(fmt)
        return values if len(values) > 1 else values[0]

    if data[:4] != b"IGMB":
        raise ValueError("invalid format (magic doesn't match)")
    pos = 4
    version, cell, width, height = take("<iiii")
    if version != 2 or cell != 256:
        raise ValueError(f"version {version}, cell size {cell}")
    strings = []
    for _ in range(take("<i")):
        n = take("<h")
        strings.append(data[pos:pos + n].decode("utf-8"))
        pos += n
    out = {}
    for _ in range(width * height):
        x = take("<i")
        if x == -1:
            continue
        y, n = take("<ii")
        feats = []
        for _ in range(n):
            kind = strings[take("<h")]
            rings = []
            for _ in range(take("<B")):
                rings.append([take("<hh") for _ in range(take("<h"))])
            props = {strings[take("<h")]: strings[take("<h")] for _ in range(take("<B"))}
            feats.append((kind, rings, props))
        out[(x, y)] = feats
    if pos != len(data):
        raise ValueError(f"{len(data) - pos} bytes left over")
    return out
