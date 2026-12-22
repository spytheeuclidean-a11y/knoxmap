"""Build the town the way the town is actually built.

KnoxMap's materials and storey counts come from the game's own Knox County -
weatherboard houses one and two storeys tall, mostly. That is right for the
map's native Kentucky and wrong for most of the world the survey can name. A
Chinese city is not clapboard and shutters: it is masonry and render, flat
roofs with air-conditioners on them, self-built houses of three and four
storeys and walk-up blocks behind compound walls.

This module answers two questions without touching anything else in the
pipeline: *where in the world is this map*, read from the script its own
buildings' names are written in (and from the bounding box when the survey
names nothing), and *what that place builds with* - a pool of house styles
composed from the catalog's own verified entries, plus the storey tables the
region's housing actually runs to.

The style composition is deliberately conservative. Rather than inventing
tile references, a regional style is the catalog's own entry with its peaked
roof laid flat and its shutters left off; every tile in it is a tile the
catalog already shipped. Detection never guesses a region from an ambiguous
place: a town whose names are in Han script is Chinese-built, one with kana
or hangul in them is Japanese or Korean, and one written in anything else
builds the way the game does. `arch_style` in the settings forces the issue
either way.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Where in the world this map is
# ---------------------------------------------------------------------------

# Script ranges, so a town is read by its own names rather than by which
# country claims the rectangle they stand in. Han ideographs alone cover
# written Chinese (including Hong Kong, Taiwan and Singapore); kana marks
# Japanese even though most of a Japanese name is Han; hangul marks Korean.
_HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_KANA = re.compile(r"[\u3040-\u309f\u30a0-\u30ff\u31f0-\u31ff]")
_HANGUL = re.compile(r"[\uac00-\ud7af\u1100-\u11ff]")
_CYRILLIC = re.compile(r"[\u0400-\u04ff]")

# How many names to read before deciding, and how much of the sample must
# agree. A handful of Chinese restaurants on an American main street must not
# turn it flat-roofed; a town whose names are mostly Han script is a Han
# town, whatever the odd transliterated shopfront.
SAMPLE_MAX = 800
SAMPLE_MIN = 6
SHARE = 0.30

# Rough boxes, used only when the survey named nothing at all - a rural
# rectangle in China often carries no building names, and it should still be
# built the Chinese way. Good to a country's width, no finer: (west, south,
# east, north). Korea and Japan are tested first because they sit inside the
# Chinese longitudes.
_BOXES = (
    ("jp", (129.5, 30.5, 146.0, 45.9)),
    ("kr", (124.5, 33.0, 130.6, 38.7)),
    ("cn", (73.5, 17.5, 135.5, 53.8)),
)
# The countries each box stands for: the CN box also covers Mongolia, southern
# Siberia and the Himalaya, which a known country rules out.
_BOX_COUNTRIES = {"jp": {"JP"}, "kr": {"KR"}, "cn": {"CN", "TW", "HK", "MO"}}

# Countries built their own way that the names cannot tell apart from the
# default (Latin script), by the ISO code Natural Earth gives the map's centre
# (`region` in <map>_knoxdata.json, written when the map is generated).
COUNTRY_REGIONS = {"GB": "gb", "RU": "ru", "BY": "ru", "KZ": "ru", "JP": "jp",
                   "IT": "it", "SM": "it", "VA": "it"}
# The same, for a map with no country on record (made before it was recorded,
# or with Natural Earth unreachable). Great Britain east of Dublin: Northern
# Ireland and the Outer Hebrides fall outside and build the default way.
_COUNTRY_BOXES = (
    ("gb", (-6.0, 49.8, 1.8, 60.9)),
    # Italy, in pieces so that no box reaches Ticino, Nice and Menton, Corsica,
    # Slovenia, Austria, the Croatian islands or Malta. The Alpine fringe (Aosta,
    # Como) is left out rather than let a box over the border.
    ("it", (7.6, 43.8, 12.8, 45.8)),      # Piedmont, Liguria, Lombardy, Veneto, Emilia
    ("it", (10.5, 45.8, 12.4, 46.9)),     # Trentino and South Tyrol
    ("it", (12.4, 44.8, 13.45, 46.5)),    # Friuli (Savudrija, Croatia, at 13.49)
    ("it", (13.7, 45.6, 13.85, 45.75)),   # Trieste
    ("it", (9.6, 41.7, 14.1, 44.0)),      # Tuscany, Umbria, Marche, Lazio
    ("it", (11.5, 39.9, 16.0, 42.6)),     # Abruzzo, Campania, Molise
    ("it", (15.0, 37.9, 18.6, 41.9)),     # Apulia, Basilicata, Calabria
    ("it", (12.3, 36.6, 15.7, 38.4)),     # Sicily
    ("it", (8.1, 38.8, 9.9, 41.26)),      # Sardinia
)


@dataclass(frozen=True)
class Profile:
    """How a region builds. Today's values are the "us" defaults; a field is
    added only when a region's step needs it (docs/REGIONAL_PROFILES.md)."""
    code: str = "us"
    # Great Britain: lay out buildings, plots, gardens, shops and pubs from
    # the OSM survey and Environment Agency LiDAR (knoxbuild/uk/).
    survey_layout: bool = False


PROFILES = {"us": Profile(), "cn": Profile(code="cn"),
            "gb": Profile(code="gb", survey_layout=True),
            "ru": Profile(code="ru"),
            "jp": Profile(code="jp"),
            "it": Profile(code="it"),
            # Kazakhstan builds as "ru" everywhere (region stays "ru"); the
            # "kz" profile only supplies Kazakhstan's own tables, see table_key.
            "kz": Profile(code="kz")}


def profile(region: str | None) -> Profile:
    """The profile for detect_region's answer; anything without one is "us"."""
    return PROFILES.get(region or "us", PROFILES["us"])


