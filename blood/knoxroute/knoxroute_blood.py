"""Optional in-process Python ctypes bridge to `knoxroute_blood.dll` / `.so` / `.dylib`.

Zero pipe overhead: 2.5x–13.1x faster than spawning Rust `knoxroute.exe`.
Returns `None` / `False` gracefully when the shared library is not present so
KnoxMap falls back cleanly to Rust `knoxroute.exe` or Python.
"""
from __future__ import annotations

import ctypes
import functools
import os
import sys
import threading

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB_NAME = {
    "win32": "knoxroute_blood.dll",
    "darwin": "libknoxroute_blood.dylib",
}.get(sys.platform, "libknoxroute_blood.so")

_LIB = None
_LOADED = False
_LOCK = threading.Lock()
_TLS = threading.local()


def _load():
    global _LIB, _LOADED
    if _LOADED:
        return _LIB
    with _LOCK:
        if _LOADED:
            return _LIB
        _LOADED = True
        path = os.path.join(_HERE, _LIB_NAME)
        if not os.path.isfile(path):
            return None
        try:
            lib = ctypes.CDLL(path)
            lib.blood_thread_enter.restype = ctypes.c_int32
            lib.kr_box_any.argtypes = [
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64,
            ]
            lib.kr_box_any.restype = ctypes.c_int32
            lib.kr_clear_road_veg.argtypes = [
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_uint32), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_uint32), ctypes.c_size_t,
                ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
            ]
            lib.kr_clear_road_veg.restype = ctypes.c_int32
            lib.kr_woodland.argtypes = [
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_char_p, ctypes.c_size_t,
            ]
            lib.kr_woodland.restype = ctypes.c_int32
            lib.kr_paint_kerbs.argtypes = [
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64,
                ctypes.POINTER(ctypes.c_uint32), ctypes.c_size_t,
                ctypes.c_uint32,
                ctypes.c_char_p, ctypes.c_size_t,
            ]
            lib.kr_paint_kerbs.restype = ctypes.c_int32
            lib.kr_line_fields.argtypes = [
                ctypes.c_int32, ctypes.c_int32,
                ctypes.c_uint64, ctypes.c_uint64,
                ctypes.c_double,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
            ]
            lib.kr_line_fields.restype = ctypes.c_int32
            lib.kr_smooth_roads.argtypes = [
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_uint64, ctypes.c_uint64,
                ctypes.POINTER(ctypes.c_uint32), ctypes.c_size_t,
                ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
                ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8,
                ctypes.POINTER(ctypes.c_uint32), ctypes.c_size_t,
            ]
            lib.kr_smooth_roads.restype = ctypes.c_int32
            _LIB = lib
        except OSError:
            _LIB = None
    return _LIB


def _ready():
    lib = _load()
    if lib is None:
        return None
    if not getattr(_TLS, "entered", False):
        lib.blood_thread_enter()
        _TLS.entered = True
    return lib


def available() -> bool:
    return _load() is not None


@functools.lru_cache(maxsize=64)
def _pack_pal_cached(vals: tuple[int, ...]) -> tuple:
    arr = (ctypes.c_uint32 * len(vals))(*vals)
    return arr, len(vals)


def _pack_pal(colours) -> tuple:
    vals = tuple((int(c[0]) << 16) | (int(c[1]) << 8) | int(c[2]) for c in colours)
    return _pack_pal_cached(vals)


def box_any(mask_bytes: bytes, width: int, height: int, radius: int) -> bytes | None:
    lib = _ready()
    if lib is None or width <= 0 or height <= 0 or radius < 0:
        return None
    n = width * height
    if len(mask_bytes) != n:
        return None
    out = ctypes.create_string_buffer(n)
    rc = lib.kr_box_any(mask_bytes, n, out, n, width, height, radius)
    return out.raw if rc == 0 else None


