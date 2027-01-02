# Included materials

The folder [presets](../presets) holds 24 finished recipes. Copy one, change it, and keep the original:

```
cp presets/old_brick_wall.pat my_wall.pat
patina gui my_wall.pat                 # change it and watch
patina sheet my_wall.pat               # or draw it once
```

(On Windows, `copy presets\old_brick_wall.pat my_wall.pat`.)

The "turn first" lines below name the numbers that change the look most. In some recipes they are named values at the top, which show up as sliders. In the others they sit inside a line; edit them there, or find them under **Values** on [the Patina page](The-Patina-Page.md). How each material works: [docs/cookbook.md](../docs/cookbook.md).

## Walls, rock and ground

### old_brick_wall

![old brick wall](../docs/cookbook/old_brick_wall.png)

An old wall, 2 m across, of salvaged bricks from many houses in thick smeared mortar, with soot and lime bloom.
Turn first: `variety` (how much one brick differs from the next), `smear` (mortar on the bricks), `spalled` (bricks that lost their skin) and `rows` (courses).

### red_brick_wall

![red brick wall](../docs/cookbook/red_brick_wall.png)

A clean wall of factory bricks, 2 m across, with a few pale and overburnt ones.
Turn first: `rows`, the clay colours in `ramp`, `chips`, and `bond` in `bricks` (running, flemish, english, stack and others).

### rustic_brick_wall

![rustic brick wall](../docs/cookbook/rustic_brick_wall.png)

Drag-faced buff bricks with torn skin, smoky middles and spots of melted iron; the joints lie back.
Turn first: `torn`, `spots`, `recess` (how far the mortar lies back) and the clay colours in `ramp`.

### rough_stone_wall

![rough stone wall](../docs/cookbook/rough_stone_wall.png)

Broken field stones in lime mortar, 2 m across.
Turn first: `size`, `layered` (share of flat, slaty stones), `mortar` (raked out or nearly drowned), and the four stone colours.

### layered_rock

![layered rock](../docs/cookbook/layered_rock.png)

A rock face of tilted plates that break off in long ledges, with silt on the ledges.
Turn first: `size=0.3` and `stretch=4` in `broken_plates`, and the colours in `brown`.

### stained_concrete

![stained concrete](../docs/cookbook/stained_concrete.png)

A cast concrete wall, 4 m wide, with rain and soot running down from the top. It repeats sideways only.
Turn first: `holes`, `joint` (height of the pour line), `reach` and `dark` (how far the stains run and how strong), `grey`.

### old_asphalt_road

![old asphalt road](../docs/cookbook/old_asphalt_road.png)

Five metres of road with wheel tracks, cracks and a worn yellow line.
Turn first: `stones`, `lost` (paint worn away), `opened` (crack width), `tired` (side cracks).

### rocky_ground

![rocky ground](../docs/cookbook/rocky_ground.png)

Broken stones and gravel with creeping weeds, tufts of grass and dead stalks, 2 m across.
Turn first: `size=0.046` in `rocks` (stone size), and `count=` in the `plants` lines.

### mud_plates_tilted

![dried mud](../docs/cookbook/mud_plates_tilted.png)

Cracked dry mud, each plate tilted and shaded its own way.
Turn first: `scale=6` (how many plates) and `width=0.006` (crack width) in `fractures`, and the colours in `tone`.

### fresh_snow

![fresh snow](../docs/cookbook/fresh_snow.png)

Snow, 50 cm across, built crystal by crystal. It is the most hand-written of the recipes.
Turn first: the two colours in the `white = mix(...)` line, and `relief` in the last line.

## Wood

### fence_boards

![fence boards](../docs/cookbook/fence_boards.png)

Silvered upright boards with grain, knots, nails and rust runs. It repeats sideways only.
Turn first: `count=(9, 1)` in `planks`, `knots=0.35` and `checks=0.3` in `wood_grain`.

### peeling_paint

![peeling paint](../docs/cookbook/peeling_paint.png)

Teal paint coming off weathered boards along the grain.
Turn first: `amount=0.42` in the `paint` line and `amount=0.32` in the `prime` line (how much has come off), and the colours in `teal`.

### driftwood

![driftwood](../docs/cookbook/driftwood.png)

Sun-bleached sticks and wood chips on dark soil, 1 m across.
Turn first: `size=0.12` in `debris` (longest pieces), and the colours in `wood = palette(...)`.

### furrowed_bark

![furrowed bark](../docs/cookbook/furrowed_bark.png)

The bark of an old tree, 2 m round the trunk and 2 m up it: ridges that fork and join, red-brown layers in the furrows, grey lichen.
Turn first: `furrows` (how wide they are), `splits` (cracks across the ridges), `lichen`, and the colours in `grey` and `red`.

## Metal

### scaling_rust

![scaling rust](../docs/cookbook/scaling_rust.png)

Thick old steel that rusts away in scales, with fresh orange where one came off.
Turn first: `size=0.1` in `broken_plates`, and the colours in `crust`.

### tread_plate

![tread plate](../docs/cookbook/tread_plate.png)

Diamond tread plate with tops polished by feet and grime in the flats.
Turn first: `count=8` in `repeat` (how many cells), and `roughness=` in the `plate` line.

### hammered_copper

![hammered copper](../docs/cookbook/hammered_copper.png)

Hammered copper with brown tarnish and powdery green where water stood.
Turn first: `green`.

## Cloth, leather and other things

### raw_meat

![raw meat](../docs/cookbook/raw_meat.png)

Wet muscle, 25 cm across: fine straight strands in long flat muscles, with seams of fat and a thin torn skin between them.
Turn first: `webs` (how much skin is left), `fat`, `rows` (how many muscles), and the colours in `red`, `lard` and `skin`.

### denim

![denim](../docs/cookbook/denim.png)

Washed blue jeans cloth, 15 cm across, woven thread by thread and rubbed pale on top of the yarn.
Turn first: the number `- 1.35` in `worn` (-1.8 = hardly worn), the colours in `blue` and `white`, and `shrunk=` in `weave`.

### jute_net

![jute net](../docs/cookbook/jute_net.png)

A loose hand-spun net with stray hairs.
Turn first: `count=48` and `rows=54` in `weave`, `hairs=1`, and the colours in `yarn`.

### tarpaulin

![tarpaulin](../docs/cookbook/tarpaulin.png)

A green tarp of two sewn strips, folded for years and spread out again. `check` shows one warning (W271) for this recipe; it still renders.
Turn first: `count=(6, 7)` and `crumple=0.5` in `folded`, and the two greens in `cloth`.

### tufted_leather

![tufted leather](../docs/cookbook/tufted_leather.png)

A black buttoned leather seat.
Turn first: `count=(3, 3)`, `button=`, `plump=` and `wrinkle=` in `tufted`.

### leather_folds

![leather folds](../docs/cookbook/leather_folds.png)

Soft brown leather with round folds over a pebbled grain.
Turn first: `count=22` in `folds`, and the two colours in `tone`.

### terrazzo

![terrazzo](../docs/cookbook/terrazzo.png)

Marble chips in cement, ground flat and polished.
Turn first: the colours in `pick`, and `scale=12` and `scale=36` (chip sizes).

## Want more?

The ten [starts](Remaking-a-Texture.md) are another set of recipes, made for copying an old texture. To build one of your own, see [Recipe basics](Recipe-Basics.md).