def table_key(region: str | None, country: str | None) -> str | None:
    """The key for tables that differ inside a region: "kz" for Kazakhstan
    (region "ru"), else the region. Every `region == "ru"` test stays true for
    Kazakhstan; only the tables that look this key up change."""
    if region == "ru" and country and country.upper() == "KZ":
        return "kz"
    return region


def map_country(out_dir: str, map_name: str) -> str | None:
    """The ISO country recorded for the map when it was generated, or None."""
    try:
        with open(os.path.join(out_dir, f"{map_name}_knoxdata.json"),
                  encoding="utf-8") as f:
            iso = json.load(f).get("region")
    except (OSError, ValueError, AttributeError):
        return None
    return str(iso).upper() if iso else None


def _centre(bbox: dict | None) -> tuple[float, float] | None:
    try:
        return ((float(bbox["west"]) + float(bbox["east"])) / 2,
                (float(bbox["south"]) + float(bbox["north"])) / 2)
    except (KeyError, TypeError, ValueError):
        return None


def _in_box(boxes, bbox: dict | None) -> str | None:
    centre = _centre(bbox)
    if centre is None:
        return None
    lon, lat = centre
    for name, (w, s, e, n) in boxes:
        if w <= lon <= e and s <= lat <= n:
            return name
    return None


def _by_country(country: str | None, bbox: dict | None) -> str | None:
    if country:
        return COUNTRY_REGIONS.get(country.upper())
    return _in_box(_COUNTRY_BOXES, bbox)


def resolve_override(region_override: str | None) -> str | None:
    """Map Settings.region_override ('auto' | <ISO-2>) to a profile code, or None."""
    val = (region_override or "").strip()
    if not val or val.lower() == "auto":
        return None
    upper = val.upper()
    if upper in COUNTRY_REGIONS:
        return COUNTRY_REGIONS[upper]
    lower = val.lower()
    return lower if lower in PROFILES else None


def detect_region(geo: dict, bbox: dict | None = None,
                  country: str | None = None, *,
                  allow_cyrillic: bool = False) -> str | None:
    """"cn", "jp" or "kr" when the map's own names say so, "gb" when its
    `country` (ISO, see map_country) or else its box is Great Britain, else None.
    When `allow_cyrillic` is True (e.g. Russian UI language), predominantly
    Cyrillic names or an unnamed Russian bbox also resolve to "ru" when no
    non-Russian country code is on record.

    The names come first because they are the place speaking for itself: a
    Chinatown inside an English city stays English-built at SHARE, and a
    Japanese quarter of a Chinese one stays Chinese. The bounding box is the
    fallback for a map that names nothing, which in practice means rural
    China - the one place this matters most.
    """
    scripts = {"han": 0, "kana": 0, "hangul": 0, "cyrillic": 0, "other": 0}
    sampled = 0
    for feat in geo.get("features", ()):
        name = (feat.get("properties") or {}).get("name") or ""
        if not name:
            continue
        sampled += 1
        if sampled > SAMPLE_MAX:
            break
        if _KANA.search(name):
            scripts["kana"] += 1
        elif _HANGUL.search(name):
            scripts["hangul"] += 1
        elif _HAN.search(name):
            scripts["han"] += 1
        elif _CYRILLIC.search(name):
            scripts["cyrillic"] += 1
        else:
            scripts["other"] += 1
    if sampled >= SAMPLE_MIN:
        if scripts["kana"] / sampled > SHARE:
            return "jp"
        if scripts["hangul"] / sampled > SHARE:
            return "kr"
        if scripts["han"] / sampled > SHARE:
            return "cn"
        if allow_cyrillic and scripts["cyrillic"] / sampled > SHARE:
            if not country or country.upper() in COUNTRY_REGIONS:
                return "ru"
        return _by_country(country, bbox)
    # Nothing named: fall back to where the rectangle sits.
    # A named country first: Russia's Altai sits inside the Chinese box.
    boxed = _in_box(_BOXES, bbox)
    if boxed and country and country.upper() not in _BOX_COUNTRIES[boxed]:
        boxed = None
    detected = ((COUNTRY_REGIONS.get(country.upper()) if country else None)
                or boxed or _by_country(country, bbox))
    if detected is None and allow_cyrillic and not country:
        detected = _in_box((("ru", (27.0, 41.0, 180.0, 82.0)),), bbox)
    return detected


# ---------------------------------------------------------------------------
# What that place builds with
# ---------------------------------------------------------------------------

# The masonry-and-render end of the catalog's house styles, rebuilt flat.
# Deliberately not clapboard, logs, timber, trailer or the coloured sidings:
# those are American wood, and the whole point of a regional pool is that a
# Chinese street does not wear them.
CN_BASES = ("render", "painted", "stucco", "panel", "brick")

_CN_STYLES: list | None = None


def _flat_roofed(base: dict) -> dict:
    """One catalog house style, rebuilt the masonry-city way.

    The pitched roof comes off (a flat cap keeps the weather out, and the
    rooftop machinery - already in the game - takes its place on top), and
    the wooden shutters go with it. Everything else - walls, windows, doors,
    trim, grime - is the catalog's own verified entry, tiles untouched.
    """
    style = dict(base)
    style["name"] = f"cn_{base['name']}"
    roof = dict(base.get("roof") or {})
    roof["peaked"] = False
    style["roof"] = roof
    style.pop("shutters", None)
    return style


def cn_house_styles() -> list[dict]:
    """The house styles a Chinese town is built from, composed once."""
    global _CN_STYLES
    if _CN_STYLES is None:
        from . import catalog as C
        by_name = {s["name"]: s for s in C.HOUSE_STYLES}
        _CN_STYLES = [_flat_roofed(by_name[name]) for name in CN_BASES
                      if name in by_name]
    return _CN_STYLES


