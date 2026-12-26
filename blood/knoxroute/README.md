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

## Head-to-head benchmark vs Rust `knoxroute.exe` (`BLOOD_CPU=generic`)

- **Binary size:** Blood **`181,760` bytes** vs Rust **`344,064` bytes** (**47% smaller**)

| Mode | Output bytes | Rust | Blood | Speed (Blood/Rust) | SHA-256 |
|---|---:|---:|---:|---:|---|
| `--box-any` (2048×2048, r=5) | 4,194,308 | `0.103s` | `0.117s` | **0.88×** | Exact match |
| `--paint-kerbs` (4×1024×512) | 6,291,472 | `0.100s` | `0.138s` | **0.72×** | Exact match |
| `--woodland` (10×1024×512) | 31,457,320 | `0.317s` | `0.460s` | **0.69×** | Exact match |
| `--clear-road-veg` (5×1024×1024) | 15,728,660 | `0.171s` | `0.284s` | **0.60×** | Exact match |

### Why Blood is currently 12–40% behind Rust here (easy optimization notes)
1. `BinReader.take()` copies stdin byte-by-byte into a fresh `Vec<u8>` instead of borrowing slices from stdin.
2. Blood keeps integer overflow checks enabled in `--release` (Rust disables them in release).
3. `clear_road_veg` uses `Set<u32>` hash lookups per pixel; a linear scan over 2–6 element palettes avoids hashing.
