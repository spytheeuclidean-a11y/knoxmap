# Russia profile and Project Russia tiles

Status: design, not started. Follows `docs/REGIONAL_PROFILES.md` (the GB
profile); that document is the template and the mechanism this builds on.

## Goal

Maps of Russia, Belarus and Kazakhstan build the way those countries are
built: Soviet panel blocks standing in courtyards, brick and timber houses on
long plots behind tall fences, rows of garages, instead of Knox County's
detached weatherboard houses. A separate setting lets the map use the tiles of
the Project Russia mod (Build 42 port, Workshop 3832384016, mod id
`projectrussia_tiles_b42`), which Magnitogorsk and other post-Soviet maps
require.

Success: a map of Magnitogorsk, a Moscow-region town (Dolgoprudny, which the
mod has its own tiles for) and a wooden-house town further east look
recognisably Russian in-game, and US and GB maps build byte-identically to
before.

## Decisions taken

- **Countries:** `RU`, `BY`, `KZ` map to region `ru`. Other countries (the
  Baltics, the Caucasus, Ukraine) are not included: their building traditions
  differ, and adding one later is a single line in `COUNTRY_REGIONS`.
- **Kazakhstan has its own storey tables, not its own region.** `KZ` stays
  region `ru`, so every `region == "ru"` rule (yards, fences, garages, church
  domes, tiles) applies. `regional.table_key(region, country)` returns `"kz"`
  for a Kazakh map, and `area_level_pool` looks `KZ_AREA_OVERRIDES` up with it.
  Measured from OpenStreetMap for Almaty (about 116,000 buildings, 4,800 with a
  level count and an outline) and checked by hand against 17 untagged central
  buildings: long 1000-1600 m2 slabs are four or five storeys (Russia: half
  nine or more), small flats are taller, houses are one or two. A further
  Kazakh knob goes in the same way: a `"kz"` entry in the table it changes.