# A British street: brick most of all, then render, pebble-dash-like stucco and
# painted brick, under the catalog's own pitched roofs. No clapboard, sidings,
# timber or logs (American wood), no panel, and no shutters, which British
# houses don't have. Brick is listed three times so it is half the pool.
GB_BASES = ("brick", "brick", "brick", "render", "stucco", "painted")

_GB_STYLES: list | None = None


# White curtains drawn across, as British net curtains are. The catalog's
# brick houses hang brown ones, drawn shut, which from the street read as
# wooden shutters (Anfield: 12,930 windows); its stucco ones pull blinds down.
GB_CURTAINS = {"category": "curtains",
               "tiles": {"West": "fixtures_windows_curtains_01_008",
                         "East": "fixtures_windows_curtains_01_009",
                         "North": "fixtures_windows_curtains_01_010",
                         "South": "fixtures_windows_curtains_01_011"}}


def _british(base: dict) -> dict:
    """One catalog house style without its shutters and with white curtains;
    every other tile untouched."""
    style = dict(base)
    style["name"] = f"gb_{base['name']}"
    style.pop("shutters", None)
    style["curtains"] = GB_CURTAINS
    if style.get("windows_by_levels"):
        style["windows_by_levels"] = [(levels, entry, GB_CURTAINS if curtains else curtains)
                                      for levels, entry, curtains in style["windows_by_levels"]]
    return style


def gb_house_styles() -> list[dict]:
    """The house styles a British town is built from, composed once."""
    global _GB_STYLES
    if _GB_STYLES is None:
        from . import catalog as C
        by_name = {s["name"]: s for s in C.HOUSE_STYLES}
        _GB_STYLES = [_british(by_name[name]) for name in GB_BASES
                      if name in by_name]
    return _GB_STYLES


# A Japanese street: clean render, stucco, painted concrete, panel and dark/natural
# timber — no American clapboard, vinyl siding, logs, trailers or colonial shutters.
# Low-rise houses keep pitched roofs; taller 3+ storey houses and apartments go flat.
JP_BASES = ("render", "stucco", "painted", "panel", "timber", "render")
_JP_STYLES_PITCHED: list | None = None
_JP_STYLES_FLAT: list | None = None


def _japanese(base: dict, *, flat: bool = False) -> dict:
    """One catalog house style adapted for Japan: no colonial shutters, clean curtains."""
    style = dict(base)
    style["name"] = f"jp_{'flat_' if flat else ''}{base['name']}"
    style.pop("shutters", None)
    style["curtains"] = GB_CURTAINS
    if style.get("windows_by_levels"):
        style["windows_by_levels"] = [(levels, entry, GB_CURTAINS if curtains else curtains)
                                      for levels, entry, curtains in style["windows_by_levels"]]
    if flat:
        roof = dict(base.get("roof") or {})
        roof["peaked"] = False
        style["roof"] = roof
    return style


def jp_house_styles(levels: int | None = None) -> list[dict]:
    """The house styles a Japanese town is built from, composed once."""
    global _JP_STYLES_PITCHED, _JP_STYLES_FLAT
    from . import catalog as C
    if _JP_STYLES_PITCHED is None:
        by_name = {s["name"]: s for s in C.HOUSE_STYLES}
        _JP_STYLES_PITCHED = [_japanese(by_name[name], flat=False) for name in JP_BASES
                              if name in by_name]
        _JP_STYLES_FLAT = [_japanese(by_name[name], flat=True) for name in JP_BASES
                           if name in by_name]
    if levels is not None and levels >= 3:
        return _JP_STYLES_FLAT
    return _JP_STYLES_PITCHED


# An Italian street: rendered and brick walls under clay roofs, with louvred
# shutters (persiane) at the windows. The game has no smooth warm plaster, so
# the pool is the nearest it has: the cream scored render of its commercial
# walls, the orange brick of a Po-valley or Tuscan town, its tan stone (the
# catalog's "stucco") and its brick. All of them wear the red or brown roofs.
# Never clapboard, sidings, timber, logs or trailers. Repeats are weights.
# (name, catalog style it is built on, exterior wall base tile or None for the
# style's own, catalog style whose roof kit it wears, shutter base index)
IT_BASES = (
    ("intonaco", "stucco", "walls_commercial_03_016", "render", 24),
    ("intonaco", "stucco", "walls_commercial_03_016", "stucco", 32),
    ("intonaco", "stucco", "walls_commercial_03_016", "render", 24),
    ("cotto", "brick", "walls_exterior_house_02_084", "render", 32),
    ("cotto", "brick", "walls_exterior_house_02_084", "brick", 24),
    ("pietra", "stucco", None, "stucco", 24),
    ("pietra", "stucco", None, "render", 32),
    ("mattoni", "brick", None, "render", 24),
)
# The eight pieces of a wall set, offset from its base tile.
_WALL_PIECES = {"West": 0, "North": 1, "NorthWest": 2, "SouthEast": 3,
                "WestWindow": 8, "NorthWindow": 9, "WestDoor": 10, "NorthDoor": 11}

# The orange brick's shaped window cut-outs (arched, tall, round: West then
# North for each of 16 window sprites), laid out as the catalog brick's are in
# walls_exterior_house_05 from 064, and its gable caps: stucco's set moved to
# the orange-brick block of the same sheet and the matching 30-degree sheet.
_IT_WINDOW_CUTS = {"walls_exterior_house_02_084": "walls_exterior_house_09_064"}
_IT_CAPS = {"walls_exterior_house_02_084": (("walls_exterior_roofs_01_", 96),
                                            ("walls_exterior_roofs_30_05_", "walls_exterior_roofs_30_10_"))}

