# Russia profile overhaul: plan

Status: plan, not started. Follows `docs/RUSSIA_PROFILE.md` (what was built:
tile track, materials, storeys, courtyards, private plots, garages) and
`docs/RUSSIA_PROFILE_PLAN.md`. That work made the Russian profile correct on
paper. This plan is about how it looks in the game.

## What the renders show

Read from the Magnitogorsk build's own renders (`output/Magnitogorsk/pictures/
town.png`, `close.png`), not yet from a play session. Section 0 replaces these
guesses with the player's own screenshots.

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

- The player plays a short session on the current Magnitogorsk and sends
  screenshots of what looks wrong, in their own words. This overrides the list
  above wherever they disagree.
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

## Risks and open questions

- Greenery is the biggest lever and also the biggest risk to frame rate:
  trees are objects in the game. Cap density and check on the large Magnitogorsk
  map before settling numbers.
- Courtyard objects depend on tiles that exist in vanilla and the mod; the
  playground and drying line may have no tile. Section 1 starts with a list of
  what exists.
- Interiors (small Soviet flats) stay out of scope, as before.
- This plan is a guess at what is wrong until step 0 is done. Do step 0 first.

## What I need from the user

1. Screenshots of the current Magnitogorsk in game, and what bothers you most.
2. A go-ahead to download Dolgoprudny and Tomsk for measurement.
3. Whether roads (step 7) may change every profile, or Russia only.
