"""KnoxMap setup: everything a fresh PC needs, in one go.

    Setup.bat           (or: python knoxmap_setup.py)

Safe to run again at any time; every step checks first and skips what is
already done. What it does:

1. Downloads PZ Mapping Tools (the community map editor, GPL) into vendor/.
2. Downloads the patched PZWorldEd_cli.exe that lets KnoxMap compile maps
   without clicking through WorldEd's menus, and checks its fingerprint.
3. Finds your Project Zomboid install and extracts the tile artwork the map
   tools need from *your own copy of the game*. Game artwork is never
   downloaded or redistributed - it only ever comes from your install.
4. Adjusts the tool configuration for Build 42 and points it at this PC's
   folders.

Nothing is installed outside this folder, and nothing needs admin rights.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

import knoxpaths  # noqa: E402

# The exact PZ Mapping Tools release the patched compiler was built from. The
# compiler links against this release's Qt and editor libraries, so the two
# are pinned together rather than following "latest".
# The map tools are somebody else's release, and they retag rather than add:
# the build KnoxMap was pinned to (43.00B260909) stopped existing, so Setup
# 404ed for everybody installing KnoxMap, the tools never arrived, and the
# compile then fell over on their absence. The latest release is asked for
# first and this is only the fallback for a machine that cannot reach the
# API - so a retag upstream costs nobody an install again.
TOOLS_REPO = "Unjammer/PZ_Mapping_Tools"
TOOLS_RELEASE = "43.00B261111"
TOOLS_URL = ("https://github.com/Unjammer/PZ_Mapping_Tools/releases/download/"
             "43.00B261111/PZ_Mapping_Tools_build20261111d.zip")

REPO = "spytheeuclidean-a11y/knoxmap"
CLI_URL = (f"https://github.com/{REPO}/releases/download/"
           "worlded-cli-20260909f/PZWorldEd_cli.exe")
CLI_SHA256 = "dbae186f1f1f541decd123604ec9fc822d930f8f7c1ec8b17c1b89874628f3e2"

# The same compiler built for Linux, from the same source at the same commit,
# so that making a map there does not go through Wine at all. Upstream
# publishes Windows binaries only, so this one is KnoxMap's: it carries its
# own Qt and its complete source (.github/workflows/worlded-linux.yml).
CLI_LINUX_URL = (f"https://github.com/{REPO}/releases/download/"
                 "worlded-cli-linux-20260909f/PZWorldEd_cli-linux-x86_64.tar.gz")
CLI_LINUX_SHA256 = "9ef88e23cb58e3fe3e1f9b5d901244b59203ec15d1a456f9f5e16d33164bf3af"

USER_AGENT = f"KnoxMap-setup (+https://github.com/{REPO})"

# What this run could not do. The exit code says whether it is empty, because
# a run that says "Setup complete" must leave nothing for the window's setup
# card to complain about, and Setup.bat turns a non-zero exit into "Setup
# stopped with an error" instead of a window that lies. Only things that
# damage nothing - a rule file that could not be written yet - go here: the app
# still draws terrain and builds houses without them.
PROBLEMS: list[str] = []


def note_problem(text: str) -> None:
    PROBLEMS.append(text)
    say(f"      {text}")


def say(msg: str = "") -> None:
    print(msg, flush=True)


def step(n: int, title: str) -> None:
    say()
    say(f"[{n}/5] {title}")


_OTHER_OS_MARKERS = ("macos", "darwin", "osx", "linux", "-mac", "_mac")


def _pick_tools_asset(assets: list[dict]) -> dict | None:
    """Choose the Windows archive from a PZ Mapping Tools release's assets.

    Upstream publishes macOS and Linux zips alongside the Windows build, and
    the macOS archive can sort first in the GitHub API response.
    """
    candidates = []
    for asset in assets:
        name = (asset.get("name") or "").lower()
        if (name.endswith(".zip") and asset.get("browser_download_url")
                and not any(marker in name for marker in _OTHER_OS_MARKERS)):
            candidates.append(asset)
    win = [a for a in candidates if "win" in (a.get("name") or "").lower()]
    if len(win) == 1:
        return win[0]
    if len(candidates) == 1:
        return candidates[0]
    return None


def latest_tools() -> tuple[str, str, str]:
    """(url, release name, GitHub's "sha256:..." digest or "") of the newest
    map tools, or the pinned ones.

    Anything at all going wrong here - offline, rate limited, the release
    with no zip in it - falls back to the pinned build rather than stopping
    Setup, because a version that is merely old still installs.
    """
    import requests

    try:
        r = requests.get(f"https://api.github.com/repos/{TOOLS_REPO}/releases/latest",
                         headers={"User-Agent": USER_AGENT}, timeout=30)
        r.raise_for_status()
        release = r.json()
        asset = _pick_tools_asset(release.get("assets", []))
        if asset:
            return (asset["browser_download_url"],
                    release.get("tag_name") or asset.get("name") or "",
                    (asset.get("digest") or "").lower())
    except Exception:                                   # noqa: BLE001
        pass
    return TOOLS_URL, TOOLS_RELEASE, ""


def download(url: str, what: str) -> bytes:
    import requests

    say(f"      downloading {what} ...")
    with requests.get(url, headers={"User-Agent": USER_AGENT}, stream=True,
                      timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        buf = io.BytesIO()
        done = 0
        for chunk in r.iter_content(1 << 16):
            buf.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r      {done / total:5.0%} of {total / 1e6:.0f} MB", end="", flush=True)
        print()
    return buf.getvalue()


# ---- 1. mapping tools ---------------------------------------------------------------

def ensure_mapping_tools() -> Path:
    step(1, "PZ Mapping Tools")
    existing = knoxpaths.mapping_tools_dir()
    # worlded_gui finds either the Windows build or one compiled for this
    # system, so a native build is not thrown away and downloaded over.
    if existing and knoxpaths.worlded_gui():
        say(f"      found at {existing}")
        return existing

    url, release, digest = latest_tools()
    data = download(url, f"PZ Mapping Tools {release} (~40 MB)")
    # GitHub gives each release file's fingerprint; a download that does not match it is not installed.
    if digest.startswith("sha256:") and hashlib.sha256(data).hexdigest() != digest.split(":", 1)[1]:
        raise SystemExit("The PZ Mapping Tools download does not match GitHub's fingerprint. "
                         "Run Setup again.")
    target = knoxpaths.VENDOR_DIR / "PZMappingTools"
    with tempfile.TemporaryDirectory() as tmp:
        zipfile.ZipFile(io.BytesIO(data)).extractall(tmp)
        # The archive may or may not wrap everything in a top-level folder.
        root = next((p.parent.parent for p in Path(tmp).rglob("PZWorldEd.exe")
                     if p.parent.name == "bin"), None)
        if root is None:
            raise SystemExit("The downloaded archive has no bin/PZWorldEd.exe - "
                             "the release layout may have changed.")
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(root, target)
    say(f"      installed to {target}")
    return target


# ---- 2. patched compiler ------------------------------------------------------------

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _install_linux_cli(tools: Path) -> bool:
    """The compiler built for Linux, unpacked into the tools' bin folder.

    It brings its own Qt, so there is nothing to install and no Wine in the
    way. It goes in bin/ beside where the Windows one would be because
    WorldEd takes the folder above the binary as its installation root, and
    that is where its configuration and the tile artwork live.
    """
    import tarfile

    try:
        data = download(CLI_LINUX_URL, "the compiler built for Linux (~29 MB)")
    except Exception as exc:     # noqa: BLE001 - any failure means "use Wine"
        say(f"      could not download it: {exc}")
        return False
    if hashlib.sha256(data).hexdigest() != CLI_LINUX_SHA256:
        say("      the download does not match the expected fingerprint - not installed.")
        return False
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            try:
                tar.extractall(tmp, filter="data")
            except TypeError:    # Python older than 3.12 has no filter
                tar.extractall(tmp)
        program = next((p for p in Path(tmp).rglob("PZWorldEd_cli") if p.is_file()), None)
        if program is None:
            say("      the archive has no PZWorldEd_cli - the layout may have changed.")
            return False
        bin_dir = tools / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        for item in program.parent.iterdir():
            target = bin_dir / item.name
            if item.is_dir():
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(item, target, symlinks=True)
            else:
                shutil.copy2(item, target)
        (bin_dir / "PZWorldEd_cli").chmod(0o755)
    say(f"      installed to {bin_dir / 'PZWorldEd_cli'} - no Wine needed")
    return True


def _say_if_it_will_not_start() -> None:
    """Check the compiler starts, and say what is wrong if it does not.

    A compiler that cannot load its Qt does not fail politely: Qt aborts
    inside its own start-up and the compile dies with exit -6 on the first
    batch of cells, with two version numbers and nothing to act on. Whoever
    hits that has already drawn a map and waited through a build, and the
    answer has nothing to do with the map. Better to find it here, in the
    seconds after the compiler is installed, and say it in words.
    """
    # Before asking, make the bundled Qt outrank anything LD_LIBRARY_PATH
    # names. It is what the check would otherwise catch it failing on.
    fixed = knoxpaths.force_bundled_qt()
    if fixed:
        say(f"      pointed {fixed} files at the Qt they ship with")
    trouble = knoxpaths.compiler_trouble()
    if trouble:
        say("")
        say(f"      WARNING: {trouble}.")
        say("      Compile will fail until that is sorted; everything else works.")


def ensure_patched_cli(tools: Path) -> bool:
    step(2, "Patched map compiler (PZWorldEd_cli)")
    native = knoxpaths.worlded_cli()
    if native and not str(native).lower().endswith(".exe"):
        say(f"      found a build for this system at {native}")
        _say_if_it_will_not_start()
        return True
    # On Linux the compiler is fetched for this system rather than run
    # through Wine. Anywhere else, and on any other processor, the Windows
    # build is still the one there is.
    if sys.platform.startswith("linux") and platform.machine() in ("x86_64", "AMD64"):
        if _install_linux_cli(tools):
            _say_if_it_will_not_start()
            return True
        say("      falling back to the Windows build, which needs Wine")
    exe = tools / "bin" / "PZWorldEd_cli.exe"
    if exe.exists():
        have = sha256(exe)
        previous = knoxpaths.load_config().get("cli_sha256")
        # A compiler this setup installed, from an older release, is replaced
        # by the new one; one somebody built themselves is left alone.
        if have != CLI_SHA256 and have == previous:
            say("      a newer compiler is available - updating")
        else:
            say(f"      found ({'verified' if have == CLI_SHA256 else 'custom build'})")
            if have == CLI_SHA256 and previous != CLI_SHA256:
                knoxpaths.save_config({"cli_sha256": CLI_SHA256})
            return True
    try:
        data = download(CLI_URL, "the patched compiler (~6 MB)")
    except Exception as exc:     # noqa: BLE001 - any failure means "build it yourself"
        say(f"      could not download it: {exc}")
        say("      You can still use KnoxMap: compile with 'Open in WorldEd' instead,")
        say("      or build the compiler yourself - see worlded/README.md.")
        return False
    if hashlib.sha256(data).hexdigest() != CLI_SHA256:
        say("      the download does not match the expected fingerprint - not installed.")
        return False
    exe.write_bytes(data)
    knoxpaths.save_config({"cli_sha256": CLI_SHA256})
    say("      installed and verified")
    return True


def _extract_knoxlots_from_windows_zip(data: bytes, dest: Path) -> bool:
    """Pull KnoxMap/knoxlots.exe out of a release zip into `dest`."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        member = next((n for n in zf.namelist()
                       if n.replace("\\", "/").endswith("/knoxlots.exe")
                       or n == "knoxlots.exe"),
                      None)
        if not member:
            return False
        dest.write_bytes(zf.read(member))
    return True


