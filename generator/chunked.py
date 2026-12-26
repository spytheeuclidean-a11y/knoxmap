"""Chunked terrain rendering and streaming BMP stitching for very large maps.

Maps past ``CHUNK_MIN_CELLS`` split along exact 300-tile cell boundaries into
``CHUNK_CELLS x CHUNK_CELLS`` chunks with a ``HALO_TILES`` overlap margin.
Each chunk renders through ``renderer.render`` using a ``_SubProjector`` pinned
to the global UTM/rotation frame, crops its halo, and streams pixels directly
into pre-allocated 24-bit/8-bit BMP files on disk so peak RAM stays bounded by
the chunks being drawn regardless of total map size.

Chunks are drawn in worker processes, several at once: everything a chunk rolls
dice for comes from global tile positions, so it is the same chunk wherever and
whenever it is drawn. They are stitched in order.
"""
from __future__ import annotations

from collections import Counter
import copy
import json
import logging
import os
import shutil
import struct
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import numpy as np
from PIL import Image

import knoxfiles
import knoxstop

from . import pz_colors as C
from .osm import OSMFeature, classify, rail_is_disused
from .rendering.geometry import _feature_coords_px, _is_polygon
from .rendering.noise import global_tile_offset
from .rendering.projection import Projector, shape_px

_log = logging.getLogger(__name__)

CHUNK_CELLS = 8
PARALLEL_FROM_CELLS = 48        # fewer than this are drawn before workers start
# What one worker needs at its peak, with its share of the native helpers.
WORKER_GB = 1.2
CHUNK_MIN_CELLS = 144  # > 12x12 cells (3600x3600 tiles)
HALO_TILES = 64
MAX_PREVIEW_DIM = 2048


class _SubProjector:
    """Slice of a global ``Projector`` shifted by ``(offset_x, offset_y)`` tiles."""

    def __init__(self, parent: Projector, offset_x: int, offset_y: int,
                 width: int, height: int) -> None:
        self._parent = parent
        self.offset_x = int(offset_x)
        self.offset_y = int(offset_y)
        self.width = int(width)
        self.height = int(height)
        self.meters_per_tile = parent.meters_per_tile
        self.rotation = parent.rotation
        self.min_x_m = parent.min_x_m + self.offset_x * parent.meters_per_tile
        self.min_y_m = parent.min_y_m + (
            parent.height - (self.offset_y + self.height)
        ) * parent.meters_per_tile
        s, w, n, e = self.latlon_bbox()
        self.south, self.west, self.north, self.east = s, w, n, e

    def to_px(self, lat: float, lon: float) -> tuple[float, float]:
        gx, gy = self._parent.to_px(lat, lon)
        return gx - self.offset_x, gy - self.offset_y

    def to_px_many(self, lats, lons):
        gx, gy = self._parent.to_px_many(lats, lons)
        return gx - self.offset_x, gy - self.offset_y

    def to_latlon(self, px: float, py: float) -> tuple[float, float]:
        return self._parent.to_latlon(px + self.offset_x, py + self.offset_y)

    def to_latlon_many(self, px, py):
        return self._parent.to_latlon_many(px + self.offset_x, py + self.offset_y)

    def cell_grid(self) -> tuple[int, int]:
        return self.width // C.CELL_SIZE, self.height // C.CELL_SIZE

    def latlon_bbox(self) -> tuple[float, float, float, float]:
        corners = [
            self.to_latlon(0.0, 0.0),
            self.to_latlon(float(self.width), 0.0),
            self.to_latlon(0.0, float(self.height)),
            self.to_latlon(float(self.width), float(self.height)),
        ]
        lats = [p[0] for p in corners]
        lons = [p[1] for p in corners]
        return min(lats), min(lons), max(lats), max(lons)


_BMP_BLOCK_PROC = None


