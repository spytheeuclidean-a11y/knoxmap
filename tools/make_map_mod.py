"""Package a compiled map into a Project Zomboid map mod.

Run this AFTER WorldEd's Generate Lots. It collects the compiled cell data and
the Lua files WorldEd wrote, and lays them out the way Build 42 map mods do:

    <mods>/<id>/
        mod.info
        common/media/maps/<Map Name>/
            *.lotheader  *.lotpack  chunkdata_*.bin
            map.info
            spawnpoints.lua  objects.lua

Layout and map.info fields follow an installed B42 workshop map (New Hartburg).

    python tools/make_map_mod.py output/mytown --name "My Town, KY" --id mytown
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys

LOT_PATTERNS = (".lotheader", ".lotpack")
EXTRA_FILES = ("spawnpoints.lua", "objects.lua", "roomtones.lua",
               "worldmap.xml", "streets.xml", "worldmap-annotations.lua")


def default_mods_dir() -> str:
    # knoxpaths knows about a Zomboid folder moved elsewhere (ZOMBOID_DIR or
    # the setup config); ~/Zomboid otherwise.
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import knoxpaths
    return str(knoxpaths.zomboid_user_dir() / "mods")


def knoxpaths_module():
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    import knoxpaths
    return knoxpaths


def worlds_already_made() -> list[str]:
    """Saves that exist on this PC, newest first.

    A world is written to disk cell by cell as players walk into it, built
    from whatever map was loaded at the time, so a map added or changed
    afterwards leaves old cells beside new ones that do not match. There is
    no repair; the answer is a new world. Worth saying at the moment the map
    is installed, while there is still a choice about which save to start.
    """
    try:
        root = knoxpaths_module().zomboid_user_dir() / "Saves"
        if not root.is_dir():
            return []
        found = [(save.stat().st_mtime, f"{mode.name}/{save.name}")
                 for mode in root.iterdir() if mode.is_dir()
                 for save in mode.iterdir() if save.is_dir()]
    except OSError:
        return []
    return [name for _when, name in sorted(found, reverse=True)]


def collect(project_dir: str, lots_dir: str) -> tuple[list[str], list[str]]:
    """Compiled cell files, and the loose Lua/XML files WorldEd wrote."""
    cells = []
    if os.path.isdir(lots_dir):
        for f in sorted(os.listdir(lots_dir)):
            if f.endswith(LOT_PATTERNS) or f.startswith("chunkdata"):
                cells.append(os.path.join(lots_dir, f))
    extras = []
    for folder in (lots_dir, project_dir):
        if not os.path.isdir(folder):
            continue
        for name in EXTRA_FILES:
            p = os.path.join(folder, name)
            if os.path.exists(p) and not any(
                    os.path.basename(e) == name for e in extras):
                extras.append(p)
    return cells, extras


def _world_origin_tiles(project_dir: str) -> tuple[int, int]:
    """The map's world origin in tiles, read back from the .pzw it came from."""
    import re

    for entry in os.listdir(project_dir):
        if not entry.endswith(".pzw"):
            continue
        with open(os.path.join(project_dir, entry),
                  encoding="utf-8", errors="replace") as f:
            text = f.read()
        m = re.search(r'<worldOrigin origin="(-?\d+),(-?\d+)"', text)
        if m:
            return int(m.group(1)) * 300, int(m.group(2)) * 300
    return 0, 0


def _spawn_tiles(project_dir: str, limit: int) -> list[tuple[int, int]]:
    """Map tiles to start on: inside homes, as far apart as the town allows.

    These used to be the middle of each building's bounding box, taken from
    every n-th row of the placements file. For an L-shaped or turned building
    that middle is often outside it - a start in the yard or inside a wall -
    and the rows are in file order, so the picks could bunch up in one street
    or land in a church. Now they come from the real footprints: homes first,
    each pick the building furthest from those already chosen, and within it
    a tile with floor on every side, away from the walls the furniture lines.
    """
    import numpy as np

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from knoxbuild.population import load_footprints

    saved = [os.path.join(project_dir, e) for e in os.listdir(project_dir)
             if e.endswith("_footprints.npz")]
    if not saved:
        return []
    buildings = load_footprints(saved[0])
    homes = [b for b in buildings if b[4] in ("house", "apartment")]
    pool = homes or [b for b in buildings if b[4] != "shed"] or buildings
    if not pool:
        return []

    def inner_tile(x0, y0, mask):
        # Tiles whose eight neighbours are all floor, nearest the middle.
        m = mask.astype(bool)
        core = m.copy()
        core[1:, :] &= m[:-1, :]
        core[:-1, :] &= m[1:, :]
        core[:, 1:] &= m[:, :-1]
        core[:, :-1] &= m[:, 1:]
        core[1:, 1:] &= m[:-1, :-1]
        core[:-1, :-1] &= m[1:, 1:]
        core[1:, :-1] &= m[:-1, 1:]
        core[:-1, 1:] &= m[1:, :-1]
        ys, xs = np.nonzero(core if core.any() else m)
        if len(xs) == 0:
            return None
        cy, cx = ys.mean(), xs.mean()
        i = int(np.argmin((xs - cx) ** 2 + (ys - cy) ** 2))
        return x0 + int(xs[i]), y0 + int(ys[i])

    spots = [s for s in (inner_tile(x0, y0, m) for x0, y0, m, _l, _k in pool) if s]
    if not spots:
        return []
    arr = np.array(spots, dtype=float)
    centre = arr.mean(axis=0)
    chosen = [int(np.argmin(((arr - centre) ** 2).sum(axis=1)))]
    nearest = ((arr - arr[chosen[0]]) ** 2).sum(axis=1)
    while len(chosen) < min(limit, len(spots)):
        nxt = int(np.argmax(nearest))
        if nearest[nxt] == 0:
            break
        chosen.append(nxt)
        nearest = np.minimum(nearest, ((arr - arr[nxt]) ** 2).sum(axis=1))
    return [spots[i] for i in chosen]


# The new-game spawn picker draws a map with no image of its own from its
# paper-map data, and to do that it sizes the "visited" overlay from a world
# that has not been loaded yet: IsoMetaGrid still holds its 10,000,000 and
# -10,000,000 placeholders, the size comes to -127246320, and the picker
# throws NegativeArraySizeException and draws nothing (WorldMapVisited,
# MapSpawnSelect.lua). Knox County avoids it by shipping a picture,
# spawnSelectImagePyramid.zip, which the picker shows instead. So do these:
# the map's own top-down preview, cut the same way - 256-pixel tiles named
# tile<column>x<row>.png, each level half the one before, down to three
# tiles a side. The picker only needs an overview, so it is drawn at most
# this many pixels across rather than Knox County's 158 MB.
SPAWN_PICTURE_MAX_PX = 4096
PYRAMID_TILE = 256