# Melos Tiles' plaster_01 sheet holds eight colours of the same wall, a set of
# sixteen tiles each (its .tiles file marks WallW/N/NW/SE, WindowW/N and
# DoorWallW/N at 0-3, 8-11 of every set). The catalog maps only the cream one at
# 0; Italy also takes the brown (16), the yellow ochre (32, twice as often) and
# the red (112). Not the green, blue, purple or wine.
IT_MELOS_PLASTER_SETS = (16, 32, 32, 112)

_IT_STYLES: dict = {}


def _wall_set(base_tile: str) -> dict:
    """The exterior wall entry whose West piece is `base_tile`, with its shaped
    window cut-outs where the game has them (else the plain one throughout)."""
    from . import catalog as C
    sheet, _, first = base_tile.rpartition("_")
    tiles = {k: f"{sheet}_{int(first) + n:03d}" for k, n in _WALL_PIECES.items()}
    cuts = _IT_WINDOW_CUTS.get(base_tile)
    if cuts:
        csheet, _, c0 = cuts.rpartition("_")
        for n in range(1, 17):
            tiles[f"WestWindow{n}"] = f"{csheet}_{int(c0) + 2 * (n - 1):03d}"
            tiles[f"NorthWindow{n}"] = f"{csheet}_{int(c0) + 2 * (n - 1) + 1:03d}"
    entry = {"category": "exterior_walls", "tiles": tiles}
    C._complete_window_cutouts(entry)
    return entry


def _it_caps(wall: str, stucco_caps: dict) -> dict | None:
    """The gable caps drawn in `wall`'s own texture, from stucco's, or None."""
    moves = _IT_CAPS.get(wall)
    if not moves:
        return None
    (sheet, shift), (old30, new30) = moves
    tiles = {}
    for key, tile in stucco_caps["tiles"].items():
        if tile.startswith(sheet):
            tile = f"{sheet}{int(tile[len(sheet):]) + shift:03d}"
        tiles[key] = tile.replace(old30, new30)
    return {**stucco_caps, "tiles": tiles}


def _italian(base: dict, name: str, wall: dict | None, roof: dict, shutter: int,
             caps: dict | None = None) -> dict:
    """One catalog house style rebuilt the Italian way: its walls swapped for
    the `wall` entry when given, `roof`'s clay slopes on `caps` or else its own
    gable caps, and the game's louvred (24) or dark (32) shutters."""
    style = dict(base)
    style["name"] = f"it_{name}"
    caps = dict(caps or (base.get("roof") or {}).get("caps") or {})
    if wall:
        style["exterior"] = wall
        if caps.get("tiles"):     # the gap pieces are the wall itself
            tiles = style["exterior"]["tiles"]
            caps["tiles"] = {**caps["tiles"], "CapGapS3": tiles["North"],
                             "CapGapE3": tiles["West"]}
    style["roof"] = {**roof, "caps": caps or roof.get("caps")}
    style["shutters"] = {"category": "shutters", "tiles": {
        k: f"fixtures_windows_detailing_01_{shutter + n:03d}"
        for n, k in enumerate(("WestBelow", "WestAbove", "NorthLeft", "NorthRight"))}}
    return style


def it_house_styles() -> list[dict]:
    """The house styles an Italian town is built from, composed once per state
    of Melos Tiles: with that mod in use its plaster walls join the pool."""
    from . import catalog as C
    from .layout import _melos_ready

    mods = bool(_melos_ready())
    if mods not in _IT_STYLES:
        by_name = {s["name"]: s for s in C.HOUSE_STYLES}
        pool = []
        for i, (name, base, wall, roof, shutter) in enumerate(IT_BASES):
            if base in by_name and roof in by_name:
                style = _italian(by_name[base], name, wall and _wall_set(wall),
                                 by_name[roof]["roof"], shutter,
                                 wall and _it_caps(wall, by_name["stucco"]["roof"]["caps"]))
                pool.append({**style, "name": f"it_{name}_{i}"})
        if mods and "stucco" in by_name:
            stucco, clay = by_name["stucco"], by_name["render"]["roof"]
            for item in (getattr(C, "MELOS_EXTERIOR_WALLS", {}) or {}).get("plaster", ()):
                if "plaster" not in item["name"]:
                    continue
                pool.append(_italian(stucco, item["name"], item["entry"], clay, 24))
                if item["name"] == "melos_tiles_walls_plaster_01":
                    for i, first in enumerate(IT_MELOS_PLASTER_SETS):
                        name = f"{item['name']}_{first:03d}_{i}"
                        wall = _wall_set(f"{item['name']}_{first:03d}")
                        pool.append(_italian(stucco, name, wall, clay, 32 if i % 2 else 24))
        _IT_STYLES[mods] = pool
    return _IT_STYLES[mods]


# A Russian town: precast panel and brick blocks under flat bitumen, and in the
# private sector timber, brick, render and painted walls under the catalog's own
# pitched roofs. Never clapboard, sidings, logs or trailers (American wood).
# Repeats are weights.
RU_BASES = {"apartment": ("panel", "panel", "brick", "brick", "painted"),
            "house": ("timber", "timber", "brick", "render", "painted")}
# Which of Project Russia's wall groups (catalog RUS_EXTERIOR_WALLS) suit which.
RU_MOD_WALLS = {"apartment": ("panel", "brick"),
                "house": ("timber", "brick", "plaster")}