def _bmp_block_native(path: str, header_size: int, stride: int, bmp_height: int,
                      bpp: int, x0: int, y0: int, arr: np.ndarray) -> bool:
    global _BMP_BLOCK_PROC
    import atexit
    import subprocess
    if os.environ.get("KNOXMAP_BMP_BLOCK") == "python":
        return False
    bh, bw = arr.shape[:2]
    if bw * bh < 4096:
        return False
    from .roadgraph import rustsearch
    binary = rustsearch.exe()
    if binary is None:
        return False
    if _BMP_BLOCK_PROC is None or _BMP_BLOCK_PROC.poll() is not None:
        try:
            _BMP_BLOCK_PROC = subprocess.Popen(
                [binary, "--bmp-block"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            atexit.register(lambda: _BMP_BLOCK_PROC.kill() if _BMP_BLOCK_PROC and _BMP_BLOCK_PROC.poll() is None else None)
        except OSError:
            _BMP_BLOCK_PROC = None
            return False
    path_bytes = os.path.abspath(path).encode("utf-8")
    raw = np.ascontiguousarray(arr).tobytes()
    hdr = b"KBB1" + struct.pack(
        "<IQQIIIIII",
        len(path_bytes), header_size, stride, bmp_height, bpp, x0, y0, bw, bh,
    )
    try:
        _BMP_BLOCK_PROC.stdin.write(hdr)
        _BMP_BLOCK_PROC.stdin.write(path_bytes)
        _BMP_BLOCK_PROC.stdin.write(raw)
        _BMP_BLOCK_PROC.stdin.flush()
        reply = _BMP_BLOCK_PROC.stdout.read(5)
        if len(reply) != 5 or reply[:4] != b"KBB1" or reply[4] != 1:
            raise RuntimeError("bmp-block worker error")
        return True
    except (OSError, RuntimeError):
        try:
            _BMP_BLOCK_PROC.kill()
        except OSError:
            pass
        _BMP_BLOCK_PROC = None
        return False


class _BmpWriter:
    """Streaming bottom-up uncompressed BMP writer (24-bit RGB or 8-bit grayscale)."""

    def __init__(self, path: str, width: int, height: int, bpp: int = 3,
                 resume: bool = False) -> None:
        if bpp not in (1, 3):
            raise ValueError(f"unsupported bpp: {bpp}")
        self.path = path
        self.width = int(width)
        self.height = int(height)
        self.bpp = bpp
        self.stride = ((self.width * bpp + 3) // 4) * 4
        palette_size = 1024 if bpp == 1 else 0
        self.header_size = 54 + palette_size
        pixel_bytes = self.stride * self.height
        self.file_size = self.header_size + pixel_bytes

        if resume and os.path.exists(path) and os.path.getsize(path) == self.file_size:
            self._f = open(path, "r+b")
            return

        self._f = open(path, "w+b")
        # BMP headers store bfSize and biSizeImage as 32-bit unsigned ints, so
        # maps past 4 GiB must leave those optional fields as 0 instead of
        # overflowing struct 'I'. Strip readers use width/height/data_offset.
        hdr_file_size = self.file_size if self.file_size <= 0xFFFFFFFF else 0
        hdr_pixel_bytes = pixel_bytes if pixel_bytes <= 0xFFFFFFFF else 0
        file_hdr = struct.pack("<2sIHHI", b"BM", hdr_file_size, 0, 0, self.header_size)
        info_hdr = struct.pack(
            "<IiiHHIIiiII",
            40, self.width, self.height, 1, bpp * 8, 0, hdr_pixel_bytes, 0, 0,
            256 if bpp == 1 else 0, 0,
        )
        self._f.write(file_hdr)
        self._f.write(info_hdr)
        if bpp == 1:
            self._f.write(bytes(b for i in range(256) for b in (i, i, i, 0)))
        if pixel_bytes > 0:
            self._f.seek(self.file_size - 1)
            self._f.write(b"\x00")

    def write_block(self, x0: int, y0: int, arr: np.ndarray) -> None:
        bh, bw = arr.shape[:2]
        if bh <= 0 or bw <= 0:
            return
        self._f.flush()
        if _bmp_block_native(self.path, self.header_size, self.stride, self.height,
                             self.bpp, x0, y0, arr):
            return
        raw = np.ascontiguousarray(arr[:, :, ::-1]) if self.bpp == 3 else np.ascontiguousarray(arr)
        row_bytes = bw * self.bpp
        for dy in range(bh):
            bmp_y = self.height - 1 - (y0 + dy)
            self._f.seek(self.header_size + bmp_y * self.stride + x0 * self.bpp)
            self._f.write(raw[dy].tobytes()[:row_bytes])

    def flush(self) -> None:
        self._f.flush()

    def close(self) -> None:
        self._f.flush()
        self._f.close()

    def __enter__(self) -> "_BmpWriter":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def _sig_value(value) -> str | None:
    """A short, run-to-run stable stand-in for a render input in the resume sig."""
    import hashlib

    if value is None:
        return None
    if hasattr(value, "tobytes"):
        raw = value.tobytes()
    elif callable(value):
        raw = type(value).__name__.encode()
    else:
        text = repr(value)
        if " at 0x" in text:              # a default repr: its address changes every run
            text = type(value).__name__
        raw = text.encode()
    return hashlib.sha1(raw).hexdigest()[:16]


def _link_or_copy(src: str, dst: str) -> None:
    """Hardlink ``dst`` to ``src`` when on the same volume, else copy."""
    try:
        if os.path.exists(dst):
            os.remove(dst)
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def _feature_px_bbox(feat: OSMFeature, proj: Projector) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for ring in _feature_coords_px(feat, proj):
        for px, py in ring:
            xs.append(px)
            ys.append(py)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def render_workers() -> int:
    """How many chunks to draw at once: one a physical core, as far as the
    memory that is free goes. KNOXMAP_RENDER_WORKERS says otherwise (1: none)."""
    asked = os.environ.get("KNOXMAP_RENDER_WORKERS", "")
    if asked.isdigit() and int(asked) > 0:
        return int(asked)
    import knoxlog

    cores = max(1, (os.cpu_count() or 2) // 2)
    memory = knoxlog.memory_status()
    if memory is None:
        return min(cores, 2)
    return max(1, min(cores, 12, int(memory[1] / 1e9 / WORKER_GB)))


_STOP = None        # in a worker: the event that says the map was stopped


def _start_worker(stop) -> None:
    global _STOP
    _STOP = stop


class _Notes(logging.Handler):
    """Keeps what a worker logs, for the app's own log: a worker has none."""

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        self.lines: list[tuple[int, str]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append((record.levelno, record.getMessage()))


def _draw_in_worker(job: dict) -> tuple:
    notes = _Notes()
    package = logging.getLogger(__package__)
    package.addHandler(notes)
    try:
        return (*_draw_chunk(job, _STOP.is_set), notes.lines)
    finally:
        package.removeHandler(notes)


def _draw_chunk(job: dict, should_stop) -> tuple:
    """One chunk without its halo: (ground, vegetation, hierarchy, spawn map,
    structures). ``job`` is `render_chunked`'s: the window with its halo, the
    part of it to keep, the features near it and what to render them with."""
    from . import renderer as R

    hx0, hy0, hw, hh = job["window"]
    x0, y0, x1, y1 = job["keep"]
    proj = _SubProjector(job["proj"], hx0, hy0, hw, hh)
    out: dict = {}
    with global_tile_offset(hx0, hy0, extent=(job["proj"].width, job["proj"].height)):
        R.render(
            job["features"], proj.south, proj.west, proj.north, proj.east,
            should_stop=should_stop,
            _proj_override=proj, _skip_road_layout=True, _skip_infill=True,
            _rail_offset=(hx0, hy0), _write_geojson=False, _chunk_out=out,
            **job["options"],
        )
    box = (x0 - hx0, y0 - hy0, x1 - hx0, y1 - hy0)
    small = tuple(v // C.SPAWN_MAP_SCALE for v in box)
    small = (*small[:2], small[0] + (x1 - x0) // C.SPAWN_MAP_SCALE,
             small[1] + (y1 - y0) // C.SPAWN_MAP_SCALE)
    return tuple(
        np.ascontiguousarray(np.asarray(out[name].crop(crop).convert(mode)))
        for name, crop, mode in (("landscape", box, "RGB"), ("vegetation", box, "RGB"),
                                 ("hierarchy", box, "L"), ("spawn_map", small, "L"))
    ) + (out.get("structures"),)


def _drawn_chunks(jobs, count: int, workers: int, should_stop):
    """Yield ``(job, chunk)`` for each of ``count`` ``jobs``, in order.

    In ``workers`` processes when there are several; the rest are drawn here,
    one after another, when processes cannot be started or give out.
    """
    jobs = iter(jobs)
    waiting: list = []            # (job, future), oldest first
    workers = min(workers, count)
    if workers > 1:
        import multiprocessing
        from concurrent.futures import ProcessPoolExecutor, wait
        from concurrent.futures.process import BrokenProcessPool
        from pickle import PicklingError

        context = multiprocessing.get_context("spawn")
        stop = context.Event()
        pool = ProcessPoolExecutor(workers, mp_context=context,
                                   initializer=_start_worker, initargs=(stop,))
        try:
            while True:
                # One more than are being drawn: a finished chunk is held in
                # memory until the ones before it are stitched.
                while len(waiting) <= workers and (job := next(jobs, None)) is not None:
                    waiting.append((job, None))
                    waiting[-1] = (job, pool.submit(_draw_in_worker, job))
                if not waiting:
                    return
                job, future = waiting[0]
                while not wait([future], timeout=0.25).done:
                    knoxstop.check(should_stop, "the terrain")
                *chunk, notes = future.result()
                for level, line in notes:
                    _log.log(level, "%s", line)
                waiting.pop(0)
                yield job, chunk
        except (BrokenProcessPool, OSError, PicklingError, AttributeError, TypeError) as exc:
            _log.warning("chunks cannot be drawn in worker processes (%s: %s); "
                         "drawing them one at a time", type(exc).__name__, exc)
        finally:
            stop.set()
            pool.shutdown(wait=False, cancel_futures=True)
    for job in [job for job, _future in waiting]:
        yield job, _draw_chunk(job, should_stop)
    for job in jobs:
        yield job, _draw_chunk(job, should_stop)


def render_chunked(
    features: list[OSMFeature],
    south: float, west: float, north: float, east: float,
    meters_per_tile: float,
    output_dir: str, map_name: str,
    *,
    spawn_density: int = 10,
    tree_density: float = 1.0,
    forest_density: float = 1.0,
    forest_stand_m: float = 60,
    forest_edge_m: float = 30,
    forest_params=None,
    rotation: float = 0.0,
    osm_cache: str | None = None,
    osm_bbox: tuple[float, float, float, float] | None = None,
    shape: dict | None = None,
    straight_roads: int = 0,
    include_proposed_roads: int = 0,
    fill_frontage: int = 0,
    terrain_only: int = 0,
    landcover_for=None,
    climate=None,
    country: str | None = None,
    winter_look: str = "auto",
    elevation=None,
    elevation_span=None,
    should_stop=None,
    progress=None,
    render_progress=None,
    road_progress=None,
    chunk_cells: int = CHUNK_CELLS,
    halo_tiles: int = HALO_TILES,
):
    """Render cell-aligned chunks after preparing roads for the full map.

    Report chunks through progress and route links through road_progress.
    """
    from . import renderer as R
    from .rendering.forest_params import ForestParams

    t0 = time.perf_counter()
    # A chunk's window must start on a spawn-map pixel, or its spawn map is
    # resampled out of phase with the whole map's and the seams show.
    halo_tiles = -(-int(halo_tiles) // C.SPAWN_MAP_SCALE) * C.SPAWN_MAP_SCALE
    full_proj = Projector.build(south, west, north, east, meters_per_tile, rotation)
    cells_x, cells_y = full_proj.cell_grid()
    workers = render_workers() if cells_x * cells_y >= PARALLEL_FROM_CELLS else 1
    fp = forest_params or ForestParams(stand_m=forest_stand_m, edge_m=forest_edge_m)

    feats = [copy.copy(f) for f in features]
    if render_progress:
        render_progress(0.05, "Preparing roads")
    road_layout = int(straight_roads or 0)
    R._prepare_roads(feats, full_proj, road_layout, shape, output_dir, map_name,
                     should_stop=should_stop, progress=road_progress)

    if render_progress:
        render_progress(0.25, "Squaring parking & collecting features")
    from .rendering.parking import square_parking_lots
    square_parking_lots(feats, full_proj, classify, _is_polygon)

    clip = shape_px(shape, full_proj)
    houses_from_addresses = 0
    houses_infilled = 0
    infill_report: Counter = Counter()
    sheds_infilled = 0
    if not terrain_only:
        from .rendering.buildings import _houses_from_addresses
        from .rendering.infill import (GAP_FILL_IDS, _back_sheds, _drop_on_roads, _ground,
                                       _infill_frontage, _report_lines)

        buckets_g, b_feats_g, *_ = R._collect_global_features(
            feats, full_proj, clip, include_proposed_roads
        )
        veg_g = buckets_g.get("vegetation", [])
        # Footprint-file buildings that stand across a road, now that the roads
        # are where the game will have them (infill._drop_on_roads).
        b_feats_g, dropped = _drop_on_roads(buckets_g, b_feats_g, full_proj)
        if dropped:
            keep = {id(f) for f in b_feats_g}
            buckets_g["building"] = [f for f in buckets_g.get("building", []) if id(f) in keep]
            feats[:] = [f for f in feats if f.osm_id is None or not isinstance(f.osm_id, int)
                        or not (GAP_FILL_IDS[0] < f.osm_id < GAP_FILL_IDS[1])
                        or id(f) in keep]
        addressed = _houses_from_addresses(feats, b_feats_g, full_proj)
        if addressed:
            houses_from_addresses = len(addressed)
            feats.extend(addressed)
            b_feats_g = b_feats_g + addressed
            buckets_g["building"] = buckets_g.get("building", []) + addressed
        if fill_frontage and render_progress:
            render_progress(0.45, "Placing infill buildings")
        ground = _ground(buckets_g, veg_g, full_proj)
        if fill_frontage:
            infilled = _infill_frontage(
                buckets_g, veg_g, b_feats_g,
                full_proj, clip, extend_ends=(int(fill_frontage) != 2), report=infill_report,
                ground=ground,
            )
            if infill_report:
                print("street infill (what was made, and why gaps stayed empty):")
                print(chr(10).join(_report_lines(infill_report)))
            if infilled:
                houses_infilled = len(infilled)
                feats.extend(infilled)
                b_feats_g = b_feats_g + infilled
                buckets_g["building"] = buckets_g.get("building", []) + infilled
        if render_progress:
            render_progress(0.65, "Placing back sheds")
        sheds = _back_sheds(buckets_g, veg_g, b_feats_g, full_proj, clip, ground=ground)
        if sheds:
            sheds_infilled = len(sheds)
            feats.extend(sheds)

    if render_progress:
        render_progress(0.78, "Fitting railways")
    from .rendering.rails import global_rail_sections
    # A disused track lays no steel, so it fits no sections either: planning
    # them would paint rail tiles that paint_rails then refuses to draw.
    rail_feats = [f for f in feats
                  if classify(f.tags, _is_polygon(f)) == "railway"
                  and not rail_is_disused(f.tags)]
    rail_sections_global = global_rail_sections(rail_feats, full_proj, should_stop=should_stop)

    if render_progress:
        render_progress(0.90, "Indexing feature bounds")
    bboxes = [_feature_px_bbox(f, full_proj) for f in feats]

    os.makedirs(output_dir, exist_ok=True)
    landscape_path = os.path.join(output_dir, f"{map_name}.bmp")
    veg_path = os.path.join(output_dir, f"{map_name}_veg.bmp")
    hierarchy_path = os.path.join(output_dir, f"{map_name}_road_hierarchy.bmp")
    spawn_path = os.path.join(output_dir, f"{map_name}_ZombieSpawnMap.bmp")
    preview_path = os.path.join(output_dir, f"{map_name}_preview.png")

    w, h = full_proj.width, full_proj.height
    spawn_w = w // C.SPAWN_MAP_SCALE
    spawn_h = h // C.SPAWN_MAP_SCALE
    prev_scale = min(1.0, MAX_PREVIEW_DIM / max(w, h))
    prev_w = max(1, int(round(w * prev_scale)))
    prev_h = max(1, int(round(h * prev_scale)))
    preview_img = Image.new("RGB", (prev_w, prev_h), C.DARK_GRASS)

    x_ranges = [(c, min(cells_x, c + chunk_cells)) for c in range(0, cells_x, chunk_cells)]
    y_ranges = [(r, min(cells_y, r + chunk_cells)) for r in range(0, cells_y, chunk_cells)]
    total_chunks = len(x_ranges) * len(y_ranges)

    merged_bridges = 0
    merged_monuments = 0
    merged_tiles: list = []
    merged_steeples: list = []
    seen_struct_tiles: set[tuple[int, int, int, str]] = set()
    pad = max(96, halo_tiles)

    ckpt_path = os.path.join(output_dir, f".{map_name}_chunks.json")
    preview_wip_path = os.path.join(output_dir, f".{map_name}_preview_wip.png")
    sig = {
        "w": w, "h": h, "cells_x": cells_x, "cells_y": cells_y,
        "chunk_cells": chunk_cells, "halo_tiles": halo_tiles,
        "meters_per_tile": float(meters_per_tile), "rotation": float(rotation),
        "road_layout": road_layout, "terrain_only": int(terrain_only or 0),
        "fill_frontage": int(fill_frontage or 0),
        "spawn_density": int(spawn_density),
        "tree_density": float(tree_density),
        "forest_density": float(forest_density),
        # Everything else that changes the picture: a resumed render keeps the
        # chunks already done, so a sig that misses a setting stitches chunks
        # made under the old one in beside new ones.
        "forest_stand_m": float(forest_stand_m), "forest_edge_m": float(forest_edge_m),
        "forest_params": _sig_value(forest_params), "shape": _sig_value(shape),
        "straight_roads": int(straight_roads or 0),
        "include_proposed_roads": int(include_proposed_roads or 0),
        "landcover": landcover_for is not None, "climate": _sig_value(climate),
        "country": country or "", "winter_look": str(winter_look),
        "elevation": _sig_value(elevation), "features": _sig_value(
            sorted(f.osm_id for f in features if isinstance(f.osm_id, int))),
    }
    done_chunks: set[tuple[int, int]] = set()
    can_resume = False
    if os.path.exists(ckpt_path):
        try:
            with open(ckpt_path, encoding="utf-8") as cf:
                ckpt = json.load(cf)
            if ckpt.get("sig") == sig:
                done_chunks = {(int(c[0]), int(c[1])) for c in ckpt.get("done", [])}
                merged_bridges = int(ckpt.get("bridges", 0))
                merged_monuments = int(ckpt.get("monuments", 0))
                merged_tiles = list(ckpt.get("tiles", []))
                merged_steeples = list(ckpt.get("steeples", []))
                seen_struct_tiles = {
                    (int(r[0]), int(r[1]), int(r[2]), r[3])
                    for r in merged_tiles
                }
                if os.path.exists(preview_wip_path):
                    with Image.open(preview_wip_path) as pim:
                        preview_img = pim.convert("RGB")
                can_resume = True
                _log.info("chunked %s: resuming with %d/%d chunks already done",
                          map_name, len(done_chunks), total_chunks)
        except Exception:
            done_chunks.clear()
            can_resume = False

    def _stitch_chunk(idx, cx0, cy0, x0, y0, x1, y1, hx0, hy0,
                      land_arr, veg_arr, hier_arr, sp_arr, st):
        nonlocal merged_bridges, merged_monuments
        w_land.write_block(x0, y0, land_arr)
        w_veg.write_block(x0, y0, veg_arr)
        w_hier.write_block(x0, y0, hier_arr)
        w_spawn.write_block(x0 // C.SPAWN_MAP_SCALE, y0 // C.SPAWN_MAP_SCALE, sp_arr)

        px0 = int(round(x0 * prev_scale))
        py0 = int(round(y0 * prev_scale))
        px1 = min(prev_w, max(px0 + 1, int(round(x1 * prev_scale))))
        py1 = min(prev_h, max(py0 + 1, int(round(y1 * prev_scale))))
        p_arr = land_arr.copy()
        vm = veg_arr.any(axis=2)
        p_arr[vm] = veg_arr[vm]
        chunk_prev = Image.fromarray(p_arr).resize(
            (px1 - px0, py1 - py0), Image.Resampling.BILINEAR
        )
        preview_img.paste(chunk_prev, (px0, py0))

        if st:
            merged_bridges += int(st.get("bridges", 0))
            merged_monuments += int(st.get("monuments", 0))
            for sx, sy, storeys in st.get("steeples", []):
                if x0 <= sx + hx0 < x1 and y0 <= sy + hy0 < y1:
                    merged_steeples.append([sx + hx0, sy + hy0, storeys])
            for row in st.get("tiles", []):
                rx, ry, rz, rlayer, rtile = row
                gx = int(rx) + hx0
                gy = int(ry) + hy0
                if x0 <= gx < x1 and y0 <= gy < y1:
                    tkey = (gx, gy, int(rz), rlayer)
                    if tkey not in seen_struct_tiles:
                        seen_struct_tiles.add(tkey)
                        merged_tiles.append([gx, gy, int(rz), rlayer, rtile])

        w_land.flush()
        w_veg.flush()
        w_hier.flush()
        w_spawn.flush()
        done_chunks.add((cx0, cy0))
        knoxfiles.save(preview_img, preview_wip_path, format="PNG")
        knoxfiles.write(ckpt_path, {
            "sig": sig,
            "done": sorted(done_chunks),
            "bridges": merged_bridges,
            "monuments": merged_monuments,
            "tiles": merged_tiles,
            "steeples": merged_steeples,
        })
        _log.info("chunked %s: stitched chunk %d/%d (%d..%d, %d..%d)",
                  map_name, idx, total_chunks, x0, x1, y0, y1)

    with (
        _BmpWriter(landscape_path, w, h, 3, resume=can_resume) as w_land,
        _BmpWriter(veg_path, w, h, 3, resume=can_resume) as w_veg,
        _BmpWriter(hierarchy_path, w, h, 1, resume=can_resume) as w_hier,
        _BmpWriter(spawn_path, spawn_w, spawn_h, 1, resume=can_resume) as w_spawn,
        ThreadPoolExecutor(max_workers=1, thread_name_prefix="chunk_stitch") as stitch_pool,
    ):
        options = {
            "meters_per_tile": meters_per_tile, "output_dir": output_dir, "map_name": "chunk",
            "spawn_density": spawn_density, "tree_density": tree_density,
            "forest_density": forest_density, "forest_params": fp, "rotation": rotation,
            "shape": shape, "straight_roads": road_layout,
            "include_proposed_roads": include_proposed_roads,
            "fill_frontage": fill_frontage, "terrain_only": terrain_only,
            "landcover_for": landcover_for, "climate": climate, "country": country,
            "winter_look": winter_look, "elevation": elevation,
            "elevation_span": elevation_span, "_rail_override": rail_sections_global,
        }
        todo = [(idx, cx0, cy0, cx1, cy1) for idx, (cy0, cy1, cx0, cx1) in enumerate(
            ((*ys, *xs) for ys in y_ranges for xs in x_ranges), start=1)
            if (cx0, cy0) not in done_chunks]

        def jobs():
            """What each chunk is drawn from, made as it is asked for."""
            for idx, cx0, cy0, cx1, cy1 in todo:
                x0, y0 = cx0 * C.CELL_SIZE, cy0 * C.CELL_SIZE
                x1, y1 = cx1 * C.CELL_SIZE, cy1 * C.CELL_SIZE
                hx0, hy0 = max(0, x0 - halo_tiles), max(0, y0 - halo_tiles)
                hx1, hy1 = min(w, x1 + halo_tiles), min(h, y1 + halo_tiles)
                yield {
                    "chunk": (idx, cx0, cy0), "keep": (x0, y0, x1, y1),
                    "window": (hx0, hy0, hx1 - hx0, hy1 - hy0), "proj": full_proj,
                    "options": options,
                    "features": [
                        f for f, bb in zip(feats, bboxes)
                        if bb is None or (
                            bb[2] >= hx0 - pad and bb[0] <= hx1 + pad
                            and bb[3] >= hy0 - pad and bb[1] <= hy1 + pad
                        )
                    ],
                }

        pending_stitch = None
        drawn = total_chunks - len(todo)
        knoxstop.check(should_stop, "the terrain")
        if progress:
            progress(drawn, total_chunks)
        with closing(_drawn_chunks(jobs(), len(todo), workers, should_stop)) as chunks:
            for job, chunk in chunks:
                if pending_stitch is not None:
                    pending_stitch.result()
                pending_stitch = stitch_pool.submit(
                    _stitch_chunk, *job["chunk"], *job["keep"], *job["window"][:2], *chunk)
                drawn += 1
                knoxstop.check(should_stop, "the terrain")
                if progress and drawn < total_chunks:      # the last is told once stitched
                    progress(drawn, total_chunks)

        if pending_stitch is not None:
            pending_stitch.result()
        if progress:
            progress(total_chunks, total_chunks)

    for tmp_f in (ckpt_path, preview_wip_path):
        if os.path.exists(tmp_f):
            try:
                os.remove(tmp_f)
            except OSError:
                pass

    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = [
            pool.submit(_link_or_copy, landscape_path,
                        os.path.join(output_dir, f"{map_name}_ground_base.bmp")),
            pool.submit(_link_or_copy, veg_path,
                        os.path.join(output_dir, f"{map_name}_veg_base.bmp")),
            pool.submit(knoxfiles.save, preview_img, preview_path, format="PNG"),
        ]
        for fut in futs:
            fut.result()

    # Global GeoJSON/metadata outputs matching renderer.render().
    buckets, building_feats, indoor_feats, fence_feats, gate_feats, place_feats = (
        R._collect_global_features(feats, full_proj, clip, include_proposed_roads)
    )
    knoxfiles.write(os.path.join(output_dir, f"{map_name}_buildings.geojson"),
                    R._buildings_geojson(building_feats, indoor_feats))
    knoxfiles.write(os.path.join(output_dir, f"{map_name}_areas.geojson"),
                    R._areas_geojson(buckets))
    knoxfiles.write(os.path.join(output_dir, f"{map_name}_fences.geojson"),
                    R._lines_geojson(fence_feats, full_proj, clip))
    knoxfiles.write(os.path.join(output_dir, f"{map_name}_fence_openings.geojson"),
                    R._openings_geojson(gate_feats, buckets))
    knoxfiles.write(os.path.join(output_dir, f"{map_name}_structures.json"),
                    {"bridges": merged_bridges, "monuments": merged_monuments,
                     "tiles": merged_tiles, "steeples": merged_steeples})
    knoxfiles.write(os.path.join(output_dir, f"{map_name}_places.json"),
                    R._places(place_feats, full_proj), ensure_ascii=False)

    meta_path = os.path.join(output_dir, f"{map_name}_info.json")
    knoxfiles.write(meta_path, {
        "map_name": map_name,
        "bbox": {"south": south, "west": west, "north": north, "east": east},
        "rotation": rotation,
        "osm_cache": osm_cache,
        "straight_roads": road_layout,
        "include_proposed_roads": include_proposed_roads,
        "osm_bbox": list(osm_bbox) if osm_bbox else None,
        "shape": shape,
        "meters_per_tile": meters_per_tile,
        "width_tiles": w,
        "height_tiles": h,
        "cells_x": cells_x,
        "cells_y": cells_y,
        "spawn_density_max": spawn_density,
        "building_count": len(building_feats),
        "feature_count": sum(len(v) for v in buckets.values()),
        "houses_from_addresses": houses_from_addresses,
        "houses_infilled": houses_infilled,
        "street_infill_report": dict(infill_report),
        "sheds_infilled": sheds_infilled,
        "chunked": True,
        "chunk_count": total_chunks,
        "guide_reference": "Thuztor Mapping Guide v0.2",
    }, indent=2)

    _log.info("chunked %s: %dx%d (%d chunks) finished in %.2fs",
              map_name, w, h, total_chunks, time.perf_counter() - t0)
    return R.RenderResult(
        landscape_path=landscape_path,
        vegetation_path=veg_path,
        spawn_map_path=spawn_path,
        preview_path=preview_path,
        buildings_geojson_path=os.path.join(output_dir, f"{map_name}_buildings.geojson"),
        meta_path=meta_path,
        width=w,
        height=h,
        cells_x=cells_x,
        cells_y=cells_y,
    )
