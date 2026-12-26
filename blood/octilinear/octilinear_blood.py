"""Optional in-process Python ctypes bridge to `octilinear_blood.dll` / `.so` / `.dylib`."""
from __future__ import annotations

import ctypes
import os
import sys
import threading

_HERE = os.path.dirname(os.path.abspath(__file__))
_LIB_NAME = {
    "win32": "octilinear_blood.dll",
    "darwin": "liboctilinear_blood.dylib",
}.get(sys.platform, "liboctilinear_blood.so")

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
            lib.oct_simplify_dp.argtypes = [
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.c_double,
                ctypes.c_char_p, ctypes.c_size_t,
            ]
            lib.oct_simplify_dp.restype = ctypes.c_int32
            lib.oct_solve.argtypes = [
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_int32), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_int32), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.c_uint32,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
            ]
            lib.oct_solve.restype = ctypes.c_int32
            lib.oct_fit.argtypes = [
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_int32), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_int32), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.c_char_p, ctypes.c_size_t,
                ctypes.c_double, ctypes.c_double,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
            ]
            lib.oct_fit.restype = ctypes.c_int32
            lib.oct_blur_2d.argtypes = [
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
                ctypes.c_uint64, ctypes.c_uint64, ctypes.c_uint64,
                ctypes.POINTER(ctypes.c_double), ctypes.c_size_t,
            ]
            lib.oct_blur_2d.restype = ctypes.c_int32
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


def simplify_idx(pts: list[tuple[float, float]], tol: float) -> list[int] | None:
    lib = _ready()
    if lib is None:
        return None
    n = len(pts)
    flat = [v for p in pts for v in p]
    p_arr = (ctypes.c_double * len(flat))(*flat)
    keep = ctypes.create_string_buffer(n)
    rc = lib.oct_simplify_dp(p_arr, len(flat), float(tol), keep, n)
    if rc < 0:
        return None
    return [i for i, b in enumerate(keep.raw) if b]


def fit(p0, segs, normals, weights, pinned=None, hold=0.02, pinned_hold=50.0):
    import numpy as np
    lib = _ready()
    if lib is None:
        return None
    n_pts = len(p0)
    n_segs = len(segs)
    p0_c = np.ascontiguousarray(p0, dtype=np.float64).ravel()
    si_c = np.ascontiguousarray(segs[:, 0], dtype=np.int32)
    sj_c = np.ascontiguousarray(segs[:, 1], dtype=np.int32)
    nm_c = np.ascontiguousarray(normals, dtype=np.float64).ravel()
    wt_c = np.ascontiguousarray(weights, dtype=np.float64)
    pin_bytes = bytes(1 if v else 0 for v in pinned) if pinned is not None else bytes(n_pts)
    out = np.empty(2 * n_pts, dtype=np.float64)
    rc = lib.oct_fit(
        p0_c.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), p0_c.size,
        si_c.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)), si_c.size,
        sj_c.ctypes.data_as(ctypes.POINTER(ctypes.c_int32)), sj_c.size,
        nm_c.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), nm_c.size,
        wt_c.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), wt_c.size,
        pin_bytes, n_pts,
        float(hold), float(pinned_hold),
        out.ctypes.data_as(ctypes.POINTER(ctypes.c_double)), out.size,
    )
    return out.reshape((n_pts, 2)) if rc == 0 else None