# Project Russia's walls in the pool, by what is being built and how often (repeats
# in the pool are weights). Read off the sprites, not the groups' names: every
# entry is a wall, but the panel group's dark charcoal and dark green sets and its
# half-open "020" window pieces read wrong on a block, so they are left out. The
# panels are the pastel `RUS_Walls_house_08` sets (cream 000, mint 032, blue 048,
# beige 064, peach 080), the grey concrete `podjezd` 004 pieces and the two-tone
# `house_09` ones; silicate (white) brick is `house_04_000` and `podjezd_2_000`.
# By decade: the 1950s-60s five-storey series in pale panel and silicate brick, the
# 1970s-80s nine-storey in pastel and grey panel, the later towers in two-tone
# panel and red brick. About 60-65% of the pool is the mod's when it is on, the
# rest the game's own styles, where it was 86-89% with every wall in once.
_P8, _P9, _PJ = "RUS_Walls_house_08_", "RUS_Walls_house_09_", "podjezd_walls_outside_"
# walls_extr_loz_016 is left out: its tile carries a dark grey strip along the bottom that
# repeats as a band across every storey. more_walls_ddd_01_024 is the same red brick without it.
RU_MOD_WEIGHTS = {
    "khrushchyovka": (_P8 + "000", _P8 + "032", _P8 + "064", "RUS_Walls_house_04_000",
                      _PJ + "2_000", "more_walls_ddd_01_024"),
    "brezhnevka": (_P8 + "000", _P8 + "048", _P8 + "080", _PJ + "1_004", _PJ + "2_004",
                   _P9 + "016", _P8 + "032"),
    "tower": (_P9 + "016", _P9 + "056", _PJ + "1_004", _PJ + "2_004", _PJ + "1_064",
              "more_walls_ddd_01_024"),
    "apartment": (_P8 + "000", _P8 + "048", _P8 + "064", _PJ + "1_004", "RUS_Walls_house_04_000",
                  _PJ + "1_064", "more_walls_ddd_01_024", _PJ + "2_000"),
    "house": ("RUS_Exterior_Walls_22_000", "RUS_Exterior_Walls_22_064",
              "RUS_Exterior_Walls_22_112", "walls_ext6r_loz_000", "more_walls_ddd_01_072",
              "walls_wood_extr_loz_016", "more_walls_ddd_01_024",
              "RUS_Rybinsk01_024", "RUS_Rybinsk02_090"),
}

_RU_STYLES: dict = {}


def _russian(base: dict, block: bool) -> dict:
    """One catalog house style as a Russian one: flat roof on a block, shutters
    only on timber (the carved platbands of the private sector)."""
    style = _flat_roofed(base) if block else dict(base)
    style["name"] = f"ru_{base['name']}"
    if block:
        style["entrance"] = True       # a canopy and a step at each street door
    if base["name"] != "timber":
        style.pop("shutters", None)
    return style


# The Soviet series, by storeys, so a street of blocks is not one slab repeated.
# Each has its own walls (repeats are weights) and a band of a second wall laid
# over some storeys: the khrushchyovka's plinth, the brezhnevka's belts, the
# tower's plinth and crown. The catalog's wall colours: stucco is pale sand,
# brick orange-brown, panel grey, render dark red, painted dark brown.
RU_SERIES = {
    "khrushchyovka": {"bases": ("stucco", "stucco", "brick", "panel"),
                      "band": ("painted", "plinth")},
    "brezhnevka": {"bases": ("panel", "panel", "panel", "stucco"),
                   "band": ("painted", "belt")},
    "tower": {"bases": ("render", "render", "brick", "painted"),
              "band": ("panel", "crown")},
}


# Nine storeys and up carry loggias on the street side.
RU_LOGGIA_FROM_LEVELS = 9


def ru_series(levels: int | None) -> str | None:
    """Which series a block of this many storeys is: five or fewer a
    khrushchyovka, up to ten a brezhnevka, taller a tower. None for no count."""
    if not levels:
        return None
    return "khrushchyovka" if levels <= 5 else "brezhnevka" if levels <= 10 else "tower"


def ru_band_levels(rule: str, storeys: int) -> frozenset:
    """The storeys (0 is the ground) a series' band covers."""
    if rule == "plinth":
        return frozenset({0})
    if rule == "belt":
        return frozenset(range(2, storeys, 3))
    return frozenset({0, storeys - 1, storeys - 2} if storeys > 3 else {0})   # crown


def _banded(style: dict, series: str, by_name: dict) -> dict:
    """A block style with its series' band, when the band's wall is not its own."""
    band_base, rule = RU_SERIES[series]["band"]
    entry = by_name[band_base]["exterior"] if band_base in by_name else None
    if entry is None or entry == style["exterior"]:
        return style
    return {**style, "band": {"exterior": entry, "rule": rule}}


def _roof_kits(by_name: dict, mods: bool) -> list[dict]:
    """The pitched roofs a private house may wear: the catalog's own kits, and with
    Project Russia Tiles its slate and sheet slopes on the same caps."""
    from . import catalog as C

    kits, seen = [], set()
    for style in C.HOUSE_STYLES:
        roof = style.get("roof") or {}
        key = ((roof.get("slopes") or {}).get("tiles") or {}).get("SlopeS1")
        if key and key not in seen and roof.get("peaked", True):
            seen.add(key)
            kits.append(roof)
    caps = (by_name.get("timber") or C.HOUSE_STYLES[0])["roof"].get("caps")
    for item in (getattr(C, "RUS_ROOFS", []) or []) if mods else ():
        kits.append({"slopes": item["entry"]["slopes"], "tops": item["entry"]["tops"],
                     "peaked": True, "caps": caps})
    return kits


# The gable ends of a pitched roof are the roof kit's cap tiles, drawn in one game wall's
# texture, so a house under another style's kit had a brown board gable on a brick wall. The
# caps follow the walls instead: the game wall whose texture each Project Russia wall is
# nearest to (a style built on a game wall uses its own).
RU_CAP_WALL = {"RUS_Exterior_Walls_22_000": "timber", "RUS_Exterior_Walls_22_064": "clapboard",
               "RUS_Exterior_Walls_22_112": "timber", "walls_ext6r_loz_000": "clapboard",
               "more_walls_ddd_01_072": "timber", "walls_wood_extr_loz_016": "timber",
               "more_walls_ddd_01_024": "brick",
               "RUS_Rybinsk01_024": "stucco", "RUS_Rybinsk02_090": "stucco"}