def ensure_knoxlots() -> bool:
    """Download knoxlots.exe from the latest KnoxMap Windows release when
    running from a source checkout that does not ship it.

    Users who downloaded knoxmap-main.zip otherwise fall back to
    PZWorldEd_cli.exe, which breaks with 0xC0000139 whenever upstream
    PZ_Mapping_Tools updates tiled.dll.
    """
    if os.name != "nt":
        return False
    dest = knoxpaths.BASE_DIR / "knoxlots.exe"
    if dest.exists():
        return True
    try:
        import requests
        r = requests.get(f"https://api.github.com/repos/{REPO}/releases/latest",
                         headers={"User-Agent": USER_AGENT}, timeout=30)
        r.raise_for_status()
        release = r.json()
        asset = next(
            (a for a in release.get("assets", [])
             if (a.get("name") or "").lower().endswith("-windows.zip")
             and a.get("browser_download_url")),
            None,
        )
        if not asset:
            return False
        data = download(
            asset["browser_download_url"],
            f"knoxlots.exe from KnoxMap {release.get('tag_name') or 'latest'} (~5 MB)")
        digest = (asset.get("digest") or "").lower()
        if (digest.startswith("sha256:")
                and hashlib.sha256(data).hexdigest() != digest.split(":", 1)[1]):
            say("      the KnoxMap release download does not match GitHub's "
                "fingerprint - skipping knoxlots.exe.")
            return False
        if _extract_knoxlots_from_windows_zip(data, dest):
            say(f"      installed knoxlots.exe to {dest} (fast Rust compiler)")
            return True
    except Exception as exc:  # noqa: BLE001 - best-effort; Setup still finishes
        say(f"      could not download knoxlots.exe: {exc}")
    return False


