# Russia tile survey: what Project Russia Tiles holds beyond walls, doors and roofs

Step 8 of `docs/RUSSIA_OVERHAUL_PLAN.md`. Steps 9 to 13 (dachas, landmarks,
heating and transport, entrances, signs) can only use tiles that exist, so this
lists which ones do, which of them are checked present in the texture packs, and
which overhaul step could use them. Nothing here is copied from the mod; the
catalog (`knoxbuild/data/project_russia_catalog.json.gz`) stores sprite names
only, and the mod is read where the player has it.

## How it was checked

Source: the Steam Workshop copy of Project Russia Tiles (3832384016,
`projectrussia_tiles_b42`), read-only. Its 15 `.tiles` files define 603 sheets
(read with `tools/extract_tiles.read_tiles_bin`) and its 16 texture packs hold
about 690 sheets. Most of that is not Russian: the mod bundles asian-style,
Dylan's, SimonMD's, diederikv's and placeholder_perts' packs.

* **px** = sprites with real pixels in a pack. **def** = tiles with entries in a
  `.tiles` file. A sprite with pixels and no definition still draws, but blocks,
  lights and moves nothing (it has no `solid`, `Facing`, `HitByCar` and so on).
* "Present" in the tables below means px > 0, read from the pack itself, not
  from the definitions. Every sprite in a catalog role is present; the builder
  drops one that is not.
* Each sheet was extracted to a scratch folder and looked at on a contact sheet.
  Sheets marked *(by name)* were not looked at, only read from their definitions.
* Re-run it: `python tools/make_project_russia_catalog.py` rebuilds the catalog
  from the mod. `tests/test_project_russia_tiles.py` compares the committed data
  with a fresh build when the mod is installed, and checks the rest without it.

How the catalog holds the result, so a later step knows where to look (all in
`knoxbuild/catalog.py`):

| Table | Holds |
|---|---|
| `FURNITURE` roles `rus_woodpile_0`, `rus_woodpile_1` | placed like other furniture (four facings, checked against `Facing`) |
| `RUS_TABLETOP` (`rus_tv_rassvet`) | same shape, for something that stands on a surface |
| `RUS_SPECIAL_WALLS` (`kiosk`, `hut`, `sheet`, `church`, `white`) | wall sets in the shape of `RUS_EXTERIOR_WALLS` (W, N, NW, SE, window, door wall) |
| `RUS_FENCES` | 48 fence rows with the roles `knoxbuild.fences` reads (`west1 west2 north1 north2 nw post`) |
| `RUS_MOSAICS` | wall overlays split by edge (`N`, `W`) |
| `RUS_OBJECTS` | role -> sprites, for everything else below; which way a piece faces is not decoded |

## What the overhaul can use

### Steps 1 and 3: courtyard objects (found on the way, not asked for)

The plan's step 1 expected "a playground (swings, slide, sandpit)" to have no tile.
It does, in two places.

| Sheet | What it is | px / def | Catalog role |
|---|---|---|---|
| `MV_RUS_kids_park_playgrounds_01` | climbing frames and ladders, red and blue | 22 / 22 | `rus_playground_climber` |
| `MV_RUS_kids_park_playgrounds_02` | see-saws and spring riders | 24 / 24 | `rus_playground_seesaw` |
| `MV_RUS_kids_park_playgrounds_03` | swing frames with seats | 12 / 12 | `rus_playground_swing` |
| `MV_RUS_kids_park_playgrounds_05` | slides with towers, steps and ramps, wood and steel | 56 / 64 | `rus_playground_slide` |
| `MV_RUS_kids_park_playgrounds_06` | square sandpit in two colours | 8 / 8 | `rus_playground_sandpit` |
| `MV_RUS_kids_park_playgrounds_04`, `RUS_kids_park_playground_1` | low frames; a wooden climbing frame and slide. No definitions | 4 / 0, 14 / 0 | `rus_playground_frame` |
| `furniture_seating_loz` 0 to 7, 32 to 35 | park bench, two tiles wide (S 0-1, E 2-3, N 4-5, W 6-7; a second kind S, E at 32-35) | 36 / 12 | `rus_park_bench` |