def _roofed(pool: list[dict], kits: list[dict], by_name: dict | None = None) -> list[dict]:
    """Each private-house style under three roofs, so a street is not one roof. The
    roof's gable caps are those of the game wall that looks like the house's walls."""
    out = []
    for i, style in enumerate(pool):
        base = style["name"][3:] if style["name"].startswith("ru_") else style["name"]
        donor = (by_name or {}).get(RU_CAP_WALL.get(base, base))
        for j in range(3):
            kit = kits[(i + j * 5) % len(kits)]
            if donor and donor.get("roof", {}).get("caps"):
                kit = {**kit, "caps": donor["roof"]["caps"]}
            out.append({**style, "name": f"{style['name']}_r{i}{j}", "roof": kit})
    return out


# The mod's wall pieces at a window have a hole painted in that is smaller than the game's
# window sprite, so the window spills over it. Those squares take the window-cut piece of the
# nearest-coloured game wall instead, whose hole is cut for the window.
RU_WINDOW_WALL = {_P8 + "000": "clapboard", _P8 + "032": "siding_green",
                  _P8 + "048": "siding_blue", _P8 + "064": "clapboard", _P8 + "080": "siding_pink",
                  "RUS_Walls_house_04_000": "siding_yellow", _PJ + "2_000": "siding_grey",
                  _PJ + "1_004": "siding_grey", _PJ + "2_004": "siding_grey",
                  _PJ + "1_064": "painted",
                  "more_walls_ddd_01_024": "brick", _P9 + "016": "clapboard",
                  _P9 + "056": "siding_green"}


def _vanilla_windows(wall: dict, by_name: dict, donor: dict) -> dict:
    """The mod wall's entry with its window pieces swapped for a game wall's."""
    src = by_name.get(RU_WINDOW_WALL.get(wall["name"], ""), donor)["exterior"]
    entry = dict(wall["entry"])
    tiles = dict(entry["tiles"])
    tiles.update({k: v for k, v in src["tiles"].items() if "Window" in k})
    entry["tiles"] = tiles
    return entry


def ru_house_styles(kind: str | None, levels: int | None = None) -> list[dict]:
    """The styles a Russian building of this kind is built from: "apartment" for
    a block, anything else a house. With Project Russia Tiles in use its walls
    join the pool as well. Composed once per kind and mod state. A block's
    `levels` pick its Soviet series and so its walls and band."""
    from . import catalog as C
    from .layout import _project_russia_ready

    kind = "apartment" if kind == "apartment" else "house"
    mods = bool(_project_russia_ready())
    series = ru_series(levels) if kind == "apartment" else None
    if (kind, mods, series) not in _RU_STYLES:
        by_name = {s["name"]: s for s in C.HOUSE_STYLES}
        block = kind == "apartment"
        bases = RU_SERIES[series]["bases"] if series else RU_BASES[kind]
        pool = [_russian(by_name[n], block) for n in bases if n in by_name]
        if series:
            pool = [_banded(s, series, by_name) for s in pool]
        if mods and pool:
            donor = by_name.get("panel" if block else "timber") or by_name[RU_BASES[kind][0]]
            inside = getattr(C, "RUS_INTERIOR_WALLS", []) or []
            groups = getattr(C, "RUS_EXTERIOR_WALLS", {}) or {}
            wanted = RU_MOD_WEIGHTS[series or kind]
            by_wall = {w["name"]: (g, w) for g in RU_MOD_WALLS[kind] for w in groups.get(g, ())}
            walls = [by_wall[n] for n in wanted if n in by_wall]
            for i, (group, wall) in enumerate(walls):
                style = _russian(donor, block)
                if group != "timber":
                    style.pop("shutters", None)
                style["name"] = f"ru_{wall['name']}"
                style["exterior"] = _vanilla_windows(wall, by_name, donor)
                if inside:
                    style["interior"] = inside[i % len(inside)]["entry"]
                pool.append(_banded(style, series, by_name) if series else style)
        if mods and block:      # a share of these get a Soviet mosaic (tbx.mosaic_dressing)
            pool = [{**s, "mosaic": True} for s in pool]
        if not block and pool:
            pool = _roofed(pool, _roof_kits(by_name, mods), by_name)
        _RU_STYLES[(kind, mods, series)] = pool
    return _RU_STYLES[(kind, mods, series)]


# Project Russia's church: cream walls, arched windows (RUS_Church_01, 0-3 walls,
# 16/19 windows, 10/11 door walls). The pieces are checked against the catalog's
# present sprites, so a catalog without them leaves the church as the game draws it.
_RU_CHURCH = {"West": 0, "North": 1, "NorthWest": 2, "SouthEast": 3, "WestWindow": 16,
              "NorthWindow": 19, "WestDoor": 10, "NorthDoor": 11}


def ru_church_style(base: dict) -> dict | None:
    """The game's church style with Project Russia's cream arched walls, or None."""
    from . import catalog as C
    have = set((getattr(C, "RUS_OBJECTS", {}) or {}).get("rus_church", ()))
    tiles = {k: f"RUS_Church_01_{n:03d}" for k, n in _RU_CHURCH.items()}
    if not set(tiles.values()) <= have:
        return None
    for k in range(1, 20):
        tiles[f"WestWindow{k}"] = tiles["WestWindow"]
        tiles[f"NorthWindow{k}"] = tiles["NorthWindow"]
    return {**base, "name": "ru_church", "exterior": {"category": "exterior_walls", "tiles": tiles}}


# ---------------------------------------------------------------------------
# Storeys
# ---------------------------------------------------------------------------

