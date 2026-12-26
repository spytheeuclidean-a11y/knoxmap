# `blood/knoxroute`

A **Blood (`v0.0.23`)** port of the four pure-pixel/array terrain passes from [`rust/knoxroute/`](../../rust/knoxroute/), speaking the exact same little-endian binary stdin/stdout protocols:

- `--woodland` (`KWD1`) — woodland strip painting
- `--clear-road-veg` (`KRV1`) — clear vegetation on road, sidewalk, rail, and water pixels
- `--box-any` (`KBX1`) — O(W·H) separable 2D box dilation
- `--paint-kerbs` (`KRK1`) — real road kerb painting

Other `knoxroute` modes (`--line-fields`, `--bmp-block`, `--rails`, `--smooth-roads`, `--footprints`, default A* search) are not yet ported and return exit code `2` with a clear message.

## Build & test

```powershell
cd blood/knoxroute
$env:BLOOD_CPU = "native"   # use "generic" when distributing to older non-AVX2 CPUs
blood check --all-errors
blood lint
blood test
blood build knoxroute.main --release --opt 3 --lto thin -o knoxroute.exe
blood build knoxroute --emit cdylib --emit-header knoxroute_blood.h --release --opt 3 -o knoxroute_blood.dll
```

## 3-way benchmark: Rust exe vs Blood exe vs Blood DLL (in-process `ctypes`)

- **Rust `knoxroute.exe`:** `344,064` bytes
- **Blood `knoxroute.exe`:** `408,064` bytes (includes `PoolTasks` thread pool)
- **Blood `knoxroute_blood.dll`:** **`82,432` bytes** (**76% smaller than Rust**, zero pipe overhead)

| Mode | Rust exe | Blood exe | Blood / Rust | Blood DLL (`ctypes`) | Speedup vs Rust exe |
|---|---:|---:|---:|---:|---:|
| `--box-any 4k r=0 SIMD` | `0.075s` | `0.092s` | 0.82× | **`0.0058s`** | **13.1× faster** |
| `--woodland 512k` | `0.037s` | `0.043s` | 0.87× | **`0.0038s`** | **9.6× faster** |
| `--clear-road-veg 1M` | `0.040s` | `0.045s` | 0.89× | **`0.0057s`** | **7.0× faster** |
| `--box-any 2k r=5` | `0.050s` | `0.050s` | 1.00× | **`0.0115s`** | **4.3× faster** |
| `--box-any 4k r=15` | `0.116s` | **`0.103s`** | **1.12×** | **`0.0464s`** | **2.5× faster** |
| `--paint-kerbs 4x` | `0.064s` | **`0.057s`** | **1.13×** | — | — |

All outputs verified byte-for-byte identical to Rust `knoxroute.exe`.

### Optimizations applied
1. **In-process C ABI DLL (`ffi.blood` → `knoxroute_blood.dll` + `knoxroute_blood.h`)** — eliminates Windows pipe I/O completely when called via Python `ctypes` (**2.5×–13.1× faster** than Rust subprocess!).
2. **Multi-threading (`std.tasks.par_for_chunks_mut` + `PoolTasks`)** across `box_any` (horizontal, vertical, and `r=0` SIMD passes) and `paint_kerbs` (`road`, `sides`, and `kerb_classify_row` passes).
3. **Strip-by-strip streaming (`StreamReader` via `std.sys.Stdio.read_in`)** with buffer reuse on empty tail compaction.
4. **Explicit `std.simd.u8x32`** for `box_any` `radius == 0` normalization and `woodland` 32-pixel empty-mask fast-skip.
5. **Zero-copy in-place slicing + `@overflow(wrap)` + inline linear palette scan** (`palette_contains`).
