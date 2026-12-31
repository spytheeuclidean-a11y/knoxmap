"""The window's own housekeeping: error and problem reports, language files, setup
and health checks, the settings the page reads, Steam libraries and installing a map.
"""
from __future__ import annotations

import io
import os
import sys
import time
from pathlib import Path

from flask import Blueprint, jsonify, request, send_file

import knoxfiles
import knoxlog
import knoxpaths
from generator import osm
from knoxbuild import mapstate
from knoxbuild.settings import PRESETS, Settings

from web import common
from web.checks import (BASE_BYTES, BUILD_BASE_BYTES, BUILD_BYTES_PER_TILE,
                        BYTES_PER_TILE, RENDER_SETTINGS)
from web.common import BASE_DIR, SAFE_NAME, _json_body, _map_dir, failed, log
from web.mapfiles import _load_settings

bp = Blueprint("system", __name__)

# Room to keep free on the drive after an install, beyond the map's own files.
INSTALL_MARGIN_BYTES = 100 * 2**20


@bp.route("/api/client-error", methods=["POST"])
def api_client_error():
    """Errors in the page itself, sent by the script in static/js/app.js."""
    data = _json_body()
    if not (str(data.get("message") or "").strip()
            or str(data.get("stack") or "").strip()):
        return jsonify({"errorId": None})  # nothing to report, nothing to log
    eid = knoxlog.error_id()
    log.error("%s page error: %s\n  at %s\n%s", eid,
              str(data.get("message", ""))[:500], str(data.get("where", ""))[:300],
              str(data.get("stack", ""))[:4000])
    return jsonify({"errorId": eid})


@bp.route("/api/report")
def api_report():
    """A zip of the logs and a description of the PC, for #bug-reports."""
    log.info("problem report downloaded")
    stamp = time.strftime("%Y%m%d-%H%M")
    return send_file(io.BytesIO(knoxlog.report_zip(common.OUTPUT_DIR)), mimetype="application/zip",
                     as_attachment=True, download_name=f"KnoxMap-report-{stamp}.zip")


@bp.route("/api/report-save", methods=["POST"])
def api_report_save():
    """The same zip, saved into logs/ and shown in Explorer: the app window is
    not a browser, and has nowhere to put a download."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = knoxlog.LOG_DIR / f"KnoxMap-report-{stamp}.zip"
    knoxlog.LOG_DIR.mkdir(exist_ok=True)
    path.write_bytes(knoxlog.report_zip(common.OUTPUT_DIR))
    log.info("problem report saved: %s", path.name)
    knoxlog.open_folder(path)
    return jsonify({"name": path.name, "path": str(path)})


# ---- the window in another language ---------------------------------------------
#
# lang/english.txt lists every line the window says. Copy it to lang/<language>
# .txt, translate the right of each "=", and the language appears in the menu at
# the top - no code, no rebuild. tools/make_lang_template.py writes the English
# one from the page itself.

LANG_DIR = BASE_DIR / "lang"


def _language_strings(path: Path) -> dict:
    """The translated lines of one language file, English -> theirs."""
    out = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        english, _, theirs = line.partition(" = ") if " = " in line else line.partition("=")
        english, theirs = english.strip(), theirs.strip()
        # A line left as the English is simply not translated.
        if english and theirs and english != theirs:
            out[english] = theirs
    return out


def _language_name(path: Path) -> str:
    """What the language calls itself: a "# name: Português (Brasil)" line near the
    top, else the file's name - which cannot carry an accent or a bracket."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for _ in range(30):
                line = f.readline()
                if not line:
                    break
                if line.lower().startswith("# name:"):
                    name = line.split(":", 1)[1].strip()
                    if name:
                        return name[:40]
    except OSError:
        pass
    return path.stem[:1].upper() + path.stem[1:]


@bp.route("/api/languages")
def api_languages():
    files = sorted(LANG_DIR.glob("*.txt")) if LANG_DIR.is_dir() else []
    import knoxpaths
    return jsonify({
        "languages": [{"file": f.stem, "name": _language_name(f),
                       "lines": len(_language_strings(f))} for f in files],
        "current": knoxpaths.load_config().get("language", "english"),
        "folder": str(LANG_DIR),
    })


@bp.route("/api/language/<name>", methods=["GET", "POST"])
def api_language(name: str):
    """One language's lines, and - on POST - the one to open with next time."""
    import knoxpaths

    safe = SAFE_NAME.sub("_", name).strip("_").lower()
    path = (LANG_DIR / f"{safe}.txt")
    if safe != "english" and not path.is_file():
        return failed(f"No lang/{safe}.txt. Copy lang/english.txt and translate it.", 404)
    if request.method == "POST":
        knoxpaths.update_config({"language": safe})
        log.info("language set to %s", safe)
    return jsonify({"file": safe, "strings": _language_strings(path) if path.is_file() else {}})