- **Detection is by country only**, from the Natural Earth country recorded in
  `<map>_knoxdata.json` (as for GB). Cyrillic names are not used: Ukraine,
  Bulgaria and Serbia write in Cyrillic too. With no country on record there
  is no fallback box (Russia's is too large to be safe), so an offline map
  builds the default way.
- **Toggle:** new setting `project_russia_tiles` with Auto, On and Off.
  - Auto: use the mod's tiles when the mod is installed and the region is `ru`.
  - On: use them on any map where the mod is installed.
  - Off: vanilla tiles only. `vanilla_tiles = 1` also forces this.
  - The `ru` architecture profile follows the region in every case, with
    vanilla tiles when the mod is not used.
- **Dependency:** the map's `mod.info` requires `projectrussia_tiles_b42` only
  when a tile from the mod was placed, so a vanilla-tile map loads without it.
- **Nothing from the mod is shipped.** Tiles are read from the player's
  Workshop folder, as Melos Tiles are.

## Mechanism (from the GB work)

`knoxbuild/regional.py` holds `COUNTRY_REGIONS`, `Profile`, `profile(region)`
and `detect_region`; GB fields reach the builder through `BuildingProfile`
(`knoxbuild/profile.py`) and the generator through `render(country=...)`.
The generator stage (ground, roads, aprons, yards, sheds) knows only the
country; the build stage knows the region. The Russia profile uses both, as GB
does. A knob joins `Profile` only when a step needs it, and every module's
constant stays as the US default.

## Architecture steps

Each is its own PR into `development`, in this order, checked in-game on a
named map like the GB steps. Numbers marked "measure" are first read off real
OSM data for the three test maps before they are written into code.

1. **Materials and roofs.** A `ru_house_styles()` pool built from catalog
   styles: precast panel and silicate or red brick for blocks, plaster, and
   timber with plank cladding for the private sector. Roofs: flat bitumen on
   blocks; pitched slate, corrugated sheet or profile metal on houses. No
   clapboard, siding or log-cabin styles from the US pool.
2. **Storeys.** `RU_AREA_OVERRIDES` and level tables: Soviet series of 5
   (khrushchyovka), 9 (brezhnevka) and 12 to 16 (towers), 2 to 3 for brick
   stalinka. A tagged `building:levels` always wins (Russian OSM tags it
   often). Untagged outlines use area-based pools; private houses are 1 to 2
   storeys. Measure the share of tagged levels per test map first.
3. **Micro-districts.** Blocks of flats stand in grass courtyards: no
   dense-block apron round them (as GB step 3), a pavement ring, parking along
   the road, trees. Each stair section gets a street-side entrance with a
   canopy. Uses the existing apartment "sections" layout.
4. **Private sector.** For houses outside blocks: long narrow plots, tall solid
   metal-sheet or timber fences with a gate and a wicket, outbuildings and a
   banya, greenhouses and woodpiles in the yard. Reuses `knoxbuild/yards.py`
   and `infill._back_sheds` with a `ru` country branch.
5. **Garage cooperatives.** `building=garages` cut into single garages with a
   frontage of about 3.5 m, reusing the GB lock-up cutter
   (`row_units(..., region=...)`).
6. **Street furniture.** Kiosks, bus shelters, above-ground heating pipes,
   birch and poplar planting. Parts depend on the tile track and may wait for it.

Out of scope here: interiors (Soviet flats, carpets on walls, small kitchens),
other countries, and a region picker. Interiors are a later spec, like GB.

## Tile track

Follows the Melos Tiles integration (`knoxpaths.melos_tiles_media()`,
`knoxmap_setup.add_melos_tiles`, `tools/make_melos_catalog.py`,
`knoxbuild/data/melos_catalog.json.gz`, `tests/test_melos_tiles.py`).

- `knoxpaths`: `PROJECT_RUSSIA_WORKSHOP_ID = "3832384016"`,
  `PROJECT_RUSSIA_MOD_ID = "projectrussia_tiles_b42"`,
  `project_russia_media()` (finds `mods/projectrussia_tiles_b42/media` in any
  Steam library) and `project_russia_ready()`.
- `tools/make_project_russia_catalog.py` reads the mod's `.tiles` definitions
  with `tools/extract_tiles.read_tiles_bin` and its `texturepacks`, and writes
  `knoxbuild/data/project_russia_catalog.json.gz`: wall, window, door, roof
  and furniture roles with the sheet names they use (for example
  `edit_ddd_RUS_Walls_house`, `edit_ddd_RUS_Doors_house_01`, `Dolgopa_01`,
  `roofs_ddd_01` to `04`, the `RusMovables` items). Only roles verified
  present in the packs go in, as for Melos (`_present_sprites`).
- `knoxmap_setup.add_project_russia_tiles`: extracts only the sheets in the
  catalog into the map tools, skipped quietly when the mod is not installed.
  The mod is 604 MB (246 MB is `PRtiles.pack`); the rest of it is not copied.
- `knoxbuild/settings.py`: `project_russia_tiles` (0 off, 1 on, 2 auto),
  validated like `vanilla_tiles`; the window shows Auto / On / Off.
- `knoxbuild/build.py`: resolves the setting once (mod ready and region),
  and the catalog tables are merged into the furniture, wall and window
  tables in the way `use_mod_tiles` does for Melos.
- `tools/make_map_mod.py`, `make_map_workshop.py`: add the required mod id
  when the map used its tiles.

The tile track can start after architecture step 1 and run in parallel with
steps 2 to 5; step 6 needs it.

## Testing

- Every PR: a US map and a GB map built before and after must match
  (`tools/regression_maps.py`).
- Unit tests per knob: detection (`RU`, `BY`, `KZ` give `ru`; `UA` does not;
  no country gives default), the setting's three values, the style pool, the
  storey tables, `row_units` for garages, the catalog loader (like
  `tests/test_melos_tiles.py`), and that `mod.info` requires the mod only when
  its tiles were used.
- In-game, with screenshots in each PR: Magnitogorsk (needs the mod), a
  Moscow-region town and a wooden-house town, each built twice, tiles Off and
  On.

## Risks and open questions

- The mod bundles many unrelated sets (asian style, Dylan's tiles, diederik's
  palooza, SimonMD's). Only the Russian-specific sheets are catalogued; which
  ones are worth using is settled when the catalog tool is written.
- Magnitogorsk and the test towns must be downloaded from OSM before step 1 can
  be measured. Their bounding boxes are chosen when the work starts.
- Whether the mod's `tiledefinitionsrus` furniture needs its `RusMovables`
  script items registered, or only the tile definitions, is checked with the
  first in-game build.
- A Kazakh map has yurts and steppe settlements the profile does not model;
  Kazakhstan gets the Soviet-block part of the profile and the default for the
  rest until measured.
