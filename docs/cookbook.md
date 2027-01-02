# Cookbook

The 24 materials that come with Patina, with the key trick of each and the trap it avoids. The recipes are in [presets/](../presets/): copy one and
change it. Each picture shows raking light, a lit ball, the colour alone, and the material repeated.

Below them, under [more tricks](#more-tricks), is what we learned from other materials.

Every recipe checks and renders without a warning (`tests/test_cookbook.py`). After changing one, make its picture again:
`PATINA_DEVICE=cpu python -m patina.cookbook_gen NAME`.

- [An old brick wall (chipped, spotted, smeared)](#an-old-brick-wall-chipped-spotted-smeared)
- [A clean red brick wall (two firings, thin joints)](#a-clean-red-brick-wall-two-firings-thin-joints)
- [A rustic brick wall (torn skin, iron spots)](#a-rustic-brick-wall-torn-skin-iron-spots)
- [A rough stone wall (broken stones that jut out of ragged mortar)](#a-rough-stone-wall-broken-stones-that-jut-out-of-ragged-mortar)
- [Weathered fence boards (grain figure, knots, silvered, nails)](#weathered-fence-boards-grain-figure-knots-silvered-nails)
- [Driftwood and wood chips (pieces that lie on each other)](#driftwood-and-wood-chips-pieces-that-lie-on-each-other)
- [Peeling paint on wood boards](#peeling-paint-on-wood-boards)
- [Old bark (ridges that fork and join, layered furrows, lichen)](#old-bark-ridges-that-fork-and-join-layered-furrows-lichen)
- [Denim (twill, thread by thread)](#denim-twill-thread-by-thread)
- [Jute net and sacking (loose yarn, stray hairs)](#jute-net-and-sacking-loose-yarn-stray-hairs)
- [Buttoned leather seat (cord between the buttons)](#buttoned-leather-seat-cord-between-the-buttons)
- [Soft leather folds](#soft-leather-folds)
- [Tarpaulin (folded cloth, sewn strips)](#tarpaulin-folded-cloth-sewn-strips)
- [Raw meat (long flat muscles, straight strands, fat and skin)](#raw-meat-long-flat-muscles-straight-strands-fat-and-skin)
- [Layered rock (ledges, silt, coarse grain)](#layered-rock-ledges-silt-coarse-grain)
- [Rocky ground with weeds and grass](#rocky-ground-with-weeds-and-grass)
- [Dried mud plates, each tilted and shaded its own way](#dried-mud-plates-each-tilted-and-shaded-its-own-way)
- [Scaling rust (crust over crust)](#scaling-rust-crust-over-crust)
- [Tread plate (checker plate)](#tread-plate-checker-plate)
- [Hammered copper with verdigris in the dents](#hammered-copper-with-verdigris-in-the-dents)
- [Fresh snow (soft, with frost needles and glitter)](#fresh-snow-soft-with-frost-needles-and-glitter)
- [Stained concrete (rain from the top edge, tie holes, a pour joint)](#stained-concrete-rain-from-the-top-edge-tie-holes-a-pour-joint)
- [An old asphalt road (stones, cracks, worn paint)](#an-old-asphalt-road-stones-cracks-worn-paint)
- [Terrazzo with a few fixed chip colours](#terrazzo-with-a-few-fixed-chip-colours)

## An old brick wall (chipped, spotted, smeared)

[presets/old_brick_wall.pat](../presets/old_brick_wall.pat)

![An old brick wall (chipped, spotted, smeared)](cookbook/old_brick_wall.png)

**Trick.** `bricks` lays the wall and its mortar in one; `variety=1` makes salvaged bricks from many houses, `smear` leaves mortar on their faces. The recipe only gives colours to its masks: smoke in `core`, pale stripes in `band`, melted iron in `spots`, fresh clay in `chip`, old mortar in `film`. `tile_random(b.piece)` gives each brick a number, and the `ramp` over it is flat in the middle and steep at both ends: most bricks are alike and one in twenty is burnt or pale. Soot and lime bloom come last and run over bricks and joints alike.

**Trap.** The same amount of difference from every brick to the next: real walls have many ordinary bricks and a few odd ones. Odd ones that are too bright: the eye finds them again in every repeat of the texture. Soot that stops at the border of a brick.

## A clean red brick wall (two firings, thin joints)

[presets/red_brick_wall.pat](../presets/red_brick_wall.pat)

![A clean red brick wall (two firings, thin joints)](cookbook/red_brick_wall.png)

**Trick.** The same recipe with little of everything: `variety=0.5`, hardly any `smear`, a narrow joint, struck a little hollow. Two factors that average 1, `mix(dark, pale, b.mottle)` and the same with `b.speck`, keep the clay from being one flat colour: patches of a few centimetres and single grains.

**Trap.** A new wall without any difference between its bricks: it reads as a plastic sheet. Even the cleanest scan has a few pale and overburnt ones.

## A rustic brick wall (torn skin, iron spots)

[presets/rustic_brick_wall.pat](../presets/rustic_brick_wall.pat)

![A rustic brick wall (torn skin, iron spots)](cookbook/rustic_brick_wall.png)

**Trick.** `torn=0.85` is the drag-faced brick: a wire pulled over the wet clay lifts its skin in scabs. `spots` are iron that melted in the kiln, most of them in the smoky middle, so the same places are darker in `core` and in `spots`. The joints lie back (`recess=0.55`) and keep their shadow.

**Trap.** Spots of one size, spread evenly: they come in groups, with ragged rims, many small and few large.

## A rough stone wall (broken stones that jut out of ragged mortar)

[presets/rough_stone_wall.pat](../presets/rough_stone_wall.pat)

![A rough stone wall (broken stones that jut out of ragged mortar)](cookbook/rough_stone_wall.png)

**Trick.** Three steps: which stone lies where (`masonry(style="rubble").id`), what the stones look like (`stone_faces`), what fills the gaps (`fill_joints`). Stone and mortar are two rough surfaces and the higher one shows, so the border is ragged without being drawn, mortar climbs onto low edges, and high stones throw their shadow into the joint. One `size` for faces, mortar and `relief` keeps the depth true to scale. `s.piece` gives every stone its own colour, `j.film` leaves lime on the faces beside the joints. To rebuild a wall from a photo, draw its stones as polygons in a `layout` and give that id to `stone_faces`; a second layout with `h` per stone goes into `out` (how far it stands out) or `bedding` (how layered it is). Laid bricks: `masonry(count=(5, 14)).id`, `size=0.03, joint=0.009, broken=0.12, rough=0.2, layered=0, ragged=0.45`, `relief=0.03`.

**Trap.** A mask for the mortar with a soft or an even border: stones with an outline, lying in the wall instead of standing out of it. `relief` lower than `size` to calm a busy wall: lower `rough` and `broken` instead, or the stones stop jutting out. A second noise over everything makes stone and mortar the same material.

## Weathered fence boards (grain figure, knots, silvered, nails)

[presets/fence_boards.pat](../presets/fence_boards.pat)

![Weathered fence boards (grain figure, knots, silvered, nails)](cookbook/fence_boards.png)

**Trick.** The grain is rings of a log: `ring = sqrt(u*u + deep*deep)` with `u` across the board from a random pith and `deep` the depth of the cut, varying slowly along the board, and `fract(ring * 120)` the late wood. Where the cut dives through the rings they form the arches of a cathedral figure; scattered `dome` knots bend the rings around them and get a dark rim and paler heart. Silvered wood is grey, rough, with the eroded early wood lower and darker than the late wood. `points([...], repeat=(9, 1))` puts the same two nails on every board without listing 18 positions, and `trickle` runs rust from them.

**Shorter today.** `b = planks(count=(9, 1), direction="y", joints=False)` and `wood_grain(uv=b.uv, id=b.id)` draw these boards with arches, knots and splits, and tile both ways. This recipe shows the geometry behind it.

**Trap.** Straight `aniso_noise` stripes read as fabric, not wood; a brown-to-grey `mix` keeps the hue of fresh pine. `fract`, `mod` and `sin` work on fields, so `x % 1` in a recipe becomes `fract(x)`.

## Driftwood and wood chips (pieces that lie on each other)

[presets/driftwood.pat](../presets/driftwood.pat)

![Driftwood and wood chips (pieces that lie on each other)](cookbook/driftwood.png)

**Trick.** `debris` drops the litter first, then larger and larger pieces, then a few small ones on top; each rests on what is under it, so sticks bridge gaps and hide each other whole. `relief` equal to its `size` gives true thickness. The colour comes per piece (`palette(id=w.id, pieces=0.72)`: grey next to brown next to bleached), then times `w.grain`, the fibres that run along each piece. Forest floor: brown colours, `wide=0.04`, `chips=0.1`; bark mulch: `chips=0.9, wide=0.2`; washed up in one direction: `stray=0.2`.

**Trap.** Six `scatter` layers of lines, each blended by height: pieces that show through each other, and a grain that runs along the picture instead of along the stick. One colour for all the wood. Pieces of one size.

## Peeling paint on wood boards

[presets/peeling_paint.pat](../presets/peeling_paint.pat)

![Peeling paint on wood boards](cookbook/peeling_paint.png)

**Trick.** Tear the coat, do not grow it: `peel_off` takes flakes off along the grain (`stretch=6`), board edges first, and one mask (`gone`) switches colour, roughness and height at the same place. A second `peel_off` with the same `size` and `seed` and a smaller `amount` is the primer, so a pale rim shows round every loss. Paint fills the grain: the wood's own relief is only a third as deep below it.

**Trap.** Colour patches without a step in the height, or with a soft border, read as stains. Paint has a broken edge a hair thick, and it follows the grain.

## Old bark (ridges that fork and join, layered furrows, lichen)

[presets/furrowed_bark.pat](../presets/furrowed_bark.pat)

![Old bark (ridges that fork and join, layered furrows, lichen)](cookbook/furrowed_bark.png)

**Trick.** Build it as the tree does. An `@pixel` function finds the ridge a place belongs to (tall cells, pushed about by a broad `noise`, so some ridges are wide and some narrow) and how far the nearest furrow is. Every pair of neighbours has a furrow of its own width; where it is hardly begun, or closes for a stretch, two ridges hold together, so they fork and join. Four layers of bark are torn back from the furrow, each along a line of its own (`layer`): the ledges on the sides, and the old red-brown bark that shows on them, come from that one number. Cracks run across at other heights on every ridge, and the corky grain is looked up along the ridge and starts anew on every plate (`g, s`), so it bends with the ridge and breaks at the cracks. Lichen comes last, on open faces only (`cavity`).

**Trap.** Grain as one `aniso_noise` over the whole picture: lines drawn with a ruler. Cracks that run on through the furrows: that is dried mud. Furrows of one width with clean edges: planks. Furrows painted black: the depth makes them dark, the bark in them is red-brown.

## Denim (twill, thread by thread)

[presets/denim.pat](../presets/denim.pat)

![Denim (twill, thread by thread)](cookbook/denim.png)

**Trick.** Make it in the order the mill and the washing machine do. Weave: `weave(pattern="twill", over=3)`, each blue thread passes over three pale ones and under the next, one thread further in every row. More threads down than across (28 and 16.5 per cm) make the diagonal steep. Wash: `shrunk=0.9` draws the cloth together, so that every blue float bows up, dives at its ends and leans along the diagonal, and the pale threads sink between them. Rub: indigo only coats the yarn, its inside is white, so `worn` follows `w.height` (the top of each float), with some threads (`tile_random(w.id)`), some places (`slow`) and some fibres (`w.tone`) giving way sooner. Colour comes last: `mix(blue, white, w.across)`, darker toward the gaps. For raw denim lower `worn` (-1.8 in place of -1.35); khaki, suits and tweed are the same with other colours or `pattern="herringbone"`.

**Trap.** A diagonal stripe pattern over a noise: from two steps away it is a barcode, close up there are no threads. Fading drawn as clouds of its own: it has to sit on the high spots of the yarn. As many threads across as down: the diagonal lies at 45 degrees and the cloth looks like a basket. Plain weave in blue and white is chambray, not denim. Much relief: cloth is a quarter of a millimetre deep, and `relief` is a share of the tile's width (0.0017 of 15 cm = 0.25 mm).

## Jute net and sacking (loose yarn, stray hairs)

[presets/jute_net.pat](../presets/jute_net.pat)

![Jute net and sacking (loose yarn, stray hairs)](cookbook/jute_net.png)

**Trick.** Thin threads (`width=0.25`) at `rough=1` and `hairs=1`: they drift, swell and are bundles of loose fibres, sleek in one place and frayed in the next. The weave brings the fuzz along: wisps that split and kink at the sides of the yarn, and stray hairs over the holes (`w.hairs`, a layer of its own, since the yarn has the height and the hairs only colour). `w.fray` makes worn places dull and tight ones sleek. Enough `relief` (0.0032 of the tile, 0.8 mm) makes the yarn round. For sacking raise `width` to 0.8 and `count` to about 5 threads per cm.

**Trap.** Yarn with clean sides: it looks carved from wood. Hairs drawn as single clean lines look like scratches on glass; even a loose fibre is fuzzy. Too little relief: a flat print of a net.

## Buttoned leather seat (cord between the buttons)

[presets/tufted_leather.pat](../presets/tufted_leather.pat)

![Buttoned leather seat (cord between the buttons)](cookbook/tufted_leather.png)

**Trick.** The same tool with `pattern="square"` and a `cord`: straight rows, piping instead of tucks, shallow dents (`relief=0.045`) and buttons that stand out (`sunk=0`). The cord is sewn in as in a real seat: one panel lies higher with a dark slit beside it, the other lower, and the cord runs in thinner under the buttons; `t.cord` makes it a little shinier, it is what people touch. Leather is small soft pebbles, about 0.7 mm: `max(1 - f1 * f1, 0)` of a fine `worley` gives round tops, a second one five times as wide the network of lines between them. Both go through `warp(..., by=t.pull)`, so the grain stretches towards the buttons. The colour is almost flat black; what shows it is roughness (smooth tops, dull valleys) and dust and lint in the grooves.

**Trap.** `border` of a `worley` as thin dark lines: that is cracked mud. Grain as deep as the cord. Leather that is equally shiny everywhere.

## Soft leather folds

[presets/leather_folds.pat](../presets/leather_folds.pat)

![Soft leather folds](cookbook/leather_folds.png)

**Trick.** `scratches(profile="round")` with a wide `width` and some `curve` gives soft, round-bottomed folds instead of knife cuts; a second, finer set adds creases. A `worley` edge grain gives the pebbled skin.

**Trap.** The default V profile makes sharp cuts that look like knife scratches, not folds in a soft material.

## Tarpaulin (folded cloth, sewn strips)

[presets/tarpaulin.pat](../presets/tarpaulin.pat)

![Tarpaulin (folded cloth, sewn strips)](cookbook/tarpaulin.png)

**Trick.** Three things that happened to it, each with its own tool. `folded` lets a sheet settle after it was folded up: folds that run right across, later ones that turn over and shift in every strip, some faint or missing (`uneven`), and small sharp creases from handling (`crumple`). `sewn_seam(kind="lap")` lays one strip over the next with a turned-under hem and two rows of twisted stitches 2 to 3 mm long. `weave` at 10 threads per cm is the canvas; `max(w.height, 0.5)` fills its holes, as the waterproofing does. Colour hardly varies; what tells its age is where it was touched: pale on ridges and on the seam, lint and specks, a few chalky stains, brown along the hem.

**Trap.** Billows of `fbm` or a `warp`: cloth cannot stretch, so it folds in straight lines and flat faces, and noise makes it dough. Fold lines painted pale all along: a real one is worn in places only. Open weave with dark pinholes: that is sacking. A deep `relief`: spread on the ground, two metres of tarpaulin stand up two centimetres.

## Raw meat (long flat muscles, straight strands, fat and skin)

[presets/raw_meat.pat](../presets/raw_meat.pat)

![Raw meat (long flat muscles, straight strands, fat and skin)](cookbook/raw_meat.png)

**Trick.** Meat is fine straight strands, side by side. The first `@pixel` function asks the 49 long shapes around a place which of them reaches it first, so two muscles always share one border, and hands on where the place lies along and across its muscle (`run`, `side`). The second looks everything up there: bundles a few millimetres thick that push in between each other, strands under a millimetre (`fbm` that is 85 long and 2 wide, so dead straight), a few loose ones at a small angle, and the tissue and fat along the seams. Neighbours differ in direction by a few degrees only, and a whole muscle bends, never a strand. Juice stands in the hollows: it makes them glossy and levels the strands out there, from one field (`juice`).

**Trap.** `warp` on the strands: wood or silk. Muscles that cross at every angle: sausages on a plate. White dots painted for the wet shine: that belongs into the roughness. Skin of even width along every border: mortar.

## Layered rock (ledges, silt, coarse grain)

[presets/layered_rock.pat](../presets/layered_rock.pat)

![Layered rock (ledges, silt, coarse grain)](cookbook/layered_rock.png)

**Trick.** `broken_plates` with long plates (`stretch=4`) that nearly all face one way: saw teeth in cross-section, a slow rise and a drop, as in a scanned rock face. A broad `fbm` makes the whole face bulge. The colour has causes of its own and only a little of the height: crystals (`tile_random` of two `worley`), pale skin, rust, spots; only the silt lies where the ledges hold it.

**Trap.** Steps cut out of `fbm`, or cells with a dark border: ledges with an outline all round, a drawing of rock. `small=1`: rubble everywhere, no calm face left to look at.

## Rocky ground with weeds and grass

[presets/rocky_ground.pat](../presets/rocky_ground.pat)

![Rocky ground with weeds and grass](cookbook/rocky_ground.png)

**Trick.** `rocks` lays broken stones of every size, lets them rest on each other and packs gravel into the gaps (`patchy` = heaps of stone beside pans of grit); `relief` equal to its `size` gives them their true height, and that depth makes the dark gaps, not paint. Every split face gets its own shade from `tile_random(r.face)` and every stone its own grain from `fine_detail(id=r.id)`. The weeds and the grass share one field (`grows`), so they come in patches, a third of the shoots is dead straw (`plant.dry`), and their layers follow a slightly blurred ground (`below.height.blur`), so leaves lie over the stones.

**Trap.** One leaf or tuft stamped many times with `scatter`: the eye finds the copies at once. Vivid greens: measured on a scan, weeds are about `#424d31` to `#57603d`. Raising `rough` to add detail: the faces of real stones are calm, the edges are steep.

## Dried mud plates, each tilted and shaded its own way

[presets/mud_plates_tilted.pat](../presets/mud_plates_tilted.pat)

![Dried mud plates, each tilted and shaded its own way](cookbook/mud_plates_tilted.png)

**Trick.** `fractures(...).id` is one id per plate, so `tile_random(c.id)` gives each plate its own shade. `c.uv` is the position inside the plate from its centre (about -0.7..0.7 plate widths), so `c.uv.x * a + c.uv.y * b` with `a`, `b` from two more `tile_random(c.id)` seeds is a plane per plate: one edge rises, the opposite edge sinks, as curled and settled plates do. `c.dist` still gives the lifted, paler rims.

**Trap.** A tilt from noise (`fbm`) runs straight across the cracks, so neighbouring plates share one slope and read as a single cracked sheet. Keep the tilt factor small (0.3 to 0.6 here): steep planes make every crack a step.

## Scaling rust (crust over crust)

[presets/scaling_rust.pat](../presets/scaling_rust.pat)

![Scaling rust (crust over crust)](cookbook/scaling_rust.png)

**Trick.** Round, ragged `broken_plates` nearly even in thickness (`stretch=1.3`, `tilt=0.25`, `ragged=0.8`) with many hollows. Fresh orange only in some of the hollows (`f.scar` times a broad `fbm`): the others came off long ago and are brown again.

**Trap.** Orange everywhere: rust that thick is dark brown, nearly black where the mill scale holds. Rust as a flat colour with noise: at this age it has a relief of millimetres.

## Tread plate (checker plate)

[presets/tread_plate.pat](../presets/tread_plate.pat)

![Tread plate (checker plate)](cookbook/tread_plate.png)

**Trick.** Draw one cell: a `shape("lozenge")` bar at the centre and a second one turned 90 degrees with `center=(0, 0)` on the cell corners, then `repeat(count=8)`. `(-sdf).smoothstep` gives the bars a rounded profile; the bar tops are polished where they are worn, and grime collects in the flats.

**Trap.** Rotating the whole pattern or using scatter puts the bars off the grid; one lozenge per cell gives parallel bars, not the crossed tread.

## Hammered copper with verdigris in the dents

[presets/hammered_copper.pat](../presets/hammered_copper.pat)

![Hammered copper with verdigris in the dents](cookbook/hammered_copper.png)

**Trick.** Two `scatter` sets of dome cups (many sizes, overlapping, `max` of both) tilted by `big.uv.x` so every blow looks struck at a slant. One field, `wet`, says where water stood: noise in many sizes, the dents a little sooner. Three steps of it follow each other the way copper really ages: brown tarnish reaches furthest, then a thin green film, and powder only in the middle. All three have torn edges, because fine noise is part of the field itself.

**Trap.** Same-sized, evenly spaced round cups read as a pattern, not hammer work. Verdigris that follows the dents too closely becomes round green dots, and one flat green reads as paint.

## Fresh snow (soft, with frost needles and glitter)

[presets/fresh_snow.pat](../presets/fresh_snow.pat)

![Fresh snow](cookbook/fresh_snow.png)

**Trick.** Three things at three sizes. From afar only broad, melted pillows and a few places where it sank in. Close up, loose clumps with ice needles lying across each other, each a little lighter or bluer. And the glitter: small flat flakes, almost mirror smooth, that hardly stand out in colour or height; `surface(detail=vec2(..))` only tilts their normal, each its own way, so with every step another few flash in the sun.

**Trap.** Bumps of middle size: they make old, trodden snow, or polystyrene. Flakes that lean too far show as dark specks. White dots painted in the colour do not glitter.

## Stained concrete (rain from the top edge, tie holes, a pour joint)

[presets/stained_concrete.pat](../presets/stained_concrete.pat)

![Stained concrete (rain from the top edge, tie holes, a pour joint)](cookbook/stained_concrete.png)

**Trick.** `cast_concrete` cuts the holes and the joint into the relief and keeps the skin calm; `water_stains` puts the dirt on it. The runs have every width, start dark at the edge and end at different heights, where they break up into specks. `surface=c.tone` lets the dirt settle in the pores, and multiplying by `c.tone` last keeps the grain of the concrete visible inside the stain. A second, small `water_stains(source=c.drips)` seeps out of the tie holes and the broken joint. From a photo: give the measured tie holes as `ties=[...]`, and the share of the wall that is dark as boxes in a `layout` to `amount` (measure it in linear light: `(v / 255) ** 2.2`); a coarse table is enough, about 32 boxes across.

**Trap.** Clouds or blotches of one size over the whole wall: that is the first thing one sees from a distance. Leave `cloudy` low and put large light and dark areas where the wall has them. Black stains: grime is a dark warm grey. Stains that fade out softly at the bottom look airbrushed: raise `grain`, not `strength`. For a tile that repeats up and down as well there is no top edge: use only `source=`.

## An old asphalt road (stones, cracks, worn paint)

[presets/old_asphalt_road.pat](../presets/old_asphalt_road.pat)

![An old asphalt road (stones, cracks, worn paint)](cookbook/old_asphalt_road.png)

**Trick.** Three nodes hand each other what they know. `crack_open` turns a few drawn curves into cracks with side cracks and hairlines; its `gone` goes to `aggregate`, which drops whole stones there, so the edge of a crack has the shape of the stones. `rub_off` takes the stones' `height`, `id` and `hole`: paint goes off the tops first, stone by stone and in patches, and there is none in a crack. One mask, `raw`, says where the road is weathered (stones stand out, pale) and where wheels have polished it (flat, a film of rubber over the stones). Your own cracks: change the curves, or let them grow: `drawn = fractures(scale=4, width=0.0015, branches=0, rough=0).depth`; no marking: leave out `p`, `dirt` and `paint` and use `road` and `a.height`; exposed aggregate concrete: a pale binder, `stones=0.012`, no `film`, `0.9 * a.hole`; terrazzo: `proud=0, rough=0`.

**Trap.** Noise for the stones: from near it is grey fog. A crack mask multiplied over the finished colour: it cuts stones in half and looks drawn on. Paint removed by a noise threshold: it goes in the hollows as well as on the tops.

## Terrazzo with a few fixed chip colours

[presets/terrazzo.pat](../presets/terrazzo.pat)

![Terrazzo with a few fixed chip colours](cookbook/terrazzo.png)

**Trick.** Chips are `worley` cells shrunk by a per-cell random amount (`border - 0.25 * random`), at two scales. Their colour is a weighted pick: `ramp(tile_random(id).value, [(position, colour), ...], interpolation="constant")`; the gaps between positions are the shares (45 % white, 20 % black, 20 % red, 15 % ochre here).

**Trap.** `mix` or a linear `ramp` blends between the palette colours and gives in-between chips that do not exist; evenly spread hex colours with `constant` give the last colour only at 1.

## More tricks

### Rounded cobblestones with soil and moss in the gaps

**Trick.** Stamp the stones with `scatter(shape="pebble", profile="dome")` so every stone is a rounded, slightly irregular blob, then fill the low ground between them with a `height_max` soil layer. Moss reads the result through `below.height`, so it only grows in the gaps.

**Trap.** `worley` cells give flat polygon plates with straight seams, not rounded stones; and a moss mask from noise alone climbs onto the stone tops.

### A lawn, blade by blade

**Trick.** Real grass is thousands of small tufts with few, long, thin blades: `count=5000`, `fullness=0.1`, and `leaf` (the width) about 1/25 to 1/30 of `size`, at least 5 texels wide at the size you export. Two layers: a flat, dark undergrowth, then the blades. Every blade gets its own shade (`tile_random(blade)`, from a third to one and a half), dark at the root (`uv.x`), with a pale rib (`uv.y`).

**Trap.** Few tufts with many blades (`fullness=0.7`): stars. Blades under 3 texels wide: hair, or noise. One green for all blades: a carpet. Vivid green: measured on photos, grass is about `#33412a` to `#838a58`.

### Grass ending over gravel (a border between two grounds)

**Trick.** One ragged height, `line = y + 0.3 * (noise - 0.5)`, decides everything: grass above it, stones below it, and a narrow band on it holds the roots of a third layer whose blades all hang down over the stones (`lean=0.7, angle=270`). `density` cuts whole plants, so no blade is sliced by the border.

**Trap.** Blending the two grounds with a soft mask: a fade, not a border. Masking the blades themselves with the border: cut-off blades.

### Riveted girder with cut-outs (parts at exact places)

**Trick.** `layout` takes a list of parts in the pixels of the original picture (`units=256`): boxes, bars, curves, polygons, rows of rivets, `cut` for holes. `g.mask` is the opacity, `g.edge` and `g.dots` say where paint gets knocked off, `g.id` gives every rivet its own fate. Rust is crumbly: its border comes from `fine_detail(specks=0.9, pits=0.5)` added to the mask before the threshold.

**Trap.** Building the same thing from dozens of `shape` and `gradient` calls: slow to write, and the positions drift. Smooth rust chips with a clean outline: stickers. Rust on every edge alike: multiply by a broad noise, so some places are bare and others whole.

### Split slate (thin sheets, rusty films)

**Trick.** The same `broken_plates`, broken at any angle (`stray=1`), thinner at the back but not to nothing (`tilt=0.5`), crisp (`worn=0.05`). Every sheet has its own shade and gloss (`tile_random(f.id)`), and the rusty films stop at the edges of some sheets because that shade is mixed into their mask.

**Trap.** Too much relief: slate is a stack of sheets a millimetre or two thick. The same roughness everywhere: the sheets shine differently.

### Windows sunk into a wall, pillars that stand out

**Trick.** Plan first, then build. `plan` says which stone lies where: the courses of the wall, and over them the cut stones of the frames, which `recess(surround=..., sill=..., stones=0.05)` lays out as `win.block`: wedges round the arch, long and short ones up the sides and on round the corner into the opening. `masonry(id=plan)` then builds wall and frames in one go, so they share their mortar; `back` says how far each stone lies behind the front (the frames stand out), and the mortar slopes from one to the other. What lies at another depth is another wall: the stones that wall up the windows, and the pillars (`stones` without a surround is a stack of blocks; `raised=True`: chips come off the pillar) each have their own `masonry`. `lay(...)` joins the three with the masks of the openings, for the heights, the joints and the shade. With `relief=0.01 / tile_size` one height unit is a centimetre: `- 25 * win.depth` is 25 cm deep.

**Trap.** One wall pattern for everything, `m.height * 7 - 25 * win.depth`: the joints run on through the window and over the pillar, as if the wall were one deep block (W293). Frame and wall as two separate `masonry`: only half a joint is left between them, and every frame stone gets a black outline. Raising stones after the mortar was laid (`+ 1.5 * frame`): a small cliff round each of them; use `back`. A side wall steeper than about 73 degrees gives W280: widen `reveal`.

### Field stones, packed tight, small ones in the gaps

**Trick.** `masonry(style="rubble")`: stones of every size (`length_var`), lumpy outlines (`uneven`), domed faces, and a second, finer layer that wedges small stones into the gaps, as a waller does. A few stones get another colour from `tile_random(m.id)`, and each has its own grain and stains from `fine_detail(id=m.id)`.

**Trap.** `scatter(shape="pebble")` in layers: cut-out ovals that overlap or float apart, with nothing between them. `worley` cells: flat plates with straight seams.

### Setts in rough rows, moss in the joints

**Trick.** Plain `tiles` gives the rows; `row_jitter=0.6` shifts each row by its own random amount, `size_var` shrinks and moves each face inside its cell so the joints vary in width, and `corner` rounds the face corners. A crown from `t.uv` domes each stone. `colonies(density=t.edge, cover=0.5, form="cushion", texture="tufted")` puts domed moss cushions on half of the joint area: `cover` is that share even for a mask this thin, and `height` gives each cushion its own dome.

**Trap.** Superellipse blobs from `t.uv` plus a `warp` per row (the old workaround) blur the joints and move colour and height apart unless both get the same warp. Large `size_var` (above about 0.2 with 10 or more cells) opens joints wider than the stones read as laid.

### Setts in curving rows (one bend for every field)

**Trick.** Write the bend once, `def bend(x): return x.warp(...)`, and pass every field that reads the tiles through it: the height, the `tile_random` tone, the edge mask. A low `freq` (1-3) and one octave bend whole courses into arcs; the stones keep their shape because everything moves together.

**Trap.** Warping only the height moves the stones away from their colour and joint dirt (colour from one place, relief from another); warping each field with its own seed or amount does the same. A high `freq` wobbles the joints instead of curving the rows.

### Stones under snow (domes)

**Trick.** Domed `pebble` stamps under a `height_max` snow layer: the snow fills everything below its level, so only the stone tops poke through, each with a round outline. A `multiply` layer from `alpha_of("snow")` blurred minus itself darkens a wet rim around every stone.

**Trap.** Flat-topped cells (worley, tiles) poke through as hard polygons; a snow mask from noise ignores the stones and covers their tops.

### Chipped paint through primer to steel, from stamps

**Trick.** Chips are stamped flakes (`scatter(shape="chip")`, cone profile), big and small, clustered by a low-frequency `density`. The paint goes where there is no chip at all; the primer goes where the chip is not yet deep, so every chip shows a primer ring around a ragged steel core.

**Trap.** Thresholded noise gives blobby, foggy chips of one size; and paint layers without `metallic=0` inherit the steel's metallic 1 (W250).

### Wood planks with per-board grain shift and a walking path

**Trick.** Each board gets its own window into one grain field: `warp(grain, by=vec2(r1 - 0.5, r2 - 0.5), amount=0.5)` with two `tile_random` values of the board id. The worn path is a lane from `waves`, broken per board and blurred, carved a little with `subtract`.

**Trap.** A grain field shared by all boards runs straight across the joints; a path mask that ignores the boards wears every board in the lane the same. For the wood itself, `wood_grain(uv=b.uv, id=b.id)` gives every board its own rings, knots and splits without the shift; the shift shown here works for any other pattern.

### Foot traffic on a tiling floor (no stripe per tile)

**Trick.** Traffic is a density, not a lane: a low-frequency `fbm` plus an `aniso_noise` with more cells across than along (`scale=(8, 2)`, blurred) gives long soft patches in several places, stretched along the walking direction (y). One `def` with two `warp`s bends every traffic mask the same way. The density then drives several thin effects: a polish (roughness down), a light multiply (dirt carried in), `scatter(shape="line", angle=90, density=traffic)` for rubber scuffs along the walking line, and paint worn through only where the busiest zones meet a streaky `aniso_noise` (`scale=(160, 24)`: bits stretched along the walk). Check the density's spread with `patina stats FILE traffic --above 0.5,0.8,0.9` and set the worn-through threshold from it.

**Trap.** A band (`gradient`, `tiles(...).uv.x` with `smoothstep`, or an `aniso_noise` with 1 cell along) is one lane at the same place in every copy: on a tiling floor it reads as a stripe per tile, however it wanders. One real corridor across a room is a strip (`material(..., tile="x")` along the corridor) or a one-off decal, not a tiling texture. A solid threshold of the density gives continents of bare floor; keep the bare share small (2-5 %).

### Planks with filled seams (deck caulk)

**Trick.** The caulk is a `height_max(level=L, scale=0)` layer with `L` a little under the board faces: it fills every seam up to that flat level and does not show on the boards, which are higher. The water stains are a light `multiply` (a factor near 0.6): they darken the wood without hiding the grain.

**Trap.** `height_max(level=0.88)` without `scale=0` adds the caulk surface's own height (or 1 when it sets none), so the caulk stands far above the boards (W233). A dark hex as the multiply colour stains to near black (W251).

### Rivets aligned to corrugation and sheet laps

**Trick.** One `tiles` cell is one corrugation by one sheet, so `g.uv.x` and `g.uv.y` place a rivet exactly on every ridge, just below each lap. Some rivets weep rust, chosen per cell with `tile_random` and run down with `smear`.

**Trap.** A separate `scatter` of rivets drifts off the ridges and the laps; and rust from noise does not start at the rivets.

### Water runs from the top that tile without a band

**Trick.** Runs start at small dirt spots scattered over the whole tile (where a low-frequency `spill` allows) and `trickle` draws a thin run out of each: narrow where it leaves the spot, widening over its first `fade_in` of its length (0.15: no visible start), then narrowing (`taper`) and fading to a point; every run has its own length, width and strength (`variation`), wanders a little (`meander`) and merges with a neighbour that drifts into it. The runs wrap, so one that leaves the bottom continues at the top. `runs.halo` is the same runs `halo` times as wide and soft (the washed stain around them); `out` and `halo` peak near 1, so no gain after a blur is needed. An `aniso_noise` with many cells across and few down (`scale=(300, 6)`) adds the fine vertical rivulets inside.

**Trap.** `smear` of round dots keeps each dot's width all the way down and starts blunt (parallel bars with flat tops); `seep` keeps its source's full width too. Starting the runs from a gradient at the top edge makes a band and a seam when the texture tiles vertically. When the runs really do start at the top edge (a wall under a coping, mapped once from top to floor), make the recipe a strip instead: see "Streaks from the top edge".

### Streaks from the top edge (a wall strip)

**Trick.** `material(..., tile="x")` makes a strip that repeats across but not down: the texture is the wall from its top edge (y = 0) to the floor (y = 1), and the filters stop at both ends, so runs that start at the top never wrap round to the floor. `tiles(count=(1, 1), gap=0, bevel=0, align="edge").uv.y` is the height on the wall (0 at the top); the thin band at the top is the source, and `trickle` picks where water spills over it (`chance` of the lines `spacing` apart), with each run its own length, width and strength; in a strip runs going down never wrap from the floor back to the top (sources lower down the strip send runs as usual). `out` gives the darker rivulets, `halo` the soft stain beside them.

**Trap.** In a tiling material a band at the top meets the clean bottom of the next copy (a hard horizontal line), and a blur or the normals wrap the top stain onto the floor. `smear` of the band gives runs as wide as the noise that cut it, with flat tops; a high `chance` with a small `spacing` gives a curtain of even lines (keep `chance` near 0.35 and let `halo` carry the soft wash).

### Rising damp on a wall strip

**Trick.** A strip (`tile="x"`) from the top (y = 0) to the floor (y = 1). `seep` up from a thin band at the floor (`angle=-90`, wide `finger_width` for lobes rather than fingers) gives the damp zone and its tide line (`front`); one slow, large `warp` shared by both (a `def`, so the push is the same) makes the tide rise and fall along the wall. The damp is a normal blend to a greyer plaster (a multiply cannot grey a colour), the tide line a light brownish multiply, with salt crust and lost paint (`colonies`) gathered at the tide line.

**Trap.** In a tiling material the damp at the bottom meets the clean top of the next copy, and its blur, AO and normals bleed onto the top row. `seep(length_by=...)` scales the reach per texel and tears the damp into islands; vary the tide line with a `warp` instead.

### Rust runs from tie holes (marks at chosen points)

**Trick.** `points([(x, y), ...])` draws a mark at each listed spot (tile fractions, +y down), so the tie holes sit on their 60 cm grid and a second `points` list names the three that leak. `trickle` with a `spacing` well under the hole's width sends several thin runs out of each leaking hole's lower edge; with `width` larger than `spacing` they overlap and merge into one granular streak with fingers of different lengths, narrowing downwards. A fine `value_noise` speckle multiplied in makes the rust granular, `halo` gives the soft stain beside it, and `ramp(runs.along, ...)` makes each run darker near the hole.

**Trap.** Drawing holes with disc maths on `tiles(...).uv` means working out where the cells sit. `seep` or `smear` from the whole hole gives a bar as wide as the hole (a barcode of straight columns); a `spacing` wider than the hole can miss it (no run). This material tiles both ways: keep the runs shorter than the gap to the next row of holes.

### Runs from joints: sparse runs from bed joints, runs down a vertical joint

**Trick.** `trickle(..., start="along")` starts runs anywhere along a source, not only where the flow leaves it: each line (`spacing` apart) gets one possible start per stretch of about `length`, and `chance` keeps that share of them, so a bed joint sends a few runs at irregular places (a different set under every course), and a vertical joint, which the flow runs along, sends runs that start all the way down it. The bed-joint mask is the brick's `edge` where its own `uv.y` is near the top or bottom of the cell. For runs beside a vertical joint rather than on it, the source is a band a little wider than the joint; the sealant layer on top hides the runs on the joint itself. Lime runs are a normal blend of a pale colour (a multiply cannot lighten); dirt runs a light multiply.

**Trap.** With the default `start="edge"` a bed joint sends a run down every line that carries one, and the same lines carry runs under every course: an even comb. A vertical seam the whole tile tall has no lower edge, so it sends nothing (only lines that wander out of its side start runs, at random). `chance` with `start="edge"` picks dry lines, not dry starts.

### Leaves resting on rough ground

**Trick.** The leaf layer's height is `below.height.blur(0.01)` plus a small thickness, set with `replace(level=0, scale=1)`: each leaf lies on the ground under it and bends with it, and the blur keeps the ground's small bumps from printing through. The stamp-local `lf.uv` draws a midrib and side veins.

**Trap.** `add(thickness=...)` puts the ground's fine grain on top of every leaf; a fixed leaf height floats the leaves above hollows and buries them under bumps.

### Chips along tile edges

**Trick.** Chip stamps only land where `density` allows, and `t.edge.blur(0.003)` is a thin band on every tile edge, so each chip's centre sits on an edge and it bites into the tile. Fine noise is added before the threshold for ragged outlines.

**Trap.** Chips from noise land in the middle of tiles; chips masked by `t.edge` itself are cut to the bevel and never bite in.

### Cracks: a network (dried mud)

**Trick.** `fractures()` in network mode gives connected plates with tapered secondary cracks. Its `dist` output (distance to the nearest crack, in tile widths) lifts the plate rims, so the plates curl.

**Trap.** `worley(...).edge` cracks are straight bisectors of the same width everywhere, with no secondaries; a crack mask thresholded from noise gives disconnected worms.

### Cracks: one long fracture

**Trick.** `fractures(mode="lines", count=1)` draws one long wandering fracture that wraps across the tile, with short branches within `reach` of it. A faint dark lip from `dist` makes the crack read from a distance.

**Trap.** One straight `scratches` line looks drawn with a ruler; a crack that is not given a minimum width (fractures keeps it at one texel or more) flickers or vanishes at low resolutions.

### Cracks: one crack across a wall, not wrapping

**Trick.** `crack_line(start=(x, y), end=(x, y))` draws one crack between two points you choose, in tile coordinates, with wiggle, width changes, ends that taper and a few side cracks (`branches`, `branch_length`). Its `dist` gives the dirty lip along it. On a strip (`material(tile="x")`) it only wraps across.

**Trap.** `fractures(mode="lines")` crosses the whole tile and wraps: a 45-degree fracture shows as two parallel passes, and masking it to a band still leaves the wrapped second piece. Use `crack_line` for a crack that starts and ends where you say.

### Tar snakes: some cracks sealed, the rest open

**Trick.** `fractures(...).crack_id` is one id per crack segment, so `tile_random(c.crack_id).value.threshold(0.65)` picks whole cracks, about a third of them. A band from `c.dist` around the picked cracks is the tar, a `height_max` layer that fills the crack and sits flush with the asphalt; the open cracks are the crack mask without the picked ones.

**Trap.** With `branches` above 0 the short side cracks get their own ids and are picked too, so the tar shows as short dashes: keep `branches=0` for sealed roads, or add side cracks in a second `fractures`. A threshold on noise instead of `crack_id` seals half a crack and leaves the other half open.

### Cracks: confined to some tiles

**Trick.** `crack_line(..., count=(4, 4), chance=0.25)` puts one crack in exactly 4 of the 16 cells, and the cells line up with `tiles(count=(4, 4))` (same `align`). Each crack is cut at its tile's border; `jitter` moves its ends per tile so the cracks differ. `dist` and `id` are only set in the cracked tiles.

**Trap.** `fractures(mode="lines", mask=...)` cracks only the tiles a line happens to cross, so the number of cracked tiles is hard to predict (a web in one tile, nothing in the next). Keep the crack out of the grout (`* inner`), or it darkens the joint.

### Bark plates: long ridges and deep fissures

**Trick.** `worley(stretch=3, along="y")` makes cells three times longer down than across and still tiles (8 cells across, 3 down). Its `border` stays a true distance in widths across, so `border.smoothstep(...)` gives fissures as wide at the plate ends as along their sides; noise added before the smoothstep and a `warp` break the straight Voronoi edges into ragged, braided ridges. `tile_random(cells.id)` gives each plate its own tone.

**Trap.** Squashing a round `worley` with `warp` or a stretched copy does not tile, and `scatter(shape="line")` bars read as separate sticks laid on the bark, not plates split by fissures.

### Dirt in creases, not in noise or scratches

**Trick.** Take `cavity` of a coarse height that holds only the shapes dirt should follow (the panels and their bevels), not of `below.height`. The grime mask also leaves out `mask_of("scratches")`, so fresh scratches stay bright.

**Trap.** `cavity(below.height)` finds every fine pit and scratch, so dirt speckles the whole surface; dirt multiplied over bright metal scratches turns them into dark metal (W250).

### Crusty lichen on granite: a pale crust of small rosettes

**Trick.** Crustose lichen is a diffuse crust of many small rosettes, not a few big blobs: `colonies(form="rosette", size=0.022, cover=0.55)` over the exposed faces of the rock (its height, minus the deepest cracks), with a little `porosity` so the stone shows through. Keep the crust pale grey-green and close to the stone's value; `radial` darkens the old centres, `rim` lightens the growing margins, and a second, sparser species (small yellow rosettes inside the crust) adds colour. The granite under it is a speckle of crystals (`worley` cells mapped to sparse dark mica, a warm or grey matrix and pale quartz), not flat grey.

**Trap.** Few, large, saturated green colonies on flat grey read as stickers or confetti. A `grain` under about 2 texels at the render size cannot be drawn: the porous crust then turns into a flat, paler tone.

### Moss cushions in hollows and on a shaded bottom edge

**Trick.** `colonies(form="cushion", texture="tufted")` makes every colony a dome of small tips with gaps between them; `cover=0.8` fills most of the `density` (here the rock's hollows plus the shaded bottom of a strip, `max` of both). `feather=0.4` thins the patches out towards their edges into ever smaller, separate cushions instead of a cut outline. Shade the green by `height` so dome tops catch the light, brighten the tips from `interior` and tint each cushion with `random`. A soft darker halo (`mask.blur`, multiply) is the damp rock around the moss.

**Trap.** `porosity` above about 0.2 breaks a cushion into separate pebbles: moss is a closed mat. Bright grass green reads as plastic; field moss is dark olive.

### Weathered copper roof: chalky verdigris washed from the seams

**Trick.** Verdigris on a roof is washed down from the seams: the `density` is vertical rain runs (`aniso_noise` with a long y scale) times a slow zone `fbm`, plus a band beside every seam (`t.edge.blur(...)`), and `colonies(stretch=4, direction="y", feather=0.6)` draws the crust out along the runs with outlines that thin out instead of ending in a cut edge. The crust is chalky and pale (desaturated blue-green, matte, roughness 0.9), its colour mixed continuously by a hue `fbm`, `interior` and the wash; a soft thin-patina layer under it blends it into the oxide, which stays dark brown with a dull sheen (roughness 0.45; a hard-masked oxide over copper metal, since a metallic between 0.1 and 0.9 is W240).

**Trap.** A wash that ramps down each sheet (`1 - t.uv.y`) shows every lap as a hard colour step. Saturated teal patches on brown read as camouflage. Bright metallic copper showing everywhere reads as new metal; a weathered sheet is dark oxide with pale crust. (No copper scan was available; this is tuned against photos from memory.)

### Efflorescence rising from brick joints

**Trick.** `seep` spreads the joints upward (`angle=-90`): a crisp, fingered front at the top and a tail that fades back to the source. Only part of the wall is damp: the source is the joints times the damp mask (`b.edge.threshold(0.5) * damp`), so dry joints send nothing, and `length_by=damp` shortens the reach where the wall is barely damp. `front` gives the tide line, and a small `colonies` crust following `seep.out` adds the crystals.

**Trap.** `blur` or `dilate` of the joints spreads salt evenly in every direction and fades out softly, which reads as frosting, not as salt carried up by water. `length_by` alone only scales the reach: the source itself stays in `mask` and `front` and at half strength or more in `out`, so every joint on the wall turns white.

### Mould in shower grout, a limescale film below

**Trick.** Mould is a fine, porous `colonies` on the joints spread a hair onto the tile edges (`t.edge.blur`), times a damp ramp towards the floor with noise in it, so it creeps up unevenly joint by joint. A slight `mask.blur` gives the fuzzy fringes, and weighting by `joint` keeps it densest in the joint centre; a grey multiply film is the stained grout. Limescale is a thin chalky film, no colonies: low opacity, rougher than the glaze, thickest by the joints and under vertical water runs (`aniso_noise`).

**Trap.** A `grain` under about 2 texels gives square pixel noise, and a damp ramp without noise starts the mould on one hard joint row. White blotches with hard edges on the tiles read as peeled paint, not limescale.

### One dried spill on floor tiles

**Trick.** One large `colonies` on a single `points` dome gives one lobed body (`levels=3`, low `edge` for smooth liquid outlines); a second tiny one on a ring around it gives the secondary drops. The stain multiplies, uneven inside (`interior`) and heavier just inside the edge (`radial` near 1), with the `rim` as the darker tide line. The grout under the spill (`mask.blur * t.edge`) soaks up more and darkens past the edge.

**Trap.** A single disc or a thresholded noise blob reads as a cartoon puddle: no tide line, an even tint and dry grout.

### Plaster fallen off brick (a thick coat broken through)

**Trick.** The coat is `replace(level=L, scale=1)` with `L` above the brick tops and the plaster's own small texture as its surface height: the coat is flat at `L` whatever the joints under it do, so the broken edge is a real step down to the brick. Paint is a thin `add` on the plaster that stops a little short of the loss. Damp greys the green paint with a normal blend of grey at partial opacity.

**Trap.** `add(thickness=...)` for the coat prints the brick joints through the plaster. A `multiply` damp layer only darkens: it cannot turn green paint grey.

### Puddles in the gaps of worn paving

**Trick.** A hard `colonies` mask decides *where* there is water and `height_max` with `softness` decides the shore inside it: water only shows where it is above the ground, so it fills the joints and sunken slabs and stops at higher ones. `pool.random` gives every puddle its own water level. Low roughness and a darker multiply make it read in lit views.

**Trap.** A blurred mask with a flat colour paints a dark cloud over stones and joints alike; water has a level, so its edge follows the ground, not the noise.

### Tarnish and dirt on bare metal, without W240 or W250

**Trick.** Keep tarnish metal: a layer that sets no `metallic` stays metallic, so tarnish is a duller, slightly warmer albedo (still above sRGB 120) with more roughness. Dirt is its own `metallic=0` surface under a hard `colonies` mask in the dents, so metallic is 0 or 1 everywhere except on thin outlines.

**Trap.** Multiplying a dark stain onto metal makes dark metal (W250); fading a non-metal stain in with a soft mask leaves wide areas of in-between metallic (W240).

### Overlapping shingles

**Trick.** Each course is a wedge: `tiles(row_offset=0.5)` with height `0.3 + 0.7 * t.uv.y`, so a shingle is thick at its exposed lower edge and thin where it tucks under the course above. The step at each course line casts the shadow that makes the overlap read; a multiply shade under the step deepens it.

**Trap.** Flat tiles with a gap all round read as a tiled wall, not as an overlapping roof.

### Speckled granite (crystals, not noise)

**Trick.** Crystals are cells: `tile_random(worley(scale=N).id)` gives one flat value per grain, and thresholds on it pick the minerals (black specks, pink feldspar, grey quartz). A coarser second `worley` makes the pink come in clusters. The scale sets the grain size: 160 cells is about 3 texels per crystal at 512 px.

**Trap.** `value_noise` or `white_noise` at a high frequency reads as square pixels at 1:1, not crystals, and `fbm` thresholds give soft blobs; noise is for the stone's broad tone and height only.

### One missing brick (a real recess, broken edges, streaks below)

**Trick.** `wall.cell(4, 12)` is a mask of exactly one brick: column 4, row 12, counted from 0 at the top-left with `align="edge"`. Blurred and pushed by a little noise before a hard `smoothstep`, its outline breaks into the mortar and the neighbours' arrises; the hole layer `replace`s the height with a deep, rough back (mortar bed and rubble). `hole * (1 - hole.offset(shift=(0, -d)))` is the hole's bottom lip (`offset(0, -d)` reads the texel `d` below), and `trickle` runs water stains down from it. The bricks follow the user's brick scans: per-brick tone from a `ramp` of desaturated reds (saturation about 0.43, not a pure red), and the mottle and wire-cut drag inside each brick as strong as the spread between bricks.

**Trap.** A flat, saturated brick colour per brick (`tile_random(...).color` or one hex each) with a smooth inside reads as plastic: measured scans spread as much inside a brick as between bricks. `id == 57` does not work; use `t.cell(column, row)` or `t.pick(...)`.

### Cracks in chosen tiles, the others whole

**Trick.** `t.pick(cells=[(1, 0), (3, 1), (0, 3)])` is 1 in exactly those cells (column, row) and 0 elsewhere; with `count=N, seed=S` it picks N more at random. A `crack_line` on the same grid (same `count` and `align`) puts a crack in every cell, and multiplying by the pick keeps only the chosen ones. The same mask tilts the broken tiles down (`hit * (0.5 * t.uv.x + 0.15)`).

**Trap.** The cells of `tiles` and `crack_line` only line up when both use the same `count` and `align`. With the default `align="center"` row 0 straddles the top edge and column 0 starts half a cell in, so a cell you count from the top-left picture lands one off: use `align="edge"` when you pick by hand.

### Standing-seam copper roof (raised seams, staggered laps)

**Trick.** The seams come from distance, not from tile edges: `off = abs(pans.uv.x - 0.5) * 2` is 0 mid-pan and 1 on a seam, so `off.smoothstep(0.93, 0.975)` is the folded rib and `1 - off.smoothstep(0.4, 0.95)` is how far water is from it. The cross laps are a second, staggered grid (`column_offset=0.5`) that only adds a small height step, never a per-sheet colour, so there is no colour jump at a lap. The verdigris is washed down along the seams (`colonies(..., direction="y", feather=0.6)`, its outline thinning out rather than ending in a cut edge), and the rib tops are rubbed back to metal in places.

**Trap.** A ramp or random tint per sheet shows every lap as a hard colour step. `tiles` edges with a bevel give a groove, not a standing seam: a raised rib is a height *added* near the seam line.

### Coursed ashlar wall (courses of different heights)

**Trick.** `ashlar(course_var=0.55, length_var=0.6)` gives courses of different heights (each course one height across the tile, so the bed joints stay straight and tile) and blocks of different lengths. A rock-faced (pitched) front is a bulge inside a dressed margin: noise times `(1 - a.edge).smoothstep(...)`. Lime mortar fills the joints with `height_max`, and lime runs drip from the bed joints.

**Trap.** `bricks` with `height_var` makes every course the same height and every block the same length: a brick wall, not ashlar. Per-block weathering looks patchy; broad `fbm` weathering across blocks reads as rain and soot.

### One irregular dent in a corrugated sheet

**Trick.** A dent is several overlapping `points(..., profile="dome", combine="add")` domes, blurred and warped into one lobed blob. It does two things to the height: it flattens the corrugation inside (`ridge * (1 - 0.8 * flat)`) and pushes the sheet in (`- 0.9 * dent`). The fold is the band where the dent starts (`dent.smoothstep(a, b) - dent.smoothstep(c, d)`), and the paint cracks only in parts of it.

**Trap.** One dome is a perfect round crater. A dent added on top of the corrugation keeps the ribs running straight through it, which metal does not do.

### One irregular stain from several overlapping domes

**Trick.** Several overlapping domes (`combine="add"`), warped, are the density for one `colonies` blob with `levels=2`: it gets a lobed, liquid outline and a few satellite drops. The darkness inside follows the domes (pooled deepest where they overlap) and the stain is glossier than the concrete. A `keep` mask from the same domes removes stray specks far away.

**Trap.** One dome gives a round stain; thresholded noise gives several unrelated stains. `levels=3` on a small blob adds square-looking specks at the rim.

### Rubber scuffs on a floor (varied curved marks)

**Trick.** Two `scatter(shape="line")` sets, short heel taps (`profile="cone"`, soft ends) and long drag marks (`aspect=0.12`), each bent by two warps so no mark is straight, broken along their length by noise, thinned out by a slow busy-area mask and blurred a little: rubber smears, it never leaves a crisp line. At 1 m per tile a mark is 2 to 10 cm long and 3 to 10 texels wide.

**Trap.** One scatter of identical dashes reads as a pattern of scratches; marks thinner than two texels disappear at 512 px or read as hairs.

### A wandering worn path inside a strip

**Trick.** The path's centre line is a sum of `sin` waves with whole periods across the tile (`0.1 * sin(x * 2 pi + a) + 0.03 * sin(x * 6 pi + b)`), so it wanders and still tiles; keep amplitude times frequency below about 0.6, or the path kinks into zigzags. Distance from the line plus noise gives a ragged width, a trampled band beside the bare one keeps the edge soft, and `tile="x"` makes it a strip.

**Trap.** `fbm` thresholds give patches, not a path; `aniso_noise` stretched along x gives a straight stripe.

### Tyre marks that do not stripe

**Trick.** Each pass is two wheel paths around a `sin` centre line, pressed in with a broad profile, mud pushed up beside them (`ruts.blur - ruts`), a warped tread across the track and a slow `aniso_noise` that makes the pressure come and go. A second, older pass a little off the first breaks the parallel lines. The wet ruts are a normal blend of dark mud at partial strength, glossier than the field.

**Trap.** Two straight dark lines read as road markings. A `multiply` with a dark hex darkens far more than it reads (W251); use a normal blend at partial strength.

### Moss in beds (clusters of cushions)

**Trick.** A slow `fbm` (warped) decides where the moss took hold; `colonies(form="cushion", size=0.03, cover=0.9)` packs many small cushions inside those beds, each its own shade (`moss.random`), and `feather=0.4` thins out the beds' edges instead of cutting them. A damp multiply under the beds darkens the stone around them.

**Trap.** One big `colonies` mask with noise reads as green paint; uniform small cushions everywhere read as a speckle.

### Up-facing ledges from the height (snow on a rock-faced wall)

**Trick.** `(h.offset(shift=(0, -d)) - h)` is how much the height rises from a texel to the one `d` below it: positive on faces that look up (towards the top of the picture), so `.levels(0, k)` is an up-facing mask straight from the procedural height. Blurred and broken with a little noise, it puts snow on the top of every block and on the upper sides of the bumps of the pitched faces. The same idiom gives dust on ledges, or (with `shift=(0, d)`) the down-facing undersides for soot and drip lines.

**Trap.** Snow from noise ignores the shape of the stone; `curvature` finds tops in every direction, not only the up-facing ones.

### Pale deposit on a white surface (roughness carries it)

**Trick.** On white glazed tiles the limescale is nearly the same colour, so it is carried by roughness (0.08 glaze, 0.65 deposit) and a little height: dried splash drops (`scatter`, `profile="dome"`) and the runs below them (`trickle`). The albedo differs by only a few percent.

**Trap.** A grey or yellow albedo for the deposit reads as dirt. A white surface has no room to get lighter: the contrast must come from the gloss.

### Cotton, linen, canvas (fine plain weave)

**Trick.** The weave is almost too fine to see (24 threads per cm), so what one sees is the yarn: thick and thin places draw short faint lines each way. Two stretched noises along the threads (`down`, `over`), one short, one a hand long, a few percent of brightness each, the ones across weaker; `w.across` picks the one of the thread on top. Canvas: `count` 10 to 15 per cm and `relief` twice as much.

**Trap.** Lines as strong as they look close up on a scan: at 10 % the cloth turns into plaid, and separate pale strokes look like rain. One plain colour with a grid of noise is paper.

### Burlap sack (loose jute, holes, stains)

**Trick.** `weave` at the real thread count (five to the centimetre: 120 on 25 cm), threads a little narrower than their space (`width=0.86`) so the holes show, `rough=1` for hand-spun yarn, thick and thin, `hairs=0.8`. `1 - w.height` is the hole: dark, it is the inside of the sack. Every thread its own shade (`tile_random(w.id)`), a damp stain and dust as large soft patches over all of it.

**Trap.** Threads exactly as wide as their space: canvas. Black holes with sharp edges: some fibres always cross them.

### Buttoned sofa (striped cloth over padding)

**Trick.** Shape first: `tufted` makes the padding, the buttons, the tucks between them and the creases that run out from each button. The cloth is made flat (`weave`, uneven stripes from a long thin `aniso_noise`, a few pale flecks) and then follows the shape: `warp(cloth, by=t.pull, amount=0.2)` draws the stripes in at the buttons, shifts them where a tuck swallows some, and turns the piece each button is covered with. `t.rub` is where the cloth is stretched tight: pale and duller there, mostly below the buttons.

**Trap.** Stripes that run straight through a dent: the seat then looks printed on. A dark ring around every button: the gap is seen by its shadow, so leave `t.line` faint. Flat `relief`: a deep sofa is a tenth of the tile here, 20 cm in two metres.

### Plush carpet (cut wool pile, trodden)

**Trick.** `pile` draws every tuft as a bundle of strands that leans, bends and hides the ones under it: 160 tufts on 25 cm, 64 strands each, opened up far (`splay=0.95`), nearly all lying one way (`angle`, little `stray`) with partings along it (`clump`). Wool is soft: its fibres are seen by their colour more than by their shadow, so the height is a mix of `p.height` and a slightly blurred copy, and `p.tone` carries the strands. On top what every old carpet has: hairs, lint, a slightly different gray in patches.

**Trap.** All of the height blurred: from afar the carpet turns into dimples. One flat gray with noise on it. Tufts upright and all alike: that is a new brush.

### Terry towel (loops of spun yarn)

**Trick.** The same tool with `kind="loop"`: yarn goes up and comes down again, its 14 strands wind round each other (`twist=0.6`), and every loop lies its own way (`stray=1`). `p.gap` darkens the backing between the loops. Where the towel is worn it is a little flatter and grayer, by the same mask in height and colour.

**Trap.** Loops in rows, all the same: a towel out of the packet at best. Tight, smooth yarn (`splay=0`): plastic rope.