@bp.route("/api/open-logs", methods=["POST"])
def api_open_logs():
    return jsonify({"opened": knoxlog.open_folder(), "folder": str(knoxlog.LOG_DIR)})


@bp.route("/api/setup-status")
def api_setup_status():
    return jsonify(_setup_report())


# The optional pieces that are a pip install away, by the id the setup report
# gives them. Nothing else may be installed through the endpoint: it runs pip
# on the player's PC, and a name the page sent would be a name anybody's page
# could send. The two ids are the report's own, so the page asks for what the
# report offered and the two cannot drift apart.
OPTIONAL_PACKAGES = {
    "overture": ("duckdb", "Fill gaps from Overture"),
    "room_solver": ("ortools", "Planned house rooms"),
}


@bp.route("/api/install-optional", methods=["POST"])
def api_install_optional():
    """Install one optional package into the Python KnoxMap is running on.

    That interpreter and not "the system": a player's KnoxMap runs from its own
    .venv (setup.sh, Setup.bat), and a package installed anywhere else is one
    the app cannot import. It used to be a line in a readiness list telling the
    player to find that Python and run pip themselves, which is where the
    report of a town with no buildings in it ended up (#86).
    """
    import importlib
    import subprocess

    wanted = str(_json_body().get("id") or "")
    if wanted not in OPTIONAL_PACKAGES:
        return jsonify({"error": f"{wanted!r} is not an optional package KnoxMap installs."}), 400
    package, what = OPTIONAL_PACKAGES[wanted]
    log.info("installing %s for %s with %s", package, what, sys.executable)
    try:
        done = subprocess.run([sys.executable, "-m", "pip", "install",
                               "--disable-pip-version-check", package],
                              capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return failed(f"Installing {package} took longer than ten minutes. Check the "
                      "internet connection and try again.", 504)
    except OSError as exc:
        return failed(f"Could not run pip to install {package}: {exc}", 500, exc)
    if done.returncode != 0:
        tail = [line for line in (done.stderr or done.stdout or "").splitlines()
                if line.strip()][-4:]
        return failed(f"pip could not install {package}: " + " / ".join(tail), 500)
    importlib.invalidate_caches()
    try:
        importlib.import_module(package)
        ready = True
    except Exception as exc:  # noqa: BLE001 - installed and unimportable is worth saying
        log.warning("%s installed but does not import: %s", package, exc)
        ready = False
    log.info("installed %s for %s (importable: %s)", package, what, ready)
    return jsonify({"id": wanted, "package": package, "ready": ready})


def _setup_report() -> dict:
    """What is installed, so the page can say exactly what is missing.

    Drawing terrain needs nothing but this app. Buildings need nothing more.
    Compiling needs the map tools and the patched compiler, and the tools need
    tile artwork extracted from the player's own game. Each gap says how to
    close it, instead of a compile failing later with a message about a
    missing executable.
    """
    import knoxpaths

    tools = knoxpaths.mapping_tools_dir()
    cli = knoxpaths.worlded_cli()
    game = knoxpaths.pz_install_dir()
    setup = knoxpaths.setup_command()
    tiles = 0
    if tools and (tools / "Tiles" / "2x").is_dir():
        tiles = sum(1 for _ in (tools / "Tiles" / "2x").glob("*.png"))
    checks = [
        {"id": "tools", "ok": bool(tools), "label": "PZ Mapping Tools",
         "fix": f"Run {setup} to download them."},
        {"id": "compiler", "ok": bool(cli), "label": "Patched map compiler",
         "fix": f"Run {setup}, or compile by hand with Open in WorldEd."},
        {"id": "game", "ok": bool(game), "label": "Project Zomboid install",
         "fix": ("Put the folder your Steam games are in under Edit, Steam "
                 f"libraries - the game's own folder works too - or run {setup} and "
                 "paste the path when it asks."
                 + (" On a Mac the game lives inside ProjectZomboid.app; that "
                    "path is fine, and so is anything above it."
                    if sys.platform == "darwin" else "")
                 + f" If it is not installed yet, install it and run {setup} again.")},
        {"id": "build42", "ok": knoxpaths.is_build42(game),
         "label": "Project Zomboid Build 42",
         "fix": "Your game looks like Build 41. In Steam choose the Build 42 "
                "(unstable) branch under Properties > Betas."},
        # A 32-bit Python can only use about 2 GB, and a town-sized map needs
        # more: it fails part-way through with "MemoryError".
        {"id": "python64", "ok": sys.maxsize > 2 ** 32, "label": "64-bit Python",
         "fix": "KnoxMap is running 32-bit Python, which can only use about 2 GB of "
                "memory, so anything past a few square kilometres fails. Close KnoxMap "
                f"and run {setup} again: it fetches a 64-bit Python."},
        {"id": "python_library", "ok": not _missing_from_python(),
         "label": "Python's own library",
         "fix": ("This Python is missing "
                 + ", ".join(_missing_from_python()[:3])
                 + ", which comes with Python itself and cannot be installed "
                 "with pip - something has trimmed or removed part of it, "
                 "which antivirus software sometimes does. Close KnoxMap, "
                 "delete the .venv folder beside it (and .python if there is "
                 f"one), then run {setup} again to build a fresh one. If it "
                 "keeps happening, install Python from python.org and run "
                 "Setup once more.")},
        {"id": "tiles", "ok": tiles >= 400, "label": "Tile artwork from your game",
         "fix": f"Run {setup} to extract it from your install."},
        # Added to the tools after KnoxMap 1.0's first setups: without them a
        # compile still works but lays no kerbs or road markings, silently.
        {"id": "road_rules", "ok": knoxpaths.road_rules_ok(tools),
         "label": "Kerbs and road markings",
         "fix": f"Run {setup} again to add them to the map tools."},
        # Likewise the big trees, and the tree sizes beside them: without
        # these rules a map still builds, and its woods are undergrowth.
        {"id": "tree_rules", "ok": knoxpaths.tree_rules_ok(tools),
         "label": "Big trees",
         "fix": f"Run {setup} again to add them to the map tools."},
    ]
    # Off Windows the compiler is either one built for this system - what
    # Setup fetches on Linux, and nothing else is needed for it - or the
    # Windows build through Wine, which a PC playing Project Zomboid through
    # Proton already has, though not always on the path. Everything but
    # Compile works either way.
    if os.name != "nt":
        checks.append(
            {"id": "wine", "ok": knoxpaths.tools_runnable(),
             "label": "A map compiler that runs here",
             "fix": f"Run {setup} again to fetch the compiler built for this system. "
                    "If there is none for it, the map tools' Windows build needs Wine: "
                    "install it with your package manager (apt install wine, pacman -S "
                    "wine, dnf install wine), or set KNOXMAP_WINE to the build you want "
                    "used. Everything except Compile works without either."})
    from generator.roadgraph import rustsearch
    optional = [
        # Not needed to make a map, but without it the road layout that squares
        # built-up streets is about a hundred times slower: hours, or days on a city.
        {"id": "road_router", "ok": rustsearch.available(),
         "label": "Fast road router (knoxroute)",
         "fix": "Without it, Road layout's \"Vanilla curves, built-up streets square\" "
                "routes roads about a hundred times slower. Update KnoxMap to a release "
                "that includes knoxroute, or build it: cargo build --release in "
                "rust/knoxroute. The other road layouts don't need it."},
        {"id": "elevators", "ok": knoxpaths.elevators_mod_installed(),
         "label": "Elevators mod (optional)",
         "fix": "Subscribe to it on the Steam Workshop for working lifts in tall buildings."},
        {"id": "spawn_selector", "ok": knoxpaths.spawn_selector_installed(),
         "label": "Spawn Selector mod (optional)",
         "fix": "Subscribe to it on the Steam Workshop to start at any landmark of your map."},
        {"id": "overture", "ok": _overture_ready(),
         "label": "Overture Maps data (optional)",
         "fix": "Needed only for Fill gaps from Overture, which adds the buildings "
                "OpenStreetMap has not got. Install DuckDB into the Python inside "
                "KnoxMap's own .venv folder: python -m pip install duckdb. Worth it "
                "where your town is half missing from OSM; nothing else needs it."},
        {"id": "room_solver", "ok": _ortools_ready(),
         "label": "OR-Tools solver",
         "fix": "Setup installs it: Planned house rooms and the British layout's gardens, "
                "shops and pubs use it. If it is missing, install it into the Python inside "
                "KnoxMap's own .venv folder: python -m pip install ortools."},
        {"id": "erikas_tiles", "ok": knoxpaths.erikas_tiles_ready(),
         "label": "Erika's Tiles (optional)",
         "fix": f"Subscribe to it on the Steam Workshop and run {setup} again for glass shop "
                "fronts and signs, street signs, and far more varied pictures, posters and "
                "plants. Maps made with it require it."},
        {"id": "melos_tiles", "ok": knoxpaths.melos_tiles_ready(),
         "label": "Melos Tiles (optional)",
         "fix": f"Subscribe to Melos Tiles for Miles (2879745353) on the Steam Workshop and run "
                f"{setup} again for hundreds more paintings, plants, shelves, shop fronts and "
                "signs alongside Erika's Tiles. Maps made with it require it."},
        {"id": "project_russia_tiles",
         "ok": knoxpaths.project_russia_ready() and not knoxpaths.project_russia_shim_needed(),
         "label": "Project Russia Tiles (optional)",
         "fix": f"Subscribe to Project Russia Tiles ({knoxpaths.PROJECT_RUSSIA_WORKSHOP_ID}) on "
                f"the Steam Workshop and run {setup} again for Russian panel/brick blocks, "
                "shops, churches and props. Russian maps made with it require it."},
    ]
    return {"ready": all(c["ok"] for c in checks), "checks": checks,
            "optional": optional, "setupCommand": setup,
            "mods_dir": str(knoxpaths.zomboid_user_dir() / "mods")}


def _resources() -> dict:
    """What this PC can hold, in the units the window plans maps in.

    The areas are what fits at 1 m a tile with 80% of the memory that is free
    right now, using the same per-tile figures the warnings do; the real limit
    moves with whatever else is open.
    """
    import shutil

    from tools.compile_map import default_workers

    out: dict = {"cores": os.cpu_count() or 0, "python64": sys.maxsize > 2 ** 32,
                 "compileWorkers": default_workers()}
    status = knoxlog.memory_status()
    if status:
        total, free, room = status
        usable = min(free, room) * 0.8
        out.update(ramTotalGB=round(total / 1e9, 1), ramFreeGB=round(free / 1e9, 1),
                   drawKm2=max(0, round((usable - BASE_BYTES) / BYTES_PER_TILE / 1e6)),
                   buildKm2=max(0, round((usable - BUILD_BASE_BYTES)
                                         / BUILD_BYTES_PER_TILE / 1e6)))
    try:
        out["diskFreeGB"] = round(shutil.disk_usage(common.OUTPUT_DIR).free / 1e9, 1)
    except OSError:
        pass
    return out


@bp.route("/api/health")
def api_health():
    """The setup checks, what the PC can hold, and (when asked) whether the
    OpenStreetMap servers are answering. The last is a network round trip, so
    only `?network=1` makes it."""
    report = _setup_report()
    report["resources"] = _resources()
    if request.args.get("network") == "1":
        from concurrent import futures

        def one(endpoint: str) -> dict:
            t0 = time.time()
            ok = osm._probe(endpoint, 40.0, -74.0)
            return {"host": endpoint.split("/")[2], "ok": ok,
                    "seconds": round(time.time() - t0, 1)}

        with futures.ThreadPoolExecutor(max_workers=len(osm.OVERPASS_ENDPOINTS)) as pool:
            report["overpass"] = list(pool.map(one, osm.OVERPASS_ENDPOINTS))
    return jsonify(report)


@bp.route("/api/steam-libraries", methods=["GET", "POST"])
def api_steam_libraries():
    """The Steam libraries KnoxMap looks in for the game and Workshop mods:
    found on their own, plus the drives or folders the player chose."""
    import knoxpaths

    if request.method == "POST":
        sent = _json_body().get("folders")
        folders = [str(f).strip().strip('"')
                   for f in (sent if isinstance(sent, (list, tuple)) else [])
                   if str(f).strip()]
        bad = [f for f in folders if not knoxpaths.library_of(f)]
        if bad:
            return jsonify({"error": f"No Steam library found in {', '.join(bad)}. Name the drive "
                                     "(E:) or the folder that holds steamapps."}), 400
        knoxpaths.save_steam_folders(folders)
        log.info("steam folders chosen: %s", folders)
    return jsonify({"libraries": knoxpaths.steam_libraries_found(),
                    "chosen": knoxpaths.load_config().get("steam_folders", []),
                    "game": str(knoxpaths.pz_install_dir() or "")})


@bp.route("/api/zomboid-folder", methods=["GET", "POST"])
def api_zomboid_folder():
    """The Zomboid folder maps are installed into (its mods folder). An empty
    folder in a POST goes back to the default, ~/Zomboid."""
    import knoxpaths

    if request.method == "POST":
        folder = str(_json_body().get("folder") or "").strip().strip('"')
        if folder:
            try:
                (Path(folder).expanduser() / "mods").mkdir(parents=True, exist_ok=True)
            except OSError as e:
                return jsonify({"error": f"Cannot use {folder}: {e}"}), 400
        knoxpaths.update_config({"zomboid_dir": folder})
        log.info("zomboid folder chosen: %s", folder or "(default)")
    return jsonify({"folder": str(knoxpaths.zomboid_user_dir()),
                    "mods": str(knoxpaths.zomboid_user_dir() / "mods"),
                    "chosen": bool(knoxpaths.load_config().get("zomboid_dir"))})


# Parts of Python itself that KnoxMap cannot do without: the .tbx and paper
# map readers (xml), the compressed download beside each map (zlib), the
# release downloads (ssl, zipfile, tarfile, hashlib) and the Windows folder
# lookups (ctypes). pip cannot put any of them back - they come with Python -
# so a copy that is missing one has to be mended or replaced, and saying
# which one it is turns "No module named 'xml.etree.ElementTree'" halfway
# through a build into something a person can act on.
NEEDED_FROM_PYTHON = ("xml.etree.ElementTree", "xml.sax.saxutils", "zlib",
                      "hashlib", "zipfile", "tarfile", "struct", "socket",
                      "ssl", "ctypes", "unicodedata")


def _missing_from_python() -> list[str]:
    """Which of them this Python cannot import, in the order above."""
    import importlib.util

    missing = []
    for name in NEEDED_FROM_PYTHON:
        try:
            if importlib.util.find_spec(name) is None:
                missing.append(name)
        except (ImportError, ValueError):
            missing.append(name)
    return missing


def _overture_ready() -> bool:
    """Whether gap-filling from Overture can run here. Kept off the import
    path: the check is one import and the window asks for it on every poll."""
    try:
        from generator import overture
        return overture.available()
    except Exception:  # noqa: BLE001 - a broken optional extra is just absent
        return False


def _ortools_ready() -> bool:
    """Whether the room solver (Settings.room_solver) can run here."""
    import importlib.util
    try:
        return importlib.util.find_spec("ortools") is not None
    except (ImportError, ValueError):
        return False


@bp.route("/api/settings")
def api_settings():
    """The knobs, their limits, and the presets - so the page is not a
    hard-coded copy of them that drifts out of step."""
    from knoxbuild.settings import LIMITS, BUILDING_ALIGNMENT_OPTIONS

    map_dir = _map_dir(request.args.get("map", ""))
    current = _load_settings(map_dir) if map_dir else Settings()
    from dataclasses import fields

    return jsonify({
        "current": current.to_dict(),
        "defaults": Settings().to_dict(),
        # Which of them need the map drawing again, rather than only the
        # buildings laying out again.
        "renderKeys": RENDER_SETTINGS,
        # JSON writes 1.0 as 1, so the page cannot tell a float whose default
        # happens to be whole from an int - and a woodland slider built as an
        # integer can only reach 0, 1, 2 or 3. Say which is which.
        "types": {f.name: ("enum" if f.name in (
                              "building_alignment", "arch_style", "project_russia_tiles", "height_mix",
                              "landcover", "elevation", "hospitals", "winter_look",
                              "apartment_layout", "apartment_ground_floor", "gun_counter",
                              "firearms_policy")
                           else "text" if f.name in ("region_override", "building_mix", "loot_overrides")
                           else "int" if f.type in (int, "int") else "float")
                  for f in fields(Settings)},
        "options": {
            "building_alignment": [
                [value, value.capitalize()]
                for value in BUILDING_ALIGNMENT_OPTIONS],
            "arch_style": [["auto", "Auto"], ["cn", "Chinese"], ["off", "Default"]],
            "project_russia_tiles": [["auto", "Auto"], ["on", "On"], ["off", "Off"]],
            "apartment_layout": [["classic", "Classic"], ["auto", "Auto"],
                                 ["landing", "Landing"], ["corridor", "Corridor"]],
            "apartment_stair_balcony": [[2, "Auto"], [0, "Off"], [1, "On"]],
            "apartment_ground_floor": [["auto", "Auto"],
                                       ["residential", "Residential"],
                                       ["mixed", "Mixed use"]],
            "straight_roads": [[0, "As mapped"], [5, "Vanilla 45° grid"],
                               [4, "Knox County straight"],
                               [2, "Vanilla curves"], [3, "Vanilla curves, built-up streets square"]],
            "fill_frontage": [[0, "Off"],
                              [1, "Fill gaps and extend row ends"],
                              [2, "Fill gaps between buildings only"]],
            "height_mix": [["auto", "As the place is"],
                           ["low", "Mostly low, a few taller"],
                           ["middle", "Mostly middling"],
                           ["tall", "Mostly tall, a few smaller"],
                           ["even", "Every height equally"]],
            "gun_counter": [["off", "Off"],
                            ["ammunition", "Ammunition (cabinets only)"],
                            ["long_guns", "Rifles and shotguns (glass), ammunition (cabinets)"],
                            ["everything", "Everything, with handguns"]],
            "firearms_policy": [["auto", "Auto (US gun counters only)"],
                                ["realistic", "Realistic for region (less guns outside US)"],
                                ["vanilla", "Vanilla PZ / Kentucky (worldwide)"],
                                ["scarce", "Scarce / melee focus (x0.25, no counters)"],
                                ["armed", "Armed / heavy (x2.0, worldwide)"]],
            # Enrichment layers (knoxdata/).
            "landcover": [["worldcover", "ESA WorldCover"],
                          ["osm", "OpenStreetMap only"], ["off", "Off"]],
            "elevation": [["3dep", "USGS 3DEP"], ["flat", "Flat"]],
            "hospitals": [["hifld", "HIFLD"],
                          ["osm", "OpenStreetMap only"], ["off", "Off"]],
            "winter_look": [["auto", "Auto"], ["on", "On"], ["off", "Off"]],
        },
        "limits": {k: list(v) for k, v in LIMITS.items()},
        "presets": {name: s.to_dict() for name, s in PRESETS.items()},
    })


@bp.route("/api/region")
def api_region():
    """The region (knoxbuild/regional.py) Build would take this place for: the open map's, by what
    was recorded and named on it, or, when the area drawn is another one, that area's."""
    from knoxbuild import regional

    sides = ("south", "west", "north", "east")
    try:
        box = {side: float(request.args[side]) for side in sides}
    except (KeyError, ValueError):
        box = None
    map_dir = _map_dir(request.args.get("map", ""))
    info = knoxfiles.read(str(map_dir / f"{map_dir.name}_info.json"), "what the map is", default={}) if map_dir else {}
    made = (info or {}).get("bbox") or {}
    def _region_payload(region_code):
        return jsonify({
            "region": region_code,
            "projectRussiaReady": bool(knoxpaths.project_russia_ready()),
            "projectRussiaShimNeeded": bool(knoxpaths.project_russia_shim_needed()),
            "projectRussiaInstalled": bool(knoxpaths.project_russia_media() is not None),
        })

    if made and (box is None or all(abs(box[side] - made[side]) < 1e-4 for side in sides)):
        geo = knoxfiles.read(str(map_dir / f"{map_dir.name}_buildings.geojson"), "the buildings", default={})
        return _region_payload(regional.detect_region(
            geo or {}, made, regional.map_country(str(map_dir), map_dir.name)))
    if box is None:
        return _region_payload(None)
    return _region_payload(regional.detect_region({}, box, _country_here(box)))


def _country_here(box: dict) -> str | None:
    """The country Generate would record for this area, if its list is here: nothing is
    downloaded for an area still being drawn."""
    from knoxdata import cache, natural_earth
    if not cache.fresh(natural_earth._file("countries"), natural_earth.TTL_DAYS):
        return None
    found = natural_earth.country_at((box["south"] + box["north"]) / 2, (box["west"] + box["east"]) / 2)
    return (found or {}).get("iso") or None


@bp.route("/api/servers")
def api_servers():
    """The dedicated servers on this PC, so the window can offer them.

    A server is a <name>.ini in Zomboid/Server. `save` says a world has
    already been played there, which is the one thing about adding a map to
    a server that cannot be undone.
    """
    from knoxbuild import serverconf

    try:
        return jsonify({"servers": serverconf.servers(),
                        "folder": str(serverconf.server_dir())})
    except OSError as exc:
        return failed(f"The server folder could not be read: {exc}", 500, exc)


@bp.route("/api/server-setup", methods=["POST"])
def api_server_setup():
    """Put an installed map on one of those servers.

    The mod already ships a SERVER SETUP.txt saying what to add; people get
    it wrong anyway, because the editing is the hard part. Adding one mod to
    a line of forty without dropping a semicolon, putting the map at the
    front of Map= while leaving Muldraugh at the back, and naming the spawn
    regions file for the server rather than the map - which is why players
    spawn in Muldraugh and nobody knows why (knoxbuild/serverconf.py).
    """
    from knoxbuild import serverconf
    from tools import make_map_mod

    data = _json_body()
    map_dir = _map_dir(data.get("mapName", ""))
    if map_dir is None:
        return jsonify({"error": "Unknown map."}), 404
    server = str(data.get("server") or "").strip()
    if not server or any(c in server for c in r'\/:*?"<>|'):
        return jsonify({"error": "Which server? Give the name of one of the "
                                 ".ini files in Zomboid/Server."}), 400

    rec = mapstate.installed(str(map_dir)) or {}
    if not rec.get("modId"):
        return jsonify({"error": "Install this map first: a server needs the "
                                 "mod it is going to load."}), 400
    title = str(rec.get("title") or map_dir.name)
    mod_id = str(rec["modId"])
    folder = make_map_mod.folder_name(title, mod_id)

    from knoxbuild import placement as _placement
    standalone = bool(_placement.standalone(str(map_dir)))
    extra, workshop = [], []
    if rec.get("needsErika") or _mod_uses_erika(rec.get("modRoot")):
        extra.append(knoxpaths.ERIKAS_TILES_MOD_ID)
        workshop.append(knoxpaths.ERIKAS_TILES_WORKSHOP_ID)
    if rec.get("needsMelos") or _mod_uses_melos(rec.get("modRoot")):
        extra.append(knoxpaths.MELOS_TILES_MOD_ID)
        workshop.append(knoxpaths.MELOS_TILES_WORKSHOP_ID)
    if _mod_uses_russia(rec.get("modRoot")):
        extra.append(knoxpaths.PROJECT_RUSSIA_MOD_ID)
        workshop.append(knoxpaths.PROJECT_RUSSIA_WORKSHOP_ID)
    if _mod_requires_airport(rec.get("modRoot")):
        for req_mod, req_wid in knoxpaths.AIRPORT_REQUIRED_MODS:
            extra.append(req_mod)
            workshop.append(req_wid)
    try:
        report = serverconf.apply(server, mod_id, folder, title=title,
                                  standalone=standalone, extra_mods=extra,
                                  workshop=workshop)
    except FileNotFoundError as exc:
        return jsonify({"error": str(exc)}), 404
    except OSError as exc:
        return failed(f"The server's files could not be written: {exc}", 500, exc)
    log.info("server setup %s on %s: %s", map_dir.name, server,
             "; ".join(report["changed"]) or "nothing to change")
    return jsonify(report)


def _mod_requires_airport(mod_root) -> bool:
    """Whether the installed mod's mod.info requires the Wingsmith aircraft mods."""
    from pathlib import Path

    if not mod_root:
        return False
    want = {m for m, _w in knoxpaths.AIRPORT_REQUIRED_MODS}
    try:
        info = Path(str(mod_root)) / "mod.info"
        if not info.is_file():
            return False
        for line in info.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.lower().startswith("require="):
                reqs = {p.strip().lstrip("\\") for p in line.split("=", 1)[1].split(",")}
                if reqs & want:
                    return True
    except OSError:
        return False
    return False


def _mod_uses_erika(mod_root) -> bool:
    """Whether the installed mod's cells carry Erika's tiles, read from the
    mod rather than remembered: a map installed by an older version has no
    note of it either way."""
    return _mod_uses_tile_prefix(mod_root, b"_erika_")


def _mod_uses_melos(mod_root) -> bool:
    """Whether the installed mod's cells carry Melos tiles."""
    return _mod_uses_tile_prefix(mod_root, b"melos_tiles_")


def _mod_uses_russia(mod_root) -> bool:
    """Whether the installed mod's cells carry Project Russia tiles."""
    from knoxbuild.catalog import uses_project_russia
    return _mod_uses_tile_prefix(mod_root, uses_project_russia)


def _mod_uses_tile_prefix(mod_root, prefix) -> bool:
    """`prefix` is bytes to find in a lot header, or a predicate on its bytes."""
    from pathlib import Path

    if not mod_root:
        return False
    found = prefix if callable(prefix) else (lambda data: prefix in data)
    try:
        for header in Path(str(mod_root)).rglob("*.lotheader"):
            if found(header.read_bytes()):
                return True
    except OSError:
        return False
    return False


@bp.route("/api/forest-preview")
def api_forest_preview():
    """A sample of forest drawn with these forest settings, for the sliders."""
    import math

    from generator.rendering.forest_preview import preview_png
    from knoxbuild.settings import LIMITS

    defaults = Settings()

    def value(key):
        default = float(getattr(defaults, key))
        try:
            v = float(request.args.get(key, default))
        except (TypeError, ValueError):
            v = default
        if not math.isfinite(v):
            v = default
        lo, hi = LIMITS[key]
        return min(max(v, lo), hi)

    from generator.rendering.forest_params import FIELD_FOR_SETTING, ForestParams

    whole = {"forest_seed", "forest_stand_m", "forest_edge_m", "forest_house_clearing_m"}
    params = ForestParams(**{
        field: (int(round(value(key))) if key in whole else round(value(key), 2))
        for key, field in FIELD_FOR_SETTING.items()})
    png = preview_png(round(value("tree_density"), 2), round(value("forest_density"), 2),
                      params)
    return send_file(io.BytesIO(png), mimetype="image/png", max_age=3600)

@bp.route("/api/install", methods=["POST"])
def api_install():
    """Package the compiled map into ~/Zomboid/mods."""
    from knoxbuild import placement as P
    from tools import make_map_mod

    data = _json_body()
    map_dir = _map_dir(data.get("mapName", ""))
    if map_dir is None:
        return jsonify({"error": "Unknown map."}), 404
    from web.jobs import _COMPILE
    if _COMPILE.get(map_dir.name, {}).get("state") in ("running", "stopping"):
        # The copy would take whatever cells the compile has written so far.
        return jsonify({"error": "This map is still compiling. Wait for it to finish, "
                                 "then install."}), 409
    # A map moved since it was compiled would ship cells named for where it
    # used to be and a paper map pointing where it is now, which is a map the
    # game loads as two halves of different places.
    where = P.saved(str(map_dir)) or P.project_origin(str(map_dir), map_dir.name)
    if not P.lots_match(str(map_dir), where):
        return jsonify({"error": "This map has been moved since it was last "
                                 "compiled. Compile it again, then install."}), 400
    # Both end up in folder names and mod.info, so they are text of a sane
    # length whatever the page sent.
    raw_title, raw_id = data.get("title"), data.get("modId")
    # An update names neither: it goes back in as what is installed now.
    before = mapstate.installed(str(map_dir)) or {}
    raw_title = raw_title or before.get("title")
    raw_id = raw_id or before.get("modId")
    title = (raw_title if isinstance(raw_title, str) and raw_title.strip()
             else map_dir.name).strip()[:80]
    mod_id = SAFE_NAME.sub("_", raw_id if isinstance(raw_id, str) and raw_id.strip()
                           else map_dir.name).strip("_")[:60] or map_dir.name[:60]
    # The mod takes about as much room as the cells it copies. Say so before
    # the copy starts, rather than fail part-way with the drive full. An old
    # copy being replaced is not counted: that is the conservative side.
    mods_dir = make_map_mod.default_mods_dir()
    need = make_map_mod.install_size(str(map_dir))
    free = make_map_mod.free_bytes(mods_dir)
    if free < need + INSTALL_MARGIN_BYTES:
        return jsonify({"error": f"Not enough room in {mods_dir} for this map: it needs about "
                                 f"{need // 2**20} MB and {free // 2**20} MB is free. Choose a "
                                 "folder with more room under Where maps are installed, or free "
                                 "some space."}), 400
    # The copy is the long part - a city is gigabytes - so the window can
    # follow it on /api/progress like the other steps, instead of a greyed-out
    # button and nothing else until it was over.
    from web.jobs import _set_progress
    t0 = time.time()
    _set_progress(map_dir.name, stage="install", done=0, total=0)
    try:
        mod_root, n_cells, extras = make_map_mod.package(
            str(map_dir), title, mod_id,
            on_progress=lambda done, total: _set_progress(
                map_dir.name, stage="install", done=done, total=total))
    except FileNotFoundError as exc:
        _set_progress(map_dir.name, stage="install-failed")
        return failed(str(exc), 400, exc)
    except Exception as exc:
        _set_progress(map_dir.name, stage="install-failed")
        return failed(f"Install failed: {exc}", 500, exc)
    _set_progress(map_dir.name, stage="installed")
    mapstate.stamp(str(map_dir), "install", took=time.time() - t0)
    mapstate.record_install(str(map_dir), str(mod_root), mod_id, title)
    log.info("install %s: %d cells as %s, extras %s", map_dir.name, n_cells, mod_id, extras)
    # The in-game map (M) is drawn from worldmap.xml.bin and nothing else: Build
    # 42 cannot read the XML (knoxbuild/worldmap_bin.py). A map without it still
    # plays, so the install succeeds - the page says the map will be blank, which
    # is the one symptom a player cannot tell from a broken map.
    paper_map = os.path.exists(os.path.join(
        str(mod_root), "common", "media", "maps",
        make_map_mod.folder_name(title, mod_id), "worldmap.xml.bin"))
    if not paper_map:
        log.warning("install %s: no worldmap.xml.bin, so the in-game map will be blank",
                    map_dir.name)
    return jsonify({"modRoot": str(mod_root), "cells": n_cells,
                    "extras": extras, "modId": mod_id, "title": title,
                    "paperMap": paper_map})


@bp.route("/api/uninstall", methods=["POST"])
def api_uninstall():
    """Take an installed map out of the game's mods folder. Only the mod folder
    KnoxMap installed this map into is removed; the map's own files and the
    player's saves are left alone."""
    from tools import make_map_mod

    map_dir = _map_dir(_json_body().get("mapName", ""))
    if map_dir is None:
        return jsonify({"error": "Unknown map."}), 404
    rec = mapstate.installed(str(map_dir))
    if rec is None:
        return jsonify({"error": "This map is not installed."}), 404
    mod_root = Path(rec["modRoot"]).resolve()
    # Checked again here, not just trusted from the record: a folder that is
    # not a KnoxMap mod is never deleted, whatever the record says.
    try:
        info = (mod_root / "mod.info").read_text(encoding="utf-8", errors="replace")
    except OSError:
        info = ""
    if mod_root.parent.name != "mods" or "generated from real-world map data with KnoxMap" not in info:
        return jsonify({"error": f"{mod_root} does not look like a KnoxMap map, so it was "
                                 "left alone."}), 400
    try:
        make_map_mod._clear_folder(str(mod_root))
    except RuntimeError as exc:
        return failed(str(exc), 500, exc)
    mapstate.forget_install(str(map_dir))
    log.info("uninstall %s: removed %s", map_dir.name, mod_root)
    return jsonify({"removed": str(mod_root)})


@bp.route("/api/workshop-check")
def api_workshop_check():
    """Is the installed map fit to publish? Reads the mod folder and uploads
    nothing; see tools/workshop_check.py."""
    from tools import make_map_mod, workshop_check

    mod_id = SAFE_NAME.sub("_", request.args.get("modId", "")).strip("_")[:60]
    if not mod_id:
        return jsonify({"error": "Give the mod id."}), 400
    map_dir = _map_dir(request.args.get("map", ""))
    results = workshop_check.check(os.path.join(make_map_mod.default_mods_dir(), mod_id),
                                   str(map_dir) if map_dir else None)
    return jsonify({"results": results, **workshop_check.summary(results)})


@bp.route("/api/loot/catalog")
def api_loot_catalog():
    """Return Project Zomboid's ProceduralDistributions catalog grouped by POI category."""
    from knoxbuild import loot_catalog

    force = request.args.get("refresh") in ("1", "true", "yes")
    return jsonify(loot_catalog.load_catalog(force=force))
