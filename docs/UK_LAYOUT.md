# The British layout (optional, Great Britain only)

`Settings.uk_layout`, off by default; in the window's Buildings tab, "British
layout (optional, UK maps only)", there while the area drawn or the map open is in Great Britain. The code is `knoxbuild/uk/`.

It runs inside Build, and only where `regional.detect_region` says `gb`. It
needs 1 m per tile, True map generation and a map small enough to be built in
one piece; otherwise it says why not and the map is built as if it were off.
Generate is not involved and none of its files are changed, so a Build with the
setting off gives the map back as it was.

## With the GB profile

The GB profile ([REGIONAL_PROFILES.md](REGIONAL_PROFILES.md)) works by rule of
thumb on any British map and stays on: styles, curtains, storeys, garages,
kerbside parking. This asks the survey instead, and replaces these of its steps:

| | GB profile | British layout |
|---|---|---|
| Where a building stands | KnoxMap's footprint fitting | its real block carried in whole |
| Rows | cut at 5.5 m | cut at their addresses where OSM has them, else at 5.5 m |
| Storeys OSM does not give | by footprint area | the LiDAR's ridge height |
| Back garden | a strip as wide as the house | its plot |
| Front boundary, back fence | per house | per street run, per block of gardens, from the LiDAR where it shows a hedge |
| What is in the garden | KnoxMap's yards | laid out by type |
| Shops, pubs | KnoxMap's own plans | the room solver's commercial programmes |

## What each file does

- `__init__.py`: what Build calls (`start`, `plan_rooms`, `finish`).
- `lidar.py`: the heights, from the Environment Agency's web coverage service.
- `mapdata.py`: the OSM download, where things are and where they are drawn.
- `placement.py`: buildings, blocks, lots, homes; the points inside them.
- `plots.py`: garden plots, fences and hedges.
- `garden_layout.py`, `gardens.json`, `gardens.py`: gardens.
- `rooms.py`, `shop_stairs.py` (roomy stairs, and doors between a shop's parts),
  and `knoxbuild/pub_uk.py` (a pub's bars).
- `grid.py`: label, dilate, nearest and the like in numpy, in place of scipy.

## What it fetches

Only the Environment Agency's 1 m LiDAR composite (last-return DSM, and DTM),
1 km tiles of the map's own ground, about 4 MB each, two a square kilometre.
They are cached in `cache/datasets/ea_lidar/`. England only. With no network,
no survey, or past 64 tiles it goes without: no registration, no storeys, no
hedges seen, and the rest as mapped.

Data © Environment Agency, Open Government Licence v3.0.

OR-Tools (optional, as for Planned house rooms) lays out the gardens, shops and
pubs. Without it the gardens are lawn and the shops and pubs are Build's own.