# ---- 3 & 4. game artwork and configuration ------------------------------------------

def _warn_if_not_build42(game: Path) -> None:
    if knoxpaths.is_build42(game):
        return
    say("")
    say("      !! This looks like Build 41. KnoxMap makes Build 42 maps, which")
    say("         Build 41 cannot load. In Steam: right-click Project Zomboid >")
    say("         Properties > Betas, choose the Build 42 (unstable) branch, let")
    say("         it update, then run Setup.bat again.")
    say("")


def _ask(prompt: str) -> str:
    """input(), or nothing when there is no one to answer (no console)."""
    try:
        return input(prompt)
    except (EOFError, OSError):
        say("")
        return ""


def choose_steam_folders() -> None:
    """Show the Steam libraries found on their own, and let the player add a
    drive or folder they were not found on (games and Workshop mods on
    another drive). Also chosen later in the app, under Steam libraries."""
    found = knoxpaths.steam_libraries_found()
    say("      Steam libraries: " + (", ".join(f["path"] for f in found) or "none found"))
    if os.environ.get("KNOXMAP_UNATTENDED") == "1":
        return
    while True:
        answer = _ask("      Games or Workshop mods on another drive? Type the drive or folder\n"
                       "      (like E: or E:\\Games\\Steam, several separated by ;),\n"
                       "      or press Enter to go on: ").strip()
        if not answer:
            return
        folders = [a.strip().strip('"') for a in answer.split(";") if a.strip()]
        bad = [f for f in folders if not knoxpaths.library_of(f)]
        if bad:
            say(f"      No Steam library in {', '.join(bad)} - try again.")
            continue
        saved = knoxpaths.load_config().get("steam_folders") or []
        if isinstance(saved, str):
            saved = [saved]       # a hand-edited config: list() would split it into letters
        knoxpaths.save_steam_folders(list(saved) + folders)
        say("      Steam libraries: " + ", ".join(f["path"] for f in knoxpaths.steam_libraries_found()))
        return