The game has its own playground too (`location_community_park_01`, see the vanilla
list), which needs no mod and so works for every profile. A step that adds
playgrounds to the Russian courtyards would use these for the look and the
vanilla set as the fallback when the mod is off.

### Step 9: dachas and allotments

| Sheet | What it is | px / def | Catalog role |
|---|---|---|---|
| `walls_greenhouse_01` | glazed greenhouse walls with windows and doors, in brown and green frames | 77 / 77 | `rus_greenhouse_wall` |
| `roof_walls_greenhouse_01` | gable ends in white, brown and green boards and glass | 64 / 64 | `rus_greenhouse_gable` |
| `roofs_greenhouse_01` | glass roof panels in white, brown and green frames | 36 / 36 | `rus_greenhouse_roof` |
| `MV_RUS_village_hydroponic_ogorod_01` | polytunnel: arched cover and end doors | 47 / 48 | `rus_polytunnel` |
| `CLH_firewood` | firewood. 16 to 23 are the mod's movable woodpiles (W, N, E, S, two kinds) and draw as a low stack of split logs; 0, 1, 8 to 15, 24, 25 are tall piles with no definitions | 26 / 8 | `rus_woodpile_0`, `rus_woodpile_1`, `rus_firewood_pile` |
| `RUS_Pobednoe_1` | plywood and brown-board hut walls with windows and a door | 36 / 40 | `RUS_SPECIAL_WALLS["hut"]` (bases 0, 24) |
| `RUS_Walls_street_decor_01` | corrugated grey and blue sheet walls (shed, garage, kiosk) | 34 / 34 | `RUS_SPECIAL_WALLS["sheet"]` (bases 0, 16) |
| `MV_RUS_village_fence_high_01` | tall board fence in about eight colours (brown, green, navy, blue, red, teal, yellow, olive) | 112 / 112 | `RUS_FENCES` (16 rows) |
| `MV_RUS_village_fence_high_02` | tall picket and board fence, same colours | 112 / 128 | `RUS_FENCES` (16 rows) |
| `MV_RUS_village_fence_small_01` | low fence, same colours, no post | 112 / 80 | `RUS_FENCES` (16 rows) |

The greenhouse sheets and fences were not promised before; they exist. Not in
the mod, so a dacha takes them from the game: the raised bed and plantings
(vanilla `vegetation_farming_01`, 133 px) and drying racks (`vegetation_drying_01`,
148 px). A water barrel exists as "Rain Collector Barrel" in `RUS_Forest Survival_01`
(4 tiles), but the sheet name has a space in it, so it is not catalogued. No
compost heap, no banya (the only sauna stove is in SimonMD's `honeywood`, which
is a Western stove) and no small timber hut sheet; `RUS_Pobednoe_1` and the
timber group of the existing catalog are the nearest.

Fence rows: the layout is the game's own `fencing_01` (+0/+1 west edge, +2/+3 north,
+4 corner, post at +5 to +7), checked against `WallW`/`WallN`/`HoppableW` and so
on, and 32 of the 48 rows have a post. Which row is which colour was read off the
contact sheet, not decoded. Gates exist (`MV_RUS_gate_fence_high_01`, `_02`,
`MV_RUS_village_gate_fence_high_01`, `_02`, `_small_01`, 300 to 430 px each, double
doors with open and closed leaves) but are not catalogued: their layout is not
the `gate_w`/`gate_n` pair `knoxbuild.fences` takes. Note too that `fences.py`
accepts custom fence tiles named `fencing_*` only, so using these rows needs that
check relaxed.

### Step 10: civic and Soviet landmarks

