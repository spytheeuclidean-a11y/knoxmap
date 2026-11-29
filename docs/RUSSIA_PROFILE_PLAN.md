# Russia profile and Project Russia tiles Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Maps of Russia, Belarus and Kazakhstan build with Russian architecture (region `ru`), and a `project_russia_tiles` setting lets them use the Project Russia mod's tiles.

**Architecture:** Mirror the GB profile: `ru` joins `COUNTRY_REGIONS`, each building step reads the region the way the `gb` branches do, and the generator stage keys on the country code. The mod's tiles follow the Melos Tiles pattern: a finder in `knoxpaths`, a generated catalog, a Setup extraction step, a build-time on/off decision and a `require=` line in the map's `mod.info`.

**Tech Stack:** Python 3, unittest/pytest, existing `knoxbuild`, `generator`, `tools` packages. No new dependencies.

**Spec:** `docs/RUSSIA_PROFILE.md`

## Global Constraints

- Countries: `RU`, `BY`, `KZ` map to region `ru`; nothing else (not `UA`, not the Baltics or the Caucasus).
- Detection is by Natural Earth country only; no Cyrillic-name rule and no fallback box for Russia.
- Setting `project_russia_tiles`: `auto` (default), `on`, `off`. `auto` = mod tiles when the mod is installed and the region is `ru`; `on` = whenever the mod is installed; `off` = vanilla. `vanilla_tiles = 1` forces off.
- Mod: Workshop id `3832384016`, mod id `projectrussia_tiles_b42` (folder `mods/projectrussia_tiles_b42/media`).
- `mod.info` requires the mod only when a map tile from it was placed.
- Nothing from the mod is committed or shipped; only the generated catalog JSON.
- US and GB output stay byte-identical (`tools/regression_maps.py` before/after).
- Each architecture task is its own PR into `development`; no rebasing, no force-push.
- Step 6 of the spec (street furniture) is not in this plan: it needs the tile track checked in-game first and gets its own plan.

## Review Focus

- A Russian map whose centre lies inside the Chinese box (Barnaul, 83.7E 53.3N, country `RU`): must be `ru`, not `cn` (Task 1).
- A Cyrillic-named map with no country on record (offline) or with country `UA`: must stay default (Task 1).
- A settings file from before the setting existed: loads with `project_russia_tiles == "auto"` (Task 2).
- Setting `on` with the mod not installed, or installed but not extracted by Setup: builds with vanilla tiles and writes no `require=` for the mod (Tasks 3, 6).
- A tagged `building:levels` beyond the map's `max_levels`, and a 1-tile-wide outline, on a `ru` map: clamped and built, no crash (Tasks 7, 8).

---

### Task 1: Region `ru` detection

**Files:**
- Modify: `knoxbuild/regional.py` (`COUNTRY_REGIONS` ~line 67, `PROFILES` ~line 83, `detect_region` ~line 127)
- Test: `tests/test_ru_region.py` (create)

**Interfaces:**
- Produces: `detect_region(geo, bbox, country)` returns `"ru"` for `RU`/`BY`/`KZ`; `profile("ru").code == "ru"`.

- [ ] **Step 1: Write the failing tests** in `tests/test_ru_region.py`, with names and assertions:
  - `test_russia_belarus_kazakhstan_are_ru`: `detect_region({"features": []}, None, c) == "ru"` for `"RU"`, `"BY"`, `"KZ"`, and for 40 Cyrillic-named features with the same countries.
  - `test_other_cyrillic_countries_are_not`: country `"UA"`, `"BG"`, `"RS"` and `None` with Cyrillic names give `None`.
  - `test_no_country_and_no_names_is_default_even_in_russia`: bbox centred at 58.98E 53.41N (Magnitogorsk), `country=None` gives `None`.
  - `test_russian_country_beats_the_chinese_box`: bbox centred at 83.7E 53.3N, no names, `country="RU"` gives `"ru"`.
  - `test_chinese_names_still_win`: 40 Han-named features, `country="RU"` gives `"cn"`.
  - `test_profile_ru`: `profile("ru").code == "ru"`.