def find_game() -> Path | None:
    step(3, "Project Zomboid install")
    choose_steam_folders()
    game = knoxpaths.pz_install_dir()
    if game:
        say(f"      found at {game}")
        _warn_if_not_build42(game)
        return game
    say("      Could not find Project Zomboid in your Steam libraries.")
    if os.environ.get("KNOXMAP_UNATTENDED") == "1":
        # Run by the updater, with nobody to answer: keep the folder set before.
        saved = knoxpaths.load_config().get("pz_install")
        return Path(saved) if saved else None
    if sys.platform == "darwin":
        say("      On a Mac the game lives inside ProjectZomboid.app. If you do not")
        say("      know where, this prints it:")
        say("        find ~/Library/Application\\ Support/Steam -type d -name texturepacks")
    say("      Any of these will do: the Steam library, the ProjectZomboid folder,")
    say("      the .app on a Mac, or the media folder itself.")
    while True:
        answer = _ask("      Paste the path (or press Enter to skip): ").strip().strip('"')
        if not answer:
            return None
        found = knoxpaths.pz_install_from(answer)
        if found:
            say(f"      using {found}")
            _warn_if_not_build42(found)
            return found
        say(f"      No Project Zomboid there: nothing under {answer} holds a")
        say("      media/texturepacks folder. Try again, or press Enter to skip.")


def ensure_tree_catalogue(tilesets: Path) -> None:
    """Restore Build 42 tree sheets absent from older mapping-tools catalogues."""
    from tools.extract_tiles import read_tilesets_txt
    from worlded.patch_rules_b42_trees import DECIDUOUS, EVERGREEN

    sizes, _packs = read_tilesets_txt(str(tilesets))
    entries = [("f_flowerbed_1", "Tiles2x.pack", 4)]
    for sheet in DECIDUOUS + EVERGREEN:
        rows = 3 if sheet in DECIDUOUS else (1 if sheet == "e_americanholly_1" else 2)
        entries.append((sheet, "Tiles2x.pack", rows))
        stem = sheet[:-2]
        entries.append((stem + "JUMBO_1", "JumboTrees2x.pack", 2 if sheet in DECIDUOUS else 1))
        for size in ("XL", "XXL"):
            entries.append((stem + "JUMBO" + size + "_1", "JumboTreesBigs2x.pack", 3))
    missing = [(name, pack, rows) for name, pack, rows in entries if name not in sizes]
    if missing:
        with tilesets.open("a", encoding="utf-8") as f:
            for name, pack, rows in missing:
                f.write(f"\ntileset\n{{\n    file = {pack}/{name}\n    size = 8,{rows}\n}}\n")
        say(f"      added {len(missing)} missing tree and flower sheets to the tile catalogue")


def ensure_road_catalogue(tilesets: Path) -> None:
    """Ensure Build 42 curb and road marking sheets are in the tile catalogue."""
    from tools.extract_tiles import read_tilesets_txt

    sizes, _packs = read_tilesets_txt(str(tilesets))
    entries = [
        ("street_curbs_01", "Tiles2x.pack", 8),
        ("street_curbs_01_blend_dark_grass", "Tiles2x.pack", 11),
        ("street_curbs_01_blend_dirt", "Tiles2x.pack", 11),
        ("street_curbs_01_blend_gravel", "Tiles2x.pack", 11),
        ("street_curbs_01_blend_light_grass", "Tiles2x.pack", 11),
        ("street_curbs_01_blend_medium_grass", "Tiles2x.pack", 11),
        ("street_curbs_01_blend_sand", "Tiles2x.pack", 11),
        ("street_curbs_01_blend_street", "Tiles2x.pack", 11),
        ("street_curbs_01_diag", "Tiles2x.pack", 10),
        ("street_curbs_01_diag_2", "Tiles2x.pack", 10),
        ("street_trafficlines_01", "Tiles2x.pack", 7),
        ("street_trafficlines_curb_white_faded", "Tiles2x.pack", 20),
        ("street_trafficlines_curb_white_full", "Tiles2x.pack", 20),
        ("street_trafficlines_curb_yellow_faded", "Tiles2x.pack", 20),
        ("street_trafficlines_curb_yellow_full", "Tiles2x.pack", 20),
        ("floors_exterior_natural_01", "Tiles2x.pack", 7),
    ]
    missing = [(name, pack, rows) for name, pack, rows in entries if name not in sizes]
    if missing:
        with tilesets.open("a", encoding="utf-8") as f:
            for name, pack, rows in missing:
                f.write(f"\ntileset\n{{\n    file = {pack}/{name}\n    size = 8,{rows}\n}}\n")
        say(f"      added {len(missing)} missing curb and road marking sheets to the tile catalogue")