def write_spawn_pyramid(project_dir: str, map_dir: str) -> bool:
    """spawnSelectImagePyramid.zip from the map's preview. False without one."""
    import io
    import zipfile

    from PIL import Image
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from tools.terrain_source import project_origin

    name = os.path.basename(os.path.normpath(project_dir))
    preview = os.path.join(project_dir, f"{name}_preview.png")
    if not os.path.exists(preview):
        return False
    Image.MAX_IMAGE_PIXELS = None          # a town's preview is a pixel a tile
    with Image.open(preview) as src:
        w, h = src.size                    # tiles: the preview is one pixel to a tile
        scale = min(1.0, SPAWN_PICTURE_MAX_PX / max(w, h))
        image = src.convert("RGBA").resize(
            (max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    ox, oy = project_origin(project_dir)
    with zipfile.ZipFile(os.path.join(map_dir, "spawnSelectImagePyramid.zip"), "w",
                         zipfile.ZIP_STORED) as z:
        z.writestr("pyramid.txt", "VERSION=1\n"
                   f"bounds={ox} {oy} {ox + w} {oy + h}\n"
                   f"imageSize={image.width} {image.height}\n"
                   "minFilter=linear\nmagFilter=linear\n")
        level = 0
        while True:
            cols = -(-image.width // PYRAMID_TILE)
            rows = -(-image.height // PYRAMID_TILE)
            z.writestr(f"{level}/", b"")
            for cx in range(cols):
                for cy in range(rows):
                    tile = Image.new("RGBA", (PYRAMID_TILE, PYRAMID_TILE), (0, 0, 0, 0))
                    tile.paste(image.crop((cx * PYRAMID_TILE, cy * PYRAMID_TILE,
                                           min(image.width, (cx + 1) * PYRAMID_TILE),
                                           min(image.height, (cy + 1) * PYRAMID_TILE))))
                    raw = io.BytesIO()
                    tile.save(raw, format="PNG")
                    z.writestr(f"{level}/tile{cx}x{cy}.png", raw.getvalue())
            if cols <= 3 and rows <= 3:
                break
            image = image.resize((max(1, -(-image.width // 2)), max(1, -(-image.height // 2))),
                                 Image.LANCZOS)
            level += 1
    return True


def write_spawnpoints(project_dir: str, map_dir: str, limit: int = 8) -> int:
    """Write spawnpoints.lua, without which the map is not a startable region.

    Build 42's own maps use absolute world tile coordinates and a single
    `unemployed` list:

        function SpawnPoints()
          return {
            unemployed = {
              { posX = 2152, posY = 6089, posZ = 0 },
            }
          }
        end

    (Older community maps use worldX/worldY cell coordinates plus an in-cell
    offset; that form still loads but is not what the shipped maps do.)

    Spawns go inside homes, spread across the town - see _spawn_tiles.
    """
    points = _spawn_tiles(project_dir, limit)

    if not points:
        # No buildings: fall back to the centre of the map.
        info = None
        for entry in os.listdir(project_dir):
            if entry.endswith("_info.json"):
                info = os.path.join(project_dir, entry)
                break
        if info:
            import json as _json
            with open(info, encoding="utf-8") as f:
                meta = _json.load(f)
            points = [(meta["width_tiles"] // 2, meta["height_tiles"] // 2)]
        else:
            points = [(150, 150)]

    # Spawn points are absolute world tiles, so they must carry the same world
    # origin the lots were generated with. Without this they point at wherever
    # the map would have sat at origin 0,0 — on top of vanilla Knox County.
    ox, oy = _world_origin_tiles(project_dir)
    points = [(x + ox, y + oy) for x, y in points]

    body = ",\n".join(f"      {{ posX = {x}, posY = {y}, posZ = 0 }}"
                      for x, y in points)
    lua = ("function SpawnPoints()\n"
           "  return {\n"
           "    unemployed = {\n"
           f"{body}\n"
           "    }\n"
           "  }\n"
           "end\n")
    with open(os.path.join(map_dir, "spawnpoints.lua"), "w",
              encoding="utf-8") as f:
        f.write(lua)
    return len(points)


def write_objects(project_dir: str, map_dir: str) -> dict[str, int]:
    """Write objects.lua, the zones the game reads: ParkingStall is the only
    place a vehicle ever spawns, TownZone marks ground as town.

    The zones are in the WorldEd project, but compiling lots does not export
    them - maps went into the game with no objects.lua at all, and so without
    a single parked car. Written here from the project instead, in the form
    the game's own maps use: absolute world tiles.

        objects = {
          { name = "", type = "ParkingStall", x = 21040, y = 310, z = 0, width = 3, height = 5 },
        }
    """
    import re

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from knoxbuild.world import CELL_SIZE

    ox, oy = _world_origin_tiles(project_dir)
    pzw = next((os.path.join(project_dir, e) for e in sorted(os.listdir(project_dir))
                if e.endswith(".pzw")), None)
    rows, counts = [], {}
    if pzw:
        cx = cy = None
        with open(pzw, encoding="utf-8", errors="replace") as f:
            for line in f:
                cell = re.search(r'<cell x="(-?\d+)" y="(-?\d+)"', line)
                if cell:
                    cx, cy = int(cell.group(1)), int(cell.group(2))
                    continue
                if "<object " not in line or cx is None:
                    continue
                attrs = dict(re.findall(r'(\w+)="([^"]*)"', line))
                try:
                    kind = attrs.get("type") or attrs["group"]
                    x = ox + cx * CELL_SIZE + int(attrs["x"])
                    y = oy + cy * CELL_SIZE + int(attrs["y"])
                    z, w, h = int(attrs.get("level", 0)), int(attrs["width"]), int(attrs["height"])
                except (KeyError, ValueError):
                    continue
                if w <= 0 or h <= 0 or not re.fullmatch(r"\w+", kind, re.ASCII):
                    continue
                # Escaped, not raw: the game's reader stops at a non-ASCII byte (see lua_string).
                name = _lua_string(re.sub(r'[^\w ]', "", attrs.get("name", "")))
                rows.append(f'  {{ name = {name}, type = "{kind}", x = {x}, y = {y}, '
                            f'z = {z}, width = {w}, height = {h} }}')
                counts[kind] = counts.get(kind, 0) + 1
    with open(os.path.join(map_dir, "objects.lua"), "w", encoding="utf-8") as f:
        f.write("objects = {\n" + ",\n".join(rows) + ("\n" if rows else "") + "}\n")
    return counts


SPAWN_SELECTOR_MAX_POIS = 80
# Paper-map label styles that name somewhere a player might want to start.
SPAWN_SELECTOR_STYLES = {"text-building": "landmark", "text-place": "landmark"}


def write_reset_loot(mod_root: str) -> bool:
    """Ship the "Reset loot" right-click menu with the map.

    The game fills a container once and remembers it, so a map installed again
    keeps the loot it rolled the first time and the only cure used to be a new
    save. knoxbuild/lua/resetloot.lua puts it back, building by building. Every
    KnoxMap map carries the same file and the first one loaded claims it.
    """
    source = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "knoxbuild", "lua", "resetloot.lua")
    if not os.path.exists(source):
        return False
    lua_dir = os.path.join(mod_root, "common", "media", "lua", "client", "KnoxMap")
    os.makedirs(lua_dir, exist_ok=True)
    shutil.copy2(source, os.path.join(lua_dir, "KnoxMapResetLoot.lua"))
    return True


def write_gun_cache(project_dir: str, mod_root: str, mod_id: str) -> dict | None:
    """Ship the map's one guaranteed military rifle.

    knoxbuild/guns.py picked the building while the map was built and left
    <name>_guncache.json beside it. Two files go out: the handler, which every
    KnoxMap map carries and the first one loaded claims, and this map's own
    file registering its building's box. Either may load first - both create
    the table if it is not there yet - so no load order has to be arranged.
    """
    import json as _json
    import re as _re

    lua_dir = os.path.join(mod_root, "common", "media", "lua", "server", "KnoxMap")
    safe_id = _re.sub(r"[^A-Za-z0-9_]", "_", mod_id) or "map"
    box_file = os.path.join(lua_dir, f"KnoxMapGunCache_{safe_id}.lua")
    # A rebuild without a cache must not keep the last build's box loading.
    if os.path.exists(box_file):
        os.remove(box_file)

    found = None
    for entry in sorted(os.listdir(project_dir)):
        if entry.endswith("_guncache.json"):
            found = os.path.join(project_dir, entry)
            break
    if not found:
        return None
    try:
        with open(found, encoding="utf-8") as f:
            box = _json.load(f)
    except (OSError, ValueError):
        return None

    handler = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "knoxbuild", "lua", "guncache.lua")
    if not os.path.exists(handler):
        return None
    os.makedirs(lua_dir, exist_ok=True)
    shutil.copy2(handler, os.path.join(lua_dir, "KnoxMapGunCache.lua"))

    entries = box.get("caches") if isinstance(box.get("caches"), list) else [box]
    lines = [
        "-- This map's cache box(es), for KnoxMapGunCache.lua. Generated by KnoxMap.",
        "KnoxMapGunCache = KnoxMapGunCache or { boxes = {} }",
    ]
    for entry in entries:
        key = str(entry.get("cache") or "rifle")
        box_id = mod_id if key == "rifle" else f"{mod_id}_{key}"
        items = ", ".join(_lua_string(i) for i in entry.get("items") or [])
        lines += [
            "-- " + " ".join(f"{key} ({entry.get('kind', '?')}): "
                             f"{entry.get('name') or entry.get('building', '')}".split()),
            "table.insert(KnoxMapGunCache.boxes, {",
            f"    id = {_lua_string(box_id)},",
            f"    kind = {_lua_string(str(entry.get('kind') or ''))},",
            f"    x = {int(entry['x'])}, y = {int(entry['y'])},",
            f"    w = {int(entry['w'])}, h = {int(entry['h'])},",
            f"    items = {{ {items} }},",
            "})",
        ]
    lines.append("")
    with open(box_file, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return box


def _lua_string(value: str) -> str:
    """A Lua string literal. Map names carry apostrophes and backslashes, and
    place names are written in any script - knoxbuild/worldmap.py's lua_string
    is the one that decides how, so a name that reaches the game one way reaches
    it the same way in every file KnoxMap writes."""
    from knoxbuild.worldmap import lua_string

    return lua_string(str(value))


def write_spawn_selector(project_dir: str, mod_root: str, mod_id: str,
                         name: str) -> int:
    """Put this map into Spawn Selector, if the player has that mod.

    Spawn Selector (workshop 3772052709) lets a new character pick a starting
    spot on the world map, but its regions and points of interest are a fixed
    list for Knox County, so a generated town elsewhere in the world could not
    be picked. This adds a Lua file that, only when Spawn Selector is loaded,
    adds the map's area to its random-start regions and its named buildings and
    places - the same ones labelled on the paper map - to its points of
    interest. Without the mod the file does nothing, so it adds no dependency.

    The tables are filled at OnGameBoot, after every mod's Lua has run:
    Spawn Selector assigns its lists outright, so adding to them any earlier
    could be wiped out by load order. Returns how many points were added.
    """
    import json as _json
    import re as _re

    from knoxbuild.worldmap import lua_text

    annotations = os.path.join(project_dir, "worldmap-annotations.lua")
    pois, town = [], name
    if os.path.exists(annotations):
        with open(annotations, encoding="utf-8", errors="replace") as f:
            text = f.read()
        found = _re.findall(r'addUntranslatedText\("((?:[^"\\]|\\.)*)", "([a-z-]+)", '
                            r'(-?[\d.]+), (-?[\d.]+)\)', text)
        for label, style, x, y in found:
            label = lua_text(label)
            if style == "text-town":
                town = label
            elif style in SPAWN_SELECTOR_STYLES and len(pois) < SPAWN_SELECTOR_MAX_POIS:
                pois.append((label, SPAWN_SELECTOR_STYLES[style], float(x), float(y)))

    width = height = 0
    for entry in os.listdir(project_dir):
        if entry.endswith("_info.json"):
            with open(os.path.join(project_dir, entry), encoding="utf-8") as f:
                meta = _json.load(f)
            width, height = meta.get("width_tiles", 0), meta.get("height_tiles", 0)
    if not width or not height:
        return 0
    ox, oy = _world_origin_tiles(project_dir)

    lua_str = _lua_string

    entries = "\n".join(
        f'        {{ type = "custom_poi", group = {lua_str(group)}, name = {lua_str(label)}, '
        f'location = {lua_str(town)}, x = {x:.1f}, y = {y:.1f}, z = 0, placement = "building" }},'
        for label, group, x, y in pois)
    guard = _re.sub(r"\W", "_", mod_id)
    lua = f"""-- Written by KnoxMap for {name}.
-- Adds this map to Spawn Selector (Steam workshop 3772052709) when it is
-- installed. Does nothing otherwise.
local function addToSpawnSelector()
    if not (SpawnSelector and SpawnSelector.RANDOM_REGIONS
            and SpawnSelectorPOIs and SpawnSelectorPOIs.entries) then
        return
    end
    if SpawnSelector.KnoxMapAdded_{guard} then return end
    SpawnSelector.KnoxMapAdded_{guard} = true
    table.insert(SpawnSelector.RANDOM_REGIONS,
        {{ minX = {ox}, minY = {oy}, maxX = {ox + width - 1}, maxY = {oy + height - 1} }})
    local pois = {{
{entries}
    }}
    for _, poi in ipairs(pois) do
        table.insert(SpawnSelectorPOIs.entries, poi)
    end
end

Events.OnGameBoot.Add(addToSpawnSelector)
"""
    folder = os.path.join(mod_root, "common", "media", "lua", "shared", "KnoxMap")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{guard}_SpawnSelector.lua"), "w",
              encoding="utf-8") as f:
        f.write(lua)
    return len(pois)


KNOXMAP_URL = "https://github.com/spytheeuclidean-a11y/knoxmap"


# The Workshop shows the preview square and small, and refuses a big file
# (tools/workshop_check.py). The mod list shows poster.png the same way.
PREVIEW_SIDE = 512


def write_preview(project_dir: str, mod_root: str) -> bool:
    """preview.png and poster.png from the map's own preview: a square of
    PREVIEW_SIDE pixels with the whole map in it, on a dark ground. False
    without a map preview to make them from."""
    from PIL import Image

    name = os.path.basename(os.path.normpath(project_dir))
    source = os.path.join(project_dir, f"{name}_preview.png")
    if not os.path.exists(source):
        return False
    Image.MAX_IMAGE_PIXELS = None          # a town's preview is a pixel a tile
    with Image.open(source) as src:
        image = src.convert("RGB")
    image.thumbnail((PREVIEW_SIDE, PREVIEW_SIDE), Image.LANCZOS)
    square = Image.new("RGB", (PREVIEW_SIDE, PREVIEW_SIDE), (24, 26, 22))
    square.paste(image, ((PREVIEW_SIDE - image.width) // 2, (PREVIEW_SIDE - image.height) // 2))
    square.save(os.path.join(mod_root, "preview.png"), optimize=True)
    # that file: the root, common/ and 42/.
    for where in ("", "common", "42"):
        os.makedirs(os.path.join(mod_root, where), exist_ok=True)
        square.save(os.path.join(mod_root, where, "poster.png"), optimize=True)
    return True


def write_attribution(project_dir: str, mod_root: str, name: str) -> None:
    """ATTRIBUTION.txt at the root of every mod: what the map is made from.

    - OpenStreetMap's ODbL requires crediting OpenStreetMap wherever a
      Produced Work (a map, an image, a game world) made from its data is
      used, and making the source data or the method of deriving it
      available (section 4.6). The method is KnoxMap itself, open source, and
      the area and date below are what it was run on.
    - The Indie Stone's terms ask fan productions to say what they are.
    """
    import datetime
    import json as _json

    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from knoxbuild import credits as _credits

    info = {}
    for entry in os.listdir(project_dir):
        if entry.endswith("_info.json"):
            with open(os.path.join(project_dir, entry), encoding="utf-8") as f:
                info = _json.load(f)
            break
    bbox = info.get("osm_bbox") or [info.get("bbox", {}).get(k) for k in ("south", "west", "north", "east")]
    # A map built with Fill gaps carries buildings from Overture Maps as well.
    # Overture publishes its buildings theme under ODbL too, so the credit is
    # owed on the same terms and goes in the same file. The fetch leaves its
    # answer beside the map, so its being there is what says the data was used.
    overture = any(e.endswith("_overture.json.gz") for e in os.listdir(project_dir))
    from_overture = """
Some buildings come from Overture Maps (https://overturemaps.org), whose
buildings theme is published under ODbL as well, and is itself OpenStreetMap
with machine-detected roofprints layered under it. Credit "Building data (c)
Overture Maps Foundation" alongside OpenStreetMap if you publish this map.
""" if overture else ""
    # Optional data layers (knoxdata/) carry their own attribution, recorded
    # beside the map when generate applied them (docs/DATASETS.md).
    used_layers = []
    for entry in os.listdir(project_dir):
        if entry.endswith("_knoxdata.json"):
            try:
                with open(os.path.join(project_dir, entry), encoding="utf-8") as f:
                    used_layers = _json.load(f).get("used") or []
            except (OSError, ValueError):
                used_layers = []
            break
    layer_lines = _credits.dataset_lines(used_layers)
    from_layers = ("\nOPTIONAL DATA\n"
                   + "\n".join(f"  - {line}" for line in layer_lines) + "\n"
                   if layer_lines else "")
    text = f"""{name}
{"=" * len(name)}

A Project Zomboid map generated with KnoxMap ({KNOXMAP_URL}).

{_credits.plain()}

MAP DATA
Map data (c) OpenStreetMap contributors, available under the Open Database
License (ODbL): https://www.openstreetmap.org/copyright

This map is a Produced Work made from OpenStreetMap data. It was derived from
the OpenStreetMap data inside this area (south, west, north, east):
    {bbox}
downloaded on or before {datetime.date.today().isoformat()}, using the open-source
method in KnoxMap at the address above. If you publish this map, keep this
file with it and credit "Map data (c) OpenStreetMap contributors".
{from_overture}{from_layers}
Buildings' interiors, residents and zombies are invented by the generator and
do not describe the real places or anyone connected with them. Not for
navigation or any real-world use.

PROJECT ZOMBOID
Thanks to The Indie Stone for creating Project Zomboid (https://projectzomboid.com/),
which made this possible. This is an unofficial fan production for
non-commercial purposes made under the Indie Stone Terms
(https://projectzomboid.com/blog/support/terms-conditions/).
KnoxMap is not made, endorsed or supported by The Indie Stone.
"""
    with open(os.path.join(mod_root, "ATTRIBUTION.txt"), "w", encoding="utf-8") as f:
        f.write(text)


# A map of this many compiled cells or more needs more memory than Project
# Zomboid gives itself by default. One player watched a big map "seize and
# start to visually glitch out" before the game fell over, and found the
# game's own maximum had been left at 3 GB; nothing had told them to look.
BIG_MAP_CELLS = 40

# Every save, the game writes each room's and each building's state - seen,
# explored, alarmed, lights on - into map_meta.bin through one 10 MB buffer
# that never grows (SliceY.SliceBuffer, IsoMetaGrid.savePart): 8 bytes a
# cell, 10 a room, 23 a building. Hamburg's 1.6 million rooms came to 21 MB,
# and every save and hot-save threw BufferOverflowException and wrote
# nothing. Knox County itself is 1.2 MB, which a map that is not standalone
# shares the buffer with. The budget leaves room for what else goes in.
SAVE_BUFFER = 10_485_760
META_BUDGET = 9_000_000
META_CELL, META_ROOM, META_BUILDING = 8, 10, 23
KNOX_COUNTY_META = 1_160_348
# Build 42's world grid spans at least -250..250 on each axis; savePart writes
# two integers even for a cell without a lot header. Count populated cells again
# below for a conservative reserve, including Knox County's existing cells.
META_EMPTY_GRID_RESERVE = 501 * 501 * META_CELL


def save_bytes(cells: list[str]) -> int:
    """What this map's cells put in the game's map_meta.bin buffer."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from tools.building_stats import read_header
    total = 0
    for path in cells:
        if not path.endswith(".lotheader"):
            continue
        try:
            _names, _lo, _hi, rooms, buildings = read_header(path)
        except Exception:  # noqa: BLE001 - an unreadable header counts as nothing
            continue
        total += META_CELL + META_ROOM * len(rooms) + META_BUILDING * len(buildings)
    return total


def _has_airport(project_dir: str) -> bool:
    """Whether this map contains an airport (airfield/apron areas or hangar/terminal buildings)."""
    import csv as _csv
    import glob as _glob
    import json as _json

    for path in _glob.glob(os.path.join(project_dir, "*_areas.geojson")):
        try:
            with open(path, encoding="utf-8") as fh:
                data = _json.load(fh)
            for feat in data.get("features") or ():
                if (feat.get("properties") or {}).get("category") in ("airfield", "apron"):
                    return True
        except (OSError, ValueError):
            continue
    for path in _glob.glob(os.path.join(project_dir, "*_placements.csv")):
        try:
            with open(path, newline="", encoding="utf-8") as fh:
                for row in _csv.DictReader(fh):
                    if row.get("kind") in ("hangar", "terminal"):
                        return True
        except OSError:
            continue
    return False


# Build 42 does not list a mod whose folder has neither 42/ nor common/, and the
# Workshop copy of Project Russia Tiles has neither; Setup makes a link-only copy.
RUSSIA_SHIM_NOTE = (
    "Project Russia Tiles: if the game does not list it although you are",
    "subscribed, run KnoxMap Setup again - it makes a small link-only copy so",
    "Build 42 lists the mod. The mod's Workshop copy has no 42/ or common/",
    "folder; please tell the mod's author.",
)


def write_server_setup(mod_root: str, mod_id: str, name: str,
                       map_folder: str, needs_erika: bool = False,
                       standalone: bool = False,
                       needs_airport: bool = False,
                       needs_melos: bool = False,
                       needs_russia: bool = False,
                       fence_mods: tuple[str, ...] = ()) -> str:
    """The files and lines a dedicated server needs, ready to copy.

    A map mod is enough for a player on their own; a server needs three more
    things, and none of them is guessable from the mod folder: the mod id in
    Mods=, the map folder in Map= ahead of the vanilla one, and a spawn
    region file naming the map's own spawnpoints.lua. Writing them out with
    this map's real names is the difference between five minutes and an
    evening on a wiki.
    """
    tile_mods = (([knoxpaths_module().ERIKAS_TILES_MOD_ID] if needs_erika else [])
                 + ([knoxpaths_module().MELOS_TILES_MOD_ID] if needs_melos else [])
                 + ([knoxpaths_module().PROJECT_RUSSIA_MOD_ID] if needs_russia else []))
    tile_workshop = (([knoxpaths_module().ERIKAS_TILES_WORKSHOP_ID] if needs_erika else [])
                     + ([knoxpaths_module().MELOS_TILES_WORKSHOP_ID] if needs_melos else [])
                     + ([knoxpaths_module().PROJECT_RUSSIA_WORKSHOP_ID] if needs_russia else []))
    airport_mods = [m for m, _w in knoxpaths_module().AIRPORT_REQUIRED_MODS] if needs_airport else []
    mods_line = ";".join(dict.fromkeys([*tile_mods, *airport_mods, *fence_mods, mod_id]))
    server = os.path.join(mod_root, "server")
    os.makedirs(server, exist_ok=True)
    regions = f"{map_folder}_spawnregions.lua"
    with open(os.path.join(server, regions), "w", encoding="utf-8") as f:
        f.write("-- Copy this into Zomboid/Server/ and rename the file to\n"
                "-- <your server name>_spawnregions.lua - the name has to match\n"
                "-- the server, not the map.\n"
                "function SpawnRegions()\n"
                "    return {\n"
                f'        {{ name = {_lua_string(name)}, '
                f'file = "media/maps/{map_folder}/spawnpoints.lua" }},\n'
                + ("" if standalone else
                   '        { name = "Muldraugh, KY", '
                   'file = "media/maps/Muldraugh, KY/spawnpoints.lua" },\n')
                + "    }\n"
                "end\n")
    heading = f"{name} on a dedicated server"
    lines = [
        heading,
        "=" * len(heading),
        "",
        "Do this BEFORE anyone joins. A Project Zomboid world is written to",
        "disk cell by cell as players walk into it, and those cells are built",
        "from whatever map was loaded at the time. Add or change a map on a",
        "world that already exists and the old cells stay as they were, next",
        "to new ones that do not match them. There is no repair for that -",
        "the answer is always a new world.",
        "",
        "1. Copy the folder holding this file into the server's mods folder,",
        "   the same place a player's mods go.",
        "",
        "   AND give the same folder to every player, to put in their own",
        "   Zomboid/mods. This map is not on the Steam Workshop, so nothing",
        "   downloads it for them. A player without it is refused at the door",
        "   or falls through the world where the map should be.",
        "",
        "2. In your server's .ini (Zomboid/Server/<name>.ini), set:",
        "",
        f"      Mods={mods_line}",
        (f"      Map={map_folder}" if standalone
         else f"      Map={map_folder};Muldraugh, KY"),
        "",
    ] + ([
        "   This map is standalone: it is the whole world, and Muldraugh, KY",
        "   is not loaded, so do not add it. If the game will not load the map",
        "   without it, install the map again without Standalone and use",
        f"   Map={map_folder};Muldraugh, KY instead.",
    ] if standalone else [
        "   Keep Muldraugh, KY at the end: the game reads the vanilla lot",
        "   definitions from it, and this map inherits them.",
    ]) + [
        "   If either line already has entries, add to them with a semicolon",
        "   between - do not replace what is there.",
        "   Spell both exactly as above. Most servers run Linux, where the",
        "   map folder name is case sensitive and a wrong capital is simply",
        "   a map that is not there.",
        "",] + ([
        "   This map uses custom tile packs, so the server and every player",
        "   need those mods as well:",
        "",
        f"      Mods={mods_line}",
        "      WorkshopItems=" + ";".join(tile_workshop),
        "",
        "   Without them the map loads with its tiles missing - walls and shop",
        "   fronts you can see straight through.",
        "",] if tile_workshop else []) + ([
        *(f"   {ln}" for ln in RUSSIA_SHIM_NOTE),
        "   A dedicated server needs the same layout (42/ and common/) in its",
        "   own mods folder.",
        "",] if needs_russia else []) + ([
        "   This map has an airport, so the server and every player need the",
        "   Wingsmith aircraft mods as well:",
        "",
        f"      Mods={mods_line}",
        "      WorkshopItems=" + ";".join(
            tile_workshop
            + [w for _m, w in knoxpaths_module().AIRPORT_REQUIRED_MODS]),
        "",] if needs_airport else []) + ([
        "   Install the fence tileset mods listed in Mods= on the server and",
        "   every client. Add their Workshop item IDs to WorkshopItems= if",
        "   you install them through Steam Workshop.",
        "",
    ] if set(fence_mods) - set(tile_mods) else []) + [
        f"3. Copy server/{regions} into Zomboid/Server/ and rename it to",
        "   <your server name>_spawnregions.lua, matching the .ini's name.",
        "   Without it players spawn in Muldraugh, not here.",
        "",
        "4. Delete the old save if the server has run before:",
        "   Zomboid/Saves/Multiplayer/<your server name>.",
        "",
        "5. Start the server.",
        "",
        "Changing the map later",
        "----------------------",
        "Rebuild it, copy the mod over to the server AND to every player, and",
        "start a new world. Keeping the old save is what causes the random",
        "failures people report - chunks that were generated from the previous",
        "version of the map do not agree with the new one, and the mismatch",
        "surfaces hours later as buildings half-written, players falling",
        "through floors, or the server dying on a cell it cannot read.",
        "",
        "If something is wrong",
        "---------------------",
        "Players spawn in Muldraugh: the spawn region file is missing, or its",
        "  name does not match the server's.",
        "The map is not there at all: Map= is misspelled, or the mod is not in",
        "  Mods=, or the server was not restarted.",
        "One player falls through the world and the rest are fine: that player",
        "  has not got the mod, or has an older build of it than the server.",
        "Walls and shop fronts you can see through: a required tile pack (Erika's Tiles or Melos Tiles) is missing.",
        "Odd failures on a world that has been played: the map was added or",
        "  changed after the world was made. Start a new one.",
        "",
        "Nothing in this map needs the server to run any of KnoxMap's own Lua",
        "except the rifle cache, which is server side and looks after itself.",
        "The Reset loot menu is single player only and says so when clicked.",
    ]
    path = os.path.join(mod_root, "SERVER SETUP.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return regions


def write_how_to_play(mod_root: str, name: str, cells: int, big: bool,
                      needs_russia: bool = False) -> None:
    """A short note beside the mod: how to turn it on, and what a big map
    needs from the game."""
    lines = [
        f"{name}",
        "A Project Zomboid map made with KnoxMap.",
        "",
        "Turning it on",
        "-------------",
        "1. Start Project Zomboid.",
        "2. Main menu -> Mods, tick this mod, and restart the game if it asks.",
        "3. New game -> the map appears as its own starting region.",
        "",
        "If the map is not in the list, close the game completely and start it",
        "again: Build 42 only reads the mods folder at startup.",
        "",
        "In the game",
        "-----------",
        "Right-click the ground for \"Reset loot\" to refill the containers in a",
        "building, or everything within 30 tiles, without starting a new save.",
        "",
        "Add it before you start the world",
        "---------------------------------",
        "Turn the mod on first, then make the save. Project Zomboid writes the",
        "world to disk cell by cell as you walk into it, from whatever map was",
        "loaded at the time, so a map added or changed partway through leaves",
        "old cells sitting next to new ones that do not match. That shows up",
        "later as odd failures rather than a clear error, and the only fix is",
        "a new save. The same goes for rebuilding this map: rebuild, reinstall,",
        "start a new world.",
        "",
        "On a server, see SERVER SETUP.txt beside this file.",
    ]
    if needs_russia:
        lines += ["", *RUSSIA_SHIM_NOTE]
    if big:
        lines += [
            "",
            "This is a big map",
            "-----------------",
            f"{cells} cells. Project Zomboid gives itself 3 GB of memory by default,",
            "which a map this size can run out of - the map tears, the game slows",
            "and then it closes. To raise it, edit ProjectZomboid64.json in the",
            "game folder (Steam -> right-click Project Zomboid -> Manage -> Browse)",
            "and change the line",
            "",
            "    \"-Xmx3g\",",
            "",
            "to a third or so of the memory your PC has - \"-Xmx8g\" on a 16 GB",
            "machine, \"-Xmx16g\" on 32 GB. Steam replaces that file when it",
            "verifies the game's files, so check it again after an update.",
        ]
    with open(os.path.join(mod_root, "HOW TO PLAY.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def folder_name(title: str, fallback: str) -> str:
    """A map folder name the game and Windows both accept, from a display title.

    The folder used to be the title itself, so "Paris: Le Marais" asked Windows
    for a path with a colon in it, and "Kadıköy" put non-ASCII characters into
    paths the game hands to Lua. Accents are folded ("Kadikoy"), anything else
    outside letters, digits, spaces, commas, dots and dashes is dropped. The
    title in map.info keeps its real spelling.
    """
    import re
    import unicodedata

    folded = unicodedata.normalize("NFKD", title)
    folded = folded.replace("ı", "i").replace("ß", "ss")
    ascii_only = folded.encode("ascii", "ignore").decode("ascii")
    safe = re.sub(r"[^A-Za-z0-9 ,.\-_]+", " ", ascii_only)
    safe = re.sub(r"\s+", " ", safe).strip(" .")
    return safe or fallback


def _clear_folder(folder: str, tries: int = 4) -> None:
    """Remove a folder, or say it could not be.

    A file the game has open cannot be deleted on Windows. rmtree() with errors
    ignored then left the old cells where they were, the new ones were copied
    in beside them, and the result is the mix of two builds this clearing is
    here to prevent. Better to stop and say why than to install that."""
    import time

    for attempt in range(tries):
        shutil.rmtree(folder, ignore_errors=True)
        if not os.path.exists(folder):
            return
        time.sleep(0.5 * (attempt + 1))
    left = sorted(os.listdir(folder))[:3] if os.path.isdir(folder) else []
    raise RuntimeError(
        f"The old copy of this map in {folder} could not be removed"
        f"{' (still there: ' + ', '.join(left) + ')' if left else ''}. Close Project "
        f"Zomboid, and anything else showing that folder, then install again.")


def install_size(project_dir: str, lots_dir: str | None = None) -> int:
    """Bytes of the cells and extras package() would copy into the mod."""
    cells, extras = collect(project_dir, lots_dir or os.path.join(project_dir, "lots"))
    return sum(os.path.getsize(f) for f in cells + extras)


def free_bytes(path: str) -> int:
    """Free space on the drive `path` is on, or on the nearest folder above it
    that exists yet - the mods folder may not have been made."""
    while not os.path.exists(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    return shutil.disk_usage(path).free


def _fence_mods(project_dir: str, cells: list[str]) -> list[str]:
    import knoxfiles
    from knoxbuild.fences import FENCE_TILE_DEPENDENCIES

    path = os.path.join(project_dir, FENCE_TILE_DEPENDENCIES)
    dependencies = knoxfiles.read(path, "the fence tile dependencies", default={})
    if not dependencies:
        return []

    from knoxbuild.buildtiles import tile_name
    from tools.render_lots import read_header

    pending = {mod: {tile_name(tile) for tile in tiles} for mod, tiles in dependencies.items()}
    used = []
    for cell in cells:
        if not cell.endswith(".lotheader"):
            continue
        names, _lo, _hi = read_header(cell)
        present = {tile_name(name) for name in names}
        for mod in list(pending):
            if pending[mod] & present:
                used.append(mod)
                del pending[mod]
        if not pending:
            break
    return used


def package(project_dir: str, name: str, mod_id: str,
            lots_dir: str | None = None, mods_dir: str | None = None,
            description: str = "", on_progress=None) -> tuple[str, int, list[str]]:
    """Write the mod folder. Returns (mod_root, cell file count, extras).

    `on_progress(done, total)` follows the files being copied, which is
    nearly all of the time: a city is thousands of cell files, gigabytes."""
    lots_dir = lots_dir or os.path.join(project_dir, "lots")
    mods_dir = mods_dir or default_mods_dir()

    cells, extras = collect(project_dir, lots_dir)
    if not cells:
        raise FileNotFoundError(
            f"No compiled cell data in {lots_dir}. Run WorldEd's Generate Lots "
            f"first.")
    fence_mods = _fence_mods(project_dir, cells)

    mod_root = os.path.join(mods_dir, mod_id)
    map_dir = os.path.join(mod_root, "common", "media", "maps",
                           folder_name(name, mod_id))
    # Clear the old map out first.
    #
    # Installing over a map that had been built again left every cell file
    # from the run before it sitting beside the new ones. A map rebuilt
    # smaller, or over a different area, then shipped cells from both: the
    # game reads one cell's header with another cell's data, and falls over
    # on the way in. Nothing in here is written by anything but this, so it
    # all goes.
    if os.path.isdir(map_dir):
        _clear_folder(map_dir)
    os.makedirs(map_dir, exist_ok=True)

    files = cells + extras
    for n, src in enumerate(files, 1):
        shutil.copy2(src, os.path.join(map_dir, os.path.basename(src)))
        if on_progress and (n % 25 == 0 or n == len(files)):
            on_progress(n, len(files))
    # The paper map in the binary form Build 42 reads; from worldmap.xml alone
    # it shows street names and nothing else (knoxbuild/worldmap_bin.py).
    n_map_features = 0
    xml_map = os.path.join(map_dir, "worldmap.xml")
    if os.path.exists(xml_map):
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from knoxbuild.worldmap_bin import write_bin
        try:
            n_map_features = write_bin(xml_map, xml_map + ".bin")
        except Exception:                       # noqa: BLE001 - see below
            n_map_features = 0
        # Build 42's XML reader cannot read its own format: it reads twice as
        # far as it wrote and throws IndexOutOfBounds on every outline, which
        # is what filled players' console.txt and took the in-game map down
        # with it. The game only falls back to the XML when there is no
        # binary, so the XML never ships without one.
        if not n_map_features:
            os.remove(xml_map)
            if os.path.exists(xml_map + ".bin"):
                os.remove(xml_map + ".bin")

    desc = description or f"{name}, generated from real-world map data with KnoxMap by euclid80tr."
    # OpenStreetMap's licence (ODbL) requires attribution wherever the map is
    # used, and a game map may carry it in its menus; the mod list is where
    # players see it. See write_attribution for the rest.
    desc = f"{desc} Map data (c) OpenStreetMap contributors (ODbL)."
    # Optional mods this map makes use of, so players know what they add.
    from pathlib import Path as _Path
    buildings = os.path.join(project_dir, "buildings")
    has_lifts = os.path.isdir(buildings) and any(
        "fixtures_escalators_01_4" in _Path(buildings, f).read_text(encoding="utf-8", errors="replace")
        for f in os.listdir(buildings) if f.endswith(".tbx"))
    works_with = (["Elevators (working lifts)"] if has_lifts else []) + \
        ["Spawn Selector (choose where to start)"]
    desc = f"{desc} Optional: {', '.join(works_with)}."

    # lots=Muldraugh, KY tells the game which vanilla lot set to inherit room
    # and tile definitions from; every community map sets it.
    from knoxbuild import placement as _placement
    is_standalone = _placement.standalone(project_dir)
    with open(os.path.join(map_dir, "map.info"), "w", encoding="utf-8") as f:
        f.write(f"title={name}\n")
        if not is_standalone:      # a standalone map inherits nothing from Knox County
            f.write("lots=Muldraugh, KY\n")
        f.write("fixed2x=true\n")
        f.write(f"description={desc}\n")

    # A map with no spawn points is not offered as a starting region, so the
    # mod appears in the Mods menu but the map is nowhere on the new-game map.
    n_spawns = 0
    if not any(os.path.basename(e) == "spawnpoints.lua" for e in extras):
        n_spawns = write_spawnpoints(project_dir, map_dir)
    zone_counts = {}
    if not any(os.path.basename(e) == "objects.lua" for e in extras):
        zone_counts = write_objects(project_dir, map_dir)
    spawn_picture = write_spawn_pyramid(project_dir, map_dir)

    # Build 42 scans version folders, and each needs its own copy of mod.info —
    # a root-only one leaves the mod invisible in the in-game Mods menu. An
    # installed workshop map (New Hartburg) ships three identical copies: at the
    # root, in common/ next to the media, and in 42/ as the "works on B42"
    # marker. Match that exactly.
    info = (f"name={name}\n"
            f"id={mod_id}\n"
            f"description={desc}\n"
            f"poster=poster.png\n")
    # Aircraft standing on this map's own aprons, for whoever has the
    # Wingsmith aircraft mods. Every place those mods know is on the game's
    # own map, so a generated airfield stood empty however many were
    # installed (knoxbuild/aircraft.py).
    n_stands = 0
    try:
        from knoxbuild import aircraft as knox_aircraft
        n_stands = knox_aircraft.write(project_dir, mod_root, mod_id,
                                       _world_origin_tiles(project_dir),
                                       os.path.basename(map_dir))
    except Exception as exc:        # noqa: BLE001 - never lose a mod to it
        print(f"  aircraft stands skipped: {type(exc).__name__}: {exc}")

    # A map built with Erika's Tiles cannot load without it. A map with an
    # airport (aprons, airfield areas, terminals, or hangars) requires the
    # Wingsmith aircraft mods so planes spawn on the airfield.
    #
    # The value is each required mod's id, exactly as its own mod.info spells
    # it and with nothing in front of it.
    kp = knoxpaths_module()
    from knoxbuild.catalog import uses_project_russia
    uses_erika = uses_melos = uses_russia = False
    for f in cells:                 # each header is read once, whatever is looked for
        if f.endswith(".lotheader"):
            data = _Path(f).read_bytes()
            uses_erika = uses_erika or b"_erika_" in data
            uses_melos = uses_melos or b"melos_tiles_" in data
            uses_russia = uses_russia or uses_project_russia(data)
    needs_airport = n_stands > 0 or _has_airport(project_dir)
    requires = []
    if uses_erika:
        requires.append(kp.ERIKAS_TILES_MOD_ID)
    if uses_melos:
        requires.append(kp.MELOS_TILES_MOD_ID)
    if uses_russia:
        requires.append(kp.PROJECT_RUSSIA_MOD_ID)
    if needs_airport:
        requires.extend(req_id for req_id, _wid in kp.AIRPORT_REQUIRED_MODS)
    requires.extend(fence_mods)
    if requires:
        info += f"require={','.join(dict.fromkeys(requires))}\n"
    os.makedirs(os.path.join(mod_root, "42"), exist_ok=True)
    for where in ("", "common", "42"):
        with open(os.path.join(mod_root, where, "mod.info"), "w",
                  encoding="utf-8") as f:
            f.write(info)

    write_attribution(project_dir, mod_root, name)
    has_preview = write_preview(project_dir, mod_root)
    n_cells = sum(1 for c in cells if c.endswith(".lotheader"))
    big_map = n_cells >= BIG_MAP_CELLS
    write_how_to_play(mod_root, name, n_cells, big_map, needs_russia=uses_russia)
    regions = write_server_setup(mod_root, mod_id, name,
                                 folder_name(name, mod_id),
                                 needs_erika=uses_erika, standalone=is_standalone,
                                 needs_airport=needs_airport,
                                 needs_melos=uses_melos,
                                 needs_russia=uses_russia,
                                 fence_mods=tuple(fence_mods))
    n_pois = write_spawn_selector(project_dir, mod_root, mod_id, name)
    reset_loot = write_reset_loot(mod_root)
    gun_cache = write_gun_cache(project_dir, mod_root, mod_id)
    loot_mults = None
    loot_zone_count = 0
    try:
        import json as _json
        from knoxbuild import loot as _loot, regional as _regional
        from knoxbuild.settings import Settings as _Settings
        s_path = os.path.join(project_dir, "settings.json")
        if os.path.exists(s_path):
            with open(s_path, encoding="utf-8") as _fh:
                _settings = _Settings.from_dict(_json.load(_fh))
            _country = _regional.map_country(project_dir, os.path.basename(project_dir))
            loot_mults = _loot.write_loot_lua(mod_root, mod_id, _settings, country=_country)
    except Exception as exc:  # noqa: BLE001 - optional loot multiplier Lua never blocks packaging
        print(f"warning: loot Lua skipped ({exc})")
        loot_mults = None
    try:
        from knoxbuild import loot as _loot
        loot_zone_count = _loot.write_zone_loot_lua(project_dir, mod_root, mod_id)
    except Exception as exc:  # noqa: BLE001 - optional zone loot Lua never blocks packaging
        print(f"warning: zone loot Lua skipped ({exc})")
        loot_zone_count = 0
    extra_names = [os.path.basename(e) for e in extras]
    if n_spawns:
        extra_names.append(f"spawnpoints.lua ({n_spawns} spawn points)")
    if n_map_features:
        extra_names.append(f"worldmap.xml.bin ({n_map_features} paper map features)")
    if zone_counts:
        extra_names.append(f"objects.lua ({zone_counts.get('ParkingStall', 0)} parking stalls, "
                           f"{zone_counts.get('TownZone', 0)} town zones)")
    if n_stands:
        extra_names.append(f"aircraft stands ({n_stands} on the aprons)")
    extra_names.append(f"Spawn Selector support ({n_pois} places)")
    if spawn_picture:
        extra_names.append("spawnSelectImagePyramid.zip (the map's picture for the spawn picker)")
    extra_names.append(f"SERVER SETUP.txt and server/{regions}")
    if has_preview:
        extra_names.append("preview.png and poster.png (the Workshop picture and the mod list's)")
    saves = worlds_already_made()
    if saves:
        extra_names.append(
            f"NOTE: {len(saves)} save(s) already on this PC "
            f"(newest: {saves[0]}). Start a NEW world for this map - a world "
            f"keeps the cells it has already generated, and they will not "
            f"match a map added or changed after it was made.")
    if reset_loot:
        extra_names.append("Reset loot menu")
    if gun_cache:
        n_caches = len(gun_cache["caches"]) if isinstance(gun_cache.get("caches"), list) else 1
        if n_caches > 1:
            extra_names.append(f"{n_caches} guaranteed loot caches")
        else:
            extra_names.append(
                f"one guaranteed rifle ({gun_cache.get('kind')}: "
                f"{gun_cache.get('name') or gun_cache.get('building')})")
    if loot_mults:
        extra_names.append("custom loot multipliers (" + ", ".join(
            f"{k}={v:g}x" for k, v in sorted(loot_mults.items())) + ")")
    if loot_zone_count:
        extra_names.append(f"{loot_zone_count} drawn loot zone(s)")
    if big_map:
        extra_names.append("HOW TO PLAY.txt - a map this size needs more memory "
                           "than the game gives itself; the file says how")
    meta = (save_bytes(cells) + META_EMPTY_GRID_RESERVE
            + (0 if is_standalone else KNOX_COUNTY_META))
    if meta > META_BUDGET:
        extra_names.append(
            f"WARNING: too many rooms for the game to save - {meta / 1e6:.1f} MB of "
            f"building state against the {SAVE_BUFFER / 1e6:.1f} MB the game writes it "
            f"through. Every save will fail to store which buildings are explored or "
            f"alarmed. Generate a smaller area, or at a larger scale (metres per tile).")
    return mod_root, n_cells, extra_names


def main(argv: list[str] | None = None) -> int:
    # Place names can be in any script, and a Windows console using a legacy
    # code page cannot print most of them - "OSM says Kadıköy" crashed a build
    # on cp1252. Print what it can and mark the rest, rather than dying.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("project_dir", help="the Knoxify output/<mapname> folder")
    ap.add_argument("--name", required=True,
                    help='in-game map name, e.g. "My Town, KY"')
    ap.add_argument("--id", required=True, help="mod id, e.g. mytown")
    ap.add_argument("--lots", default=None,
                    help="Generate Lots output (default <project>/lots)")
    ap.add_argument("--mods-dir", default=None,
                    help=f"default {default_mods_dir()}")
    ap.add_argument("--description", default="")
    args = ap.parse_args(argv)

    try:
        mod_root, n_cells, extras = package(
            args.project_dir, args.name, args.id,
            lots_dir=args.lots, mods_dir=args.mods_dir,
            description=args.description)
    except FileNotFoundError as exc:
        print(f"{exc}\nRun WorldEd's Generate Lots first.", file=sys.stderr)
        return 2

    print(f"cells installed   : {n_cells}")
    print(f"extra files       : {extras}")
    print(f"mod written to    : {mod_root}")
    print()
    print("Enable it in the game's Mods menu, then start a new save - the map "
          "appears as a spawn region.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