# Storey counts for buildings OSM says nothing about, built the Chinese way.
# A tagged building is never touched: the mapper counted the floors and that
# beats any table here. Clamped by the map's own max_levels, as everywhere.
#
# The housing these describe: the self-built house (zijianfang) is three or
# four storeys on a small footprint, often with the family's shop on the
# ground floor; the danwei and xiaoqu walk-up blocks run five to eight; a
# Chinese school or hospital is a big flat block, not a couple of storeys.
CN_DEFAULT_LEVELS = {
    "apartment": (5, 8),
    "civic": (2, 4),
    "school": (3, 5),
    "medical": (2, 5),
    "shop": (1, 2),
    "restaurant": (1, 2),
    "industrial": (1, 2),
    "military": (1, 2),
    "police": (1, 3),
    "library": (1, 3),
    "church": (1, 2),
}

# Area-weighted storey pools for untagged buildings, any region: the same
# idea Arnis (github.com/louis-e/arnis) uses for Minecraft - a kind says
# little on its own, a kind and a footprint say a lot. Entries are
# (up to this many square metres, pool of storeys, repeats are weights);
# the first band whose limit covers the footprint decides. Bands and pools
# were tuned against the ranges Arnis ships, re-based to one storey per
# level and the sizes PZ rooms want, and they degrade to the old flat ranges
# for any kind not listed.
AREA_LEVEL_TABLE = {
    None: ((120, (1, 1, 1, 2)), (300, (1, 2, 2, 3)),
           (800, (2, 2, 3, 3)), (None, (2, 3, 3, 4))),
    "apartment": ((300, (2, 3, 3, 4)), (900, (3, 4, 4, 5)),
                  (2500, (4, 5, 6, 8)), (None, (5, 7, 9, 12))),
    "shop": ((100, (1, 1, 1, 2)), (350, (1, 2, 2)), (None, (2, 2, 3))),
    "civic": ((300, (1, 2, 2)), (1200, (2, 3, 3, 4)), (None, (3, 4, 5))),
    "medical": ((600, (2, 2, 3)), (2000, (3, 4, 5)), (None, (4, 6, 8))),
    "school": ((800, (2, 2, 3)), (2500, (2, 3, 3, 4)), (None, (3, 4, 5))),
    "industrial": ((800, (1, 1)), (None, (1, 2))),
    "restaurant": ((150, (1, 1)), (400, (1, 2)), (None, (2, 2, 3))),
    "military": ((400, (1, 1)), (None, (1, 2))),
    "police": ((300, (1, 2)), (None, (2, 3))),
    "library": ((400, (1, 1, 2)), (None, (2, 2, 3))),
    "church": ((None, (1, 1)),),
    "barn": ((None, (1, 1)),),
    "shed": ((None, (1, 1)),),
    "fire": ((None, (1, 2)),),
    "fire_police": ((None, (1, 2)),),
    "stadium": ((None, (1, 2)),),
    "mall": ((None, (1, 2)),),
    "castle": ((None, (2, 3)),),
}
# Chinese housing overrides the plain-house pool: a small untagged footprint
# is a self-built house, not a bungalow - though the odd single-storey one
# survives in the older villages, so a few stay in at the bottom band.
CN_AREA_OVERRIDES = {
    None: ((150, (1, 2, 3, 3, 4)), (400, (3, 3, 4, 4)), (None, (3, 4, 4, 5))),
    "apartment": ((600, (4, 5, 6, 6)), (2000, (5, 6, 7, 8)), (None, (6, 8, 10, 12))),
    "church": ((None, (1, 2)),),
}
# British housing: a terrace or semi stands on 40-60 m2 and is two storeys,
# where the default reads a footprint that small as a bungalow. Up to 60 m2
# it is a terraced or semi-detached house (the odd three-storey town house);
# bungalows stand on the larger footprints, about one house in six there.
GB_AREA_OVERRIDES = {
    None: ((60, (2, 2, 2, 2, 2, 2, 2, 3)), (120, (1, 2, 2, 2, 2, 2)),
           (300, (2, 2, 2, 3)), (None, (2, 2, 3))),
}
# Russian housing, read off OSM `building:levels` on apartments in Magnitogorsk
# (n=443), Dolgoprudny (173) and Tomsk's centre (262), by footprint in m2:
#   about 210-290 m2: two storeys (Tomsk 71%, Dolgoprudny 2 at 290);
#   about 430-520: three;
#   about 700-930: four or five (Magnitogorsk 71% five, 17% four: the long
#     khrushchevka slab; Dolgoprudny 4 at 909, 5 at 917);
#   about 1250: nine (Dolgoprudny), with the odd twelve;
#   over 1500: the later towers, 9 to 25 (Dolgoprudny 17 at 1271, 19 at 2663).
# Tagged buildings lean tall, since towers are mapped more carefully, so the
# tall end is thinned. A house is one or two storeys (a dacha, an izba).
RU_AREA_OVERRIDES = {
    "apartment": ((450, (2, 2, 2, 3, 3, 5)),
                  (1000, (4, 5, 5, 5, 5, 5, 5, 9)),
                  (1600, (5, 5, 9, 9, 9, 12)),
                  (None, (9, 9, 12, 16, 17))),
    None: ((120, (1, 1, 2)), (None, (2, 2, 3))),
}
# Japan: compact 2-3 storey pencil/detached houses and mid-rise urban mansions.
JP_AREA_OVERRIDES = {
    "apartment": ((450, (2, 3, 3, 4)),
                  (1000, (3, 4, 5, 5)),
                  (None, (5, 6, 8, 10))),
    None: ((80, (1, 2, 2)), (160, (2, 2, 3)), (None, (2, 3, 3))),
}
# Italy: a town house or villetta is two or three storeys even on a small
# footprint, and the palazzine and condomini of a town run four to six. Not
# surveyed: set by eye from typical Italian towns, to replace the bungalows the
# default reads off a small footprint.
IT_AREA_OVERRIDES = {
    "apartment": ((600, (3, 4, 4, 5)), (None, (4, 5, 5, 6))),
    None: ((100, (1, 2, 2, 2)), (250, (2, 2, 3)), (None, (2, 3, 3))),
}
# Almaty, from OpenStreetMap (about 116,000 buildings, 4,800 with a level count
# and a measurable outline; Overpass, December 2026), by footprint in m2:
#   up to 450: 5 is the median, with 4 and 9-12 sections (new point towers);
#   450-1000: four or five, one in eight nine or taller;
#   1000-1600: long slabs, 5 in 48% and 4 in 23%, nine only 6% (Russia: half 9+);
#   over 1600: five and four, then 9-12 and the odd 16.
# Tagged buildings lean tall, so the tall end is thinned as for Russia. Houses
# are one storey (60% up to 450 m2 where tagged; five of six untagged ones
# checked by hand were one storey) or two; three is under 2%.
KZ_AREA_OVERRIDES = {
    "apartment": ((450, (2, 2, 3, 4, 5, 5, 9, 12)),
                  (1000, (3, 4, 4, 4, 5, 5, 5, 9, 12)),
                  (1600, (4, 4, 5, 5, 5, 5, 9)),
                  (None, (4, 5, 5, 5, 9, 9, 12, 16))),
    None: ((120, (1, 1, 1, 2)), (450, (1, 1, 2)), (None, (2, 2, 2, 3))),
}
_AREA_OVERRIDES = {"cn": CN_AREA_OVERRIDES, "gb": GB_AREA_OVERRIDES,
                   "ru": RU_AREA_OVERRIDES, "jp": JP_AREA_OVERRIDES,
                   "it": IT_AREA_OVERRIDES, "kz": KZ_AREA_OVERRIDES}