| Sheet | What it is | px / def | Catalog role |
|---|---|---|---|
| `statues_loz` 0, 1, 2 | a bust on a plinth, a tall stele, a round mosaic panel on a post | 20 / 19 | `rus_monument` |
| `RUS_Walls_mosaic_01` | 24 Soviet mosaic panels as wall overlays, 12 per edge | 24 / 24 | `RUS_MOSAICS` |
| `RUS_Church_01`, `RUS_Church_02`, `walls_church_loz` | cream church walls with arched windows and doors, a gilt cross, dark domes and roof pieces; icon panels and candle stands (`walls_church_loz`) | 66 / 40, 16 / 16, 40 / 45 | `rus_church`; `RUS_SPECIAL_WALLS["church"]` (base 32) |
| `graveyard_loz` | headstones, wooden crosses, wreaths, mounds | 64 / 64 | `rus_grave` |
| `RUS_SignCity` | blue and green direction signs in Cyrillic, "KARANTIN" boards, large dark roof letters | 84 / 80 | `rus_sign_direction` |
| `Dwalls_01` | white plaster wall set with window and door | 42 / 17 | `RUS_SPECIAL_WALLS["white"]` |
| `RUS_Kiosk01` | kiosk: wall set at base 36, windows and doors, plus shop-sign slivers | 44 / 8 | `RUS_SPECIAL_WALLS["kiosk"]` |

Not found anywhere: a Lenin statue as such (the bust is the nearest), an eternal
flame, a star-topped obelisk (the stele is the nearest), a tank or aircraft on a
pedestal, a house of culture or a kindergarten building. SimonMD's
`airplane_tiles_*` are wrecks. The roof letters in `RUS_SignCity` (113 to 123) and
`RUS_Airport` (a "MOSKVA" board) spell fixed place names, so they cannot carry a
town's own name. A church with onion domes is possible only as far as the dark
dome pieces in `RUS_Church_01` go; how they assemble was not worked out.
Typical-design schools and kindergartens would have to be built from the existing
wall and roof groups; the school furniture (`MV_RUS_school_*`, about 20 sheets of
desks, chairs and blackboards) is in the mod but not catalogued.

### Step 11: heating, power and transport

| Sheet | What it is | px / def | Catalog role |
|---|---|---|---|
| `MV_RUS_temperature_heating_radiator_pipes_01` | blue-grey pipes in pairs on low supports, straight and cornering. Named for radiator pipes: the only candidate for a heating run, no definitions | 16 / 0 | `rus_heating_pipe` |
| `RUS_Street_03` | round brick and concrete stacks in eight colours (chimneys) | 16 / 24 | `rus_chimney` |
| `RUS_industry_tube_01`, `RUS_Industry01` | brick pipe segments, concrete columns and guard rails | 25 / 0, 30 / 0 | `rus_industry_tube` |
| `RUS_reservoirs` | large grey tank walls and lids | 40 / 0 | `rus_tank` |
| `RUS_Street_LEP_01`, `RUS_Street_LEP_02` | wooden power poles, cross arms, wires and a pole-mounted transformer | 94 / 120, 50 / 56 | `rus_power_line` |
| `RUS_TP` | transformer-substation doors and walls | 76 / 60 | `rus_substation` |
| `RUS_Road_Stop_01` | bus stop: green shelter panels, roof, bench slats, blue bus signs, bin | 30 / 30 | `rus_bus_stop` |
| `RUS_russian_SVETOFOR` | traffic lights on poles | 8 / 8 | `rus_traffic_light` |
| `RUS_PDD_Predup` | warning signs, red-white chevron boards | 40 / 40 | `rus_road_warning_sign` |
| `Dbarrier` | stop and no-entry signs, bollards, hydrant, manhole, lamps, mail boxes, barriers, level-crossing booms. 56, 63, 64, 71 carry the barrier definitions | 61 / 4 | `rus_street_objects`, `rus_crossing_barrier` |
| `RUS_Street_01` | concrete blocks and rings, kerbs, tyres, skip, rubble, well head | 108 / 98 | `rus_street_clutter` |

