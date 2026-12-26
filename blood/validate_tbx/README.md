# `blood/validate_tbx`

A zero-dependency **Blood (`v0.0.23`)** replacement for [`tools/validate_tbx.py`](../../tools/validate_tbx.py), validating Project Zomboid `.tbx` files against BuildingEd and `knoxlots` rules.

## Build & test

```powershell
# Export KnoxMap's authoritative category -> enum table from knoxbuild/catalog.py
python blood/validate_tbx/export_catalog.py blood/validate_tbx/catalog_enums.json

# Check, lint, test (all offline via MemFs), and build a portable release binary
cd blood/validate_tbx
$env:BLOOD_CPU = "generic"
blood check --all-errors
blood lint
blood test
blood build validate_tbx.main --release -o validate_tbx.exe
```

## Run

```powershell
.\validate_tbx.exe --catalog .\catalog_enums.json output\<map>\buildings
# Match Python without knoxlots:
.\validate_tbx.exe --catalog .\catalog_enums.json --no-knoxlots output\<map>\buildings
# Skip room-bounds furniture flaw checks:
.\validate_tbx.exe --catalog .\catalog_enums.json --no-flaws output\<map>\buildings
```

## Benchmark (Windows x64, `BLOOD_CPU=generic`)

| Map | Files | Result | Blood | Python | Speedup |
|---|---:|---|---:|---:|---:|
| `Test_IT_SanGimignano` (`--no-knoxlots`) | 466 | `276/466` (exact parity) | `0.842s` | `15.341s` | **18.2×** |
| `Ruscello` (`knoxlots=true`) | 710 | `710/710` | `1.145s` | — | — |
| `Sovicille` (`knoxlots=true`) | 788 | `788/788` | `1.348s` | — | — |

Binary size: **453,632 bytes** (no external runtime DLLs).
