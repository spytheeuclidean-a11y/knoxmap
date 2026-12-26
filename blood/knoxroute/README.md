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
$env:BLOOD_CPU = "generic"
blood check --all-errors
blood lint
blood test
blood build knoxroute.main --release -o knoxroute.exe
```

## Head-to-head benchmark vs Rust `knoxroute.exe` (`--release --opt 3 --lto thin`, `BLOOD_CPU=native`)

- **Binary size:** Blood **`406,528` bytes** (includes `PoolTasks` thread pool; single-threaded build was `163,328` bytes) vs Rust **`344,064` bytes**

| Mode | Rust | Blood | Rust / Blood | Winner | SHA-256 |
|---|---:|---:|---:|---|---|
| `--box-any 4k r=15` (`PoolTasks`) | `0.123s` | **`0.108s`** | **1.14×** | **Blood** | Exact match |
| `--clear-road-veg` (streaming) | `0.190s` | **`0.181s`** | **1.05×** | **Blood** | Exact match |
| `--box-any 2k r=5` (`PoolTasks`) | `0.053s` | **`0.052s`** | **1.02×** | **Blood** | Exact match |
| `--paint-kerbs` (`PoolTasks`) | `0.078s` | `0.086s` | 0.92× | Rust | Exact match |
| `--woodland` dense (streaming) | `0.149s` | `0.163s` | 0.91× | Rust | Exact match |
| `--woodland` sparse (`u8x32` SIMD) | `0.140s` | `0.161s` | 0.87× | Rust | Exact match |
| `--box-any 4k r=0` (`u8x32` SIMD) | `0.084s` | `0.097s` | 0.86× | Rust | Exact match |

### Optimizations applied
1. **Multi-threading (`std.tasks.par_for_chunks_mut` + `PoolTasks`)** on `box_any` (horizontal & vertical passes) and `paint_kerbs` (row classification).
2. **Strip-by-strip streaming (`StreamReader` via `std.sys.Stdio.read_in`)** with reusable buffer compaction — replaces `read_all_bytes` and cuts peak memory on multi-strip inputs.
3. **Explicit `std.simd.u8x32`** for `box_any` `radius == 0` normalization and `woodland` 32-pixel empty-mask fast-skip.
4. **Zero-copy in-place slicing + `@overflow(wrap)` + inline linear palette scan** (`palette_contains`).
5. Built with `--release --opt 3 --lto thin` (`BLOOD_CPU=generic` still recommended for distributing to older non-AVX2 CPUs).