Heating pipes at the height the plan describes (raised runs over roads) are not
in the mod; the pipes above are low. Not found: trams, trolleybuses and overhead
contact wires (the poles carry wires, but no tram or trolley sheet exists; the
nearest are the game's `industry_railroad_*` sheets and the mod's
`f_railroad_tracks_01_ddd`, 26 px, no definitions), water towers (the tank
pieces above are walls and lids) and pedestrian underpasses or footbridges
(`RUS_bridge_01` to `_04`, 55 to 101 px each, look like road bridges by name and were not looked at).
Power pylons other than poles and the boiler house need building from walls. Also
not catalogued: `RUS_Power_Station` (control desks, cabinets and turbine
casings, 56 px) and `RUS_WaterF` (four crates of bottled water).

### Step 12: entrances and block detail

| Sheet | What it is | px / def | Catalog role |
|---|---|---|---|
| `furniture_seating_loz` | park bench, see courtyard objects | 36 / 12 | `rus_park_bench` |
| `edit_ddd_RUS_decor_house_01` | lobby mail boxes | in the catalog already | `rus_mailboxes_blue`, `rus_mailboxes_green` |
| `appliances_rassvet_01` | Soviet television, four facings | 24 / 4 | `RUS_TABLETOP["rus_tv_rassvet"]` |

