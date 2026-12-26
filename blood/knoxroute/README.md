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

## Head-to-head benchmark vs Rust `knoxroute.exe` (`BLOOD_CPU=generic`, `--release --opt 3`, best of 3)

- **Binary size:** Blood **`173,568` bytes** vs Rust **`344,064` bytes** (**50% smaller**)

| Mode | Output bytes | Rust | Blood (before) | Blood (optimized) | Rust / Blood | SHA-256 |
|---|---:|---:|---:|---:|---:|---|
| `--box-any` (2048×2048, r=5) | 4,194,308 | `0.068s` | `0.117s` | **`0.076s`** | **0.89×** (8 ms) | Exact match |
| `--paint-kerbs` (4×1024×512) | 6,291,472 | `0.070s` | `0.138s` | **`0.079s`** | **0.89×** (9 ms) | Exact match |
| `--woodland` (10×1024×512) | 31,457,320 | `0.174s` | `0.460s` | **`0.227s`** | **0.77×** (53 ms) | Exact match |
| `--clear-road-veg` (5×1024×1024) | 15,728,660 | `0.126s` | `0.284s` | **`0.163s`** | **0.77×** (37 ms) | Exact match |

### Optimizations applied
1. Zero-copy in-place slicing on `BinReader.data` (no per-strip `Vec<u8>` copy or output `Bytes` staging).
2. `@overflow(wrap)` on all 4 hot inner loops (`paint_woodland_inplace`, `clear_road_veg_inplace`, `dilate_box`, `paint_kerbs_core`).
3. Replaced `Set<u32>` hash lookups with inline linear scan (`palette_contains`) over tiny road/veg palettes.
4. Built with `--release --opt 3` (`BLOOD_CPU=generic`).

Remaining 8–53 ms gap vs Rust is primarily `read_all_bytes` buffering all strips before writing strip 1 (Rust streams strip-by-strip).