def configure_tools(tools: Path, game: Path | None) -> None:
    step(4, "Tile artwork and tool configuration")
    config_dir = tools / "config"
    tiles_dir = tools / "Tiles"
    two_x = tiles_dir / "2x"
    two_x.mkdir(parents=True, exist_ok=True)

    # The editors store absolute folder paths, so they have to be written for
    # wherever the tools landed on this PC.
    settings = tools / "settings"
    settings.mkdir(exist_ok=True)
    ini = settings / "PZTools.ini"
    # The game folder too: the editor reads the game's tile definitions from
    # it, and without them every window - a floor-to-ceiling glass panel as
    # much as a small sash - got a small house-window hole cut in the wall, so
    # tall windows showed wall behind the glass. A Steam library off the
    # default drive is not found by the editor's own search.
    # The editor appends "media" to this itself, so it wants the folder above
    # the media folder - which on a Mac is inside the application bundle, not
    # the game folder. And every path here has to be spelled the way the
    # editor will read it: one running under Wine cannot open /Users/somebody.
    media = knoxpaths.pz_media_dir(game) if game else None

    def ini_path(path: Path) -> str:
        return path.as_posix() if os.name == "nt" else knoxpaths.tool_path(path)

    game_line = f"ProjectZomboidDirectory={ini_path(media.parent)}\n" if media else ""
    ini.write_text("[%General]\nSettingsSchema=2\n\n[Paths]\n"
                   f"ConfigDirectory={ini_path(config_dir)}\n"
                   f"TilesDirectory={ini_path(tiles_dir)}\n" + game_line,
                   encoding="utf-8")
    say("      editor paths written")

    media = knoxpaths.pz_media_dir(game) if game is not None else None
    if game is None:
        say("      skipped tile extraction - no game folder. Run Setup again once "
            "it is installed.")
    elif media is None:
        say(f"      skipped tile extraction - {game} has no media/texturepacks "
            "folder. Check the game is installed there (or verify its files in "
            "Steam), then run Setup again.")
    else:
        from tools import extract_tiles, prune_tilesets

        # Wherever this system keeps the game's artwork - inside the application
        # bundle on a Mac, in <game>/media everywhere else.
        packs = media / "texturepacks"
        tilesets = config_dir / "Tilesets.txt"
        # Start again from the full catalogue, so a sheet pruned by an earlier run
        # (say, before the game was updated) gets another chance to be extracted.
        full = config_dir / "Tilesets.txt.pre-prune"
        if full.exists():
            shutil.copyfile(full, tilesets)
        ensure_tree_catalogue(tilesets)
        ensure_road_catalogue(tilesets)
        catalog, _packs = extract_tiles.read_tilesets_txt(str(tilesets))
        # Sheets extracted before the split-sheet fix lack the tiles B42 keeps in
        # the floor packs - flat roof tops among them - so merge those in once,
        # or whenever the game's floor packs are updated.
        merged = tools / "settings" / "floor_tiles_merged"
        floor_packs = sorted(packs.glob("*2x.floor.pack"))
        needs_floor_merge = not merged.exists()
        if not needs_floor_merge and floor_packs:
            merged_mtime = merged.stat().st_mtime
            if any(p.stat().st_mtime > merged_mtime for p in floor_packs):
                needs_floor_merge = True
        present = sorted(n for n in catalog if (two_x / f"{n}.png").exists())
        if present and needs_floor_merge:
            say("      adding Build 42 floor-pack tiles to your tile sheets ...")
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                for pack in floor_packs:
                    extract_tiles.extract_pack(str(pack), catalog, set(present), str(two_x), merge=True)
            merged.parent.mkdir(parents=True, exist_ok=True)
            merged.write_text("1", encoding="utf-8")
        missing = sorted(n for n in catalog if not (two_x / f"{n}.png").exists())
        if missing:
            say(f"      extracting {len(missing)} tile sheets from your game (a few minutes) ...")
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                extract_tiles.main(["extract_tiles", str(packs),
                                    str(tilesets), str(two_x), *missing])
            (tools / "settings" / "extract_tiles.log").write_text(log.getvalue(), encoding="utf-8")
            merged.write_text("1", encoding="utf-8")   # main() merges the floor packs itself
            found = sum(1 for n in missing if (two_x / f"{n}.png").exists())
            say(f"      extracted {found} of {len(missing)}"
                + ("" if found == len(missing) else
                   f" - {len(missing) - found} no longer exist in Build 42, which is fine"))
        else:
            say("      tile sheets already extracted")
        # Sheets Build 42 no longer ships would otherwise be retried by the
        # editor on every building it loads, stalling compiles for minutes.
        with contextlib.redirect_stdout(io.StringIO()):
            prune_tilesets.main(["prune_tilesets", str(tilesets), str(two_x)])

        add_erikas_tiles(tools, tilesets, two_x)
        add_melos_tiles(tools, tilesets, two_x)
        add_project_russia_tiles(tools, tilesets, two_x)
        ensure_project_russia_shim()

    # The rules last, and whether or not there is a game: the kerbs and street
    # furniture need no artwork, and the tree rules say what they are missing
    # if they do. Skipping the whole step on a PC without the game left both
    # red with nothing on screen to say why.
    if game is None:
        say("      Note: Big trees and tree rules require tile artwork from Project Zomboid.")
        say("      They will be configured once Setup is run with your game folder located.")
    patch_rules(tools)