Seen but not catalogued: window gratings (`RUS_windows_house_gratings_01`, 32 / 32),
garbage chutes (`MV_RUS_apartments_garbage_chute_01` to `_03`), garage doors and
walls (`RUS_Doors_garage_01`, `_02`, `RUS_Walls_garage_01`, `garage_vorota_loz`,
`garage_walls_loz`: the garage-cooperative read of the plan's step 3), and apartment
number overlays (`aza_apartment_number_overlays`, 96 / 96, by name). Not found:
satellite dishes on facades (the only `Dish Satellite` is a ham-radio prop in
`appliances_com_01`), air-conditioner boxes, a notice board, an intercom, and bicycle
or pram storage. Vanilla has benches (`furniture_seating_outdoor_01`, 36 / 36, no
mod needed) and the mod's bus-stop bench slats are the only other.

### Step 13: signs and language

| Sheet | What it is | px / def | Catalog role |
|---|---|---|---|
| `D_signs` | shop fascias with Cyrillic lettering: PRODUKTY, SALYUT, APTEKA, UNIVERMAG, POCHTA, POLIKLINIKA, OBUV, MEBEL, TKANI, PIVO RYBA and others. Two faces per sign, in adjacent sprites | 128 / 18 | `rus_sign_shop` |
| `D_signs_2` | more of the same: OVOSHCHI, ATELE, PIROZHKI, MILITSIYA, TORTY | 48 / 0 | `rus_sign_shop` |
| `RUS_namesigns_01`, `RUS_namesigns_02` | street-name plates on a post, blue and white, lettered with real Russian towns' street names | 72 / 72 each | `rus_sign_street_name` |
| `RUS_namesigns_03`, `RUS_namesigns_04` | the same plates, lettered for Russia in general | 56 / 64, 50 / 64 | `rus_sign_street_name` |
| `RUS_SignCity` | direction signs, see step 10 | 84 / 80 | `rus_sign_direction` |

All lettering is baked into the art. So the game's font never comes into it: a
sign shows its Cyrillic as drawn, and the plan's worry about the game drawing
Cyrillic only matters for text written into name layers. It also means a map
cannot print its own street names on these plates; it can only choose a plate
from a fixed list (so a generic "street" or house plate, not "ul. Lenina").
`D_signs` has no definitions for 110 of its 128 sprites, and mixes in a few brand
logos (a sandwich chain at index 0, a car maker at 84 to 87), so the step that
uses it picks by index after looking. House-number plates were not found.

## The sheets named in the task

| Sheet | Found | Verdict |
|---|---|---|
| `greenhousetiledef` (4 sheets) | greenhouse walls, gables, roof and indoor plants | walls, gable, roof catalogued. The plants sheet, `vegetation_indoor_01`, and the radio sheet, `appliances_radio_01`, have the same names as the game's own, so they are not catalogued (see below) |
| `CLH_Firewoodtiledefinitions` | one sheet, `CLH_firewood`, 26 / 8 | catalogued |
| `dolgoprudnytiles` (12 sheets) | `D_signs` 128 / 18, `D_signs_2` 48 / 0, `Dbarrier` 61 / 4, `Dwalls_01` 42 / 17, `Dolgopa_01` 52 / 80 (dark billboards and ads), `Dsigns` 69 / 43 (posters and brand adverts), `Dmemes` 65 / 64 and `Gerb` 62 / 64 (framed pictures, flags), `Djapan` 46 / 43 (Japanese ads), `ng` 4 / 5 (one tree), `Dfloor` 0 / 8 and `Dolgopa_roadsigns_01` 0 / 32 (defined, in no pack) | `D_signs`, `D_signs_2`, `Dbarrier`, `Dwalls_01` catalogued; the rest left out |
| `tiledefinitionsrus`, `rus2` | `appliances_com_01` 127 / 88 (ham radios, walkie-talkies, a rifle prop), `appliances_radio_01` 20 / 16 (two radios, four facings each), `appliances_rassvet_01` 24 / 4 (a television) | the television only |
| `tkTiles_01` | `industry_tk_01`, 48 / 99: plain white walls with doors and windows, meant to be tinted | left out |
| `eyelesslone` (70 sheets) | `statues_loz`, `graveyard_loz`, `walls_church_loz`, `furniture_seating_loz` as above; fences (`fences_loz` 104 / 86, `fences_loz_2` 62 / 58, `fences_doors_loz` gates, 9 / 8), `garage_vorota_loz`, `trains_loz_1` to `_3`, `signs_loz` to `_3` (about 40 to 56 px each, no definitions), `custom_tiles_loz` (fancy oak furniture), the walls, roofs and windows the catalog already draws from | the four above catalogued; the others not looked at on a contact sheet *(by name)* |
| `placeholder_perts` (6 sheets) | `pert_grime_01`, `pert_walls_01`, `pert_walls_02`, `pert_walls_wallpaper_1` to `_3` | grime and wallpaper walls *(by name)*; not used |

## Vanilla finds (no mod needed, checked in `Tiles2x.pack`)

The generator already draws on the game's own sheets. These are the ones the
overhaul could add, and they work for every profile:

| Sheet | What | px / def |
|---|---|---|
| `location_community_park_01` | playground: swings, slides, sandpits, a fountain, park benches | 47 / 1 |
| `furniture_seating_outdoor_01` | benches and plastic chairs | 36 / 36 |
| `vegetation_drying_01` | drying racks with hung herbs and flowers | 148 / 24 |
| `vegetation_farming_01`, `_01b`, `_02` | garden beds, crops | 133 / 132 and more |
| `street_decoration_01` | stop signs, mail boxes, hydrants, manholes, newspaper boxes, bollards | 81 / 14 |
| `street_roadsigns_01` | warning and direction signs, in English | 37 / 36 |
| `trashcontainers_01` | wheelie bins and skips | 29 / 22 |
| `location_community_cemetary_01` | graves and crosses | 40 / 40 |
| `location_community_church_small_01` | church pieces | 258 / 16 |
| `industry_railroad_01` to `_05` | rails | 41 to 61 |

The mod's `RussianRetexture.pack` holds retextures of 39 of the game's own sheets
(road signs, shop signs, church, restaurants, bank, police). `street_roadsigns_01`
was extracted and is Cyrillic ("Мал", "Весто"); the rest were only read by name.
They carry the game's names, so with the mod on they replace the vanilla art in
the whole game, not only in a Russian map. That is a possible route to Cyrillic
on the game's own signs, but a map cannot require it without making the player's
every other map Russian too, so nothing in the catalog uses it.

## Left out, and the reasons

Everything looked at and not catalogued is in `REJECTED` in
`tools/make_project_russia_catalog.py`. The new entries: `Dsigns`, `Dmemes`, `Gerb`,
`Djapan` (adverts, pictures and brand logos), `ng`, `Dfloor`, `Dolgopa_roadsigns_01`,
`industry_tk_01`/`_02`, `RUS_ChesOil_01` (a Fossoil-style petrol shop front),
`appliances_com_01`, the transparent `MV_RUS_fence_high_01` and `RUS_fencing_01`
and `rus_fence_krest` (layouts other than the fence rows) and the two sheets whose
names the game shares.

## Things the next step must know

* **Two sheets share a name with the game's.** `vegetation_indoor_01` (the pot
  plants and a raised bed) and `appliances_radio_01` are also vanilla sheets. The
  catalog finds the mod's use in a compiled lot by sheet name
  (`catalog.uses_project_russia`), so listing either would make a vanilla map
  ask for the mod. A test now fails if any catalogued sheet's name appears in
  the other catalogs.