- [ ] **Step 2: Run** `python -m pytest tests/test_ru_region.py -v -n0`. Expected: FAIL.
- [ ] **Step 3: Implement.** Add the three codes to `COUNTRY_REGIONS`, `"ru": Profile(code="ru")` to `PROFILES`, and in `detect_region`'s no-names branch try the country first: `(COUNTRY_REGIONS.get(country.upper()) if country else None) or _in_box(_BOXES, bbox) or _by_country(country, bbox)`. GB behaviour must not change (its box is outside the Chinese one).
- [ ] **Step 4: Run** the new tests and `tests/test_regional*.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(regional): RU, BY and KZ are region ru`.

### Task 2: `project_russia_tiles` setting

**Files:**
- Modify: `knoxbuild/settings.py` (field beside `vanilla_tiles` ~line 160; option tuple beside `ARCH_STYLE_OPTIONS` ~line 384; the options dict ~line 247), `web/checks.py:202`, `web/system.py` (~lines 483 and 493, where `arch_style` is listed)
- Test: `tests/test_ru_settings.py` (create)

**Interfaces:**
- Produces: `Settings.project_russia_tiles: str = "auto"`; `PROJECT_RUSSIA_TILES_OPTIONS = ("auto", "on", "off")`.

- [ ] **Step 1: Write the failing tests:** `test_default_is_auto` (`Settings().project_russia_tiles == "auto"`); `test_values_round_trip` (`"on"`, `"off"` survive `Settings.from_dict(...).to_dict()`); `test_unknown_value_falls_back_to_auto`; `test_old_settings_file_without_it_loads` (`from_dict({})`). Copy the pattern of the existing `arch_style` settings tests.
- [ ] **Step 2: Run** `python -m pytest tests/test_ru_settings.py -v -n0`. Expected: FAIL.
- [ ] **Step 3: Implement** the field, the option tuple and the dict entry; list it everywhere `arch_style` is listed in `web/`, with labels `Auto`, `On`, `Off` (the spec's 0/1/2 is encoded as `arch_style`-style strings).
- [ ] **Step 4: Run** the new tests plus `tests/test_settings*.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(settings): project_russia_tiles auto/on/off`.

### Task 3: Finding the mod

**Files:**
- Modify: `knoxpaths.py` (beside the Melos block, ~line 931)
- Test: `tests/test_project_russia_tiles.py` (create)

**Interfaces:**
- Produces: `PROJECT_RUSSIA_WORKSHOP_ID = "3832384016"`, `PROJECT_RUSSIA_MOD_ID = "projectrussia_tiles_b42"`, `project_russia_media() -> Path | None`, `project_russia_ready() -> bool`.

- [ ] **Step 1: Write the failing tests**, patching `knoxpaths._steam_libraries` to a temp library as `tests/test_melos_tiles.py` does: `test_media_found` (a temp `steamapps/workshop/content/108600/3832384016/mods/projectrussia_tiles_b42/media/texturepacks/PRtiles.pack` is returned); `test_media_missing_is_none`; `test_ready_needs_the_extracted_sheet` (false until `<tools>/Tiles/2x/edit_ddd_RUS_Walls_house.png` exists; patch `mapping_tools_dir`).
- [ ] **Step 2: Run** the file. Expected: FAIL.
- [ ] **Step 3: Implement** `project_russia_media()` like `melos_tiles_media()` but globbing `mods/projectrussia_tiles_b42/media` (this mod has no `common/` folder) and checking `texturepacks/PRtiles.pack`; `project_russia_ready()` like `melos_tiles_ready()` with the one sentinel sheet above.
- [ ] **Step 4: Run** the file. Expected: PASS.
- [ ] **Step 5: Commit** `feat(paths): find Project Russia Tiles`.

### Task 4: The catalog and its generator

**Files:**
- Create: `tools/make_project_russia_catalog.py`, `knoxbuild/data/project_russia_catalog.json.gz` (generated)
- Modify: `knoxbuild/catalog.py` (load beside `_MELOS`, ~line 396)
- Test: `tests/test_project_russia_tiles.py`

**Interfaces:**
- Consumes: `tools.extract_tiles.PackReader`, `read_tiles_bin` (as `tools/make_melos_catalog.py` does).
- Produces: `build_catalog(media: Path) -> dict` and the committed JSON with keys `PROJECT_RUSSIA_SHEETS` (list of sheet names), `RUS_EXTERIOR_WALLS` (`{group: [{"name", "entry"}]}`, groups `panel`, `brick`, `plaster`, `timber`), `RUS_INTERIOR_WALLS` (list, same item shape), `RUS_DOORS`, `RUS_ROOFS`, `FURNITURE`, `FURNITURE_LAYERS` (same shapes as the Melos tables). `catalog.py` exposes them as `C.RUS_EXTERIOR_WALLS` etc., defaulting to empty when the file lacks a key.

- [ ] **Step 1: Inspect the sheets.** Run `python tools/preview_catalog.py` (or extract with `tools/extract_tiles.py`) over the Russian-specific sheets: `edit_ddd_RUS_Walls_house`, `edit_ddd_RUS_Doors_house_01`, `edit_ddd_RUS_decor_house_01`, `edit_ddd_RUS_House_Furnace`, `Dolgopa_01`, `roofs_ddd_01` to `roofs_ddd_04`, `walls_exterior_roofs_ddd_01`, `walls_interior_house_ddd_01`, and the `RusMovables` items in `media/scripts/RusMovables.txt`. Record in the tool, as a constant table, which sheet and tile indices are a panel, brick, plaster or timber exterior wall, which are doors and roofs, and which furniture role each movable is. Note any sheet found unusable.
- [ ] **Step 2: Write the failing tests:** `test_catalog_has_walls_doors_and_roofs` (the committed catalog has at least 10 entries in `C.RUS_EXTERIOR_WALLS["panel"]` and in `["brick"]`, at least 5 in `RUS_DOORS`, at least 4 in `RUS_ROOFS`); `test_every_furniture_role_has_a_layer` (each key of `C.FURNITURE` from the catalog is in `FURNITURE_LAYERS`); `test_builder_skips_without_the_mod` (skipped when `knoxpaths.project_russia_media()` is `None`; otherwise `build_catalog` output equals the committed file).
- [ ] **Step 3: Implement** `build_catalog` following `build_melos_catalog`: keep only sprites present in the packs (`_present_sprites` equivalent over every pack that holds a listed sheet), write gzip JSON, add a `main()` that writes `knoxbuild/data/project_russia_catalog.json.gz`. Run it, commit the output.
- [ ] **Step 4: Run** the file. Expected: PASS (builder test skipped on machines without the mod).
- [ ] **Step 5: Commit** `feat(catalog): Project Russia tiles catalog and generator`.

### Task 5: Setup extracts the sheets

**Files:**
- Modify: `knoxmap_setup.py` (new `add_project_russia_tiles(tools: Path, tilesets: Path, two_x: Path) -> None`, called after `add_melos_tiles` ~line 504)
- Test: `tests/test_project_russia_tiles.py`

**Interfaces:**
- Consumes: `knoxpaths.project_russia_media()`, the catalog's `PROJECT_RUSSIA_SHEETS`.

- [ ] **Step 1: Write the failing tests:** `test_setup_skips_quietly_without_the_mod` (media `None`: no files written, `say` called once with a "not installed - skipping" message); `test_setup_adds_only_catalog_sheets` (patch `extract_tiles.extract_pack` and `read_tiles_bin` to record calls: only names in `PROJECT_RUSSIA_SHEETS` are requested, and `tilesets` gains one `file = <pack>/<name>` block per sheet, none twice on a second run).
- [ ] **Step 2: Run** the file. Expected: FAIL.
- [ ] **Step 3: Implement** like `add_melos_tiles`, but read every `*.tiles` definition in the media folder and iterate every `texturepacks/*.pack`, extracting a wanted sheet from the pack that holds it (as `_present_sprites` finds them) and writing that pack's name in the `file =` line. Never copy sheets outside the catalog.
- [ ] **Step 4: Run** the file. Expected: PASS.
- [ ] **Step 5: Commit** `feat(setup): extract Project Russia sheets`.

### Task 6: Build decision and the `require=` line

**Files:**
- Modify: `knoxbuild/layout/furnishing.py` (beside `use_mod_tiles`, ~line 921), `knoxbuild/build.py` (~line 1375), `tools/make_map_mod.py` (~lines 1075-1095)
- Test: `tests/test_project_russia_tiles.py`

**Interfaces:**
- Produces: `build.project_russia_wanted(setting: str, region: str | None, vanilla_tiles: int) -> bool` (pure: `vanilla_tiles` truthy gives `False`; `"off"` `False`; `"on"` `True`; `"auto"` `region == "ru"`); `furnishing.use_project_russia_tiles(allowed: bool) -> None` and `furnishing._project_russia_ready() -> bool` (allowed and `knoxpaths.project_russia_ready()`, asked once and cached, like `_melos_ready`).

- [ ] **Step 1: Write the failing tests:** `test_wanted_truth_table` (all 3 settings x `"ru"`/`"gb"`/`None` x `vanilla_tiles` 0/1 against the rule above); `test_not_ready_when_mod_missing` (patch `knoxpaths.project_russia_ready` to `False`, `use_project_russia_tiles(True)`, `_project_russia_ready()` is `False`); `test_mod_info_requires_it_only_when_used` (build a fake `cells` list as the `make_map_mod` melos test does: a `.lotheader` containing a catalog sheet name adds `projectrussia_tiles_b42` to `require=`; without one, no require line for it; both Melos and Russia present give both ids once each).
- [ ] **Step 2: Run** the file. Expected: FAIL.
- [ ] **Step 3: Implement** the three pieces. In `build.py` call `use_project_russia_tiles(project_russia_wanted(settings.project_russia_tiles, region, settings.vanilla_tiles))` next to `use_mod_tiles(...)` and keep it after the region is detected. In `make_map_mod.py` compute `uses_russia` by checking each catalog sheet name in the `.lotheader` bytes and append `kp.PROJECT_RUSSIA_MOD_ID`.
- [ ] **Step 4: Run** the file plus `tests/test_melos_tiles.py`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(build): Project Russia tiles on a setting, required only when used`.

### Task 7: Materials and roofs (spec step 1)

**Files:**
- Modify: `knoxbuild/regional.py` (new section beside `gb_house_styles`), `knoxbuild/build.py` (`pick_style`, ~line 943)
- Test: `tests/test_ru_styles.py` (create)

**Interfaces:**
- Consumes: `C.HOUSE_STYLES`, `C.RUS_EXTERIOR_WALLS` (Task 4), `furnishing._project_russia_ready()` (Task 6).
- Produces: `regional.ru_house_styles(kind: str | None) -> list[dict]` where `kind` is `"apartment"` or anything else (houses); `RU_BASES = {"apartment": ("panel", "panel", "brick", "brick", "painted"), "house": ("timber", "timber", "brick", "render", "painted")}`.

- [ ] **Step 1: Write the failing tests:** `test_pool_has_no_american_wood` (no returned style name contains `clapboard`, `siding`, `logs` or `trailer`); `test_blocks_are_flat_roofed` (apartment styles' roofs equal those of `regional._flat_roofed` output); `test_houses_keep_pitched_roofs`; `test_mod_walls_join_the_pool_when_ready` (with `_project_russia_ready` patched `True`, the apartment pool also contains a style whose `exterior` is in `C.RUS_EXTERIOR_WALLS["panel"]`; patched `False`, it does not); `test_pick_style_region_ru` (200 tile positions, `pick_style(..., region="ru")` never returns an excluded name); `test_other_regions_unchanged` (`pick_style` for `None` and `"gb"` returns what it did, compared with a recorded 50-position sample).
- [ ] **Step 2: Run** the file. Expected: FAIL.
- [ ] **Step 3: Implement** `ru_house_styles` from `RU_BASES` the way `gb_house_styles` composes `_british` (shutters kept on `timber`, removed elsewhere), flat roofs for apartments via `_flat_roofed`, and the mod walls appended as `ru_<name>` variants as `_melos_house_styles` does. Add an `elif region == "ru":` branch in `pick_style`, passing `kind`.
- [ ] **Step 4: Run** the file and `tests/test_gb_*.py tests/test_melos_tiles.py`. Expected: PASS.
- [ ] **Step 5: Build a regression map** with `tools/regression_maps.py` before and after; the US and GB maps must be byte-identical.
- [ ] **Step 6: Commit and open a PR** `feat(regional): Russian materials and roofs`; the PR notes the in-game check (Magnitogorsk, Dolgoprudny, Tomsk; tiles Off and On).

### Task 8: Storeys (spec step 2)

**Files:**
- Modify: `knoxbuild/regional.py` (`_AREA_OVERRIDES`, ~line 325), `knoxbuild/build.py` (any `region == "gb"` storey branch that needs a `ru` twin, ~lines 1808 and 1908)
- Test: `tests/test_ru_levels.py` (create)

**Interfaces:**
- Produces: `RU_AREA_OVERRIDES` in the shape of `GB_AREA_OVERRIDES`; `_AREA_OVERRIDES["ru"]`.

- [ ] **Step 1: Measure.** Generate the three test maps through the app (centres: Magnitogorsk 53.407N 58.980E, Dolgoprudny 55.943N 37.514E, Tomsk 56.488N 84.975E, about 2 x 2 km each; this downloads OSM data and needs your go-ahead). For each, count `building:levels` among tagged buildings by kind and footprint band. Record the histogram in the PR.
- [ ] **Step 2: Write the failing tests:** `test_apartment_pools` (`area_level_pool("apartment", 300, "ru")` is a pool whose values are a subset of `{5, 9}` with 5 the most common; at 900 m2 it includes values from `{9, 12, 16}`); `test_houses_are_one_or_two` (`area_level_pool(None, 80, "ru")` values are within `{1, 2}`); `test_tagged_levels_beat_the_table` and `test_clamped_by_max_levels` (a tagged 16 with `max_levels` 6 builds 6 storeys); `test_us_and_gb_pools_unchanged`.
- [ ] **Step 3: Run** the file. Expected: FAIL.
- [ ] **Step 4: Implement** `RU_AREA_OVERRIDES`, starting from `{"apartment": ((300, (5, 5, 5, 9)), (600, (5, 9, 9)), (None, (9, 9, 12, 16))), None: ((120, (1, 1, 2)), (None, (2, 2, 3)))}`; adjust the numbers to the Step 1 histogram and say so in the PR.
- [ ] **Step 5: Run** the file and the level tests for GB and CN. Expected: PASS.
- [ ] **Step 6: Regression map** before/after for US and GB. Expected: identical.
- [ ] **Step 7: Commit and open a PR** `feat(regional): Russian storey tables`.

### Task 9: Micro-districts (spec step 3)

**Files:**
- Modify: `generator/rendering/roads.py` (`_pave_dense_ground`, ~line 547; the generator does not import `knoxbuild`), `knoxbuild/build.py` (entrance canopy placement, if the catalog has a canopy role)
- Test: `tests/test_ru_courtyards.py` (create), reusing `tests/test_gb_front.py`'s `run`/`building` helpers

**Interfaces:**
- Produces: `roads.RU_COUNTRIES = frozenset({"RU", "BY", "KZ"})`, used so that for these countries `building=apartments`, `residential` and `yes` outlines over `GB_HOUSE_MAX_M2` get no dense-block apron.

- [ ] **Step 1: Write the failing tests:** `test_blocks_of_flats_get_no_apron_in_russia` (two 60 x 12 m `apartments` outlines in a built-up block, `country="RU"`: `paved_fraction == 0.0`; the same with `country=None` is greater than 0.2); `test_belarus_and_kazakhstan_too`; `test_works_still_get_one` (`building=industrial` keeps the apron); `test_country_codes_match_regional` (`roads.RU_COUNTRIES == {c for c, r in regional.COUNTRY_REGIONS.items() if r == "ru"}`).
- [ ] **Step 2: Run** the file. Expected: FAIL.
- [ ] **Step 3: Implement** `RU_COUNTRIES` and the extra `home`-like condition in `_pave_dense_ground`. Thread `country` as GB does (already passed to every chunk).
- [ ] **Step 4: Entrances.** If `C.RUS_DOORS` or the catalog holds a canopy (porch roof) tile, place one over each street-side stair-section entrance of a `ru` apartment block when mod tiles are ready; add `test_canopy_only_with_mod_tiles`. If no canopy tile exists in the mod, skip this step and say so in the PR.
- [ ] **Step 5: Run** the file and `tests/test_gb_front.py tests/test_dense_blocks.py`. Expected: PASS. Regression maps identical.
- [ ] **Step 6: Commit and open a PR** `feat(render): Russian courtyards get no apron`.

### Task 10: Private sector (spec step 4)

**Files:**
- Modify: `knoxbuild/yards.py` (`yard_plan`, `_front_boundary`: add `region == "ru"` beside the `"gb"` branches), `generator/rendering/infill.py` (`_back_sheds`, ~line 873: `country in RU_COUNTRIES`)
- Test: `tests/test_ru_yards.py` (create), modelled on the GB yard tests

**Interfaces:**
- Produces: constants `RU_YARD_DEPTH = 24`, `RU_FENCE_SHARE = 0.98`, `RU_TALL_SHARE = 0.7` (tall solid fence, the rest `short_wooden`), `RU_SHED_SHARE = 0.7`, `RU_SHED_SIZE_M = ((3.0, 5.0), (3.0, 4.0))`, `RU_SHED_BACK_M = (8, 14)`.

- [ ] **Step 1: Write the failing tests** (patterns copied from the GB yard tests): `test_back_fence_is_tall_and_nearly_universal` (over 200 seeds `yard_plan(..., region="ru")` fences at least 95% and picks `tall_wooden` between 60% and 80%); `test_garden_is_deep` (depth is `RU_YARD_DEPTH`); `test_front_is_a_solid_fence_with_a_gate` (`_front_boundary` for a `ru` house has a gate gap at the front door and no open-plan fronts); `test_sheds_are_bigger_and_further_back` (with `country="RU"` more than half of houses from 35 m2 get one, 8-14 m behind the house); `test_gb_and_default_unchanged`.
- [ ] **Step 2: Run** the file. Expected: FAIL.
- [ ] **Step 3: Implement** by adding the `ru` values where the `gb` ones are read (`GB_YARD_DEPTH`, the fence-style picks, `_back_sheds` sizes), keeping each constant at the top of its module.
- [ ] **Step 4: Greenhouses and woodpiles.** If the catalog has a greenhouse or woodpile role (`greenhouse*`, `CLH_Firewood` sheets), add one per yard at `RU_EXTRAS_SHARE = 0.3` when mod tiles are ready, with `test_extras_only_with_mod_tiles`; otherwise note in the PR that they wait for the catalog.
- [ ] **Step 5: Run** the file and `tests/test_gb_*yard*.py`. Expected: PASS. Regression maps identical.
- [ ] **Step 6: Commit and open a PR** `feat(regional): Russian private plots`.

### Task 11: Garage cooperatives (spec step 5)

**Files:**
- Modify: `knoxbuild/build.py` (`row_units`, ~line 387), `knoxbuild/regional.py` (constant)
- Test: `tests/test_ru_garages.py` (create), modelled on the GB lock-up test

**Interfaces:**
- Produces: `regional.RU_GARAGE_FRONTAGE_M = 3.5`; `row_units(..., region="ru")` cuts `building=garages` into one garage per that frontage.

- [ ] **Step 1: Write the failing tests:** `test_a_garage_row_is_cut_at_three_and_a_half_metres` (a 35 x 6 outline gives 10 units, each at least `footprint.MIN_ROOM_SIDE` wide); `test_nothing_narrower_than_a_room` (a 14 m outline never yields a unit under `MIN_ROOM_SIDE`); `test_gb_still_five_metres`; `test_other_kinds_not_cut`.
- [ ] **Step 2: Run** the file. Expected: FAIL.
- [ ] **Step 3: Implement** by widening the GB lock-up branch to `region in ("gb", "ru")` with the frontage taken from a `{"gb": GB_LOCKUP_FRONTAGE_M, "ru": RU_GARAGE_FRONTAGE_M}` lookup.
- [ ] **Step 4: Run** the file and `tests/test_gb_garages*.py`. Expected: PASS. Regression maps identical.
- [ ] **Step 5: Commit and open a PR** `feat(regional): Russian garage cooperatives`.

---

## Self-review

- **Spec coverage:** countries and detection (Task 1), toggle (Tasks 2, 6), dependency line (Task 6), tile track (Tasks 3-5), steps 1-5 (Tasks 7-11). Step 6 (street furniture) is out by decision, stated in Global Constraints. Testing section: regression maps and in-game checks are in Tasks 7-11; per-knob unit tests are in every task.
- **Types:** `project_russia_wanted`, `use_project_russia_tiles`, `_project_russia_ready`, `project_russia_media`, `project_russia_ready`, `ru_house_styles(kind)`, `RU_COUNTRIES`, `RU_GARAGE_FRONTAGE_M` are defined once and used with the same names later.
- **Known judgement calls left to the implementer, each recorded in its PR:** which tiles count as panel, brick, plaster and timber (Task 4, by looking at the sheets), the storey numbers after measuring (Task 8), and whether canopy, greenhouse and woodpile tiles exist (Tasks 9, 10).
