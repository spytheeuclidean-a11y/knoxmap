# `blood/octilinear`

A **Blood (`v0.0.23`)** C-ABI library accelerating the pure math and geometry kernels from [`generator/octilinear.py`](../../generator/octilinear.py):

- `oct_simplify_dp` — Douglas-Peucker polyline simplification (`_simplify_idx`)
- `oct_solve` — conjugate-gradient normal-equations solver (`_solve`)
- `oct_fit` — two-stage firm + loose straightening (`_fit`)
- `oct_blur_2d` — 3-pass separable box blur (`_blur`)

## Build & test

```powershell
cd blood/octilinear
$env:BLOOD_CPU = "native"   # use "generic" when distributing to older non-AVX2 CPUs
blood check --all-errors
blood lint
blood test
blood build octilinear --emit cdylib --emit-header octilinear_blood.h --release --opt 3 -o octilinear_blood.dll
```