* **Greenhouse sheets live in two packs.** `greenhouse.pack` is 1x (64 by 128) and
  `greenhouse2x.pack` is 2x (128 by 256). Setup took the first pack in name order,
  the 1x one, which would have extracted the greenhouse at the wrong size. It now
  prefers a pack with `2x` in its name.
* **Setup extracts more.** The catalog's sheet list grew from 30 to 77, and Setup
  extracts every sheet in it whether or not a map uses it yet.
* **Pieces without definitions draw but do nothing.** Of the catalogued sheets,
  `D_signs_2`, `MV_RUS_kids_park_playgrounds_04`, `RUS_kids_park_playground_1`,
  `RUS_industry_tube_01`, `RUS_Industry01`, `RUS_reservoirs`,
  `MV_RUS_temperature_heating_radiator_pipes_01` and 110 sprites of `D_signs` have
  none: a step that needs a player to be blocked by a tank or a pipe must add the
  collision itself or leave it out.
* **Facings are not decoded for `RUS_OBJECTS`.** Playground pieces, swings and
  slides span several tiles in layouts the definitions do not describe (no
  `SpriteGridPos`). The first thing step 9 or 10 does with one is look at it.
* **No gameplay check was made.** Everything here is read from the files. Whether
  a piece looks right at map scale, or is the right height beside the game's own
  tiles, is for the step that places it.

## Corrections to the earlier notes

* The first spec said greenhouses and firewood had no tiles. They do (see step 9).
* `tools/make_project_russia_catalog.py` once rejected `Dwalls_01` as "empty in
  the pack". It holds 42 sprites, and base 0 is a complete white wall set; it is
  now catalogued.
* The plan's table lists `Dolgopa_roadsigns_01` and `Dfloor` among the useful
  sheets. Both are defined in the mod and held by no pack, so there is nothing to
  draw.

## Used for the entrances and courtyards (`knoxbuild/ru_courtyards.py`)

Looked at each sprite on a render before placing it.

* **Placed:** the park bench (`furniture_seating_loz`; S and N run along x, low x first,
  E and W along y with the higher sprite at the lower y), the lobby mailboxes
  (`rus_mailboxes_blue`, standing against the wall by a stair), the window gratings
  (`RUS_windows_house_gratings_01`: W/N pairs, wall overlays on the ground-floor windows), the
  see-saws and elephant spring riders of `MV_RUS_kids_park_playgrounds_02`. Without the mod:
  the game's benches, slides (`location_community_park_01` 16, 19, 31, 38), wheelie bins
  (`trashcontainers_01`) and drying racks (`vegetation_drying_01` 0, 1). The game's bench
  facings (`furniture_seating_outdoor_01` 0 to 7) are a guess from the sprites.