# ---------------------------------------------------------------------------
# Terraces and semis
# ---------------------------------------------------------------------------

# A British terraced house is 5-6 m wide; the default cuts rows at 9 m.
GB_TERRACE_FRONTAGE_M = 5.5
# British mappers tag houses building=residential or =terrace, which the kind
# table reads as flats: in Cambourne the 1,246 residential outlines had a
# median of 57 m2 (houses: 54 m2) and only 7 were over 250 m2. Up to this, and
# with no tagged third storey, they are houses.
GB_HOUSE_TAGS = {"residential", "terrace", "terraced"}
GB_HOUSE_MAX_M2 = 250.0


def british_house(special: str | None, btag: str, real_m2: float,
                  levels: int | None) -> bool:
    """Whether a building the kind table made flats is a British house."""
    return (special == "apartment" and btag in GB_HOUSE_TAGS
            and real_m2 <= GB_HOUSE_MAX_M2 and (levels is None or levels < 3))


def row_storeys(pairs, storeys: list[int], measured: list[bool]) -> dict[int, int]:
    """{house: storeys} for houses whose row says otherwise.

    `pairs` are the (a, b) houses that share a wall. A British terrace is
    mapped house by house, and each house drew its storeys on its own: one
    house in eight of a two-storey Anfield row stood a storey taller. A row
    is built to one height, so every house the mapper did not count takes
    the row's commonest height - the counted houses' where any were counted,
    the lower on a tie.
    """
    parent: dict[int, int] = {}

    def root(a: int) -> int:
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b in pairs:
        parent[root(a)] = root(b)
    rows: dict[int, list[int]] = {}
    for house in parent:
        rows.setdefault(root(house), []).append(house)
    out: dict[int, int] = {}
    for houses in rows.values():
        voters = [h for h in houses if measured[h]] or houses
        counts: dict[int, int] = {}
        for h in voters:
            counts[storeys[h]] = counts.get(storeys[h], 0) + 1
        height = min(counts, key=lambda s: (-counts[s], s))
        out.update({h: height for h in houses
                    if not measured[h] and storeys[h] != height})
    return out


# ---------------------------------------------------------------------------
# Garages and parking
# ---------------------------------------------------------------------------

# A block of lock-up garages (building=garages) is cut into one garage per
# car. A real lock-up is about 3 m wide, but a footprint is never cut narrower
# than footprint.MIN_ROOM_SIDE (5) and the layout needs as much.
GB_LOCKUP_FRONTAGE_M = 5.0
# A Russian garage cooperative's boxes are about 3.5 m across; the cut is held
# to a room's width all the same (see row_units).
RU_GARAGE_FRONTAGE_M = 3.5
# Terraced streets have no drives, so their cars stand at the kerb, along
# both sides of nearly every residential street. By road_hierarchy code
# (3 residential, 4 tertiary); the rest keep the default rates.
GB_KERBSIDE_RATES = {3: 0.85, 4: 0.5}
# An integral garage on a British house is a newer estate's detached house,
# not the street: the default puts one on 40% of houses that have room. A
# terraced or semi-detached house - any house with a party wall - has none.
GB_GARAGE_SHARE = 0.15
# Japanese urban houses rarely have US-style attached double garages.
JP_GARAGE_SHARE = 0.12


def area_level_pool(kind: str | None, area_m2: float,
                    region: str | None = None) -> tuple | None:
    """A weighted pool of storeys for this kind and footprint, or None.

    `kind` is classify_building's word (None for an ordinary house) and
    `area_m2` the real footprint - the mapper's metres, not tiles, so the
    answer holds at whatever scale the map was drawn.
    """
    for limit, pool in _AREA_OVERRIDES.get(region, {}).get(kind, ()):
        if limit is None or area_m2 <= limit:
            return pool
    for limit, pool in AREA_LEVEL_TABLE.get(kind, ()):
        if limit is None or area_m2 <= limit:
            return pool
    return None


def ru_church_dome() -> str | None:
    """The gilt onion dome with a cross (RUS_Church_01_040) when the mod is in use."""
    from . import catalog as C
    from .layout import _project_russia_ready
    name = "RUS_Church_01_040"
    have = (getattr(C, "RUS_OBJECTS", {}) or {}).get("rus_church", ())
    return name if _project_russia_ready() and name in have else None