def patch_rules(tools: Path) -> None:
    """Write the rules the map tools need, and say what each run really did.

    Both scripts are safe to run again: rules already present are not added
    twice. Their output is printed here, so logs/setup.log keeps which sheets
    were written, which were left out and why - a run that did nothing because
    a sheet had not been extracted yet used to leave two words on screen and no
    record anywhere.

    "Set up" is the window's own question (knoxpaths.*_rules_ok) and not just
    the script's exit code: the scripts answer that same question, so a run
    that says it here and a red row in the window cannot happen together.
    """
    for script, what, ok in (
            ("patch_rules_b42_trees.py", "Build 42 trees and flowers",
             knoxpaths.tree_rules_ok),
            ("patch_rules_roads.py", "Kerbs and road markings",
             knoxpaths.road_rules_ok)):
        done = subprocess.run([sys.executable, str(BASE_DIR / "worlded" / script),
                               str(tools)], capture_output=True, text=True, check=False)
        for line in (done.stdout + done.stderr).splitlines():
            if line.strip():
                say(f"        {line.rstrip()}")
        try:
            ready = ok(tools)
        except OSError:
            ready = False
        if done.returncode == 0 and ready:
            say(f"      {what} set up")
        else:
            why = (done.stderr.strip() or done.stdout.strip()
                   or "nothing was written")[-300:]
            note_problem(f"{what} not set up - {why}")


def add_erikas_tiles(tools: Path, tilesets: Path, two_x: Path) -> None:
    """Erika's Tiles, if subscribed: its sheets into the map tools, so maps
    can use its pictures and plants (and then require the mod)."""
    import re

    from tools import extract_tiles

    media = knoxpaths.erikas_tiles_media()
    if media is None:
        say("      Erika's Tiles not installed - buildings use vanilla decor only")
        return
    defs = media / "Erikas_Tiles.tiles.txt"
    txt = defs.read_text(encoding="utf-8", errors="replace") if defs.exists() else ""
    catalog = {name: (int(c), int(r)) for name, c, r in
               re.findall(r"file\s*=\s*(\S+)\s*\n\s*size\s*=\s*(\d+),(\d+)", txt)}
    missing = {n for n in catalog if not (two_x / f"{n}.png").exists()}
    if missing:
        with contextlib.redirect_stdout(io.StringIO()):
            extract_tiles.extract_pack(str(media / "texturepacks" / "Erikas_Tiles.pack"),
                                       catalog, missing, str(two_x))
    text = tilesets.read_text(encoding="utf-8", errors="replace")
    add = "".join(f"tileset\n{{\n    file = Erikas_Tiles.pack/{n}\n    size = {c},{r}\n}}\n"
                  for n, (c, r) in catalog.items() if f"/{n}\n" not in text)
    if add:
        tilesets.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8")
    say(f"      Erika's Tiles set up ({len(catalog)} sheets)")


def add_melos_tiles(tools: Path, tilesets: Path, two_x: Path) -> None:
    """Melos Tiles for Miles, if subscribed: extract its KnoxMap-used sheets
    into the map tools so maps can use them alongside or without Erika's Tiles."""
    import gzip
    import json

    from tools import extract_tiles

    media = knoxpaths.melos_tiles_media()
    if media is None:
        say("      Melos Tiles not installed - skipping")
        return
    cat_path = Path(__file__).resolve().parent / "knoxbuild" / "data" / "melos_catalog.json.gz"
    if not cat_path.is_file():
        say("      Melos catalog missing - skipping")
        return
    with gzip.open(cat_path, "rt", encoding="utf-8") as f:
        wanted = set(json.load(f).get("MELOS_SHEETS", ()))
    if not wanted:
        return

    pairs = [
        ("melos_tiles_for_miles_def1.tiles", "melos_tiles_for_miles1.pack"),
        ("melos_tiles_for_miles_def2.tiles", "melos_tiles_for_miles2.pack"),
    ]
    catalog: dict[str, tuple[int, int]] = {}
    pack_of: dict[str, str] = {}
    for def_name, pack_name in pairs:
        def_path = media / def_name
        pack_path = media / "texturepacks" / pack_name
        if not def_path.is_file() or not pack_path.is_file():
            continue
        for name, _fname, cols, rows, _tiles in extract_tiles.read_tiles_bin(str(def_path)):
            if name in wanted:
                catalog[name] = (cols, rows)
                pack_of[name] = pack_name

    for pack_name in ("melos_tiles_for_miles1.pack", "melos_tiles_for_miles2.pack"):
        missing = {n for n, p in pack_of.items()
                   if p == pack_name and not (two_x / f"{n}.png").exists()}
        if missing:
            with contextlib.redirect_stdout(io.StringIO()):
                extract_tiles.extract_pack(
                    str(media / "texturepacks" / pack_name),
                    catalog, missing, str(two_x),
                )

    text = tilesets.read_text(encoding="utf-8", errors="replace")
    add = "".join(
        f"tileset\n{{\n    file = {pack_of[n]}/{n}\n    size = {c},{r}\n}}\n"
        for n, (c, r) in catalog.items() if f"/{n}\n" not in text
    )
    if add:
        tilesets.write_text(text.rstrip("\n") + "\n" + add, encoding="utf-8")
    say(f"      Melos Tiles set up ({len(catalog)} sheets)")