* **Not placed:** swings, slides with towers and climbers. Their pieces are several tiles
  drawn leaning across neighbours, and the game's swing is a three-tile set on two levels.
  `MV_RUS_kids_park_playgrounds_06`, called a sandpit above, is a four-quarter roundabout.
* **Not found:** apartment-number overlays (`aza_apartment_number_overlays` has no sprites in
  any pack), parked-car tiles, satellite dishes, air-conditioner boxes, notice boards,
  intercoms, bicycle storage. Garbage chutes and cellar hatches were not looked at.

## Interiors

Survey for the Russian interiors overhaul (`docs/superpowers/specs/2026-11-30-russian-interiors-design.md`,
section 4). Made with `python tools/survey_interior_roles.py <keywords>`, which lists the roles of
`FURNITURE` (about 918: vanilla, Erika's, Melos and the mod's), `RUS_FURNITURE`, `RUS_TABLETOP` and the
`FLOOR_*` constants whose name holds a keyword. Roles were searched by name; nothing here was rendered,
so a "found" means "a role or sheet with that name or note exists", not "looks right".
`RUS_INTERIOR_WALLS` holds 61 sets (all category `interior_walls`): `RUS_Interior_Walls_21/22/23`
(8 each), `edit_ddd_RUS_Walls_house` (8), `walls_interior_house_ddd_01` (10), `podjezd_walls_loz` (8),
`RUS_Walls_house_01` (3) and `RUS_Walls_house_02` (8). The floors are `FLOOR_CARPET_RED`, `_BLUE`,
`FLOOR_WOOD`, `FLOOR_TILE_PALE`, `_CHECK` and `FLOOR_LINO`.

### Items marked (S)

* **Wall carpet (flats):** not found, dropped. `rug`, `rug_small`, `rug_wide` and `shag_rug` are
  `FloorFurniture` (`floors_rugs_*`), so they lie on the floor. No role or sheet is a hanging carpet:
  `RUS_Walls_house_05` is "curtain and flag pieces", `Dmemes` and `Gerb` are framed pictures. A
  rug on the floor is the only stand-in. The plain bed's "rug on the wall" is dropped for the same reason.
* **Samovar (houses):** not found, dropped. Zero roles contain `samovar`; no sheet in the tables
  or `REJECTED` is a samovar.
* **Icon corner (houses):** not found, dropped. Zero roles contain `icon`. The only icons are the
  panels and candle stands of `walls_church_loz` (`rus_church`, `RUS_SPECIAL_WALLS["church"]`), which
  are church walls, not furniture. `poster_0` to `_7`, `painting` and the wall art stay as
  generic wall decoration.
* **Queue rail (shops):** not found, dropped. Zero roles contain `rail`, `barrier` or `rope`. The nearest
  are `industry_railroad_*` and the mod's guard rails in `RUS_Industry01` (`rus_industry_tube`), outdoors
  and without definitions.
* **Wall-panel finish (kitchens, halls):** found. `podjezd_walls_loz` (8 sets in `RUS_INTERIOR_WALLS`) is
  the stair-hall wall painted to shoulder height, as the catalog tool's comment says *(by name and
  comment, not rendered)*. No role has "panel" in its name; the finish is a wall set, not a piece.
* **Small bathroom tile:** found as wall tile, not yet in the catalog. `RUS_Walls_house_03` is "ceramic
  tile for bathrooms" (`REJECTED` in `tools/make_project_russia_catalog.py`, left out because it is not
  a wall set with doors and windows). Floors: `FLOOR_TILE_PALE` and `FLOOR_TILE_CHECK` exist and are
  vanilla. Task 3 or 4 must add `RUS_Walls_house_03` to the catalog if a tiled wall is wanted;
  otherwise only the floor is tiled.