def clear_road_veg_bytes(
    veg_bytes: bytes,
    land_bytes: bytes,
    road_colours,
    veg_colours,
    veg_nothing: tuple[int, int, int],
) -> bytes | None:
    lib = _ready()
    if lib is None or len(veg_bytes) != len(land_bytes):
        return None
    r_arr, r_len = _pack_pal(road_colours)
    v_arr, v_len = _pack_pal(veg_colours)
    vb = ctypes.create_string_buffer(veg_bytes, len(veg_bytes))
    rc = lib.kr_clear_road_veg(
        vb, len(veg_bytes),
        land_bytes, len(land_bytes),
        r_arr, r_len,
        v_arr, v_len,
        int(veg_nothing[0]), int(veg_nothing[1]), int(veg_nothing[2]),
    )
    return vb.raw if rc == 0 else None


def paint_kerbs_bytes(
    ground_bytes: bytes,
    veg_bytes: bytes,
    width: int,
    height: int,
    out_y0: int,
    out_h: int,
    asphalt,
    pave_colour: tuple[int, int, int],
    kerb_colours,
) -> bytes | None:
    lib = _ready()
    if lib is None or len(kerb_colours) != 8:
        return None
    a_arr, a_len = _pack_pal(asphalt)
    pave_key = (int(pave_colour[0]) << 16) | (int(pave_colour[1]) << 8) | int(pave_colour[2])
    k_bytes = bytes(int(v) for c in kerb_colours for v in c)
    vb = ctypes.create_string_buffer(veg_bytes, len(veg_bytes))
    rc = lib.kr_paint_kerbs(
        ground_bytes, len(ground_bytes),
        vb, len(veg_bytes),
        width, height, out_y0, out_h,
        a_arr, a_len, pave_key,
        k_bytes, 24,
    )
    return vb.raw if rc == 0 else None


def woodland_bytes(
    veg_bytes: bytes,
    land_bytes: bytes,
    masks_bytes: bytes,
    colours_bytes: bytes,
) -> tuple[bytes, bytes] | None:
    lib = _ready()
    if lib is None or len(veg_bytes) != len(land_bytes) or len(colours_bytes) < 24:
        return None
    vb = ctypes.create_string_buffer(veg_bytes, len(veg_bytes))
    lb = ctypes.create_string_buffer(land_bytes, len(land_bytes))
    rc = lib.kr_woodland(
        vb, len(veg_bytes),
        lb, len(land_bytes),
        masks_bytes, len(masks_bytes),
        colours_bytes, 24,
    )
    return (vb.raw, lb.raw) if rc == 0 else None


def smooth_roads_bytes(
    ground_bytes: bytes,
    width: int,
    height: int,
    asphalt,
    pave_rgb: tuple[int, int, int],
    medium_grass_rgb: tuple[int, int, int],
    verge_colours,
) -> bytes | None:
    lib = _ready()
    if lib is None or width <= 0 or height <= 0:
        return None
    a_arr, a_len = _pack_pal(asphalt)
    v_arr, v_len = _pack_pal(verge_colours)
    gb = ctypes.create_string_buffer(ground_bytes, len(ground_bytes))
    rc = lib.kr_smooth_roads(
        gb, len(ground_bytes),
        width, height,
        a_arr, a_len,
        int(pave_rgb[0]), int(pave_rgb[1]), int(pave_rgb[2]),
        int(medium_grass_rgb[0]), int(medium_grass_rgb[1]), int(medium_grass_rgb[2]),
        v_arr, v_len,
    )
    return gb.raw if rc == 0 else None


def line_fields(
    x0: int, y0: int, width: int, height: int, far: float, pts: list[tuple[float, float]]
) -> tuple[list[float], list[float]] | None:
    lib = _ready()
    if lib is None:
        return None
    n = width * height
    flat = [v for p in pts for v in p]
    p_arr = (ctypes.c_double * len(flat))(*flat)
    dist = (ctypes.c_double * n)()
    way = (ctypes.c_double * n)()
    rc = lib.kr_line_fields(x0, y0, width, height, float(far), p_arr, len(flat), dist, n, way, n)
    if rc != 0:
        return None
    return list(dist), list(way)