def add_project_russia_tiles(tools: Path, tilesets: Path, two_x: Path) -> None:
    """Project Russia Tiles, if subscribed: extract the sheets KnoxMap's Russian
    profile uses. They come from several packs, so each is taken from the pack
    that holds it and listed under that pack's name."""
    import gzip
    import json

    from tools import extract_tiles

    media = knoxpaths.project_russia_media()
    if media is None:
        say("      Project Russia Tiles not installed - skipping")
        return
    cat_path = Path(__file__).resolve().parent / "knoxbuild" / "data" / "project_russia_catalog.json.gz"
    if not cat_path.is_file():
        say("      Project Russia catalog missing - skipping")
        return
    with gzip.open(cat_path, "rt", encoding="utf-8") as f:
        wanted = set(json.load(f).get("PROJECT_RUSSIA_SHEETS", ()))

    catalog: dict[str, tuple[int, int]] = {}
    for def_path in sorted(media.glob("*.tiles")):
        for name, _fname, cols, rows, _tiles in extract_tiles.read_tiles_bin(str(def_path)):
            if name in wanted:
                catalog[name] = (cols, rows)

    text = tilesets.read_text(encoding="utf-8", errors="replace")
    todo = {n for n in catalog
            if not (two_x / f"{n}.png").exists() or f"/{n}\n" not in text}
    if todo:
        # Which pack holds a sheet is only known by reading the packs, so a
        # second run with everything in place skips this scan altogether.
        pack_of: dict[str, str] = {}
        for pack in sorted((media / "texturepacks").glob("*.pack")):
            held: set[str] = set()
            try:
                reader = extract_tiles.PackReader(str(pack))
                try:
                    for _page, entries, read_png in reader.pages():
                        for ename, *_rest in entries:
                            parsed = extract_tiles.split_name(ename)
                            if parsed and parsed[0] in todo:
                                held.add(parsed[0])
                        read_png()
                finally:
                    reader.f.close()
            except (OSError, EOFError, ValueError) as e:
                say(f"      skipping {pack.name}: {e}")
                continue
            for n in held:
                # A few sheets come in a 1x and a 2x pack (greenhouse.pack, greenhouse2x.pack);
                # the 1x one sorts first and is the wrong size for tools/Tiles/2x.
                if n not in pack_of or ("2x" in pack.name and "2x" not in pack_of[n]):
                    pack_of[n] = pack.name
        for pack in sorted(set(pack_of.values())):
            missing = {n for n, p in pack_of.items()
                       if p == pack and not (two_x / f"{n}.png").exists()}
            if missing:
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        extract_tiles.extract_pack(str(media / "texturepacks" / pack),
                                                   catalog, missing, str(two_x))
                except Exception as e:  # noqa: BLE001 - a bad pack must not stop Setup
                    say(f"      skipping {pack}: {e}")
        add = "".join(
            f"tileset\n{{\n    file = {pack_of[n]}/{n}\n    size = {c},{r}\n}}\n"
            for n, (c, r) in sorted(catalog.items())
            if n in pack_of and (two_x / f"{n}.png").exists() and f"/{n}\n" not in text
        )
        if add:
            text = text.rstrip("\n") + "\n" + add
            tilesets.write_text(text, encoding="utf-8")
    placed = sum(1 for n in wanted if n in catalog and (two_x / f"{n}.png").exists()
                 and f"/{n}\n" in text)
    if placed < len(wanted):
        say(f"      skipped {len(wanted) - placed} catalog sheets not found in the mod")
    say(f"      Project Russia Tiles set up ({placed} sheets)")


