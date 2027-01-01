## 1.8.8.3

**Build your map again to get these fixes.**

- **Fixed missing walls and floating doors on big maps** (`d0f863d`). When a
  map has more rooms than the game can save, KnoxMap joins some of them, and
  the walls between them went too, mostly in mansions and large Russian maps.
  Those walls now stay, and none of them crosses a basement staircase.
- **Russian maps without the Project Russia mod** no longer use the mod's wall
  tiles for rooms, which showed as missing walls (`d0f863d`).
- **Garages no longer take a wall off the house next door** (`d0f863d`). A
  small garage is widened to fit a car only where the ground is free;
  otherwise it keeps its mapped size.
- **Balconies on Russian blocks keep their walls, rails and glass** where a
  porch roof meets them (`d0f863d`).

## 1.8.8.2

- **Fixed `1.8.8.1` dropping buildings during compile validation** (`5ffaebf`).
  Explicit interior walls emitted between adjacent same-name rooms now set
  `Tile="0"` instead of an `interior_walls` index, fixing the
  `wall Tile is interior_walls, not exterior_walls` rejection that dropped
  buildings before compile.
- **Piers mapped from the sea end keep their side piers** (`9befe69`, `dd57984`).
  A side pier near the far end was joined near the shore instead; pier huts now
  translate with snapped finger piers, and multi-hop wet piers snap in order.
- **Italian bell towers keep off buildings and pitches on very large maps**
  (`9befe69`, `dd57984`).
- **Kitchens in Russian flats have their table and chairs again**, and other
  kitchens no longer get a second table (`9befe69`, `dd57984`).
- **The Zones tab opens again**, and asks once more if its settings could not be
  read. Loot overrides are no longer offered there as a box for a number, and
  drawn-zone `loot_overrides` are wired without dead multiplier references
  (`9befe69`, `dd57984`).
- **Additional audit fixes & translations** (`dd57984`, `ed3b184`):
  - Track adding/clearing blank text/hidden settings (incl. `loot_overrides`,
    `building_mix`, `region_override`) on opened maps.
  - Exclude `railing`/`open_edge` from narrow-terrace window spots; fall back to
    pairwise intersections on Overture `TopologyException`.
  - Classify `loot_overrides` as `"text"` in `/api/settings`, use `_map_dir()`
    in `/api/forecast`, isolate loot/zone Lua writers in `make_map_mod.py`, and
    guard `Refresh PZ` in `loot_editor.js`.
  - Updated language templates/translations (`english.txt`, `russian.txt`,
    `espanol.txt`, `portugues_brasil.txt`) and test baselines.

## 1.8.8.1

- **Fixed missing dividing walls in large buildings and mansions.** In
  `knoxbuild/tbx.py`, every interior boundary shared by two different room IDs
  with the same game `<room Name="...">` (such as `bathroom`/`bathroom`,
  `hall`/`hall`, `office`/`office`, or `storage`/`storage`) is now emitted as
  an explicit `<object type="wall">` carrying the room's `InteriorTile`, `Tile`,
  and `InteriorTrim`, preventing `BuildingEd`/`PZWorldEd` from merging them and
  dropping the wall.
- **Fixed trees spawning inside building footprints and courtyard recesses.**
  `knoxbuild/yards.py` now checks `TREE_CLEAR_TILES` clearance against
  `occupied` in `_dress_non_home_surroundings()` and `_dress_open_yards()`, and
  re-runs `_clear_trees_near_walls(veg, occ)` at the end of `paint_paths()`
  after all planting passes finish.

## 1.8.8

