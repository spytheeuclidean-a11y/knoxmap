# Russia profile overhaul: plan

Status: plan, not started. Follows `docs/RUSSIA_PROFILE.md` (what was built:
tile track, materials, storeys, courtyards, private plots, garages) and
`docs/RUSSIA_PROFILE_PLAN.md`. That work made the Russian profile correct on
paper. This plan is about how it looks in the game.

## What the renders show

Read from the Magnitogorsk build's own renders (`output/Magnitogorsk/pictures/
town.png`, `close.png`), not yet from a play session. The owner has no specific
complaint, so this plan is about adding more, not repairing one thing: the
render-based findings set the order of steps 1 to 7, and steps 8 to 16 are new
content.

1. **The ground is empty.** Courtyards, the central square and the park are
   flat olive grass with a few paths and almost no trees, shrubs or objects.
   From the air the town reads as an airfield with slabs laid on it. Real
   micro-districts are the opposite: the space between blocks is full of
   poplars, birches, lilac hedges, playgrounds, benches, drying lines, parked
   cars and garage rows.
2. **The blocks are one thing.** Long slabs, pale cream, white and pastel,
   each a single flat colour with the same dark slate roof. No loggias or
   glazed balconies, no entrance canopies, no ground-floor shops, no panel
   seams, no colour banding. Five storeys of the same facade.
3. **The roofs.** The spec asked for flat bitumen on blocks; the render shows
   dark hipped-looking roofs. Check in-game whether they are flat and read
   wrong, or pitched by mistake.
4. **The roads** are wide and ragged-edged: multi-carriageway roads from OSM,
   with stepped kerbs. This is shared with every profile, so it comes last.
5. **The private sector** (top-left of `town.png`) is the closest to right:
   small plots, trees, fences. Its fences, outbuildings and roofs have not been
   inspected closely.
6. **Missing entirely:** kiosks, bus shelters, above-ground heating pipes,
   garage cooperatives as a read at street level, industrial character for the
   steelworks.

## Order of work

Each step is its own PR into `development`, built on Magnitogorsk (RU) and
checked against a before screenshot from the same camera. GB and default maps
must build byte-identically (`tools/regression_maps.py`) after each.

### 0. Reference and measurement (no code)

- Take a before set of screenshots (town, courtyard, private street, a block
  entrance) from fixed cameras on the current Magnitogorsk, so every later step
  has something to be compared with. No player input is needed for this.
- Collect 15 to 20 reference photos of Russian towns (a panel micro-district
  from street level, a courtyard, a private street, a garage row), kept in
  `docs/images/ru/`, as the target. Nothing is generated from them.
- Measure, from the downloaded OSM: tree count per courtyard hectare, share of
  untagged `building:levels`, slab length and depth, per series. Needs the
  Dolgoprudny and Tomsk downloads (needs the user's go-ahead).
- Settle which of the mod's tiles are worth using (see step 5).

### 1. Ground and greenery (largest effect, least risk)

The cheapest change that moves the whole look.
- Plant courtyards: trees on a loose grid with jitter, tall poplars and birches
  along pavements, lilac and caragana hedges against facades, 1 to 3 trees
  per 400 m² of courtyard. Uses the existing vegetation layer, with a `ru`
  tree mix (birch, poplar, pine, rowan) and no US species.
- Fill the open lawns: a path-lined square gets rows of trees along its paths;
  parks get a denser mix than courtyards.
- Courtyard objects: a playground (swings, slide, sandpit), benches by each
  stair, a drying-line frame, a bin enclosure, parked cars along the road
  edge. Reuse the placement used for GB front gardens and the dog-house/swing
  props in `knoxbuild/yards.py`.
- Keep the "no dense-block apron" rule so slabs still stand in grass.

Done when: `town.png` no longer reads as bare grass, and a courtyard from
`close.png`'s camera shows trees, a playground and parked cars.

### 2. Blocks: facade, roof and entrances

- Series by decade, not one pale colour: khrushchyovka (5 storeys, pale
  silicate brick or panel with seams), brezhnevka (9, panel with loggias),
  towers (12 to 16, panel with a darker band). Colour banding and a visible
  panel grid come from wall pieces, not paint.
- Loggias and glazed balconies on the street side of 9 and above, reusing the
  GB balcony strips (`balcony_strips`).
- An entrance at each stair section with a canopy and a step, and, where the
  OSM block is on a main street, a shop on the ground floor.
- Roofs: confirm flat vs pitched from step 0; flat with a parapet for blocks
  and a low gable for stalinkas.

Done when: two adjacent slabs from different series are told apart at a glance
and each stair has a visible door.

### 3. Private sector

- Inspect close up first. Likely work: tall solid fences read as walls from the
  air, so vary height and colour (green and brown sheet, blue wooden); painted
  window surrounds (nalichniki); a gate and wicket on every plot; the banya and
  woodpile in the yard (tile permitting); pitched roofs in slate, sheet and
  profile metal in mixed colours.
- Garage cooperatives read as a block of identical doors: check they do and
  that their access track is a dirt strip, not a road.

### 4. Street furniture and industry

- Kiosks and bus shelters at mapped stops, heating pipes crossing courtyards
  as raised pipe runs, lamp posts at Soviet spacing, advertising boards.
- Magnitogorsk is a steelworks town: industrial zones get chimneys, pipe racks
  and stockpiles. This depends on tiles; list what the vanilla and mod sets
  offer before promising any of it.

### 5. Project Russia tiles, used properly

- Today the mod walls are 86 to 89 percent of the Russian wall pool, picked
  without weights, and the "panel" group may include non-wall tiles. Audit the
  group, weight the pool by series and decade, and use the mod's doors, signs
  and street objects, not only its walls.
- Verify with Auto, On and Off builds side by side.

### 6. Storey tables, measured

Replace the plan's initial values (`RU_AREA_OVERRIDES`) with ones measured in
step 0. Small change in code, large in look: a district of identical five
storeys reads as a mistake.

### 7. Roads (shared with all profiles)

Smooth the stepped kerbs of wide roads, and narrow carriageways at the map
scale. Changes every profile's output, so it needs its own regression pass and
the user's say.

### 8. Catalog the rest of the mod

`knoxbuild/data/project_russia_catalog.json.gz` holds only the walls, doors,
roofs and nine furniture pieces. The mod's media folder has more that the
generator never uses. Surveyed from its `.tiles` files:

| Sheet | What it is | Use |
|---|---|---|
| `greenhousetiledef` | greenhouse walls, roof, indoor plants | greenhouses in private yards (the first spec marked these "no tiles"; they exist) |
| `CLH_Firewoodtiledefinitions` | firewood pile | woodpiles by houses and banyas (also marked "no tiles") |
| `dolgoprudnytiles` | Dolgopa walls, road signs, signs, barriers, a coat of arms, floor, an oil advert | road signs, barriers, shop and kiosk signs, civic buildings |
| `tiledefinitionsrus`, `rus2` | Soviet radios and appliances | flat interiors, shops |
| `tkTiles_01`, `eyelesslone`, `placeholder_perts` | not yet looked at | survey and decide |

This is a tool run and a short report (like `tools/make_project_russia_
catalog.py`); each later step then picks from the result. Tiles enter the
catalog only once checked present in the packs, as before.

### 9. Dachas and allotments

`landuse=allotments` and `garden` areas become dacha plots: a small timber hut,
a greenhouse (step 8), raised beds, a water barrel, a compost heap, a low
picket or wire fence and a gate. A dacha settlement is the other half of
Russian small-town life and is plain grass today.

### 10. Civic and Soviet landmarks

- Monuments: a WWII memorial with an obelisk and an eternal flame, a Lenin
  statue on a plinth in the main square, a tank or aircraft on a pedestal, from
  OSM `historic=memorial` and `monument` where mapped.
- Mosaics and murals on blank end walls of blocks, and roof lettering on a few
  buildings (a slogan, the town name), using the mod's sign sheets.
- A town sign on each entrance road.
- Typical-design public buildings: kindergartens with a fenced yard and small
  shelters, schools on an E or H plan with a sports ground, a house of culture
  with a columned front, a market, a polyclinic.
- Orthodox churches with onion domes and a bell tower if a dome tile exists,
  otherwise a plain church with a cross. Cemeteries as fenced plots with a
  small iron fence round each grave.

**Built (step 10, Russian maps with Project Russia Tiles only; without the mod
every one of these keeps the old output):**
- Churches: cream walls with arched windows (`RUS_Church_01` 0-3, 10, 11, 16, 19),
  and a gilt onion dome with a cross (`RUS_Church_01_040`) on top of the
  steeple's concrete shaft. A domed roof is *not* done: the dark dome pieces
  (`RUS_Church_01` 48 to 63) have no definitions and composited as slabs, not a dome.
- Cemeteries: `graveyard_loz` plots (stone or wooden cross, bed included) in the
  existing rows, each ringed by the vanilla black iron railing through
  `knoxbuild/fences.py` (dropped where a mapped fence crosses).
- Monuments: mapped statues and memorial stones become a bust or a mosaic panel
  on a post, and a stele (`statues_loz` 0 to 2). Nearest, not exact: no Lenin
  statue, eternal flame, star obelisk or tank exists. Obelisks stay blocks.
- Mosaics: one in four blocks of three storeys or more gets a six-tile mural
  (`RUS_Walls_mosaic_01`: two per edge, the west one reads in reverse) on a south
  or east face that has six squares in a row without window or door.
- Not done: direction signs (step 13's), and the typical-design civic buildings.
  A school or house of culture would need new footprints; buildings here follow
  the mapped outline, and the existing wall and roof groups give no E/H plan,
  sports ground or columned front.

### 11. Heating, power and transport

- Above-ground heating pipes in a raised run over roads and along courtyards,
  a boiler house with a tall chimney, small transformer substations, gas pipes
  at low height along facades.
- Trams, trolleybuses and overhead wires where OSM has them, tram tracks in the
  carriageway, level crossings with barriers, industrial railways in
  steelworks.
- Concrete bus shelters, pedestrian underpasses and footbridges, unpaved yard
  roads.
- Water towers and power pylons at their mapped places.

### 12. Entrances and block detail

- A bench by every entrance, a notice board, an intercom door, a coded metal
  door, the mod's mailboxes, bicycle and pram storage.
- Ground-floor flats with window grilles and a small fenced front garden
  (palisadnik); satellite dishes and air-conditioner boxes on facades; glazed
  loggias.
- A cellar hatch for each block's basement, and garage cellars.

### 13. Signs and language

- Cyrillic street, shop and place names where the OSM data has them, written
  into the map's name layers (the generator already writes `_places.json`).
- Street-name plates on corners, house-number plates on buildings, shop signs
  such as "Produkty" and "Apteka".
- Check how the game draws Cyrillic before committing. If it cannot, fall back
  to the Latin transliteration OSM often carries as `name:en`.

### 14. Interiors

The one thing the first spec put out of scope. Soviet flats: a carpet hung on
the living-room wall, a sideboard wall unit, a small kitchen with a stove, a
tiled bathroom, a pantry on the balcony, a radio on the shelf (step 8).
Houses: a Russian stove (the mod has three), a samovar, preserves in jars, a
cellar. This is a large step on its own and follows `ru` the way the GB
interiors do.

### 15. Loot and spawns

A Russian loot table: tinned stew, pickles, buckwheat, condensed milk, tea,
felt boots and fur hats, vodka, cigarettes, army surplus. Garages and cellars
hold tools and preserves, kiosks hold snacks and cigarettes. Every item name
must exist in the game or in a mod the map already requires; check before
listing.

### 16. Vehicles

Lada, UAZ, Gazelle and Moskvich spawns along yard roads and in garage
cooperatives, only if a vehicle mod is installed. The mod is declared in
`mod.info` only when used, like the tile mod.

## Suggested order

Steps 1 and 2 first, because they change the whole look. Then 8, which decides
what 9 to 16 can use. Then 3, 4 and 5 for the private sector, street furniture
and the mod's tiles; 9 and 10 as the most visible additions; 12 and 13 for
detail; 14 to 16 last, as the largest and the most dependent on the game and
other mods. 6 and 7 wait on the owner's go-ahead (downloading data, and
changing other profiles).

## Risks and open questions

- Greenery is the biggest lever and also the biggest risk to frame rate:
  trees are objects in the game. Cap density and check on the large
  Magnitogorsk map before settling numbers.
- No feature in steps 9 to 16 is promised until its tile or item is found in
  the survey (step 8) or the vanilla game. Courtyard objects such as a
  playground or drying line may have no tile at all.
- Steps 11, 15 and 16 depend on mods the player may not have; they run only
  when the mod is installed, as the tile track does.
- More objects per cell slow both the build and the game. Measure each step on
  the 100-cell Magnitogorsk map.
- The render-based findings are guesses until compared with the in-game look.

## What I need from the user

1. How far to go: steps 1 to 5, up to 13, or all sixteen.
2. A go-ahead to download Dolgoprudny and Tomsk for measurement (step 6).
3. Whether roads (step 7) may change every profile, or Russia only.