* **Wallpaper (not marked (S), checked anyway):** `RUS_Interior_Walls_21`, `_22`, `_23` are the wallpaper
  sets (24 of the 61). No role holds `wallpaper`; it is a wall set. `placeholder_perts` has
  `pert_walls_wallpaper_1` to `_3`, unused and not looked at.

### Roles that exist and fit the per-type lists

Flats:
* Living room: `sofa`, `sofa_1` to `sofa_14`; `tv`, `rus_tv_rassvet` (tabletop); `wardrobe`, `wardrobe2`,
  `wardrobe_black`, `_oak`, `_pale`, `_tan` (stand-ins for a wall unit); `bookshelf`, `shelf`,
  `shelf_1`, `shelf_2`; `coffee_table`, `sidetable`, `armchair*`; `lamp`, `clock`, `mirror`,
  `mirror_small`, `radio`; floor `rug`, `rug_wide`. No `sofa_bed` and no `couch`.
* Kitchen: `stove`, `stove_alt`, `fridge`, `kitchen_sink`, `_dark`, `_steel`, `table`, `dining_table*`,
  `round_table`, `chair`, `bar_stool` (the only stool), `microwave`, `toaster`, `coffee_maker`,
  `wall_cabinet`, `rus_water_dispenser_0` to `_3`. No `stool` other than `bar_stool`.
* Bathroom: `bath`, `bath_mat`, `shower`, `toilet`, `sink`, `sink_cream`, `mirror`, `washer`, `hamper`.
  No shower curtain: zero roles contain `curtain`.
* Hall: `coat_rack`, `clothes_rack`, `clothes_rack_small`, `door_mat`, `dresser*`, `mirror`. No shoe rack:
  zero roles contain `shoe`; `metal_rack` or `shelf` stand in.
* Loggia: `crate`, `crate_top`, `box`, `box_battered`, `metal_rack`, `shelf`. No jar role (zero hits for
  `jar`); preserves would need a stand-in or be dropped. No `loggia` role (the balcony pass exists).
* Bedroom: `bed`, `bed_alt`, `bed_plain`, `double_bed*`, `bunk_bed`, `crib`, `nightstand`, `dresser*`.

Private houses and dachas:
* `rus_stove_iron_0`, `_1`, `_2` (the mod's iron stove), `rus_woodpile_0`, `_1` and `rus_firewood_pile`
  (objects), `table`, `chair`, `bed_plain`, `entrance_step`, `door_mat`. No bench role (zero hits for `bench`;
  `pew` and `rus_park_bench` are a church pew and an outdoor bench) and no samovar or icon (above).

Shops: `counter`, `counter_1` to `counter_7`, `shop_counter`, `shop_counter_red`, `shop_shelf`,
`_red`, `_white`, `_wood`, `shop_aisle*`, `shop_display*`, `shop_case`, `shop_fridge*`, `shop_freezer`,
`register`, `bar_counter`, `diner_counter`. No scale (zero hits for `scale`, `scales`).

Schools: `school_desk`, `desk`, `desk_dark`, `desk_long`, `desk_long_pale`, `chair`, `whiteboard`,
`corkboard`, `bookshelf`, `coat_rack`, `clock`. No blackboard (zero hits for `blackboard`; `whiteboard` is
the only board). No portrait role; `poster_0` to `_7`, `painting` and the wall art stand in.

Clinics: `pew` (the only seating that is not a chair or sofa; no bench role), `chair`, `desk`, `register`,
`sink_public`, `filing_cabinet*`, `FLOOR_TILE_PALE`. No registration-window role.

Offices: `desk`, `desk_dark`, `desk_long`, `office_chair`, `filing_cabinet`, `filing_cabinet_pale`, `plant`,
`erika_plant_*`, `melos_plant_*`. No wall-map role.

Garages: `metal_rack`, `shelf`, `crate`, `box_battered`, `gun_locker`. No workbench, pit cover or tyre
roles (zero hits for `workbench`, `pit`, `tyre`, `tire`); jars are missing (above).