- **Switch between stable releases and unstable builds from the version menu** (#306).
  Click the version at the top and pick one: the newest of that kind downloads
  and goes in on restart, and you can switch back the same way. Stable releases
  and pre-release builds stay on separate channels (`updater.py`).
- **Cafe tables, chairs and potted plants stay off the road** (#306). On
  Italian maps they were put out on any paving by a shop or a block of flats,
  streets, car parks and gravel drives included. **Build again to see it.**
- **Fixed missing lifts, inaccessible shed rooms and lost ground-floor venues** (#307)
  on constrained footprints.
- **Planning diagnostics report** (#308). Records planning decisions for mapped
  entrances and layout findings (`knoxbuild/planning.py`).
- **Keep mapped apartment entrances on their sections** (#309) and route
  secondary main doors to their matching section.
- **Building Loot Editor** (replaces legacy multiplier/quota/cache sliders).
  - Open **Gameplay → Customize Loot by Building…** to edit spawn weights by
    **Category → Subtype → Item** directly from your installed Project Zomboid
    `ProceduralDistributions.lua` (Build 42: 1,387 tables, 3,131 unique items).
  - Always-visible **Add any item** bar sorted alphabetically (`A–Z`, `Z–A`,
    `ID`) lets you inject any item — including items that never spawned there
    and custom/mod `Base.*` IDs — via `table.insert` in `KnoxMapLoot_<id>.lua`
    without rebuilding the map.
  - Keeps **Firearms policy** (`knoxbuild/guns.py`), **Guaranteed rifle**,
    smart building-to-room specialization, and `<map>_loot_audit.json`.
  - Removed the redundant `cache_*`, `loot_*`, `trim_filler`, and `min_*`
    sliders/quotas.
- **Attached garage chance setting (`garage_chance`).** Adjust the share of
  eligible houses that receive an attached garage (`0.0`–`1.0`, default `0.4`)
  under **Buildings → Advanced → Garages**. At the default, regional profiles
  (`GB`, `JP`) keep their own share.
- **Fixed missing buildings in `fill_gaps` and central blocks.**
  - Validated/repaired Microsoft & Overture candidate polygons and guarded GEOS
    `TopologyException` in `generator/overture.py` (recovers 830 missing
    buildings on Manfredonia).
  - Kept `PALE_CONCRETE` sidewalks as pavement (`weight 1`) under
    `road_hierarchy` (`knoxbuild/street_context.py`).
  - Kept large mistagged `building=roof` footprints (>= 80 m², excluding fuel,
    shelter, parking, and bicycle parking).
  - Split long shallow coastal strips (`< 5m` deep, `>= 22m` long, `>= 5x` aspect).
- **Fixed obsolete shoreline tiles, chunked piers, and finger piers.**
  - Replaced obsolete `floors_exterior_natural_01_12` (`Gravel Dirt`) with
    `lightgravel` in `worlded/patch_rules_roads.py`.
  - Built global structures (piers, bridges, monuments, campanili) once during
    chunked builds so all structure lots are preserved.
  - Snapped branching marina finger piers onto rotated parent pier decks.
- **Thin apartment basements keep hallways walkable.** `knoxbuild/basements.py`
  now subtracts upstairs staircase footprints when checking room connectivity
  before placing a basement stairwell.
- **Compact kitchen fallbacks across all profiles.** Removed the
  `interior.plan_rules` gate on `_kitchen_corner` and `_kitchen_table` so small
  houses reliably receive a fridge, sink, stove, table, and chairs.
- **Refactored window placement** into `knoxbuild/layout/windows.py`.
- **Outdoor chairs, flat entrances, Italian campanili, roofs, and speedups.**
  - Outdoor chairs face their table; no bins/benches/bushes on outdoor furniture.
  - Street doors of blocks of flats open into their corridor or a lobby.
  - Italian bell towers are stone campanili and squares use grey stone setts.
  - Basement stairs stand against a wall behind a wall and a door.
  - One job at a time per map; irregular buildings get one wing-based roof plan;
    porches keep house walls behind them without knoxlots cell workers.
  - Parallel terrain chunks and better building worker balancing make generation
    and building 2–3x faster and deterministic.

## 1.8.7.9.3

> **Unstable pre-release from `development`** — uses its own pre-release update channel (`updater.py`) so regular stable releases (`1.8.7.9`) never pull from `development`.

- **Fixed `fill_gaps` aborting on invalid Microsoft/Overture footprints.** `generator/overture.py` (`only_missing`) now validates/repairs candidate polygons with `buffer(0)` and guards `here.intersection(unary_union(...))` per candidate so a single GEOS `TopologyException` can no longer drop every valid missing building (on Manfredonia, recovers **830** Microsoft buildings that were previously lost, restoring anchors for `fill_frontage`).
- **Blood upgraded from `0.0.25` to `0.0.26`.** Raised toolchain pins across `blood/validate_tbx`, `blood/knoxroute`, `blood/octilinear`, and `.github/workflows/blood.yml` (all checks, lints, and tests pass with **0** lint findings).
- **Pre-release-only Blood CI gate.** `.github/workflows/release.yml` now only builds and bundles Blood binaries on 5-part unstable pre-release tags (`prerelease == 'yes'`) and matches `actions/upload-artifact@v4`'s subdirectory layout.

## 1.8.7.9.2

> **Unstable pre-release from `development`** — uses its own pre-release update channel (`updater.py`) so regular stable releases (`1.8.7.9`) never pull from `development`.

- **Blood speedups bundled for all users.** `.github/workflows/release.yml` now builds and packages the Blood native libraries and CLI tools into Windows, Linux, and macOS downloads (`validate_tbx`, `knoxroute_blood_cli`, `knoxroute_blood.{dll,so,dylib}`, `octilinear_blood.{dll,so,dylib}`).
- **Blood upgraded from `0.0.23` to `0.0.25`.** Raised toolchain pins across `blood/validate_tbx`, `blood/knoxroute`, `blood/octilinear`, and `.github/workflows/blood.yml`; cleared all 15 new `knoxroute` lint advice items (**0 lint findings** across all 3 Blood packages).
- **Blood palette caching.** Cached `_pack_pal` conversions in `blood/knoxroute/knoxroute_blood.py` with `functools.lru_cache` to avoid reallocating `ctypes` arrays in tight loops.
- **Wired `knoxroute_blood_cli` into `generator/roadgraph/rustsearch.py`** as an opt-in backend (`KNOXROUTE_BACKEND=blood` or `KNOXROUTE_BLOOD=1`, and fallback if Rust `knoxroute` is absent).
- **Extracted `knoxbuild/layout/windows.py`** (`703` lines) from `knoxbuild/layout/furnishing.py` (`4,515` → `3,849` lines), keeping all re-exports intact.
- **Pinned stable-channel updater assertions** in `tests/test_updates_api.py` and `tools/selftest_suite/compile_install.py` so tests stay green on 5-part pre-release versions.

## 1.8.7.9.1

> **Unstable pre-release from `development`** — uses its own pre-release update channel (`updater.py`) so regular stable releases (`1.8.7.9`) never pull from `development`.

- **Experimental Blood `v0.0.23` native ports (#305).**
  - `blood/knoxroute/`: All 10 `rust/knoxroute` modules ported (`KRTE` A* road search, `--woodland`, `--clear-road-veg`, `--box-any`, `--paint-kerbs`, `--smooth-roads`, `--line-fields`, `--footprints`, `--rails`, `--bmp-block`) plus an in-process C ABI DLL (`knoxroute_blood.dll`) wired into `generator/rendering/native_pixels.py`, `generator/rendering/woodland.py`, and `generator/roadgraph/snap.py` with automatic fallback to Rust/Python when absent.
  - `blood/validate_tbx/`: Standalone Blood `.tbx` validator wired into `tools/validate_tbx.py` (auto-delegates when built; `KNOXMAP_VALIDATE_TBX=python` forces Python).
  - `blood/octilinear/`: In-process C ABI DLL (`octilinear_blood.dll`) wired into `generator/octilinear.py` (`_simplify_idx`, `_fit`) with Python fallback.
  - Added `.github/workflows/blood.yml` (Windows, Linux, macOS; `BLOOD_CPU=generic`).
- **Separate pre-release updater channel.** Stable 4-part builds strictly reject GitHub pre-releases; 5-part unstable builds (`1.8.7.9.1`) skip `latest` and pull only from pre-releases. `.github/workflows/release.yml` marks 5-part tags `--prerelease --latest=false` titled `<version> (unstable)`.
- Includes all changes previously under `## Unreleased` (outdoor chairs, Italian bell towers & grey setts, basement stair placement, one job per map, wing-based roofs, porch walls, parallel terrain/building speedups, deterministic street gaps).

## 1.8.7.9

- **Setup downloads `knoxlots.exe` on Windows source checkouts.** Users who
  downloaded the `knoxmap-main` source zip instead of a release zip did not
  have `knoxlots.exe`, so KnoxMap fell back to `PZWorldEd_cli.exe` and hit an
  `Entry Point Not Found` (`0xC0000139`) mismatch against the newer `tiled.dll`
  in `Unjammer/PZ_Mapping_Tools` `43.00B261205`. `Setup.bat` now fetches
  `knoxlots.exe` from the latest KnoxMap Windows release (with SHA-256
  verification) so compiling uses the fast Rust backend automatically.

## 1.8.7.8

- **Italian exterior polish** (#296, #297). Italian maps drop American front
  porches, wall AC units, tall grey concrete front slabs, and oversized
  `rooftop_furniture_024/025` chimney blocks. Walls favour pale weathered stone
  and cream plaster; yards are tighter with low iron railings and clipped
  hedges; drives and garage tracks use beige gravel; patios use stone paving;
  two-way roads paint white centre lines; and shop/restaurant/apartment alleys
  gain doorway planters and café bistro sets.
- **Porches, decks, and carports keep adjacent house walls and doors** (#295).
  In `knoxlots`, laying a roomless `Floor` tile beside an existing building no
  longer clears the neighbouring wall, door, frame, window, trim, or grime.
- **Setup picks the Windows PZ Mapping Tools archive** (#294) instead of blindly
  downloading the first `.zip` (which picked macOS on `43.00B261205`).
- **Clearer errors for broken `osmium` installs and WorldEd `0xC0000139`**
  (#293). `extract.available()` and `pbfcheck.check()` verify `osmium.io` and
  fall back cleanly or report reinstall guidance; `compile_map` explains
  `0xC0000139`/`0xC0000135` loader exits and fails fast instead of retrying.
- **Parallel Rust TBX validator and SHA-256 file hasher** (#289) in `knoxlots`,
  with the five new Rust source files recorded in `.knoxmap_files.json`.
- **Kazakhstan storey tables** (#291) layered on top of the `ru` profile.
- **No dumpsters or bins in front of shop glass** (#288). The yard dressing
  only steered clear of windows, so a dumpster could stand against a glazed shop
  front. Front porches are built like the vanilla map's: a plank floor, a
  lean-to roof in the house's own roof colour with a white fascia, and white
  posts. Some have a balustrade, some are unroofed decks. One-storey houses
  always get the deck. British, Japanese and Russian houses get their own kinds.
- **No US roadside mailboxes on British, Japanese or Italian streets.** The
  kerbside furniture pass placed them on every region. Maps of `gb`, `jp` and
  `it` now get none; their bins, postboxes, kiosks, hydrants and lamps stay.
  US, Russian and region-less maps are unchanged.
- **Italian regional profile (`it`).** A map whose country on record is Italy,
  San Marino or the Vatican, or with no country recorded whose box lies in
  Italy, is built the Italian way. The fallback boxes are cut so that Ticino,
  Nice, Corsica, Slovenia, Austria and Malta stay default. Houses come from a
  pool of the game's own tiles: cream render (`walls_commercial_03`), orange
  brick, tan stone and brick, all under red or brown clay roofs, with louvred
  or dark shutters; the orange brick has arched windows in arched holes. Blocks
  of flats are palazzi from the same pool, keeping their shop fronts and
  storey windows. With Melos Tiles installed its plaster walls join the pool,
  with yellow ochre, terracotta and red plaster from its colour sets, and the
  map mod lists Melos as a requirement. A small untagged house is two storeys
  more often than a bungalow, and blocks run four to six. Houses have a bin,
  not a US mailbox, at the path, and a small shop keeps the game's own front.
  Shops and civic buildings keep the default styles for now. Default, British,
  Russian, Chinese and Japanese maps are unchanged.
- Front porch roofs now sit on full-height posts instead of floating above knee-high ones.
- **A porch and a carport keep a tile apart.** A carport over the top of the
  drive and a porch on the door beside it stood post to post, and in game read
  as one built over the other. Whichever comes second is not built there; the
  house keeps the other.
- **A wooden porch has a wooden balustrade**, not the bare wire strands of a
  ranch fence, which drew as thin lines round it.
- **No fence or wall across a pier.** A sea wall mapped under a pier (Huntington
  Beach) was built straight across the deck.
- **Piers are built from their `man_made=pier` tag alone.** A pier tagged as a
  footway too, or drawn as an outline (Huntington Beach), is a pier and not a
  path. Land use mapped out over the sea round a pier (Naples, a construction
  site) no longer leaves a lawn beside it: land use within 20 tiles that lies
  in the water comes back as water, while roads, bridges and breakwaters stay.
  A pier is laid as one straight run square to the grid from where it leaves
  the bank, instead of stepping like a road. A building standing on the pier
  (Naples' huts) turns with it and becomes part of the deck, with a walk round
  it; Build no longer nudges it off the deck as if off a pavement, so its door
  opens onto the deck. The deck is railed along both sides and across the
  seaward end, and left open at the bank. A pier is wood, with plank floor
  and a brown wooden balustrade, unless its `surface` says otherwise; a
  concrete one keeps the black metal rail.
  **Maps with piers change.**

## 1.8.7.7

- **knoxlots exports and compiles negative cells** (#282). Lots west or north
  of cell 0 (`-1_4.lotheader`) become cell sources and compile back the same.
  Cell numbers in a `.kcell` are now signed; older files read unchanged.

- **Bug hunt, the rest of the Low list** (#281). Most fixes come with a test
  that fails without the fix.
  - **Generated maps change.** A pier's seaward end is railed. A river bridge
    that also passes over a street gets its deck and rails. Russian sheds stand
    8-14 m behind the house at any scale, not twice that at 2 m a tile.
    Crossings are painted on every street as wide as it is drawn. Plaza
    planters come out the same in a chunked map. Roadblocks close the whole
    road. Mall units are never wider than the widest shop front. Lakes keep
    their islands on the in-game paper map. Mongolia and southern Siberia are
    no longer built as China.
  - **Layouts.** The back door keeps away from the front door. A merged room's
    size is read right when rooms are thinned. A tower core fits a footprint
    as narrow as the core. A salon mirror is not hung without its chair.
  - **Tools.** A map across a degree line gets 3DEP heights on both sides. A
    cell half-written by a stopped compile is done again. The knoxlots preview
    no longer cuts off basements, and a negative cell is reported instead of
    skipped.

- **Bug hunt: about 80 fixes from a full audit of the code** (#280). Most of
  them come with a test that fails without the fix.
  - **Generated maps change.** Most houses now get the front porch meant for
    about half of them (the front walk used to block it every time). Seats
    beside a sofa follow it and one in front faces it. A short row of GB
    lock-up garages is cut into wider units instead of leaving a gap. Rock
    fields and tundra scrub stay on bare dirt. A tree rule keeps its size mix.
  - **Maps and sheets.** A sheet now reads its roads from the correct edge of
    the map. A chunked build shares `max_buildings` across its parts and
    copies drawn zones to every part. Drawn shapes are no longer dropped as
    if they were footprints. Update/Upgrade keeps a drawn-only map drawn-only.
  - **Files that were overwritten or left broken.** An unreadable map state or
    config is no longer written over. A failed zones load can no longer let
    Save wipe the saved zones. Caches, the paper map and the worldmap `.bin`
    are written whole. The server `.ini` keeps its own line endings. A rebuild
    without a gun cache removes the old one. An updater rollback no longer
    deletes a file it could not back up.
  - **The window.** Fixes for answers that arrived after a map switch
    (placement, pictures), a Stop that carried over to the next job, Ctrl+W
    on Home, Ctrl+Z undoing in two editors at once, Auto mode reporting a
    Stop as a failure, and Upgrade running beside another job.
  - **Tools and setup.** `compile_map` exits 2 when batches failed. Texture
    packs with 48-57 tiles in an atlas are read correctly. The map tools zip
    is checked against GitHub's fingerprint. `setup.sh` reports missing
    modules again. knoxroute no longer opens a console window. A corrupt lot
    pack is refused instead of using all the memory.
  - `max_basement_depth` now also caps large buildings and installations.

- **Plaza planters stand on the plaza** (#279, by Paulo Olveira). The check
  that a planter's squares are paving read the picture with x and y swapped,
  so planters were placed by a mirrored test.

## 1.8.7.6.1

- **A map with a pier on it no longer fails to generate**
  (`generator/structures.py`). `rail_water` reads its work as
  `(shape, line, width)`, and both bridges append that, but `plan_piers`
  appended the shape on its own - so the render threw `cannot unpack
  non-iterable Polygon object` and took the whole map down with it. Any map
  with a `man_made=pier` anywhere in it was affected, whatever its size.
  The line and the width are also what tell that pass where the ends are,
  so the pier keeps its railing along the sides and the landward end where
  it meets the bank stays open, which is what the function always said it
  did.

## 1.8.7.6

- **UK & Japan regional profiles, large-store aisles, and seating orientation** (#272).
  - Polished British (`gb`) residential interiors, high-street shops, exteriors,
    and roof chimneys, added Japan (`jp`) regional profile rules, and improved
    large-store aisle density (`knoxbuild/interiors.py`).
  - Separated pedestrian streets from plazas, added plaza planters, and cleared
    trees from dirt paths.
- **Map Update / Upgrade pipeline** (#273).
  - Repaired the map Update / Upgrade workflow for older KnoxMap maps and added
    status filters and recovery prompts in the UI.
- **Water bridges & eaves** (#274).
  - Kept rivers beside water bridges and chamfered eaves cleanly on one line.
- **Project Russia Tiles (`3850712463`) & picture cache lock** (#277).
  - Switched `PROJECT_RUSSIA_WORKSHOP_ID` to `3850712463` (the clean Build 42
    Workshop reupload with `common/` and `42/` layout) and fixed the concurrent
    world picture cache `WinError 32` race in `knoxbuild/placement.py`.
- **Roadmap page & fast test runner** (#275, #276).
  - Added the interactive roadmap page (`docs/roadmap/`) and `--fast` mode in
    the parallel test runner.

## 1.8.7.5

- **Russian regional profile & Project Russia Tiles hotfix** (#271).
  - Auto-fetched Natural Earth data when generating maps so regional country
    detection works out of the box, exposed `region_override` (`auto` / ISO-2)
    in settings, and enabled Cyrillic detection when the Russian UI is active.
  - Added a pre-generation prompt when generating a Russian map without
    Project Russia Tiles extracted or its Build 42 mod shim installed, exposed
    Project Russia Tiles in the System Check and diagnostic logs, and broadened
    `project_russia_media()` to support `common/media` and `42/media` layouts.
  - Fixed `plain_front` Russian buildings receiving Erika/Melos storefronts and
    signs, and gave sheds and garages dirt or concrete floors instead of wood
    floorboards.

## 1.8.7.4

- **British survey layout (`gb`)** (#266, #268).
  - Integrated British buildings, gardens, shops, and pubs from the survey into
    the `gb` regional profile (`knoxbuild/uk/`, `knoxbuild/regional.py`).
- **Russian regional profile (`ru`) detection** (#270).
  - Added Cyrillic script detection and a Russia bounding-box fallback in
    `knoxbuild/regional.py` so Russian maps activate the `ru` profile even when
    Natural Earth is not pre-cached, and honored `region_override` in
    `knoxbuild/build.py`.
- **Interiors, bedrooms, stairs, and basements** (#267, #269).
  - Prevented bedroom pinch-point traps (`OpenFloor.keeps_open`) and dresser
    spam, fell back to single beds in tight bedrooms, kept stair approaches
    clear of blocking furniture, furnished large residential room centres, kept
    basement stairwells along room walls, fixed armchair facing, and polished
    industrial, basement, and flat layouts.
- **Map editor, saving, and build fixes** (#265).
  - Saved and restored hand-drawn features (`sketch`) and **Only what I draw**
    (`drawnOnly`), refreshed terrain when saved map edits change, preserved
    drawn building kinds over overlapping footprints, and added `Ctrl+C` /
    `Ctrl+V` copy/paste in the drawing editor.

## 1.8.7.3

- **British regional profile (`gb`)** (#208–#219, #222–#227, #229–#234, #236–#237).
  - Automatic Great Britain detection with brick and render house styles,
    two-storey terraces and semis at their own width, terraced rows split into
    units, front hedges and garden boundaries, long back gardens with sheds,
    fewer attached garages, lock-up garages, kerbside parking, back alleys with
    gates and cross-links, white net curtains, front windows on every storey,
    and stairways kept clear of narrow-house furniture.
- **Russian regional profile (`ru`) and Project Russia Tiles** (#239–#243,
  #246–#259, #261).
  - Automatic Russia profile and **Project Russia Tiles** support (including a
    link-only workshop shim and large-map/server support), Soviet apartment
    series with colour bands, standing balconies, loggias and entrances,
    measured storey tables, private-sector houses, dacha plots, courtyards with
    benches/mailboxes/playgrounds, street furniture, shop fascias and signs,
    churches/graves/monuments, quarantine checkpoints, and closed grass slivers
    between carriageways.
- **Big Grocery Store Planner & gun counters** (#264, `knoxbuild/grocery_stores.py`,
  `knoxbuild/gun_counter.py`).
  - Large grocery stores, supercenters, and wholesale clubs are laid out like
    Gigamarts (carts, checkouts, aisles, frozen food, counters, stock rooms,
    and departments), with a configurable US supercenter gun counter
    (`grocery_stores`, `gun_counter`).
- **Sports pitches and playgrounds** (#262, `knoxbuild/sports.py`).
  - Mapped tennis courts, soccer pitches, basketball/netball courts, cricket
    nets, and playgrounds are built with the game's own lines, nets, goals,
    chain-link fences, and swings (`sports_pitches`).
- **Map editor, saving, and build fixes**
  - **Saved areas, map edits, and copy/paste** (#265): **Save this area…** /
    Export / Share now save and restore hand-drawn features (`sketch`) and
    **Only what I draw** (`drawnOnly`); **Generate buildings** automatically
    refreshes terrain when saved map edits change; user-drawn buildings take
    priority over overlapping OSM/Overture/infill footprints and keep their
    drawn kind (`restaurant`, `cafe`, `pub`, `shop`) instead of turning
    residential; added `Ctrl+C` / `Ctrl+V` (and `Ctrl+D`) copy/paste in the
    map drawing editor (#160).
  - **Basements** (#263): wall pieces split by a basement stair hall's wall are
    removed cleanly.
  - **Houses, garages, and interiors** (#200, #217, #245): integral garage bays
    at street corners, windows placed in street fronts first, and light switches
    in stair-end halls.
  - **Rendering, Overture, fences, and paper map** (#202, #204, #206–#207,
    #221, #238): dense-block concrete apron fix, building sites already built on
    drawn as residential, paper map keeps streets, Overture skips footprints
    covering mapped buildings, fences stay off drawn road tarmac, and closed
    footways render as line loops rather than paved areas.
- **Localization, stability, and CI** (#198–#199, #201, #205, #220, #235, #244,
  #260).
  - Contextual UI translations and language switching (#205), sentence-case UI
    step notes (#260), Windows file-replace retries (#220), parallel pytest by
    default (#235), and CI/lint fixes (#198, #199).

## 1.8.7.2

- **Melos and Erika tiles, larger garages, foyers and lived-in exteriors**
  (#171, with #172 and #174 merged in; `knoxbuild/`, `generator/`).
  - **Melos Tiles and Erika's Tiles** are read from their own `.tiles` files
    and a 334-sheet catalogue. Buildings split roughly 18% Melos, 15% Erika and
    the rest vanilla, with hipped or flat roofs on houses that use the mod walls.
  - **Attached garages** are at least 5x5 so a full-size car fits; detached
    garages are no longer shrunk below that. Houses without a garage can get a
    roofed carport, a front porch or a back deck, and exterior wall lights and
    AC units on the walls that face the camera.
  - **Basements** put the stairwell against a wall where they can and keep a
    one-tile ring round it clear of furniture. Wall art and posters are half as
    dense.
- **A chunked render matches the whole-map render** (#172). A map rendered in
  chunks differed from the same map rendered whole (47% of vegetation tiles on
  the 550x550 test map), so how a map looked depended on its size and the
  chunk seams showed. Seeds, ids and density cuts no longer depend on a
  chunk's own size or origin.
- **Maps and workspace**
  - **Switching maps, Auto placement and desktop downloads** (#179): a new
    draft is detached from the map opened before it, Auto stops before Build if
    Standalone placement is refused, a name with no supported characters gets a
    usable identifier, and one click on the desktop download saves one ZIP.
  - **Workspace polish** (#185): rows, progress and status bars stay stable when
    labels grow, Tools and Properties have line icons, the 2.5D controls fit two
    rows, and named places and saved-area actions appear when available.
  - **Standalone label** (#189) stays visible in a narrow workspace, and the
    progress card (#191) no longer reserves three lines for detail text that
    is empty.
  - **Launcher** (#190): `KnoxMap.bat` calls `Setup.bat` by its own folder, so
    the repair step works when Windows does not search the current directory.
  - **Fences** (#184): surveyed fence lines are kept alongside paved roads, open
    at road crossings, clipped to the map outline and carried through quadrant
    builds. Fence types and heights have drawing presets, and an optional
    `fence_tiles.json` profile names external fence tiles. Existing projects
    need a fresh Generate before Build.
- **Speed and shared code**
  - **Road preparation** (#182) is one implementation for both render paths,
    with cancellation checks during routing; the output matched the old paths
    byte for byte.
  - **Road props, sparse TBX exports and cache scans** (#183): road props
    508 ms to 192 ms, sparse structure TBX exports 116 ms to 36 ms, and a
    2,000-file cache scan 463 ms to 180 ms.
  - **Shop furniture** (#181) shares door clearance, placement and checkout
    layout across the general, jewelry, electronics and gun shops; the output
    is unchanged.
  - **knoxroute strip worker** (#176) is shared; the footprint check and
    release manifest were updated for it.
  - **#188** merged #179 to #185 together and resolved their conflicts.
- **Clean-up**
  - Seven unused functions removed (#180), the shadowed `PRIVATE_ROOMS` in
    `openings.py` (#177), the package-level setattr forwarder in the layout
    package (#178), Erika's asset-family prefixes named once (#186) and a dead
    `dryer` entry in `FRONT_CLEAR_ROLES` (#187). No behaviour change.
- **Wall AC units stay off garage doors** (#192, `knoxbuild/yards.py`). A house's
  door list leaves out its garage doors, so an AC unit could be placed on one.
  Garage door tiles are avoided now, with the same one-tile margin as other doors.
- **More house cellar types** (#193, `knoxbuild/basements.py`,
  `knoxbuild/layout/`).
  - Six new cellars: home gym (treadmills and weights when the room is big
    enough), utility room, games room, guest suite, study and playroom.
  - Floors follow the room: store rooms are always bare concrete, laundries
    concrete or grey tile, bathrooms tiled, living areas carpet or wood.
  - A house cellar's bare walls are drawn from grey block, painted block and
    three plaster colours by its seed.
  - A small gym falls back to a plain store-room set, and a bar needs a large room
    to get its counter.
- **The front door opens into a whole entry hall** (#194,
  `knoxbuild/layout/openings.py`). A 2x2 foyer used to be cut out of the room the
  door opens into, leaving a room inside a room. That room is now the hall. A
  house's only kitchen, bathroom, bedroom or living room passes its kind to the
  largest spare room instead of being lost.
- **Carports have two posts at each corner** (#195, `knoxbuild/yards.py`). A
  second post stands one tile in along the drive, so a carport has 8 posts, not
  4. The open end stays clear for cars. No thicker post sprite exists in the
  base game or the tile mods.

- **Drainage, disused track and breakwaters: ground that was mapped and dropped**
  (#173, #174, `generator/osm.py`, `generator/rendering/landcover.py`, `generator/renderer.py`,
  `generator/rendering/roads.py`, `generator/chunked.py`,
  `generator/rendering/infill.py`, `generator/rendering/widths.py`,
  `tests/test_discarded_features.py`).
  - **Drains, ditches, dams and weirs** were asked for and then answered with
    nothing: `waterway` was fetched for every value, and only `river`,
    `riverbank`, `canal` and `stream` got an answer. They are a dry channel of
    clay now, drawn at their own width - a drain 1.5 m, a ditch 2.5 m - rather
    than the 3 m fallback that made a field ditch as wide as a lane.
    Deliberately **not** `C.WATER`: that colour is how the passes below know to
    keep zombies out, turn doors away and stand no street furniture, so a
    roadside ditch painted as water came out as a swimming pool nobody lived
    beside.
  - **Disused track** was painted as a working line: steel, sleepers and bare
    ballast were laid down a railway nobody runs on. It keeps its bed and loses
    its steel, in dirt with grass through it, and the section fitting no longer
    plans tiles that would not be drawn. A **preserved** railway is left alone,
    however disused it sounds: a heritage line is preserved because it still
    runs trains on that steel.
  - **Breakwaters and groynes** were piers: the same pale concrete, and the same
    railing following the top of a walkway. They are rubble now, and no railing
    follows them.
  - All three reuse colours already bound to a tile rule. A new colour needs a
    new rule in `Rules.txt`, and a rule naming artwork the player's Build 42
    does not have stops the BMP-to-TMX conversion outright
    (`worlded/patch_rules_b42_trees.py`), so the palette was the constraint here
    and not the drawing.

## 1.8.7.1

- **Houses: halls, box rooms, dumpsters, fridge walls, jewelry rows and footprint shapes**
  (#161, `knoxbuild/layout/furnishing.py`, `knoxbuild/works.py`, `knoxbuild/yards.py`, `knoxbuild/interiors.py`, `knoxbuild/footprint.py`, `knoxbuild/build.py`, `knoxbuild/why.py`, `generator/rendering/infill.py`).
  - **Dumpsters** only stand on a south or east wall with both tiles inside the wall and clear ground at either end and in front, so they stop clipping corners, windows and alleys.
  - **House halls** are furnished: up to 8 pieces along the inner walls, with every door and the stairs still reachable. A house's box room that is a way through gets shelves or a dresser rather than staying bare.
  - **Shop coolers** are capped by room and building size, back wall first, and the wall continues as shelving. **Jewelry stores** get rows of glass cases with aisles instead of cases round every wall.
  - **Footprint shapes:** once roads, neighbours and lots have cut a footprint, spurs are trimmed and only its biggest piece kept. A building left under 55% of what was drawn, or under 65% of its convex hull, is skipped with the new reason `cut`.
  - **Footprint-file buildings on roads** that are more than half on a carriageway are dropped, and street-infill lots are squared to the tile axes, trimmed instead of dropped at corners, and given a neighbour's L or T outline. The results panel shows a "Street infill" report.
  - **Small houses are sheds:** a house footprint with both sides 6 tiles or less is built as a shed.

- **Attached garages on houses**
  (#162, `knoxbuild/layout/openings.py`, `knoxbuild/layout/assemble.py`, `knoxbuild/yards.py`). About 30% of houses with room for one (80+ ground-floor tiles, 4+ rooms, a known street side) get an integral garage on the street front with a three-tile garage door and a tarmac drive to the road.

- **Mapped entrances and rooms, and a flats planner**
  (#163, `knoxbuild/layout/flat_planning.py`, `knoxbuild/layout/access.py`, `knoxbuild/layout/mixed_ground.py`, `knoxbuild/layout/lift_core.py`, `knoxbuild/layout/balconies.py`, `knoxbuild/pedestrian_access.py`, `knoxbuild/street_context.py`, `knoxbuild/uses.py`, `knoxbuild/settings.py`).
  - Mapped entrances are bound to their facade first; closed, locked or foot-restricted doors are kept out of automatic placement, and a mapped door that could not be placed is reported.
  - Flats are planned from stair and lift access outward, with landings, corridors, an optional open gallery and balconies. Ground floors can be shops, flats or mixed.
  - Mapped rooms above the ground floor (a school's classrooms and bathrooms) now reach the shared planner.
  - New **Settings -> Buildings -> Flats** options: Apartment layout (Classic is the default), ground floor of flats, stairs via an open gallery, and furnishing variety (off by default).

- **Faster rendering**
  (#164, #165, #166, `generator/renderer.py`, `generator/rendering/`). Woodland clearing around buildings skips footprints with no woodland nearby and projects outlines in one batch; roadside furniture searches each kind of position once per kerb; the road hierarchy is built in a background thread while the road details are painted. On a 7 x 13-cell test map the three passes went from 11.68 s to 4.89 s, 4.81 s to 3.65 s, and the full render from 35.83 s to 31.85 s. Outputs matched byte for byte. The renderer's peak memory rose from 644 MiB to 668 MiB.

- **Household personas**
  (#167, `knoxbuild/personas.py`, `knoxbuild/layout/furnishing.py`). A home draws one of 25 ways of living (pianist, runner, lifter, gamer, bookworm, home office, green thumb, collector, host, hoarder, minimalist, students, young parents, handyman, prepper and more), and about a quarter get a second. A persona changes what a room's wishlist asks for and what a spare office or storeroom becomes; the furnisher still places each piece where it fits. Picks are seeded per home, so every storey agrees. Hall furniture takes the persona's pieces, and `_furnish_hallway` now keeps all the bare hall floor connected.

- **Garage interiors, roofs and gables; benches; wall art**
  (#169, `knoxbuild/layout/furnishing.py`, `knoxbuild/layout/core.py`, `knoxbuild/layout/assemble.py`, `knoxbuild/tbx.py`, `knoxbuild/yards.py`).
  - A house's garage has a concrete floor and keeps steel racking, filing cabinets and crates instead of dressers and counters. Mechanic bays in other buildings get concrete floors too.
  - A garage's narrow side is made odd so its 30-degree roof covers the whole width with no flat strip. Gables use the caps of the house style built of the same wall, so brick garages no longer have cream gables.
  - Benches by doors were drawn reversed on south and east walls; the two halves are now in the right order.
  - Pictures, mirrors, posters and corkboards are dropped from behind tall furniture (bookcases, wardrobes, fridges). Dressers, counters, tables and seats keep theirs.
  - Not done: a garage wider than 11 tiles across still gets a flat strip.

- **Fix: undefined `rng` in the house hallway call, and flyover and selftest changes**
  (#168, `knoxbuild/layout/furnishing.py`, `generator/structures.py`, `tools/selftest.py`). The call added in #163 passed a name that is only assigned later in the room loop, so `ruff` failed and a hallway built there would have raised. `tools/selftest.py` can now tag any check taking 3 s or more when run with `SELFTEST_TIMES=1`.

## 1.8.7

- **Airports**
  (`generator/osm.py`, `generator/renderer.py`, `generator/rendering/landcover.py`,
  `generator/rendering/widths.py`, `generator/rendering/furniture.py`,
  `knoxbuild/build.py`, `knoxbuild/catalog.py`, `knoxbuild/fences.py`).
  `aeroway` was neither downloaded nor painted, so an airfield came out as a
  field with service roads across it.
  - **The field is laid:** runways, taxiways, aprons and the aerodrome are
    fetched and painted, runway over everything it crosses, and the aerodrome
    is fenced.
  - **The runway has its pale shoulder**, as the game's own airfield does.
    `RUNWAY_SHOULDER_M` was written down and nothing painted it, so thirty
    metres of bare tarmac in a field read as a very wide road.
  - **Nothing grows between the runways.** The passes that scatter trees and
    scrub over open grass had the largest sheet of open grass in the town to
    work with, and the strip came out lined with trees on both sides. The
    mapper's own woods inside the fence still stand.
  - **Nothing stands beside the runway.** Street furniture goes by the tarmac,
    not by what the tarmac is for, so a runway was given lamps reaching out
    over it and a drain in its gutter. It keeps its edge lines.
  - **A taxiway is marked yellow down the middle**, which is what tells it
    from the runway it leads to when both are the same grey. Markings still
    need the way to run along the tile grid: a diagonal runway gets none,
    because the game ships no diagonal paint.
  - **A hangar is one span:** one tall storey however high the mapper measured
    it, one room rather than a row of offices and stockrooms, a flat bare roof
    rather than a distribution shed's air handling units, pale walls and a
    pane every tile. A terminal and a control tower are built as civic
    buildings, and a hangar holds a hangar's worth of people, not an office
    block's.
  - **Aircraft parked on the aprons**
    (`knoxbuild/aircraft.py`, `tools/make_map_mod.py`). [RKC]WINGSMITH
    Aircraft is a framework, and every aircraft mod on it lists the places
    one is found - all of them on the game's own map, so a generated
    airfield stood empty however many were installed. The map mod now ships
    a small Lua that hands the same thing to every registered aircraft:
    stands on this map's biggest aprons, clear of the buildings, as absolute
    world tiles - two to an airfield, since the mod puts one aircraft on
    each place it is given and marks it done for every aircraft mod, and a
    map with two airfields gets two at each. It does nothing at all without Wingsmith, and the aircraft
    mod still checks each spot is clear before it puts anything on it.

    A standalone map gets them too. Wingsmith switches spawning off for the
    whole world unless the map it is playing names `Muldraugh, KY`, because
    every place it knows is on the game's own map - and a standalone map
    does not name Muldraugh at all, so none of this was ever reached. The
    stands are on this map, so when this map is the one being played it is
    told to carry on, and nobody else's world is touched.

  - **A runway no longer looks like a very wide street**
    (`generator/rendering/landcover.py`). It was painted the same grey as an
    ordinary road and carried the same markings, so on the ground there was
    nothing left to tell them apart. It is now the darkest surface the
    palette has, between its pale shoulders, with the threshold bars at each
    end - a silhouette nothing else on the map has. The taxiway keeps the
    lighter grey, so those two read apart as well. (`DARK_ASPHALT`, not
    `DARKEST_ASPHALT`: measured off `blends_street_01`, what the names map
    to through Rules.txt runs PALE_CONCRETE 127, DARKEST_ASPHALT 122,
    MEDIUM_ASPHALT 112, DARK_ASPHALT 102, so the darkest surface is the one
    called dark and the palest is the one called concrete.)
  - **The piano keys at each runway end**
    (`generator/rendering/airfield.py`). A runway with nothing on it but a
    centre line is a very wide road, and standing on one you could not tell
    an airfield from a dual carriageway. Each end now carries the block of
    threshold bars across its full width, and a long strip the pair of
    aiming-point bars 300 m in. They are painted into the ground as pale
    concrete rather than laid as line tiles: the game ships painted lines
    for the north and west edge of a square and none on the diagonal, which
    is where half of all runways land, and a ground marking rasterises at
    any angle the way a road does. Wider than the real thing on purpose -
    a 1.75 m stripe is one tile at 2 m a tile and reads as nothing.
  - **A runway is one straight line on the Vanilla 45-degree grid**
    (`generator/vanilla_grid.py`). Aeroway was the only thing left on the map
    still rasterised at whatever angle the real one runs, so beside streets
    snapped to 45 degrees the airfield was a set of ragged staircases. It
    does not go through the street router - that answers a heading it cannot
    make with a chamfer, and Bowman Field's two runways came back as
    fourteen and twelve alternating legs - so a straight runway or taxiway is
    laid as one straight line on the nearest of the eight headings, keeping
    its length and its middle, and one that genuinely bends is left as the
    map has it.
  - **A hangar stands on a yard, not in a garden**
    (`knoxbuild/yards.py`, `knoxbuild/works.py`). The passes that name the
    kinds keeping their hard ground listed the works and the garage and not
    the hangar, so it came out with a bed of shrubs and flowers against the
    wall an aircraft is rolled through.

- **Maps no longer land on top of the ones already installed**
  (`knoxbuild/world.py`). Two fixes to the same thing:
  - A compiled cell is named `<x>_<y>.lotheader`, the way the game's own
    maps are. The pattern that read them back wanted a base name in front
    of that, which nothing writes, so the scan found nothing at all and
    every map was laid down on 70,0 over whatever was already there -
    which is the one thing the packing exists to prevent.
  - A map mod from the Workshop sits outside the Zomboid folder, so
    looking only there missed every subscribed map. Steam's own library
    folders are read as well now. The aircraft mods are what brought this
    up: [RKC]BOEING 737-200 carries a cabin map at cell 100,9, inside the
    run a second or third map would otherwise be given.

- **Streets are as wide as the game's own**
  (`generator/rendering/widths.py`, `generator/renderer.py`,
  `generator/rendering/roads.py`, `generator/rendering/shape.py`,
  `generator/rendering/parking.py`). The widths are in metres and divided by
  the map's scale, so at 2 m a tile a 6 m street came out three tiles: one
  car, no room to pass, and a town that read as a plan of itself rather than
  a place. Measured on the squares of the game's own Muldraugh, the median
  street is 8 tiles of asphalt - vanilla's roads are wider than the real
  ones they stand for, because two cars have to pass on them. A road is now
  never narrower than that, whatever the scale makes of its width, and the
  pavement and verge are added after the floor so the kerbs, the road
  hierarchy and the map's shape still agree about where the road ends. On a
  2 m map the median street goes from 4 tiles to 9. A tagged `width=` or
  `lanes=` still wins where it is wider.

- **Airport runway markings, terminals, T-hangar bays, in-game map & required mods**
  (#156, `generator/rendering/airfield.py`, `generator/rendering/widths.py`,
  `knoxbuild/build.py`, `knoxbuild/interiors.py`, `knoxbuild/layout/assemble.py`,
  `knoxbuild/worldmap.py`, `knoxpaths.py`, `tools/make_map_mod.py`, `web/system.py`).
  - **FAA/ICAO runway markings and shoulders:** Narrowed `RUNWAY_SHOULDER_M` to
    `3.5 m` and added angle-invariant side/edge stripes, split threshold piano
    keys, dashed runway centerlines, aiming point bars, touchdown zones, and
    taxiway hold-short bars on both line- and polygon-mapped runways.
  - **Dedicated airport terminals:** Promoted `aeroway=terminal`,
    `building=airport_terminal`, concourses, named terminal/FBO buildings, and
    one compact untagged airfield building to `"terminal"` with glass curtain
    walls, open concourse halls (no office cubicles), check-in/gate counter
    banks, rows of gate waiting seating, baggage counters, and terminal amenities.
  - **T-hangar bays & furnished wide hangars:** Split long narrow T-hangar rows
    into individual ~14-tile aircraft bays with 3-tile roll-up bay doors and
    clear aircraft stalls; added floor maintenance & cargo bays to wide
    hangars; classified untagged `airfield`/`apron` buildings as hangars.
  - **In-game world map & required mods:** Draws runways, taxiways, aprons,
    airfields, and terminals on the in-game world/paper map, and automatically
    requires `[RKC]WINGSMITH Aircraft` (`Wingsmith`, `3822736282`) and
    `[RKC]BOEING 737-200 / RV-HOPE` (`LV200Airliner`, `3824463369`) in
    `mod.info`, `SERVER SETUP.txt`, and `/api/server-setup` for maps with
    airports.

## 1.8.6.4

- **Chunked large-map buildings, lighter compile workers, and Auto mode**
  (#145, `knoxbuild/chunked_build.py`, `knoxbuild/build.py`, `knoxbuild/bitmaps.py`, `tools/map_source.py`, `templates/index.html`, `static/js/app.js`, `static/js/shell.js`).
  - Splits building generation on maps larger than 12x12 cells into 4, 8, or 16+ quadrants along exact 300-tile cell boundaries with streaming bitmap slicing/stitching (`read_window()` / `write_window()`).
  - Speeds up and lightens Python cell-source workers (`Rules.txt`/`Blends.txt` caching, `uint32` arrays, capped default workers) and adds **Auto** mode (with **Standalone** option) to run Generate, Build, Compile, and Install in sequence.

- **Wall-hugging stairs, skyscraper stair cores, and Rust footprint placement**
  (#146, `knoxbuild/layout/furnishing.py`, `knoxbuild/layout/assemble.py`, `knoxbuild/tower.py`, `knoxbuild/footprint.py`, `rust/knoxroute/src/footprints.rs`).
  - Places stairs flush against a shaft wall (with opposite-wall fallback to avoid trapped doors), adds open-side stairwell railings (`_add_stair_railings()`), and gives skyscrapers a dedicated 1-tile-wide enclosed stair core.
  - Ports the building footprint placement loop to `knoxroute --footprints` (`FootprintSession`) with bit-for-bit parity and automatic Python fallback.

- **Native Rust cell-source compiler worker**
  (#147, `rust/knoxlots/src/worker/`, `tools/native_source.py`, `tools/map_source.py`, `tools/compile_map.py`). Compiles KnoxMap cell sources natively in `knoxlots` for faster map compilation, with Python fallback when unavailable.

- **Complete Russian and Spanish 1.8.6 localization**
  (#148, #150, `lang/russian.txt`, `lang/espanol.txt`, `lang/english.txt`, `knoxbuild/designer.py`, `static/js/i18n.js`, `tools/make_lang_template.py`, `.knoxmap_files.json`). Completes Russian workspace and building editor translations, updates Spanish 1.8.6 translation coverage, and updates `.knoxmap_files.json`.

- **Valid stair landings, exterior door depth, and wrapped top-floor railings**
  (#149, `knoxbuild/layout/assemble.py`, `knoxbuild/layout/furnishing.py`, `knoxbuild/layout/openings.py`, `knoxbuild/tbx.py`, `knoxbuild/audit.py`). Ensures multi-storey staircases always land in a valid room (never onto a roof or 1-tile hall), trims upper-floor stairwell railings and wraps the top-floor far end, and avoids 1-tile-deep exterior doors.

- **Reworked gun, jewelry, and electronics store interiors and chunked basement fixes**
  (#152, `knoxbuild/interiors.py`, `knoxbuild/layout/shops.py`, `knoxbuild/uses.py`, `knoxbuild/chunked_build.py`). Increases retail gun store frequency, reworks gun, jewelry, and electronics store interiors, and preserves basement `levels`/`base_level` and `*_bsmt.tbx` placements across chunked quadrants.

- **Native source worker and FootprintSession hardening**
  (#153, `tools/native_source.py`, `tools/compile_map.py`, `knoxbuild/footprint.py`, `knoxbuild/build.py`, `tests/test_native_source.py`). Verifies plain 24-bit BMP pairs before selecting the native worker, uses system temp directories, logs `FootprintSession` fallback warnings, and expands Rust-vs-Python parity and constant-sync tests.

## 1.8.6.3

- **Open map attribution links in the system browser**
  (#139, `static/js/fx.js`, `tests/js/attribution.test.js`). Ensures Leaflet and both basemap attribution links open in a new tab (`target="_blank" rel="noopener noreferrer"`) so clicking them in the desktop window opens the system browser.

- **Incremental cell recompilation after building edits**
  (#141, `tools/compile_cells.py`, `tools/compile_map.py`, `tools/map_source.py`, `knoxbuild/buildheader.py`, `knoxbuild/buildtiles.py`). Tracks edited cells and recompiles only affected `knoxlots` cells instead of the entire map after building edits.

- **Keep fitted railways within their mapped corridors**
  (#142, `generator/rendering/rails.py`, `tests/test_continuous_rails.py`). Validates tile overlap for fitted railway tracks—including unequal parallel tracks—so fitted rails stay inside their mapped corridors.

- **Large-map BMP memory/broadcast fixes, terrain & building ETA, and window clearance**
  (#143, `knoxbuild/bitmaps.py`, `knoxbuild/yards.py`, `generator/chunked.py`, `generator/renderer.py`, `knoxbuild/build.py`, `knoxbuild/layout/furnishing.py`, `web/jobs.py`, `web/generation.py`, `static/js/fx.js`).
  - Uses buffered strip reads in `bitmaps.py` (fixing `WinError 1450` on multi-GB BMPs), adds `_SubProjector.to_latlon_many`, cuts `paint_paths()` mask memory 8x with 1-byte `bytearray` masks, and refreshes stale `_ground_base.bmp`/`_veg_base.bmp` dimensions to prevent shape broadcast errors.
  - Adds a terrain generation estimation timer and live render pass progress ticks, fixes building layout ETA/progress ticks (avoiding the `0.05` bar-offset underestimate and stale cached ETAs), and keeps interior wall decor and exterior yard props/bushes clear of windows.

- **Saved area protection, refined forecasts, in-game test map, oversized landmarks & connected yard decor**
  (#144, `web/presets.py`, `web/forecast.py`, `knoxbuild/build.py`, `knoxbuild/why.py`, `knoxbuild/yards.py`, `tools/make_ingame_test_map.py`, `docs/INGAME_TEST_MAP.md`).
  - Protects `presets.json` when unreadable/corrupt instead of treating it as empty, keeps a `.json.bak` copy with one-click restore, and shares one area validator between Save and Export.
  - Refines Build and Compile time estimates using building counts and floor counts once available, showing how many past maps informed each estimate.
  - Ships a repeatable 1-cell in-game test map (`tools/make_ingame_test_map.py`, `docs/INGAME_TEST_MAP.md`), reports oversized landmark split/skipped counts in the Buildings summary and `README.md`, and keeps open-yard decor on land connected to each building (`_connected_yard()`).

## 1.8.6.2

- **Chunked large-map fixes: street infill, continuous railroads & > 4 GiB BMPs**
  (#140, `generator/chunked.py`, `generator/renderer.py`, `generator/rendering/rails.py`, `generator/rendering/roads.py`).
  - **Keep `fill_frontage` / address / shed buildings on chunked maps:** Runs `_houses_from_addresses()`, `_infill_frontage()`, and `_back_sheds()` once globally before chunking so chunked maps write all infilled buildings into `<map>_buildings.geojson` and `<map>_info.json`.
  - **Continuous railroads across chunk seams:** Precomputes `global_rail_sections()` once in global coordinates so tracks no longer disconnect or jump across chunk boundaries.
  - **Maps larger than 4 GiB:** Avoids 32-bit unsigned `'I'` struct overflow in `_BmpWriter` when `file_size` or `pixel_bytes` exceeds `4 GiB`.

- **Rectangular hip roofs & multi-wing inner valleys**
  (#140, `knoxbuild/buildroofs.py`, `knoxbuild/tbx.py`). Fixed `Peak30Quad` hip roofs on non-square rectangular houses (`side = min(w, h)` with matching `Peak30NS`/`Peak30WE` ridge tiles so all four slopes close without flat gaps or notched ridges), added `InnerSlope30*` valley tiles where perpendicular `Peak30WE`/`Peak30NS` wings meet, and kept `FlatTop` roofs at `Depth="Three"` so `knoxlots` never drops buildings.

- **Omit mismatched curtains/blinds on tall & wide windows**
  (#140, `knoxbuild/tbx.py`). Skips 1-tile curtains and blinds (`CurtainsTile="0"`) on tall, full-height, and wide storefront window styles where they do not fit (`fixtures_windows_white_016/017`, `020/021`, `022/023`, `fixtures_windows_wood_016/017`, `fixtures_windows_metal_010/011`, `fixtures_windows_01_048/050`), while keeping them on standard house windows.

- **Richer, space-adaptive exterior & yard decor**
  (#140, `knoxbuild/yards.py`).
  - Adds `_dress_non_home_surroundings()` for commercial, apartment, civic, school, and medical buildings (entrance bins/benches, organic foundation shrub/flower runs, orderly facing/spaced outdoor seating, corner shade trees `4+` tiles clear of walls/doors, and doorless South/East dumpsters & service clutter kept clear of ground-floor windows).
  - Enhances house front/side foundation landscaping and adds `_dress_open_yards()` to scale extra trees, shrub/flower islands, seating, and yard utility/garden patches to the open grass around each building.

## 1.8.6.1

- **A map on a dedicated server, without editing an .ini**
  (#133, `knoxbuild/serverconf.py`). The mod has always shipped a `SERVER SETUP.txt`
  naming exactly what to add, and people got it wrong anyway, because the
  editing is the hard part: one more mod on a line of forty without dropping
  a semicolon, the map at the *front* of `Map=` with Muldraugh still at the
  back, and a spawn regions file named for the server rather than the map -
  which is why players spawn in Muldraugh and nobody knows why.

  The Install step now lists the servers in Zomboid/Server and sets one up:
  it adds what is missing and leaves everything else alone, so a server with
  forty mods keeps its forty. The .ini is copied to one side first - a map
  tool has no business being the reason a server will not start - and the
  window says what changed. A map built with Erika's Tiles brings the tile
  mod and its Workshop id with it, read from the installed cells.

  Two things it will not do for you: it does not delete the world, only says
  that one exists and that cells built before the map arrived will not agree
  with the ones built after; and it says in as many words that every player
  needs the same mod folder, because this map is not on the Workshop and
  nothing downloads it for them.

- **OSM parking lots, Vanilla 45° grid roads, interior/stair overhaul & chunked rendering**
  (#131, `generator/vanilla_grid.py`, `generator/chunked.py`, `generator/rendering/parking.py`, `knoxbuild/interiors.py`, `rust/knoxroute/`).
  - **OSM parking lots & tile-grid squaring:** Squares irregular OSM parking polygons onto Project Zomboid's orthogonal tile grid, paints stall divider lines and wheel stops, adds curbed divider islands with lamps/bushes every 6 stalls, and excludes islands from car spawns.
  - **Vanilla 45° grid road layout:** Adds `straight_roads = 5` on Project Zomboid's 8-way integer tile grid (`0°`, `45°`, `90°`, `135°`), collapsing micro-stubs and preserving clean mitered joins.
  - **Smoother "As mapped" roads & Rust pixel passes:** Ports `_smooth_road_edges` and `_paint_kerbs` to `knoxroute` with automatic Python fallback, and improves 2-tile bump/notch smoothing on asphalt and sidewalks.
  - **Chunked rendering & terrain fixes:** Splits very large maps (`> 12 × 12` cells) into `8 × 8` cell chunks with a `64`-tile overlap halo and checkpoint resume; fixes straight railway bridges over water, wetland pool/vegetation bleed onto roads, industrial yard border wear, concrete ground aprons, and merged non-home doorway paths.
  - **Interior & stair overhaul:** Expands industrial/basement, retail strip-mall, school, and civic/service layouts (`library`, `theatre`, `clinic`, `bank`, `policeoffice`, `daycare`), adds kind-matched stairs, protects drive-in vehicle bay lanes and garage doors, updates UI/credits (`SolarisMare`), and removes the 4-component version limit so 5+ segment versions work cleanly going forward.

- **Use `knoxroute` for plain Vanilla curves**
  (#132, `generator/vanilla_curves.py`, `rust/knoxroute/`). Runs the existing Rust road router for plain **Vanilla curves** (about 4.2× faster than Python on large OSM selections) while keeping the Python fallback, filters out-of-window corners before packing, and logs backend/fallback counts.

- **Per-process layout cache shards**
  (#128, `knoxbuild/layout_cache.py`). `LayoutCache.save()` now appends new entries to per-process `.jsonl` shards under `shards/` instead of rewriting the full `layouts.json` every 25 footprints, then compacts them atomically with `compact.lock`.

- **Vanilla-safe mansion studies**
  (#134, `knoxbuild/layout/core.py`). Replaces `erika_shelves_2` and `erika_shelves_6` in `MANSION_EXTRA["office"]` with vanilla `bookshelf` roles (while keeping `_erika_ready()` substitution when Erika's Tiles is installed) so grand houses compile without missing-tileset errors on vanilla installs.

- **Keep cached OSM extracts readable through Windows junctions**
  (#137, `knoxpaths.py`, `generator/extract.py`, `updater.py`). Preserves the ASCII junction working directory for the Geofabrik extract cache across launcher startup and updater restarts when the install directory contains non-ASCII characters.

- **Window alignment, stair doors, room thinning & CI fixes**
  (#138, `knoxbuild/interiors.py`, `knoxbuild/layout/openings.py`, `knoxbuild/build.py`, `tools/selftest_suite/`). Keeps commercial wall fixtures (`clock`, `corkboard`, `wall_vent`) off exterior facade walls so upstairs shop windows stay aligned, keeps interior boundary doors off stair steps, fits thinned town room counts inside `META_BUDGET`, updates selftest memory/tile-tree checks, and removes `.claude/skills/` from the repository.

## 1.8.6

- **Default "As mapped" roads & smoother curves** (#127, `generator/mapped_roads.py`, `generator/renderer.py`, `knoxbuild/settings.py`). **As mapped** is now the default Road layout. Sub-tile OpenStreetMap digitization jitter is cleaned with Douglas-Peucker simplification while keeping intersections, junctions, and roundabouts pinned; gentle bends and kinks are smoothed with bounded Chaikin corner-cutting while keeping sharp street corners crisp; and post-rasterization edge smoothing shaves 1-tile spurs and fills 1-tile notches. Also fixed `building_mix` loading in `Settings.from_dict()` so **Generate map** works cleanly with saved settings, and added a warning on the **Coastline** toggle explaining that it treats everything outside the landmass as sea.

- **Improved forest generation & Forest settings card** (#121, #120, `generator/rendering/woodland.py`, `knoxbuild/settings.py`). Woods now grow with varied stand sizes, thickets, young trees, undergrowth, and soft edges that spill naturally without covering roads, paving, house clearings, or small meadows. Ground marked as trees by OpenStreetMap or WorldCover always keeps trees, and houses in woods get their own clearings.

- **Tabbed Tools & Properties sidebars** (#125, `templates/index.html`, `static/js/`). Organized the workspace sidebars into focused tabs: **Tools** on the left for map-specific edits (extent, drawn features, zones, changes, hand-built buildings) and **Properties** on the right for whole-map generation settings.

- **Street dressing, landmarks & story vignettes** (#115, #117, #120, `knoxbuild/landmarks.py`, `knoxbuild/props.py`, `knoxbuild/yards.py`). Added street props (awnings, signboards, utility poles, benches, kiosks, collection boxes, dropped kerbs, manholes, parking blocks, yard clutter), unmapped landmarks (steeples, shop signs, silos, masts), story vignettes stamped from map geometry, lived-in front/back yards, revamped cemeteries, and rural/industrial supply dumps.

- **Roads, kerbs, buildings & roofs** (#117, #120, `generator/rendering/roads.py`, `knoxbuild/layout/furnishing.py`). Sidewalks no longer break on diagonal steps, kerbs are never drawn against car parks, crosswalks are painted beneath lane lines, diagonal 2×2 kerbs align cleanly, `_de_dogleg` straightens 1-tile street jogs, fire/police stations and barbershops/salons get richer interiors, and pitched house roofs extend full width without overlapping neighbour walls.

- **Language pipeline & codebase cleanup** (#115, #119, `tools/make_lang_template.py`, `static/js/`, `knoxbuild/catalog.py`). Finished the `lang/english.txt` scanner (`--check` passes with +77 whole messages), split `static/js/app.js` into focused modules (`settings.js`, `drawing_board.js`, `building_editor.js`, `placement.js`), externalized `catalog.py` tables into compressed data, and cleaned up release/CI checks.

- **The ceiling, shared out** (#126, `knoxbuild/mixer.py`). *Most buildings* said
  how many a map may hold; these say how they are chosen.

  *Mix of buildings* is percentages by kind -
  `house=40,shop=15,industrial=13` - so a map can be made to feel like a
  place with a high street rather than an estate, without touching what the
  ground really is. `preset` takes a typical town's shares. The names people
  use work too: farm is barn, warehouse is industrial.

  *Share between towns* spreads that total evenly over the towns and
  villages instead of the map as one lump. A box with two cities and ten
  villages has nearly all its footprints in the cities, so a ceiling used to
  take the villages away first: measured on one map, five settlements got
  193, 16, 12, 6 and 1 buildings; shared, they get 107, 77, 57, 44 and 9.

  Neither is a promise and neither can be, because a map can only keep
  buildings that are on it. Ask for 15% shops where OpenStreetMap has
  twenty and you get twenty - so what a kind or a town cannot use is handed
  to those that can, and the total asked for is still built. The log says
  what was asked against what the ground had (`industrial: 78 asked, 0 kept
  (the map has 0)`), because otherwise a share that cannot be filled looks
  like the setting being ignored.

## 1.8.5.9

- **Setup could not download the map tools** (`knoxmap_setup.py`). The map
  tools are somebody else's release and they retag rather than add: the
  build Setup was pinned to stopped existing, so every new install got a
  404, no tools arrived, and compiling then failed on their absence. Setup
  now asks for the newest release and keeps the pinned build only as a
  fallback for a machine that cannot reach the API, so the next retag
  upstream costs nobody an install.

- **And says so when they are missing** (`tools/compile_map.py`). With no
  tools installed the compile died with "unsupported operand type(s) for /:
  'NoneType' and 'str'", which is nothing anybody can act on: the rail-rules
  step was handed the tools folder without checking there was one. It has
  words for this a few lines later - "the map tools (PZMappingTools) are not
  installed" - and now they are what comes back. The WorldEd backend had
  always guarded the same call; only the Rust one had not.
## 1.8.5.8

- **WorldCover now grows what it says grows** (`generator/rendering/landcover_veg.py`,
  `generator/rendering/fields.py`, `knoxdata/worldcover.py`). On ground
  OpenStreetMap leaves blank, WorldCover used to set the ground colour and
  nothing else: its woods had no trees and its cropland was flat grass. Each
  class now looks like what it is - woods where there is tree cover, bush
  thickets on shrubland, grass tufts on grassland, ploughed fields with corn,
  fallow plots and hedgerows on cropland, dense marsh with open pools on
  wetland, and rocky ground with boulders on tundra and bare ground. OSM
  farmland and wetland get the same fields and pools. The made-up woods that
  used to scatter over land WorldCover describes are gone, and mixed forests
  grow all eleven tree species, broadleaf and evergreen - real game trees that
  change with the seasons and can be chopped - instead of a few broadleaf ones
  that stayed in pink spring blossom.
- **Houses in the woods are livable** (`generator/rendering/woodland.py`,
  `knoxbuild/yards.py`). A forest house gets its own clearing with an
  irregular edge and a curving drive to the nearest road, one per house. Every
  building keeps a 6 m yard clear of cropland, water and OSM farmland plots,
  so no building stands in a field or a lake.
- **WorldCover lands in the right place** (`generator/renderer.py`). The
  renderer's image is padded to whole cells past the bounding box, but the
  grid was read for the box and stretched over the image, which put it up to
  about 150 tiles out near the map's edges - on rotated maps too. It now asks
  for what the image covers, and relief works again on maps with and without
  WorldCover.
- **WorldCover just works** (`web/generation.py`, `knoxmap_setup.py`).
  Generating a map downloads its data once per area - nothing fetched it
  before, so a new area silently got none - and a failed download still builds
  the map without it. Setup installs the land-cover library. "OpenStreetMap
  only" really turns WorldCover off now, as its help text always said, and the
  suggested Rural/Town/Suburb/City preset appears, based on how built-up the
  area is. After updating, Setup refreshes the tree rules, so each map does one
  full recompile on its next build.
- **Lighter on memory** (`generator/rendering/vegetation.py`, `web/maps.py`,
  `static/js/iso_view.js`). Vegetation is rasterized a strip at a time instead
  of holding the whole map's plants, gardens and paving masks at once, which is
  what makes a big map fit on a PC that refused it before. The 2.5D view loads
  its sectors quicker and holds fewer decoded images, and a large box selection
  is drawn whole at a fitted scale rather than cropped to its top-left corner.
  The memory guards read the new per-tile cost, so the advice a map too big to
  make gives is still true.
- **Spanish is complete** (`lang/espanol.txt`). The Leaflet draw tools, the
  PBF panel, the 2.5D view and the window's error reports have translations,
  and `tests/test_lang_files.py` keeps a key from going missing in future.
- **Docker Overpass imports can take a `.osm.pbf`** (`web/geo.py`,
  `templates/index.html`, `docs/SELF_HOSTING_OVERPASS.md`). A Geofabrik
  extract can be mounted and imported without running a query against
  Overpass, and a new Geofabrik import now asks for one.
- **Public interiors** (`knoxbuild/interiors.py`,
  `knoxbuild/layout/furnishing.py`, `knoxbuild/layout/core.py`,
  `knoxbuild/buildtiles.py`, `knoxbuild/catalog.py`). Public bathrooms get
  toilet stalls with doors, and there are more industrial room types. Butcher
  display cases are kept for butcher shops and bakery cases for bakeries, with
  generic cases elsewhere. Rebuilds notice when a layout module changed, so an
  interior fix reaches a map that was built before it. Separately mapped or
  absent sidewalks no longer come out doubled, and a paved path is drawn as
  paving rather than as a dirt trail. Exterior grime stays on the ground floor,
  and a map's save budget accounts for empty metadata cells.
- **A map with no paper map says so** (`web/system.py`, `static/js/app.js`,
  `tools/workshop_check.py`). Build 42 cannot read `worldmap.xml` and draws the
  in-game map from `worldmap.xml.bin`; a mod carrying only the XML opens the
  map on nothing and, on the minimap, on white - the one failure a player
  cannot tell from a broken map. Installing such a mod now says in the warning
  colour that the in-game map will be blank and to install again, and
  publishing one is refused, since it would ship a blank in-game map.

- **Why a building is not there** (`knoxbuild/build.py`,
  `tools/why_no_building.py`). A map is never all of OpenStreetMap: a
  footprint is left out for being too small to furnish, too big to lay out,
  off the edge of the map, already covered by a building placed before it, or
  mostly road. The build said how many went each way, which is no help at all
  to somebody looking at the gap where their own house should be. It now
  writes a row for each footprint it left out - what the building was, where,
  how big, and why - as `<map>_left_out.csv`, and a tool reads them back for
  one place:

      python tools/why_no_building.py output/mytown
      python tools/why_no_building.py output/mytown --tiles 300,300 --radius 150
      python tools/why_no_building.py output/mytown --at 39.1155,27.1884
      python tools/why_no_building.py output/mytown --reason road

  Each reason comes with what it means and what can be done about it, and the
  buildings that were placed nearby are counted beside the ones that were not.
  The file goes into the zip *Report a problem* makes, so a report about a
  hole in a town carries the answer with it.

- **Most buildings** (`knoxbuild/procedural.py`, `knoxbuild/settings.py`).
  A ceiling on how many buildings the whole map may hold, as a number rather
  than True map generation's "about half". The landmarks are kept - a map
  worth driving across has a police station and a school on it - and the
  housing is spaced out until the count fits, so what goes is spread over
  the whole map instead of coming off one end of a list. No random stream,
  so a map built twice is the same map. 0 is no ceiling, which is the
  default. A mapped terrace is left as the one building the survey drew
  rather than cut into its shopfronts while a ceiling is set, since
  otherwise one footprint becomes a dozen buildings and the number asked
  for means nothing. It is a ceiling, not a quota: footprints skipped for
  other reasons come off the total, and a footprint too big to be one
  building is still cut into ones that fit.

- **And without a command line** (`knoxbuild/why.py`, `web/zones.py`,
  `static/js/app.js`). The Buildings step now says how many footprints did
  not become buildings and why, in words - "667 off the edge of the map, 22
  mapped twice over" - with a *Why is my building missing?* button that picks
  the Change tool and loads what the map was built from. Click a building and
  it says whether it was built, and if not, the reason and what to change.
  The wording lives in one place, so the window and the tool cannot answer
  the same question two different ways. Footprints now carry their
  OpenStreetMap id through to the map's geojson, which is what ties a
  building on screen to the row the build wrote about it.

## 1.8.5.7

- **Setup works on Build 42.22.** `floors_exterior_natural_01` ships tiles 8-11,
  16 and 17 there - 18 is gone - so the `Yard bed_soil` rule was dropped and
  `road_rules_ok()` failed. The rule takes 16 and 17 as tilled soil as well as
  18, and stray `trash_01_13` rules from older runs are stripped.
- **`Rules.txt` on Windows.** `lay_rule_blocks()` did not match a rule when the
  file was CRLF, so a patch silently changed nothing; it matches either ending
  now, and the road-rule check accepts `Yard bed_soil` or `Kerb W`.
- **Curb and traffic-line sheets are registered.** `ensure_road_catalogue()`
  puts every curb, traffic line and curb blend sheet into `Tilesets.txt`, so a
  setup cannot finish with question-mark pavement for a missing sheet.
- **Floor packs follow the game.** When a patch updates the game's
  `*.floor.pack` files, `Setup.bat` re-merges their tiles into the local sheets
  rather than leaving the previous build's floors.
- **Trees on Build 41 say so.** `patch_rules_b42_trees.py` names the case when
  only the legacy `vegetation_trees_01` sheet is present and points at the B42
  beta branch, instead of failing quietly; a missing sheet no longer stops the
  rest of the tree patch.
- Regression tests for the road rules in `tests/test_road_rules.py`.

## 1.8.5.6

- **Windows keep their siding and grime.** A wall with a window asked the trim
  and grime tables for the numbered cut-out key the wall tile uses, and those
  tables only carry `WestWindow`/`NorthWindow` - so every window square came out
  with no foundation band and no weathering, a clean patch under the glass
  (`knoxbuild/buildtiles.py`). Overlays look their own window tile up now.
- **A 2.5D view of the town, in the game.** A new tab draws the compiled map as
  Project Zomboid draws it: pan and zoom, roofs or furnished interiors, a box
  drawn over any stretch of street to render it 1:1, and the whole town with
  its interiors. The render cache is keyed on the map, so compiling again shows
  the town as it is now.
- **Roads: Knox County straight (clean), and it is the default.** Short kinks
  between runs are squared, a street keeps to one grid line or one diagonal, and
  the shifts of a tile or two in the middle of a run are gone. Sidewalks take
  their width from the road rather than from rounding, so neither side loses its
  pavement, and the spikes along kerbs and sidewalk corners are smoothed off.
- **Restaurant kitchens are worktop wall to wall.** The commercial counter
  budget came out at nothing, so a kitchen had one counter and bare wall beside
  the stove; small ones read worst. Street bins and mailboxes stand beside the
  pavement now and only where there are buildings; the benches at the kerb are
  gone.
- **A gym is laid out in rows.** Treadmills shoulder to shoulder facing the
  mirrors, the weights behind them on evenly spaced lines, instead of a machine
  every other tile and three of them at odd angles.
- **Nothing stands in a doorway.** A door moved off the staircase, or opened
  when there was nowhere to move it to, could land on a bed already made up:
  a bedroom whose only way in was the foot of its bed.
- **Under the hood:** `layout.py` is a package of nine modules, the test suite
  collects cleanly and runs in a fast and a slow half, CI has Windows jobs, the
  frontend has a real lint and test step, and a compile whose worker dies in
  native code finishes the unfinished rows instead of failing the map.
- **Weathering on every storey.** Grime was laid on the ground floor only, so a
  tall facade was clean above it; every storey is weathered now. The foundation
  band stays where it belongs, at the base.

## 1.8.5.5

- **A mansion is a big house, not a tall one.** Large houses were judged by
  the whole house's floor, so two storeys of 132 tiles cleared the bar and a
  12x11 house with an upstairs got a gallery, a piano and a book-lined study.
  Half a town was dressed as a mansion: bedrooms came out half furniture and
  the upstairs windows fell out of their columns. The rule is the ground floor
  it covers.
- **A mansion hangs a gallery and keeps a study of books.** Pictures were
  counted inside a room's piece budget, so adding them to the wishlist came to
  nothing; a mansion raises the wall-art cap instead, and its study is books
  wall to wall.
- **A picture takes the wall before the bookshelf does.** Wall art hung last,
  after a dresser or shelf had taken the wall, and the game drew the piece over
  the print. It hangs before the room's furniture now, on bare wall first and
  on the north wall before the west one.
- **Chandeliers are gone.** Two tiles that never joined, placed off the room's
  middle, more of them with every storey.
- **A doorway keeps a sleeve of floor.** One tile either side of a room's
  walkway, and of every door in it, is off limits to anything but a bed or a
  stove: a dresser on one side and a sofa on the other left a single tile to
  walk through, which is what furniture blocking a doorway looks like in the
  game. Free tiles pinched to one tile between two pieces fell from 666 to 375
  across thirty houses, and the coat rack beside every outside door went with
  it.
- **Upstairs windows stand over the ones below.** A window bay is kept where
  the window below stands even with furniture against that wall, instead of
  sliding along to the next clear stretch.
- **No two-storey foyer.** A .tbx cannot say that a floor is open to the one
  below: a level with no floor tile over a room reads as outdoors, so a carved
  and railed opening still came out as two holes with no wall.
- **Concrete fields are gone.** A street was paved where only a quarter of its
  frontage was built up, and rural blocks are a kilometre across, so one farm
  paved a whole field. A block over 200x200 tiles is never paved wall to wall.
- **Road spikes and diagonal flyovers.** A pavement tile with no pavement
  either side of it - a diagonal step in the kerb - becomes grass instead of a
  lone lip, and a flyover whose crossing is more than a fifth off square is a
  ground junction, because its ramps cannot line up with the tile grid.
- **Gas pumps are two tiles.** Each pump was drawn as one tile of a two-tile
  sprite. Half pumps are placed as a pair now, dropped rather than drawn cut
  when the second half will not fit, and a fuel station mapped only as a point
  gets pumps on a pad instead of a little station of its own.
- **Say which extract to build from.** The Tools tab takes an .osm.pbf:
  Browse, Use, Clear, and Check. A picked file is read where it lies and wins
  over the guess at a Geofabrik region; if it cannot be read the map stops
  rather than quietly asking the public servers instead. The checker reports
  size, bounding box, object counts and what is tagged as road, building,
  water and green, and warns about a class that is missing.
- **Every module ships.** The extract tools were missing from the shipped-file
  list, which is what the updater deletes by: a file missing from it never
  reaches anybody's install.

Rebuild the buildings, compile and reinstall an existing map to see the
interior and window changes.

## 1.8.5.4

- **Mansions and living rooms.** Large houses get richer interiors, a piano
  and chandeliers. Chandeliers are placed away from doorways, and smaller
  living rooms and finished basements try to put the sofa facing the TV.
- **Roofs stay on houses.** Roofs that could come out missing now use a
  supported shape, and flat roofs no longer get floating vents and hatches.
- **Safer map saves.** KnoxMap reports when settings, drawings or edits cannot
  be saved. A failed or stopped OSM download keeps a new map's saved drawing.
- **Large maps fit the game's room budget.** When needed, interiors are
  simplified to reduce room metadata and help large maps save in the game.
- **Smaller downloads across state borders.** Extracts covering both sides of
  a border can use the relevant regions instead of downloading a whole country.
- **Spanish and map management.** The interface has additional Spanish
  translations, and maps can be deleted from within KnoxMap.
- **Linux and macOS setup.** Setup and detection fixes help locate the map
  tools, vanilla world map and tile definitions.

Rebuild the buildings, compile and reinstall an existing map to see the
interior and roof changes.

## 1.8.5.3

- **TVs face seating in small living rooms.** A sofa and TV can now fit
  without a coffee table, including in finished basements. If no aligned
  pair fits, the TV is left out rather than placed opposite other furniture.
- **Large houses are mansions inside.** A house whose storeys add up to
  `HOUSE_BIG_FLOOR` tiles or more of floor now lays dark wood and red carpet in
  its living rooms, halls and bedrooms and white tile in its kitchens and
  bathrooms, and dresses its rooms past the usual wishlist: a chandelier
  (`lighting_indoor_03`) over the hall, dining room and living room, rugs under
  them, and a parlour grand (`recreational_01`) in the dining room
  (`knoxbuild/layout.py`: `MANSION_EXTRA`, `MANSION_FLOORS`, `Plan.grand`;
  `knoxbuild/tbx.py`: `floor_options`). The pieces are ceiling and floor
  coverings, so a mansion keeps the free floor in one piece and its windows in
  columns; a small house is untouched.
- **Houses keep their roofs.** A hip roof (`Peak30Quad`) was chosen for
  rectangles whose longer side is even, and the world painter has no branch for
  those - it drew nothing, so the house kept its walls, showed the ceiling tile
  where the roof should be and lost the roof entire. The longer side must be
  odd for a hip now; 108 houses in one town were roofless this way
  (`knoxbuild/tbx.py`, `tests/test_roofs.py`).
- **Roof plant stands on the roof.** The vent and the hatch were
  `attachedCeiling` tiles, and the game hangs one of those from the ceiling of
  its level - on a roof floor that is a storey above the roof, which is why
  flat-roofed buildings had vents and hatches floating over them. Only the
  air-conditioning unit, which stands on the floor, goes up there now
  (`knoxbuild/tbx.py`).
- **Proposed roads are optional.** Enable Proposed roads in More settings to
  include roads marked as proposed in OpenStreetMap. Existing OSM caches are
  refreshed to retrieve the additional tags.
- **Unfittable railways no longer stop generation.** A railway that cannot fit
  the game's connected track pieces is logged and left blank while the rest of
  the map continues generating.
- **Less rifle-script console spam.** The guaranteed rifle script now ignores
  nested item-picker containers. Reinstall existing generated maps to update
  the script, including all enabled KnoxMap maps that contain it.

## 1.8.5.2

- **Extracts work in more Windows folders.** Paths containing accented or other
  non-English characters are passed to the OSM reader through a compatible
  Windows path. If the system cannot supply one, automatic mode falls back to
  Overpass and extract-only mode explains what to do.
- **Big trees on older mapping tools.** Setup restores missing Build 42 tree and
  flower entries to the tile catalogue before extracting artwork from the game.
- **Windows C++ runtime check.** Windows now requires the Microsoft Visual C++
  x64 Redistributable 14.51.36247 or newer. Setup explains where to get it if
  it is missing or too old. The minimum is the current version checked for this
  release; it does not require the full compiler or Build Tools.

## 1.8.5.1

- **The town follows the road that is drawn.** Roads are redrawn onto the
  game's grid and its 45-degree runs and everything beside them is carried with
  them - but that carry was worked out between junctions only, so wherever a
  stretch between two junctions had been redrawn the town was left standing
  where the old line was: houses a tile or two off their street, and the police
  station's grown footprint straddling one, which dropped it from the map
  altogether. A house keeps its distance from its road now, and every landmark
  is laid out at the size the game gives that kind of building.
- **Railways fit at the corridor's ends.** A coarse or clipped railway fragment
  at the end of a corridor is fitted with a connected piece instead of a loop,
  and an endpoint that falls between two native assembly ports is no longer
  rejected - which used to abort the whole generation.
- **An extract with bad text says so, and moves on.** Malformed UTF-8 in an OSM
  extract is logged with the failing file's name and treated as an extract that
  cannot be read: automatic mode falls back to Overpass, extract-only mode says
  how to recover. Valid non-English names, cached extracts and whole-map builds
  are untouched.
- **Woodland drawn faster.** Woodland pixels are processed in strips by the
  existing Rust worker: 11.4 s to 2.4 s on a cached Cookeville pass, the same
  image, with the Python path kept as the fallback and small images left in
  Python.
- **An incomplete Python is repaired instead of crashing.** KnoxMap checks that
  Flask, requests, numpy, Pillow, pyproj and Shapely load before it opens the
  window; if they do not, Setup runs, the imports are checked again and a
  corrupt package is retried once. The minimum is 64-bit Python 3.12 to match
  the pinned packages, Shapely is 2.2.0 for Python 3.15, and Setup's own
  runtime is pinned by SHA-256.
- **For whoever works on KnoxMap.** The launcher's own checks now leave the
  environment the launcher looks for, so "Run it on Windows" tests the launcher
  instead of failing at its first step, and the rail fallback test no longer
  needs a built worker beside the code to assert anything.

## 1.8.5

- **A new window.** KnoxMap opens on a Home screen with one search box: type a
  street and number, a town or a city, press Enter and pick a result. Home also
  lists your maps, with Update and Uninstall, your saved areas and *Check my
  setup*. Menus along the top hold everything; tools on the left, Properties
  and Layers on the right; every map you open gets a tab with an ✕ to close it
  and can be popped out into its own window.
- **One button does the next thing.** Above the map, a row of steps (Generate ›
  Buildings › Compile › Install › Publish check) marked done, running or needing
  to be redone, and one big button that does whatever comes next. While it runs
  the button is Stop. Click a step to see its details: the population census,
  the WorldEd fallback, the name and mod id for the game. Turned off, the
  search results list showed the map through it; it has a solid panel now.
- **Português (Brasil).** The whole window is translated - every line, the
  settings and their explanations, the drop-down choices. Languages are picked
  from a 🌐 menu, each in its own name, and a language file can name itself with
  a `# name:` line; the README explains how.
- **The fast road router is in the download.** `knoxroute.exe` was never put in
  the releases, so the Vanilla curves road layout quietly fell back to a Python
  search about 100× slower: minutes on a town became hours on a city. It is
  built and packed for Windows, Linux and macOS like `knoxlots`, the release
  fails if either is missing, and *Check my setup* says so if it ever is.
- **Big maps.** Stop works within a second, even while a compile reads the
  buildings or makes rows of cells. The pre-compile building check no longer
  drops buildings over a wall decoration, runs on every core, remembers the
  files it already checked and shows progress. A compile stopped by a crash is
  carried on from where it stopped, but only for the same map. Update and
  Install show a bar and a file count while a big map copies.
- **Rails and bridges drawn faster.** Fitting the game's own rail pieces is
  done by the Rust worker rather than in Python, bridge, railing and monument
  footprint tests are batched, and a valid endpoint that falls between two
  native ports is no longer rejected - which used to abort a whole generation.
  A corridor that took 17 s takes 0.5 s. The Python path is kept as the
  fallback, and Stop ends the native search.
- **A standalone map is only itself.** Unticking Standalone no longer shows
  Knox County as grey boxes or a second copy of the map behind it.

## 1.8.4.3

- **Real track.** A railway is laid with the game's own rail pieces instead of
  a line of one tile: straight runs, bends and junctions are fitted to the
  mapped centre line, over a dirt bed. Fragmented ways are joined, minor
  drift is straightened, parallel tracks line up, and the short spur, yard and
  crossover branches that clutter a corridor are left out. Buildings, fences
  and vegetation keep off the track.
- **Garages look like garages.** A low brown shingle gable in place of the
  flat slab, with white gable ends, across orientations and widths; concrete
  floors inside; and one wide door in the opening rather than a row of doors
  with a post between them.
- **Back yards vary.** A house's yard is a family's with a grill, a laundry
  line, a garden, or bare ground, fenced in one of four styles, deeper or
  shallower, chosen from the house's own seed - so a rebuild puts the same
  yard back on the same house.
- **Streets without kinks.** Small sideways steps in a road are straightened,
  junctions and one-way limits are kept, and the houses beside a street are
  placed from the final snapped line rather than the one it replaced.
- **Consistent road edges.** Asphalt and sidewalks are the same width end to
  end with 45-degree corners instead of the extra-width tile at a bend, across
  a way that the map splits in two, and the clearance masks and the selection
  outline follow the same shape.
- **Build uses the drawing on the screen.** A sketch that was changed since
  the last build is picked up, its terrain and footprints refreshed first; one
  that was not is left alone instead of being regenerated.
- **A ramp lands on the deck it climbs to.** Two ramp tops in a hundred had no
  deck over them, because the ramp's last tile crossed a railway bridge; the
  missing deck is laid in the ramp's own direction and capped with the rest.
- **Cities that fit in memory and carry on.** Room tables are made level by
  level, so a cell's compile no longer dies for want of memory; a stalled
  build is broken into smaller batches with progress that moves; a compile or
  a build stopped by a crash is carried on from where it stopped rather than
  started again.
- **One KnoxMap per map, and a closed window stops its work.** Generating,
  building and compiling a map take its lock, so a second copy cannot work on
  the same map alongside the first; closing the window asks every running job
  to stop.
- **Compile after a restart.** The window offers Compile for a map that is
  already built, and follows a compile that is already running, instead of
  only offering it straight after a build.
- **A standalone map is only itself.** Knox County is no longer drawn behind
  it, so the world it sits in is its own.
- **A compile that fails says why.** An error with no message used to produce
  "Compile failed" and nothing else; it now names the failure, and a compile
  that ran out of memory says so and keeps what it made.
- **For whoever works on KnoxMap.** A ruff configuration and a dev
  requirements file, so a contributor gets the same feedback CI does; the
  shipped-file list is in the repository and checked in CI, so a new module
  cannot be left out of a release in silence; and the update routes have tests
  for what they refuse.

## 1.8.4.2

- **Five optional data layers.** A map can now read ground cover from ESA
  WorldCover, relief from USGS 3DEP, coastlines and place names from Natural
  Earth, hospital identities from HIFLD and a tint from the NOAA climate
  normals. Each is a knob in *Fine tuning* (`landcover`, `elevation`,
  `ne_context`, `hospitals`, `climate_flavor`), each is fetched through a
  cache in `cache/datasets/` and copied into `<map>/.knoxdata/`, and each
  degrades to what the map looked like before if it cannot be had - the build
  never fails because a download did. OpenStreetMap always wins: a layer only
  fills ground nobody claimed.
- **Everything a map used is credited.** `ATTRIBUTION.txt` names every
  source the map actually drew from, layer by layer.
- **Heavy dependencies stay optional.** Raster layers import rasterio and
  pyarrow only when they run, and Setup says whether they are installed, so a
  plain install still builds plain maps.
- **Roads are routed by knoxroute.** The Rust A* search over the OSM graph
  does the routing (`rust/knoxroute`), with the Python side feeding it and
  falling back when the binary is missing. A deadlock on the search pipe that
  could leave a map stuck at 390 of 1,771 links for ten minutes is fixed, and
  a search that runs away is stopped after 600 s.
- **Long links fit again.** Template fitting sampled every corner pair on a
  long road, so a 20 km link took minutes; it is bounded to 256 samples and a
  1 m simplify, and that link now fits in ten seconds.
- **The compiler obeys the machine.** Compile workers are capped so the
  compile never takes more than three quarters of the installed RAM, whatever
  `compile_workers` says: 16 GB gives 4 workers, 8 GB gives 2, and a machine
  whose memory cannot be read gets one.
- **Unnamed maps are `knoxmap_`.** A map generated without a name is now
  `knoxmap_<timestamp>`, not the old `knoxify_`.
- **A build lands where the map was placed.** Builds used to ignore the
  placement saved for a map and pick a free origin each time, so the window
  and the compiled cells named different cells and installing answered "this
  map has been moved since it was last compiled" however often it was
  compiled again. A build now keeps the placement, then where the project
  already stands, and only then looks for a free cell.

## 1.8.4.1

- **Stairs down get a room of their own.** A house's cellar stairs go behind a
  door in a one-wide stairwell, flats and ordinary works the same, and bigger
  buildings get a stair hall. Open stairs in the middle of a room are the last
  resort, and a bedroom is tried before them. Blocks of flats get basements: a
  shared laundry and the tenants' store rooms.
- **Five kinds of cellar.** A house's basement is a plain store, a finished rec
  room, a workshop, a family's shelter or a store, chosen from the house, with
  the finished ones keeping the house's own walls and floor.
- **Malls are one mall.** A mall is kept whole up to 60,000 m2 instead of being
  cut into blocks, and a "Center", "Centre" or "Plaza" with shops mapped inside
  is a mall too. A big one is laid out as a US enclosed mall: anchors at the
  ends, a centre court with escalators and a lift, units down both sides, a
  food court, kiosks and a service corridor behind. The side arms run through
  to the outer wall with shops down both sides, and a mall is drawn as retail
  on the paper map.
- **Industrial yards.** Works get tarmac yards on light grass instead of
  gravel from fence to fence.
- **Fuller streets.** A row of detached houses with a gap in it is filled, and
  a row is carried on past its last house, where it was left alone before. A
  shed or garage stands behind about a third of the houses on a street, on
  every map.
- **No dark patches on the roads.** The smooth grime patches that looked like
  shadows across the tarmac are gone from streets and yards.
- **Close the map window.** The panel that opens after Generate has a Close
  button, so you can make another map without quitting.
- **Back yards:** both halves of the deck chair are placed together or not at
  all.
- **Publishing to the Steam Workshop.** Installing a map now writes the
  `preview.png` and `poster.png` the Workshop wants, so the Publish check stops
  warning about a missing picture. `tools/make_map_workshop.py` lays an
  installed map out for the game's uploader with a standard Workshop page,
  which credits OpenStreetMap, The Indie Stone and KnoxMap.
- **KnoxMap is credited in the map itself.** Near the first spawn house a clear
  patch of lawn is lettered "KNOXMAP / BY EUCLID80TR" in the ground, and the
  paper map names everyone who has worked on KnoxMap. The ground lettering is
  part of the compiled map, so it stays with it.
- **No houses at the ends of an address range** (`generator/osm.py`,
  `generator/rendering/buildings.py`). Where a street's numbers are mapped as
  an address interpolation - a line along the street, numbered "2" and "48"
  at its ends - the two end points each became a house, wedged in between the
  real ones Overture filled in. Common in Canada, where CanVec imported these
  across whole towns. The ends of a range are no longer taken for homes; maps
  fetch their map data again to pick this up.

Regenerate a map, and start a new world, to see these.

## 1.8.4

- **Basements.** Houses (about 4 in 10), schools, hospitals, police, civic
  buildings, malls, churches and industrial sites get a basement below ground,
  its stairs coming up through the ground floor. Military bases go 2 to 8
  levels down under the whole site. Set the share with Basement share and the
  depth with Max basement depth; depth 0 turns them off. Basements need the
  knoxlots compiler: with WorldEd the build makes none.
- **Front paths for everyone.** Flats, churches, civic buildings, clinics and
  libraries get a path to the pavement, a stoop and a porch light. Paths and
  drives reach houses set far back, and never run through a neighbour's yard.
- **Big maps crash less.** The spawn picker no longer crashes on a big map (it
  now shows the map's picture), the paper map keeps each cell under the game's
  limit, and you are warned when a map's rooms near the game's 10 MB save
  buffer.
- **Apartment blocks.** A big building three or more storeys up is flats, not
  one house repeated on every floor with sixteen offices and eight laundries.
- **Restaurants.** A big restaurant has several dining rooms, each with a
  kitchen behind it, instead of a kitchen as big as the dining room.
- **Rooms.** House plants are in pots, not shrubs growing out of the floor. No
  dresser in the bathroom or in front of a toilet, and no furniture shutting a
  small bedroom off. A house's cellar laundry has one washer, not a
  laundromat's rows.
- **Gas stations** with a mapped canopy get the canopy roof over one tidy
  forecourt.
- **Back yards:** the deck chair is no longer cut in half.

Regenerate a map, and start a new world, to see these.

## 1.8.3.2

- **Maps placed at an odd cell compile.** "origin_x and origin_y must be
  multiples of 8 (a chunk)" stopped every map placed or moved to an odd world
  cell: a cell is 300 tiles, 4 off the 8-tile chunk grid. The compiler now
  works in tiles there.
- **One wood per home.** A bedroom no longer has a black table, dark dressers
  and a pale bookcase: a house is furnished in one wood (white, light, dark or
  black) and each flat in its own. New low tables and dining tables in those
  woods, from the game's own tiles.
- **No bathroom halls.** Churches, libraries, schools and fire stations had
  bathrooms of up to 95 tiles. A bathroom over 30 tiles keeps a bathroom's
  worth and the rest is a store room.
- **No empty tiny houses.** A two-storey house under 9 tiles across had its
  stairs down the middle and nothing anywhere. Its stairs now go where there
  is room beside them, or it is one storey.
- **The small things**, in about the shares Knox County's houses have them: a
  coffee maker, toaster and clock in kitchens; a bin, hamper and mirror over
  the basin in bathrooms; a lamp on every bedside chest, a vanity, a cot in a
  baby's room; a radio, clock and air vent in living rooms; a telephone, coat
  rack and door mat by the front door; boxes in closets and stockrooms; a sale
  sign in shops.
- **Rooms.** Big houses are cut into proper rooms, windows keep clear of
  furniture, and no room is reached only through a bathroom. Kitchens work
  (fridge, stove and sink on one run); bars, laundromats, gyms, churches and
  salons are fitted out as such; homes are furnished for who lives there.
- **Gas stations** have the game's own Fossoil canopy; drinks machines stand on
  west and north walls only, facing in.
- **The M map no longer goes blank** over a long road (Zombaxx, #60): long
  streets are written in joined pieces the game can draw. Needs regenerating.
- **Rotate a selection**, choose where OSM data comes from, steadier downloads,
  and a Russian translation (Sp0nge-bob, #58).

## 1.8.3.1

- **Compiling is about three times faster.** Building the cells before the Rust
  compiler runs used only 4 of a PC's cores whatever it had, because it could
  not read how much memory was free. It now reads it the way the rest of
  KnoxMap does and runs a worker per GB free, up to one per core. On a
  418-cell town this took 320 s down to 110 s, with byte-identical lot files.
- **No more "moved since it was last compiled" from a compile you just ran.**
  Ticking Standalone moves the map to cell 0,0; done while the map was
  compiling, the compile finished under the old place and the install refused
  it. The map cannot be moved, or made standalone, while it compiles, and the
  Standalone note says it moves the map. Every move is now written to the log.
- **Offices.** A whiteboard no longer has a window through it: windows keep
  off every tile a wall piece covers, not just its first. Each desk's chair is
  pulled up to it, facing it, instead of standing on its own across the room.
- **Nothing in a one-tile spot.** A room's one-tile-wide tail or one-square
  nub gets no furniture: no counters and sink down a kitchen's narrow end, no
  toilet in a bathroom's nub, where nobody could stand to use them.

## 1.8.3

- **Fill gaps in streets** (`generator/rendering/infill.py`, setting
  `fill_frontage`, off by default). Where a street has buildings either side of
  a stretch with none, the gap is built in like its neighbours: same width,
  depth, set-back, kind and storeys; wall to wall along a street wall, with
  gaps between detached houses. Never across a road, on water, in a park, wood
  or farmland, or over another building; a gap too narrow for a neighbour-sized
  building, or beside a church, school or garage, is left alone. Needs no
  download. A gap is measured from its neighbours' walls, so the same map
  fills the same way on Windows and Linux, and houses near the pavement keep
  their side gaps rather than becoming a terrace.
- **A warning before a big map.** The area panel says how long Generate map
  should take, and pressing it on more than 60 km² or 20,000 tiles a side asks
  first, with the size in km², cells and tiles.
- **Shops.** Nothing stands in front of a cooler's door, and no cooler faces a
  wall. Drinks machines and stands inside the shop front face the shop, not
  the window. The red shelf and the glass display case no longer face the
  wall. Convenience and corner stores sell fresh produce from a couple of
  stands, and a gas station shop from one.
- **Gas stations** have pump islands on concrete, pavement along the shop
  front, a canopy, and toilets and a stockroom in the shop.
- **Interiors laid out by trade.** Offices have workstations in rows across
  the floor. Classrooms have desks in rows, clinics the couch out in the room,
  a big supermarket a second till, and delis, pharmacies and butchers a
  service counter along the back. Bookshops get a reading nook. Stockrooms
  have racks standing in rows, a living room's sofa faces the TV, and a big
  house is cut into rooms by what it needs. Clothes racks stand on walls
  only; the middle of a clothes shop is tables of folded stock.
- **Faster yards** (`knoxbuild/yards.py`), with the same output, and painting
  garage paths no longer hangs on a large map. A garage gets one wide garage
  door instead of three house doors.

## 1.8.2

- **Maps are built from an OpenStreetMap extract, not live Overpass queries**
  (`generator/extract.py`). A town was a few hundred requests to public Overpass
  servers that other people run and pay for. KnoxMap now finds the smallest
  Geofabrik extract that covers the map (a state, a country), downloads it once
  into `cache/extracts`, asks Geofabrik for a newer copy at most every two
  weeks, and reads the map out of it on this PC with the same tag filters. It
  needs `osmium` (pyosmium; Setup installs it). Without it, or where no extract
  covers the place, KnoxMap falls back to Overpass. Set `osm_source` in
  `knoxmap_config.json` to `extract` (never Overpass), `overpass` (the old way)
  or leave it on `auto`.
- **Overpass manners**, for when it is still used (`generator/osm.py`). A server
  that fails is rested for twice as long each time, up to an hour, and for as
  long as it asks in `Retry-After`; one that refuses us (401, 403, 451) is left
  alone for a week, across restarts. A resting server is not asked at all,
  where it used to be asked last. One request at a time to a host, two seconds
  apart. The start-of-download check reads each server's `/status` page instead
  of sending a query. `overpass.atownsend.org.uk`, whose operator asked us to
  stop, is no longer in the default list.

## 1.8.1

- **A building you built can go to somebody else** (`knoxbuild/share.py`).
  Hand-built buildings lived in two or three files beside the app and could
  not leave the PC they were made on. **Share** now writes the whole of one -
  the .tbx, the drawing it was made from, what it stands in for and who built
  it - into a single `<name>.knoxbuilding.json`, and **Take one in** reads one
  somebody sent. What arrives is treated as a stranger's file: it is refused
  unless it really is a building, under the size a building can be, and with
  no XML document type declaration in it (a few nested entities expand into
  gigabytes in the parser that reads these).


- **Buildings people sent in ship with KnoxMap** (`presets/library/`,
  `tools/add_shared_building.py`). Send a building to the Discord and it can
  go into a library every release carries, with the builder's name on it;
  every map can then be built from it, the same way as from one of your own.
  `python tools/add_shared_building.py <file>` checks a submission, puts it in
  and records what it is. A building of your own with the same name is the one
  used, so a shipped building can be opened, changed and saved without an
  update undoing the change - and a shipped one cannot be deleted, since it
  would come back with the next update anyway.


- **Big trees** (`worlded/patch_rules_b42_trees.py`,
  `generator/rendering/vegetation.py`). Build 42 fills its own woods with
  jumbo trees - one tile each, with a picture several tiles across - and in
  its maple forest a jumbo XL or XXL comes up about thirty times as often as
  a plain tree. KnoxMap placed none of them, ever, so every wood and park it
  made was undergrowth: "big trees seem to almost never generate, leading to
  very disappointing results". Woods, parks, hedgerows and the odd garden now
  grow jumbo, jumbo XL and jumbo XXL trees, each with the square of clear
  ground around it that the game's own tree features reserve.


- **A tree the game knows is a tree** (`worlded/patch_rules_b42_trees.py`).
  Of the 24 pictures on a species sheet Build 42 gives a tile definition to
  the first eight, four sizes in two seasons, and it is the definition that
  carries the `tree` property - what makes the thing a tree the game can
  grow, chop and blow about in the wind. Every tree KnoxMap had ever placed
  sat past that, on a picture with nothing behind it: it drew, so nothing
  complained, and it was scenery. Trees are now placed on the defined tiles,
  in sizes that follow the rule they come from - a dense wood is grown trees,
  a scrubby edge keeps the saplings and the half-grown ones - which is also
  why small trees were as rare as big ones. A park belt and the scrub over
  open country take young trees outright, a quarter of them or so, so that a
  stand of trees is not all exactly one height.


- **Parks have trees round the edge** (`generator/rendering/vegetation.py`).
  A mapped park came out as mown grass with whatever the wild growth pass
  happened to drop on it. A park's trees stand in a belt round its edge, deep
  enough to screen it from the streets and with the big ones in it, and its
  middle is left open with the odd specimen tree - and the paths through it
  keep their width.


- Furniture no longer blocks doors or routes: pieces are placed around a
  reserved walkway, decoration is dropped before essentials, and pieces on
  window squares are moved instead of deleted; about 2.4% of pieces are
  removed, down from 7.2%.
- **Tower interiors** (`knoxbuild/tower.py`, `knoxbuild/layout.py`). Towers
  (civic buildings of 12 or more storeys on a footprint of 14x14 or bigger)
  get a central core with a bank of lifts, open office floors around it, a
  lobby on the ground floor and a plant floor near the top.
- **Taller towers**. The height limit is raised to 31 storeys: Build 42 has
  32 levels above ground and the roof takes the last one.
- **No overlap warning on standalone maps**. Standalone maps no longer warn
  about overlaps.
- **Room sizes follow room type** (`knoxbuild/sizing.py`, `knoxbuild/layout.py`). Houses and
  flats pick their rooms first and cut the floor to each room's size, so a bathroom is no
  longer the size of a bedroom or a living room. Floors it cannot cut this way (small or
  irregular footprints) keep the old layout.
- **Every building is rebuilt once**. The building cache is keyed on the layout sources, so
  the first build after updating lays out every building again.
- **No more cabinets over nothing**. A wall cabinet or microwave above a counter that was
  removed to clear a doorway is removed with it. This also affects shops, offices and other
  non-home buildings, and buildings laid out by the room solver.
- **The chosen area can be moved and resized on the map**
  (`static/js/app.js`), from a player - thank you. Drag the rectangle,
  polygon, circle or place outline to move it, and its corner handles to
  reshape it, with the corner boxes and the area updating as you drag. The
  handles are there from the start rather than behind the Edit button, and
  stand aside while a drawing tool is in use.


- **An Update button for installed maps** (`web/maps.py`, `static/js/app.js`).
  A map already in the game can be brought up to date from the maps list
  rather than installed again by hand.


- **A map still downloads when every data server is down** (`generator/osm.py`).
  Tiles already in the cache are used when no Overpass server answers, rather
  than the download failing outright.


- **Walls where buildings overlap, and roofs on wide wings**
  (`knoxbuild/buildtiles.py`, `knoxbuild/buildroofs.py`). Where two lots
  overlap, the later one's wall now replaces the earlier one's rather than
  both standing; a wide block among several wings takes the 45-degree roof.


- **Russian**, in the language menu, from a player - thank you. All of it: the
  window, the settings and the map controls, in the informal "ty" form the
  Spanish and Turkish files use. A handful of lines cannot be translated -
  paths, css classes, hotkeys and WorldEd's own menus - and stay in English on
  purpose.

## 1.7.6.4

- **More map data servers, a server test, and a server of your own**
  (`generator/osm.py`, `web/geo.py`, `static/js/app.js`). Four more public
  Overpass servers are tried: `overpass.private.coffee` (worldwide) and three
  regional ones (UK and Ireland, Virginia, Ethiopia). The regional ones answer
  nothing outside their area, so they are asked last, and an empty tile is only
  believed when a worldwide server agrees. **Map data server** now has a
  **Test the servers** button that shows which answer, and **Run your own
  server (Docker)** starts, stops and uses a local Overpass server from a
  Geofabrik extract.

## 1.7.6.3

- **Choose where maps are installed, and take them out again**
  (`web/system.py`, `knoxmap_setup.py`, `knoxbuild/mapstate.py`,
  `tools/make_map_mod.py`). The Zomboid folder maps go into can be set in the
  app (Zomboid folder) and in Setup, not only through `ZOMBOID_DIR`. A map can
  be uninstalled from the list; only a folder KnoxMap installed itself, marked
  in its `mod.info`, is ever removed. Installing checks the free space first
  and refuses, with the size it needs, rather than stopping half way. The map
  list says which maps are installed.


- **Rooms are no longer walled in glass** (`knoxbuild/catalog.py`). One of the
  game's wall sets used as an interior wall style is a row of glass storefront
  panes, so a garage or bedroom could come out as a glass box. It, and any
  other glass set, is left out of the interior wall styles. Houses may get
  different interior wall colours after a rebuild. Reported by Zombaxx.


- **A door is not walled up by a window on the same corner square**
  (`knoxbuild/buildtiles.py`). Where a door and a window shared a corner
  square, the window's wall overwrote the door's, leaving a solid wall across
  the doorway. Both openings keep their own wall now. Reported by Zombaxx.


- **A lamp, tree or bush no longer wipes out a fence or wall**
  (`knoxbuild/buildtiles.py`). A later lot's outdoor lamp or plant on the
  same square replaced the fence or wall of an earlier one and left a gap.
  The fence or wall stays and the prop goes. Doors are not touched. Reported
  by Zombaxx.


- **Squares of a floor can be left open** (`knoxbuild/buildtiles.py`,
  `knoxbuild/buildroofs.py`). A `.tbx` floor may hold `<object type="hole"
  x= y=/>`: that square gets no floor and no ceiling from the room below, for
  a ladder opening or the open side of a loft. Nothing changes for a file
  without one. Reported by Zombaxx.


- **Lower storeys and narrow wings get pitched roofs** (`knoxbuild/tbx.py`).
  A one-storey garage or wing beside a taller house, and any wing two or three
  squares across, had a flat roof. They take a pitched roof in the house's
  style now. `PITCH_LOWER_ROOFS = False` in `tbx.py` brings the flat roofs
  back. Reported by Zombaxx.

## 1.7.6.2

- **The front door is on the street** (`knoxbuild/layout.py`). The room a
  visitor should arrive in was chosen first, and the street only picked
  which of that room's walls got the door - so a house whose hall does not
  reach the street side, which is most of them, had its door round the back:
  5 houses in 100 opened onto the street they stand on. The street is asked
  first now, of every room anybody would walk in through, and the room's own
  order decides between the ones that face it. Counted again over the same
  buildings and all four street directions: 100 in 100, houses, flats, shops,
  schools and civic buildings alike. Reported by Zombaxx.


- **A house's upstairs windows stand above its downstairs ones**
  (`knoxbuild/layout.py`). A block of flats repeats its floor plan, so its
  windows always lined up; a house is laid out room by room on every storey,
  the rooms upstairs are not the rooms downstairs, and each floor put its
  windows where its own rooms wanted them. Counted over generated houses, 27
  of every 100 upstairs windows stood above a window - which is what gives a
  generated street away, since a real facade is built in columns. An upper
  floor now takes the columns the floor below glazed wherever its own wall
  can carry one, and fills the rest by the spacing as before: 73 of 100.
  Reported by Zombaxx.


- **A fence you mapped or drew is not paved over by one of ours**
  (`knoxbuild/fences.py`). The fences put round back yards were built last,
  and the last fence to claim a tile edge kept it, so an OpenStreetMap fence
  or a hedge drawn in the editor was quietly replaced by a made-up garden
  fence. A yard fence that crosses one somebody put there is not built at
  all now, and where the two share an edge the real one keeps it. Reported
  by Zombaxx.


- **The grid is on the sheet before anything is drawn on it**
  (`knoxbuild/designer.py`). The hand-built building editor drew its grid
  only under a room that was already there, which is the moment it stops
  being useful: what it is for is judging how big to make the room you are
  about to draw. The whole sheet carries it now, every fifth line darker so
  tiles can be counted, and it stays visible round what is drawn. Asked for
  in #suggestions by Zombaxx.

## 1.7.6.1

- **Half walls and missing walls inside buildings** (`knoxbuild/catalog.py`).
  Two of the game's own interior wall styles, `walls_commercial_02` at 16 and
  32, are see-through partitions (`WallWTrans`/`WallNTrans`, no corner and no
  door piece), not walls. Used as one they came out as half walls and as walls
  that were not there. They are not offered any more; 263 of 1,410 buildings
  in a test map of central Amsterdam used them. Found and fixed by Zombaxx.

- **A gap in the wall where two buildings meet at a corner** (`knoxbuild/buildtiles.py`).
  Where one building's east wall and the next one's south wall land on the same
  square, the two were written to a single "walls" slot and only the last one
  stayed, so the square was left with one wall and a hole you could walk through
  diagonally. A west wall and a north wall are different walls and both stay now;
  a corner piece or an end post still replaces what was there, as WorldEd's own
  output does. In a map of Telegraph Hill, San Francisco, 417 wall tiles come back,
  and in one of central Amsterdam, 1,358.

- **The lift could wall off part of a floor** (`knoxbuild/layout.py`). A lift
  shaft is a sealed box, so what it stands across is a wall. In a tall
  building with a narrow arm - an L or a T whose neck is a few tiles wide -
  the shaft landed in the neck, and every room up the arm had nothing beside
  it but the shaft: no door anywhere, and loot nobody could reach. One
  building in a few thousand, found by stress-testing the floor-plan
  generator over 2,500 of them. The arm is taken out of that storey now,
  which is what it is from the outside: roof.

## 1.7.6

- **A town with a works in it would not build** (`knoxbuild/areas.py`,
  `knoxbuild/zones.py`). An industrial estate drawn as one way round two
  yards, or a relation whose outline the download cut, mends into several
  polygons rather than one - and one of those has no single outline to ask
  for. Reading the ground under a works threw `'MultiPolygon' object has no
  attribute 'exterior'` and the build stopped before a building was placed,
  so a map that generated fine could not be built at all (issue #32).

  Each part of such an outline now goes in as a shape of its own: the ground
  under both halves reads as yard, both get fenced where the land use says
  so, and a zone drawn over itself paints into the settings grid instead of
  stopping the build. What decides which of two overlapping areas answers for
  a point is still the whole of each, not the piece - half an estate is
  smaller than the school inside it and would otherwise have answered for its
  ground.

- **A map file is written whole, or the one from before is left alone**
  (`knoxfiles.py`, new; `generator/renderer.py`, `knoxbuild/placement.py`,
  `knoxbuild/zones.py`, `app.py`). The ground, the buildings, the land use,
  the fences, the settings and where the map stands in the world were each
  written straight to their own name. Stop a generate, close the window or
  lose the machine while one is going down - the ground alone is hundreds of
  megabytes - and what stayed was half a file. Each is now written beside
  itself and moved into place, which is one step: what is on disk is either
  the file from before or the new one.

- **And a damaged one says which it is and what to do** (`knoxbuild/build.py`,
  `knoxbuild/fences.py`, `knoxbuild/structures.py`,
  `knoxbuild/population.py`). Half a file used to be either a Python error out
  of the middle of the build - `Expecting ',' delimiter: line 1 column
  32790` - or nothing at all: the fences, the gates, the zones and even the
  sheet a map was drawn on were skipped in silence, and the map came out
  without them. Now the build stops and names the file, what it holds and
  that generating the map again writes it afresh.

- **Drawing a lift shaft ended the building** (`knoxbuild/layout.py`,
  `knoxbuild/designer.py`). The hand-built building editor offers every room
  the game has, and one of them - the lift shaft - has nothing that stands in
  it: it is machinery the builder fits beside the stairs, not a room. Drawing
  one and saving ended in `integer modulo by zero`, asking for a piece of
  furniture out of a list of none. It is off the list now, a room with
  nothing to put in it is furnished with nothing rather than throwing, and a
  building drawn with one before this still builds.

- **What the window posts is read as untrusted, and says so** (`generator/edits.py`,
  `generator/sketch.py`, `knoxbuild/designer.py`, `knoxbuild/zones.py`,
  `knoxbuild/placement.py`, `app.py`). Five of these read JSON the page sent
  or a file beside the map, each with a cleaner whose whole job is to leave
  out what it cannot use - and each threw instead when the *shape* was wrong
  rather than the contents: a number where a list was expected came back as a
  500 and `'int' object is not iterable`. Rubbish is now left out and the
  answer is a refusal with something to read. Two it got wrong rather than
  loudly: `"12"` as the list of features to remove took features 1 and 2 off
  the map, and a sheet whose size arrived as `NaN` - which `float()` accepts -
  came apart four steps later in the renderer.

- **The drawing board's joins land where the streets really are**
  (`knoxbuild/joins.py`, `static/js/app.js`, `app.py`). Three things about
  joining a sheet to a map you have built:

  **The streets were marked against the wrong edge.** The two maps line up
  along their northern edge, but a street's distance down the border was
  measured from the neighbour's height rather than the sheet's. Any sheet of
  a different height - which Fit to cells makes - had every street marked out
  by the difference, so a road drawn to one did not meet it.

  **A map made before 1.5.1 has no picture of its roads**, and the board said
  "no street on that side" as though it had looked. It now says the map
  cannot be asked, and that generating it again puts its streets on the edge.

  **A sheet that is not whole cells** is built with empty ground round it and
  the drawing centred in that, so its streets stop short of the border. The
  join panel says so while there is still time to press Fit to cells.

- **A map the PC can never hold is refused** (`app.py`). A map that needs more
  memory than the PC has installed is turned away with the size it needs, not
  started and left to fill the disk with swap. One that only does not fit in
  what is free right now is still allowed, with the warning as before.
- **Overpass gets a fourth pass** (`generator/osm.py`). Tiles that were turned
  away are asked for once more after a further wait (45, 90, then 180 s).
- **Quieter log** (`app.py`, `knoxpresence.py`). A page error report with no
  message and no stack is not written down, and the Discord "no art assets"
  warning is logged once a run instead of every hour.

- **Inside: the window's code and the renderer are in pieces now** (`web/`,
  `generator/rendering/`, both new). `app.py` was 2,796 lines of routes and
  `renderer.py` 2,430 lines of drawing passes; the routes are blueprints in
  `web/` and the passes are modules in `generator/rendering/`, with both old
  files keeping their names and re-exporting everything that moved. Nothing a
  map is made of changed: the same 65 routes, and the three regression towns
  compile byte for byte as before.

## 1.7.4

- **The drawing board joins the map next door** (`knoxbuild/joins.py`, new;
  `app.py`, `static/js/app.js`, `templates/index.html`,
  `static/css/app.css`). A sheet had no world under it, which is the point of
  it and also meant a street drawn on one stopped dead at the edge and a town
  drawn to carry on from another never lined up with it.

  Pick a map you have already built and say which side of it this sheet is
  on. That map is drawn beside the sheet at its real size, and the streets
  that reach the border they share are marked on the sheet's own edge - read
  off the road picture the renderer drew, so they are where they really are.
  Draw a road to one and it snaps onto it. When the map is built it is put
  beside its neighbour in the world rather than wherever there was room, so
  the two streets meet in the game.

  **The sheet says what it is in cells.** The game stores a map in cells of
  300 tiles and nothing finer, so a sheet that is not whole cells is built
  with empty ground round it - the drawing centred in what the cells leave -
  and its streets stop short of the edge. The sheet now says how many cells
  it is, says when it will be padded, and has a button that rounds it to
  whole ones. Nothing about a hand-drawn map lines up with anything until
  this is right.

  **And the things it was missing.** Move and reshape: drag the corners of
  what is drawn instead of drawing it again. Duplicate, for a row of houses.
  What a thing measures - how long a road is, how big a field is - beside its
  name when it is picked. Delete removes what is picked and Escape stops
  drawing. New points snap to the corners of what is already there, so two
  streets that should meet do.

- **Four more from #bug-reports** (`generator/osm.py`, `knoxbuild/worldmap.py`,
  `knoxbuild/build.py`, `knoxbuild/layout.py`, `knoxbuild/designer.py`,
  `knoxbuild/buildtiles.py`, `knoxbuild/catalog.py`, `tools/make_catalog.py`,
  `tools/selftest.py`).

  **A map built again kept its buildings and lost its roads.** The download
  kept beside a map is stamped with the filter list it was fetched with, and
  asking for gate nodes in 1.7.3 moved that list on. Fetching is right to turn
  an older file away - the new filters are there to bring back things the old
  ones never asked for - but the steps that only read it are not: the paper
  map, the spawn selector's map and the shops and surgeries mapped as points
  all come out of that one file. So a map drawn before the change and built
  after it had buildings on its map and not one road, river or wood. Those
  steps now take whatever download is there, and the build says so when there
  is none rather than quietly writing a map with nothing on it.

  **Windows a house can open.** Project Zomboid marks most of each window
  sheet as never opening - in the wooden one only two of its sixteen shapes
  open - and five of the fourteen house styles were built with those, as were
  the school, the surgery and the town hall. About a third of a town's houses
  had windows that could only be smashed and never shut again. Every one of
  them is now a window that opens; the shop fronts and the factory glazing
  keep theirs, which are fixed panes in the game too. The selftest checks the
  list against the player's own copy of the game.

  **A room drawn by hand is a room.** The layout folds anything thin or
  ragged into the room beside it, because a plan cut out of a slanted
  footprint is full of wedges that are not rooms. A drawing has no wedges,
  only what somebody drew: draw a room across part of another and the rest of
  the first was given away to the second under a name nobody picked, and a
  hallway ten tiles by two was swallowed by the living room next to it - then
  furnished as a living room, which is how a sofa and a bookshelf came to be
  standing in a hallway with the rest of the house behind them. Over a
  drawing, only a crumb of three tiles or less is still folded away.

## 1.7.3

- **Put your map where you want it on the world map** (`knoxbuild/placement.py`,
  new; `knoxbuild/world.py`, `app.py`, `static/js/app.js`,
  `templates/index.html`, `static/css/app.css`). Project Zomboid holds one
  grid for every map installed, with Knox County in the corner of it. A
  generated map was dropped east of the vanilla map and east again of any
  other KnoxMap map already installed, which keeps maps off each other and
  left nobody any say in it: whether your town is north of Louisville or two
  counties west, whether two of your own maps sit side by side as one sprawl
  or at opposite ends of the world.

  The Install step now draws that world - Knox County, every map already
  installed, and yours - and you click where yours goes. A place that would
  sit on top of the vanilla map or another of your maps is called out before
  anything is written, because that is the one mistake the game cannot
  survive: it reads one map's cells with another's data and falls over on the
  way in.

  Moving a map that is already built rewrites only what carries the world
  origin - the project file, the paper map's cell numbers, the street lines
  and the labels - and leaves the buildings, the ground and the zombies
  alone, which are all drawn relative to the map's own corner. Those rewrites
  are byte-exact: moving a map away and back gives the file that was there,
  to the byte. The compiled cells are named for where they land, so a map
  that moves has to be compiled again; the window says so, and Install
  refuses until it is, rather than shipping cells named for one place and a
  paper map pointing at another.

  "Place it for me" hands the choice back and puts the map where it would
  have been packed in.

  The world is drawn as it really is, not as boxes. Knox County is the game's
  own picture of it - the river, the farms, Louisville in the corner - read
  out of the tile pyramid the game ships beside the map (`pyramid.zip`, whose
  `bounds` say which world tiles it covers, so it lands exactly where the map
  really is) and assembled into the app's cache the first time it is asked
  for. Your own map is the preview it came out as, in its place beside it, and
  a map with no picture of its own is drawn cell by cell from its compiled
  files - 4,065 of them for Knox County, with bites out of the shape rather
  than a rectangle.

  Nothing of the game is copied anywhere: the picture is read from the
  player's own install, kept in their own cache, and shown in their own
  window.

- **Draw a road from one map to the next** (`static/js/app.js`,
  `templates/index.html`). Two maps in one world have empty grid between them:
  no ground, no road, nothing to drive along. Draw a line across the gap and
  it becomes a map of its own - a strip of ground with that road down it,
  pinned to the cells it crosses - built, compiled and installed by the same
  steps as any other map, and the game joins the three of them into one world.

  The strip is trimmed back out of every map it crosses before it is built,
  because two maps may not share a cell: whichever the game reads second wins
  and the other's ground is simply not there. The road itself is cut to the
  strip rather than squashed onto its edge, so it meets the edge where it was
  drawn to - which is what lets it line up with the road on the other side.
  Between two KnoxMap maps, both placed on the same grid, it meets them
  exactly; against the vanilla map, whose cells are 256 tiles against this
  grid's 300, it stops a little short.

- **A zone says which it is when the pointer is on it** (`static/js/app.js`,
  `static/css/app.css`). Every zone is drawn in the same purple, which left
  four of them on one town impossible to tell apart. The one under the pointer
  now lights up and names itself, with what it sets differently underneath;
  the label follows the pointer, so where zones overlap it names the one it is
  really over. Hovering a zone in the list lights it up on the map the same
  way, which is how you find where a zone in the list actually is.

- **A search box on every long list** (`static/js/app.js`,
  `templates/index.html`, `static/css/app.css`). The zones a map carries, the
  settings of the one picked, the twenty-six settings on the page, the
  sixty-three things there are to draw, the hundred and thirteen rooms a
  building can be made of and the hand-built buildings themselves: each
  narrows to what matches as it is typed. A line is found by what it says, by
  the OpenStreetMap tags in its tooltip - "amenity=fuel" finds the petrol
  station - and, for a zone setting, by the name the generator knows it by.

  Nothing is removed, only hidden, so emptying the box puts the list back as
  it was, and a heading with nothing left under it goes with its things. The
  box only appears once a list is long enough to be worth searching, so a map
  with two zones looks exactly as it did.

- **Eight things reported in #bug-reports** (`knoxbuild/build.py`,
  `knoxbuild/areas.py`, `knoxbuild/fences.py`, `knoxbuild/designer.py`,
  `knoxbuild/layout.py`, `generator/octilinear.py`, `generator/osm.py`,
  `generator/renderer.py`, `static/js/app.js`, `templates/index.html`).

  **An industrial estate is ground a building can stand on.** The renderer
  paints a works' yard in the game's beige gravel, which is the colour it
  paints a track bed; the placer read that colour as road and refused every
  footprint inside the estate, so a town's industrial end came out as empty
  gravel in the exact shape of the landuse polygon. Where the land use is
  what made the ground look like that, and no road runs over it, it is free
  ground again. Car parks are left as they were.

  **A fence is as tall as OSM says it is.** The height tag was never read, so
  two-metre metal bars came out as the waist-high railing. Each fence now
  picks the short or the tall version of itself from its height, including
  the full-height black bars the game has and this never used.

  **A gate is a gate and a footpath is a way through.** Gate nodes are
  downloaded now, and a fence opens where one sits on it - with the game's
  gate hung there where that fence has one, a hole where it has not - and
  where a footpath or a track crosses it. Before, the fence was built from
  the line alone and walled off the way in.

  **Straightening roads knows when to stop.** The fit had no limit on how far
  it could drag the town: a main road at a slight angle straightened by
  moving its far end a couple of blocks, which cut the road beyond it off and
  pushed streets across the one they used to run beside, and at the coast it
  put blocks in the water. Nothing is moved more than 24 tiles from where the
  survey put it; a run that has to move further stays as it was drawn.
  Roundabouts are left exactly alone - fitted to the eight directions they
  came out as crossed triangles - with their junctions pinned so every road
  still meets them.

  **A door on the shore faces the land.** A building with no street near it
  put its door on the south wall, which for a hut on a pier is the lake.

  **The stairs in a hand-drawn building go at the edge of a room.** The
  generator puts its stair shaft in the middle of the floor, which over a
  drawing meant the middle of a drawn room: a 6x6 room on two storeys came
  back as two rooms and a smaller one came back as the staircase and nothing
  else. The shaft now takes the least it can out of what was drawn, and a
  drawing with no room for stairs is built as one storey instead of losing
  the room.

  **Rooms already drawn can be adjusted.** A new tool in the building editor:
  drag a room's edge to move that wall, its middle to move the room. Redrawing
  a rectangle over one was the only way before, and the redraw ate whatever
  it crossed.

  **No two rooms are offered under the same name.** The editor's list had
  "Living Room" twice, and four other pairs.

- **Five things people asked for** (`app.py`, `knoxbuild/settings.py`,
  `knoxbuild/build.py`, `generator/renderer.py`, `generator/places.py`,
  `static/js/app.js`, `templates/index.html`, `static/css/app.css`), from the
  suggestions channel.

  **Scales between the whole metres.** 1 m a tile is a town at its real size
  and 2 m is everything in it half that, with nothing in between; the scale is
  kept to quarter metres now, so 1.25, 1.5 and 1.75 are there to tune a map
  with. Everything downstream already measured in metres per tile.

  **An area typed instead of drawn.** The four corner boxes were a readout of
  whatever was on the map. Type four degrees - a county line, coordinates out
  of another tool - and press Enter or Use these corners, and the area is
  drawn between them. A box the wrong way round is said plainly rather than
  quietly swapped.

  **Height mix.** How tall the buildings OpenStreetMap says nothing about come
  out: as the place is (what it has always done - the kind of building and its
  footprint decide), mostly low, mostly middling, mostly tall, or every height
  equally. A building whose floors a mapper counted keeps them whatever this
  says, which is the point: it fills in blanks rather than overruling the
  survey. Measured over 3,000 buildings of each kind, "low" turns a town of
  76% single-storey houses into 93%, and "tall" into 58%; "middling" gathers
  69% of a pool on its centre where the generator's own guess leaves 50%.

  **A dial for the woods.** Woodland scaled the mapped woods, the trees in
  gardens and the scrub over open ground together. Forests now scales the
  woods the mapper drew on top of it, so a thickly wooded map round a thinly
  planted town is one setting apart. At 0 the mapped woods go and the lone
  trees stay; at 2 the thinned edges of a wood fill in.

  **A picture to trace on the drawing board.** The board has no world map
  under it, which is the point of it and also means there is nothing to go by.
  Lay a screenshot, a town plan or a sketch over the sheet, fade it, and draw
  on top. It stays in the window: nothing is uploaded, and what gets built is
  what was drawn over it.

  Also: no one kind of place can take a list of landmarks any more. A town of
  forty churches spent a quarter of its list on them and pushed out the one
  theatre and the one graveyard; each kind now takes at most a share before
  anything gets seconds, and the list holds 600 rather than 300. Of 100 slots
  in a town of 400 churches, every other kind of place is now in the list.

## 1.7.2

- **The Rust compiler is checked at 51 x 48 cells** (`tools/large_compile_check.py`).
  A real 861-building map was tiled out to 2,448 cells (about 13,000 x 12,000
  tiles) and compiled with 4 threads: 43 s, and the compiler itself peaked at
  95 MiB. `knoxlots verify` rebuilt all 2,448 lotheaders, lotpacks and chunkdata
  files identically, and every repeated cell came out byte-identical to its
  original. Not yet checked: loading that map in game, and a single real
  OpenStreetMap area of this size (the content is repeated, so building density
  across cells is that of the source map).

- **Three compiled regression maps** (`tools/regression_maps.py`,
  `tests/fixtures/regression_maps/hashes.json`). Fixed-seed dense-city,
  village and coastal layouts are rendered, furnished and compiled by the Rust
  backend entirely offline. A repeat run checks SHA-256 hashes of every lot
  file and reports the specific files that changed; accepting a deliberate
  change requires `--record`. The runner uses a temporary folder and a fixed
  origin, so installed maps cannot affect it.

- **Map areas and settings can be shared** (`app.py`, `static/js/app.js`,
  `templates/index.html`). The Saved areas panel exports a versioned
  `.knoxmap.json` file or copies a `?preset=` link with the exact bounds,
  outline, scale, seed and building settings. Import file and Open link put
  them back into the map without generating or changing existing user maps.
  The receiver can paste a localhost link even when their app uses a different
  port. Exports in the desktop window are written to `preset_exports/` and
  shown in Explorer; browser downloads work normally. The previous `?q=`
  place-search links still work.

## 1.7.1

- **The on/off settings are switches** (`static/js/app.js`, `static/css/app.css`,
  `lang/`). Six settings are only ever on or off - true map generation, the
  guaranteed rifle, straightened streets, Knox County roads, vanilla tiles
  only, filling gaps from Overture - and each was a slider two positions wide
  whose reading was "1" or "0". Each is a switch now, in the heading where the
  number used to be, and their hints say what on and off do rather than what 1
  and 0 do. A zone's two on/off settings become As the map is / On / Off, so
  nobody types a 1 into a box to turn something on in one district.

## 1.7

- **Build a building yourself, and have the map use it** (`knoxbuild/designer.py`,
  new; `knoxbuild/presets.py`, `knoxbuild/build.py`, `app.py`,
  `static/js/app.js`, `templates/index.html`, `static/css/app.css`). A preset
  had to come from BuildingEd or out of a map that happened to come out well,
  and it was only used where a zone was drawn round it. Now there is an editor
  for one, and a switch per kind of building: turn "police station" on and
  every police station on the map is the one that was built by hand.

  The editor is its own screen. Set the size, say what the building is, and
  draw its rooms on the plan - 113 of them, the ones that kind of building is
  made of offered first, so a police station starts with its cells, its gun
  store and its lockers rather than with a list of every room in the game.
  Drawing over a room takes that much of it away and the eraser cuts the
  footprint, so an L-shaped building is drawn by drawing it. "Lay it out for
  me" fills the sheet with the building the generator would have made, to
  change rather than start from nothing.

  Everything that is not the room plan is done by the code that builds the
  rest of the map: the walls in the style chosen, the doorways, a way in off
  the street, the windows in bays down the facade, the staircase, the roof and
  the furniture each room carries. The plan on screen is drawn from the
  finished building rather than from the rectangles, so what is shown is what
  the `.tbx` holds, and beside it is what it is built of - the wall tiles by
  name, each room's floor and its fittings.

  Saved, it is an ordinary `.tbx` with the drawing kept beside it, so it can
  be opened and changed again. Switch its kind on and every building of that
  kind takes it where it fits: proved on a row of identical plots, three
  police stations came out byte for byte the file that was saved, the houses
  between them were untouched, and two police stations too small for it to
  stand on were laid out as before - a town with holes in it where no preset
  fitted would be worse.

  A preset built for a kind is preferred over one built for no kind in
  particular, so a hand-built shed is never stamped as the town's police
  station while a police station fits.

  Also fixed: the storeys shown for a preset were one too few (the generator
  writes a `<floor>` per storey and one more for the roof, not two), and
  asking for the wall styles of a kind that borrows another's - a police or
  fire station, a castle, a stadium - raised instead of answering.

- **Buildings built by hand, used again** (`knoxbuild/presets.py`, new;
  `knoxbuild/zones.py`, `knoxbuild/build.py`, `app.py`, `static/js/app.js`).
  The generator lays every building out from scratch, which is what makes a
  map of ten thousand of them possible and is also its limit: it will never
  produce the house somebody drew themselves, or the terrace they have been
  perfecting in BuildingEd for a month. A preset is that building, saved
  whole and stamped onto a plot instead of a generated one.

  A preset is a `.tbx` - the same file the generator writes and BuildingEd
  reads - and it is used exactly as it was saved. Nothing is converted, nothing
  is re-rendered and nothing is stretched, which is the whole point of
  hand-building one: a row of plots inside a preset zone came out byte for
  byte the file that went in, and the plots outside it came out generated as
  before.

  A zone names the presets it draws from. A plot takes the biggest that fits
  inside it - so a plot meant for a cottage does not get a shed on it - chosen
  from the plot's own seed, so a rebuild puts the same house back on the same
  spot and a street of identical plots is not a street of one house. A plot
  nothing fits is laid out by the generator as usual, because a town with
  holes in it where no preset fitted is worse than one with generated houses
  among the built ones.

  Drop a `.tbx` into `presets/buildings` beside KnoxMap and it is offered;
  `/api/presets/buildings` also keeps one from a map that came out well.

- **Zones with settings of their own** (`knoxbuild/zones.py`, new;
  `knoxbuild/build.py`, `knoxbuild/population.py`, `app.py`,
  `static/js/app.js`, `templates/index.html`). One set of settings made one
  kind of town. A real one is not one kind: the centre is taller and denser
  than the edge, the estate on the hill is all the same brick, the quarantined
  block has ten times the zombies. Draw a part of the map, write a few
  settings on it, and anything inside it is built to those; anything outside
  every zone is built to the map's own, exactly as before.

  Fifteen settings may differ from one part of a town to another - how tall,
  how often flats, how big the rooms, whose tiles, how many zombies each
  resident becomes, how many one chunk may hold, how thick the trees, how
  much parking - and a zone may also pin the walls its buildings are built
  in. What a zone may **not** set is what decides the whole map: the seed,
  the scale, the rotation, whether the roads are straightened. Those are the
  map, not a district of it.

  Zones nest, smallest first, the way the land-use areas already do: a street
  of shops inside a town centre is read from the inside out. Two zones over
  one row of flats, measured: the town centre came out up to nine storeys and
  every wall brick, the quiet edge two storeys and every wall timber, and the
  ground between them untouched. Zombies went from a peak of 10 a chunk to
  60 under a zone that asked for it.

  The spawn map is drawn a chunk at a time over the whole map, so the zones
  are painted into that grid once rather than asked about chunk by chunk - a
  20,000-tile map is four million point-in-polygon tests otherwise. A map
  with no zones gets the same settings object it always did, so it costs
  nothing at all.

- **Twenty-nine more things to draw** (`generator/sketch.py`,
  `knoxbuild/build.py`). The palette had the shape of a town - roads, water,
  woods, houses - and not much of what is in one. It has 63 tools now, and
  every one of them was picked by what the generator already does with it
  rather than by what the tag is called: a police station, a fire station, a
  library, a town hall, a bank, a hotel, a cafe, a pub, a garage, a
  supermarket, a shopping centre, barracks, a stadium, a castle, a barn.
  Each is furnished as its own kind inside, so a drawn police station has a
  police station's rooms and a drawn hotel has hotel rooms - 592 of them in
  the one I built to check.

  Also a pedestrian street, a canal (8 m across, where a river is 12 and a
  stream 2), a swimming pool, a square, a marsh, an orchard, a sports ground,
  a pier, and the five kinds of land that decide what the generator makes of
  untagged buildings standing on them - housing estate, shopping district,
  industrial estate, army base, school grounds.

  **A petrol station brings its forecourt.** It is a point rather than an
  outline, because that is where the pumps are laid out from, and drawn
  points were reaching nothing at all: the build step reads its points out of
  the download, which nothing drawn by hand is ever in, so a station somebody
  placed themselves reported "0 pumps at 0 stations, 0 canopies and 0
  points". It reads the drawing too now - the sheet where there is one, or
  what was drawn over the map - and one station gets its two pumps.

  The tools are under eight headings rather than one run of sixty-three, and
  the palette is served in heading order: it had grown by new tools being
  dropped in beside their like, so "Public buildings" came out as two
  headings with a row of shops between them.

- **The window is tidier** (`templates/index.html`, `static/css/app.css`,
  `static/js/app.js`, `generator/sketch.py`). Drawing and editing had arrived
  as two unnumbered panels dropped into the middle of a numbered flow, which
  read as neither steps nor not-steps; they are one step now, "3. Draw and
  edit", with the drawing board above them as the mode it is rather than an
  afterthought inside the drawing panel. The flow is 1, 2, 3, Generate again.

  **Generate map no longer goes below the fold.** The sidebar scrolls, and
  with a third step in it the button the whole program leads to needed a
  scroll to find on an ordinary window. It is pinned to the bottom of the
  sidebar and is reachable wherever the panel above it has been scrolled to.

  **The palette is under headings** - roads and rails, water, ground,
  buildings, edges and odds - rather than thirty-four tools in one run that
  has to be read to the end to find a hedge. The headings are served with the
  palette so the window and the generator cannot disagree about them, both
  palettes are built by the same code, and a test fails if a tool is left out
  of a heading or a heading names a tool that has gone.

- **The editor has a screen of its own: a blank sheet, in metres**
  (`generator/sketch.py`, `app.py`, `static/js/app.js`,
  `templates/index.html`, `static/css/app.css`). Drawing was a layer over the
  world map, which is right for adding a street to a real town and wrong for
  inventing one: there is no reason to pick a spot on Earth first, and the
  streets of a made-up place have nothing to line up with. The drawing board
  is its own full screen - the tools down one side, a sheet with a hundred
  metre grid, no world under it - and what is drawn on it is measured in
  metres from the bottom-left corner, which is how somebody laying out a town
  thinks. Set the sheet to 900 by 900 and build it, and the map is 900 by 900
  tiles. Drawing on the world map is untouched, and so is editing what a
  generated map was built from.

  A sheet is pinned to a corner of the world and converted once, where it can
  be tested, because everything downstream works in latitude and longitude.
  The conversion is measured the way the renderer measures it rather than
  worked out from degrees-per-metre, and deliberately lands a fraction under
  the size asked for: a map is rounded up to whole 300-tile cells, so a 900 m
  sheet measured as 900.04 m is four cells across instead of three - a third
  more map, from four centimetres. A sheet is also not turned to find its
  street grid, having been drawn on one already; that alone had it coming out
  1200 tiles instead of 900.

## 1.6.2 editor

- **Edit the map KnoxMap made** (`generator/edits.py`, new; `app.py`,
  `static/js/app.js`, `templates/index.html`). A generated map is a reading of
  OpenStreetMap, and a reading is sometimes wrong: a shed the survey calls a
  house, a road running through where a square should be, a building that is
  simply not wanted. Until now the only answer was to accept it. Open a map,
  load what it was built from, and its roads, buildings, water and woods come
  back as shapes: click one to remove it or say what it really is, drag its
  corners to move it, then generate the map again and the change is in.

  The download is left exactly as it came. What is changed about it is kept
  beside the map as a short list of changes keyed by each feature's own OSM id
  - removed, moved, retagged - so a town of a hundred thousand features costs
  a few lines where a copy would be megabytes, a re-download does not throw
  the editing away, and any change can be taken back by dropping its line.
  Only what is being looked at is sent, biggest first and capped, because a
  page handed a city's features stops responding and nobody edits a hundred
  thousand things by hand.

  Tags a page may set are a fixed list, since they reach `classify` and the
  renderer. An area whose ring is dragged open is closed again before it is
  used, or a house would be painted as a stripe. And the one place that works
  out which file a map's download lives in is now shared by the editor and the
  generator, so the two cannot look in different ones.

- **Draw your own map** (`generator/sketch.py`, new; `app.py`,
  `static/js/app.js`, `templates/index.html`). A town that is not on
  OpenStreetMap could not be built at all: one never surveyed, one behind a
  licence, or one that only exists in somebody's head. There is a palette in
  the window now - 34 things, from a motorway to a hedge to a single tree -
  and whatever is drawn on the map goes in with whatever was downloaded.
  Tick "Only what I draw" and Overpass is not asked at all.

  Nothing downstream knows the difference, which is the point of doing it this
  way. A drawn shape becomes an ordinary `OSMFeature` carrying real
  OpenStreetMap tags, so `classify` sorts it, the renderer paints it, the
  building generator furnishes it and the compiler writes it, with no second
  path through any of them. Draw a street and it gets a street's width, its
  pavement, its kerbs, its lamps and its parked cars, because by the time
  anything looks at it, it is one. Draw a school and the rooms inside are a
  school's. A hand-drawn town of 14 shapes came out as 900x900 tiles with
  2,393 tiles of tarmac, 4,110 of pavement it was never told to add, a lake,
  woods, 8 buildings furnished by kind and 720 residents estimated to haunt
  them.

  The palette's tags live on the server and the page builds itself from them,
  so the two cannot drift; a test checks every entry against `classify`
  rather than against the comment beside it, because a tag that classifies as
  nothing draws a shape on the page that is silently missing from the
  finished map. The drawing is kept beside the map as GeoJSON, so opening one
  brings it back to be added to, and regenerating does not lose it.

## 1.6 rust

- **No red question marks from Erika's paintings and posters** (`knoxbuild/catalog.py`,
  `tools/make_catalog.py`). Eight tiles of Erika's Tiles 1.0.7 are blank - paintings
  74 to 79 and posters 22 and 23 of their sheets are empty and not in the mod's pack - and
  the catalogue had four wall-art pieces made of them, so the game logged
  "CellLoader> missing tile ..." and drew red question marks on the wall. Those four
  pieces are left out (and by `make_catalog.py` when it is run again).

- **A building is no longer built on the road** (`knoxbuild/footprint.py`,
  `build.py`). Since 1.6 a building that fronted a pavement stood "on the least
  road it can" when there was no clear spot, and on a real 5100 x 2700 map 63 of
  957 buildings had room squares on a road and 25 were mostly on it - houses
  and apartments in the middle of an intersection. A building may now stand on at
  most 10% road. It is moved out of the road as far as twelve tiles to get
  there, whatever road squares are left are cut away, and one that cannot be got
  under that share is left out ("on the road" in the build summary: 21 of the
  same 957, none left on a road). Pavement is still something a building may
  front.

- **A wall is no longer lost under a neighbour's roof** (`knoxbuild/world.py`,
  `build.py`). Where a taller building stood beside a lower one, the lower one's
  ceiling and roof tiles landed on the squares its upper-floor wall stands on, and WorldEd
  lays lots down in the order the project lists them, with a tile of that kind taking the
  whole square: the wall vanished, leaving a gap in the side of the taller building. On a
  real map 89 wall edges were missing this way (80 under a roof). Lots are now listed
  lowest building first, so the taller building is laid last and its wall is added to what
  is there; none were missing on the same map afterwards.

- **No tree, bush or fence stands in a doorway** (`knoxbuild/yards.py`,
  `fences.py`, `build.py`). The ground and the fences are drawn from OpenStreetMap
  before anyone knows where a door is, so on a real map 19 of 19,796 doors had a
  fence or a tree on the square in front of them and 53 had a bush. The two squares
  in front of every ground-floor outside door are now cleared of vegetation, and a
  fence edge that touches them is left out, which makes a gap in the fence where the
  door is. None were blocked afterwards on the same map.

- **A map compiler of our own: no size limit, minutes become seconds**
  (`rust/knoxlots`, `knoxbuild/terrain.py`, `blends.py`, `buildtiles.py`,
  `buildroofs.py`, `buildheader.py`, `tools/map_source.py`, `tools/compile_map.py`).
  Compiling no longer needs WorldEd. KnoxMap now makes the tile stack of every square
  itself - ground and edge blends from `Rules.txt` / `Blends.txt`, then the buildings
  from their `.tbx` files (floors, walls, doors, windows, curtains, furniture, stairs,
  ceilings, roofs, porch lights and signs), then the room and building tables of the
  header - and a small Rust program, `knoxlots`, writes the `.lotheader`, `.lotpack` and
  `chunkdata` files. On a 1,500 m town of 1,177 buildings it took 60 s against WorldEd's
  271 s, and 2,020,709 of 2,020,734 squares are identical to WorldEd's (the rest are a few
  window, door and wall details and the order of tiles within a square). A map built this
  way was played in Build 42. The bitmap size limit does not apply.

  It is used whenever `knoxlots` is found - next to `KnoxMap.exe` in a release, or in
  `rust/knoxlots/target/release` after `cargo build --release`, or named by `KNOXLOTS` -
  and WorldEd is used otherwise; `KNOXMAP_BACKEND=worlded` or `rust` chooses outright, and
  `python tools/compile_map.py <map> --backend rust` does it from a terminal. Releases
  carry the binary for their system (built and tested by `.github/workflows/knoxlots.yml`).
  Written without WorldEd's source: from the file formats and from running WorldEd on
  small inputs and comparing what it wrote (see `rust/knoxlots/README.md`); the work and
  its test maps are also kept at github.com/thehorseofcourse45/worlded-rusted.

- **A map too big for WorldEd is refused before it is made** (`app.py`,
  `tools/compile_map.py`). WorldEd's BMP to TMX cannot load a landscape bitmap past
  about 268 million pixels (2^28): 16200 x 16500 compiles, 16500 x 16500 fails with
  "The image file couldn't be loaded", on every batch. A 17700 x 19500 map took
  most of an hour to make and then failed all 255 batches. Generate now says so
  at once, with the smallest scale that fits; a compile that fails this way says
  why. Every other size limit is still only a warning.

- **The compile eases off when WorldEd starts failing, and says how long is
  left** (`tools/compile_map.py`). Six WorldEd processes at once on 8 cores and
  32 GB made it fail with "Error Loading Image". A failure while others are
  running now takes one slot (never below one, and not again for 90 s). The
  window shows the time left once a few batches have set the pace, and when it
  eased off. Generate buildings shows its stage as it goes.

## 1.6

- **A building that fronts a pavement is built, not thrown away**
  (`knoxbuild/footprint.py`). Standing a footprint off the road became a hard
  rule: a spot clear of every road and pavement tile within five, or the
  building was dropped. Almost nothing in a town can meet that - the road mask
  carries each road's pavement with it - so whole kinds of building stopped
  appearing: the selftest's school, shop and medical building each came out
  "0 laid out", and ten of its checks failed, the lift, the classrooms, the
  shop units, the cells, the reading rooms and the landmarks among them. A
  clear spot is still taken wherever there is one; where there is none the
  building stands on the least road it can.

- **One setting can be changed without making the map again** (`app.py`,
  `static/js/app.js`, `templates/index.html`). Turning the woodland up meant
  drawing the box a second time, naming it again and setting every other knob
  again, because nothing handed back what a map was made from - and all of it
  is saved beside the map already. Opening one now puts its own settings back
  in the panel, and moving any of them offers to put the change into that map
  over its own area, scale and name.

  Only the steps a change really needs are run. Five knobs are read while the
  ground is drawn - straighten streets, turn the map, straight roads, woodland
  and fill gaps - and those mean drawing it again; every other one is read
  while the buildings are laid out, so they go onto the ground that is already
  there. Changing the tallest building on a 900x900 map took 5 seconds instead
  of a download and a render. Even a redraw does not fetch the town twice: the
  Overpass reply is kept beside the map and reused, as long as the filters have
  not changed since.

  A setting the panel cannot show exactly is left exactly as it was - the
  sliders step in twentieths, so a style_oddity of 0.18 reads back as 0.20 -
  and only the knobs that really moved are sent. Which knob belongs to which
  step comes from the server (`RENDER_SETTINGS`), with a test holding it level
  with what the generate step actually reads.

- **Other websites can no longer post to KnoxMap** (`app.py`). A page open in the
  browser could send the server a plain POST with no body (open the logs,
  restart for an update, change the language) and it was run: the Host was
  checked, where the request came from was not. A POST or DELETE whose `Origin`
  is not this computer, or that the browser marks `cross-site`, is now refused.
  Requests with no `Origin` (curl, the tests) are unchanged.

- **Your own map data server, set in the window** (`app.py`, `generator/osm.py`,
  `docs/SELF_HOSTING_OVERPASS.md`). A "Map data server" field takes the address of an
  Overpass server of your own, saves it as `overpass_endpoints` and uses it at
  once; empty goes back to the public ones. The new doc says how to run one for
  a region. Reading a `.pbf` directly is still not supported.

- **A check before publishing to the Workshop** (`tools/workshop_check.py`).
  After Install, "Before you publish" reads the mod folder and reports a missing
  or incomplete OpenStreetMap credit (and Overture, when used), a mod id the game
  cannot use, mod.info copies that differ, no compiled cells, and a missing or
  unsuitable `preview.png`. It uploads nothing.

- **A hung WorldEd batch no longer sinks the compile** (`tools/compile_map.py`).
  A batch that never ended was waited on for two hours and then raised, which
  ended the whole run ("Compile timed out"). A batch is now stopped after 30
  minutes and counted as a failed attempt: retried, then recorded in
  `compile_failures.json` and stepped over like any other failed batch.

- **Building again is repeatable, and only lays out what changed**
  (`knoxbuild/tbx.py`, `knoxbuild/build.py`). Two builds of one map used to
  differ in every building's floors and trim: the seeds were `hash()` of a
  string, which Python randomises per process. They are now a CRC. A second
  bug of the same family: `tbx.py` compared a style's own wall by identity, which
  never held in a worker process (it gets a copy), so a build in workers chose
  differently from one in a single process. With both fixed a building's file is
  a function of its inputs, so the last build is kept in `build_cache.json` and
  a rebuild lays out only buildings whose inputs changed: 2,292 buildings, 77 s
  to 35 s, with every file byte-identical to a full build. A build that stops
  half way deletes the cache first, so it can never vouch for the wrong files.

- **Compile only what changed** (`tools/compile_state.py`,
  `tools/compile_map.py`). After a clean compile KnoxMap records a fingerprint
  of what each 300-tile cell was compiled from (ground, vegetation, spawn map,
  the cell's buildings and the .tbx files they point at). Next time cells that
  are unchanged keep their lots, and only batches that would write a missing lot
  file are started - starting WorldEd loads the tile catalogue, a minute or more
  each. Any change to the ground makes the first batch convert every map again,
  because WorldEd's BMP to TMX does not make up a partial set. Checked against a
  from-scratch compile: three edits in different parts of a 24 x 16 cell map
  ran 9 of 24 batches in 613 s against 1,249 s, and all 1,653 lot files were
  byte-identical (`tools/compile_verify_incremental.py`). "Start from scratch"
  under Compile throws everything away first.

- **A picture of what was built, before the compile** (`knoxbuild/layout_preview.py`).
  Buildings coloured by use, or the zombie spawn density, drawn from files the
  build already wrote, in about half a second.

- **Check my setup** and **Saved areas** (`app.py`, `static/js/app.js`).
  The first lists what is installed, what this PC can hold (free memory as
  square kilometres to draw and to build, free disk, compile batches at a time)
  and whether the OpenStreetMap servers answer. The second keeps an area with its
  scale and settings under a name (`presets.json`).

- **`tools/compile_repeatable.py`** compiles the same batches twice and compares
  the lots: WorldEd gives the same files from one run to the next. Lots made by an
  older compile can still differ from a fresh one in places, which is why
  `compile_verify_incremental.py` builds its own baseline.

- **Odd data no longer stops a map** (`generator/osm.py`, `generator/renderer.py`,
  `generator/structures.py`, `knoxbuild/build.py`, `knoxbuild/footprint.py`).
  Found by feeding the pipeline thousands of maps with malformed answers and odd
  tag values. A `null` point or missing field in an Overpass answer failed the
  whole tile; `building:levels`, `height`, `roof:levels`, `min_height`, `layer`,
  `population` set to `inf`, `Infinity` or `1e999` raised outside any handler,
  `width=" "` raised an `IndexError`, and `width=nan` drew a 30 m road. Each is now
  skipped or read as unset.

- **A damaged cache or settings file is no longer a failed map**
  (`generator/osm.py`, `knoxpaths.py`). A download cut short by a crash raised
  `EOFError`, which the cache loader did not catch; caches are now written whole
  through a temporary file and a bad one is a miss. `knoxmap_config.json` is
  written the same way under a lock, and a file that is not an object reads as no
  settings: written in place, a crash left a cut-short file, which read as empty,
  and the next save wrote back only its one key, losing the game's folder.

- **Big polygons cannot stall a build** (`knoxbuild/build.py`, `knoxbuild/props.py`).
  Car parks, churchyards and military bases walked their polygon's whole bounding
  box and threw away what was off the map. A military range mapped as one polygon
  is a hundred kilometres across: hours. They now walk only the part on the map.

- **Installing over a map that cannot be removed says so** (`tools/make_map_mod.py`),
  where it used to copy the new cells in beside the old ones; **an update that fails
  part way puts back the files it had replaced** (`updater.py`); and one that GitHub
  published no fingerprint for says so in the log.

- Smaller: `/api/generate` with a map name that is not text, and `/api/client-error`
  with a body that is not an object, answered 500; a generate that failed at the
  download left an empty folder in `output/`; a footprint of fewer than three points
  raised instead of being "small"; the ground shares behind the zombie map were read
  from a whole converted copy of the bitmap (8.7 s and gigabytes on a big map, now
  2 s and 33 MB, same answer); `ROOM_CAP_PER` listed `janitor` twice, and dead
  variables went from the lift-shaft and largest-rectangle code.

- **Chinese maps are built the Chinese way** (`knoxbuild/regional.py`, new;
  `knoxbuild/build.py`, `knoxbuild/settings.py`, `app.py`, `static/js/app.js`).
  A map whose own building names are written in Han script - mainland China,
  Hong Kong, Taiwan, Singapore, any Chinatown's home town - is now detected
  and built with its own architecture instead of Kentucky's: houses come from
  a flat-roofed masonry pool (render, painted, stucco, panel, brick; never
  clapboard, logs, trailer or the vinyl sidings), untagged self-built houses
  run 2-4 storeys instead of 1-2, and walk-up flats and schools run taller.
  Every tile is the catalog's own - a regional style is the shipped entry
  with its pitched roof laid flat and its shutters left off, so nothing can
  reference a tile the game has not got. Detection is by script, not by
  borders: names with kana read as Japanese and hangul as Korean (built the
  default way until those packs exist), and an English town keeps a handful
  of Chinese restaurants without changing. A map that names nothing at all
  falls back to its bounding box, which in practice means rural China. The
  **Architecture** setting (`arch_style`: Auto / Chinese / Default) forces
  the question either way, and Auto is the default. Dated prewar buildings -
  `start_date`, `historic`, `heritage`, era tags - keep their pitched roofs
  and era materials whatever the region: the temple and the 1920s shophouse
  are the last things a regional pool should flatten. On the selftest town
  with its names rewritten in Chinese: 62 of 75 houses from the `cn_` pool,
  all 62 flat-roofed, 37 of 62 untagged houses at three storeys or more, and
  the churches still peaked.

- **Untagged storey counts come from the kind and the footprint together**
  (`knoxbuild/regional.py`, `knoxbuild/build.py`). The old guess was a flat
  range per kind - every shop 1-2 storeys whether it was a kiosk or a
  department store. The new tables are the approach Arnis
  (github.com/louis-e/arnis) uses for Minecraft: the kind and the real floor
  area in square metres pick a weighted pool of storeys, so a 90 m2 footprint
  stays low wherever it is and a 2,500 m2 one does not come out a bungalow.
  Bands are in metres, not tiles, so the answer is the same at any map scale,
  and a mapper's own `building:levels` or `height` still beats every table.
  Any kind the tables do not list keeps the old range.

- **Heritage-listed buildings are landmarks** (`knoxbuild/build.py`). The
  `heritage=*` tag now counts with `historic=*` and `wikidata` when deciding
  what is never thinned and always labelled on the paper map - a listed
  building is on the map because somebody protected it, not because somebody
  lives in it.

## 1.5.2

- **Big maps no longer fail Generate buildings with "exceeds limit of 178956970
  pixels, could be decompression bomb DOS attack"** (`generator/__init__.py`,
  `knoxbuild/__init__.py`). Pillow's guard refused any bitmap past 179 Mpx, a
  map of about 260 km2 at 1 m a tile. The bitmaps are KnoxMap's own output, and
  the memory check in `app.py` already covers what the guard was standing in
  for, so the limit is lifted.

- **The building step holds one copy of each bitmap, not three**
  (`knoxbuild/bitmaps.py`, used by `build`, `yards`, `pumps`, `props`,
  `fences`). `np.array(Image.open(p).convert("RGB"))` decoded, converted and
  copied; the plain 24-bit and 8-bit BMPs the renderer writes are now read a
  strip of rows at a time into one array, byte for byte what Pillow returns.
  `np.all(rgb == colour, axis=2)` built a boolean three times the map's size
  for every colour; `same_colour` does not. Anything that is not a plain BMP
  goes through Pillow as before.

- **Generate buildings is faster** (`knoxbuild/build.py`, `knoxbuild/yards.py`).
  Fences, the zombie spawn map, the paper map, the zones and the bridges each
  read the finished ground and change nothing another one reads, so they run
  on threads; the doors the yard step needs are read on threads too. 7200 x
  4800 tiles: 118 s to about 71 s. Every output file except the `.tbx`
  interiors (which already differ between any two runs) is identical to before.

- **The window says what Generate buildings will need, and offers a scale
  that fits** (`app.py`, `static/js/app.js`). The area panel shows the memory
  of the building step (measured at 20 bytes a tile, estimated at 24) beside
  the bitmap, `/api/buildings` refuses up front on a 32-bit Python and turns a
  `MemoryError` into a message, and a heavy map gets a "Use N m/tile" button.
  The soft caps are now 1000 km2 and 20000 tiles a side. They only warn.

- **No more piles of "PZWorldEd error plausible" popups during a compile**
  (`tools/compile_map.py`). Any WorldEd window open for over a minute counted
  as an error, and "Loading resources" always is on a big map; each got a modal
  popup and was then closed. Only a window whose title says error, warning or
  exception is acted on, it is said in the compile output instead of a popup,
  and a long-open window is left alone.

- **`tools/compile_compare.py`** compiles a copy of a map with N workers and
  compares every lot file with the original's. Six workers on 8 cores and 32 GB
  made WorldEd fail with "Error Loading Image", so the default stays at 3.

## 1.5.1

- **A house has a believable number of bedrooms** (`knoxbuild/layout.py`,
  contributed by makerpoop1). Bedrooms are dealt out against floor area and
  capped, where before every room left over after the kitchen, the living room
  and the bathroom became another bedroom: a big footprint came out with up to
  45 of them, and 178 of 200 houses had more than five. Now none do and the
  mean is 4.3 against 12.9. A station, a school and a clinic also keep the one
  room that makes them what they are - the corridor pass was free to turn a
  police station's only office into a corridor.

- **The rooms left over are not all store cupboards** (`knoxbuild/layout.py`).
  Capping the bedrooms left everything past them to one fallback, which was
  storage, so a fourteen-room house came out as five bedrooms and nine
  storerooms - 2747 of them in 200 houses against 321 before, making storage
  the commonest room in a house by three times over. They are dealt round the
  rooms a house actually has more than one of instead: storage, laundry,
  office, closet.

- **A bathroom has a bath in it again** (`knoxbuild/layout.py`). The new
  fixture plan wanted 14 tiles before it would fit a tub, and this generator
  cuts bathrooms at 9 to 12 to match Knox County's 6.5 m2 - so 98.5% of them
  fell under the line, took the shower instead, and 378 baths in 200 houses
  became none. The line is the bottom of that band now, and the tub goes in
  before the toilet and the basin that were taking the run of two tiles it
  needs: all 227 bathrooms in the sample have one. A household bathroom still
  never gets a bath and a separate cubicle both, which is the point of the
  change that broke it.

- **Furniture is not torn out to make every bare tile walkable**
  (`knoxbuild/layout.py`). The pass that opens up a blocked room was asked to
  guarantee that every square of floor nobody is standing on can be reached,
  which a furnished room cannot promise: the tile at the end of the bath and
  the corner behind the bed are shut off by design. It was clearing three
  times what it used to - 78 baths and 247 beds in 200 houses - so a pocket of
  one or two tiles is now left alone and only a part of a room is opened up.
  The square at a window is still cleared, because a window you cannot reach
  cannot be opened or climbed through, but not for the things that belong
  under one: a bath, a bed, a sofa, a worktop. 1617 pieces removed down to
  1107, and the bookcase across the middle of the room still goes.

- **Streets know what kind of street they are** (`generator/osm.py`,
  `generator/renderer.py`, `knoxbuild/build.py`, `knoxbuild/context.py`,
  contributed by makerpoop1). The OSM highway tag is rasterised into a map of
  its own beside the landscape, and carriageway width, pavement and verge all
  come off it - a motorway is 24 m across with no pavement, a residential
  street 6 m with 2.5 m either side. Lamps, hydrants, drains and speed signs
  are spaced by the same class rather than one spacing everywhere, and they
  stand on a pavement or a verge now instead of anywhere off the tarmac.
  Kerbside parking goes by class too, so a trunk road is not lined with
  parked cars. Buildings are nudged out of a road they overlap whether or not
  roads were straightened, and the bigger the road the harder it pushes.

- **Every wall style has a window cutout** (`knoxbuild/catalog.py`,
  `knoxbuild/tbx.py`, contributed by makerpoop1). A wall style carried a
  cutout tile for the first window sprite only, so a wall using one of the
  alternates had nothing to cut the hole with.

- **A public lavatory is sized for the room, and its basin stands on its own**
  (`knoxbuild/layout.py`, `tools/selftest.py`, contributed by makerpoop1). Two
  cubicles and two basins whatever the room; it is one to three of each by
  area now. A pedestal basin was also being given a worktop to sit on, which
  is what a household basin needs and a public one does not.

## 1.5

- **Half a metre to the tile is back** (`app.py`, `templates/index.html`,
  `static/js/app.js`). The scale became a whole-number field, which dropped
  the one sub-metre setting the old list had - the one labelled "small areas",
  where twice the detail is the entire point. A tile is a metre in the game,
  so no other fraction buys anything; 0.5 does, and the same small town comes
  out 108x108 tiles where a metre to the tile gives 54x55. Below one snaps to
  a half, one and above to whole metres, and the page and the server settle it
  the same way.

- **A pier has railings along the water** (`generator/structures.py`,
  `generator/renderer.py`, suggested by Zombaxx). A jetty was painted onto the
  ground like a path and left there, with nothing along either side: it read
  as a concrete strip laid on the water rather than as something built over
  it, and you walked off the end without a thing in the way. The pass that
  already rails a bridge over water now rails piers too, which puts a rail on
  every edge whose neighbour is water and leaves the landward end open by
  itself. A jetty into a lake went from no railing to 439 tiles of it.

- **Vanilla tiles only, as a setting** (`knoxbuild/settings.py`,
  `knoxbuild/layout.py`, `knoxbuild/build.py`, `static/js/app.js`). A map built
  with Erika's Tiles needs Erika's Tiles to look right, and until now the only
  way to build without them was to uninstall the mod or set an environment
  variable nobody knew about. Turn this on and the game's own art is all that
  is used, whatever is installed: the same town went from 906 references to
  the mod's tiles to none. Nothing else has to be done about it - the map mod
  works out whether to require the mod by looking for its tiles in the
  compiled cells, so a map built this way asks for nothing and opens for
  somebody who has not subscribed.

- **A block of flats repeats its floor plan** (`knoxbuild/layout.py`, suggested
  by Badgomatic). Looking up at one from the street the windows line up all
  the way, because every floor above the ground is the same floor. Ours laid
  each storey out from its own seed, so most windows landed in the same bays
  and a handful drifted - 27 to 32 of about 32 shared between neighbouring
  floors, which reads worse than either lining up or being plainly different.
  Floors that share a footprint now share a seed and so share a layout: every
  floor above the ground is identical, and a setback starts a new one because
  the floors above it are a different shape. The ground floor keeps its own -
  it has the entrance, and the shops when there are any. It is not faster to
  generate, which was the other half of the suggestion: each storey is still
  laid out, it just comes out the same.


- **The logo again, and on the Steam page this time** (`branding/`,
  `static/logo.png`, `workshop/preview.png`, `tools/make_workshop_art.py`).
  The ground tile the zombie stands on is green rather than black. The art
  arrived with a black background baked in where the old one had none, which
  would have put a black square behind the window's favicon, so only the black
  that reaches the edge is taken out - the chimney and the shadows inside the
  mouth are black too and have to stay. The Steam card keeps its map render
  and its wordmark and now carries the logo in the band, so the mark on the
  item is the mark in the window and on the launcher; the strapline sizes
  itself to whatever room the logo leaves, having run off the edge at
  "PROJECT ZOM" when it did not.

- **A card that reads at the size Steam shows it**
  (`tools/make_workshop_art.py`). The thumbnail is cut from the roofs-on
  render now rather than the roofs-off one. The rooms are what is worth
  showing and the gallery still shows them, but the card is looked at about a
  hundred pixels wide in a list of other people's cards, and at that size a
  floor of furnished rooms is a beige smudge - every colour in it is a shade
  of the same thing. Roofs on there is red against grey against the green of
  the park, which survives being shrunk. The crop is picked by scoring the
  render for how much of it is not the black surround, counting saturated
  pixels twice. The mark and the wordmark are bigger to go with it, and both
  lines are placed off their real ink box rather than the nominal font size,
  which had sat the strapline in the wordmark's descenders.

- **The rifle drop stopped writing Java into console.txt**
  (`knoxbuild/lua/guncache.lua`). OnFillContainer is
  (roomName, containerType, itemContainer), and the square comes off the
  container's parent - that is what the game's own LootLog.lua does. Ours took
  whichever argument answered getSourceGrid instead, which is neither how
  vanilla finds the square nor a method the object has: Build 42 hands the
  event an ItemPickerContainer, and asking a Java object for a method it has
  not got raises inside Kahlua. The pcall caught it, so nothing broke, but the
  engine logs the stack trace before the pcall ever sees it - sixty-odd pages
  of it in one player's session. It follows the documented signature now.

## 1.4.8.3

- **The instances are asked whether they are up before the download starts**
  (`generator/osm.py`, thanks to @thehorseofcourse45, #17). One trivial query
  to each, all at once, with an eight-second budget: whatever does not answer
  is on cooldown before the first tile is asked for. The cooldown already
  existed, but it was only learned the expensive way - the first tile paid a
  full hundred-second timeout to find out what a probe settles in eight.

- **A dead host is given up on in ten seconds, not a hundred**
  (`generator/osm.py`, `generator/places.py`). requests applies one timeout to
  both connecting and answering, so a host that never completes the connection
  cost the whole query timeout to discover. Connecting now has ten seconds of
  its own.

- **A fourth instance, and the list is configurable** (`generator/osm.py`).
  maps.mail.ru answers when kumi.systems is in one of its long silences.
  "overpass_endpoints" and "overpass_blank_only" in knoxmap_config.json
  replace the built-in lists, so a dead public instance can be swapped without
  waiting for a release. Place lookup uses the same list.

- **Tiles are kept for a fortnight** (`generator/osm.py`). A tile that
  downloaded is cached on its own, so a generate that failed half way does not
  ask for the half that worked again.

- **A failure says what to do about it** (`generator/osm.py`, `app.py`). The
  window led with the Overpass wording; it now leads with whether to wait, try
  a smaller area or check the connection, and keeps the technical reason
  underneath.

- **The self-test stopped reaching the network, and itself**
  (`tools/selftest.py`, `.github/workflows/checks.yml`). The probe above made
  the offline Overpass test ask the real public instances, which its own
  docstring promises it does not; and the new tile cache wrote sixteen tiles
  into the project's cache folder and served them back on the next run, so the
  check for "every instance failed" was answered by tiles the test had written
  itself. Both are redirected now. The new tests/ suite runs in CI.

## 1.4.8.2

- **A small map gets the same retries as a big one** (`generator/osm.py`). A
  map small enough to fit in one tile returned before the retry loop, so it
  was asked for once and given up on - while a city got three passes with a
  rest between them. A 6.8 km2 town failed in four minutes having tried a
  single time, and "a smaller area always works" is exactly what the failure
  tells people to do, which sent them to the path that tried least. One tile
  now goes the same way as sixteen.

- **The wait says what it is for** (`generator/osm.py`, `app.py`,
  `static/js/app.js`). Three passes with a minute or two between them is a
  long time to sit on "Querying OpenStreetMap" with nothing moving, and
  somebody who thinks it has hung kills it just before the pass that would
  have worked. The window counts the wait down instead. Cancel still answers
  within the second throughout.

- **A one-tile map is not told to pick a smaller area** (`generator/osm.py`).
  It has already been asked for on every pass and cannot be cut up further,
  so that was advice it had taken; it now reads "The map would not download".

- **A resting instance is asked last, not dropped** (`generator/osm.py`). The
  cooldown added in 1.4.8.1 took a busy instance out of the rotation
  altogether. That cost a town: overpass-api.de was resting after a timeout,
  kumi.systems then stopped answering too, and the tile gave up having never
  asked the first one at all - the error named two instances where there are
  three. A rest is a guess about a server we cannot see, so it may reorder
  the asking and must not end it. Nothing is slower for it: when any instance
  is answering, the resting one is never reached.

## 1.4.8.1

- **A busy Overpass instance is found out once, not by every tile**
  (`generator/osm.py`). An instance that stops answering or turns us away with
  a 429 or a gateway error is rested for two minutes, and the tiles behind the
  one that found out skip it instead of each spending the full hundred-second
  timeout to learn the same thing. When every instance is resting - which is
  what the reports showed, both busy at once - a tile still asks one of them,
  the one closest to being due, because a rest is a guess and no tile may fail
  without trying. Nine tiles against two dead instances spent eighteen full
  timeouts; they now spend ten.

  The wait between passes doubles rather than sitting at twenty seconds, and
  there are three passes instead of two: 45 seconds, then 90. A public
  instance turning people away is busy for minutes, so the old retry landed
  back inside the same busy spell and failed the way the first try had. The
  error told people to wait a few minutes and try again, which worked - this
  is the program doing it for them.

## 1.4.8

- **The compiler stops answering windows that have no title** (`tools/compile_map.py`).
  WorldEd's dialog watcher took every window it was handed, including untitled
  ones and its own "Generate Lots" progress box, and kept answering them - on a
  hidden desktop that turned into a stream of dismissals that got nowhere. It
  skips both now. Thanks to @alexandruborcan (#15).

- **Setup spots an MSYS or Cygwin Python** (`Setup.bat`). A .venv built by one
  of those has a unix-style `bin` folder rather than `Scripts`, and installs
  packages badly or not at all. Setup now notices the `bin` layout, says so,
  and offers to throw that environment away and fetch a Windows Python
  instead; answer no and it carries on with the one that is there. Thanks to
  @alexandruborcan (#14).

- **Fewer Overpass timeouts** (`generator/osm.py`). Two tiles of four failing
  with "no answer within 100s" on every endpoint was partly our own doing.
  Downloads ran one tile per endpoint, three at once - but overpass.osm.ch
  answers an ordinary query with nothing, and a blank is only believed when a
  second instance agrees, so it can never finish a tile on its own. Three tiles
  were going at two instances that answer, and we queued behind ourselves on
  servers that were already busy. It is still asked, and its blank still
  counts, but it is no longer a download slot - and it is asked last rather
  than taking its turn, because rotating over all three started every third
  tile on it, spending a round trip and a second's wait before that tile had
  asked anything that could answer.

  Trees mapped as their own node are no longer fetched: 9,300 of the 93,907
  features in a New York download, a tenth of the payload and a third of the
  nodes, for a 2 m dot each in the vegetation mask. Woods, forest, scrub and
  parks are polygons and still come down whole - tree_density is what fills
  them - so what is lost is a tree standing on its own in a street.

- **A new logo** (`branding/`, `static/logo.png`, `templates/index.html`,
  `README.md`). The map pin is now a zombie's head standing on the same
  isometric tile, over a house. It is 128px pixel art in 42 colours, so the
  512 master is a 4x nearest-neighbour blow-up and every edge stays hard; the
  .ico carries 16 to 256, with 256 a clean 2x and the sizes that are not whole
  divisions resampled. The window serves a .png now rather than the old .svg.
  Discord keeps its own copy of the art, uploaded to the application, so the
  presence logo only changes when that copy is replaced.

- **Discord says why there is no logo** (`knoxpresence.py`). The art asset is
  looked up by id and falls back to the name "knoxmap" when the lookup cannot
  be reached, which shows nothing unless the asset happens to carry that name -
  and every line that said so was log.debug against a logger set to INFO, so
  none of them were ever written, including Discord's own refusal, whose
  comment says it is worth a line in the log. They are info and warning now.

- **Shops you walk into, with nothing in the way** (`knoxbuild/layout.py`,
  `tools/audit_layouts.py`). Knox County's mall has 853 squares where a unit
  meets the concourse: 44% of them are open, 40% wall, 15% glass, and not one
  is a door. Ours put a door on every unit, so each shop opens through a gap
  in its frontage now and gives up its doors along it; the lavatories, the
  centre office and the storerooms keep theirs, as the game's do. Openings are
  cut before the units are fitted out rather than after, and count as a way in
  the way a door does, so they get a door's two-tile clearance - cutting them
  afterwards left a shelf, a counter or a chiller standing across 64% of the
  entrances, against the game's 0.

  Nothing hangs on an opening either. A piece records the tile it stands on
  and the way it faces, so the wall it hangs on is _wall_edge of the two, not
  the tile itself - matching the tile left everything facing east or south
  behind. Every tile a piece covers has to have a wall, not just the one it is
  anchored on, or a two-tile mirror kept half of itself in mid-air; two rooms
  of the same kind go into the game under one name, and the game merges rooms
  by name and draws no wall between them, so that counts as no wall. Which
  pieces need one comes from the catalog's WallFurniture layer: plan.wall_pieces
  only records what _furnish hung itself, and a shop's own wishlist puts up
  mirrors that never go through it. Requiring a wall for everything instead
  threw out half the mall's fittings, since most of a shop stands on the floor.
  Wall fittings left hanging on nothing: 31 before, 6 now, against the game's
  own mall at 0. A room that loses its only light switch to an opening is
  re-wired onto a wall it still has, and the lift doors are left alone.
  Windows keep off an opening as they already did off a railing.

- **Escalators along the opening, and a floor you can tell from the other**
  (`knoxbuild/catalog.py`, `knoxbuild/layout.py`, `knoxbuild/tbx.py`). The
  east-west escalator is a different block of the sheet from the north-south
  one - 0-5, 16-21 and 24-29 against 8-13 and 32-45, not the same thing
  turned round - so it was read off Muldraugh 16_37 the same way the first
  was. They run the length of the atrium now and stand in it rather than
  bridging it. The railing comes off where one arrives: only off the squares
  it puts on the upper floor, because clearing its whole footprint took six
  tiles of rail out of each side of the well. And taking the rail off is not
  enough on its own - an edge with no wall object on it falls back to the
  building's exterior wall, so the way off the escalator came out bricked up;
  those edges carry a wall with no tile at all. Knox County runs one floor
  through every storey of its mall, which reads as a single surface when two
  of them are in view at once, so each storey has its own here.

- **Escalators into the atrium** (`knoxbuild/catalog.py`,
  `knoxbuild/layout.py`, `knoxbuild/build.py`). A pair of them beside the
  stairs, read square by square off the game's own (Muldraugh 54_22, the pair
  at x117-121 y153-158) rather than guessed at from tile numbers: three
  columns by six rows across two storeys, panels 40-45, treads 8-13, the far
  panel 32-37. Two of its squares carry a second tile, which the .tbx's own
  loose-tile layer cannot hold - that writes one tile to a square - so they
  are packed as their own lot the way the bridges and monuments are. Only the
  northward run is placed: that is the one orientation measured.

- **One opening, railed, with nothing standing in it**
  (`knoxbuild/layout.py`, `knoxbuild/tbx.py`). The hole was cut in bays with
  a walkway crossing between them, which left floor inside the railed run.
  It stops short of each end of the spine instead and the concourse wraps
  round both ends, which is what joins the galleries and keeps the stairs
  reachable - so nothing bridges the opening. The whole concourse is one room
  now: spine, galleries and arms were separate rectangles and a wall appears
  wherever two rooms meet, which walled the hall off from its own arms. The
  gallery edge is railed rather than glazed: it borders the hole, and nothing
  reads as outdoors, so it had been given an exterior wall with windows in
  it. The window pass skips those edges at the point windows are added -
  filtering them earlier did nothing, because windows are placed later over
  the whole building.

- **Every unit in a mall its own colour** (`knoxbuild/catalog.py`,
  `knoxbuild/tbx.py`). Knox County's mall paints 117 different interior wall
  tiles into the one building, where ours managed 27 - each unit is let to
  somebody else and decorated to suit. The wall styles the game itself uses
  are read off its compiled cells rather than guessed at from tile numbers,
  which is how the school ended up full of clocks: a style is its four wall
  tiles at a base on a 16 with the window and door tiles after them, and only
  the eighteen whose whole set the game uses are taken. Twenty-three styles
  to draw from now, and a mall takes one per trade. Ours: 112 tiles. Ordinary
  buildings are untouched at 4.0 wall sets each against the game's 4.48.

- **Malls** (`knoxbuild/layout.py`, `knoxbuild/build.py`,
  `knoxbuild/interiors.py`, `knoxbuild/catalog.py`). A shopping centre was a
  "shop" - the corner-shop recipe, which makes one sales floor the width of
  the front - so a 92x72 mall came out as a single room of 5,670 tiles with
  an office block on top of it. Loot is capped per room, so that one room got
  one room's worth over the whole floor. Malls are their own kind now, built
  from what Knox County's own mall (Muldraugh cell 54_22, 325 rooms over five
  storeys) is made of: a concourse with the units off it, and fourteen new
  room kinds - clothes, shoe, electronics, houseware, sewing, corner shop,
  optometrist, food court and the storerooms behind them. `clothesstore` is
  the game's spelling, 158 rooms across the county against 9 for the
  `clothingstore` we were writing, so it carries the better loot table. A big
  mall lets to 23.8 different trades where the game's lets to about 30.

- **The concourse is a concourse** (`knoxbuild/layout.py`). Knox County's is
  not a corridor down the middle: it is a wide spine across the building with
  arms running off it to the far walls, and it covers 27% of its own bounding
  box. Cut as one band it covered 100% of one and read as a warehouse aisle.
  Spine and arms are each their own rectangle, and at the size of the game's
  own mall ours comes out at 27% of the floor against its 25%.

- **Two floors, one space** (`knoxbuild/layout.py`, `knoxbuild/tbx.py`). The
  game leaves 89% of its mall's ground concourse open to the floor above -
  5,185 of 5,855 squares have nothing on them at level 1 - so the mall is one
  room several storeys tall. Ours now cuts the same hole, with a gallery
  either side and the arms carrying on across it as bridges: without those
  the hole cut the storey in two and half the units had no way to the stairs.
  The roof pass counts a hole as built over, or the storey below was roofed;
  a concourse is written with no ceiling, or BuildingEd laid a lid straight
  across the opening. The stairs keep their floor and a walkway out to the
  nearer gallery, rather than standing in mid-air.

- **Nothing of the shops left standing in the mall**
  (`knoxbuild/layout.py`). A unit is fitted from its own walls outward, and
  one whose front is the concourse edge laid its wall pieces on the far side
  of that wall: a furniture shop left fourteen dressers out in the middle of
  the concourse. The concourse itself is furnished as one - planters, bins,
  vending - and it is nearly bare on purpose. Knox County's holds 16 pieces
  of furniture in 5,855 tiles; what fills it is the shopfronts along its
  edges, not anything standing on it.

- **Castles, forts and grounds the size the game makes them**
  (`knoxbuild/layout.py`). Everything past a building's room mix falls to the
  fill, and whichever fill kind has no cap takes the lot: a castle was 5%
  bedrooms at the size these were tuned on and 63% at the size the landmark
  growth actually gives them - a keep of nothing but beds. Fixing that
  exposed the same thing in a stadium, at 39% changing rooms and then 50%
  cafes. The fill now carries on round its list instead of dropping the whole
  remainder on the first entry, one room may be cut into at most four, and
  bedroom and cafe have shares of their own. Police, school, military, shop,
  house and flats are unmoved.

- **A building is not one colour inside** (`knoxbuild/tbx.py`,
  `knoxbuild/catalog.py`). InteriorWall has always been written per room and
  every room was handed the same one, so a building was a single colour
  throughout however many its style could have used - and the civic styles
  lead with a blue, which is why every public building was blue. Knox County
  paints 4.48 different wall sets into one building over 9 in all; a few are
  dealt out per room kind now, so two bedrooms match and the kitchen does
  not. Measured back at 4.50.

## 1.4.7.3

- **The logo on the Discord presence** (`knoxpresence.py`). `large_image` was
  the plain name "knoxmap", which Discord matches against the name the art
  asset was uploaded under - one uploaded as anything else shows no logo and
  says nothing about why. KnoxMap reads the application's art assets instead,
  which are public and need no token, and sends the asset's id: that works
  whatever it was named and survives a rename. If the lookup cannot be
  reached - some networks block discord.com - it falls back to the name as
  before, and `"discord_asset"` in `knoxmap_config.json` (or
  KNOXMAP_DISCORD_ASSET) sets the id outright. The lookup runs on the
  presence thread, once an hour at most, and never in front of the window.


- **The copies stranded by the old updater update themselves after all**
  (`.github/workflows/release.yml`). 1.4.7.1 fixed the unpacking, but the
  updater doing the unpacking is the one already on the PC, so a copy on
  1.4.7 or earlier still had the broken one and could not be reached by it.
  An updater that old walks a release in the order its files are stored and
  stops at the first one Windows will not let it overwrite - KnoxMap.exe,
  held open by the virus scanner that takes an interest in it (#9) - and
  everything after that point was left at the old version. KnoxMap.exe is
  stored last now, so the whole release is already in place when that
  happens, the fixed updater with it, and the only thing left behind is a
  launcher that still works. Measured on a real 1.4.7 install running its own
  updater with the file held open: updater.py, app.py and knoxpresence.py
  were all left behind before, and all land now. The release stops rather
  than publishing if the file is not last.

- **Rich Presence is on, and on while nothing is building**
  (`knoxpresence.py`, `app.py`, `knoxmap.py`, `templates/index.html`). The
  presence was only ever set from the build progress, so it showed nothing at
  all until a map started and went blank again the moment one finished -
  which is most of the time the window is open, and it read as broken.
  KnoxMap says "Planning a map" from the moment the window opens and the
  three build lines replace it while a map runs. The map's name is not on
  there: it is named after the place somebody is building, which is often
  where they live. It is on by default now and
  the switch in the header is gone; `"discord_presence": false` in
  `knoxmap_config.json` or `KNOXMAP_NO_DISCORD=1` still turns it off.

- **The Discord handshake is read** (`knoxpresence.py`). Nothing read
  Discord's side of the conversation, so a connection Discord had already
  refused - an application id it does not know - looked live and every update
  went into the dark. The handshake now has to come back READY before the
  socket counts as open, and a rejected activity is written to the log
  instead of being a profile that silently never changes.

- **Towers are towers** (`generator/structures.py`, `generator/osm.py`). A
  water tower, a lighthouse, a windmill, a clock tower: `classify_building`
  has no kind for any of them, so every one was ordinary housing - thinned
  like a house, grown like a house and furnished with a sofa and two
  bedrooms. They are built as what they are now, the way an obelisk already
  was, and taken off the building list: a shaft rising from the footprint,
  and for a water tower the tank spread back out over the legs. `man_made`
  towers were never downloaded at all unless the mapper also tagged
  `building=*`, and now they are - except masts and floodlights, because a
  hundred concrete blocks up the hillside is not a landmark.

- **Castles and grounds** (`knoxbuild/build.py`, `knoxbuild/layout.py`,
  `knoxbuild/procedural.py`). The same gap one storey down: a castle, a fort,
  a city gate, a stadium or a sports centre had no kind either, so a keep came
  out as a bungalow. A castle is a great hall, a chapel, the kitchen that fed
  everybody, a library and its chambers; a ground is the concourse, changing
  rooms, a kit store, a first aid room and a counter. `historic=*` is read at
  last, which is what carried castle and city gate. Stone walls, not
  clapboard.

- **A room-size setting that moves something** (`knoxbuild/layout.py`).
  `_room_cap` falls back to MAX_ROOM_AREA for any kind not in KIND_MAX_ROOM,
  and the split target is clamped to it - so the new kinds sat at 120 tiles
  whatever KIND_ROOM_SCALE said, and a sweep from 10 to 24 moved the room
  count by nothing at all. With a cap of their own a castle went from 21 rooms
  a floor to 9 and a stadium from 21 to 11, median room 45 tiles to 105.

## 1.4.7.1

- **An update no longer gives up on one file it cannot write**
  (`updater.py`). Windows will not let a file be overwritten while another
  program has it open, and something usually does for a moment: a virus
  scanner reading the file it was just handed - KnoxMap.exe above all, which
  Defender takes an interest in (#9) - OneDrive, the launcher that has not
  quite finished exiting. One such file ended the whole update, and because
  CHANGELOG.md is what KnoxMap reads its version out of and went in before it,
  the install was left reading as the new version with most of the release
  still the old one, with the download deleted and nothing to try again.
  Reproduced by holding KnoxMap.exe open over a 1.4.6 install: it came out
  saying 1.4.7 with `app.py`, `knoxmap.py` and everything else past that file
  untouched. Each file is now waited for and tried again, and when it still
  will not go the old one is renamed out of the way instead, which Windows
  allows where it does not allow a replacement. The version file goes in last,
  so a run that stops halfway still reads as the old version, keeps its
  download and applies it on the next start - and after three starts it says
  so in the window rather than fetching the same zip every few hours.

- **Restart to update appears when it is ready** (`static/js/fx.js`). The
  window asked the update state once on load and then every ten minutes, and
  the first check only runs a few seconds after the window opens, so the
  banner could be ten minutes late on a window somebody had open for five. It
  asks every five seconds for the first minute now, then eases off.

- **Discord Rich Presence** (`knoxpresence.py`, new). What KnoxMap is doing on
  your Discord profile: Scooping data from osm, Mapping, Compiling, and
  nothing once the run is over. Off until you turn it on with the switch in
  the header - it is on show to everyone on your friends list - and it needs
  no library: Discord's own client listens on a named pipe. It runs on its own
  thread and fails quietly, so Discord being closed, restarting or refusing
  the socket costs a map halfway through nothing at all.

## 1.4.7

- **Rooms reachable, lit, and one flat to a front door**
  (`knoxbuild/layout.py`). Making a bathroom a dead end pushed whatever it
  had blocked into the door tree's last resort, and that pass is allowed to
  join two flats together: 246 doors between neighbouring dwellings and 101
  flats with two or three front doors of their own. The bathroom rule gives
  way a pass earlier now and the one-front-door rule holds to the last, which
  leaves bathrooms dead ends in 96% of cases and neither of the other two at
  all. Light switches are back in every room - the game lights a room from
  the switch inside it, so a room without one is dark whatever the sprite
  count says, and 1,945 rooms had none.

- **No warehouse racking in a house** (`knoxbuild/layout.py`). A house's box
  room, laundry and closet were furnished out of the storage list, which is
  steel shelving and packing crates: a stockroom, not a cupboard under the
  stairs. Homes and flats keep none of it now and get shelving and a chest
  instead; sheds, barns and warehouses still have theirs. There was already a
  check for this - it looked at living rooms and bedrooms and not at the three
  rooms the racking was actually in, and it now looks at every room a house
  has.

- **Kitchens fitted the way the game fits them** (`knoxbuild/layout.py`).
  Counters filled both long walls end to end and cupboards were hung above
  that, for 7.1 pieces of the counter tileset against Knox County's 3.9 over
  672 kitchens; the figure this was first tuned against, 12 per 10 m2, was
  every piece of furniture in the room rather than the counters. Counters and
  cupboards now share one budget scaled to the floor. A microwave went over
  every cupboard, for 1.8 cooking appliances against the game's 1.2, and is
  now the exception it is there. The washing machine came off the wishlist
  proper, which placed one in 80% of kitchens against the game's 16%.

- **A town is not made of one shelf** (`knoxbuild/catalog.py`,
  `knoxbuild/layout.py`). One sprite, `furniture_shelving_01_001-004`, was on
  nearly every room's list in every house and came to 3.9% of all the
  furniture in a town. Knox County spreads its 2,028 household shelving tiles
  over about a dozen styles, its most-used single shelf being 12% of them. Two
  more styles, their facings read off the vanilla map the way the porch lights
  were and confirmed at 84-95% over 27 to 77 sightings each. Down to 1.9%.

- **Rooms the size the building wants them** (`knoxbuild/layout.py`). A pass
  added to stop a police cell coming out at 24 m2, where Knox County's are 15,
  was applied to every kind of room and quietly became what set room size
  everywhere: it cut a school's halls to 43 m2 and its offices to 48 however
  large the floor had been divided, and no room-size setting could move it. It
  now only touches the rooms that want to be small. A school floor went from
  22 rooms to 12 and its median room from 42 m2 to 105.

- **The clocks** (`knoxbuild/layout.py`, `knoxbuild/catalog.py`).
  location_community_school_01_32-35 is the commonest thing in the game's
  classrooms and stands against a wall in 93-95% of 800 sightings, so it was
  added as a school desk. It is a wall clock, and a school came out with 765
  of them. Taken out again; a classroom is tables and chairs until the real
  desk in that tileset is identified.

- **Floors reach the rooms that never had them** (`knoxbuild/tbx.py`). A
  style's floor overrode every room in the building, so a block of flats had
  one carpet over its bathrooms and its kitchens alike and a school a shop
  tile throughout - and none of the per-room floors applied to them at all.
  The style's floor is the fallback now. Knox County gives a bathroom 18
  different floors and a kitchen 35.

- **A police station, not a house with cells** (`knoxbuild/layout.py`). Its
  corridor used the house wishlist and its reception the house lobby: 8.2 side
  tables, 6.9 chests and a sofa to a building. Workplaces have their own list
  now, and a lamp stands on a filing cabinet. The room mix is a lobby,
  offices, interrogation, lockers, an armoury with gun lockers, an evidence
  room and a few cells - offices fell from 36% of the building to 13%.

- **Flats that are flats** (`knoxbuild/layout.py`). A flat was cut towards the
  building's room size rather than a flat's, so 117 m2 of floor became six
  rooms. 40% are open plan now - one room that is kitchen and living room
  both, which is how the game does 44% of its own - 37% are not rectangles,
  and rooms reached only by walking through another fell from 29% to 20%.
  Bathrooms are dead ends: 95% have exactly one door.

- **Wall clutter** (`knoxbuild/layout.py`, `knoxbuild/tbx.py`). Measured
  against Knox County, per 10 m2: interior trim 2.43 against 0.25, corkboards
  in schools 0.24 against none at all, light switches 0.27 against 0.12, rugs
  in corridors 1.49 against 0.08. All brought to the game's own rates, and
  workplaces hang no pictures.

- **Room names the game knows** (`knoxbuild/layout.py`). Houses called their
  dining room "dining", which Knox County has 11 of against 694 "diningroom" -
  the loot tables key off the name, so ours spawned nothing. Closets and
  laundries were never built at all: the rule that makes a small room a closet
  needed one of 8 tiles or under, and the splitter cannot make a room smaller
  than 9, so it had never once fired.

## 1.4.6

- **A map is not empty because a server said nothing** (`generator/osm.py`).
  Two ways the download reported success and brought back no town. Overpass
  answers a query it could not finish with HTTP 200, the part it managed in
  `elements` and the reason in `remark`; only the status was read, so a
  half-downloaded tile went in as a finished one. And `overpass.osm.ch`
  answers every query with 200 and an empty list — a one-block query that
  `overpass-api.de` returns 674 elements for. Tiles are dealt to the instances
  in turn, so a third of a city's tiles were handed to it and came back as
  open ground, which is why a town rendered as a meadow with its river still
  in it: the river was in the tiles that did arrive. A `remark` is now a
  failed tile, and an empty answer has to be confirmed by a second instance
  before the tile counts as empty. `overpass.openstreetmap.fr` is dropped; it
  has been 403 "only available to white-listed usages" on every request.

- **An outline with no area is refused** (`app.py`). A lasso drawn as one
  stroke, or a traced outline whose points land on each other, passed as a
  valid polygon that encloses nothing. The map is clipped to the drawn shape,
  so everything outside it — all of it — went back to grass, and the
  generation ran to the end and handed over a meadow. It is turned down now
  with a reason, before the download.

## 1.4.5

- **Public squares are paved** (`generator/osm.py`, `generator/renderer.py`). A
  pedestrian zone was read as a service alley and painted 3.5 m wide, so Madrid's
  Puerta del Sol — a mesh of pedestrian ways with no polygon anywhere — came out
  as stripes on a lawn. And an arcade, tagged as a passage through a building,
  was read as a tunnel and dropped, which took all 11,437 m² of Plaza Mayor with
  it. A pedestrian zone is its own class now, paved 9 m wide; a pedestrian way
  that closes on itself is a square whether or not it says `area=yes`; and a
  building passage is at ground level, not under it. Plaza Mayor, Puerta del Sol
  and Plaza de Santa Ana all paved, checked by downloading the real thing.

- **A school is a school inside** (`knoxbuild/layout.py`). The fill list was
  cycled round-robin once the mix was spent, so every kind in it got an equal
  share however silly: a school came out with 61 lavatories and 58 offices to
  its 63 classrooms, a police station with seven locker rooms, a church with as
  many storerooms as nave. Each kind has a share of a floor now. Schools gained
  a canteen, a laboratory, gym stores and janitors; barracks lost the police
  office that was in them.

- **Cells the game knows what to put in** (`knoxbuild/layout.py`). Every room
  name was checked against the 586 in Knox County and `cells` was the only one
  the game does not have — it calls them `prisoncells`, and there are 540. The
  name is what the loot tables key off, so ours were furnished and then spawned
  nothing. The station leaned on `policestorage` as well, which has two rooms in
  the whole county.

- **Rooms the size the game builds them** (`knoxbuild/layout.py`). Every room in
  Knox County, measured by what it is called: a church is 39 tiles at the median
  but 340 at the ninth decile, a library room 100, a gym 88, a warehouse 134.
  Held to one size for every building, ours came out as a grid of cubicles where
  the game has a hall. The cap is by kind now.

- **Buildings you walk round, not through** (`knoxbuild/layout.py`). Only houses
  ever got circulation, so a school was classrooms opening into one another. A
  real corridor is cut through a school, a police station or a clinic — the
  game's halls average 122 tiles in a school, not the 24 of a relabelled room —
  and only where there are rooms enough to be worth serving. How much is a
  balance measured both ways: at one extra hall per twelve rooms, 230 doors in
  300 buildings went bedroom into bedroom; at one per six, a house was a third
  corridor. One per eight puts a house at 23.3% circulation against the game's
  23.7%, and bedroom-to-bedroom doors at 120 where the old plan had 771.

- **No two buildings of a kind alike** (`knoxbuild/build.py`). Church, barn and
  industrial shipped with one wall style each; police, library, fire and
  barracks had none at all and fell through to the house styles, so a police
  station could come out in clapboard. Every variant of a kind shared one
  interior wall besides. Public buildings borrow the civic style, the others
  take an exterior and an interior from the house styles — whole, so window and
  door tiles come with them — and a house takes its block's style 55% of the
  time and its own the rest, which builds a street rather than an estate.

- **Nothing hanging in the air** (`knoxbuild/layout.py`, `knoxbuild/catalog.py`).
  A piece is drawn with its base part-way up its tile when it is meant to sit on
  something: a lamp's base is 153 pixels down a 256-pixel tile, a pot plant's
  151, but a coffee table's top edge is at 172, so 94% of them hovered. The box
  was the stacking one drawn a quarter of a tile up, where Knox County puts 336
  of its 338 boxes on the one that sits on the ground. And the sink list was the
  two that existed when it was written, so the three added in 1.4.3.2 all hung.

- **A .tbx that cannot be written no longer loses a building**
  (`knoxbuild/catalog.py`). BuildingEd wants a colour for every room name and
  throws without one. The failure was swallowed as "left out 2 buildings that
  could not be laid out", which is how a school and a police station vanished
  from a town without a word. Every room kind is checked for furniture and a
  colour now.

## 1.4.4

- **Lamps and pot plants stand on something that reaches them**
  (`knoxbuild/layout.py`). A small piece is drawn with its base part-way up its
  tile and whatever it stands on has to reach that high: a lamp's base is 153
  pixels down a 256-pixel tile and a pot plant's 151, but a coffee table's top
  edge is at 172 — so both hung a quarter of a tile above the table put under
  them. 94% of them were in the air. A bedside chest tops out at 97 and a
  counter at 125; Knox County stands 180 of its 270 table lamps on
  `furniture_storage_01` and not one on a low table. A chest goes under them
  instead, and a low table already on the tile is swapped for one rather than
  stacked with it.

- **A house you walk round, not through** (`knoxbuild/layout.py`). Every room
  opened onto every room it touched: the commonest door in a generated town was
  one bedroom into the next, and 56% of doors joined two rooms you should not
  have to cross. An upstairs had no circulation at all, because only a lift or
  stair core was ever made a hall. The room the stairs arrive in is the landing
  now, and a floor gets one more hall per five rooms until the rest all open
  onto circulation. A door between two private rooms is priced dearly enough
  that the plan takes any other way round, bar the pairs a real house has — a
  bathroom off a bedroom, and the kitchen, dining and living rooms. 56% down to
  2%, with no room sealed off and corner doors unchanged at 0.05%.

- **Bathrooms the size of bathrooms** (`knoxbuild/layout.py`). A floor is cut
  into rooms of one target size and the bathroom then takes the smallest of
  them, so it came out at 13.7 m² — a bathroom the size of a bedroom, and the
  reason bathrooms measured 7.4 pieces per 10 m² against Knox County's 12.6.
  One region on a house floor now gives up a corner to a small room first, in
  two cuts because a corner taken out of a rectangle leaves an L. Bathrooms
  13.1 m² down to 10.0 with the same fittings in them; what is left of the
  corner is a closet or a box room, which is what sits beside a bathroom in
  the game's houses too. The smallest room a wall can enclose is 3×3, so 9 m²
  is as near the game's 6.5 as whole tiles allow.

- **A table and chairs in the kitchen** (`knoxbuild/layout.py`). Every piece
  of a centre group needs its own clear block with a tile of aisle all round
  it, so in a kitchen four tiles across nothing but the bare table ever fitted:
  one kitchen in eight had a table and there were 0.17 chairs in one, against
  the game's 0.52 and 1.10. A table on its own is the last arrangement tried,
  and chairs go on after the group is down, tucked against the table rather
  than given an aisle each. Tables in 36% of kitchens, 0.70 chairs each, and a
  mat under the table where there is room for one.

- **A light by the front door** (`knoxbuild/yards.py`). Knox County hangs one
  outside 92% of its houses; generated ones had 1%, which is most of why a
  street of them reads as unfinished from outside. One goes on the wall beside
  every front door, on the slab the stoop already lays. Which sprite belongs on
  which wall was read off the vanilla map rather than guessed — for every
  outdoor light standing outside a house with house tiles on exactly one side,
  that side — and the five sets used came back 96–100% one-sided over 60 to 140
  sightings each. They are written as loose tiles, because they stand outside
  the building and a house's own `.tbx` stops at its footprint. The square a
  light stands on usually carries the house wall too, and WorldEd lays a
  cell's lots down in the order the project lists them — sorted by position,
  the light went down before the wall and the wall covered it. A lot can now
  ask to go last, which is where all 659 of Knox County's porch lights that
  share a square with a wall are written.

## 1.4.3.3

- **Maps stop drifting east** (`knoxbuild/world.py`). Generating makes a new
  output folder every time, and every folder claimed its cells in the world for
  good, whether it was ever installed or not. So each map started further out
  than the last — 70, 98, 104, 110, 132, 159 on the PC this was found on — and
  the paper map is one grid counted from cell 0, so the town drew smaller and
  further into the corner of an empty world with every generation. Only
  installed maps hold a place now, and uninstalling one hands its cells back. A
  new map lands on 70,0 again, where the first one did.

- **A smoke test** (`tools/smoke_test.py`). The selftest is 200 checks and
  several minutes; this is the end-to-end path on its own — terrain, buildings,
  paper map, install — with the numbers printed rather than asserted, for
  checking a release in a minute.

## 1.4.3.2

- **More than one kind of sink** (`knoxbuild/catalog.py`). Every kitchen in a
  town had the same steel double sink and every bathroom the same white
  basin, which is what reads as institutional; the game's own map spreads
  across nine sets. Three more are added, and the facing of every tile was
  read off the vanilla map rather than guessed — for each sink standing
  against exactly one wall of a room, which wall that was. The two sets
  already here came back exactly as written, which is what makes the rest of
  it trustworthy. The pedestal basins are left out: they only ever answer
  north and west, so they have two sprites, not four.

- **Not every room has a picture in it** (`knoxbuild/layout.py`). Pictures and
  mirrors are on nearly every room's list and, unlike everything else, they
  repeat as the list grows with the floor, so almost every room had one or
  two and wall art came to 11.8% of everything in a house. One per room at
  most, and only about half of rooms get one: 1.25 per room down to 0.60,
  6.6% of the furniture. Corridors hang one every third wall slot rather
  than on every one.

- **Furniture no longer faces the wrong way** (`knoxbuild/layout.py`). A piece
  with only north and west sprites, stood against a south or east wall, is
  drawn with its north sprite on the far edge of the tile: a corkboard hangs
  a tile into the room, a rack faces its own back. Which pieces that applies
  to was a list kept by hand, so anything added later was quietly wrong —
  1,076 of them over 200 houses, corkboards and bedside tables worst. It is
  worked out from the catalogue now, so a new piece cannot get it wrong.

- **A shelf is whatever that room would really have** (`knoxbuild/layout.py`).
  One generic wooden shelf was on nearly every room's list and was always the
  same sprite, which made it the third commonest object in a town at 5.9% of
  all furniture. The room picks now: bookshelves in living rooms, bedrooms,
  studies and libraries, a shelf or a chest of drawers in bathrooms, wire
  racking and crates only in storerooms, garages and works. The wooden shelf
  is 3.5%, nobody has a warehouse rack in their bathroom, and a wall cabinet
  hangs over a kitchen counter rather than standing on a bare wall.

## 1.4.3

- **Every map now ships what a dedicated server needs**
  (`tools/make_map_mod.py`). A map mod is enough for one player; a server
  needs three things the mod folder cannot tell it, so they are written out
  with this map's real names: `SERVER SETUP.txt` with the exact `Mods=` and
  `Map=` lines, and `server/<map>_spawnregions.lua` ready to copy into
  `Zomboid/Server/`. Without the spawn region players start in Muldraugh
  rather than on the map.

- **Both notes say to add the map before the world exists.** A world is
  written cell by cell as players walk into it, from whatever map was loaded
  at the time, so a map added or changed afterwards leaves old cells beside
  new ones that do not match — which surfaces later as unexplained failures
  rather than an error. Installing now also reports the saves already on the
  PC, so the choice is in front of you at the moment it matters.

- **The server notes cover what actually goes wrong.** A KnoxMap map is not
  on the Workshop, so nothing fetches it for players — every one of them
  needs the same folder, and a player without it falls through the world
  where the map should be. A map built with Erika's Tiles says the server and
  the players need that mod too, with the `Mods=` and `WorkshopItems=` lines
  to match. Map folder names are case sensitive on the Linux servers most
  people rent. There is a short list of symptoms and their causes at the end.

## 1.4.2

- **The map compiler uses its own Qt plugins on Linux, not the machine's**
  (`knoxpaths.py`, `worlded-linux.yml`). Loading the right Qt libraries was
  only half of it: Qt looks for its plugins under the prefix it was compiled
  with, so on Ubuntu 24.04 the bundled Qt 5.15.3 read
  `/usr/lib/x86_64-linux-gnu/qt5/plugins`, whose `libqsvg.so` pulled the
  system's Qt 5.15.13 in behind it and Qt aborted. `QT_PLUGIN_PATH` cannot
  settle that, because a plugin found through the built-in prefix is loaded
  before the environment is consulted. A `qt.conf` beside the compiler
  replaces the prefix itself, which is the first thing Qt reads. Written on
  setup, so an install that already exists is fixed without a reinstall.
  Reported with the diagnosis by a player on Ubuntu 24.04.5.

- **glib and harfbuzz are left to the machine.** Every desktop has them, and
  the bundled copies were older than the system GTK they ended up beside,
  which failed on `g_dir_unref` and `hb_ot_color_has_paint`.

- **Corridors and stair halls are dressed, not blank** (`knoxbuild/layout.py`).
  Nothing may stand in a corridor — a flat's front door and the only way past
  the flight both run through it — so ours carried one picture every third
  slot and nothing else, 1.6 pieces per 10 m² against Knox County's 7.1. The
  walls now take pictures, mirrors and a corkboard along their inside faces,
  and rugs go on the floor, which is the one thing you can walk over. 1.6 →
  6.8 per 10 m². Most of the facade is left clear so the windows keep their
  columns up the front of the building.

- **The map compiler now loads its own Qt on Linux, whatever
  `LD_LIBRARY_PATH` says** (`knoxpaths.py`, `worlded-linux.yml`). The bundled
  binaries recorded their library folder as DT_RUNPATH, which the loader
  searches *after* `LD_LIBRARY_PATH` — and Steam, Proton and several desktops
  export one with a system Qt on it. That Qt was found first and Qt aborted
  before WorldEd ran a line: *Cannot mix incompatible Qt library (5.15.13)
  with this library (5.15.3)*. Putting the bundled folder at the front of
  `LD_LIBRARY_PATH` was not enough, because nothing done at run time outranks
  what the loader read before starting.

  The tag is now DT_RPATH, which is searched first. Future builds are made
  that way (`patchelf --force-rpath`); an install that already exists is
  converted in place the first time it is checked, so it heals itself without
  a reinstall. A folder on `LD_LIBRARY_PATH` carrying a Qt of its own is also
  dropped for the compiler, and an inherited `QT_PLUGIN_PATH` is ignored when
  there are no bundled plugins to point at.

- **Doors no longer sit on a wall corner, where the game draws neither door
  nor wall** (`knoxbuild/layout.py`). A tile carrying both a west and a north
  wall is one corner piece, and a door on one comes out as blank wall — a
  doorway that will not open. On a built town map 989 doors of 57,357 were on
  one, spread over 741 buildings. A stuck door now moves to a clean wall the
  room shares with some other neighbour, not just to the same boundary, and
  every move is checked so nothing is shut off and a flat keeps exactly one
  front door. 1.69% of doors → 0.057%, and `audit_layouts.py` fails if the
  rate climbs back.

- **A busy Overpass server no longer loses the map** (`generator/osm.py`). One
  tile failing threw the whole download away uncached, so a town that fetched
  forty tiles and missed one started again from nothing. The tiles that
  arrived are kept and only the ones that did not are asked for again. A tile
  nothing answered in time is also quartered and retried, as a tile the server
  refuses outright already was — bounded, so a dropped connection costs eight
  requests rather than sixty-four. Added `overpass.osm.ch` as a fourth
  endpoint, and the failure now says how many tiles were missing and what to
  do about it.

- **Furniture is cleared out of the way of doorways** (`knoxbuild/layout.py`).
  Rooms were furnished one at a time, so a shelf could land in the only
  doorway and a counter could span the only way through. The plan was always
  connected; the furnished building was not. Over 400 buildings, 272 had at
  least one room nobody could walk into and 3,030 rooms of 34,331 were sealed
  off. Now none, for 0.42% of the furniture.

- **A big two-storey building is flats, not one enormous house**
  (`knoxbuild/build.py`). A floor count of two used to settle it whatever the
  footprint, so a terraced row came out as a single dwelling: on a 23x19
  building, 43 rooms with 24 bedrooms, two bathrooms and one kitchen. Two
  storeys says nothing on its own — a terrace is two and so is a bungalow
  with an attic — so the footprint decides, as it already did for a building
  with no floor count at all. The same building now lays out as eight flats
  with a kitchen, a bathroom and a living room each. One storey is still a
  house at any size, three or more is still flats, and `building=house` is
  still believed.

- **Paper map outlines are checked again after they are rounded to whole
  tiles** (`knoxbuild/worldmap_bin.py`). Collapsed and self-crossing polygons
  are repaired where they can be and dropped where they cannot, instead of
  being written out. They were crashing the world map when it was zoomed out
  over a dense area. Measured on two built maps: 21 bad outlines and 15 bad
  outlines, now none.

- **`KnoxMapGunCache.lua` checks an argument's type before calling a method on
  it.** Stops the repeated "Tried to call nil" in the game's log.

## 1.4.1

- **KnoxMap.exe is built with MSVC** (`win/build_launcher.ps1`, on a Windows
  runner) instead of mingw-w64, and is no longer stripped. Drops the two
  things antivirus scores a 30 KB two-`CreateProcessW` binary on: the mingw
  toolchain and a missing symbol table. `win/build_launcher.sh` still builds
  the identical binary with mingw on Linux and CI still checks it, so what
  ships is reproducible without Visual Studio. Not a substitute for signing.
  v1.4's zip shipped the mingw build; this is the first release with the
  MSVC one.

- **PZWorldEd runs on a Windows desktop of its own** (`CreateDesktopW`,
  `STARTUPINFOW.lpDesktop`, in `tools/compile_map.py`). Qt's windows and the
  Generate Lots dialogs cannot be composited onto the screen at all, so
  compiling no longer flashes windows over whatever is in front. A watcher
  thread copies anything titled error, warning or exception - and anything
  still open after a minute - back to the real desktop as a message box, so
  a compiler that is genuinely stuck is still visible.

- **Setup.bat fetches Python with `curl`, `certutil` and `tar`** instead of a
  PowerShell one-liner. Same URL, same SHA-256 check, same private copy under
  `.python`. Kaspersky flagged the PowerShell form; these are stock Windows
  tools and are not flagged.

- **Added `<game>/projectzomboid/media` to the game folder search**
  (`knoxpaths.py`). Linux installs that nest the media folder a level deeper
  were refused as "no game found". Checked in `tools/selftest.py`.

- **Removed `btn-small` from the pipeline Stop buttons**, which sat shorter
  than the Build and Compile buttons beside them.

- **Releases publish from a tag with or without the `v`, and from a release
  drafted by hand on GitHub** (`release: published`). `1.4.1` was tagged
  without the `v`, so `release.yml` never ran, the release carried no files,
  and a release with no files is invisible to the in-app updater - there is
  nothing for it to download. `release.yml` now also refuses a tag the
  changelog does not head, because the app reads its version from that
  heading and would otherwise offer the same update for ever.

## 1.4

- **The size limits are advice now, not a wall.** Draw too big an area and
  KnoxMap used to grey the **Generate map** button out and answer the request
  with an error: over 400 km², over 9,000 tiles a side, or more memory than
  the PC had free. Somebody who wanted a whole city could not have one at
  all, whatever their machine.

  Every one of those is a warning now and the button stays lit. The panel says
  what the area will cost — the tiles, the gigabytes of ground and greenery
  held at once, how many OpenStreetMap queries — and adds that raising metres
  per tile is the cheapest fix, because 2 m a tile is a quarter of the memory
  of 1 m. Then it gets out of the way. Landmark lookup is the same: over
  40 km² it is slow, so it says so instead of refusing.

  A limit that says no is worth having only when the thing behind it cannot be
  done. These can be done; what they cost is the mapper's to spend.

  What is still refused is a scale that is not a scale — zero, a negative, or
  something absurd — because dividing the world by nothing is not a map
  anybody asked for.

  And if a map really is too big, it now fails like a grown-up. Running out of
  memory mid-render used to be a traceback; it says how much the map needed,
  at what size, that raising the scale is the fix, and that everything
  downloaded is kept so a second attempt starts from the data already on disk.

- **The buildings OpenStreetMap has not got.** A new setting under *Fine
  tuning*: **Fill gaps from Overture**. OpenStreetMap is drawn by people, so
  how much of a town is on it depends on who lives there and whether anyone
  has traced it. Generate a German town and every building is there; generate
  one in plenty of the rest of the world and you get the high street, a
  school, and empty land where the other two thirds of the town is.

  [Overture Maps](https://overturemaps.org) publishes a buildings theme that
  is OpenStreetMap first and machine-detected roofprints second, under the
  same ODbL licence. Turned on, every building Overture has that OSM does not
  is added before anything else runs, so the ground, the gardens, the street
  angle and the .tbx all treat it exactly as they treat a mapped one.

  Measured over the same size of box, on two real towns:

  | | OSM has | Overture adds | median size of the new ones |
  |---|---|---|---|
  | Gifhorn, Germany | 1,962 | **60** (3%) | 38 m² — sheds and garages |
  | Ürgüp, Turkey | 473 | **761** (62%) | 87 m² — houses |

  So it is **off by default**. Where OSM is complete it adds sheds and costs a
  few minutes; where OSM is thin it nearly trebles the town. You can see which
  case you are in from the preview before you turn it on.

  Overture's `class` is OpenStreetMap's own building values — house,
  apartments, barn, church — so where it has one the building arrives already
  classified. The machine-found ones have none and arrive as plain
  footprints, which is what they are; the generator reads the land around
  them for the rest, as it does for any untagged building.

  It needs DuckDB, because the data is GeoParquet on S3 and there is no
  bounding-box API for it. That is not a small install, so it is optional and
  listed under the optional extras with what to type. Everything else works
  without it. One fetch takes two to three minutes, nearly all of it spent
  finding which of Overture's files cover your box, so the answer is kept
  beside the map like the Overpass one — and a map that has been fetched once
  re-renders with no DuckDB at all, on any PC, including one you hand the
  folder to.

  A map built this way credits Overture in its `ATTRIBUTION.txt` alongside
  OpenStreetMap, which ODbL asks for; one built without it is unchanged.

  This does not replace the houses KnoxMap already invents from OSM's own
  address points — those are the homes somebody numbered but never drew, 22
  of them in Gifhorn and 20 in Ürgüp, and they are still filled in afterwards
  wherever nothing stands.

## 1.3.9.2

- **Floating windows, and walls with holes beside them.** Reported on a
  generated town: windows all along a wall, each one hanging in a gap you
  could see straight through.

  BuildingEd draws a tile that carries both a west and a north wall as *one*
  corner piece. Put a window on that tile and it becomes a window facing one
  way, and the other half of the corner is not drawn at all. KnoxMap has
  always known this and blocked it - but it asked `_facade_runs`, which only
  knows the outside of the building, so the corner where a *room's* wall
  arrives at the facade on the same tile was never blocked. That is almost
  all of them. Counted over the two city maps sitting in `output/`: **7,684
  windows on such corners across 5,311 buildings**, 37% of every building
  affected. Not one of them was the case the old guard covered.

  Room walls now count as walls. On the same buildings rebuilt, 241 bad
  windows became 0, for five per cent fewer windows overall.

  Doors land on those corners too and break them the same way, and a door
  cannot simply be dropped - the room behind it may have no other way in. A
  door on a corner now moves to the nearest tile of the same boundary: the
  same two rooms either side, so nothing is shut in. Sliding along its own
  wall was not enough, because a stepped diagonal side is a wall one or two
  tiles long with nowhere to slide to; it looks at the whole boundary
  instead. Where every tile of that boundary is a corner too, the door stays
  where it is, because a broken corner beats a room nobody can enter.

  This is why it showed up on a town and not on Knox County: the corners come
  from stepped diagonal walls, and a building only steps its walls when it is
  turned more than *Square up buildings* degrees from the grid - which is
  most of them on a real map of a real place.

- **Compile failed on Linux with a Qt no-one asked for.** Reported from Linux
  Mint: every compile died on the first batch of cells with

      WorldEd failed on cells 0,0..3,3 (exit -6): Cannot mix incompatible
      Qt library (5.15.13) with this library (5.15.3)

  The compiler built for Linux carries the exact Qt it was built against in
  `lib/` beside it, and the binary records that folder - but as DT_RUNPATH,
  which the loader searches *after* `LD_LIBRARY_PATH`. Steam and Proton both
  export that, so on a machine with its own Qt 5 installed the system's won,
  the program found a Qt it was not built against, and Qt killed it on the
  spot. Nothing to do with Python, the virtual environment or Wine: none of
  them are in a compile on 64-bit Linux.

  The bundled folder now goes on the *front* of `LD_LIBRARY_PATH`, ahead of
  whatever was already there, and the compile is held to the offscreen
  platform plugin rather than inheriting a desktop's `QT_QPA_PLATFORM` -
  only offscreen and minimal are shipped, so anything else could only fail.

  Setup also runs the compiler once now, straight after installing it, and
  says in words if it will not start. Finding that out in the seconds after
  setup beats finding it out after drawing a map and waiting through a
  build, and a compile that hits it anyway now explains itself instead of
  printing two version numbers.

- **One bad batch no longer throws away the whole compile.** Reported from a
  fourteen-hour run: batch 23 of 48 exited 1 after 849 seconds, and with it
  went the other 47. A batch is now tried three times - most of what goes
  wrong in WorldEd's lot export goes wrong once - and if it still will not go
  it is written down and stepped over so the rest of the town still compiles.

  What could not be done is named in the window, with **Compile the cells
  that failed** beside it to run just those rather than walking the whole map
  again. The step says the map has a hole in it until they are done, and says
  it again next time the map is opened, because by then nobody remembers
  which one it was. Nothing is deleted to retry: the compiler already redoes
  a batch that has cells missing.

  Failures that are about the machine rather than the batch still stop
  everything at once - a Qt that cannot start would fail all forty-eight the
  same way, and three attempts each is hours of the same abort.

- **Two compiles of one map can no longer run at once.** Reported as batches
  appearing out of order in the log. The batch loop has always been a plain
  sequential one, and it now proves it: every run carries an id on every log
  line so two runs in one log file can be told apart, the batch counter is
  checked against the one before it, and a project holds a lock for the
  length of a compile. Starting a second - from the window and the command
  line, say - is refused with what is already running rather than letting
  both write the same lots folder and the same `.pzw`. A lock left behind by
  a compile that crashed is cleared by the next one.

- **Hidden buttons were not hidden.** `.btn` sets `display`, which beats the
  browser's own rule for `[hidden]`, so every button meant to be out of the
  way was on screen anyway - Stop, most visibly, offered on a step that was
  not running. Also: opening a map left whatever the last compile had said
  sitting under the new one's Compile button.

- **True map generation, and what to do when you do not want it.** A new
  setting under *Fine tuning*. Left on - as it is by default - nothing
  changes: every address OpenStreetMap has is built where it is, at the size
  it really is.

  Turned off, the roads, rivers, woodland and terrain are still exactly as
  mapped, and only the housing changes. OSM draws a town at its real density,
  which at 2 m a tile is a street of five-by-four-tile houses standing
  shoulder to shoulder: accurate, and a row of one-room boxes to loot. So
  about half the ordinary houses are left out and the ones that stay grow
  into the gap. On a test town at 2 m a tile that turned 140 houses of one
  room each into 95 of four - the same street, in houses worth going into.

  Which houses go is a spacing rule rather than a coin toss: the larger house
  of a crowded pair survives, and a farmhouse with a field around it is never
  touched. It uses no random stream at all, so the same seed still gives the
  same town.

- **A police station the size of a police station.** With true map generation
  off, the buildings a town is known by - the station, the fire station, the
  school, the hospital, the supermarket - are never left out, are placed
  before the housing so the ground they need is still free, and are built at
  the size the game gives that kind of building rather than the size somebody
  traced. OSM decides that there is a police station here; what a police
  station is, is the game's business.

  A station mapped as its front office came out as 42 tiles - a hut with a
  desk in it - where the game's own is ten times that. It now grows to about
  220, the school to 1100, the hospital to 800, and stops short of whatever
  stands next to it rather than swallowing it.

  Buildings that only the land around them identifies are covered too: the
  huts on an army base and the wings of a hospital used to read as untagged
  houses and be thinned away with them, which on one test map took away the
  barracks the whole map's rifles were going to spawn in.

- **One rifle, guaranteed.** The M16 spawns from army and police loot and
  almost nowhere else, and a real town has no checkpoints in it and usually
  no gun shop, so a generated map could contain no container anywhere that
  could ever roll one. Every map now gets one, in the best place it actually
  has: an army building, else the police station, else a gun shop, else a
  house out on the edge of town, as the survivor who had it.

  It goes in the first container the game fills inside that building, once
  per map per save, and it ships with the map as `KnoxMapGunCache.lua`. It
  cannot be baked into the building: a `.tbx` holds walls, floors and
  furniture and no items at all, and what is in a container is rolled by the
  game the first time somebody walks in. Turn it off with *Guaranteed rifle*
  if you would rather the town stayed as peaceful as it really is.

## 1.3.9 rnd

- **The updater could not see a named release.** It matched a download by
  its filename, and the pattern had no room for a name in it, so
  `KnoxMap-v1.3.9-mc1-macos.tar.gz` looked like nothing at all - the macOS
  fix was on GitHub and no Mac was ever offered it. Fixed here, which means
  it works from this release on; 1.3.9 mc1 has to be downloaded by hand.

- **A picture of your map.** Once a map is compiled there is a *Draw a
  picture of it* button beside the download: the whole town, the middle of it
  close enough to see, and that same middle with the roofs off, which is how
  every room and everything in it becomes visible. They are drawn from the
  compiled cells the game itself loads, not from the terrain bitmap, so what
  you get is the map rather than an impression of it.

  `python tools/make_pictures.py output/<map>` does the same from a terminal,
  and takes `--box x,y,w,h`, `--no-roofs`, `--size` and `--scale` for a
  particular corner. The scale is chosen to suit the area, and a map too big
  to draw in one go is drawn from the middle out rather than asking for a
  canvas of several gigabytes.

## 1.3.9 mc1

*A macOS-only release. Windows and Linux are unchanged and stay on 1.3.9.*

- **A tutorial in the download.** `tutorial.txt` walks through it start to
  finish: what to have installed, running Setup, finding the game when it
  asks, choosing an area that will not blow the limit, the four buttons and
  what each one does, and what to do when a step will not run.

- **One system at a time.** A fix that only matters on one system is now
  released for that system alone - this one is macOS only, and Windows and
  Linux stay on 1.3.9 with nothing to download. KnoxMap only offers you an
  update that has a file for the PC you are on.

- **macOS could not find Project Zomboid.** On a Mac the game ships as an
  application bundle and keeps everything inside it, but KnoxMap only ever
  looked for `<ProjectZomboid>/media`. So Setup found the install, looked
  straight into it, and said "That folder has no media/texturepacks inside -
  try again" - including when you pasted the path by hand, because the path
  you pasted was the one being rejected.

  The game's artwork is now looked up in one place that knows about bundles,
  so a Mac install is found on its own, with nothing to paste. If it still
  asks, any folder that names the install is taken: the Steam library, the
  ProjectZomboid folder, the `.app`, anything inside it, or the media folder
  itself. An install folder Steam named something else is found too, and a
  folder you put under **Steam libraries** in the window counts even when it
  is the game rather than a library.

- **The editor was given a path it could not open.** The game folder written
  into `PZTools.ini` was always spelled the machine's way, but off Windows
  the editor runs under Wine and cannot open `/Users/somebody/...`. Without
  the game's tile definitions every window gets a small house-window hole cut
  in the wall, so a shop's floor-to-ceiling glass showed wall behind it. Each
  path is now written the way the editor in use will read it, and on a Mac it
  points inside the bundle where the media actually is.

## 1.3.9

- **Only KnoxMap counts as an update.** The map compiler is published from
  the same repository, and its tags are dates, so a compiler release could
  become GitHub's "latest" and the updater would read
  `worlded-cli-linux-20260909f` as version 20260909 and offer it to you. It
  now checks that a tag is a version before believing it.

- **Linux does not need Wine any more.** Setup now fetches a map compiler
  built for Linux - the same program, from the same source at the same
  commit, with the Qt it needs beside it - checks its fingerprint and puts it
  in `vendor/PZMappingTools/bin/`. Nothing to install, no Wine, and the
  compiler's own log lands in `logs/worlded/` where you can read it.

  Upstream publishes Windows binaries only and calls its own Linux build flow
  "intended" rather than tested, and it turned out not to compile: 20 copies
  of `QPolygonF({a, b})`, which GCC will not accept because two points in
  braces are as good a match for a rectangle's corners as for a list of
  points. `worlded/patch_worlded_linux.py` names the container, and the build
  is made and exercised on every push, with its source and licences published
  beside it.

  macOS, 32-bit and ARM still use the Windows build through Wine, and so does
  Linux if that download ever fails.

- **A compile that never ended on Linux.** WorldEd would die mid-compile and
  the window would carry on saying "compiling" for ever - nothing running,
  no error, and Stop did nothing either. KnoxMap was waiting for WorldEd's
  output to finish rather than for WorldEd, and off Windows the tools are
  started by `wine`, which hands their pipes to wineserver. wineserver
  outlives everything it runs, so the pipes never closed and the wait never
  returned; Stop was stuck on the same pipes.

  A batch now writes to files and is waited for by the process, which cannot
  get stuck that way on any system, and nothing waits without a deadline.
  Because `wine` is only a launcher and killing it leaves the program
  running, a batch is also given a process group of its own and the whole
  group is ended together - so Stop stops it, and a crashed WorldEd is
  reported as the error it is, with the path to its log.

- **Windows with no wall behind them.** A window in Project Zomboid is a
  frame and a pane of glass with nothing behind it: the hole it sits in is a
  tile of the wall's own, and there is one per window style. The wall lists
  KnoxMap was building named only the first, so every window that used any
  other style had no wall at all - you could see straight through the
  building, and walk through it.

  It showed up on the north and west face of every building and nowhere else,
  which is what made it look random: those are the two sides BuildingEd walls
  with the room's *interior* wall, and the interior wall lists were the ones
  missing their cut-outs. Compiled cells of a test town had 62 of 192
  windowed squares with no wall on them; now none of them do.

  Every wall in the catalogue now carries a cut-out for every window style,
  taken from the editor's own list, and falls back to the wall's single
  opening where the editor has no list either. Existing maps are rebuilt the
  next time you press Build.

## 1.3.8

- **`KnoxMap.exe`.** Windows downloads now carry a launcher you double-click
  instead of a batch file: it works in its own folder, runs setup the first
  time in a console you can watch, starts the window and gets out of the way.
  It carries KnoxMap's icon and version, and it exits as soon as the window
  is up so that an update is free to replace it. `KnoxMap.bat` is still
  there and still works, for anyone who would rather read what they are
  running. Windows will warn about an unsigned program the first time:
  **More info** then **Run anyway**.

  It is built with mingw-w64 and then *run* on a Windows runner before any
  release goes out - a folder with no environment must run Setup, and one
  with an environment must start the window, exit within a few seconds and
  leave its own file replaceable. None of that can be checked on the machine
  it is written on.

## 1.3.7

- **A town with no zombies in it.** The project told WorldEd where the zombie
  spawn map was by its bare file name, in the same block whose export folder
  had to be made absolute for exactly this reason — so WorldEd looked for it
  beside its own executable, found nothing, and baked every map with no
  zombies at all. Measured on the same map compiled both ways: sixteen
  chunkdata files and 23,054 bytes of zombie data with the fix, and none
  without it. Maps already made need Compile and Install again.
- **Walls you can see straight through.** A map built with Erika's Tiles
  said `require=\Erikas_Tiles` in its mod.info. No mod has that id — the id
  is `Erikas_Tiles`, with nothing in front of it — so the game neither
  insisted on the mod nor loaded it before the map, and every tile from it
  came out missing. One compiled cell of the test town names Erika's tiles
  276 times, which is how much of a building can simply not be there.
- **The version menu says what to do at the top**, with the Update or
  Restart button beside it, instead of under every release there has ever
  been. The version in the corner wears a dot when a newer one is out, and
  an amber one when it has downloaded and only a restart is left. (Thanks
  Pwnagee.)
- **Upgrading a map kept its settings.** The window sent none at all when it
  redid a map for a new release, so one drawn with Knox County roads, a tree
  density or a scale of its own came back with the defaults — and then saved
  them over the map's own.
- **A house from an address no longer sits on the road.** Mappers put an
  address point anywhere from the doorstep to the middle of the carriageway,
  and 1.3.6 built the house where the point was; a street of them read as a
  road that had gone missing. Each one is now pushed back off the nearest
  road until it is clear, and left out if it cannot be. How many houses came
  from addresses is in the map's info file and the log, so "it made none of
  mine" is a number.
- **Español and Türkçe**, in the language menu. Spanish came from a player -
  thank you. `lang/english.txt` is still the file to copy for any other.
- **A download per system**: `KnoxMap-v…-windows.zip`,
  `…-linux.tar.gz`, `…-macos.tar.gz`. The tarballs keep the executable bit
  a zip cannot, so `./setup.sh` runs straight out of one, and each carries
  only the launchers for its own system. The in-app updater takes the file
  built for the PC it is running on, and older releases still install.

- **Linux and macOS.** `./setup.sh` once, `./knoxmap.sh` after that. Drawing
  the terrain, the buildings, the paper map and installing the mod are all
  Python and need nothing extra; Compile runs the map tools — Windows
  programs — through Wine, which a PC playing Project Zomboid through Proton
  already has. Without Wine every other step still works and the window says
  so, and you can finish a map by hand in WorldEd. `KNOXMAP_WINE` points at a
  particular build; a native build of the tools, dropped in
  `vendor/PZMappingTools/bin` without the `.exe`, is run directly and left
  alone by setup. See [LINUX.md](LINUX.md).
- **A window, or your browser.** pywebview needs a desktop toolkit behind it
  that pip cannot install, so a Linux machine without one had no window at
  all. KnoxMap now checks before it serves and opens your browser instead —
  the same app, nothing missing. `KNOXMAP_BROWSER=1` forces that anywhere.
- Steam is found where each system keeps it: the two paths every
  distribution uses, Flatpak, Snap, macOS's Application Support, and
  libraries on a second disk under `/mnt`, `/media` and `/run/media`.
- The project the map tools read carries paths they can follow. Wine shows
  the filesystem as drive `Z:`, so a project saying its export folder was
  `/home/you/maps/town/tmx` named a folder WorldEd could not open; every
  path handed to the tools goes through `winepath` now, while KnoxMap keeps
  opening the real ones itself.
- The updater could not restart the app off Windows: it looked for the
  private Python in `Scripts/` and detached with flags only Windows has.

## 1.3.6

Everything in here works off tags OpenStreetMap uses the world over, so it
lands the same way on a town in Kentucky, in Australia or in Turkey.

- **A row of shops is a row of shops.** A parade, a strip mall or a terrace
  of houses is usually one outline on the map - the mapper drew the block,
  not the seven front doors in it - and it used to come out as one enormous
  shed with a single door. It is now cut into units of about a shop's
  frontage, each its own building standing wall to wall with the next, and
  the shops mapped inside the row are dealt out along it.
- **Loot in every container, however big the building.** The game caps how
  many containers in one room it will fill - for most household and office
  loot the limit is one, two or four - so a huge room had loot at one end and
  bare shelves at the other, which is why a big building "stopped spawning
  loot at some point". No room is bigger than about eleven tiles square any
  more, whatever the building is.
- **Police stations, libraries and fire stations** are laid out as what they
  are, with the game's own rooms: cells, lockers, an evidence store, an
  interrogation room and a gun store in a station; reading rooms in a
  library; the appliance bay and the gear store in a fire station. All three
  used to be an office block with a cupboard.
- **Graveyards have graves in them.** Headstones in rows with paths between,
  the odd wooden cross and now and then an angel - instead of a lawn with
  flowers on it.
- **Army bases exist.** `military=*` - armoury, barracks, hangar, checkpoint,
  training area - was not read at all, so an armoury came out as somebody's
  house. Bases are now fenced off with wire whether or not anyone drew the
  fence, and there are supply crates and drums on the apron.
- **Houses where the map only has an address.** In whole countries, and in
  most American suburbs, the houses are not drawn: what the survey left is
  one point per home with its number on it. Those streets used to be roads
  through empty grass; each address now gets a house.
- **Open country is not a bowling green.** Ground nobody mapped had not one
  tree on it. Trees and scrub are now scattered over open grass, in thickets
  and clearings rather than evenly - and never over farmland, which stays a
  field.
- **Turn the map** by hand: a new setting, in degrees, on top of Straighten
  streets, for a city where the automatic angle picks the wrong grid.
- **Two KnoxMap maps can be installed at once.** Every map used to be built
  at the same place in the world, so a second one claimed the same cells as
  the first and the game fell over on the way in. Each map now takes the
  first free run of cells beside the ones already there; the first map on a
  PC does not move.
- Installing clears the old map out of the mod folder first. A map rebuilt
  smaller used to ship its old cells alongside the new ones.

- **Stop**, on all three long steps. Generating, building and compiling take
  minutes, and the only way out of one was to close the window - which threw
  the drawn rectangle away with it. The button drops the job at the first
  place it can be dropped cleanly (between Overpass tiles, between buildings,
  inside a compile batch, which closes WorldEd down rather than waiting it
  out). The area, the settings and everything already made stay exactly as
  they were: press the step again and it starts over, and a stopped compile
  carries on from the cells it had finished.

Reported in #report-the-bugs:

- **The question marks on the pavement.** The litter rule named
  `trash_01_13`, `14` and `15`, which are blank squares in the sheet Build 42
  ships: the game logged "missing tile trash_01_14" and drew a question mark
  wherever litter fell. Those are gone, one of the three mailboxes was blank
  the same way, and Setup now checks every tile it writes into a rule against
  the artwork so this cannot come back. Run Setup again to take the fix.
- **Buildings with no door anywhere.** A building got exactly one, wherever
  it landed, so a church or a works a hundred metres round had one door
  somewhere along the back. They now get one about every thirty metres,
  spread along the walls, and rows of shops get one per unit.
- **Shopping malls repeating the same rack forty times.** Each aisle is drawn
  from a mix of fittings now, changes what it holds partway along, and the
  cross aisles are staggered, so a supermarket is not a grid of one shelf.
- **Dark shops.** The game hangs one ceiling light off each light switch, and
  a sales floor lit by the single switch beside its door was dark everywhere
  else. A big room gets a switch about every eight metres.
- **Zombies only inside the buildings.** Every zombie came from a building,
  so a town OpenStreetMap has the roads of but not the houses came out empty,
  and the streets between buildings were bare. Paved ground now carries its
  own few, in proportion to how much of it there is.
- Four of Erika's pictures were blank tiles and hung as nothing.
- A map big enough to need more memory than Project Zomboid gives itself gets
  a **HOW TO PLAY.txt** in its mod folder saying so, and how to raise it. A
  map that tears and then closes is usually this.
- The paper map's XML never ships without the binary the game actually reads.

## 1.3.5

- A version menu: click the version at the top of the window for every
  KnoxMap release on GitHub, with what is in each. The one you pick downloads,
  is checked against GitHub's fingerprint and goes in when KnoxMap restarts -
  including an older one, for when a new release breaks something. On an older
  version automatic updates stay off until you choose the newest again.
- **KnoxMap in your language**, from a text file. `lang/english.txt` lists
  every line the window says; copy it, name it after the language -
  `russian.txt`, `deutsch.txt` - translate the right of each `=`, and it
  appears in the menu at the top of the window. No code, no rebuild, and
  whatever is left in English stays English, so a half-finished file works.
  `python tools/make_lang_template.py` writes the English file again after an
  update.
- The download buttons work in the app window (GitHub issue #2). The window
  is not a browser and had nowhere to put a file, so clicking them did
  nothing at all; there they now save the file - making the zip when that is
  what was asked for - and show it in Explorer. In a browser they download as
  before.
- Big maps no longer die with "MemoryError" halfway through drawing. Setup
  now insists on a 64-bit Python - a 32-bit one can only use about 2 GB
  however much the PC has - and makes an environment built by a 32-bit Python
  again; the window lists 64-bit Python among the things setup checks. A map
  too big for the memory there is says so before it starts, with what it
  needs and what is free, and drawing the gardens takes a fraction of the
  memory it did.
- **Reset loot**, in the game: right-click the ground for "Reset loot" and
  pick this building or everything within 30 tiles, and those containers are
  emptied and filled again from their loot tables. A map installed again keeps
  the loot it rolled the first time otherwise, and the only cure was a new
  save. It asks first - anything stored in them is lost - and leaves vehicles,
  corpses and your own inventory alone. Single player only, and it comes with
  every map KnoxMap installs.
- **Your maps**, listed in the window: open one made earlier and build,
  compile or install it again without drawing it from scratch. A map an older
  release made says so - "This map was made with an earlier release. Do you
  want to upgrade?" - and **Upgrade** runs only the steps that release
  changed, usually just Install. Every step now records the version that ran
  it, so this gets more exact from here on.
- The in-game map holds up in a packed city centre: a map cell with more
  outlines than the game can index is simplified, and thinned if it has to
  be, instead of the map screen throwing them away as it drew them.
- Steam libraries are looked up once a minute rather than on every request,
  so a disconnected network drive cannot make the window slow.

## 1.3.4

- The in-game map (M) shows the roads, buildings and water, not just street
  names. Build 42 cannot read the paper map from worldmap.xml any more - every
  outline failed to load ("Error while parsing xml element: geometry" in
  console.txt) - and reads the binary worldmap.xml.bin the game's own maps
  ship instead. Install now writes it. Maps made before this only need
  **Install** again.

## 1.3.3

- Setup no longer fails when Steam still lists a library on a drive that is
  gone ("A device which does not exist was specified"); that library is
  skipped.
- Steam libraries are found on every drive, and you can name the drive or
  folder yourself: in Setup, or in the app under **Settings > Steam
  libraries**.
- Cars spawn. The parking spaces were in the WorldEd project but never
  reached the game, which reads them from objects.lua, and compiling did not
  write one; install writes it now. Install a map again to get its cars.
- Car parks are laid out in rows of parking spaces, and most house drives
  have a car on them.
- **Knox County roads** (under More settings): every road in straight runs
  along the tiles and on 45-degree diagonals, like the game's own map, with
  every building upright. The road network is straightened as a whole, so
  roads still meet where they met, and the buildings, parks and car parks
  move with the streets around them rather than standing in them.
- Petrol stations have a tarmac forecourt reaching the street with a row of
  Fossoil or Gas 2 Go pumps holding fuel, under the canopy where one is
  mapped; so does a station mapped only as a point.

## 1.3.2

- The version you are running is shown at the top of the window, in its
  title bar, and in the details an error copies for a bug report.

## 1.3.1

- A map is no longer stopped by one bad entry. Before compiling, KnoxMap checks
  the WorldEd project: anything past the edge of the map or its cell is moved
  where it belongs or left out, and a building file that is missing or broken is
  left out, all written to the log - instead of WorldEd refusing the whole map
  ("Could not open project", "invalid cell coordinates"). Maps made with older
  versions are repaired too, without building again.
- One building that cannot be laid out is left out, with the reason in the
  log, instead of stopping Build for the rest.
- A problem report includes WorldEd's own logs.

## 1.3

- KnoxMap updates itself: a new release downloads in the background, is checked
  against GitHub's fingerprint, and installs on restart, keeping your maps,
  logs, settings, Python and map tools. Setup and the Python packages are
  brought up to date only when a release changes them, and a map compiler
  setup installed is replaced when a release ships a new one. From 1.2.1 or
  earlier, download 1.3 by hand once; after that it is automatic.

## 1.2.1

- Fixed WorldEd refusing a map with "error reading world, invalid cell
  coordinates": a railing on a bridge along the map's bottom or right edge
  stood in a cell past the edge. Nothing in the project can name such a cell
  now. Maps made before this need **Build** again, then **Compile**.

## 1.2

- A proper error log: logs/knoxmap.log with a description of the PC, every step
  and every error in full; an id on each error in the app; WorldEd's output
  from every compile; a setup log; and a report zip to post in #bug-reports.
- The README's screenshot shows the current window.

## 1.1

**Fixes from the Discord**
- Errors come back as a message and a knoxmap_error.log, not "<!doctype is
  not valid JSON"; and the app runs in UTF-8, which fixes generating a map on
  Korean and Japanese Windows.
- Overpasses and flyovers on ramps, with railed decks on posts, and the roads
  underneath left whole; bridges over water laid square with railings.
- Arches, columns, statues and fountains from OpenStreetMap's monuments.
- Sinks, televisions, lamps and pot plants stand on a counter, cabinet or table;
  nothing blocks the two tiles in front of a door or the tile in front of a
  fridge, stove or wardrobe; a bed keeps floor at its foot.
- No window on the inside corner of a stepped diagonal wall, where it took half
  the wall with it.
- Small blocks of flats have bedrooms and bathrooms, not a living room for
  every flat.

## 1.0 (first release)

KnoxMap grows [Knoxify](https://github.com/arytek/knoxify)'s terrain generator
into a full pipeline, from a real place to an installed Project Zomboid Build 42
map.

**Choosing an area**
- Rectangle, polygon, circle and freehand lasso tools, and a search result's
  real boundary (a park, a district, a town). Only the shape is built; main
  roads and rivers run on past it.
- `?q=<place>&outline=1` opens the app straight to a place.

**Terrain**
- Streets at real widths, with pavements, kerbs and centre lines; the map turns
  so the main street grid runs along the tiles.
- Seas from OpenStreetMap coastlines, harbours and lakes from multipolygons,
  rivers with their bridges, canals, piers and railways.
- Parks, schoolyards, industrial yards, cemeteries, orchards, playgrounds,
  pools, fences, walls and hedges; dense city blocks paved.

**Buildings**
- Every building on its real footprint, turned to the grid, with rooms laid out
  for what it is: houses, blocks of flats with corridors and separate flats,
  shops, schools, churches, clinics, offices, factories and sheds.
- Real heights up to 30 storeys, borrowed from tagged neighbours where missing.
- Lifts in buildings of five storeys or more, working with the Elevators mod.
- Windows that suit the building: kind, size and spacing follow what it is
  and how tall (glass towers, shop fronts, tall panes on flats), with
  matching curtains or blinds. Window count is not a setting.
- A light switch in every room, clear staircases, roofs that follow the
  footprint, loot tables that match the room.

**In the game**
- The paper map (M) with real buildings, water, streets, street names and
  landmarks.
- Zombies spawned from an estimate of who lived and worked in each building,
  with a census and a one-second recount.
- Buildings are what they really are: the shops, restaurants, banks, offices,
  hotels and theatres OpenStreetMap maps inside them become the game's own
  rooms - a pizza place is a dining room and a pizza kitchen, a hotel's floors
  are guest rooms, a theatre is a foyer and an auditorium - so the loot fits.
- Shops fitted out like Knox County's: rows of shelving, fridges along the
  walls, a till by the door and a stockroom behind; offices with desks and
  filing cabinets; every flat with its own sofa, beds, wardrobes and kitchen.
- Restaurants, cafés and bars fitted out like the game's own: diner and pizzeria
  booth sets, tables with their chairs (against the wall in a narrow place), a
  counter across the back, and kitchens of steel counters, commercial ovens, a
  griddle and fryers. Narrow shops mix fridges with shelving; theatres have rows
  of seats. Army bases get the game's army storage rooms.
- *Square up buildings* setting: how far off the grid a building may be and
  still stand upright (15 degrees by default, 45 for every building).
- No windows, shop fronts or doors in walls shared with the building next door;
  stairs at the back of a shop, not in the middle of it.
- Uses Erika's Tiles when it is installed: glass shop fronts with glass doors
  and shop signs, drinks machines, posters and bookcases in shops, pictures,
  mirrors and plants in homes, and speed limit signs on the streets. Maps made
  with it require it.
- Spawn points inside homes across the town, and the map's landmarks as
  starting points in the Spawn Selector mod when it is installed.

**The app**
- One window: search, generate, build, compile, install. Setup.bat downloads
  the tools, extracts tiles from your own game and checks everything.
- No Python needed beforehand: setup fetches the official python.org build into
  the KnoxMap folder when the PC has none.
- A dark, plain window with a link to the Discord.
- Presets and fine tuning for zombies, living space, heights,
  woodland, parking and more.
- A patched, headless map compiler so compiling needs no clicks in WorldEd.

**Behind the scenes**
- Follows OpenStreetMap's tile, Nominatim and Overpass usage policies; credits
  OpenStreetMap in every map; ships the compiler with its GPL source. See
  [docs/LEGAL.md](docs/LEGAL.md).
- `tools/selftest.py` runs the whole pipeline offline, `tools/audit_layouts.py`
  stress-tests floor plans, and GitHub Actions runs both on every push.