def _make_dir_link(link: Path, target: Path) -> None:
    """A folder link: a junction on Windows (no admin rights needed), a symlink elsewhere."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link, target_is_directory=True)


def ensure_project_russia_shim() -> None:
    """Build 42 does not list a mod whose folder has no 42/ or common/, and the
    Workshop copy of Project Russia Tiles has neither - so a map that requires it
    cannot be enabled. Make a local copy of the small files with links to the
    Workshop media (604 MB, another team's work: never copied). Never aborts Setup."""
    media = knoxpaths.project_russia_media()
    if media is None:
        return
    mod = media.parent
    local = knoxpaths.zomboid_user_dir() / "mods" / knoxpaths.PROJECT_RUSSIA_MOD_ID
    if not knoxpaths.project_russia_shim_needed():
        if knoxpaths.project_russia_layout_bare():
            say(f"      Project Russia Tiles: {local} already exists - left alone")
        return
    made: list[Path] = []      # undone, newest first, if anything fails

    def make(path: Path, how) -> None:
        how(path)
        made.append(path)

    try:
        local.parent.mkdir(parents=True, exist_ok=True)
        make(local, Path.mkdir)
        make(local / "42", Path.mkdir)
        make(local / "common", Path.mkdir)
        make(local / "common" / "media", lambda p: _make_dir_link(p, media))
        make(local / "media", lambda p: _make_dir_link(p, media))
        for name in ("mod.info", "icon.png", "poster.png"):
            if (mod / name).is_file():
                for where in (local, local / "42"):
                    make(where / name, lambda p, n=name: shutil.copyfile(mod / n, p))
    except OSError as e:
        for path in reversed(made):    # never recursive: a link is removed, not followed
            try:
                os.unlink(path) if path.is_file() or path.is_symlink() else os.rmdir(path)
            except OSError:
                pass
        say(f"      could not link {local / 'media'} to {media}: {e}; "
            "create it by hand, see README")
        return
    say(f"      Project Russia Tiles: made a link-only copy in {local} so Build 42 lists it")


# ---- 5. where the game keeps mods ---------------------------------------------------

def choose_zomboid_folder() -> Path:
    """Show the Zomboid folder maps are installed into (its mods folder) and
    let the player pick another. Kept as it was when nobody can answer."""
    zomboid = knoxpaths.zomboid_user_dir()
    say(f"      Maps are installed into {zomboid / 'mods'}")
    if os.environ.get("KNOXMAP_UNATTENDED") == "1":
        return zomboid
    while True:
        answer = _ask("      Use a different Zomboid folder? Type it, or press Enter to keep\n"
                      "      this one: ").strip().strip('"')
        if not answer:
            return zomboid
        chosen = Path(answer).expanduser()
        try:
            (chosen / "mods").mkdir(parents=True, exist_ok=True)
        except OSError as e:
            say(f"      Cannot use {chosen}: {e} - try again.")
            continue
        return chosen


def finish(tools: Path, game: Path | None, cli_ok: bool) -> None:
    step(5, "Saving settings")
    zomboid = choose_zomboid_folder()
    knoxpaths.save_config({"mapping_tools": tools, "pz_install": game,
                           "zomboid_dir": zomboid})
    say(f"      maps will be installed into {zomboid / 'mods'}")
    say()
    if PROBLEMS:
        # Last, because the window is usually shut before anybody scrolls
        # back, and a run that could not finish its work must not end in
        # "Setup complete".
        say("Setup finished, but not everything is in place:")
        for problem in PROBLEMS:
            say(f"  - {problem}")
        say()
        say("Run Setup.bat again once the cause is sorted; logs/setup.log has the")
        say("details. KnoxMap still draws terrain and builds houses, and the setup")
        say("card in the window says which parts of compiling are affected.")
        return
    say("Setup complete." if game and cli_ok else "Setup finished with notes above.")
    say("Start KnoxMap by double-clicking KnoxMap.bat.")


def main() -> int:
    # Place names can be in any script, and a Windows console using a legacy
    # code page cannot print most of them - "OSM says Kadıköy" crashed a build
    # on cp1252. Print what it can and mark the rest, rather than dying.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    PROBLEMS.clear()
    say("KnoxMap setup")
    say("=============")
    if sys.maxsize <= 2 ** 32:
        # 2 GB is all a 32-bit process can address, and a town-sized map needs
        # more: it dies part-way through with "MemoryError".
        say("")
        say("      !! This is a 32-bit Python. It can only use about 2 GB of memory,")
        say("         so maps of more than a few square kilometres will fail with")
        say("         'MemoryError'. Close this, run Setup.bat again, and KnoxMap")
        say("         will fetch a 64-bit Python for itself.")
        say("")
    tools = ensure_mapping_tools()
    cli_ok = ensure_patched_cli(tools)
    cli_ok = ensure_knoxlots() or cli_ok
    game = find_game()
    configure_tools(tools, game)
    finish(tools, game, cli_ok)
    return 1 if PROBLEMS else 0


class _Tee:
    """Everything setup prints, also written to logs/setup.log: a setup that
    failed on someone else's PC left nothing behind but a closed window."""

    def __init__(self, stream, log):
        self.stream, self.log = stream, log

    def write(self, text):
        if self.stream is not None:
            self.stream.write(text)
        self.log.write(text)
        self.log.flush()

    def flush(self):
        if self.stream is not None:
            self.stream.flush()

    def reconfigure(self, **kw):
        if self.stream is not None and hasattr(self.stream, "reconfigure"):
            self.stream.reconfigure(**kw)


def _log_to_file() -> None:
    import time

    logs = Path(__file__).resolve().parent / "logs"
    try:
        logs.mkdir(exist_ok=True)
        setup_log = open(logs / "setup.log", "a", encoding="utf-8", errors="replace")
    except OSError:
        return
    setup_log.write(f"\n===== setup {time.strftime('%Y-%m-%d %H:%M:%S')} =====\n")
    try:
        import knoxlog
        setup_log.write(knoxlog.system_summary() + "\n\n")
    except Exception:  # noqa: BLE001 - the summary is a nicety
        pass
    sys.stdout = _Tee(sys.stdout, setup_log)
    sys.stderr = _Tee(sys.stderr, setup_log)


if __name__ == "__main__":
    import traceback

    _log_to_file()
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001
        traceback.print_exc()
        print("\nSetup failed. The details are in logs/setup.log - post that file in "
              "#bug-reports on the KnoxMap Discord if running Setup.bat again does not help.")
        raise SystemExit(1)
