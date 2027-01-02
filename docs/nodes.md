# Node reference

Generated from the node registry by `python -m patina.docs_gen`. Do not edit by hand;
`tests/test_docs_gen.py` fails when this page is out of date.

Every picture is the node at 128 px with its default parameters (lavapipe). Nodes that take
inputs get standard ones (the recipe line under the picture). Gray shows 0..1 as black..white
(stretched to its own range when it leaves 0..1); Color is sRGB; ids are a colour per id.

The same text is printed by `patina describe NAME` and the MCP tool `describe_node`.

| Node | Category | What it does |
|---|---|---|
| [`aniso_noise`](#aniso_noise) | noise | Streaky noise: scale = (cells along x, cells along y) per tile, and the streaks run along the axis with fewer cells ((3, 200) horizontal, (200, 3) vertical); every row (or column) of cells is a soft random line with its own brightness changes. Values in [0, 1] around 0.5 (mostly 0.2-0.8 with the defaults); use levels for more contrast. For brushed metal roughness. |
| [`cracks3d`](#cracks3d) | noise | A net of cracks on a surface: position (prop.position, metres) and normal (prop.normal_ws) in, continuous across UV cuts. far = distance to the nearest crack along the surface, in cell widths (divide by scale for metres), so a line `far / scale < 0.0001` is equally wide everywhere; worley3d's edge swells where cells meet. id: one random gray per piece. Bend the position with fbm3d first, else the cracks are straight. |
| [`fbm`](#fbm) | noise | Fractal noise: octaves of the basis noise, each twice as fine and gain times weaker, in [0, 1]. perlin and value octaves sit on grids tilted about 27 degrees (alternating), so no straight lines or blocky shapes along the tile edges. Contrast is low (5-95% of values: fbm 0.35-0.65, ridged 0.15-0.85, billow 0.2-0.7, turbulence 0.1-0.4); follow it with levels or auto_levels to use the full range. |
| [`fbm3d`](#fbm3d) | noise | 3D fractal noise of a position (prop.position, metres): continuous across UV cuts, so it is the noise for atlas materials. scale is cycles per metre; result in [0, 1] (fbm mode mostly 0.3-0.7: follow it with levels). |
| [`fine_detail`](#fine_detail) | noise | The close-up detail that makes a surface look real: real materials keep about the same contrast in every size of detail, from blotches down to single pixels, while fbm fades with every octave and leaves surfaces smooth. d = fine_detail(id=m.id); albedo = colour * (0.5 + d.tone). tone: brightness, 0..1 around 0.5. tint: a second, independent field to mix two related colours by. height: the relief, equally steep at every size: add a little (0.05-0.2 of the relief). specks: the pale grains. pits, cracks: masks of small holes and hairline cracks (they are in height too; darken them, dirt sits there). bumps: mask of the lumps (in height too; give them a colour of their own, on old brick they are darker and greyer). id: every brick, board or stone gets its own, nothing runs over a joint. Use one per material and layer (brick and mortar each their own seed). |
| [`perlin`](#perlin) | noise | Smooth periodic gradient (Perlin) noise around 0.5, in [0, 1]; freq cells across the tile. |
| [`value_noise`](#value_noise) | noise | Soft blotchy noise: random gray values on a grid of freq x freq cells, blended between grid points. Values in [0, 1], mean about 0.5; blockier and less even than perlin. |
| [`white_noise`](#white_noise) | noise | Uncorrelated random gray value per cell of a cells x cells grid (hard-edged, no smoothing), uniform in [0, 1). Use for grain, dithering, sparkle masks (threshold it) or per-cell jitter. Cells wider than about 2 texels show as hard square blocks: for speckle use cells = the render size, or blur it by about half a cell (W274 reports cells 2 to 16 texels wide read without a blur). |
| [`wood_grain`](#wood_grain) | noise | Wood grain that behaves like timber: a board is a flat cut through a log's growth rings, so it shows long cathedral arches over the pith and close straight lines beside it, with fibres down to the texel, pores, knots the grain flows around, and drying splits. Give it the boards: b = planks(...); w = wood_grain(uv=b.uv, id=b.id). Each id gets its own grain, ring spacing, knots and splits, cut at the board's edge, and the grain follows the board's longer side. Works with tiles and ashlar too. grain: 0 = eroded early wood, 1 = raised late wood; use it as the ramp or mix weight. height: micro relief (splits go to 0), add a little of it to the board's height: b.height * 0.7 + w.height * 0.3 * (1 - b.gap). checks: mask of the splits. knots: mask of the knots. Without uv and id the tile is one sheet of straight-grained wood. Use this instead of sin() or fbm rings, which look like oil on water. |
| [`worley`](#worley) | noise | Cellular (Voronoi) noise on scale x scale jittered cells. f1 = distance to the nearest cell point (0 at each point, about 0.5-1 at cell borders: dark dots in bright cells); f2 = distance to the second nearest (mostly 0.4-1.2); edge = f2 - f1 (0 exactly on the cell borders, brighter inside: threshold it for cracks and grout lines, invert it for raised cells); id = one random gray in [0, 1) per cell (flat patches, for per-stone colour, input to tile_random); border = straight-line distance to the cell's own polygon outline (0 on the outline, up to about 0.7 at the middle of big cells): unlike edge its width does not depend on the neighbouring cell, so border.smoothstep(0, 0.08) gives crisp angular stones or chippings with an even gap. Distances are about cell widths, scaled per metric so f1 and edge stay within [0, 1] in 99.9% of texels for every metric. Units: a distance d of f1, f2, edge or border is d / scale of the tile width, while blur sigma, radius and width parameters are tile widths: border.smoothstep(0, 0.06) at scale 6 is a gap of about 0.06 / 6 = 0.01 of the tile, and a blur(0.014) after it closes that gap; blur by at most a third of the gap. stretch makes long cells (bark plates, checks, long stones): scale cells across and scale / stretch along `along`; f1, f2 and edge then stretch with the cells, while border stays a true distance in widths across, so its gaps are even on every side. The borders are ruled straight unless bend is set: use it for anything that grew, cracked or broke. |
| [`worley3d`](#worley3d) | noise | 3D cellular (Voronoi) noise of a position (prop.position, metres), continuous across UV cuts. f1 / f2: distance to the nearest / second nearest cell point in cell widths (f1 mostly 0-0.9); edge = f2 - f1 (0 on cell borders; for lines of even width take cracks3d); id: one random gray per cell. |
| [`aggregate`](#aggregate) | pattern | Broken stone in a binder: asphalt, exposed aggregate concrete, terrazzo, chippings, resin gravel, a gravel bed. Stones of every size from size down to smallest, small ones only where the large ones leave room, each with straight breaks, its own lean and its own number; none is ever cut by another. height: the binder lies at 0.6; relief = 2 x size is true to scale (relief in tile widths). id: one per stone, 0 = binder: colour each stone with tile_random(a.id).value into a ramp with few dark, few pale ones. stone: 1 where stone shows, 0 = binder. hole: how deep a gap is (0.65 = one stone is missing, 1 = down in a crack): dark, rough, no paint. gone (0..1): stones that have fallen out, always whole ones: 0.2 = a fifth of them, above 0.5 the binder goes too, 1 = an open crack; give it crack_open(...).gone and the crack gets the ragged edge of the stones. expose (0..1): times proud, stone by stone: 0 = polished wheel track, 1 = weathered. For loose stones that lie on each other take rocks. |
| [`ashlar`](#ashlar) | pattern | Stone blocks in courses of different heights, the blocks of each course of different lengths: coursed ashlar, squared rubble, rock-faced concrete block, a bridge or castle wall. Same outputs as tiles (height, id = 1 + course x count[0] + block, edge, uv inside the block, parity), so tile_random(a.id), a.pick(...) and a.uv work as on bricks. Courses start at the image's top edge (course 0 is the top one); the tile wraps. course_var = 0 and length_var = 0 is a brick bond. Rubble: add size_var (uneven joints) and corner. Rock-faced fronts: a wide bevel and a pitched face (see the cookbook "ashlar wall"). |
| [`brick_faces`](#brick_faces) | pattern | Turns flat pieces into fired bricks that stand out of their joints: common brick, clinker, old salvaged brick, blocks, brick floors. Give it the id of any layout: the bricks patina measure --rows found, masonry(...).id, tiles, hex. Every brick gets a face of its own: tilt and gentle dips, drag marks of the clay lengthwise, folds, pits, a sharp crumbled arris; some are nearly whole, others have lost a corner, a piece of an edge or their fired skin. Follow it with fill_joints(b.height, id=b.id, size=the same, sag=0.5) for the mortar. height: 0 = plane of the joints, relief = size is true to scale. id: 0 outside of the crumbled outline; piece: the same without the 0 (tile_random, palette(id=): each brick its own colour). tone: colour * (0.5 + b.tone), firing clouds, grain, dark hollows. chip: broken places, which show paler clay: mix(skin, fresh, 0.5 * b.chip). holes: pits and folds (dirt). edge: 1 on the outline. A piece narrower than a third of size is left to the mortar. For large blocks give the size of a common brick beside them, or the damage grows with them; for broken stone take stone_faces. |
| [`bricks`](#bricks) | pattern | A brick wall, brick by brick: modern, rustic, hand-made, salvaged. Laid in a bond, or on the bricks patina measure --rows bricks found in a picture (id=, size= the height of a course). Most bricks are ordinary and a few are not: rough, chipped, overburnt. Mortar clings to them, sandy where its skin has washed off, and fills what broke off. height / 7 = 1 cm on a wall of ordinary bricks: relief = size, or 1 / courses. The colours are yours, the masks say where: clay * 2 * mix(dark, pale, b.mottle), the same with b.speck; mix(clay, smoke, b.core), b.band (where other bricks lay across in the kiln), b.spots (melted iron, nearly black), b.chip (fresh clay), b.film (mortar left on the brick: mix(clay, mortar, 0.5 * b.film)); then both times 0.5 + b.tone, and mix(mortar, clay, b.brick). piece is the number of the brick, also in the joint beside it: tile_random(b.piece) gives each its own colour. patina start bricks PICTURE does all of this from a photo. |
| [`broken_plates`](#broken_plates) | pattern | Broken plates that lie over each other, from large to small: a layered rock face, slate, shale, bark, scaling rust, old coats of paint, plaster that comes off in sheets. Each is thick where it broke off and runs out into the surface behind it, so there are ledges with a light and a dark side and no outlines. height: relief = size / 4 for rock, size / 10 for slate, rust and paint; add a broad fbm (the face bulges) and fine_detail (the grain), both are missing here. id: one per plate, 0 = the surface under all of them (tile_random: every sheet its own shade). lip: 1 on the broken faces: paler, fresher, rougher. scar: 1 where a flake came off and left a hollow: fresh colour. gap: the dark slit under a crisp edge. Dust and silt lie on the ledges: weather, or a mask from height - blur. For stones that lie loose take rocks, for skins torn off one body peel_off. |
| [`by_place`](#by_place) | pattern | Values or colours by place: a coarse table (up to 96 x 96 cells) spread over the tile, with borders that wander, so the grid does not show. How bright, how dirty, how worn, how overgrown each area is, as measured from an original by patina measure or written by hand. Multiply a colour with it, or give it to density=, amount=, mask= of other nodes. It holds large areas only; the detail is made by the other nodes. |
| [`cast_concrete`](#cast_concrete) | pattern | Concrete as it comes out of the form, cut into the relief: few and uneven blow holes in swarms, round tie holes with a chipped rim, level joints between two pours that open and crumble in places, patches where the skin has weathered off, and a skin that stays calm over most of the wall. height: relief = size is true to scale. tone: colour * (0.5 + c.tone). holes: 0..1, dirt in blow holes, joints and tie holes: mix(grey, dark, c.holes * 0.9). ties: the tie holes alone (plug them, rust). drips: where water seeps out: water_stains(source=c.drips, length=0.08, width=0.02). sand: where the skin is gone (rougher, warmer). density: where the blow holes are, 0.5 = as usual. broken: where the joints have broken out, 0..1, instead of crumbled. Rain from the top edge: water_stains(surface=c.tone). For cracks add crack_line or fractures, for board marks planks. |
| [`colonies`](#colonies) | pattern | Natural patches that grow and merge: lichen, verdigris, salt crust, rust bloom, paint peel, lost granules, puddles. Colonies of several sizes (many small, few large) with lobed outlines and broken fractal edges (bays, spurs, satellite specks), merging where they meet; not stickers or blurred noise. mask: the patches, a hard edge one texel wide. rim: 1 at the outline fading inwards over rim_width (a lichen's pale growing edge, a salt tide line, the lifted lip of peeling paint). height: rises from the outline over rim_width to a crust shaped by interior. interior: crystals, crust plates or mottling of about grain (0..1, everywhere; use it inside the mask). id: one per colony (0 outside); random: a value in 0..1 per colony, for tone; radial: 0 at a colony's centre to 1 at its outline (paler or darker centres, zones, growth falloff). Optional density (Gray 0..1) decides where colonies grow: each colony is centred on it (drawn inside its cell in proportion to density, so thin joints, pits and board ends get colonies along them) and the cover is about the amount figure times the density's mean; with follow, how far they spread: cavities for verdigris and dirt, joints for salt and moss, one side for lichen. |
| [`crack_line`](#crack_line) | pattern | One crack between two chosen points (a crack across a wall or a slab, not a network and not a line that wraps round the tile), or, with count, one crack in each of exactly round(chance x cells) grid cells that line up with tiles(count=..., align=...) (cracked floor tiles: a predictable number, each cut at its tile's border). The crack wanders (wiggle), changes width (width_var), narrows to its ends (taper) and sends side cracks (branches, branch_length). depth: a groove with broken walls (rough), 1 at the centre of the crack (lower where it is narrow), 0 elsewhere; subtract it from height and use it as a dark mask. dist: distance to the crack's centre line in tile widths (0..0.5) in cells that have a crack, 0.5 elsewhere (dirt along the crack: 1 - dist.smoothstep(0, 0.01)). along: 0 at start to 1 at end on the crack itself, 0 off it (a side crack has the value where it leaves). id: 1 + the cell's index in cells with a crack (the whole cell), 0 elsewhere. With count (1, 1) the crack tiles: a part past the tile edge shows on the other side, as on the next tile of a wall (a strip, material(tile="x"), wraps it across only). |
| [`debris`](#debris) | pattern | Sticks, split wood and chips that lie on each other: driftwood, forest litter, wood chips, a pile of twigs, building waste, straw. Large ones rest on the high places of what is under them and bridge the gaps, small litter fills those, a few small ones lie on top. height: relief = size is true to scale. id: one per piece, 0 = the ground (tile_random, palette(id=) and fine_detail(id=): each piece its own colour). cover: 1 where a piece lies. uv: x along the piece, y across it. grain: fibres along the piece, 0..1, mean 0.5: colour * (0.35 + 1.1 * w.grain). crack: drying cracks (dark). end: 1 at the broken ends and where flakes came off (paler, fresher). tint: 0..1, mean 0.5, colour that changes along each piece. large: length of the piece against size (large ones bleached, small ones dark and damp). density: 0..1, which pieces are there, always whole ones. ground: a height under the heap, in the unit of the output, the pieces lie on it (rocks: height * its relief / size). For blades, needles and leaves take plants, for stones rocks. |
| [`fill_joints`](#fill_joints) | pattern | Mortar between stones or bricks that already have a height: stone_faces, or any units that stand out of a gap (id 0 = the gap). It is a rough surface of its own and whichever is higher shows, so the border is ragged as in a real wall: it climbs onto the edges here, shrank away with a dark gap there, low corners drown in it. height: both together, for the material, in the unit of the height given; size: the size of stone_faces (otherwise the relief of the material). stone: 1 where the stone shows: mix(lime, rock, j.stone). tone: the shade of the mortar: lime_colour * (0.5 + j.tone). film: lime left on the faces near the joints: mix(rock, lime, 0.6 * j.film). holes: cracks and pits of the mortar (dirt). fill: the surface of the mortar alone. masonry has mortar of its own; this one is for stones. |
| [`folded`](#folded) | pattern | Tarpaulin, canvas, a bed sheet, paper, a flag: a sheet that was folded up and spread out again. Its shape is worked out as cloth finds it (it bends, but does not stretch), so panels tilt, folds run from crossing to crossing, and sharp crumples have flat faces between them. height: 0.5 = lying flat; with relief = a fifth of a panel (0.04 for five panels) the slopes are true, less = pressed flat. crease: 1 on the lines of the folds and on sharp crumples, broken up as rubbed cloth is: make it paler or bare there. Weave or grain goes on top: height = f.height + 0.01 * w.height. |
| [`fractures`](#fractures) | pattern | Cracks: a network of fractures around plates (mode network) or count long fractures across the tile (mode lines), each with finer secondary cracks that branch off and end at random corners. depth: a groove with broken walls (rough), 1 at the centre of a main crack (secondary cracks 0.7), 0 elsewhere; subtract it from height and use it as a dark mask. dist: distance to the nearest crack centre line in tile widths (0..0.5), for plates that curl up or dirt that collects along cracks (the mask does not change it). id: one per plate (network; 1 everywhere in lines mode), for tile_random: per-plate tone, height, curl. uv: position inside the plate from its centre point, in plate widths (about -0.7..0.7; lines mode 0): a per-plate tilt is uv.x * a + uv.y * b with a, b from tile_random(id). crack_id: one per crack segment, the crack nearest to the texel (a network edge between two plates, a quarter-tile piece of a long fracture, or a secondary crack edge): tile_random(crack_id).value.threshold(0.6) picks segments, for sealed cracks or weeds in some of them. Optional mask (Gray 0..1, read per texel): depth is multiplied by it, so cracks stop at its edge (inside chosen tiles: tiles(...).edge and tile_random(...id) thresholded). |
| [`hex`](#hex) | pattern | Hexagonal tiles, pointy top, every other row shifted half a hexagon, stretched to fill the tile. Same outputs as tiles (height, id, edge, uv in the hexagon's bounding box). Use for hex floor tiles, honeycomb, scales. |
| [`interference`](#interference) | pattern | Interference of several seeded waves, 0.5 + 0.5 x mean of cosines, in [0, 1]. Radial sources give overlapping ripples; planar gives moire and caustic-like bands. |
| [`layout`](#layout) | pattern | Parts at exact places, laid over each other: riveted girders, plates, door and window frames, panels, lattices, trims, a texture atlas that has to match an old one to the pixel. height: how they lie. mask: 1 where there is a part, 0 in the gaps (opacity=x.mask). id: one per part and per rivet (tile_random gives each its own shade). edge: 1 at a part's outline, 0 further in: bare, chipped edges. dots: the rivets and other rows. uv: along (x) and across (y) each part, for brush strokes and grain. color: the c=#rrggbb of each part (white where none is given): boards or bricks that each have the colour of the original. Everything is exact and new: wear comes from weather(x.height), peel_off, fine_detail. |
| [`masonry`](#masonry) | pattern | An old wall, unit by unit: use it for any block or stone wall that is not brand new; brick walls are bricks. Every unit is laid a little off, stiff and with straight edges that are broken in single places, with its own chips, dips, pits and dark blisters; the mortar is a second, sandy surface that sags between the units, is smeared over a few of them and has come away from others in narrow, really deep gaps, so no two joints are alike. height: both together (relief of about 0.4 / courses fits; units, mortar: each surface alone). gap: mask of the mortar. film: dirt and lime on the faces, a rim round every unit and patches: a dull layer, mask film * 0.7. pits: holes, blisters and cracks: darken them. damage: broken places (fresh, paler or darker) and worn mortar. tone: 0..1 for the colour ramp (own shade of each unit, drift over the wall, blotches inside). id, uv as tiles: vary the hue as well with tile_random(m.id), and give each unit its own fine_detail(id=m.id). id=: any pieces that another node laid out (the cut stones of recess, hex, worley or tiles ids, a pick of them) instead of courses; they get the same joints, broken edges and faces, count then says how many such pieces would fill the tile, 0 is no piece. Join plans with mix_id: pieces in one plane belong in one masonry, or the joint between them is cut in half. back=: how far a piece lies behind the front, in units of height (0.2 = 1/5 of its range); the mortar slopes from one to the next. For new, regular work (tiled bathrooms) take tiles. Do not warp it: units stay straight, their edges have their chips already. |
| [`pile`](#pile) | pattern | Pile: carpet, plush, velvet, a towel, fleece, artificial turf, strand by strand. Every tuft is a bundle of strands that leans its own way, lies against its neighbours and hides what is under it. height: 1 = the tallest tips, 0 = the backing; relief = 1.5 tufts deep: 1.5 / count. id: one per tuft, 0 where the bare backing shows. tone: colour with mix(dark, light, p.tone), strand by strand, dark at the root. gap: 1 down between the tufts: darker, dust and crumbs lie there. Loose hairs and lint on top: scratches. |
| [`planks`](#planks) | pattern | Floorboards or wall planks: horizontal rows of boards whose ends fall at random places in each row. Outputs as tiles (height, id per board, edge, uv along the board) plus gap: a crisp mask of the open trench between boards, 1 in it and 0 on the bevel and the face (edge also ramps over the bevel). For the wood itself feed both uv and id into wood_grain(uv=b.uv, id=b.id): every board then has its own grain, cut at its edges. Boards of different widths: width_var; no end joints: joints=False; joints in steps: stagger. count=(1, N) still gives every row one end joint. Where the rows sit: like tiles with the default align="center", the row borders are at y = (j + 0.5) / count[1], half a row in from the image edge (the first row straddles the top edge), so a second grid that lines up with the boards (nails, a mask per row) is tiles(count=(n, count[1])) with the default align; width_var moves each border by up to width_var / 2 of a row. Board ends fall near x = (k + 0.5) / count[0], each moved by up to length_var / 2 of a board length per row; id is 1 + row x count[0] + board. direction="y" stands the boards up (fences, vertical cladding): the same layout with x and y swapped. |
| [`plants`](#plants) | pattern | Grass, weeds, ground cover and creepers, seen from above: each plant is grown leaf by leaf, no two alike, with real overlaps. Put them where they belong with density (in the gaps between stones: 1 - cavity(...); along a kerb; on soil), read at each root. height: how the leaves lie, pressed flat (a height map has no air under a blade, so at full height each would be a wall): at most three times leaf, in units of size, so lay it on with size / relief of the material. leaf, stem: masks of the two, soft at the edges. dry: 1 = dead, 0 = green, tips in between. id: one per leaf, blade or piece of stem (tile_random for its green); plant: one per plant (some dry, some fresh). uv.x: along the leaf, uv.y: across it, 0.5 = the midrib. tip: 0 at the root, 1 at the ends of the plant (reddish or dry at the root, pale young tips). Lay them over the ground as a layer with height = ground.blur + a little of plants.height, so they follow it. |
| [`points`](#points) | pattern | Draws a mark at each position in a list: holes in a row, tie holes in formwork, rivets on a seam, one polished spot, where rust runs or water stains start. Same shapes, profiles and outputs as scatter, at chosen spots instead of random ones. height: the marks (0 between them; with the flat profile a mask); id: 1 + the index of the mark in the list (0 where none), so tile_random(p.id) or a mark's own value picks some of them; uv: position inside the mark, (0, 0) at its centre, about -1..1 over its size. A mark across the tile border wraps to the other side, so the result tiles. Runs from the marks: seep(p.height, angle=90) (fingers with crisp ends) or smear(p.height, angle=90) (a soft fade). |
| [`recess`](#recess) | pattern | Windows, arches, niches, doors, panels, cut into a wall with real depth, or, with add, parts that stand out: pillars, string courses, quoins, sills. Every copy has its own size, lean and crooked edges. depth: 0 on the wall's face, 1 at the back, sloping over reveal. mask: the opening. surround: the band around it. sill: the ledge below; with stones they are cut stones, going on round the corner into the opening: block is one id per stone, 0 elsewhere, and masonry(id=mix_id(wall ids, r.block, max(r.surround, r.sill, r.mask))) builds them together with the wall. uv: 0..1 inside, y down; id: one per copy, 0 outside. Give the depth its real size: with material(relief=0.01 / tile_size_in_metres, tile_size=...) one height unit is a centimetre. What lies at the back is another surface than the wall and gets a pattern of its own: wall m, a window 20 cm deep walled up with b is mix(m.height * 5, b.height * 5 - 20 * w.depth, w.mask), its ids mix_id(m.id, b.id, w.mask); a pillar 15 cm thick is + 15 * p.depth. The wall's own height minus the depth lets its joints run on through the opening (W293). |
| [`rings`](#rings) | pattern | Concentric rings in [0, 1] around center, freq rings per tile width. True circles out to 0.3 of the tile from the centre; beyond that they round off into squares so the pattern wraps smoothly. Use for ripples, tree rings, target patterns, hammered dents. |
| [`rocks`](#rocks) | pattern | Rocky ground, scree, crushed stone, rubble, gravel, a river bed: broken solids with facets and edges, each tilted its own way, packed from large to small, the higher ones hiding what lies behind them. For stones laid in mortar take masonry(style="rubble"); for flat stamps scatter. height: with relief = size the proportions are true. id: one per stone (tile_random for its shade, fine_detail(id=) for its grain). face: one per broken face of a stone (tile_random(face): a stained old face beside a fresh break, paler or darker by a little). ground: 1 where the soil shows. large: 0 = the smallest, 1 = the largest stones (lichen, veins and dust belong on the large ones). uv: position on the stone, turned with it. density (Gray): share of stones that stay, read at each stone's middle: keep them off a path, pile them at a wall. Fill the gaps with a layer of soil, sand, snow or water by height (height_max). |
| [`scatter`](#scatter) | pattern | Scatters count copies of a shape over the tile at random positions, sizes, angles and heights, wrapped across the border. height: the stamps (0 between them); id: 1 + stamp index of the highest stamp, 0 where none; uv: position inside the highest stamp, rotated with it (x along the stamp, y across, 0 at its centre, about -1..1 over its size, following the bend of a natural leaf or line; (0, 0) where none), so detail drawn from uv (a leaf's midrib abs(uv.y), tread bars, stone facets) turns with each stamp. Use for pebbles, rivets, spots, debris, dents (1 - height). Stones, leaves, straw and tufts are drawn as found in nature, every one different; outline="clean" gives the exact shapes, outline="natural" also breaks up disc, square and star. Grass and straw: shape="tuft" (clumps of blades; angle_spread=360 for upright tufts, a narrow spread for tufts all blown one way), or shape="line" with aspect 0.03 and a narrow angle_spread for loose straw. Stamps under two texels wide (line, leaf, tuft: 2 x size x aspect) are drawn two texels wide and fainter, so a mask cut from them covers a different share at another render size; the readout notes it. Optional inputs, read at each stamp's centre: density (Gray 0..1) keeps a stamp with that probability (so stamps thin out instead of being cut in half): count stays the number tried, about count x the density's mean are kept, so a density that is 0.05 on average keeps 1 in 20 (count=30 gives 1 or 2 stamps): raise count by the same factor; value_from multiplies its value. stamp (Gray) draws that image instead of the built-in shape (shape, profile, softness and aspect are then ignored): the whole input tile becomes one stamp 2 x size wide, rotated, and outside it is 0, so draw the stamp fading to 0 at its border; keep scale lo at or above half of hi, smaller copies may shimmer. stamp_grid splits the image into g x g variants. A clean disc and, without density, even placement read as computer-made on worn surfaces. Guarantee: stamp k's position and its random size factor, angle and value draw depend only on the recipe seed, seed, count and evenness, so two scatters with those equal place the same stamps at the same spots with the same ids, whatever their shape, size, scale, value, profile, stamp or other settings (a vein stamp over a leaf stamp lines up); with the same density field they keep the same stamps. |
| [`scratches`](#scratches) | pattern | Thin scratches in strokes of one or more hairlines, wrapped across the tile border, in [0, max depth]: 0 = untouched. Each hairline has a V-shaped (or, with profile="round", a soft rounded) cross-section that thins as it fades out; width_var, taper, curve and breakup vary width, give a stroke a start and an end, bend it and make it skip. bundle_size > 1 draws fans of near-parallel hairlines (one sweep of something gritty). Optional density (Gray 0..1): each stroke is kept with that probability, read at its centre. Use as a mask for wear in roughness and albedo, or subtract from height for grooves. Placement is uniform without density. |
| [`scratches3d`](#scratches3d) | pattern | Hairline scratches and scuff bundles on a mesh: position (prop.position, metres) and normal (prop.normal_ws) in, so the pattern is continuous across UV cuts and its density, length and width are in metres on the surface. out: scratch strength in [0, max depth] (0 = untouched; each hairline a V groove, max over hairlines); id: one random gray per stroke (0 off the scratches). Strokes run along direction projected onto the surface, turned by up to spread / 2 either way. On surfaces curved tighter than the scratch length, scratches fade where they leave the surface. Example (asset): s = scratches3d(prop.position, prop.normal_ws, density=300, seed=4), then surface(albedo=mix("#8a2a20", "#b8a58c", s), roughness=0.45 - 0.15 * s). |
| [`sewn_seam`](#sewn_seam) | pattern | Cloth, canvas or leather sewn together: an overlap, a flat-felled band, a cord or two edges, with rows of twisted, slightly slanted stitches that draw the cloth in. height: 0.4 = the cloth beside the seam, an edge is 0.3 thick, a thread 0.25: add it as cloth + (s.height - 0.4) * 0.1. thread: mask of the stitches (own colour, a little gloss). band: mask of the overlap or the cord, which rubs pale first. line: edges, grooves and needle holes, where dirt settles. id: one per piece of cloth between two seams, for its own shade (needs count > 1). |
| [`stone_faces`](#stone_faces) | pattern | Turns flat pieces into broken stones that jut out: field stones, ashlar, slate, granite setts. Give it the id of any layout: masonry(style="rubble").id, layout pieces drawn where the stones of a photo sit, hex, recess. Every piece gets a face of its own: broken planes at three sizes that meet in steps, a tilt, an outline that broke off along those planes; some stones split along beds, others blocky, some pitted. Follow it with fill_joints(s.height, id=s.id, size=the same) for the mortar. height: 0 = plane of the joints, relief = size is true to scale. id: 0 outside of the broken outline; piece: the same without the 0 (tile_random, palette(id=): each stone its own colour). tone: colour * (0.5 + s.tone), light and dark of planes, beds and grain. holes: cracks, pits, open beds (dirt). edge: 1 on the outline. bedding: 0..1, how layered here, instead of the share. out: 0..1, how far each stone stands out, instead of the random (0.5 = middling). For one large rock face take broken_plates, for loose stones rocks. For fired bricks take bricks. |
| [`tiles`](#tiles) | pattern | Grid of rectangular tiles. height: 0 in the gap, rounded bevel up to the tile top (1, or lower with height_var). id: 1 + row x count[0] + column, the same over a whole tile (gap texels carry their tile's id). edge: 1 in the gap fading to 0 across the bevel. uv: position inside the tile, (0, 0) top-left to (1, 1). parity: 0 or 1, alternating like a chessboard ((column + row) mod 2; use even counts so it also alternates across the tile border): alternate colours, orientations or finishes per tile. Where cells sit: by default (align="center") the borders are half a cell in from the image edge, at x = (i + 0.5) / count[0] and y = (j + 0.5) / count[1]; so with count=(2, 1) uv (0, 0) is at image (0.25, 0.5) and uv.y runs 0 to 1 from the middle of the image down, across the bottom edge, back to the middle. align="edge" puts the borders on the image edge (uv (0, 0) = the image's top-left corner): tiles(count=(1, 1), gap=0, bevel=0, align="edge").uv.y is a plain ramp, 0 at the top to 1 at the bottom (with a jump at the edge where the tile repeats). With the default alignment count=(1, N) still draws one end joint per row (the tile meets its own wrapped copy mid-tile). For rows without end joints: t = tiles(count=(1, N)); max(t.height, t.height.offset(shift=(0.5, 0))) and min(t.edge, t.edge.offset(shift=(0.5, 0))) (t.id is already one id per row). Rough work (setts, rubble, old pavers): row_jitter shifts each row by its own random amount, size_var shrinks and moves each face inside its cell (uneven joints), corner rounds the face corners, wear breaks the ruled edges; all 0 by default. column_offset staggers columns instead of rows (the same layout with x and y swapped: id still 1 + row x count[0] + column, uv still (across, down)). |
| [`tufted`](#tufted) | pattern | Buttoned upholstery: a sofa, a headboard, a car seat, a padded door, a mattress. Buttons pull dents into the padding, the spare cloth is tucked in along lines from button to button (or a cord is sewn in), and short creases run out from the buttons. height: 1 = the top of the padding, 0 = beside the deepest button; relief is the real depth: 0.1 for a deep sofa, 0.04 for a car seat. button, cord: masks. line: the gap around the buttons, the tucks, the sides of the cord, where dust and crumbs lie. rub: where the cloth is stretched and rubbed, around the buttons and on the folds, broken up: paler, shinier or worn there. pull: draws the cloth's own pattern along: warp(cloth, by=t.pull, amount=0.2). |
| [`waves`](#waves) | pattern | Periodic waves in [0, 1] along an integer wave vector freq=(kx, ky) cycles per tile; or give angle + cycles and it snaps to the nearest direction that tiles. Use for stripes, ripples, corrugation, wood-grain bands. Where the features sit, with t = kx * x + ky * y + phase in cycles (x, y in tile fractions, y down): sine and triangle peak (1) at t = 1/8 and bottom out (0) at t = 5/8; saw rises from 0 at t = 7/8 to 1 just before the next 7/8; square is 1 for t from 7/8 to 3/8 (wrapping) and 0 for 3/8 to 7/8. So two waves with freq k and 2k line up only if their phases are chosen for it: to put peaks at x = 0, use phase = 0.125 for both. |
| [`weave`](#weave) | pattern | Woven cloth, thread by thread, each a bundle of loose fibres: canvas, sacking, denim, tweed, satin, wire mesh (rough=0). height: round threads, 1 where a thread is on top at a crossing, 0 in the holes. id: one per thread (tile_random for its shade): 1 + row for threads running across, then those running down, 0 in holes. across: 1 where a thread running across the tile is on top (the share of it where threads are finer than a texel), to give the two directions their own colour (denim: mix(blue, white, w.across)). tone: light and dark of the single fibres and threads, about 0.4 on average: mix(dark, light, w.tone) is the colour of the yarn. hairs: 1 on loose fibres and stray hairs, also over the holes: the mask of a layer for them. fray: 0 where the yarn is tight and sleek, 1 where it is worn loose, for the roughness (0.6 + 0.3*w.fray). |
| [`weld_seam`](#weld_seam) | pattern | A weld: a raised bead of overlapping ripples (each frozen puddle over the edge of the last), a groove burnt into the plate along both edges, and a thin ragged halo of heat tint or rust beside it. One seam from start to end, or panels=(nx, ny) for every border of tiles(count=(nx, ny)). No two ripples are alike (rough). height: the plate is flat at 0.25, the bead rises to 1, the grooves go below 0.25; add it to a plate as plate + (w.height - 0.25) * 0.4. bead: mask of the weld metal (bare, metallic), drops of spatter included. toe: mask of the grooves, for dark dirt. halo: mask beside the bead only, 0 on it: use it for the rust or soot layer instead of a blurred seam, which gives a wide smear. A weld is straight: do not warp it. |
| [`gradient`](#gradient) | shape | Tileable gradients in [0, 1]. linear: a triangle ramp along freq=(kx, ky), 0.5 at the tile border, 1 a quarter cycle in, 0 at three quarters (a plain 0-to-1 ramp cannot tile); with t = kx * x + ky * y + phase (y down), the value is 1 at t = 1/4 and 0 at t = 3/4. radial: linear falloff from center to radius, circular out to 0.3 of the tile, rounded-square beyond, so it wraps smoothly. |
| [`shape`](#shape) | shape | One signed-distance shape, wrapped across the tile border. mask: 1 inside, 0 outside, anti-aliased edge (softness widens it). sdf: signed distance to the outline in tile fractions, negative inside (ellipse: approximate, exact on its axes). Use for stamps, decals, bevel profiles (shape.sdf). A motif in every cell of a grid: draw it once and shrink it with repeat(count=n); centre (0, 0) puts it on the cell corners (a second lozenge turned 90 degrees there gives diamond tread plate). |
| [`auto_levels`](#auto_levels) | tone | Stretches x to the full 0..1 range: the value below which a `low` fraction of the image lies becomes 0, the one below which a `high` fraction lies becomes 1 (clamped). Colour channels share one histogram, so hues keep their balance. Gray or Color; the output has the type of x. |
| [`curve`](#curve) | tone | Tone curve per channel: a smooth curve through the control points that never overshoots them (monotone cubic); flat beyond the first and last point. Gray or Color; the output has the type of x. |
| [`histogram_scan`](#histogram_scan) | tone | Turns x into a mask that covers about `position` of the image: the brightest part becomes white. contrast sets the edge, from a soft ramp (0) to a hard cut (1). |
| [`invert`](#invert) | tone | 1 - x for each channel: dark becomes light. Gray or Color; the output has the type of x. |
| [`levels`](#levels) | tone | Remaps x: values from in_lo to in_hi stretch to out_lo..out_hi (clamped), with a gamma curve. in_lo and in_hi can be any number (metres in an asset: prop.position.z.levels(-0.05, 0.1)); out_lo and out_hi stay 0..1. Gray or Color (each channel the same way); the output has the type of x. |
| [`posterize`](#posterize) | tone | Cuts each channel into `steps` flat bands (0, 1/(steps-1), ..., 1). Gray or Color; the output has the type of x. It floors, it does not round: the input 0..1 is cut into steps equal bands, each 1/steps wide, and band k (x from k/steps up to (k+1)/steps) becomes k/(steps-1); x = 1 stays in the top band, values outside 0..1 go to the end bands. So the output levels are 1/(steps-1) apart but the input bands are 1/steps wide, and x - posterize(x) is not a saw-tooth around 0. A saw-tooth 0..1 inside each band (to shade every terrace): x * steps - posterize(x) * (steps - 1). |
| [`remap`](#remap) | tone | Straight-line map of each channel from from_lo..from_hi to to_lo..to_hi; not clamped unless clamp=True (heights and other unbounded values). An input range narrower than 1e-6 counts as 1e-6. Gray or Color; the output has the type of x. |
| [`smoothstep`](#smoothstep) | tone | Soft switch per channel: 0 below lo, 1 above hi, an S-curve between; smoothstep(0.4, 0.3) falls, the same as 1 - smoothstep(0.3, 0.4). lo and hi can be any number, so metre-valued fields work directly (prop.position.z.smoothstep(-0.05, 0.08)). Gray or Color; the output has the type of x. |
| [`threshold`](#threshold) | tone | Hard switch per channel: 1 where x >= level, else 0. Use smoothstep for a soft edge. Gray or Color; the output has the type of x. |
| [`wear_mask`](#wear_mask) | tone | A mask that lies where `cause` is strong: thing.convexity for chips, 1 - thing.ambient_occlusion for dirt, curvature(height, mode="convex") on a flat texture. noise multiplies the cause: 0.5 leaves it as it is, 1 doubles it, 0 takes it away. So noise frays the outline, and where the cause is 0 the mask is 0, whatever the noise. For a mesh the ready calls thing.edge_wear, thing.dirt, thing.dust and thing.streaks do it in one line. |
| [`blend`](#blend) | colour | Puts top over base with an image-editor blend mode, scaled by opacity and the optional mask. Results are not clamped (add can exceed 1, subtract can go below 0). Gray or Color. |
| [`combine`](#combine) | colour | Builds a colour from three Gray fields used as its red, green and blue channels (linear). |
| [`grayscale`](#grayscale) | colour | Brightness of a colour as a Gray field (Rec. 709 luminance of the linear colour). |
| [`hsv`](#hsv) | colour | Shifts hue and scales saturation and brightness, the way an image editor does (works on the sRGB-encoded colour, so steps look even). |
| [`mix`](#mix) | colour | a where t is 0, b where t is 1, a straight blend between: a * (1 - t) + b * t. a and b are Gray or Color (Gray widens to Color); mix("#2f5d3a", "#3d7048", noise) colours a gray field. |
| [`palette`](#palette) | colour | The colour of stone, brick, bark, soil, rust or old wood: a few related colours in patches within patches, each colour on its own field, so that hue changes on its own and not together with brightness, and every grain a little of its own. Use it for the base colour of anything natural or old, instead of a ramp or mix of two colours over one noise, and never colour a surface by its height. id: every brick, board or stone gets its own patches and its favourite colours, nothing runs over a joint. Brightness and grain on top: * (0.5 + fine_detail(...).tone). pick: number of the colour that shows (1 = the first), for tile_random: a roughness per colour. |
| [`ramp`](#ramp) | colour | Colours a gray field: each value picks a colour along the stops (blended in linear RGB). Values below the first stop or above the last take that stop's colour. A colour per tile, stone or chip from a fixed palette, with weights: ramp(tile_random(t.id).value, [(0, "#e8e4dc"), (0.5, "#2b2b2b"), (0.85, "#9c3b2a")], interpolation="constant") gives 50 % the first, 35 % the second, 15 % the third. |
| [`split`](#split) | colour | Splits a colour into its red, green and blue channels (x.r, x.g, x.b), each a Gray field. |
| [`abs`](#abs) | math | Absolute value per channel. The output has the type of x. |
| [`add`](#add) | math | Sum a + b (the recipe's +). Gray broadcasts to the other input's type. |
| [`clamp`](#clamp) | math | Clamps each channel to lo..hi (hi wins when lo > hi). The output has the type of x. |
| [`const_color`](#const_color) | math | A constant linear Color field (A = 1). |
| [`const_gray`](#const_gray) | math | A constant Gray field. |
| [`div`](#div) | math | Quotient a / b (the recipe's /). Divisors closer to 0 than 1e-6 count as +-1e-6, so the result stays finite. |
| [`fract`](#fract) | math | The part after the decimal point, x - floor(x), per channel (0 to just under 1): repeats a ramp. fract(t.uv.y * 4) gives four bands inside every tile; fract(4 * x) of a 0..1 field folds it into four sawtooth steps. Tiles when x tiles (on a ramp such as uv.y, a whole-number factor keeps the bands whole). The output has the type of x. |
| [`max`](#max) | math | Per-channel maximum of a and b (max(a, b) in a recipe). |
| [`min`](#min) | math | Per-channel minimum of a and b (min(a, b) in a recipe). |
| [`mod`](#mod) | math | Floor modulo per channel, x - by x floor(x / by): 0 up to just under by, also for negative x (mod(x, 0.25) repeats every quarter). The output has the type of x. |
| [`mul`](#mul) | math | Product a * b (the recipe's *). Gray broadcasts to the other input's type. |
| [`neg`](#neg) | math | Negation -v (the recipe's unary minus). The output has the type of a. |
| [`pow`](#pow) | math | Raises each channel to a fixed exponent; values at or below 0 give 0. The output has the type of x. |
| [`sin`](#sin) | math | Sine per channel, x in radians (-1..1). n waves across a 0..1 ramp: 0.5 + 0.5 * sin(r * 6.2832 * n) (a whole n keeps it tiling); ripples around a centre: sin(distance * 6.2832 * n). For plain stripes waves(...) is simpler. The output has the type of x. |
| [`split_vec2`](#split_vec2) | math | Splits a Vec2 field into its x and y components, each a Gray field. A recipe usually writes v.x and v.y instead (tiles(...).uv.x is the position along each tile, 0 at its left end, 1 at its right). Values are passed through unchanged (not clamped). |
| [`split_vec3`](#split_vec3) | math | Splits a Vec3 field into its x, y and z components, each a Gray field, passed through unchanged (not clamped). In an asset: split_vec3(prop.position).z is the height above the ground in metres (rust at the bottom, dust lines, streaks that start under a rim), split_vec3(prop.normal_ws).z is 1 on faces looking up, -1 on faces looking down (dust on top, grime under ledges). |
| [`sub`](#sub) | math | Difference a - b (the recipe's -). Gray broadcasts to the other input's type. |
| [`vec2`](#vec2) | math | Builds a Vec2 field from two Gray fields (x and y components, not clamped). Use it to move pixels with warp(x, by=vec2(dx, dy), amount=a): each texel moves by (dx, dy) x a tile widths (+x right, +y down). With per-tile values, e.g. dx = tile_random(planks(...).id).value - 0.5, every board shows its own part of a grain field. |
| [`vec3`](#vec3) | math | Builds a Vec3 field from three Gray fields (x, y and z, not clamped). In an asset, stretch the position before a 3D noise to make streaks: p = prop.position, then fbm3d(vec3(p.x, p.y, p.z * 0.08), scale=40) runs in long vertical streaks (12 times longer than wide), continuous across UV cuts. On faces looking along the stretched axis (tops and bottoms for a z stretch) the noise is not stretched across the face and shows as blotches: mask those faces out with (1 - abs(prop.normal_ws.z).smoothstep(0.5, 0.8)). |
| [`blur`](#blur) | filter | Wrapped Gaussian blur; sigma is a fraction of the tile width. Wide blurs (sigma above 8 texels) run at a reduced resolution. Gray or Color; the output has the type of x. sigma is tile widths even after worley, whose distances are cell widths: a worley distance d at scale s is d / s tile widths. |
| [`crack_open`](#crack_open) | filter | Turns lines into real cracks. The line can be drawn (layout curves with edge=0, crack_line) or grown (fractures with rough=0, branches=0, mode="network" or "lines"); how bright it is says how wide it opens. It wanders, opens and closes, whole crumbs break out of its edges, side cracks and a net of hairlines run beside it, it ends in a point. open: 1 in the crack (dark). chip: crumbs broken out beside it, how deep (paler or dirtier, never as dark as the crack). height: the surface at 0.85, chips, the crack down to 0.1. dist: tile widths to the nearest crack, for dirt, moss and bleaching along it. gone: for aggregate(gone=): the stones at the edge fall out whole. where (0..1): where there are side cracks. On stone and concrete use open, chip and height; through asphalt or any other aggregate only gone (and dist). |
| [`dilate`](#dilate) | filter | Grey-scale dilation: each texel becomes the maximum over a disc of radius (fraction of the tile width), wrapped. Bright shapes grow and merge, small dark holes close. |
| [`directional_blur`](#directional_blur) | filter | Averages along a straight line through each texel (streaks, brushed metal, rain smears); angle in degrees, length as a fraction of the tile width, wrapped. |
| [`edge_detect`](#edge_detect) | filter | Finds edges: bright bands of the given width (fraction of the tile width) where the input changes, dark in flat areas. It is dilate minus erode with radius width / 2, so a hard 0/1 mask gives clean outlines of constant width. |
| [`erode`](#erode) | filter | Grey-scale erosion: each texel becomes the minimum over a disc of radius (fraction of the tile width), wrapped. Bright shapes shrink, dark gaps widen; erode(1 - x) = 1 - dilate(x). |
| [`mirror`](#mirror) | filter | Mirrors the tile. half: reflects the left (or top) half onto the other half, so the result is symmetric and seamless; flip: flips the whole tile. |
| [`offset`](#offset) | filter | Shifts the tile by shift (fractions of the tile width and height) with wrap-around; shifts that are not whole texels are read bilinearly. |
| [`peel_off`](#peel_off) | filter | A thin hard skin that comes off in torn flakes: paint, plaster, limewash, enamel, the fired skin of a brick, gilding, scale. Drive colour, height and roughness with the same mask, that is what makes it real: mix(skin_colour, body_colour, k.gone), h + 0.03 * k.height, rougher where it is gone. gone: 1 = off, with a crisp torn border. edge: a thin line on that border (paler or dirtier). height: the skin at 0.75, its lifted edge up to 1, the uneven body below 0.3. piece: a number per flake for tile_random (some spots fresh, some long weathered). Give it the finished height so that corners wear first, and the id of bricks, boards or panels so that each peels on its own. density: where the skin fails (damp spots, the lower wall): 1 = first, 0 = it holds. amount stays the share of the whole surface. Two of them with the same size and seed and a smaller amount below make paint, primer and wood. |
| [`repeat`](#repeat) | filter | Shrinks the input to 1/count of the tile and repeats it count x count times (each output texel averages the count x count input texels it covers). |
| [`rotate90`](#rotate90) | filter | Rotates the whole tile by turns x 90 degrees clockwise (square tiles). Pixels only: to rotate a normal map, rotate the height and rebuild the normals. |
| [`rub_off`](#rub_off) | filter | A thin coat worn away by wheels, feet, hands and weather: road and floor markings, painted concrete, limewash, a dusting, oil film. It goes off the tops first and stays in the hollows, stone by stone and in patches, down to single grains. coat: 1 = still there, with a crisp border: mix(ground, paint, p.coat). thin: 0 = full, 1 = nearly through (paler, dirtier). height: the surface with the coat on it, use it in place of the one you gave. area: where it was painted (a mask from layout or text); its border comes out ragged by edge. hole: aggregate(...).hole or crack_open(...).open: no coat down there. id: aggregate(...).id: each stone keeps or loses it on its own. density: 1 = worn first, 0 = never. amount is the share worn away over the whole tile. For a skin that comes off in flakes take peel_off; for both: p.coat * (1 - peel_off(...).gone). |
| [`seep`](#seep) | filter | Spreads a stain one way from a source mask (Gray 0..1: joints, edges, cracks, rivets; the source counts where it is above 0.5): salt and damp rising from mortar joints, a stain spreading below a ledge, a tide line. The stain keeps the source's full width (thin runs narrower than their source are trickle). The source stays crisp, the stain fades along angle and ends in fingers of different lengths with a broken, crisp front. out: the stain, 1 at the source fading to 0 at the front (falloff). mask: everything the stain reaches, a hard edge one texel wide. front: 1 on the front (and the fingers' sides) fading back over front_width: the tide line where salt or dirt piles up. height: a crust rising from the front, thicker towards the source. Optional length_by (Gray 0..1) scales the reach per texel; it does not switch the source off: the source stays in mask and front and at half strength or more in out everywhere (every joint stays white): for a stain on part of the source only, multiply the source by the same mask, seep(joints * damp, length_by=damp). Unlike smear, the end is crisp and fingered instead of a soft fade. |
| [`sharpen`](#sharpen) | filter | Unsharp mask: x + amount * (x - blur(x, radius)); boosts detail finer than radius (fraction of the tile width). Clamped to [0, 1] unless clamp is off. |
| [`slope_blur`](#slope_blur) | filter | Smears x along the slope of a second field (slope, e.g. a noise): each texel looks along the uphill direction of slope at that texel, for intensity (fraction of the tile width), and combines the values it passes. Flat parts of slope do not move. |
| [`smear`](#smear) | filter | Smears x (Gray or Color) one way along a fixed angle: every bright mark keeps its shape and gains a tail of up to length (fraction of the tile) pointing along angle, fading by falloff (max mode), or x is motion-blurred one way (average). Optional length_by (Gray 0..1) scales the length: by default it is read at the mark, so every run gets its own length and fades to 0 at its end (length_by = a noise or the marks' own random value); length_at="tail" reads it where the tail lands instead (tails stop where it is low, cut off flat). Use for dragged dirt and motion (angle 90 runs down the image); every mark keeps its own width all the way down and starts blunt, so thin rain and rust runs that taper and are narrower than their source are trickle. A blur after smear lowers the peak of thin tails (a 2-texel tail blurred by 4 texels keeps about a third): read it with patina stats before levels. length is at most 0.5 of the tile; longer runs: smear the result again (smear(smear(x, angle=90, length=0.5, falloff=0), angle=90, length=0.3)). Runs with crisp, fingered ends and a tide line are seep. Unlike directional_blur it is one-sided; unlike slope_blur the direction is the same everywhere. |
| [`trickle`](#trickle) | filter | Thin runs that trickle one way out of a source mask (Gray 0..1, counts above 0.5): rain and water runs below a ledge or the top edge, rust runs under bolts and holes, resin and oil drips. Unlike smear and seep a run does not keep its source's width: it is a line of its own (width) that leaves the source's lower edge narrow, widens over its first fade_in, then narrows (taper) and fades (falloff) to its tip; runs wander sideways (meander), drift together and merge, and differ in length, width and strength (variation). A source wider than spacing sends several runs. out: the runs, about 1 at their strongest (sum several with max or screen; no blur gain needed). halo: the same runs halo times as wide and soft, for the washed stain around them. along: 0 where a run starts to 1 at its tip (colour a run darker near its source). id: 1 + the run's line (tile_random(id) for per-run colour), 0 where none. Optional length_by (Gray 0..1) scales each run's length, read where it leaves the source. A source that the flow runs along (a vertical seam with direction down) has no lower edge until its end: start="along" starts runs anywhere along it. In a strip (material(tile="x")) sources anywhere in the strip send runs as usual; runs down or up just do not wrap from the bottom edge back to the top (a source on the top edge is a ledge there). |
| [`warp`](#warp) | filter | Domain warp: pushes the pixels of x (Gray or Color) around by up to amount (fraction of the tile), wrapping at the borders. With nothing bound it uses its own smooth noise (freq, octaves, seed: give each warp its own seed or two warps move the same way). Bind by (Vec2, components in -1..1, scaled by amount) to move pixels by a vector field, or by_slope (Gray height) to slide x downhill on that height by amount. Output stays within x's value range. |
| [`water_stains`](#water_stains) | filter | Rain, soot, algae and rust that ran down a wall: dark at the top edge, in runs of every width, each with an end of its own, where it breaks up into specks instead of fading as if airbrushed. Without inputs the water comes over the top edge (a wall that ends there: material(tile="x")). source: a mask of the places it runs from, ledges, joints, tie holes, bolts (soft or narrow marks give weaker, tapering runs), for walls that tile both ways. amount: 0..1, the share that is stained here, instead of strength and length: a coarse table measured in a photo, as boxes in a layout, will do; the mean comes out as asked for. surface: the tone of the material under it: dirt settles in its pores first. out: the stain, for the colour: mix(grey, dark, w.out) (dark = the wet or grown-over material, never black). growth: the specked part alone, for moss and algae. wet: 1 at the source to 0 at the end of each run (rust paler at the end, damp = smoother). Thin single drips below a bolt: trickle; dirt from the height of a whole wall: weather. |
| [`weather`](#weather) | filter | Ages any surface from its height: give it the finished height (m.height, planks, tiles, scan(..).height, base.height) and lay its masks over the clean material. grime: soot and dirt in torn patches that cross joints and units, thicker in hollows, thinner on high spots; with id some units take more than others. runs: rain streaks and a broad stain below ledges, sills and overhangs (not on the back of deep openings). worn: edges and high spots rubbed bare, broken up. drift: slow change over the wall, 0..1, for sun-bleached and damp areas (albedo * (0.8 + 0.4 * w.drift)). The height's units do not matter. Three layers do most of the work: grime (a dark colour, blend_albedo="multiply"), runs (the same, weaker) and worn (paler, fresh material). For floors gravity="none". |
| [`ao`](#ao) | height | Ambient occlusion from a height field: the share of an evenly cloudy sky that is left, 1 = open (flat ground and peaks), darker in creases and pits. Searches 8 directions out to radius (fraction of the tile), wrapped. |
| [`bevel`](#bevel) | height | Turns a mask (shapes where mask >= 0.5) into a height: 0 outside, rising over width (fraction of the tile width) from the shape's edge to 1 inside, with a linear, smooth or round profile. Wrapped. |
| [`cavity`](#cavity) | height | Cavity mask: 1 on open and raised ground, darker where the height lies below its blurred surroundings (radius, fraction of the tile width). Multiply into albedo or use as a dirt mask. |
| [`curvature`](#curvature) | height | Curvature of a height field at three scales (radius, /2, /4). signed: 0.5 flat, brighter on ridges and bumps, darker in creases; convex: ridges only (for edge wear); concave: creases only (for dirt). |
| [`normal_from_height`](#normal_from_height) | height | Normal map (encoded 0-1 RGB) from a height field, wrapped. relief sets how tall one height unit is (fraction of the tile width); the strength is the same at every resolution. A raised bump is red on its right and green on its top (gl). |
| [`distance`](#distance) | distance | Distance from each texel to the nearest mask texel (mask >= 0.5), in tile widths, wrapped across the tile edges; at most 0.71. Use remap or levels to turn it into a 0-1 gradient (e.g. distance 0..0.05 for a glow 5% of the tile wide). |
| [`mix_id`](#mix_id) | id | The id of a where the mask t is below 0.5, else the id of b (renumbered, so the two never share a piece). For surfaces made of several patterns, each with pieces of its own: piece = mix_id(wall.id, infill.id, window.mask), then fine_detail(id=piece), palette(id=piece), tile_random(piece) treat every piece as one. Heights and masks go through mix(a, b, t) with the same t. |
| [`pick_cells`](#pick_cells) | id | 1 on chosen cells of a tiles, planks or hex grid, 0 elsewhere (gap texels count with their cell): one missing brick, three cracked tiles, a parking bay. Easiest through the grid itself: wall.pick(cells=[(4, 9)]), wall.pick(count=3, seed=2), wall.cell(4, 9) (columns and rows are filled in). Cells are (column, row) from 0 at the top-left; id = 1 + row x columns + column. With row_offset, even rows (0, 2, ...) shift by -row_offset/2 and odd rows by +row_offset/2. Multiply by (1 - grid.edge) for the face only. |
| [`tile_random`](#tile_random) | id | Gives every id its own random value in [0, 1) (value) and random linear colour (color). Takes the Id output of tiles, masonry, planks, hex and scatter, or the Gray id of worley (in [0, 1)). Id 0 (scatter's 'no stamp') gets a value like any other id. Ids are read per texel, never interpolated, so feed the id output directly. |
| [`scan`](#scan) | scan | A scanned surface set (albedo, roughness, displacement, normal, ao) from the scan root, as a surface with real physical units. |
| [`below`](#below) | stack | One channel of the stack under the current layer (below.height, below.albedo, ...). |
| [`layer`](#layer) | stack | One entry of material(layers=[...]): a surface blended over the stack under it by mask, opacity and a height mode. |
| [`material`](#material) | stack | The final material: base surface, layers, relief; finalizes height, normal and ao. |
| [`surface`](#surface) | stack | A bundle of material channels (albedo, roughness, metallic, height, emissive, opacity); channels left out are not touched by a layer. |

## noise

### aniso_noise

![aniso_noise](nodes/img/aniso_noise.png)

`x = aniso_noise()`

```
aniso_noise  (noise, version 1)
  Streaky noise: scale = (cells along x, cells along y) per tile, and the streaks run along the axis with fewer cells ((3, 200) horizontal, (200, 3) vertical); every row (or column) of cells is a soft random line with its own brightness changes. Values in [0, 1] around 0.5 (mostly 0.2-0.8 with the defaults); use levels for more contrast. For brushed metal roughness.
  signature: aniso_noise(scale=(4, 64), octaves=2, gain=0.5, seed=0)
  outputs:  out: Gray
  params:
    scale    IntVec2Param 1 to 1024, default (4, 64)  ((cells along x, cells along y) per tile, whole numbers. The streaks run along the axis with fewer cells: (3, 200) = 3 cells across and 200 down = long thin horizontal lines (brushed metal), (2, 40) coarse horizontal wood-like bands, (200, 3) or (120, 4) = vertical streaks (bark, rain marks), no rotate90 needed (rotate90(aniso_noise(scale=(4, 120))) is vertical too))
    octaves  Int 1 to 6, default 2  (layers of streaks, each twice as fine in both directions; 1 = one even set of streaks, 2-3 add finer hairlines)
    gain     Float 0 to 1, default 0.5  (strength of each octave relative to the previous (0.5 typical))
    seed     Seed 0 to 4294967295, default 0  (pattern variant; two nodes with the same parameters and seed give the identical field, so give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

### cracks3d

![cracks3d](nodes/img/cracks3d.png)

`x = cracks3d(prop.position, prop.normal_ws)`

```
cracks3d  (noise, version 1)
  A net of cracks on a surface: position (prop.position, metres) and normal (prop.normal_ws) in, continuous across UV cuts. far = distance to the nearest crack along the surface, in cell widths (divide by scale for metres), so a line `far / scale < 0.0001` is equally wide everywhere; worley3d's edge swells where cells meet. id: one random gray per piece. Bend the position with fbm3d first, else the cracks are straight.
  signature: cracks3d(position, normal, scale=10, jitter=1, seed=0)
  inputs:   position: Vec3, normal: Vec3
  outputs:  far: Gray (default), id: Gray
  params:
    scale   Float 0.01 to 20000, default 10  (pieces per metre: 250 for old enamel, 20 for dry mud)
    jitter  Float 0 to 1, default 1  (0 = square pieces, 1 = fully random)
    seed    Seed 0 to 4294967295, default 0  (pattern variant; the pieces are the cells of worley3d with the same seed)
  tileable: yes   same look at every size: yes
```

### fbm

![fbm](nodes/img/fbm.png)

`x = fbm()`

```
fbm  (noise, version 2)
  Fractal noise: octaves of the basis noise, each twice as fine and gain times weaker, in [0, 1]. perlin and value octaves sit on grids tilted about 27 degrees (alternating), so no straight lines or blocky shapes along the tile edges. Contrast is low (5-95% of values: fbm 0.35-0.65, ridged 0.15-0.85, billow 0.2-0.7, turbulence 0.1-0.4); follow it with levels or auto_levels to use the full range.
  signature: fbm(basis="perlin", freq=2, octaves=5, gain=0.5, mode="fbm", seed=0)
  outputs:  out: Gray
  params:
    basis    Enum one of "perlin", "value", "worley", default "perlin"  (noise summed per octave: perlin = smooth organic, value = blotchier, worley = cellular pits and bumps)
    freq     Int 1 to 256, default 2  (size of the first (largest) octave; whole number. perlin and value use a tilted grid with about 2.2 x freq cells across the tile (worley: freq cells). 1-2 for big cloudy shapes, 4-8 for medium grunge, 60-200 for grain: finer than about 4 texels per cell flickers at small render sizes)
    octaves  Int 1 to 10, default 5  (number of layers, each with twice the frequency of the last; 4-6 is typical. Octaves finer than about 4 texels per cell fade out at low render sizes (they would only alias))
    gain     Float 0 to 1, default 0.5  (amplitude of each octave relative to the previous: 0.3-0.4 smooth, 0.5 natural, 0.6-0.8 rough and grainy)
    mode     Enum one of "fbm", "ridged", "billow", "turbulence", default "fbm"  (fbm: soft clouds around 0.5; ridged: bright sharp crests on dark (mountain ridges, veins, cracks); billow: puffy rounded lumps with thin dark creases; turbulence: dark with sharp creases and soft bright patches (smoke, marble))
    seed     Seed 0 to 4294967295, default 0  (pattern variant; two nodes with the same parameters and seed give the identical field, so give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

### fbm3d

![fbm3d](nodes/img/fbm3d.png)

`x = fbm3d(prop.position)`

```
fbm3d  (noise, version 1)
  3D fractal noise of a position (prop.position, metres): continuous across UV cuts, so it is the noise for atlas materials. scale is cycles per metre; result in [0, 1] (fbm mode mostly 0.3-0.7: follow it with levels).
  signature: fbm3d(position, scale=4, octaves=5, gain=0.5, mode="fbm", seed=0)
  inputs:   position: Vec3
  outputs:  out: Gray
  params:
    scale    Float 0.01 to 20000, default 4  (cycles per metre of the largest octave: 2-4 for blotches the size of a crate side, 20-50 for grain, 5000-20000 for that of blasted metal and moulded plastic (0.2 to 0.05 mm))
    octaves  Int 1 to 10, default 5  (number of layers, each with twice the frequency of the last; octaves finer than the atlas texels fade out)
    gain     Float 0 to 1, default 0.5  (amplitude of each octave relative to the previous: 0.3-0.4 smooth, 0.5 natural, 0.6-0.8 rough)
    mode     Enum one of "fbm", "ridged", "billow", "turbulence", default "fbm"  (fbm: soft clouds around 0.5; ridged: bright crests (veins, cracks); billow: lumps with dark creases (2 |n|); turbulence: |n|, mostly dark)
    seed     Seed 0 to 4294967295, default 0  (pattern variant; give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

### fine_detail

![fine_detail](nodes/img/fine_detail.png)

`x = fine_detail(id=planks(count=(1, 4), joints=False).id, size=0.2, vary=1)`

```
fine_detail  (noise, version 5)
  The close-up detail that makes a surface look real: real materials keep about the same contrast in every size of detail, from blotches down to single pixels, while fbm fades with every octave and leaves surfaces smooth. d = fine_detail(id=m.id); albedo = colour * (0.5 + d.tone). tone: brightness, 0..1 around 0.5. tint: a second, independent field to mix two related colours by. height: the relief, equally steep at every size: add a little (0.05-0.2 of the relief). specks: the pale grains. pits, cracks: masks of small holes and hairline cracks (they are in height too; darken them, dirt sits there). bumps: mask of the lumps (in height too; give them a colour of their own, on old brick they are darker and greyer). id: every brick, board or stone gets its own, nothing runs over a joint. Use one per material and layer (brick and mortar each their own seed).
  signature: fine_detail(id=None, size=0.03, specks=0.3, pits=0.1, cracks=0.1, bumps=0, patchy=0.5, vary=0.6, seed=0)
  inputs:   id: Id (optional)
  outputs:  tone: Gray (default), tint: Gray, height: Gray, specks: Gray, pits: Gray, cracks: Gray, bumps: Gray
  params:
    size    Length 0.002 to 0.5, default 0.03  (size of the largest blotches, fraction of the tile width; from there everything is there down to one texel, at any render size)
    specks  Float 0 to 1, default 0.3  (single pale and dark grains (sand, mineral, paint dust))
    pits    Float 0 to 1, default 0.1  (small crooked holes; few on brick, dressed stone and paint, many (0.5) on porous concrete, lava, old plaster)
    cracks  Float 0 to 1, default 0.1  (hairline cracks in short stretches; the part of the surface that has them)
    bumps   Float 0 to 1, default 0  (small lumps that stand up from the surface, most of them tiny: baked-in stones and blisters of a brick, crumbs of mortar, rust and paint pimples, coarse sand (0.2 = a few, 0.6 = many))
    patchy  Float 0 to 1, default 0.5  (0 = the same everywhere (new, factory made), 0.5 = grains, pits, cracks and contrast gather in a few large patches and thin out between them, 1 = strongly)
    vary    Float 0 to 1, default 0.6  (with id: how much the pieces differ in strength (0 = all alike, 1 = some nearly plain, a few very busy))
    seed    Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### perlin

![perlin](nodes/img/perlin.png)

`x = perlin()`

```
perlin  (noise, version 2)
  Smooth periodic gradient (Perlin) noise around 0.5, in [0, 1]; freq cells across the tile.
  signature: perlin(freq=8, seed=0)
  outputs:  out: Gray
  params:
    freq  Int 1 to 256, default 8  (lattice cells per tile; an integer, so the noise wraps)
    seed  Seed 0 to 4294967295, default 0  (pattern variant; two nodes with the same parameters and seed give the identical field, so give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

### value_noise

![value_noise](nodes/img/value_noise.png)

`x = value_noise()`

```
value_noise  (noise, version 2)
  Soft blotchy noise: random gray values on a grid of freq x freq cells, blended between grid points. Values in [0, 1], mean about 0.5; blockier and less even than perlin.
  signature: value_noise(freq=8, interp="smooth", seed=0)
  outputs:  out: Gray
  params:
    freq    Int 1 to 512, default 8  (lattice cells per tile (whole number, so it tiles); 2-8 for big soft blotches, 32-128 for fine mottling)
    interp  Enum one of "smooth", "linear", "quintic", default "smooth"  (smooth: soft round blobs, no flat spots (cubic B-spline, a little lower contrast); linear: faceted, with creases along the grid; quintic: flat plateaus at the grid points, square-ish blocks)
    seed    Seed 0 to 4294967295, default 0  (pattern variant; two nodes with the same parameters and seed give the identical field, so give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

### white_noise

![white_noise](nodes/img/white_noise.png)

`x = white_noise()`

```
white_noise  (noise, version 1)
  Uncorrelated random gray value per cell of a cells x cells grid (hard-edged, no smoothing), uniform in [0, 1). Use for grain, dithering, sparkle masks (threshold it) or per-cell jitter. Cells wider than about 2 texels show as hard square blocks: for speckle use cells = the render size, or blur it by about half a cell (W274 reports cells 2 to 16 texels wide read without a blur).
  signature: white_noise(cells=256, seed=0)
  outputs:  out: Gray
  params:
    cells  Int 1 to 4096, default 256  (grid cells per tile edge (whole number); each cell gets one random value. Set it to the render size for per-pixel grain; smaller values give square blocks that keep their size at any resolution)
    seed   Seed 0 to 4294967295, default 0  (pattern variant; two nodes with the same parameters and seed give the identical field, so give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

### wood_grain

![wood_grain](nodes/img/wood_grain.png)

`x = wood_grain(uv=planks(count=(1, 4), joints=False).uv, id=planks(count=(1, 4), joints=False).id)`

```
wood_grain  (noise, version 3)
  Wood grain that behaves like timber: a board is a flat cut through a log's growth rings, so it shows long cathedral arches over the pith and close straight lines beside it, with fibres down to the texel, pores, knots the grain flows around, and drying splits. Give it the boards: b = planks(...); w = wood_grain(uv=b.uv, id=b.id). Each id gets its own grain, ring spacing, knots and splits, cut at the board's edge, and the grain follows the board's longer side. Works with tiles and ashlar too. grain: 0 = eroded early wood, 1 = raised late wood; use it as the ramp or mix weight. height: micro relief (splits go to 0), add a little of it to the board's height: b.height * 0.7 + w.height * 0.3 * (1 - b.gap). checks: mask of the splits. knots: mask of the knots. Without uv and id the tile is one sheet of straight-grained wood. Use this instead of sin() or fbm rings, which look like oil on water.
  signature: wood_grain(uv=None, id=None, ring_scale=10, ring_warp=0.35, ring_strength=0.6, fiber_scale=220, fiber_strength=0.5, splinters=0.4, knots=0.2, knot_size=0.013, checks=0.2, seed=0, direction="auto")
  inputs:   uv: Vec2 (optional), id: Id (optional)
  outputs:  grain: Gray (default), height: Gray, checks: Gray, knots: Gray
  params:
    ring_scale      Float 1 to 40, default 10  (growth rings across one board (without uv: across a quarter of the tile); every board differs by about a third. 5-8 = fast-grown pine, 15-25 = tight old timber)
    ring_warp       Float 0 to 1, default 0.35  (how much the cut wanders through the rings: longer runs of cathedral arches and a livelier grain line (0 = straight lines). It never closes rings into blobs)
    ring_strength   Float 0 to 1, default 0.6  (contrast of the growth rings (0 = fibres only))
    fiber_scale     Int 16 to 1024, default 220  (fibres across the whole tile (not per board): 200-300 on a 2 m tile, more for finer wood; finer ones down to the texel are added)
    fiber_strength  Float 0 to 1, default 0.5  (contrast of the fibres and dark pores (0.7-1 = weathered, splintery wood; 0.2 = planed))
    splinters       Float 0 to 1, default 0.4  (broken, lifted and torn-out fibres between the long lines: 0 = planed and varnished, 0.4 = sawn, 1 = grey barn wood. Works on top of fiber_strength)
    knots           Float 0 to 1, default 0.2  (share of 25 possible knot places per tile that hold a knot (0 = clear wood, 0.2 = about 5 per tile); the grain flows round each knot)
    knot_size       Length 0.002 to 0.03, default 0.013  (radius of the largest usual knot, fraction of the tile width (most are half to three quarters of it; knots are longer along the grain))
    checks          Float 0 to 1, default 0.2  (drying splits along the grain: 0 = none, 0.2 = about 10 per tile plus a hundred hairlines, 1 = about 50 plus hairlines everywhere (old, sun-dried timber))
    seed            Seed 0 to 4294967295, default 0  (random stream of this node)
    direction       Enum one of "auto", "x", "y", default "auto"  (which way the grain runs. auto: along the longer side of each board, read from uv (without uv: along x); x or y: across or down the image, for boards wider than long or a sheet)
  tileable: yes   same look at every size: yes
```

### worley

![worley](nodes/img/worley.png)

`x = worley()`

```
worley  (noise, version 4)
  Cellular (Voronoi) noise on scale x scale jittered cells. f1 = distance to the nearest cell point (0 at each point, about 0.5-1 at cell borders: dark dots in bright cells); f2 = distance to the second nearest (mostly 0.4-1.2); edge = f2 - f1 (0 exactly on the cell borders, brighter inside: threshold it for cracks and grout lines, invert it for raised cells); id = one random gray in [0, 1) per cell (flat patches, for per-stone colour, input to tile_random); border = straight-line distance to the cell's own polygon outline (0 on the outline, up to about 0.7 at the middle of big cells): unlike edge its width does not depend on the neighbouring cell, so border.smoothstep(0, 0.08) gives crisp angular stones or chippings with an even gap. Distances are about cell widths, scaled per metric so f1 and edge stay within [0, 1] in 99.9% of texels for every metric. Units: a distance d of f1, f2, edge or border is d / scale of the tile width, while blur sigma, radius and width parameters are tile widths: border.smoothstep(0, 0.06) at scale 6 is a gap of about 0.06 / 6 = 0.01 of the tile, and a blur(0.014) after it closes that gap; blur by at most a third of the gap. stretch makes long cells (bark plates, checks, long stones): scale cells across and scale / stretch along `along`; f1, f2 and edge then stretch with the cells, while border stays a true distance in widths across, so its gaps are even on every side. The borders are ruled straight unless bend is set: use it for anything that grew, cracked or broke.
  signature: worley(scale=8, jitter=1, metric="euclid", seed=0, stretch=1, along="y", bend=0)
  outputs:  f1: Gray (default), f2: Gray, id: Gray, edge: Gray, border: Gray
  params:
    scale    Int 1 to 1024, default 8  (cells per tile edge (whole number, so it tiles); about scale x scale cells in total. 4-16 for stones or cells, 32-64 for fine pores, 128-1024 for grit (cells under about 2 texels turn into noise))
    jitter   Float 0 to 1, default 1  (how far points stray from the cell centres: 0 = regular square grid, 1 = fully random, organic cells)
    metric   Enum one of "euclid", "manhattan", "chebyshev", default "euclid"  (distance shape: euclid gives round cells, manhattan diamond-ish facets, chebyshev square-ish blocks)
    seed     Seed 0 to 4294967295, default 0  (pattern variant; two nodes with the same parameters and seed give the identical field, so give each use its own seed (1, 2, 3...))
    stretch  Int 1 to 16, default 1  (cells this many times longer along `along` (1 = round cells; 3-6 for bark plates, wood checks, elongated stones): scale cells across, scale / stretch (rounded, at least 1) along, so it still tiles: pick a scale the stretch divides, with 3 or more cells along (`check` warns, W277))
    along    Enum one of "y", "x", default "y"  (the axis the cells are stretched along (y = down the image: bark; x = across: planks))
    bend     Float 0 to 1, default 0  (how crooked the cell borders are (0 = the exact straight polygons; 0.3 = broken stone, chippings; 0.6 = mud plates, bark, flaking paint; 1 = lumps). Bent at the size of a cell and at every size below, so no warp() is needed after it; ids and distances follow)
  tileable: yes   same look at every size: yes
```

### worley3d

![worley3d](nodes/img/worley3d.png)

`x = worley3d(prop.position)`

```
worley3d  (noise, version 1)
  3D cellular (Voronoi) noise of a position (prop.position, metres), continuous across UV cuts. f1 / f2: distance to the nearest / second nearest cell point in cell widths (f1 mostly 0-0.9); edge = f2 - f1 (0 on cell borders; for lines of even width take cracks3d); id: one random gray per cell.
  signature: worley3d(position, scale=10, jitter=1, seed=0)
  inputs:   position: Vec3
  outputs:  f1: Gray (default), f2: Gray, edge: Gray, id: Gray
  params:
    scale   Float 0.01 to 20000, default 10  (cells per metre: 5-20 for stones or flakes on a prop, 100+ for pores)
    jitter  Float 0 to 1, default 1  (how far points stray from the cell centres: 0 = a regular grid, 1 = fully random)
    seed    Seed 0 to 4294967295, default 0  (pattern variant; give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

## pattern

### aggregate

![aggregate](nodes/img/aggregate.png)

`x = aggregate(size=0.14, smallest=0.03, large=0.7, proud=0.6)`

```
aggregate  (pattern, version 1)
  Broken stone in a binder: asphalt, exposed aggregate concrete, terrazzo, chippings, resin gravel, a gravel bed. Stones of every size from size down to smallest, small ones only where the large ones leave room, each with straight breaks, its own lean and its own number; none is ever cut by another. height: the binder lies at 0.6; relief = 2 x size is true to scale (relief in tile widths). id: one per stone, 0 = binder: colour each stone with tile_random(a.id).value into a ramp with few dark, few pale ones. stone: 1 where stone shows, 0 = binder. hole: how deep a gap is (0.65 = one stone is missing, 1 = down in a crack): dark, rough, no paint. gone (0..1): stones that have fallen out, always whole ones: 0.2 = a fifth of them, above 0.5 the binder goes too, 1 = an open crack; give it crack_open(...).gone and the crack gets the ragged edge of the stones. expose (0..1): times proud, stone by stone: 0 = polished wheel track, 1 = weathered. For loose stones that lie on each other take rocks.
  signature: aggregate(gone=None, expose=None, size=0.012, smallest=0.004, amount=0.9, large=0.5, proud=0.4, angular=1, rough=0.5, depth=1, seed=0)
  inputs:   gone: Gray (optional), expose: Gray (optional)
  outputs:  height: Gray (default), id: Id, stone: Gray, hole: Gray
  params:
    size      Length 0.001 to 0.2, default 0.012  (width of the largest stones, fraction of the tile width (11 mm on a 5 m tile = 0.0022))
    smallest  Length 0.0005 to 0.1, default 0.004  (width of the smallest stones: every size between the two is there)
    amount    Float 0 to 1, default 0.9  (how full of stones it is: 0.9 = stone on stone (asphalt), 0.4 = single ones in much binder)
    large     Float 0 to 1, default 0.5  (how many of the large ones: 0.1 = a few among fine ones, 1 = as many as there is room for)
    proud     Float 0 to 1, default 0.4  (how far the stones stand out of the binder: 0 = ground flush (terrazzo), 0.4 = worn asphalt, 1 = chippings, exposed aggregate)
    angular   Float 0 to 1, default 1  (1 = crushed stone with broken faces, 0 = round river gravel)
    rough     Float 0 to 1, default 0.5  (how rough faces, outlines and binder are: 0 = ground and polished, 0.5 = broken stone, sandy binder)
    depth     Float 0 to 1, default 1  (how deep the holes and cracks of gone are)
    seed      Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### ashlar

![ashlar](nodes/img/ashlar.png)

`x = ashlar()`

```
ashlar  (pattern, version 3)
  Stone blocks in courses of different heights, the blocks of each course of different lengths: coursed ashlar, squared rubble, rock-faced concrete block, a bridge or castle wall. Same outputs as tiles (height, id = 1 + course x count[0] + block, edge, uv inside the block, parity), so tile_random(a.id), a.pick(...) and a.uv work as on bricks. Courses start at the image's top edge (course 0 is the top one); the tile wraps. course_var = 0 and length_var = 0 is a brick bond. Rubble: add size_var (uneven joints) and corner. Rock-faced fronts: a wide bevel and a pitched face (see the cookbook "ashlar wall").
  signature: ashlar(count=(4, 6), course_var=0.5, length_var=0.5, row_offset=0.5, gap=0.006, bevel=0.008, height_var=0.1, size_var=0, corner=0, wear=0.5, seed=0)
  outputs:  height: Gray (default), id: Id, edge: Gray, uv: Vec2, parity: Gray
  params:
    count       IntVec2Param 1 to 64, default (4, 6)  (blocks per course (on average) and courses per tile (whole numbers, so it wraps))
    course_var  Float 0 to 0.8, default 0.5  (how much the course heights differ: each course is 1 - course_var to 1 + course_var of the average (0 = all equal, as bricks))
    length_var  Float 0 to 0.9, default 0.5  (how much the block lengths differ in a course: 1 - length_var to 1 + length_var of the average (0 = equal blocks, joints in line every other course))
    row_offset  Float -0.5 to 0.5, default 0.5  (shift of every other course in block lengths (0.5 = joints over the middle of the block below, before length_var moves them))
    gap         Length 0 to 0.05, default 0.006  (grout/mortar gap between tiles, fraction of the tile width (0.005 = thin line, 0.02 = wide mortar))
    bevel       Length 0 to 0.1, default 0.008  (width of the rounded edge from the gap up to the tile top, fraction of the tile width (0 = sharp, anti-aliased); capped at what fits)
    height_var  Float 0 to 1, default 0.1  (random per-tile height drop: each tile top is 1 - height_var x random (0 = all tops at 1))
    size_var    Float 0 to 0.5, default 0  (random size per tile: each side moves in by its own random share of size_var x half a cell, so faces get smaller and sit off-centre and the joints vary in width (0 = all faces fill their cell; 0.2-0.4 = hand-cut stones). id and uv still cover the whole cell)
    corner      Length 0 to 0.1, default 0  (radius of rounded tile-face corners, fraction of the tile width (0 = square; about a quarter of the cell = worn setts); capped at what fits)
    wear        Float 0 to 1, default 0.5  (how worn the pieces are: edges that run in and out down to the texel, bites and knocked corners, bevels blunt here and crisp there, faces that tilt and swell, no two alike (0 = exact, cut by a machine; 0.2 = freshly dressed stone, 0.5 = an old wall, 1 = a ruin). Pieces only lose material: id, uv and the layout stay the same)
    seed        Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### brick_faces

![brick_faces](nodes/img/brick_faces.png)

`x = brick_faces(id=tiles(count=(2, 5), row_offset=0.5, gap=0).id, size=0.17, joint=0.025)`

```
brick_faces  (pattern, version 1)
  Turns flat pieces into fired bricks that stand out of their joints: common brick, clinker, old salvaged brick, blocks, brick floors. Give it the id of any layout: the bricks patina measure --rows found, masonry(...).id, tiles, hex. Every brick gets a face of its own: tilt and gentle dips, drag marks of the clay lengthwise, folds, pits, a sharp crumbled arris; some are nearly whole, others have lost a corner, a piece of an edge or their fired skin. Follow it with fill_joints(b.height, id=b.id, size=the same, sag=0.5) for the mortar. height: 0 = plane of the joints, relief = size is true to scale. id: 0 outside of the crumbled outline; piece: the same without the 0 (tile_random, palette(id=): each brick its own colour). tone: colour * (0.5 + b.tone), firing clouds, grain, dark hollows. chip: broken places, which show paler clay: mix(skin, fresh, 0.5 * b.chip). holes: pits and folds (dirt). edge: 1 on the outline. A piece narrower than a third of size is left to the mortar. For large blocks give the size of a common brick beside them, or the damage grows with them; for broken stone take stone_faces.
  signature: brick_faces(id, size=0.1, proud=0.5, uneven=0.5, chips=0.5, spalled=0.25, cracks=0.5, rough=0.5, worn=0, joint=0, seed=0)
  inputs:   id: Id
  outputs:  height: Gray (default), id: Id, tone: Gray, holes: Gray, edge: Gray, piece: Id, chip: Gray
  params:
    size     Length 0.005 to 0.5, default 0.1  (Goes in a later version: take bricks. height of a brick (the shorter side of its face), fraction of the tile width. Chips, folds and grain follow from it; relief = size is true to scale)
    proud    Float 0 to 1, default 0.5  (how far the bricks stand out of the joints: 0 = flush, 0.5 = 1 cm on a common brick, 1 = far out)
    uneven   Float 0 to 1, default 0.5  (how much one stands out more than another, leans and lies askew: 0 = laid by a machine, 0.5 = by hand)
    chips    Float 0 to 1, default 0.5  (nicks along the edges and knocked-off corners: 0 = none, 0.5 = most bricks a little and a few badly, 1 = salvaged bricks)
    spalled  Float 0 to 1, default 0.25  (share of the bricks that have lost a part of their fired skin (frost): 0 = none)
    cracks   Float 0 to 1, default 0.5  (folds and firing cracks in the clay: 0 = none, 0.5 = on about half of the face, 1 = all over)
    rough    Float 0 to 1, default 0.5  (drag marks, dents, pits and grain: 0 = pressed smooth (clinker), 0.5 = common brick, 1 = moulded by hand)
    worn     Float 0 to 1, default 0  (0 = sharp edges, 0.4 = weathered for a century, 1 = rounded off)
    joint    Length 0 to 0.1, default 0  (width taken off between bricks that touch (tiles, layout: ids without gaps), fraction of the tile width)
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### bricks

![bricks](nodes/img/bricks.png)

`x = bricks(count=(3, 8), joint=0.018, variety=0.8, chips=0.4)`

```
bricks  (pattern, version 1)
  A brick wall, brick by brick: modern, rustic, hand-made, salvaged. Laid in a bond, or on the bricks patina measure --rows bricks found in a picture (id=, size= the height of a course). Most bricks are ordinary and a few are not: rough, chipped, overburnt. Mortar clings to them, sandy where its skin has washed off, and fills what broke off. height / 7 = 1 cm on a wall of ordinary bricks: relief = size, or 1 / courses. The colours are yours, the masks say where: clay * 2 * mix(dark, pale, b.mottle), the same with b.speck; mix(clay, smoke, b.core), b.band (where other bricks lay across in the kiln), b.spots (melted iron, nearly black), b.chip (fresh clay), b.film (mortar left on the brick: mix(clay, mortar, 0.5 * b.film)); then both times 0.5 + b.tone, and mix(mortar, clay, b.brick). piece is the number of the brick, also in the joint beside it: tile_random(b.piece) gives each its own colour. patina start bricks PICTURE does all of this from a photo.
  signature: bricks(id=None, count=(8, 24), bond="running", size=0.06, joint=0.006, variety=0.6, chips=0.35, torn=0, creased=0, pits=0.3, spots=0, spalled=0, worn=0.05, recess=0.35, hollow=0.4, smear=0.1, aged=0.3, seed=0)
  inputs:   id: Id (optional)
  outputs:  height: Gray (default), id: Id, piece: Id, brick: Gray, tone: Gray, core: Gray, band: Gray, spots: Gray, holes: Gray, chip: Gray, film: Gray, mottle: Gray, speck: Gray
  params:
    count    IntVec2Param 1 to 64, default (8, 24)  (bricks per course and courses per tile; flemish and wild: pairs of a long and a short one. Not used with id=)
    bond     Enum one of "running", "third", "flemish", "english", "stack", "common", "wild", default "running"  (how they are laid)
    size     Length 0.005 to 0.5, default 0.06  (only with id=: height of a course (brick and joint), fraction of the tile width)
    joint    Length 0 to 0.1, default 0.006  (width of the joints, fraction of the tile width (12 mm on a 2 m tile = 0.006). With id= pieces that leave gaps: 0)
    variety  Float 0 to 1, default 0.6  (how much one brick differs from the next, in everything: 0 = one mould, 0.5 = factory bricks, 1 = salvaged from many houses)
    chips    Float 0 to 1, default 0.35  (pieces off edges and corners: a few on some bricks)
    torn     Float 0 to 1, default 0  (drag-faced (rustic, wire-cut) bricks: skin lifted in scabs)
    creased  Float 0 to 1, default 0  (hand-moulded bricks: folds of the clay)
    pits     Float 0 to 1, default 0.3  (small holes, many on a few bricks)
    spots    Float 0 to 1, default 0  (iron that melted in the kiln: dark ragged blots, most of them in the smoky middle)
    spalled  Float 0 to 1, default 0  (share of the bricks that lost their skin to frost)
    worn     Float 0 to 1, default 0.05  (rounded edges and corners: 0.4 = a century of weather)
    recess   Float -0.5 to 2, default 0.35  (how far the mortar lies behind the bricks, about cm)
    hollow   Float 0 to 1, default 0.4  (how hollow the joint was struck: 0 = flat)
    smear    Float 0 to 1, default 0.1  (mortar left on the bricks: 0 = clean, 0.5 = sloppy, 1 = daubed over)
    aged     Float 0 to 1, default 0.3  (mortar washed out and holed)
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### broken_plates

![broken_plates](nodes/img/broken_plates.png)

`x = broken_plates()`

```
broken_plates  (pattern, version 1)
  Broken plates that lie over each other, from large to small: a layered rock face, slate, shale, bark, scaling rust, old coats of paint, plaster that comes off in sheets. Each is thick where it broke off and runs out into the surface behind it, so there are ledges with a light and a dark side and no outlines. height: relief = size / 4 for rock, size / 10 for slate, rust and paint; add a broad fbm (the face bulges) and fine_detail (the grain), both are missing here. id: one per plate, 0 = the surface under all of them (tile_random: every sheet its own shade). lip: 1 on the broken faces: paler, fresher, rougher. scar: 1 where a flake came off and left a hollow: fresh colour. gap: the dark slit under a crisp edge. Dust and silt lie on the ledges: weather, or a mask from height - blur. For stones that lie loose take rocks, for skins torn off one body peel_off.
  signature: broken_plates(size=0.25, smallest=0.008, stretch=2.5, angle=270, stray=0.15, tilt=1, amount=0.7, small=0.5, patchy=0.7, ragged=0.5, worn=0.3, scars=0.3, seed=0)
  outputs:  height: Gray (default), id: Id, lip: Gray, scar: Gray, gap: Gray
  params:
    size      Length 0.01 to 0.35, default 0.25  (radius of the largest plates, fraction of the tile width)
    smallest  Length 0.002 to 0.35, default 0.008  (radius of the smallest flakes; every size between the two is there. Equal to size = one size only)
    stretch   Float 1 to 6, default 2.5  (how much longer the broken edge is than the plate is deep: 1 = round flakes of paint and rust, 2.5 = layered rock, 5 = bark, long ledges)
    angle     Float 0 to 360, default 270  (the way the broken edges face, degrees: 0 = right, 90 = up, 270 = down)
    stray     Float 0 to 1, default 0.15  (each its own way: 0 = all ledges in line, 0.15 = natural layers, 1 = every way (paint, rust))
    tilt      Float 0 to 1, default 1  (1 = plates thick at the broken edge that run out into the surface behind it (rock, bark, scales); 0 = even layers with an edge all round (paint, rust scale))
    amount    Float 0 to 1, default 0.7  (how much is covered: 1 = flake on flake, 0.2 = a few on a plain surface)
    small     Float 0 to 1, default 0.5  (how many of the small ones: 0 = only the large plates, 0.5 = weathered rock, 1 = shattered down to splinters)
    patchy    Float 0 to 1, default 0.7  (0 = spread evenly; 1 = much broken in some places, calm faces between them)
    ragged    Float 0 to 1, default 0.5  (how torn the edges are)
    worn      Float 0 to 1, default 0.3  (0 = freshly broken, 0.3 = weathered, sharp here and soft there, 1 = rounded over)
    scars     Float 0 to 1, default 0.3  (share of the smaller flakes that broke out and left a hollow)
    seed      Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### by_place

![by_place](nodes/img/by_place.png)

`x = by_place()`

```
by_place  (pattern, version 1)
  Values or colours by place: a coarse table (up to 96 x 96 cells) spread over the tile, with borders that wander, so the grid does not show. How bright, how dirty, how worn, how overgrown each area is, as measured from an original by patina measure or written by hand. Multiply a colour with it, or give it to density=, amount=, mask= of other nodes. It holds large areas only; the detail is made by the other nodes.
  signature: by_place(values="0.2 0.5 0.9
0.6 0.3 0.4
0.8 0.7 0.1", kind="value", soft=1, ragged=0.4, wrap="both", seed=0)
  outputs:  value: Gray (default), color: Color
  params:
    values  GridText, default "0.2 0.5 0.9
0.6 0.3 0.4
0.8 0.7 0.1"  (text in triple quotes, one line per row, top row first: numbers with blanks between them, or #rrggbb colours, or x and two hex digits per cell (what patina measure writes))
    kind    Enum one of "value", "brightness", default "value"  (value: numbers 0 to 1, taken as they are (shares, masks). brightness: 0 to 255 as a picture stores it, turned into linear light)
    soft    Float 0 to 1, default 1  (how gradual the change from one cell to the next is: 1 = all the way, 0 = hard steps)
    ragged  Float 0 to 2, default 0.4  (how far the borders wander, in cells: 0 = exactly the grid (parts of a machine), 0.4 = natural, 1 = torn)
    wrap    Enum one of "none", "x", "y", "both", default "both"  (which way the table goes round: both = a tile, x = a strip that repeats sideways, none = an atlas)
    seed    Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: no   same look at every size: yes
```

### cast_concrete

![cast_concrete](nodes/img/cast_concrete.png)

`x = cast_concrete(size=0.04, tie_size=0.1, repeat=(2, 2)).height`

```
cast_concrete  (pattern, version 1)
  Concrete as it comes out of the form, cut into the relief: few and uneven blow holes in swarms, round tie holes with a chipped rim, level joints between two pours that open and crumble in places, patches where the skin has weathered off, and a skin that stays calm over most of the wall. height: relief = size is true to scale. tone: colour * (0.5 + c.tone). holes: 0..1, dirt in blow holes, joints and tie holes: mix(grey, dark, c.holes * 0.9). ties: the tie holes alone (plug them, rust). drips: where water seeps out: water_stains(source=c.drips, length=0.08, width=0.02). sand: where the skin is gone (rougher, warmer). density: where the blow holes are, 0.5 = as usual. broken: where the joints have broken out, 0..1, instead of crumbled. Rain from the top edge: water_stains(surface=c.tone). For cracks add crack_line or fractures, for board marks planks.
  signature: cast_concrete(density=None, broken=None, size=0.0075, holes=0.5, patchy=0.5, tie_size=0.015, ties=[(0.5, 0.5)], repeat=(3, 3), joints=1, joint_at=0.35, crumbled=0.4, sandy=0.4, rough=0.5, uneven=0.5, cloudy=0.4, seed=0)
  inputs:   density: Gray (optional), broken: Gray (optional)
  outputs:  height: Gray (default), tone: Gray, holes: Gray, ties: Gray, drips: Gray, sand: Gray
  params:
    size      Length 0.001 to 0.1, default 0.0075  (the largest blow holes across, fraction of the tile width (3 cm on a 4 m wall = 0.0075); relief = size is true to scale)
    holes     Float 0 to 1, default 0.5  (blow holes: 0 = none, 0.3 = good work, 0.5 = ordinary, 1 = badly shaken)
    patchy    Float 0 to 1, default 0.5  (how much they gather in swarms)
    tie_size  Length 0 to 0.1, default 0.015  (tie holes across, fraction of the tile width (6 cm on a 4 m wall = 0.015); 0 = none)
    ties      Positions 0 to 1, default [(0.5, 0.5)]  (where they are: a list of (x, y), (0, 0) the top-left corner, +y down; with repeat, inside one cell)
    repeat    IntVec2Param 1 to 8, default (3, 3)  ((nx, ny): the list in every cell of an nx x ny grid)
    joints    Int 0 to 8, default 1  (joints between two pours, level lines across the wall; 0 = none)
    joint_at  Float 0 to 1, default 0.35  (height of the first one, 0 = top; the others follow evenly)
    crumbled  Float 0 to 1, default 0.4  (how much of the joints has broken out)
    sandy     Float 0 to 1, default 0.4  (how much of the smooth skin has weathered off so that the sand shows)
    rough     Float 0 to 1, default 0.5  (grain of the surface: 0 = steel form, 0.5 = plywood, 1 = weathered)
    uneven    Float 0 to 1, default 0.5  (slow bulges of the form)
    cloudy    Float 0 to 1, default 0.4  (light and dark clouds in some places, drying marks; the rest stays calm)
    seed      Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### colonies

![colonies](nodes/img/colonies.png)

`x = colonies()`

```
colonies  (pattern, version 3)
  Natural patches that grow and merge: lichen, verdigris, salt crust, rust bloom, paint peel, lost granules, puddles. Colonies of several sizes (many small, few large) with lobed outlines and broken fractal edges (bays, spurs, satellite specks), merging where they meet; not stickers or blurred noise. mask: the patches, a hard edge one texel wide. rim: 1 at the outline fading inwards over rim_width (a lichen's pale growing edge, a salt tide line, the lifted lip of peeling paint). height: rises from the outline over rim_width to a crust shaped by interior. interior: crystals, crust plates or mottling of about grain (0..1, everywhere; use it inside the mask). id: one per colony (0 outside); random: a value in 0..1 per colony, for tone; radial: 0 at a colony's centre to 1 at its outline (paler or darker centres, zones, growth falloff). Optional density (Gray 0..1) decides where colonies grow: each colony is centred on it (drawn inside its cell in proportion to density, so thin joints, pits and board ends get colonies along them) and the cover is about the amount figure times the density's mean; with follow, how far they spread: cavities for verdigris and dirt, joints for salt and moss, one side for lichen.
  signature: colonies(density=None, size=0.05, levels=3, amount=0.35, lobes=0.5, edge=0.6, follow=0.5, rim_width=0.004, grain=0.016, texture="granular", seed=0, form="patch", porosity=0, stretch=1, direction="x", cover=0, feather=0, rough=0.5)
  inputs:   density: Gray (optional)
  outputs:  mask: Gray (default), interior: Gray, rim: Gray, height: Gray, id: Id, random: Gray, radial: Gray
  params:
    size       Length 0.005 to 0.25, default 0.05  (radius of the largest colonies, fraction of the tile width; each smaller level is half as big)
    levels     Int 1 to 4, default 3  (size classes: each level has four times as many colonies at half the radius (1 = one size; 3 = many small, few large))
    amount     Float 0 to 1, default 0.35  (how much grows: up to 0.5 the share of places that get a colony; above 0.5 every place does and the colonies widen and merge. Cover at levels 3: about 15 % at 0.2, 25 % at 0.35, 35 % at 0.5, 45 % at 0.75, 60 % at 1 (levels 1: under half of that, 2: three quarters, 4: a fifth more). With density: that share of the density's mean, also for thin joints and pits (a soft density with high follow falls short above 0.5))
    lobes      Float 0 to 1, default 0.5  (how lobed the outlines are (0 = round, 1 = strongly lobed))
    edge       Float 0 to 1, default 0.6  (how broken the edge is: fractal bays, spurs and small satellite specks along the outline (0 = smooth outline))
    follow     Float 0 to 1, default 0.5  (with density bound: how closely the outlines follow it (0 = colonies centred on the density spread past it; 1 = they stop where density reaches 0, so they fill dents or joints); the cover stays about the same (smaller colonies, more of them))
    rim_width  Length 0.0005 to 0.05, default 0.004  (width of the rim inside the outline (rim output) and of the rise of height from the outline, fraction of the tile width)
    grain      Length 0.001 to 0.05, default 0.016  (size of the interior detail (crystals, crust plates), fraction of the tile width; detail under 4 texels fades out, so it never flickers)
    texture    Enum one of "granular", "cracked", "smooth", "tufted", default "granular"  (interior detail: granular (domed grains of random tone: salt, verdigris, rust bloom), cracked (plates split by thin cracks: crustose lichen, dried crust), smooth (soft mottling: peel, stains, puddles), tufted (small bright tips over dark gaps on soft lumps: moss, cushion plants))
    seed       Seed 0 to 4294967295, default 0  (random stream of this node)
    form       Enum one of "patch", "rosette", "cushion", default "patch"  (shape of each colony: patch (lobed blobs, the outline set by lobes and edge), rosette (round with radial lobes: tips and notches around the rim, 7-14 per colony, depth = lobes; crusty and leafy lichen), cushion (a dome per colony with a crease where colonies meet, lumpy with the interior: moss cushions; height is the dome))
    porosity   Float 0 to 1, default 0  (gaps between the interior's grains (grain cells) that open towards the outline: 0 = a solid fill; 0.5 = nearly solid centre, grains thinning to scattered specks at the edge (crustose lichen, mould, rust bloom); 1 = loose grains over most of the colony. The ground shows through the gaps (mask 0 there). Grains under about 2 texels at the render size cannot be drawn and fade into an even partial mask, a flat paler tone: keep grain at 2+ texels for a visible speckle (0.004 at 512 px))
    stretch    Int 1 to 8, default 1  (colonies this many times longer along direction than across (a whole number): paint peeling along the grain, streaky stains, rust along a seam)
    direction  Enum one of "x", "y", default "x"  (the long axis of stretched colonies: x (across) or y (down))
    cover      Float 0 to 1, default 0  (0 = amount sets how far the colonies grow. Above 0: the share inside the outlines is set exactly: of the tile, or with density of the density's mean (cover=0.6 on a joint mask fills about 60 % of the joints); amount then only sets how many separate colonies there are (keep it at least half the cover, or they cannot grow that far). With porosity the share counts the grains (the gaps between them are left out). With a density, cover=1 fills only the density's mean: raise the density for more. stats and the sheet note what it asked for and what it got)
    feather    Float 0 to 1, default 0  (a soft, powdery margin: over this outer share of each colony's radius the mask thins out towards the outline, the interior's bright grains reaching out and its dark gaps reaching in (0 = a hard edge one texel wide). Verdigris, moss, lichen thalli, mould, worn paths: 0.3-0.6. Only mask changes (rim, height and interior stay), and cover counts the outline, so the mask's mean drops by about a third of feather. Small colonies stay faint as a whole; the speckle needs grains of 4+ texels)
    rough      Float 0 to 1, default 0.5  (how crooked everything is that a ruler or a compass would draw straight: the borders of the grains and plates inside, the cracks between them (they open and close), the fray of the outline down to the texel, the lobes of rosettes. 0 = flat polygons, round grains, soft outlines (the look before version 3); 0.5 = grown; 1 = crumbling)
  tileable: yes   same look at every size: yes
```

### crack_line

![crack_line](nodes/img/crack_line.png)

`x = crack_line()`

```
crack_line  (pattern, version 3)
  One crack between two chosen points (a crack across a wall or a slab, not a network and not a line that wraps round the tile), or, with count, one crack in each of exactly round(chance x cells) grid cells that line up with tiles(count=..., align=...) (cracked floor tiles: a predictable number, each cut at its tile's border). The crack wanders (wiggle), changes width (width_var), narrows to its ends (taper) and sends side cracks (branches, branch_length). depth: a groove with broken walls (rough), 1 at the centre of the crack (lower where it is narrow), 0 elsewhere; subtract it from height and use it as a dark mask. dist: distance to the crack's centre line in tile widths (0..0.5) in cells that have a crack, 0.5 elsewhere (dirt along the crack: 1 - dist.smoothstep(0, 0.01)). along: 0 at start to 1 at end on the crack itself, 0 off it (a side crack has the value where it leaves). id: 1 + the cell's index in cells with a crack (the whole cell), 0 elsewhere. With count (1, 1) the crack tiles: a part past the tile edge shows on the other side, as on the next tile of a wall (a strip, material(tile="x"), wraps it across only).
  signature: crack_line(start=(0.1, 0.25), end=(0.9, 0.7), count=(1, 1), align="center", chance=1, jitter=0.3, width=0.004, width_var=0.5, taper=0.8, wiggle=0.5, branches=2, branch_length=0.08, jagged=0, spall=0, sub_branches=0, seed=0, rough=0.5)
  outputs:  depth: Gray (default), dist: Gray, along: Gray, id: Id
  params:
    start          Vec2Param -1 to 2, default (0.1, 0.25)  (where the crack starts: tile coordinates (0..1, x right, y down) with count (1, 1), else coordinates inside each cell; outside 0..1 starts it past the edge)
    end            Vec2Param -1 to 2, default (0.9, 0.7)  (where the crack ends, like start)
    count          IntVec2Param 1 to 16, default (1, 1)  (cells across and down: (1, 1) = one crack in the tile, drawn so it tiles (it continues over the tile edge); (4, 4) = the cells of tiles(count=(4, 4)), each crack cut at its cell's border)
    align          Enum one of "center", "edge", default "center"  (where the cell borders sit, as in tiles(align=...): center (tiles' default) or edge (borders on the image edge); not used with count (1, 1))
    chance         Float 0 to 1, default 1  (share of the cells that get a crack: exactly round(chance x cells) of them (at least one), so 0.25 of 16 tiles is 4 cracked tiles)
    jitter         Float 0 to 1, default 0.3  (how far each cell's crack ends move from start and end, up to 0.3 of the cell at 1 (0 = all cracks alike))
    width          Length 0.0005 to 0.05, default 0.004  (width of the crack at its widest, fraction of the tile width; under 2 texels it is drawn 2 texels wide and fainter)
    width_var      Float 0 to 1, default 0.5  (how much the width changes along the crack (0 = even))
    taper          Float 0 to 1, default 0.8  (how much the crack narrows at both ends (1 = to a point))
    wiggle         Float 0 to 1, default 0.5  (how much the crack wanders sideways (0 = a straight line; 1 = about a tenth of its length))
    branches       Int 0 to 12, default 2  (side cracks per crack, leaving it at 25-60 degrees)
    branch_length  Length 0 to 0.5, default 0.08  (longest side crack, fraction of the tile width)
    jagged         Float 0 to 1, default 0  (angular brittle kinks (0 = smooth wandering curve; 1 = sharp piecewise-linear fracture kinks around stones/aggregate))
    spall          Float 0 to 1, default 0  (asymmetric chipped/spalled edge breakup along the crack walls (0 = clean V-groove; 0.5-0.9 = chipped asphalt/concrete lip))
    sub_branches   Int 0 to 4, default 0  (secondary micro-forks sprouting off each primary branch)
    seed           Seed 0 to 4294967295, default 0  (random stream of this node)
    rough          Float 0 to 1, default 0.5  (how broken the crack is: crooked down to the pixel, opening and closing, the two walls different, lips crumbled out here and there (0 = a clean even groove, for glass or a cut; 0.25 = crisp; 1 = crumbling asphalt))
  tileable: yes   same look at every size: yes
```

### debris

![debris](nodes/img/debris.png)

`x = debris()`

```
debris  (pattern, version 1)
  Sticks, split wood and chips that lie on each other: driftwood, forest litter, wood chips, a pile of twigs, building waste, straw. Large ones rest on the high places of what is under them and bridge the gaps, small litter fills those, a few small ones lie on top. height: relief = size is true to scale. id: one per piece, 0 = the ground (tile_random, palette(id=) and fine_detail(id=): each piece its own colour). cover: 1 where a piece lies. uv: x along the piece, y across it. grain: fibres along the piece, 0..1, mean 0.5: colour * (0.35 + 1.1 * w.grain). crack: drying cracks (dark). end: 1 at the broken ends and where flakes came off (paler, fresher). tint: 0..1, mean 0.5, colour that changes along each piece. large: length of the piece against size (large ones bleached, small ones dark and damp). density: 0..1, which pieces are there, always whole ones. ground: a height under the heap, in the unit of the output, the pieces lie on it (rocks: height * its relief / size). For blades, needles and leaves take plants, for stones rocks.
  signature: debris(density=None, ground=None, size=0.12, smallest=0.006, wide=0.08, amount=1, small=0.6, split=0.35, chips=0.25, angle=0, stray=1, bend=0.25, torn=0.8, chipped=0.35, patchy=0.5, seed=0)
  inputs:   density: Gray (optional), ground: Gray (optional)
  outputs:  height: Gray (default), id: Id, cover: Gray, uv: Vec2, grain: Gray, crack: Gray, end: Gray, large: Gray, tint: Gray
  params:
    size      Length 0.01 to 0.4, default 0.12  (half the length of the longest pieces, fraction of the tile width)
    smallest  Length 0.002 to 0.4, default 0.006  (half the length of the smallest: every size between the two is there)
    wide      Float 0.01 to 0.4, default 0.08  (how wide a piece is for its length: 0.03 = twigs, needles, 0.08 = sticks, 0.2 = split wood, bark)
    amount    Float 0 to 2, default 1  (how much lies there: 0.2 = a few pieces, 1 = the ground shows in places, 2 = a thick heap)
    small     Float 0 to 1, default 0.6  (how much small litter lies between and on the large pieces)
    split     Float 0 to 1, default 0.35  (share of flat, split pieces; the others are round sticks)
    chips     Float 0 to 1, default 0.25  (share of short, broad chips)
    angle     Float 0 to 360, default 0  (the way the pieces lie, degrees: 0 = across, 90 = up; matters when stray is below 1)
    stray     Float 0 to 1, default 1  (1 = every way, 0.2 = washed or raked into one direction)
    bend      Float 0 to 1, default 0.25  (how crooked they are: 0 = straight laths, 0.25 = driftwood, 1 = twisted twigs)
    torn      Float 0 to 2, default 0.8  (the ends: 0 = sawn, 0.8 = snapped, 2 = long splinters)
    chipped   Float 0 to 1, default 0.35  (slivers split off the sides, flakes lifted out of the face: 0 = whole, 0.35 = weathered, 1 = chopped, shredded)
    patchy    Float 0 to 1, default 0.5  (0 = spread evenly, 1 = heaps and bare places)
    seed      Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### fill_joints

![fill_joints](nodes/img/fill_joints.png)

`x = fill_joints(stone_faces(id=masonry(style="rubble", count=(3, 4)).id, size=0.13, joint=0.03).height, id=stone_faces(id=masonry(style="rubble", count=(3, 4)).id, size=0.13, joint=0.03).id, size=0.13)`

```
fill_joints  (pattern, version 1)
  Mortar between stones or bricks that already have a height: stone_faces, or any units that stand out of a gap (id 0 = the gap). It is a rough surface of its own and whichever is higher shows, so the border is ragged as in a real wall: it climbs onto the edges here, shrank away with a dark gap there, low corners drown in it. height: both together, for the material, in the unit of the height given; size: the size of stone_faces (otherwise the relief of the material). stone: 1 where the stone shows: mix(lime, rock, j.stone). tone: the shade of the mortar: lime_colour * (0.5 + j.tone). film: lime left on the faces near the joints: mix(rock, lime, 0.6 * j.film). holes: cracks and pits of the mortar (dirt). fill: the surface of the mortar alone. masonry has mortar of its own; this one is for stones.
  signature: fill_joints(height, id, size=0.085, fill=0.5, smear=0.4, shrunk=0.3, sandy=0.5, grain=0.003, cracks=0.4, film=0.5, sag=0, seed=0)
  inputs:   height: Gray, id: Id
  outputs:  height: Gray (default), stone: Gray, tone: Gray, film: Gray, holes: Gray, fill: Gray
  params:
    size    Length 0.01 to 0.4, default 0.085  (the unit of height, fraction of the tile width: the size given to stone_faces, for other stones and bricks the relief)
    fill    Float 0 to 1, default 0.5  (how full the joints are: 0.2 = raked out, 0.5 = level with the edges of the stones, 0.8 = bulging, low stones drown)
    smear   Float 0 to 1, default 0.4  (how much of the edges the mortar climbs: 0 = struck clean, 0.4 = here and there, 1 = daubed over)
    shrunk  Float 0 to 1, default 0.3  (stretches where it came away from the stone: a dark gap)
    sandy   Float 0 to 1, default 0.5  (how much of its skin has weathered off so that the sand shows)
    grain   Length 0.0005 to 0.02, default 0.003  (the coarsest sand, fraction of the tile width (4 mm on a 1.5 m tile = 0.003))
    cracks  Float 0 to 1, default 0.4  (hair cracks from drying)
    film    Float 0 to 1, default 0.5  (lime left on the faces, thickest at the joints)
    sag     Float 0 to 1, default 0  (how hollow the mortar hangs between two stones: 0 = level, 0.5 = a weathered brick joint, 1 = a deep trough)
    seed    Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### folded

![folded](nodes/img/folded.png)

`x = folded()`

```
folded  (pattern, version 1)
  Tarpaulin, canvas, a bed sheet, paper, a flag: a sheet that was folded up and spread out again. Its shape is worked out as cloth finds it (it bends, but does not stretch), so panels tilt, folds run from crossing to crossing, and sharp crumples have flat faces between them. height: 0.5 = lying flat; with relief = a fifth of a panel (0.04 for five panels) the slopes are true, less = pressed flat. crease: 1 on the lines of the folds and on sharp crumples, broken up as rubbed cloth is: make it paler or bare there. Weave or grain goes on top: height = f.height + 0.01 * w.height.
  signature: folded(count=(5, 6), fold=0.4, rumple=0.45, crumple=0.5, stiff=0.5, uneven=0.5, seed=0)
  outputs:  height: Gray (default), crease: Gray
  params:
    count    IntVec2Param 1 to 16, default (5, 6)  (panels across and down between the folds. The folds that run across were made first and go right through; the ones that run down turn over and shift in every strip (rotate90 for the other way round))
    fold     Float 0 to 1, default 0.4  (how far the folds still stand up: 0 = no folds, only rumples (count then sets their size), 0.4 = spread out and lain on for a while, 1 = just unfolded)
    rumple   Float 0 to 1, default 0.45  (loose cloth between the folds: 0 = pulled flat, 0.45 = spread out by hand, 1 = thrown down)
    crumple  Float 0 to 1, default 0.5  (small sharp creases from being handled, stuffed away and stepped on: 0 = none (new, ironed), 0.5 = used tarpaulin, 1 = paper out of the bin)
    stiff    Float 0 to 1, default 0.5  (0 = thin and soft, many small round folds that leave no mark (bed sheet, silk), 0.5 = canvas, tarpaulin, 1 = paper, foil, stiff plastic: few large flat faces with sharp edges)
    uneven   Float 0 to 1, default 0.5  (0 = folded with a ruler, 1 = folded by hand several times: unequal panels, folds that are missing, faint or doubled)
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### fractures

![fractures](nodes/img/fractures.png)

`x = fractures()`

```
fractures  (pattern, version 4)
  Cracks: a network of fractures around plates (mode network) or count long fractures across the tile (mode lines), each with finer secondary cracks that branch off and end at random corners. depth: a groove with broken walls (rough), 1 at the centre of a main crack (secondary cracks 0.7), 0 elsewhere; subtract it from height and use it as a dark mask. dist: distance to the nearest crack centre line in tile widths (0..0.5), for plates that curl up or dirt that collects along cracks (the mask does not change it). id: one per plate (network; 1 everywhere in lines mode), for tile_random: per-plate tone, height, curl. uv: position inside the plate from its centre point, in plate widths (about -0.7..0.7; lines mode 0): a per-plate tilt is uv.x * a + uv.y * b with a, b from tile_random(id). crack_id: one per crack segment, the crack nearest to the texel (a network edge between two plates, a quarter-tile piece of a long fracture, or a secondary crack edge): tile_random(crack_id).value.threshold(0.6) picks segments, for sealed cracks or weeds in some of them. Optional mask (Gray 0..1, read per texel): depth is multiplied by it, so cracks stop at its edge (inside chosen tiles: tiles(...).edge and tile_random(...id) thresholded).
  signature: fractures(mask=None, mode="network", scale=5, count=2, angle=0, angle_spread=90, strands=3, width=0.004, width_var=0.5, wiggle=0.5, branches=0.5, detail=16, branch_width=0.5, reach=0.08, seed=0, rough=0.5)
  inputs:   mask: Gray (optional)
  outputs:  depth: Gray (default), dist: Gray, id: Id, crack_id: Id, uv: Vec2
  params:
    mode          Enum one of "network", "lines", default "network"  (network: a mesh of main fractures around plates (mud, plaster, glaze); lines: count long fractures that run across the whole tile (a cracked slab or tile; mask them to the tiles you want))
    scale         Int 1 to 32, default 5  (network: plates per tile edge (whole number, so it tiles); about scale x scale plates)
    count         Int 1 to 8, default 2  (lines: number of long fractures; each crosses the whole tile and wraps, so it shows as 1 to 3 parallel passes (see angle))
    angle         Float -180 to 180, default 0  (lines: main direction of the fractures in degrees (0 = along x, 90 = along y, +y down); snapped to the nearest direction that tiles: 0 or 90 (one pass across the tile), 45 or -45 (two diagonal passes), 26.6, -26.6, 63.4 or -63.4 (three passes); `patina stats` lists the direction each fracture got)
    angle_spread  Float 0 to 180, default 90  (lines: random direction range around angle (before the snap; under about 20 every fracture snaps to the same direction))
    strands       Int 1 to 3, default 3  (lines: most passes one fracture may show per tile: 1 = only 0 and 90 degrees, 2 = also 45 and -45, 3 = also 26.6 and 63.4 (the angle snaps to the nearest allowed direction))
    width         Length 0.0005 to 0.05, default 0.004  (width of the main cracks, fraction of the tile width (0.002 = hairline, 0.01 = open gap); narrower than 2 texels draws a 2 texel line of lower depth, so the average stays the same at every size: the peak is then about (width in texels) / 2 (0.0016 at 512 px is 0.8 texels and peaks near 0.4), so a threshold above that removes the cracks; threshold under the peak, or keep width at 2 / size or more (W210 and patina stats name it))
    width_var     Float 0 to 1, default 0.5  (how much the width changes along a crack (0 = even width; 1 = pinches to nothing in places))
    wiggle        Float 0 to 1, default 0.5  (how much the cracks wander (0 = straight polygon edges or straight lines))
    branches      Float 0 to 1, default 0.5  (how much of the area gets finer secondary cracks that split the plates (0 = none, 1 = nearly everywhere); they come in patches and thin out to nothing at a patch's border)
    detail        Int 2 to 64, default 16  (cells per tile edge of the secondary cracks (whole number); larger = smaller pieces)
    branch_width  Float 0 to 1, default 0.5  (width of the secondary cracks relative to width)
    reach         Length 0 to 0.5, default 0.08  (lines: how far the secondary cracks reach out from the long fractures, fraction of the tile width (they fade out))
    seed          Seed 0 to 4294967295, default 0  (random stream of this node)
    rough         Float 0 to 1, default 0.5  (how broken the cracks are: crooked down to the pixel, opening and closing, each with its own width, the two walls different, lips crumbled out here and there (0 = clean even grooves along smooth lines, for glass, glaze or cut joints; 0.25 = crisp; 1 = crumbling asphalt))
  tileable: yes   same look at every size: yes
```

### hex

![hex](nodes/img/hex.png)

`x = hex()`

```
hex  (pattern, version 4)
  Hexagonal tiles, pointy top, every other row shifted half a hexagon, stretched to fill the tile. Same outputs as tiles (height, id, edge, uv in the hexagon's bounding box). Use for hex floor tiles, honeycomb, scales.
  signature: hex(count=(7, 8), gap=0.004, bevel=0.008, height_var=0, wear=0, seed=0)
  outputs:  height: Gray (default), id: Id, edge: Gray, uv: Vec2, parity: Gray
  params:
    count       IntVec2Param 1 to 64, default (7, 8)  (hexagons per row and rows per tile; an odd row count is rounded up to even so the offset rows wrap; rows close to 1.15 x count[0] keep the hexagons regular, e.g. (7, 8))
    gap         Length 0 to 0.05, default 0.004  (grout/mortar gap between tiles, fraction of the tile width (0.005 = thin line, 0.02 = wide mortar))
    bevel       Length 0 to 0.1, default 0.008  (width of the rounded edge from the gap up to the tile top, fraction of the tile width (0 = sharp, anti-aliased); capped at what fits)
    height_var  Float 0 to 1, default 0  (random per-tile height drop: each tile top is 1 - height_var x random (0 = all tops at 1))
    wear        Float 0 to 1, default 0  (how worn the pieces are: edges that run in and out down to the texel, bites and knocked corners, bevels blunt here and crisp there, faces that tilt and swell, no two alike (0 = exact, cut by a machine; 0.2 = old floor tiles, 0.5 = worn pavers, 1 = crumbling). Pieces only lose material: id, uv and the layout stay the same)
    seed        Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### interference

![interference](nodes/img/interference.png)

`x = interference()`

```
interference  (pattern, version 1)
  Interference of several seeded waves, 0.5 + 0.5 x mean of cosines, in [0, 1]. Radial sources give overlapping ripples; planar gives moire and caustic-like bands.
  signature: interference(mode="radial", sources=4, freq=12, seed=0)
  outputs:  out: Gray
  params:
    mode     Enum one of "radial", "planar", default "radial"  (radial: ring waves from random points (water drops); planar: straight waves in random directions (caustic-like moire))
    sources  Int 1 to 16, default 4  (number of wave sources; 3-6 look natural)
    freq     Float 1 to 64, default 12  (waves per tile width; planar rounds each wave to an integer vector)
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### layout

![layout](nodes/img/layout.png)

`x = layout()`

```
layout  (pattern, version 1)
  Parts at exact places, laid over each other: riveted girders, plates, door and window frames, panels, lattices, trims, a texture atlas that has to match an old one to the pixel. height: how they lie. mask: 1 where there is a part, 0 in the gaps (opacity=x.mask). id: one per part and per rivet (tile_random gives each its own shade). edge: 1 at a part's outline, 0 further in: bare, chipped edges. dots: the rivets and other rows. uv: along (x) and across (y) each part, for brush strokes and grain. color: the c=#rrggbb of each part (white where none is given): boards or bricks that each have the colour of the original. Everything is exact and new: wear comes from weather(x.height), peel_off, fine_detail.
  signature: layout(parts="box 0 0 128 24 h=0.35
box 0 0 128 2 h=0.7
box 0 22 128 24 h=0.7
bar 4 128 124 24 w=20 h=0.3
bar 4 128 124 24 w=3 o=-8 h=0.6
box 128 0 160 128 h=0.4
row 6 6 122 6 step=5.8 r=1.2
row 6 18 122 18 step=5.8 r=1.2
row 133 6 133 122 step=5.8 r=1.2
row 155 6 155 122 step=5.8 r=1.2
curve 214 0 200 60 196 128 w=8 h=0.4
cut disc 144 64 r=6", units=256, wrap="none", edge=0.25, rim=0.004)
  outputs:  height: Gray (default), mask: Gray, id: Id, edge: Gray, dots: Gray, uv: Vec2, color: Color
  params:
    parts  Parts, default "box 0 0 128 24 h=0.35
box 0 0 128 2 h=0.7
box 0 22 128 24 h=0.7
bar 4 128 124 24 w=20 h=0.3
bar 4 128 124 24 w=3 o=-8 h=0.6
box 128 0 160 128 h=0.4
row 6 6 122 6 step=5.8 r=1.2
row 6 18 122 18 step=5.8 r=1.2
row 133 6 133 122 step=5.8 r=1.2
row 155 6 155 122 step=5.8 r=1.2
curve 214 0 200 60 196 128 w=8 h=0.4
cut disc 144 64 r=6"  (text in triple quotes, one part per line, later ones lie on top. box x0 y0 x1 y1 | bar (or line) x0 y0 x1 y1 .. w= (through 2 or more points, corners mitred; o= moves it sideways: the legs of an angle profile) | curve x0 y0 .. w= w2= (smooth through the points; w2 = width at its end) | poly x0 y0 x1 y1 x2 y2 .. | disc x y r= | row x0 y0 x1 y1 r= step= or n= (rivets, bolts, slots' ends in a line; stands up=0.12 on what is there, p=dome). Options of all: h= height of its top (0..1 of the relief) or up= height above what is under it; p=flat, round (half a cylinder) or dome; c=#8a5b42 its colour (output color); e= width of its broken edge; copies= dx= dy= (slats, lattices). cut before a part cuts it out: cut box 8 30 120 100. # starts a comment)
    units  Float 1 to 16384, default 256  (the numbers in parts count this many to the tile width: 256 = the texels of a 256 px original, 1 = fractions of the tile, 200 = cm on a 2 m tile)
    wrap   Enum one of "none", "x", "y", "both", default "none"  (none: an atlas, what sticks out over the border is cut off; x: a strip that repeats sideways; both: a tile)
    edge   Float 0 to 64, default 0.25  (how wide the broken edge of a part is, in units, where the line has no e= (0 = sharp))
    rim    Length 0 to 0.1, default 0.004  (how far the output edge reaches in from the outline, fraction of the tile width)
  tileable: no   same look at every size: yes
```

### masonry

![masonry](nodes/img/masonry.png)

`x = masonry(count=(3, 6), gap=0.02)`

```
masonry  (pattern, version 8)
  An old wall, unit by unit: use it for any block or stone wall that is not brand new; brick walls are bricks. Every unit is laid a little off, stiff and with straight edges that are broken in single places, with its own chips, dips, pits and dark blisters; the mortar is a second, sandy surface that sags between the units, is smeared over a few of them and has come away from others in narrow, really deep gaps, so no two joints are alike. height: both together (relief of about 0.4 / courses fits; units, mortar: each surface alone). gap: mask of the mortar. film: dirt and lime on the faces, a rim round every unit and patches: a dull layer, mask film * 0.7. pits: holes, blisters and cracks: darken them. damage: broken places (fresh, paler or darker) and worn mortar. tone: 0..1 for the colour ramp (own shade of each unit, drift over the wall, blotches inside). id, uv as tiles: vary the hue as well with tile_random(m.id), and give each unit its own fine_detail(id=m.id). id=: any pieces that another node laid out (the cut stones of recess, hex, worley or tiles ids, a pick of them) instead of courses; they get the same joints, broken edges and faces, count then says how many such pieces would fill the tile, 0 is no piece. Join plans with mix_id: pieces in one plane belong in one masonry, or the joint between them is cut in half. back=: how far a piece lies behind the front, in units of height (0.2 = 1/5 of its range); the mortar slopes from one to the next. For new, regular work (tiled bathrooms) take tiles. Do not warp it: units stay straight, their edges have their chips already.
  signature: masonry(id=None, back=None, count=(6, 14), style="coursed", wear=0.45, mortar=0.55, uneven=0.4, gap=0.008, rounding=0.002, course_var=0, length_var=0.08, row_offset=0.5, height_var=0.3, align="center", seed=0)
  inputs:   id: Id (optional), back: Gray (optional)
  outputs:  height: Gray (default), id: Id, gap: Gray, damage: Gray, film: Gray, tone: Gray, uv: Vec2, units: Gray, mortar: Gray, pits: Gray
  params:
    count       IntVec2Param 1 to 64, default (6, 14)  (units per course (on average) and courses per tile; rubble: stones across and down)
    style       Enum one of "coursed", "rubble", default "coursed"  (coursed: bricks, blocks and ashlar in courses; rubble: rounded field stones of mixed sizes)
    wear        Float 0 to 1, default 0.45  (age: broken corners, torn edges, dents, lost skin, crumbling mortar. 0.1 = new, 0.4 = decades old, 0.7 = ruin, 1 = falling apart. Most game walls need 0.4-0.8)
    mortar      Float 0 to 1, default 0.55  (how full the joints are: 0.2 = raked out, deep shadows, 0.55 = normal, 0.7 = nearly flush and a few units smeared over, 0.95 = most of the wall under mortar)
    uneven      Float 0 to 1, default 0.4  (how crookedly the units were laid: each is a little too small, shifted, turned and tilted (0 = laser-cut, 0.4 = normal bricklaying, 1 = rough))
    gap         Length 0 to 0.05, default 0.008  (width of the joints, fraction of the tile width (10 mm on a 1.5 m tile = 0.007))
    rounding    Length 0 to 0.05, default 0.002  (rounded arris and corners, fraction of the tile width (0.001 = brick, 0.01 = worn stone))
    course_var  Float 0 to 0.8, default 0  (how much the course heights differ (0 = bricks, 0.3-0.5 = old stone walls))
    length_var  Float 0 to 0.9, default 0.08  (how much the unit lengths differ (0.05 = bricks, 0.5 = ashlar); rubble: how much the stone sizes differ (0.6 = big and small mixed))
    row_offset  Float -0.5 to 0.5, default 0.5  (coursed: shift of every other course in unit lengths)
    height_var  Float 0 to 1, default 0.3  (how far some units stand out or lie back)
    align       Enum one of "center", "edge", default "center"  (where the cell borders sit. center: half a cell in from the image edge (borders at x = (i + 0.5) / count[0] and y = (j + 0.5) / count[1]; id 1 has its top-left corner at x = 0.5 / count[0], y = -0.5 / count[1], so it straddles the top edge). edge: on the image edge (borders at x = i / count[0], y = j / count[1]; uv (0, 0) is the image's top-left corner, id 1 the top-left cell). row_offset r then shifts even rows (0, 2, ..., counted from the top) by -r/2 and odd rows by +r/2 cells. Both tile. One cell as a mask: t.cell(column, row))
    seed        Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### pile

![pile](nodes/img/pile.png)

`x = pile()`

```
pile  (pattern, version 1)
  Pile: carpet, plush, velvet, a towel, fleece, artificial turf, strand by strand. Every tuft is a bundle of strands that leans its own way, lies against its neighbours and hides what is under it. height: 1 = the tallest tips, 0 = the backing; relief = 1.5 tufts deep: 1.5 / count. id: one per tuft, 0 where the bare backing shows. tone: colour with mix(dark, light, p.tone), strand by strand, dark at the root. gap: 1 down between the tufts: darker, dust and crumbs lie there. Loose hairs and lint on top: scratches.
  signature: pile(count=24, kind="cut", lean=0.4, angle=250, stray=0.4, clump=0.5, splay=0.6, fibres=14, twist=0.3, uneven=0.5, seed=0)
  outputs:  height: Gray (default), id: Id, tone: Gray, gap: Gray
  params:
    count   Int 2 to 1024, default 24  (tufts per tile width: real ones are 1.5-3 mm apart in a carpet (160 on 25 cm), 1.5 mm in a towel, 5-8 mm in a rug or turf, 0.3 mm in velvet)
    kind    Enum one of "cut", "loop", default "cut"  (cut: every strand ends in a tip: plush carpet, velvet, fleece, artificial turf; loop: spun yarn that goes up and down again: towel, terry, loop-pile carpet)
    lean    Float 0 to 1, default 0.4  (how far the tufts lie over (cut): 0 = upright, only tips are seen; 0.4 = walked on; 1 = lying, combed)
    angle   Float 0 to 360, default 250  (the way they lie, degrees: 0 = right, 90 = up, 270 = down; the partings run along it)
    stray   Float 0 to 1, default 0.4  (each its own way: 0 = combed, 0.4 = used, 1 = every way (towel, trodden rug))
    clump   Float 0 to 1, default 0.5  (tufts lie against each other in clumps, with dark partings between them: 0 = even, 0.5 = used carpet, 1 = matted)
    splay   Float 0 to 1, default 0.6  (how far the bundle opened up: 0 = smooth straight strands (turf, new velvet), 0.6 = yarn that came apart, 1 = crimped wool, strands mix with the next tuft's)
    fibres  Int 2 to 64, default 14  (strands drawn per tuft, each with its own fine hairs: 6 = blades of turf, coarse yarn; 14 = plies of a loop; 64 = wool)
    twist   Float 0 to 1, default 0.3  (how far the strands wind round each other: 0 = straight (turf, fleece), 0.3 = plush, 0.6 = the yarn of a towel, 1 = hard-twisted (frieze, shag))
    uneven  Float 0 to 1, default 0.5  (tufts of different height, thickness and shade: 0 = new, by machine)
    seed    Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### planks

![planks](nodes/img/planks.png)

`x = planks()`

```
planks  (pattern, version 3)
  Floorboards or wall planks: horizontal rows of boards whose ends fall at random places in each row. Outputs as tiles (height, id per board, edge, uv along the board) plus gap: a crisp mask of the open trench between boards, 1 in it and 0 on the bevel and the face (edge also ramps over the bevel). For the wood itself feed both uv and id into wood_grain(uv=b.uv, id=b.id): every board then has its own grain, cut at its edges. Boards of different widths: width_var; no end joints: joints=False; joints in steps: stagger. count=(1, N) still gives every row one end joint. Where the rows sit: like tiles with the default align="center", the row borders are at y = (j + 0.5) / count[1], half a row in from the image edge (the first row straddles the top edge), so a second grid that lines up with the boards (nails, a mask per row) is tiles(count=(n, count[1])) with the default align; width_var moves each border by up to width_var / 2 of a row. Board ends fall near x = (k + 0.5) / count[0], each moved by up to length_var / 2 of a board length per row; id is 1 + row x count[0] + board. direction="y" stands the boards up (fences, vertical cladding): the same layout with x and y swapped.
  signature: planks(count=(2, 8), length_var=0.7, gap=0.004, bevel=0.006, height_var=0.25, seed=0, direction="x", width_var=0, stagger=0, joints=True, wear=0.5)
  outputs:  height: Gray (default), id: Id, edge: Gray, gap: Gray, uv: Vec2, parity: Gray
  params:
    count       IntVec2Param 1 to 64, default (2, 8)  (boards per row (on average) and rows per tile; (2, 8) gives boards about 4 times longer than wide)
    length_var  Float 0 to 0.9, default 0.7  (randomness of board ends: board lengths vary between 1 - length_var and 1 + length_var of the average (0 = aligned ends))
    gap         Length 0 to 0.05, default 0.004  (grout/mortar gap between tiles, fraction of the tile width (0.005 = thin line, 0.02 = wide mortar))
    bevel       Length 0 to 0.1, default 0.006  (width of the rounded edge from the gap up to the tile top, fraction of the tile width (0 = sharp, anti-aliased); capped at what fits)
    height_var  Float 0 to 1, default 0.25  (random per-tile height drop: each tile top is 1 - height_var x random (0 = all tops at 1))
    seed        Seed 0 to 4294967295, default 0  (random stream of this node)
    direction   Enum one of "x", "y", default "x"  (x: horizontal rows of boards (floors, cladding); y: vertical boards (fences, board-and-batten, doors), count=(columns across, boards per column), so count=(13, 1) is 13 full-height boards; uv.x then runs across a board and uv.y along it, id = 1 + board x count[0] + column)
    width_var   Float 0 to 0.8, default 0  (randomness of board widths: they vary between 1 - width_var and 1 + width_var of the average and still fill the tile (0 = all the same; 0.2-0.4 = old or reclaimed timber). Borders stay straight)
    stagger     Float 0 to 1, default 0  (how far the end joints step on from one row to the next, in board lengths: 0.5 = every other row half a board (use an even row count), 0.33 = joints climb in thirds; set length_var=0 for an exact step, or keep some for random ends on top)
    joints      Bool, default True  (False: boards run on without end joints (cladding, long fence boards): one board per row whatever count says along the boards, and uv along it is the position along the tile)
    wear        Float 0 to 1, default 0.5  (how far the boards are from new: sides that wander, long slivers gone from the edges, frayed ends, bevels blunt here and sharp there, faces cupped and twisted (0 = exact machined boards, laminate; 0.2 = a well-laid floor; 0.5 = old boards; 1 = barn wood). Boards only lose wood: id, uv and the layout stay the same)
  tileable: yes   same look at every size: yes
```

### plants

![plants](nodes/img/plants.png)

`x = plants(habit="creeper", count=7, size=0.2, leaf=0.03, fullness=0.6)`

```
plants  (pattern, version 2)
  Grass, weeds, ground cover and creepers, seen from above: each plant is grown leaf by leaf, no two alike, with real overlaps. Put them where they belong with density (in the gaps between stones: 1 - cavity(...); along a kerb; on soil), read at each root. height: how the leaves lie, pressed flat (a height map has no air under a blade, so at full height each would be a wall): at most three times leaf, in units of size, so lay it on with size / relief of the material. leaf, stem: masks of the two, soft at the edges. dry: 1 = dead, 0 = green, tips in between. id: one per leaf, blade or piece of stem (tile_random for its green); plant: one per plant (some dry, some fresh). uv.x: along the leaf, uv.y: across it, 0.5 = the midrib. tip: 0 at the root, 1 at the ends of the plant (reddish or dry at the root, pale young tips). Lay them over the ground as a layer with height = ground.blur + a little of plants.height, so they follow it.
  signature: plants(density=None, habit="grass", count=60, size=0.05, scale=(0.4, 1), leaf=0.004, fullness=0.5, upright=0.35, dead=0.3, leaves=1, lean=0, angle=270, seed=0)
  inputs:   density: Gray (optional)
  outputs:  height: Gray (default), leaf: Gray, stem: Gray, id: Id, plant: Id, uv: Vec2, tip: Gray, dry: Gray
  params:
    habit     Enum one of "grass", "creeper", "rosette", "litter", default "grass"  (grass: tufts of thin blades, bent over by wind and neighbours, some folded; creeper: stems creeping away from a root, branching, with pairs of small leaves (weeds between stones, ground cover); rosette: broad leaves in a circle (dandelion, plantain); litter: dead needles, stalks and bits of leaf strewn about)
    count     Int 1 to 20000, default 60  (plants per tile; with density bound fewer stay (count x its mean))
    size      Length 0.005 to 0.2, default 0.05  (how far the largest plants reach from their root, fraction of the tile width (10 cm on a 2 m tile = 0.05))
    scale     Vec2Param 0.05 to 1, default (0.4, 1)  (random size multiplier range (lo, hi) of the plants, applied to size)
    leaf      Length 0.0005 to 0.1, default 0.004  (grass: width of a blade; creeper: length of a leaf; rosette, litter: width of a leaf. Fraction of the tile width)
    fullness  Float 0 to 1, default 0.5  (how dense one plant is: few blades, stems and side stems, or many)
    upright   Float 0 to 1, default 0.35  (0 = pressed to the ground, 1 = standing up (seen from above: shorter and higher))
    dead      Float 0 to 1, default 0.3  (share of dead blades and leaves, lowest and at the outside (output dry: colour them like straw))
    leaves    Float 0 to 1, default 1  (share of the leaves that are still there; creeper with 0 = bare twigs and runners)
    lean      Float 0 to 1, default 0  (how far they all lie one way, see angle (0 = every tuft its own way, 0.5 = wind, 0.8 = hanging over a kerb or a bank, combed by water); not for rosette)
    angle     Float 0 to 360, default 270  (the way they lie with lean, degrees: 0 = right, 90 = up, 270 = down)
    seed      Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### points

![points](nodes/img/points.png)

`x = points()`

```
points  (pattern, version 2)
  Draws a mark at each position in a list: holes in a row, tie holes in formwork, rivets on a seam, one polished spot, where rust runs or water stains start. Same shapes, profiles and outputs as scatter, at chosen spots instead of random ones. height: the marks (0 between them; with the flat profile a mask); id: 1 + the index of the mark in the list (0 where none), so tile_random(p.id) or a mark's own value picks some of them; uv: position inside the mark, (0, 0) at its centre, about -1..1 over its size. A mark across the tile border wraps to the other side, so the result tiles. Runs from the marks: seep(p.height, angle=90) (fingers with crisp ends) or smear(p.height, angle=90) (a soft fade).
  signature: points(positions=[(0.5, 0.5)], shape="disc", size=0.02, scale=(1, 1), aspect=0.15, angle=0, angle_spread=0, value=(1, 1), profile="flat", softness=0.1, jitter=0, combine="max", seed=0, repeat=(1, 1), outline="auto", rough=0.5)
  outputs:  height: Gray (default), id: Id, uv: Vec2
  params:
    positions     Positions 0 to 1, default [(0.5, 0.5)]  (where the marks go: a list of (x, y) in tile fractions, (0, 0) the top-left corner, (1, 1) the bottom-right, +y down, e.g. [(0.25, 0.45), (0.75, 0.45)]; 1 to 256 positions, any order)
    shape         Enum one of "disc", "square", "line", "star", "leaf", "pebble", "chip", "footprint", "tuft", default "disc"  (the mark: disc, square, line (a bar, see aspect), star, leaf, pebble, chip, footprint, tuft, as in scatter)
    size          Length 0.001 to 0.2, default 0.02  (mark radius (half the bar length for line), fraction of the tile width)
    scale         Vec2Param 0 to 1, default (1, 1)  (random size multiplier range (lo, hi) per mark; (1, 1) = all exactly size)
    aspect        Float 0.02 to 1, default 0.15  (line, leaf and tuft: width over length)
    angle         Float -180 to 180, default 0  (rotation in degrees)
    angle_spread  Float 0 to 360, default 0  (random rotation range in degrees around angle (0 = all the same))
    value         Vec2Param 0 to 1, default (1, 1)  (random height range (lo, hi) per mark; (1, 1) = all 1)
    profile       Enum one of "flat", "dome", "cone", default "flat"  (cross-section: flat (a plateau: masks, holes), dome (rounded), cone (pointed); noise added before a threshold only breaks up a cone or dome outline (a flat mark is 1 inside, only its soft rim moves))
    softness      Float 0 to 1, default 0.1  (edge ramp as a fraction of the mark's inner radius (0 = one texel, anti-aliased))
    jitter        Length 0 to 0.1, default 0  (random shift of each mark, up to this far on each axis, fraction of the tile width (0 = exactly at the positions; hand-set holes are never perfectly in line))
    combine       Enum one of "max", "add", default "max"  (max: overlapping marks keep the highest; add: they pile up)
    seed          Seed 0 to 4294967295, default 0  (random stream of this node)
    repeat        IntVec2Param 1 to 64, default (1, 1)  ((nx, ny): draw the list in every cell of an nx x ny grid that starts at the image's top-left corner (as tiles(align="edge")); positions are then spots inside one cell, (0.5, 0.1) = centred, near the cell's top. Nails at fixed rows on every board: positions=[(0.5, 0.15), (0.5, 0.85)], repeat=(13, 1). (1, 1) = positions in the whole tile; at most 8192 marks in all)
    outline       Enum one of "auto", "clean", "natural", default "auto"  (as in scatter. natural: every mark bent, broken and grained in its own way; clean: the exact shape; auto: clean for disc, square and star (drilled holes, rivets), natural for the others)
    rough         Float 0 to 1, default 0.5  (natural marks: how far they depart from the clean shape (0 = clean, 0.5 = ordinary, 1 = ragged))
  tileable: yes   same look at every size: yes
```

### recess

![recess](nodes/img/recess.png)

`x = recess(positions=[(0.27, 0.5), (0.73, 0.5)], size=(0.26, 0.6), shape="arch", reveal=0.02, surround=0.06, sill=0.05, stones=0.1)`

```
recess  (pattern, version 5)
  Windows, arches, niches, doors, panels, cut into a wall with real depth, or, with add, parts that stand out: pillars, string courses, quoins, sills. Every copy has its own size, lean and crooked edges. depth: 0 on the wall's face, 1 at the back, sloping over reveal. mask: the opening. surround: the band around it. sill: the ledge below; with stones they are cut stones, going on round the corner into the opening: block is one id per stone, 0 elsewhere, and masonry(id=mix_id(wall ids, r.block, max(r.surround, r.sill, r.mask))) builds them together with the wall. uv: 0..1 inside, y down; id: one per copy, 0 outside. Give the depth its real size: with material(relief=0.01 / tile_size_in_metres, tile_size=...) one height unit is a centimetre. What lies at the back is another surface than the wall and gets a pattern of its own: wall m, a window 20 cm deep walled up with b is mix(m.height * 5, b.height * 5 - 20 * w.depth, w.mask), its ids mix_id(m.id, b.id, w.mask); a pillar 15 cm thick is + 15 * p.depth. The wall's own height minus the depth lets its joints run on through the opening (W293).
  signature: recess(positions=[(0.5, 0.5)], size=(0.2, 0.3), shape="rect", rise=1, repeat=(1, 1), uneven=0.3, reveal=0.004, surround=0, sill=0, stones=0, wear=0.4, raised=False, seed=0)
  outputs:  depth: Gray (default), mask: Gray, surround: Gray, sill: Gray, block: Id, id: Id, uv: Vec2
  params:
    positions  Positions 0 to 1, default [(0.5, 0.5)]  (the middles: a list of (x, y) in tile fractions, (0, 0) the top-left corner, +y down; with repeat, inside one cell)
    size       Vec2Param 0 to 1, default (0.2, 0.3)  (width and height, fractions of the tile; 1 = a band across the whole tile without ends)
    shape      Enum one of "rect", "arch", "round", default "rect"  (rect; arch: a rounded head, see rise; round: an ellipse)
    rise       Float 0 to 1, default 1  (arch: height of the arched head as a part of half the width (1 = semicircle, 0.25 = the flat arch over old windows))
    repeat     IntVec2Param 1 to 32, default (1, 1)  ((nx, ny): the list in every cell of an nx x ny grid)
    uneven     Float 0 to 1, default 0.3  (how much the copies differ and how crooked they are: size, place, lean, edges that are not straight (0 = machine-cut, 0.3 = built by hand, 0.7 = an old castle, 1 = a hole broken through a wall))
    reveal     Length 0 to 0.1, default 0.004  (how wide the slope from the face down to the back is (the side walls seen from the front), fraction of the tile width; about 3 texels at the export size is as steep as a displacement map can be)
    surround   Length 0 to 0.2, default 0  (width of the band around it (dressed stones, a frame), 0 = none)
    sill       Length 0 to 0.1, default 0  (height of a sill below it, a little wider than the opening, 0 = none)
    stones     Length 0 to 0.3, default 0  (surround and sill are cut stones about this long: wedges round an arch, long and short ones up the sides, a lintel (a 30 cm stone on a 3 m wall = 0.1); without a surround the part itself is a stack of stones (a pillar). 0 = one piece)
    wear       Float 0 to 1, default 0.4  (how broken the edges are: bites, chips, stretches rubbed round (0 = machine-cut, 0.4 = decades old, 1 = ruin))
    raised     Bool, default False  (it stands out of the wall (a pillar, a string course): the edges break off itself, not off the wall round it)
    seed       Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### rings

![rings](nodes/img/rings.png)

`x = rings()`

```
rings  (pattern, version 1)
  Concentric rings in [0, 1] around center, freq rings per tile width. True circles out to 0.3 of the tile from the centre; beyond that they round off into squares so the pattern wraps smoothly. Use for ripples, tree rings, target patterns, hammered dents.
  signature: rings(shape="sine", freq=8, center=(0.5, 0.5), phase=0, softness=0)
  outputs:  out: Gray
  params:
    shape     Enum one of "sine", "triangle", "saw", "square", default "sine"  (ring profile: sine (smooth), triangle, saw (sharp outer edge), square (hard bands))
    freq      Float 0.5 to 64, default 8  (rings per tile width near the centre (spacing 1/freq); any value tiles)
    center    Vec2Param 0 to 1, default (0.5, 0.5)  (centre in tile fractions, (0, 0) = top-left corner)
    phase     Float 0 to 1, default 0  (shift in cycles; increasing it moves the rings outwards)
    softness  Float 0 to 0.5, default 0  (edge width of saw and square in cycles (0 = one texel))
  tileable: yes   same look at every size: yes
```

### rocks

![rocks](nodes/img/rocks.png)

`x = rocks(size=0.12, smallest=0.01, large=0.5)`

```
rocks  (pattern, version 3)
  Rocky ground, scree, crushed stone, rubble, gravel, a river bed: broken solids with facets and edges, each tilted its own way, packed from large to small, the higher ones hiding what lies behind them. For stones laid in mortar take masonry(style="rubble"); for flat stamps scatter. height: with relief = size the proportions are true. id: one per stone (tile_random for its shade, fine_detail(id=) for its grain). face: one per broken face of a stone (tile_random(face): a stained old face beside a fresh break, paler or darker by a little). ground: 1 where the soil shows. large: 0 = the smallest, 1 = the largest stones (lichen, veins and dust belong on the large ones). uv: position on the stone, turned with it. density (Gray): share of stones that stay, read at each stone's middle: keep them off a path, pile them at a wall. Fill the gaps with a layer of soil, sand, snow or water by height (height_max).
  signature: rocks(density=None, size=0.06, smallest=0.004, large=0.1, amount=0.95, patchy=0.7, chunky=0.45, rough=0.5, rounding=0, seed=0)
  inputs:   density: Gray (optional)
  outputs:  height: Gray (default), id: Id, face: Id, ground: Gray, large: Gray, uv: Vec2
  params:
    size      Length 0.004 to 0.2, default 0.06  (radius of the largest stones, fraction of the tile width (12 cm on a 2 m tile = 0.06))
    smallest  Length 0.0015 to 0.1, default 0.004  (radius of the smallest stones: every size between the two is there. Near size = stones of one size; 0.002-0.004 = down to gravel)
    large     Float 0 to 1, default 0.1  (how many of the large ones: 0 = a few in much gravel, 0.1 = natural rocky ground, 0.5-1 = a pile of large stones, gravel only in the gaps)
    amount    Float 0 to 1, default 0.95  (how full the ground is: 0.95 = stone on stone, 0.3 = loose stones on soil)
    patchy    Float 0 to 1, default 0.7  (0 = strewn evenly; 1 = heaps, where stones lie on each other, and patches between them with nothing but fines)
    chunky    Float 0 to 1, default 0.45  (0 = flat slabs and shingle, 0.45 = broken rock, 1 = blocks that stand out)
    rough     Float 0 to 1, default 0.5  (relief of the broken faces: 0 = smooth, 0.5 = split stone, 1 = coarse)
    rounding  Float 0 to 1, default 0  (0 = sharp edges, freshly broken; 0.3 = worn; 0.8 = river pebbles)
    seed      Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### scatter

![scatter](nodes/img/scatter.png)

`x = scatter()`

```
scatter  (pattern, version 3)
  Scatters count copies of a shape over the tile at random positions, sizes, angles and heights, wrapped across the border. height: the stamps (0 between them); id: 1 + stamp index of the highest stamp, 0 where none; uv: position inside the highest stamp, rotated with it (x along the stamp, y across, 0 at its centre, about -1..1 over its size, following the bend of a natural leaf or line; (0, 0) where none), so detail drawn from uv (a leaf's midrib abs(uv.y), tread bars, stone facets) turns with each stamp. Use for pebbles, rivets, spots, debris, dents (1 - height). Stones, leaves, straw and tufts are drawn as found in nature, every one different; outline="clean" gives the exact shapes, outline="natural" also breaks up disc, square and star. Grass and straw: shape="tuft" (clumps of blades; angle_spread=360 for upright tufts, a narrow spread for tufts all blown one way), or shape="line" with aspect 0.03 and a narrow angle_spread for loose straw. Stamps under two texels wide (line, leaf, tuft: 2 x size x aspect) are drawn two texels wide and fainter, so a mask cut from them covers a different share at another render size; the readout notes it. Optional inputs, read at each stamp's centre: density (Gray 0..1) keeps a stamp with that probability (so stamps thin out instead of being cut in half): count stays the number tried, about count x the density's mean are kept, so a density that is 0.05 on average keeps 1 in 20 (count=30 gives 1 or 2 stamps): raise count by the same factor; value_from multiplies its value. stamp (Gray) draws that image instead of the built-in shape (shape, profile, softness and aspect are then ignored): the whole input tile becomes one stamp 2 x size wide, rotated, and outside it is 0, so draw the stamp fading to 0 at its border; keep scale lo at or above half of hi, smaller copies may shimmer. stamp_grid splits the image into g x g variants. A clean disc and, without density, even placement read as computer-made on worn surfaces. Guarantee: stamp k's position and its random size factor, angle and value draw depend only on the recipe seed, seed, count and evenness, so two scatters with those equal place the same stamps at the same spots with the same ids, whatever their shape, size, scale, value, profile, stamp or other settings (a vein stamp over a leaf stamp lines up); with the same density field they keep the same stamps.
  signature: scatter(stamp=None, density=None, value_from=None, count=200, evenness=0, shape="disc", size=0.03, scale=(0.6, 1), aspect=0.15, angle=0, angle_spread=360, value=(0.5, 1), profile="dome", softness=0.1, combine="max", stamp_grid=1, seed=0, outline="auto", rough=0.5)
  inputs:   stamp: Gray (optional), density: Gray (optional), value_from: Gray (optional)
  outputs:  height: Gray (default), id: Id, uv: Vec2
  params:
    count         Int 1 to 20000, default 200  (number of positions tried per tile; with density bound, the number kept is lower (count x the mean density))
    evenness      Float 0 to 1, default 0  (0 = independent random positions (natural clumps and gaps); 0.3-0.7 = evenly spread but irregular (pebbles, rivets on a rough grid); 1 = a regular grid)
    shape         Enum one of "disc", "square", "line", "star", "leaf", "pebble", "chip", "footprint", "tuft", default "disc"  (disc, square, line (a thin bar, ends tapered; see aspect), star (5 points), leaf (almond with a stem, tip along +x; see aspect), pebble (a worn round stone), chip (a broken stone or flake with flat faces and corners; as a mask: a chip out of paint), footprint (shoe sole, toe along +x), tuft (grass tuft seen from above: thin, bent blades from the centre, longer towards +x; see aspect). How true to life: see outline)
    size          Length 0.001 to 0.2, default 0.03  (stamp radius (half the bar length for line) at scale 1, fraction of the tile width)
    scale         Vec2Param 0 to 1, default (0.6, 1)  (random size multiplier range (lo, hi), applied to size)
    aspect        Float 0.02 to 1, default 0.15  (line, leaf and tuft: width over length (line: 0.05 = scratch-thin, 1 = round dot; leaf: 0.3-0.5; tuft: blade width at its base, 0.03-0.08))
    angle         Float -180 to 180, default 0  (base rotation in degrees)
    angle_spread  Float 0 to 360, default 360  (random rotation range in degrees around angle (0 = all aligned, 360 = any direction))
    value         Vec2Param 0 to 1, default (0.5, 1)  (random height range (lo, hi) of each stamp)
    profile       Enum one of "flat", "dome", "cone", default "dome"  (stamp cross-section: flat (plateau), dome (rounded, pebbles), cone (pointed, spikes or dents). A flat stamp is 1 all over its inside, so noise added before a threshold only moves its soft rim: for ragged outlines (chips, chunks) use cone or dome, whose values fall towards the rim)
    softness      Float 0 to 1, default 0.1  (edge ramp as a fraction of the stamp's inner radius (0 = one texel, anti-aliased))
    combine       Enum one of "max", "add", default "max"  (max: overlapping stamps keep the highest; add: they pile up (height can exceed 1))
    stamp_grid    Int 1 to 4, default 1  (stamp only: the stamp image holds g x g equal cells (variants) and each stamp takes one cell at random)
    seed          Seed 0 to 4294967295, default 0  (random stream of this node)
    outline       Enum one of "auto", "clean", "natural", default "auto"  (natural: no two stamps alike, each bent, broken and grained in its own way down to the pixel (stones get faces and worn edges, leaves veins and a curl, straw a bend). clean: the exact shape. auto: natural for leaf, pebble, chip, footprint, tuft and line, clean for disc, square and star, which are often made things (rivets, holes, printed dots). Set natural for disc when it stands for pits, spots, drops or crumbs, and clean for a machine-made line or pebble)
    rough         Float 0 to 1, default 0.5  (natural stamps: how far they depart from the clean shape (0.25 = smooth river pebbles, crisp fresh splinters; 0.5 = ordinary; 1 = crumbling lumps; 0 = clean))
  tileable: yes   same look at every size: yes
```

### scratches

![scratches](nodes/img/scratches.png)

`x = scratches()`

```
scratches  (pattern, version 3)
  Thin scratches in strokes of one or more hairlines, wrapped across the tile border, in [0, max depth]: 0 = untouched. Each hairline has a V-shaped (or, with profile="round", a soft rounded) cross-section that thins as it fades out; width_var, taper, curve and breakup vary width, give a stroke a start and an end, bend it and make it skip. bundle_size > 1 draws fans of near-parallel hairlines (one sweep of something gritty). Optional density (Gray 0..1): each stroke is kept with that probability, read at its centre. Use as a mask for wear in roughness and albedo, or subtract from height for grooves. Placement is uniform without density.
  signature: scratches(density=None, count=60, bundle_size=1, bundle_width=0.02, fan=4, length=(0.05, 0.25), width=0.003, width_var=0, angle=0, angle_spread=30, depth=(0.3, 1), taper=0, curve=0, breakup=0, profile="v", rough=0.5, seed=0)
  inputs:   density: Gray (optional)
  outputs:  out: Gray
  params:
    count         Int 1 to 5000, default 60  (number of strokes per tile (each stroke is bundle_size hairlines; count x bundle_size at most 40000))
    bundle_size   Int 1 to 64, default 1  (hairlines per stroke: 1 = single scratches; 10-40 = one sweep of something gritty (a fan of near-parallel hairlines))
    bundle_width  Length 0 to 0.2, default 0.02  (bundles only: hairlines are spread across the stroke within this width (fraction of the tile) and shifted along it by up to a quarter of their length)
    fan           Float 0 to 45, default 4  (bundles only: each hairline's angle differs from its stroke's by up to this many degrees)
    length        Vec2Param 0 to 0.5, default (0.05, 0.25)  (random stroke length range (lo, hi), fractions of the tile width; hairlines of a bundle vary by +-30 % around it)
    width         Length 0.0005 to 0.1, default 0.003  (widest hairline, fraction of the tile width (0.001 = hairline, 0.01 = gouge); thinner than a texel renders as a fainter line)
    width_var     Float 0 to 1, default 0  (per-hairline width spread: width x a random factor from 1 - width_var to 1)
    angle         Float -180 to 180, default 0  (main direction in degrees (0 = along x, 90 = along y))
    angle_spread  Float 0 to 360, default 30  (random stroke direction range around angle (0 = parallel, brushed; 360 = any direction))
    depth         Vec2Param 0 to 1, default (0.3, 1)  (random strength range (lo, hi) of each hairline)
    taper         Float 0 to 1, default 0  (0 = both ends fade; 1 = full strength at the start, fading to nothing at the end (a stroke with a direction))
    curve         Float 0 to 1, default 0  (each hairline bends sideways by up to curve x a quarter of its length, to a random side)
    breakup       Float 0 to 1, default 0  (the hairline skips: its strength is cut in random stretches about 0.02 of the tile long (1 = gaps go to nothing))
    profile       Enum one of "v", "round", default "v"  (cross-section: v (a sharp V groove, scratches and cuts) or round (a soft rounded crease with smooth shoulders, (1 - (d/w)^2)^2: folds and creases in leather and fabric, with width 0.01-0.05 and curve))
    rough         Float 0 to 1, default 0.5  (how far the hairlines are from ruled strokes: they wander and bow a little, dig deeper here and lighter there, lean to one side, have torn sides and, when wide, drag lines on the floor (round folds only bend and vary). 0 = exact strokes of one section (the look before version 3: brushed or engraved by a machine), 0.5 = grit and claws, 1 = a blunt chisel)
    seed          Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### scratches3d

![scratches3d](nodes/img/scratches3d.png)

`x = scratches3d(prop.position, prop.normal_ws, density=100, length=(0.1, 0.4), width=0.006, bundle_width=0.03)`

```
scratches3d  (pattern, version 1)
  Hairline scratches and scuff bundles on a mesh: position (prop.position, metres) and normal (prop.normal_ws) in, so the pattern is continuous across UV cuts and its density, length and width are in metres on the surface. out: scratch strength in [0, max depth] (0 = untouched; each hairline a V groove, max over hairlines); id: one random gray per stroke (0 off the scratches). Strokes run along direction projected onto the surface, turned by up to spread / 2 either way. On surfaces curved tighter than the scratch length, scratches fade where they leave the surface. Example (asset): s = scratches3d(prop.position, prop.normal_ws, density=300, seed=4), then surface(albedo=mix("#8a2a20", "#b8a58c", s), roughness=0.45 - 0.15 * s).
  signature: scratches3d(position, normal, density=300, length=(0.03, 0.15), width=0.0008, depth=(0.3, 1), direction=(0, 0, 1), spread=40, bundle_size=3, bundle_width=0.006, fan=3, breakup=0.5, taper=0, seed=0)
  inputs:   position: Vec3, normal: Vec3
  outputs:  out: Gray (default), id: Gray
  params:
    density       Float 0 to 20000, default 300  (strokes per square metre of surface (each stroke is bundle_size hairlines): 20-50 light handling marks, 300 a worn prop, 800-1000 a heavily scratched tool. density x cell area may give at most 32 strokes per cell (cell about 1.55 x (0.65 x longest length + bundle_width / 2 + width / 2)))
    length        Vec2Param 0.001 to 2, default (0.03, 0.15)  (random stroke length range (lo, hi) in metres; hairlines of a bundle are 0.7-1.0 x it)
    width         Float 5e-05 to 0.05, default 0.0008  (widest hairline in metres (0.0003-0.001 = hairline in paint, 0.002-0.005 = gouge); each hairline is 0.6-1.0 x it; thinner than a texel renders as a fainter line)
    depth         Vec2Param 0 to 1, default (0.3, 1)  (random strength range (lo, hi) of each hairline)
    direction     Vec3Param -1 to 1, default (0, 0, 1)  (main world direction (x, y, z), projected onto the surface; (0, 0, 1) = vertical runs on walls (+Z is up). Where the surface faces along it (tops, bottoms) and with (0, 0, 0) the directions are random)
    spread        Float 0 to 180, default 40  (random turn of each stroke around direction, total range in degrees (0 = parallel, brushed; 180 = any direction))
    bundle_size   Int 1 to 32, default 3  (hairlines per stroke: 1 = single scratches; 3-10 = a scuff, one sweep of something gritty (near-parallel hairlines))
    bundle_width  Float 0 to 0.1, default 0.006  (bundles only: hairlines spread across the stroke within this width in metres)
    fan           Float 0 to 45, default 3  (bundles only: each hairline's angle differs from its stroke's by up to this many degrees)
    breakup       Float 0 to 1, default 0.5  (the hairline skips: strength cut in random stretches of 1/8 of its length (1 = gaps go to nothing))
    taper         Float 0 to 1, default 0  (0 = both ends fade; 1 = full strength at the start, fading to nothing at the end)
    seed          Seed 0 to 4294967295, default 0  (pattern variant; give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

### sewn_seam

![sewn_seam](nodes/img/sewn_seam.png)

`x = sewn_seam()`

```
sewn_seam  (pattern, version 1)
  Cloth, canvas or leather sewn together: an overlap, a flat-felled band, a cord or two edges, with rows of twisted, slightly slanted stitches that draw the cloth in. height: 0.4 = the cloth beside the seam, an edge is 0.3 thick, a thread 0.25: add it as cloth + (s.height - 0.4) * 0.1. thread: mask of the stitches (own colour, a little gloss). band: mask of the overlap or the cord, which rubs pale first. line: edges, grooves and needle holes, where dirt settles. id: one per piece of cloth between two seams, for its own shade (needs count > 1).
  signature: sewn_seam(count=1, at=0.5, direction="across", kind="lap", width=0.03, rows=2, stitch=0.012, thread=0.004, pucker=0.4, rough=0.4, worn=0, seed=0)
  outputs:  height: Gray (default), thread: Gray, band: Gray, line: Gray, id: Id
  params:
    count      Int 1 to 32, default 1  (seams per tile, evenly apart)
    at         Float 0 to 1, default 0.5  (where the first one lies across the tile)
    direction  Enum one of "across", "down", default "across"  (across: the seams run from left to right, down: from top to bottom)
    kind       Enum one of "lap", "felled", "piping", "butt", default "lap"  (lap: one cloth laid over the next (tarpaulin, awning, boat cover); felled: a flat band with both edges tucked in (jeans, tent, sail); piping: a round cord between two cloths (sofa, car seat, bag); butt: edge to edge in a groove (leather, carpet, glove))
    width      Length 0.001 to 0.2, default 0.03  (width of the overlap, the band or the cord, fraction of the tile width (15 mm of a 1 m tile = 0.015))
    rows       Int 0 to 4, default 2  (rows of stitches: on the band, or beside the cord; 0 = sewn from the inside, no thread to see)
    stitch     Length 0.001 to 0.2, default 0.012  (from one stitch to the next, fraction of the tile width: 2.5-3 mm in clothes, 4-6 mm in tarpaulin and leather)
    thread     Length 0.0002 to 0.05, default 0.004  (thickness of the thread, fraction of the tile width: 0.4 mm in shirts, 0.7 mm in jeans, 1 mm in leather)
    pucker     Float 0 to 1, default 0.4  (how tight the thread is drawn: it sinks in and gathers the cloth into short waves across the seam. 0 = pressed flat, 0.4 = jeans, 1 = shrunk in the wash)
    rough      Float 0 to 1, default 0.4  (0 = a ruled seam with equal stitches, 0.4 = by machine, 1 = by hand: it wanders, stitches differ in length and lean)
    worn       Float 0 to 1, default 0  (stitches torn out, in patches; their holes stay)
    seed       Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### stone_faces

![stone_faces](nodes/img/stone_faces.png)

`x = stone_faces(id=masonry(style="rubble", count=(3, 4)).id, size=0.13, joint=0.03)`

```
stone_faces  (pattern, version 1)
  Turns flat pieces into broken stones that jut out: field stones, ashlar, slate, granite setts. Give it the id of any layout: masonry(style="rubble").id, layout pieces drawn where the stones of a photo sit, hex, recess. Every piece gets a face of its own: broken planes at three sizes that meet in steps, a tilt, an outline that broke off along those planes; some stones split along beds, others blocky, some pitted. Follow it with fill_joints(s.height, id=s.id, size=the same) for the mortar. height: 0 = plane of the joints, relief = size is true to scale. id: 0 outside of the broken outline; piece: the same without the 0 (tile_random, palette(id=): each stone its own colour). tone: colour * (0.5 + s.tone), light and dark of planes, beds and grain. holes: cracks, pits, open beds (dirt). edge: 1 on the outline. bedding: 0..1, how layered here, instead of the share. out: 0..1, how far each stone stands out, instead of the random (0.5 = middling). For one large rock face take broken_plates, for loose stones rocks. For fired bricks take bricks.
  signature: stone_faces(id, bedding=None, out=None, size=0.085, proud=0.5, uneven=0.5, broken=0.6, rough=0.5, layered=0.3, pitted=0.3, ragged=1, worn=0, cracks=0.3, joint=0, seed=0)
  inputs:   id: Id, bedding: Gray (optional), out: Gray (optional)
  outputs:  height: Gray (default), id: Id, tone: Gray, holes: Gray, edge: Gray, piece: Id
  params:
    size     Length 0.01 to 0.4, default 0.085  (size of the largest broken planes, fraction of the tile width: about half the height of a stone. Everything else follows from it; relief = size is true to scale)
    proud    Float 0 to 1, default 0.5  (how far the stones stand out of the joints: 0 = flush, 0.5 = field stones, 1 = far out)
    uneven   Float 0 to 1, default 0.5  (how much one stands out more than another and leans)
    broken   Float 0 to 1, default 0.6  (depth of the large broken planes: 0 = sawn flat, 0.6 = split by hand, 1 = blasted rock)
    rough    Float 0 to 1, default 0.5  (how rough it is from close up: 0 = smooth, 0.5 = sandstone, granite, 1 = lava)
    layered  Float 0 to 1, default 0.3  (share of the stones that are split along beds (slate, gneiss); the others are blocky)
    pitted   Float 0 to 1, default 0.3  (share of the stones with pitted, eaten faces)
    ragged   Float 0 to 2, default 1  (how torn the outline is: 0 = as it was drawn, 1 = broken stone, 2 = very)
    worn     Float 0 to 1, default 0  (0 = sharp edges, 0.4 = weathered, 1 = rounded by water)
    cracks   Float 0 to 1, default 0.3  (hairline cracks in the faces)
    joint    Length 0 to 0.1, default 0  (width taken off between pieces that touch (masonry, tiles: ids without gaps), fraction of the tile width)
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### tiles

![tiles](nodes/img/tiles.png)

`x = tiles()`

```
tiles  (pattern, version 4)
  Grid of rectangular tiles. height: 0 in the gap, rounded bevel up to the tile top (1, or lower with height_var). id: 1 + row x count[0] + column, the same over a whole tile (gap texels carry their tile's id). edge: 1 in the gap fading to 0 across the bevel. uv: position inside the tile, (0, 0) top-left to (1, 1). parity: 0 or 1, alternating like a chessboard ((column + row) mod 2; use even counts so it also alternates across the tile border): alternate colours, orientations or finishes per tile. Where cells sit: by default (align="center") the borders are half a cell in from the image edge, at x = (i + 0.5) / count[0] and y = (j + 0.5) / count[1]; so with count=(2, 1) uv (0, 0) is at image (0.25, 0.5) and uv.y runs 0 to 1 from the middle of the image down, across the bottom edge, back to the middle. align="edge" puts the borders on the image edge (uv (0, 0) = the image's top-left corner): tiles(count=(1, 1), gap=0, bevel=0, align="edge").uv.y is a plain ramp, 0 at the top to 1 at the bottom (with a jump at the edge where the tile repeats). With the default alignment count=(1, N) still draws one end joint per row (the tile meets its own wrapped copy mid-tile). For rows without end joints: t = tiles(count=(1, N)); max(t.height, t.height.offset(shift=(0.5, 0))) and min(t.edge, t.edge.offset(shift=(0.5, 0))) (t.id is already one id per row). Rough work (setts, rubble, old pavers): row_jitter shifts each row by its own random amount, size_var shrinks and moves each face inside its cell (uneven joints), corner rounds the face corners, wear breaks the ruled edges; all 0 by default. column_offset staggers columns instead of rows (the same layout with x and y swapped: id still 1 + row x count[0] + column, uv still (across, down)).
  signature: tiles(count=(4, 4), row_offset=0, column_offset=0, gap=0.005, bevel=0.01, height_var=0, align="center", seed=0, row_jitter=0, size_var=0, corner=0, wear=0)
  outputs:  height: Gray (default), id: Id, edge: Gray, uv: Vec2, parity: Gray
  params:
    count          IntVec2Param 1 to 64, default (4, 4)  (tiles across and down the tile (integers, so it wraps))
    row_offset     Float -0.5 to 0.5, default 0  (shift of every other row in tile widths (0.5 = half-bond); use an even row count for a clean stagger)
    column_offset  Float -0.5 to 0.5, default 0  (shift of every other column down, in tile heights (0.5 = joints halfway between the neighbours': standing-seam sheets, vertical boards, stacked pans); use an even column count. Not together with row_offset. row_jitter then shifts columns)
    gap            Length 0 to 0.05, default 0.005  (grout/mortar gap between tiles, fraction of the tile width (0.005 = thin line, 0.02 = wide mortar))
    bevel          Length 0 to 0.1, default 0.01  (width of the rounded edge from the gap up to the tile top, fraction of the tile width (0 = sharp, anti-aliased); capped at what fits)
    height_var     Float 0 to 1, default 0  (random per-tile height drop: each tile top is 1 - height_var x random (0 = all tops at 1))
    align          Enum one of "center", "edge", default "center"  (where the cell borders sit. center: half a cell in from the image edge (borders at x = (i + 0.5) / count[0] and y = (j + 0.5) / count[1]; id 1 has its top-left corner at x = 0.5 / count[0], y = -0.5 / count[1], so it straddles the top edge). edge: on the image edge (borders at x = i / count[0], y = j / count[1]; uv (0, 0) is the image's top-left corner, id 1 the top-left cell). row_offset r then shifts even rows (0, 2, ..., counted from the top) by -r/2 and odd rows by +r/2 cells. Both tile. One cell as a mask: t.cell(column, row))
    seed           Seed 0 to 4294967295, default 0  (random stream of this node)
    row_jitter     Float 0 to 1, default 0  (random extra shift of each row, up to +-row_jitter/2 cells on top of row_offset (0 = straight courses; 0.3-0.6 = setts or rubble laid in rough rows). Separate from align, which only moves where the grid starts)
    size_var       Float 0 to 0.5, default 0  (random size per tile: each side moves in by its own random share of size_var x half a cell, so faces get smaller and sit off-centre and the joints vary in width (0 = all faces fill their cell; 0.2-0.4 = hand-cut stones). id and uv still cover the whole cell)
    corner         Length 0 to 0.1, default 0  (radius of rounded tile-face corners, fraction of the tile width (0 = square; about a quarter of the cell = worn setts); capped at what fits)
    wear           Float 0 to 1, default 0  (how worn the pieces are: edges that run in and out down to the texel, bites and knocked corners, bevels blunt here and crisp there, faces that tilt and swell, no two alike (0 = exact, cut by a machine; 0.2 = old wall tiles, 0.5 = worn pavers and flagstones, 1 = crumbling). Pieces only lose material: id, uv and the layout stay the same)
  tileable: yes   same look at every size: yes
```

### tufted

![tufted](nodes/img/tufted.png)

`x = tufted()`

```
tufted  (pattern, version 2)
  Buttoned upholstery: a sofa, a headboard, a car seat, a padded door, a mattress. Buttons pull dents into the padding, the spare cloth is tucked in along lines from button to button (or a cord is sewn in), and short creases run out from the buttons. height: 1 = the top of the padding, 0 = beside the deepest button; relief is the real depth: 0.1 for a deep sofa, 0.04 for a car seat. button, cord: masks. line: the gap around the buttons, the tucks, the sides of the cord, where dust and crumbs lie. rub: where the cloth is stretched and rubbed, around the buttons and on the folds, broken up: paler, shinier or worn there. pull: draws the cloth's own pattern along: warp(cloth, by=t.pull, amount=0.2).
  signature: tufted(count=(3, 4), pattern="diamond", button=0.065, sunk=0.5, plump=0.6, pleat=0.6, cord=0, wrinkle=0.5, uneven=0.5, seed=0)
  outputs:  height: Gray (default), button: Gray, cord: Gray, line: Gray, rub: Gray, pull: Vec2
  params:
    count    IntVec2Param 1 to 32, default (3, 4)  (buttons per tile across and down (diamond: an even number of rows, 3 becomes 4))
    pattern  Enum one of "diamond", "square", default "diamond"  (diamond: every second row half a step aside (chesterfield, headboard); square: straight rows (car seat, mattress, bench))
    button   Length 0 to 0.3, default 0.065  (diameter of the buttons, fraction of the tile width; 0 = none, only the thread pulls (mattress, quilt); never more than fits between them)
    sunk     Float 0 to 1, default 0.5  (0 = the buttons stand out of their dent (car seat), 1 = they sit deep in it (soft sofa))
    plump    Float 0 to 1, default 0.6  (0 = thin hard padding, a small dent at each button; 0.6 = sofa; 1 = pillows between the buttons)
    pleat    Float 0 to 1, default 0.6  (how deep the spare cloth is tucked in between the buttons; 0 = no folds)
    cord     Length 0 to 0.1, default 0  (a cord (piping) sewn in between the buttons instead of the tucks: its thickness, fraction of the tile width (0.015); 0 = none. One panel lies higher beside it, the other lower; it runs in thinner under the buttons)
    wrinkle  Float 0 to 1, default 0.5  (short creases that run from the buttons: 0 = stretched tight, 0.5 = sofa, 1 = loose, old)
    uneven   Float 0 to 1, default 0.5  (0 = by machine, 1 = by hand and sat on for years: buttons off their place and deeper or less deep, bent folds, lumpy padding)
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### waves

![waves](nodes/img/waves.png)

`x = waves()`

```
waves  (pattern, version 1)
  Periodic waves in [0, 1] along an integer wave vector freq=(kx, ky) cycles per tile; or give angle + cycles and it snaps to the nearest direction that tiles. Use for stripes, ripples, corrugation, wood-grain bands. Where the features sit, with t = kx * x + ky * y + phase in cycles (x, y in tile fractions, y down): sine and triangle peak (1) at t = 1/8 and bottom out (0) at t = 5/8; saw rises from 0 at t = 7/8 to 1 just before the next 7/8; square is 1 for t from 7/8 to 3/8 (wrapping) and 0 for 3/8 to 7/8. So two waves with freq k and 2k line up only if their phases are chosen for it: to put peaks at x = 0, use phase = 0.125 for both.
  signature: waves(shape="sine", freq=(8, 0), phase=0, angle=0, cycles=0, softness=0)
  outputs:  out: Gray
  params:
    shape     Enum one of "sine", "triangle", "saw", "square", default "sine"  (sine (smooth), triangle (straight ramps), saw (ramp then drop), square (hard 50% stripes))
    freq      IntVec2Param -64 to 64, default (8, 0)  (integer wave vector (kx, ky): kx cycles across the tile, ky down it; (8, 0) = 8 vertical stripes, (0, 8) = 8 horizontal, (4, 4) = diagonal; integers, so it tiles)
    phase     Float 0 to 1, default 0  (shift in cycles (0.5 = half a wave); positive phase moves the waves back along freq (left for (k, 0), up for (0, k)); at 0 no edge sits on the tile border; phase=0.125 puts a sine or triangle peak on the tile border)
    angle     Float -180 to 180, default 0  (direction in degrees, used only when cycles > 0: 0 = waves travel along x (vertical stripes), 90 = along y (horizontal stripes))
    cycles    Int 0 to 64, default 0  (0 = use freq; above 0: this many cycles per tile along angle, snapped to the nearest integer wave vector (warning W260 says where))
    softness  Float 0 to 0.5, default 0  (edge width of saw and square in cycles (0 = one texel, anti-aliased; 0.1 = soft stripes))
  tileable: yes   same look at every size: yes
```

### weave

![weave](nodes/img/weave.png)

`x = weave()`

```
weave  (pattern, version 4)
  Woven cloth, thread by thread, each a bundle of loose fibres: canvas, sacking, denim, tweed, satin, wire mesh (rough=0). height: round threads, 1 where a thread is on top at a crossing, 0 in the holes. id: one per thread (tile_random for its shade): 1 + row for threads running across, then those running down, 0 in holes. across: 1 where a thread running across the tile is on top (the share of it where threads are finer than a texel), to give the two directions their own colour (denim: mix(blue, white, w.across)). tone: light and dark of the single fibres and threads, about 0.4 on average: mix(dark, light, w.tone) is the colour of the yarn. hairs: 1 on loose fibres and stray hairs, also over the holes: the mask of a layer for them. fray: 0 where the yarn is tight and sleek, 1 where it is worn loose, for the roughness (0.6 + 0.3*w.fray).
  signature: weave(count=8, rows=0, pattern="plain", over=2, width=0.8, across_width=0, rough=0.5, twist=0.5, plies=1, fibres=16, hairs=0.2, shrunk=0, seed=0)
  outputs:  height: Gray (default), id: Id, across: Gray, tone: Gray, hairs: Gray, fray: Gray
  params:
    count         Int 2 to 4096, default 8  (threads per tile that run down (rounded up to whole repeats of the pattern). Real cloth is fine: 5 threads per cm in sacking, 10-15 in canvas, 20-25 in denim, 40 in a shirt)
    rows          Int 0 to 4096, default 0  (threads per tile that run across; 0 = as many as count. Denim has 3 across for 4 down)
    pattern       Enum one of "plain", "twill", "herringbone", "basket", "satin", default "plain"  (plain: one over, one under (canvas, sacking, wire mesh); twill: each row one thread further, so diagonal lines (denim, khaki, suits); herringbone: twill that turns back every few threads; basket: groups of threads as one; satin: long floats, smooth and shiny)
    over          Int 2 to 7, default 2  (twill, herringbone: threads a down thread passes over before it dips under one (2 or 3 = denim); basket: threads per group)
    width         Float 0.1 to 2, default 0.8  (thread width as a fraction of the thread spacing (1 = no holes, 0.5 = open mesh, 1.3 = crammed together, covering the threads that cross them))
    across_width  Float 0 to 1.6, default 0  (the same for the threads that run across; 0 = like width. Denim: width 1.8, across 0.75)
    rough         Float 0 to 1, default 0.5  (how hand-made the cloth is: threads that wander, thicken and thin, no two alike, each a bundle of loose fibres with fuzz along its sides. 0 = smooth equal cylinders on an exact grid (wire mesh), 0.5 = canvas, burlap, 1 = homespun, worn sacking)
    twist         Float 0 to 1, default 0.5  (how hard the fibres are twisted: 0 = they lie along the thread (roving, silk), 0.5 = spun yarn, 1 = cord)
    plies         Int 1 to 4, default 1  (yarns twisted together to one thread: 1 = a single yarn (denim, sacking, shirts), 2-3 = twine, tweed, knitting wool)
    fibres        Int 4 to 64, default 16  (fibres seen side by side across a thread: 8 = coarse (jute, straw), 16 = wool, linen, 40 = cotton)
    hairs         Float 0 to 1, default 0.2  (stray fibres: the fuzz along the sides of the threads and hairs that curl over the cloth (output hairs): 0 = none, 0.2 = cotton, 1 = jute, wool)
    shrunk        Float 0 to 1, default 0  (cloth that was washed and drew together: every float of the threads running down bows up in its middle, dives at its ends and leans along the diagonal, and the threads running across sink between them. 0 = flat off the loom, 0.8 = jeans)
    seed          Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### weld_seam

![weld_seam](nodes/img/weld_seam.png)

`x = weld_seam(start=(0.15, 0.3), end=(0.85, 0.7), width=0.1, ripple_spacing=0.04)`

```
weld_seam  (pattern, version 2)
  A weld: a raised bead of overlapping ripples (each frozen puddle over the edge of the last), a groove burnt into the plate along both edges, and a thin ragged halo of heat tint or rust beside it. One seam from start to end, or panels=(nx, ny) for every border of tiles(count=(nx, ny)). No two ripples are alike (rough). height: the plate is flat at 0.25, the bead rises to 1, the grooves go below 0.25; add it to a plate as plate + (w.height - 0.25) * 0.4. bead: mask of the weld metal (bare, metallic), drops of spatter included. toe: mask of the grooves, for dark dirt. halo: mask beside the bead only, 0 on it: use it for the rust or soot layer instead of a blurred seam, which gives a wide smear. A weld is straight: do not warp it.
  signature: weld_seam(start=(0, 0.5), end=(1, 0.5), panels=(0, 0), align="center", width=0.03, width_var=0.25, ripple_spacing=0.007, ripple_depth=0.5, wander=0.0015, undercut=0.6, halo_width=0.02, rough=0.5, spatter=0.25, seed=0)
  outputs:  height: Gray (default), bead: Gray, toe: Gray, halo: Gray
  params:
    start           Vec2Param -1 to 2, default (0, 0.5)  (where the seam starts, tile coordinates (x right, y down))
    end             Vec2Param -1 to 2, default (1, 0.5)  (where it ends. A whole tile away from start ((0, 0.5) to (1, 0.5), or (0.3, 0) to (0.3, 1)) it runs on without ends and tiles; any other seam has a round start and an end crater. The same point twice: a tack weld)
    panels          IntVec2Param 0 to 32, default (0, 0)  ((nx, ny): weld every border of tiles(count=(nx, ny)) instead: nx seams down and ny across, start and end unused. (2, 0) = two seams down the tile only; (0, 0) = the single seam)
    align           Enum one of "center", "edge", default "center"  (where the panel borders sit, as in tiles(align=...): center (half a panel in from the image edge) or edge (on it))
    width           Length 0.004 to 0.1, default 0.03  (width of the bead, fraction of the tile width (8 mm on a 1 m tile = 0.008))
    width_var       Float 0 to 1, default 0.25  (how uneven the bead's width is (0 = machine weld, 0.3 = by hand, 0.7 = a rough repair))
    ripple_spacing  Length 0.001 to 0.05, default 0.007  (distance between ripples, fraction of the tile width; about a fifth to a third of the width. Under 4 texels they fade out)
    ripple_depth    Float 0 to 1, default 0.5  (how deep the creases between ripples are (0.2 = smooth MIG, 0.5 = TIG, 0.8 = coarse stick weld))
    wander          Length 0 to 0.02, default 0.0015  (how far the bead drifts off the straight line, fraction of the tile width (slow drift; keep it under a fifth of the width))
    undercut        Float 0 to 1, default 0.6  (depth of the groove burnt into the plate along both edges of the bead)
    halo_width      Length 0 to 0.1, default 0.02  (how far heat tint, soot or rust reaches beside the bead, fraction of the tile width; half to one bead width looks right (0 = none))
    rough           Float 0 to 1, default 0.5  (how much of a hand is in it: uneven ripples that lean and vary in depth, ragged toes, lumps, a scale on the metal, craters and lumps where the welder stopped and went on (0 = an exactly regular bead, 0.2 = robot or TIG, 0.5 = by hand, 1 = a rough repair))
    spatter         Float 0 to 1, default 0.25  (drops of metal stuck to the plate within about two widths of the bead; they are part of height and bead (0 = none, as for TIG; 0.25 = MIG; 0.7 = dirty stick weld))
    seed            Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

## shape

### gradient

![gradient](nodes/img/gradient.png)

`x = gradient()`

```
gradient  (shape, version 1)
  Tileable gradients in [0, 1]. linear: a triangle ramp along freq=(kx, ky), 0.5 at the tile border, 1 a quarter cycle in, 0 at three quarters (a plain 0-to-1 ramp cannot tile); with t = kx * x + ky * y + phase (y down), the value is 1 at t = 1/4 and 0 at t = 3/4. radial: linear falloff from center to radius, circular out to 0.3 of the tile, rounded-square beyond, so it wraps smoothly.
  signature: gradient(mode="linear", freq=(1, 0), phase=0, center=(0.5, 0.5), radius=0.3)
  outputs:  out: Gray
  params:
    mode    Enum one of "linear", "radial", default "linear"  (linear: tileable ramp up and back down; radial: 1 at center falling to 0 at radius)
    freq    IntVec2Param -16 to 16, default (1, 0)  (linear only: ramps (kx, ky) across and down the tile; (1, 0) = one rise and fall left to right)
    phase   Float 0 to 1, default 0  (linear only: shift in cycles; positive phase moves the ramp back along freq (left for (k, 0), up for (0, k)); phase=0.25 puts the peak (1) on the tile border)
    center  Vec2Param 0 to 1, default (0.5, 0.5)  (radial only: centre in tile fractions)
    radius  Length 0.01 to 0.55, default 0.3  (radial only: where the falloff reaches 0, fraction of the tile width)
  tileable: yes   same look at every size: yes
```

### shape

![shape](nodes/img/shape.png)

`x = shape()`

```
shape  (shape, version 1)
  One signed-distance shape, wrapped across the tile border. mask: 1 inside, 0 outside, anti-aliased edge (softness widens it). sdf: signed distance to the outline in tile fractions, negative inside (ellipse: approximate, exact on its axes). Use for stamps, decals, bevel profiles (shape.sdf). A motif in every cell of a grid: draw it once and shrink it with repeat(count=n); centre (0, 0) puts it on the cell corners (a second lozenge turned 90 degrees there gives diamond tread plate).
  signature: shape(shape="disc", size=(0.5, 0.5), sides=6, star_depth=0.5, roundness=0.25, rotation=0, center=(0.5, 0.5), softness=0)
  outputs:  mask: Gray (default), sdf: Gray
  params:
    shape       Enum one of "disc", "rectangle", "rounded_rect", "polygon", "star", "ellipse", "lozenge", default "disc"  (disc, rectangle, rounded_rect, polygon (regular, sides; odd counts have a corner pointing up), star (sides points), ellipse (size = full length and width), lozenge (a rhombus: size = its two diagonals, corners rounded by roundness; tread-plate bars, diamonds))
    size        Vec2Param 0 to 1, default (0.5, 0.5)  (full width and height as fractions of the tile; disc, polygon and star use size[0] as the diameter of their outer circle; ellipse and lozenge use both)
    sides       Int 3 to 12, default 6  (polygon sides or star points)
    star_depth  Float 0 to 1, default 0.5  (star only: 0 = plain polygon, 0.5 = classic star, 1 = thin spikes)
    roundness   Float 0 to 1, default 0.25  (rounded_rect: corner radius as a fraction of the half of the shorter side (1 = stadium/disc ends); lozenge: how round its corners are (0 = sharp, 1 = round tips))
    rotation    Float -180 to 180, default 0  (rotation in degrees, clockwise)
    center      Vec2Param 0 to 1, default (0.5, 0.5)  (centre in tile fractions, (0, 0) = top-left corner)
    softness    Length 0 to 0.1, default 0  (width of the mask's edge ramp, fraction of the tile width (0 = one texel, anti-aliased))
  tileable: yes   same look at every size: yes
```

## tone

### auto_levels

![auto_levels](nodes/img/auto_levels.png)

`x = auto_levels(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
auto_levels  (tone, version 1)
  Stretches x to the full 0..1 range: the value below which a `low` fraction of the image lies becomes 0, the one below which a `high` fraction lies becomes 1 (clamped). Colour channels share one histogram, so hues keep their balance. Gray or Color; the output has the type of x.
  signature: auto_levels(x, low=0.01, high=0.99)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    low   Float 0 to 0.5, default 0.01  (fraction of the values that end at 0 (0.01 = darkest 1 %))
    high  Float 0.5 to 1, default 0.99  (fraction of the values at or below 1 (0.99 = brightest 1 % clip))
  tileable: yes   same look at every size: yes
```

### curve

![curve](nodes/img/curve.png)

`x = curve(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
curve  (tone, version 1)
  Tone curve per channel: a smooth curve through the control points that never overshoots them (monotone cubic); flat beyond the first and last point. Gray or Color; the output has the type of x.
  signature: curve(x, points=[(0, 0), (0.25, 0.18), (0.75, 0.82), (1, 1)])
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    points  Points 0 to 1, default [(0, 0), (0.25, 0.18), (0.75, 0.82), (1, 1)]  (control points (x, y) in 0..1, x increasing; 2 to 16 points)
  tileable: yes   same look at every size: yes
```

### histogram_scan

![histogram_scan](nodes/img/histogram_scan.png)

`x = histogram_scan(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
histogram_scan  (tone, version 1)
  Turns x into a mask that covers about `position` of the image: the brightest part becomes white. contrast sets the edge, from a soft ramp (0) to a hard cut (1).
  signature: histogram_scan(x, position=0.5, contrast=0.8)
  inputs:   x: Gray
  outputs:  out: Gray
  params:
    position  Float 0 to 1, default 0.5  (fraction of the image that ends up white (0.3 = 30 %))
    contrast  Float 0 to 1, default 0.8  (1 = hard edge; lower values give a softer ramp)
  tileable: yes   same look at every size: yes
```

### invert

![invert](nodes/img/invert.png)

`x = invert(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
invert  (tone, version 1)
  1 - x for each channel: dark becomes light. Gray or Color; the output has the type of x.
  signature: invert(x)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  tileable: yes   same look at every size: yes
```

### levels

![levels](nodes/img/levels.png)

`x = levels(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
levels  (tone, version 1)
  Remaps x: values from in_lo to in_hi stretch to out_lo..out_hi (clamped), with a gamma curve. in_lo and in_hi can be any number (metres in an asset: prop.position.z.levels(-0.05, 0.1)); out_lo and out_hi stay 0..1. Gray or Color (each channel the same way); the output has the type of x.
  signature: levels(x, in_lo=0, in_hi=1, gamma=1, out_lo=0, out_hi=1)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    in_lo   Float -1000 to 1000, default 0  (input value that maps to out_lo (any number: metres in an asset))
    in_hi   Float -1000 to 1000, default 1  (input value that maps to out_hi)
    gamma   Float 0.1 to 10, default 1  (midtone curve; above 1 brightens)
    out_lo  Float 0 to 1, default 0  (output for inputs at or below in_lo)
    out_hi  Float 0 to 1, default 1  (output for inputs at or above in_hi)
  tileable: yes   same look at every size: yes
```

### posterize

![posterize](nodes/img/posterize.png)

`x = posterize(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
posterize  (tone, version 1)
  Cuts each channel into `steps` flat bands (0, 1/(steps-1), ..., 1). Gray or Color; the output has the type of x. It floors, it does not round: the input 0..1 is cut into steps equal bands, each 1/steps wide, and band k (x from k/steps up to (k+1)/steps) becomes k/(steps-1); x = 1 stays in the top band, values outside 0..1 go to the end bands. So the output levels are 1/(steps-1) apart but the input bands are 1/steps wide, and x - posterize(x) is not a saw-tooth around 0. A saw-tooth 0..1 inside each band (to shade every terrace): x * steps - posterize(x) * (steps - 1).
  signature: posterize(x, steps=4)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    steps  Int 2 to 256, default 4  (number of output levels, from 0 to 1 inclusive)
  tileable: yes   same look at every size: yes
```

### remap

![remap](nodes/img/remap.png)

`x = remap(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
remap  (tone, version 1)
  Straight-line map of each channel from from_lo..from_hi to to_lo..to_hi; not clamped unless clamp=True (heights and other unbounded values). An input range narrower than 1e-6 counts as 1e-6. Gray or Color; the output has the type of x.
  signature: remap(x, from_lo=0, from_hi=1, to_lo=0, to_hi=1, clamp=False)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    from_lo  Float -10 to 10, default 0  (input value that maps to to_lo)
    from_hi  Float -10 to 10, default 1  (input value that maps to to_hi)
    to_lo    Float -10 to 10, default 0  (output at from_lo)
    to_hi    Float -10 to 10, default 1  (output at from_hi)
    clamp    Bool, default False  (keep the result between to_lo and to_hi)
  tileable: yes   same look at every size: yes
```

### smoothstep

![smoothstep](nodes/img/smoothstep.png)

`x = smoothstep(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
smoothstep  (tone, version 2)
  Soft switch per channel: 0 below lo, 1 above hi, an S-curve between; smoothstep(0.4, 0.3) falls, the same as 1 - smoothstep(0.3, 0.4). lo and hi can be any number, so metre-valued fields work directly (prop.position.z.smoothstep(-0.05, 0.08)). Gray or Color; the output has the type of x.
  signature: smoothstep(x, lo=0.25, hi=0.75)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    lo  Float -1000 to 1000, default 0.25  (values at or below it become 0 (any number: metres in an asset, e.g. a height))
    hi  Float -1000 to 1000, default 0.75  (values at or above it become 1. Below lo the switch falls: x.smoothstep(0.4, 0.3) is 1 up to 0.3 and 0 from 0.4 on; equal to lo: a hard step)
  tileable: yes   same look at every size: yes
```

### threshold

![threshold](nodes/img/threshold.png)

`x = threshold(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
threshold  (tone, version 1)
  Hard switch per channel: 1 where x >= level, else 0. Use smoothstep for a soft edge. Gray or Color; the output has the type of x.
  signature: threshold(x, level=0.5)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    level  Float -1000 to 1000, default 0.5  (values at or above it become 1, below it 0 (any number: metres in an asset))
  tileable: yes   same look at every size: yes
```

### wear_mask

![wear_mask](nodes/img/wear_mask.png)

`x = wear_mask(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
wear_mask  (tone, version 1)
  A mask that lies where `cause` is strong: thing.convexity for chips, 1 - thing.ambient_occlusion for dirt, curvature(height, mode="convex") on a flat texture. noise multiplies the cause: 0.5 leaves it as it is, 1 doubles it, 0 takes it away. So noise frays the outline, and where the cause is 0 the mask is 0, whatever the noise. For a mesh the ready calls thing.edge_wear, thing.dirt, thing.dust and thing.streaks do it in one line.
  signature: wear_mask(cause, noise=None, level=0.5, contrast=0.7)
  inputs:   cause: Gray, noise: Gray (optional)
  outputs:  out: Gray
  params:
    level     Float 0.001 to 10, default 0.5  (how much of the cause is needed, with noise of 0.5: lower lets the mask spread further from an edge or a hollow)
    contrast  Float 0 to 1, default 0.7  (1 = hard edge, as of a chip; lower fades, as dirt does)
  tileable: yes   same look at every size: yes
```

## colour

### blend

![blend](nodes/img/blend.png)

`x = blend(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
blend  (colour, version 1)
  Puts top over base with an image-editor blend mode, scaled by opacity and the optional mask. Results are not clamped (add can exceed 1, subtract can go below 0). Gray or Color.
  signature: blend(base, top, mask=None, mode="normal", opacity=1)
  inputs:   base: Gray or Color, top: Gray or Color, mask: Gray (optional)
  outputs:  out: same type as base / top (Gray widens to the other type)
  params:
    mode     Enum one of "normal", "add", "subtract", "multiply", "screen", "overlay", "soft_light", "min", "max", "difference", default "normal"  (how top combines with base (as in image editors))
    opacity  Float 0 to 1, default 1  (strength of the top layer; 0 leaves base unchanged)
  tileable: yes   same look at every size: yes
```

### combine

![combine](nodes/img/combine.png)

`x = combine(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7), fbm(freq=3, seed=3).levels(0.3, 0.7))`

```
combine  (colour, version 1)
  Builds a colour from three Gray fields used as its red, green and blue channels (linear).
  signature: combine(r, g, b)
  inputs:   r: Gray, g: Gray, b: Gray
  outputs:  out: Color
  tileable: yes   same look at every size: yes
```

### grayscale

![grayscale](nodes/img/grayscale.png)

`x = grayscale(ramp(fbm(freq=3, seed=1).levels(0.3, 0.7), ["#3b1d10", "#b5651d", "#e8d6a0"]))`

```
grayscale  (colour, version 1)
  Brightness of a colour as a Gray field (Rec. 709 luminance of the linear colour).
  signature: grayscale(x)
  inputs:   x: Color
  outputs:  out: Gray
  tileable: yes   same look at every size: yes
```

### hsv

![hsv](nodes/img/hsv.png)

`x = hsv(ramp(fbm(freq=3, seed=1).levels(0.3, 0.7), ["#3b1d10", "#b5651d", "#e8d6a0"]))`

```
hsv  (colour, version 1)
  Shifts hue and scales saturation and brightness, the way an image editor does (works on the sRGB-encoded colour, so steps look even).
  signature: hsv(x, hue=0, saturation=1, value=1)
  inputs:   x: Color
  outputs:  out: Color
  params:
    hue         Float -0.5 to 0.5, default 0  (hue shift in turns (0.5 = opposite colour))
    saturation  Float 0 to 4, default 1  (saturation multiplier; 0 is gray, capped at full)
    value       Float 0 to 4, default 1  (brightness multiplier)
  tileable: yes   same look at every size: yes
```

### mix

![mix](nodes/img/mix.png)

`x = mix(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7), fbm(freq=3, seed=3).levels(0.3, 0.7))`

```
mix  (colour, version 1)
  a where t is 0, b where t is 1, a straight blend between: a * (1 - t) + b * t. a and b are Gray or Color (Gray widens to Color); mix("#2f5d3a", "#3d7048", noise) colours a gray field.
  signature: mix(a, b, t)
  inputs:   a: Gray or Color, b: Gray or Color, t: Gray
  outputs:  out: same type as a / b (Gray widens to the other type)
  tileable: yes   same look at every size: yes
```

### palette

![palette](nodes/img/palette.png)

`x = palette(colors=[(0, "#625f5c"), (0.35, "#8d8069"), (0.6, "#6d4a3a"), (0.85, "#a39a86")], size=0.3, grain=0.012, speckle=0.4)`

```
palette  (colour, version 1)
  The colour of stone, brick, bark, soil, rust or old wood: a few related colours in patches within patches, each colour on its own field, so that hue changes on its own and not together with brightness, and every grain a little of its own. Use it for the base colour of anything natural or old, instead of a ramp or mix of two colours over one noise, and never colour a surface by its height. id: every brick, board or stone gets its own patches and its favourite colours, nothing runs over a joint. Brightness and grain on top: * (0.5 + fine_detail(...).tone). pick: number of the colour that shows (1 = the first), for tile_random: a roughness per colour.
  signature: palette(id=None, colors=[(0, 0.205079, 0.144128, 0.107023), (0.333333, 0.147027, 0.130136, 0.116971), (0.666667, 0.274677, 0.223228, 0.168269), (1, 0.0998987, 0.0666259, 0.0497066)], size=0.15, detail=0.9, grain=0.0015, speckle=0.25, blend=0.5, pieces=0.8, seed=0)
  inputs:   id: Id (optional)
  outputs:  color: Color (default), pick: Id
  params:
    colors   ColorStops 0 to 1, default [(0, 0.205079, 0.144128, 0.107023), (0.333333, 0.147027, 0.130136, 0.116971), (0.666667, 0.274677, 0.223228, 0.168269), (1, 0.0998987, 0.0666259, 0.0497066)]  (3 to 6 colours of the material, best read off a photo (`patina analyze` prints this list). ["#hex", ...] = equal shares; [(0, "#hex"), (0.6, "#hex"), (0.9, "#hex")] = 60 %, 30 % and 10 %, as in ramp)
    size     Length 0.002 to 1, default 0.15  (size of the largest patches, fraction of the tile width; smaller ones sit in them, down to one texel)
    detail   Float 0 to 1, default 0.9  (0 = calm patches with smooth borders (stains), 0.5 = torn patches (paint, lichen), 0.9 = mottled down to the grain, like stone and soil)
    grain    Length 0 to 0.05, default 0.0015  (size of the grains, each of one colour; more of them have a patch's colour inside it than outside. 0 = none (paint, stains, clay); real grains are 0.2-3 mm)
    speckle  Float 0 to 1, default 0.25  (how much single grains stand out: 0.1-0.3 on most stone, brick and soil, 0.8 on granite and coarse sand)
    blend    Float 0 to 1, default 0.5  (0 = one colour or the other (rust and paint), 0.5 = every patch has some of the other colours, 1 = an even mix)
    pieces   Float 0 to 1, default 0.8  (with id: 0 = every piece has all the colours, 0.8 = each has a colour of its own with some of the others in it, 1 = one plain colour per piece)
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### ramp

![ramp](nodes/img/ramp.png)

`x = ramp(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
ramp  (colour, version 1)
  Colours a gray field: each value picks a colour along the stops (blended in linear RGB). Values below the first stop or above the last take that stop's colour. A colour per tile, stone or chip from a fixed palette, with weights: ramp(tile_random(t.id).value, [(0, "#e8e4dc"), (0.5, "#2b2b2b"), (0.85, "#9c3b2a")], interpolation="constant") gives 50 % the first, 35 % the second, 15 % the third.
  signature: ramp(x, stops=[(0, 0, 0, 0), (1, 1, 1, 1)], interpolation="linear")
  inputs:   x: Gray
  outputs:  out: Color
  params:
    stops          ColorStops 0 to 1, default [(0, 0, 0, 0), (1, 1, 1, 1)]  (colours from x = 0 to x = 1: ["#hex", ...] evenly spaced, or [(position, "#hex"), ...]; 1 to 16 stops)
    interpolation  Enum one of "linear", "smooth", "constant", default "linear"  (linear blend, smooth (eased) blend, or constant: each stop's colour, unblended, from its position up to the next stop (a discrete pick: give (position, colour) pairs, so the shares are the gaps; evenly spread hex colours give the last one only at x = 1))
  tileable: yes   same look at every size: yes
```

### split

![split](nodes/img/split.png)

`x = split(ramp(fbm(freq=3, seed=1).levels(0.3, 0.7), ["#3b1d10", "#b5651d", "#e8d6a0"]))`

```
split  (colour, version 1)
  Splits a colour into its red, green and blue channels (x.r, x.g, x.b), each a Gray field.
  signature: split(x)
  inputs:   x: Color
  outputs:  r: Gray (default), g: Gray, b: Gray
  tileable: yes   same look at every size: yes
```

## math

### abs

![abs](nodes/img/abs.png)

`x = abs(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
abs  (math, version 1)
  Absolute value per channel. The output has the type of x.
  signature: abs(x)
  inputs:   x: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as x
  tileable: yes   same look at every size: yes
```

### add

![add](nodes/img/add.png)

`x = add(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
add  (math, version 1)
  Sum a + b (the recipe's +). Gray broadcasts to the other input's type.
  signature: add(a, b)
  inputs:   a: Gray or Color or Vec2 or Vec3, b: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as a / b (Gray widens to the other type)
```

### clamp

![clamp](nodes/img/clamp.png)

`x = clamp(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
clamp  (math, version 1)
  Clamps each channel to lo..hi (hi wins when lo > hi). The output has the type of x.
  signature: clamp(x, lo=0, hi=1)
  inputs:   x: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as x
  params:
    lo  Float -10 to 10, default 0  (lowest value kept)
    hi  Float -10 to 10, default 1  (highest value kept)
  tileable: yes   same look at every size: yes
```

### const_color

![const_color](nodes/img/const_color.png)

`x = const_color(value="#b5651d")`

```
const_color  (math, version 1)
  A constant linear Color field (A = 1).
  signature: const_color(value=(0, 0, 0))
  outputs:  out: Color
  params:
    value  ColorParam, default (0, 0, 0)  (linear RGB)
  tileable: yes   same look at every size: yes
```

### const_gray

![const_gray](nodes/img/const_gray.png)

`x = const_gray(value=0.6)`

```
const_gray  (math, version 1)
  A constant Gray field.
  signature: const_gray(value=0)
  outputs:  out: Gray
  params:
    value  Float -1e+09 to 1e+09, default 0  (the constant)
  tileable: yes   same look at every size: yes
```

### div

![div](nodes/img/div.png)

`x = div(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
div  (math, version 1)
  Quotient a / b (the recipe's /). Divisors closer to 0 than 1e-6 count as +-1e-6, so the result stays finite.
  signature: div(a, b)
  inputs:   a: Gray or Color or Vec2 or Vec3, b: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as a / b (Gray widens to the other type)
```

### fract

![fract](nodes/img/fract.png)

`x = fract(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
fract  (math, version 1)
  The part after the decimal point, x - floor(x), per channel (0 to just under 1): repeats a ramp. fract(t.uv.y * 4) gives four bands inside every tile; fract(4 * x) of a 0..1 field folds it into four sawtooth steps. Tiles when x tiles (on a ramp such as uv.y, a whole-number factor keeps the bands whole). The output has the type of x.
  signature: fract(x)
  inputs:   x: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as x
  tileable: yes   same look at every size: yes
```

### max

![max](nodes/img/max.png)

`x = max(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
max  (math, version 1)
  Per-channel maximum of a and b (max(a, b) in a recipe).
  signature: max(a, b)
  inputs:   a: Gray or Color or Vec2 or Vec3, b: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as a / b (Gray widens to the other type)
```

### min

![min](nodes/img/min.png)

`x = min(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
min  (math, version 1)
  Per-channel minimum of a and b (min(a, b) in a recipe).
  signature: min(a, b)
  inputs:   a: Gray or Color or Vec2 or Vec3, b: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as a / b (Gray widens to the other type)
```

### mod

![mod](nodes/img/mod.png)

`x = mod(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
mod  (math, version 1)
  Floor modulo per channel, x - by x floor(x / by): 0 up to just under by, also for negative x (mod(x, 0.25) repeats every quarter). The output has the type of x.
  signature: mod(x, by=1)
  inputs:   x: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as x
  params:
    by  Float 0.001 to 100, default 1  (the period: the output runs 0 up to just under by)
  tileable: yes   same look at every size: yes
```

### mul

![mul](nodes/img/mul.png)

`x = mul(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
mul  (math, version 1)
  Product a * b (the recipe's *). Gray broadcasts to the other input's type.
  signature: mul(a, b)
  inputs:   a: Gray or Color or Vec2 or Vec3, b: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as a / b (Gray widens to the other type)
```

### neg

![neg](nodes/img/neg.png)

`x = neg(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
neg  (math, version 1)
  Negation -v (the recipe's unary minus). The output has the type of a.
  signature: neg(a)
  inputs:   a: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as a
```

### pow

![pow](nodes/img/pow.png)

`x = pow(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
pow  (math, version 1)
  Raises each channel to a fixed exponent; values at or below 0 give 0. The output has the type of x.
  signature: pow(x, exponent=2)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    exponent  Float 0 to 8, default 2  (the power; 2 squares, 0.5 is the square root)
  tileable: yes   same look at every size: yes
```

### sin

![sin](nodes/img/sin.png)

`x = sin(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
sin  (math, version 1)
  Sine per channel, x in radians (-1..1). n waves across a 0..1 ramp: 0.5 + 0.5 * sin(r * 6.2832 * n) (a whole n keeps it tiling); ripples around a centre: sin(distance * 6.2832 * n). For plain stripes waves(...) is simpler. The output has the type of x.
  signature: sin(x)
  inputs:   x: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as x
  tileable: yes   same look at every size: yes
```

### split_vec2

![split_vec2](nodes/img/split_vec2.png)

`x = split_vec2(vec2(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=11).levels(0.3, 0.7)))`

```
split_vec2  (math, version 1)
  Splits a Vec2 field into its x and y components, each a Gray field. A recipe usually writes v.x and v.y instead (tiles(...).uv.x is the position along each tile, 0 at its left end, 1 at its right). Values are passed through unchanged (not clamped).
  signature: split_vec2(v)
  inputs:   v: Vec2
  outputs:  x: Gray (default), y: Gray
  tileable: yes   same look at every size: yes
```

### split_vec3

![split_vec3](nodes/img/split_vec3.png)

`x = split_vec3(prop.position)`

```
split_vec3  (math, version 1)
  Splits a Vec3 field into its x, y and z components, each a Gray field, passed through unchanged (not clamped). In an asset: split_vec3(prop.position).z is the height above the ground in metres (rust at the bottom, dust lines, streaks that start under a rim), split_vec3(prop.normal_ws).z is 1 on faces looking up, -1 on faces looking down (dust on top, grime under ledges).
  signature: split_vec3(v)
  inputs:   v: Vec3
  outputs:  x: Gray (default), y: Gray, z: Gray
  tileable: yes   same look at every size: yes
```

### sub

![sub](nodes/img/sub.png)

`x = sub(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
sub  (math, version 1)
  Difference a - b (the recipe's -). Gray broadcasts to the other input's type.
  signature: sub(a, b)
  inputs:   a: Gray or Color or Vec2 or Vec3, b: Gray or Color or Vec2 or Vec3
  outputs:  out: same type as a / b (Gray widens to the other type)
```

### vec2

![vec2](nodes/img/vec2.png)

`x = vec2(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
vec2  (math, version 1)
  Builds a Vec2 field from two Gray fields (x and y components, not clamped). Use it to move pixels with warp(x, by=vec2(dx, dy), amount=a): each texel moves by (dx, dy) x a tile widths (+x right, +y down). With per-tile values, e.g. dx = tile_random(planks(...).id).value - 0.5, every board shows its own part of a grain field.
  signature: vec2(x, y)
  inputs:   x: Gray, y: Gray
  outputs:  out: Vec2
  tileable: yes   same look at every size: yes
```

### vec3

![vec3](nodes/img/vec3.png)

`x = vec3(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7), fbm(freq=3, seed=3).levels(0.3, 0.7))`

```
vec3  (math, version 1)
  Builds a Vec3 field from three Gray fields (x, y and z, not clamped). In an asset, stretch the position before a 3D noise to make streaks: p = prop.position, then fbm3d(vec3(p.x, p.y, p.z * 0.08), scale=40) runs in long vertical streaks (12 times longer than wide), continuous across UV cuts. On faces looking along the stretched axis (tops and bottoms for a z stretch) the noise is not stretched across the face and shows as blotches: mask those faces out with (1 - abs(prop.normal_ws.z).smoothstep(0.5, 0.8)).
  signature: vec3(x, y, z)
  inputs:   x: Gray, y: Gray, z: Gray
  outputs:  out: Vec3
  tileable: yes   same look at every size: yes
```

## filter

### blur

![blur](nodes/img/blur.png)

`x = blur(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
blur  (filter, version 1)
  Wrapped Gaussian blur; sigma is a fraction of the tile width. Wide blurs (sigma above 8 texels) run at a reduced resolution. Gray or Color; the output has the type of x. sigma is tile widths even after worley, whose distances are cell widths: a worley distance d at scale s is d / s tile widths.
  signature: blur(x, sigma=0.01)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    sigma  Length 0 to 0.25, default 0.01  (Gaussian sigma as a fraction of the tile width)
  tileable: yes   same look at every size: yes
```

### crack_open

![crack_open](nodes/img/crack_open.png)

`x = crack_open(fractures(mode="network", scale=2, width=0.008, branches=0, rough=0).depth, width=0.02, crumb=0.03, reach=0.25).height`

```
crack_open  (filter, version 1)
  Turns lines into real cracks. The line can be drawn (layout curves with edge=0, crack_line) or grown (fractures with rough=0, branches=0, mode="network" or "lines"); how bright it is says how wide it opens. It wanders, opens and closes, whole crumbs break out of its edges, side cracks and a net of hairlines run beside it, it ends in a point. open: 1 in the crack (dark). chip: crumbs broken out beside it, how deep (paler or dirtier, never as dark as the crack). height: the surface at 0.85, chips, the crack down to 0.1. dist: tile widths to the nearest crack, for dirt, moss and bleaching along it. gone: for aggregate(gone=): the stones at the edge fall out whole. where (0..1): where there are side cracks. On stone and concrete use open, chip and height; through asphalt or any other aggregate only gone (and dist).
  signature: crack_open(line, where=None, width=0.004, crumb=0.006, reach=0.06, web=0.5, crooked=0.5, rough=0.5, taper=0.04, seed=0)
  inputs:   line: Gray, where: Gray (optional)
  outputs:  open: Gray (default), chip: Gray, gone: Gray, height: Gray, dist: Gray
  params:
    width    Length 0 to 0.05, default 0.004  (how wide it opens where the line is 1 (0.5 = half as wide), fraction of the tile width: 5 mm on a 5 m tile = 0.001)
    crumb    Length 0 to 0.05, default 0.006  (size of the crumbs that break out of its edges, about the size of the stones or grains in the material; 0 = none)
    reach    Length 0.005 to 0.5, default 0.06  (how far from the line side cracks and hairlines are found; the pieces between them are about as large)
    web      Float 0 to 1, default 0.5  (how many side cracks and hairlines: 0 = the drawn lines only, 0.3 = plaster, 0.5 = concrete, 1 = tired asphalt)
    crooked  Float 0 to 1, default 0.5  (how far the crack leaves the drawn line, at every size: 0 = follows it, 0.5 = broken stone, 1 = wanders)
    rough    Float 0 to 1, default 0.5  (how unevenly it opens and how much crumbles off: 0 = a clean even cut, 0.5 = concrete, asphalt, 1 = falling apart)
    taper    Length 0 to 0.3, default 0.04  (over what length it narrows to nothing at a free end)
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### dilate

![dilate](nodes/img/dilate.png)

`x = dilate(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
dilate  (filter, version 1)
  Grey-scale dilation: each texel becomes the maximum over a disc of radius (fraction of the tile width), wrapped. Bright shapes grow and merge, small dark holes close.
  signature: dilate(x, radius=0.01)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    radius  Length 0 to 0.1, default 0.01  (disc radius as a fraction of the tile width; bright shapes grow by this much)
  tileable: yes   same look at every size: yes
```

### directional_blur

![directional_blur](nodes/img/directional_blur.png)

`x = directional_blur(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
directional_blur  (filter, version 1)
  Averages along a straight line through each texel (streaks, brushed metal, rain smears); angle in degrees, length as a fraction of the tile width, wrapped.
  signature: directional_blur(x, angle=0, length=0.02)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    angle   Float 0 to 180, default 0  (direction of the streaks in degrees: 0 = horizontal, 90 = vertical, counter-clockwise on screen)
    length  Length 0 to 0.25, default 0.02  (total streak length as a fraction of the tile width (centred on each texel))
  tileable: yes   same look at every size: yes
```

### edge_detect

![edge_detect](nodes/img/edge_detect.png)

`x = edge_detect(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
edge_detect  (filter, version 1)
  Finds edges: bright bands of the given width (fraction of the tile width) where the input changes, dark in flat areas. It is dilate minus erode with radius width / 2, so a hard 0/1 mask gives clean outlines of constant width.
  signature: edge_detect(x, width=0.006)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    width  Length 0 to 0.1, default 0.006  (width of the edge band as a fraction of the tile width (half on each side of the edge))
  tileable: yes   same look at every size: yes
```

### erode

![erode](nodes/img/erode.png)

`x = erode(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
erode  (filter, version 1)
  Grey-scale erosion: each texel becomes the minimum over a disc of radius (fraction of the tile width), wrapped. Bright shapes shrink, dark gaps widen; erode(1 - x) = 1 - dilate(x).
  signature: erode(x, radius=0.01)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    radius  Length 0 to 0.1, default 0.01  (disc radius as a fraction of the tile width; bright shapes shrink by this much)
  tileable: yes   same look at every size: yes
```

### mirror

![mirror](nodes/img/mirror.png)

`x = mirror(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
mirror  (filter, version 1)
  Mirrors the tile. half: reflects the left (or top) half onto the other half, so the result is symmetric and seamless; flip: flips the whole tile.
  signature: mirror(x, axis="x", mode="half", other_half=False)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    axis        Enum one of "x", "y", "both", default "x"  (x mirrors left/right, y mirrors top/bottom, both does both)
    mode        Enum one of "half", "flip", default "half"  (half: one half of the tile is reflected onto the other, giving a symmetric tile that still wraps; flip: the whole tile is flipped)
    other_half  Bool, default False  (half mode: use the right (x) / bottom (y) half as the source instead of the left / top half)
  tileable: yes   same look at every size: yes
```

### offset

![offset](nodes/img/offset.png)

`x = offset(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
offset  (filter, version 1)
  Shifts the tile by shift (fractions of the tile width and height) with wrap-around; shifts that are not whole texels are read bilinearly.
  signature: offset(x, shift=(0.5, 0.5))
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    shift  Vec2Param -1 to 1, default (0.5, 0.5)  ((x, y) shift as fractions of the tile; content moves right and down for positive values and wraps around; (0.5, 0.5) brings the corners to the centre, useful to check for seams)
  tileable: yes   same look at every size: yes
```

### peel_off

![peel_off](nodes/img/peel_off.png)

`x = peel_off(planks(count=(1, 4), joints=False).height, id=planks(count=(1, 4), joints=False).id, size=0.08)`

```
peel_off  (filter, version 1)
  A thin hard skin that comes off in torn flakes: paint, plaster, limewash, enamel, the fired skin of a brick, gilding, scale. Drive colour, height and roughness with the same mask, that is what makes it real: mix(skin_colour, body_colour, k.gone), h + 0.03 * k.height, rougher where it is gone. gone: 1 = off, with a crisp torn border. edge: a thin line on that border (paler or dirtier). height: the skin at 0.75, its lifted edge up to 1, the uneven body below 0.3. piece: a number per flake for tile_random (some spots fresh, some long weathered). Give it the finished height so that corners wear first, and the id of bricks, boards or panels so that each peels on its own. density: where the skin fails (damp spots, the lower wall): 1 = first, 0 = it holds. amount stays the share of the whole surface. Two of them with the same size and seed and a smaller amount below make paint, primer and wood.
  signature: peel_off(height=None, id=None, density=None, amount=0.3, size=0.05, rough=0.6, edges=0.5, curl=0.3, stretch=1, direction="x", seed=0)
  inputs:   height: Gray (optional), id: Id (optional), density: Gray (optional)
  outputs:  gone: Gray (default), edge: Gray, height: Gray, piece: Id
  params:
    amount     Float 0 to 1, default 0.3  (share of the skin that has come off)
    size       Length 0.004 to 0.5, default 0.05  (width of a typical flake; the patches they leave are up to several times as wide)
    rough      Float 0 to 1, default 0.6  (how torn the edge is (0.2 = thick paint or enamel in clean flakes, 0.6 = old paint, plaster, 1 = crumbling brick))
    edges      Float 0 to 2, default 0.5  (with height: how much corners, edges and high spots lose their skin first (0 = anywhere))
    curl       Float 0 to 1, default 0.3  (how far the skin lifts at its edge (0 = plaster, brick, 1 = curling old paint))
    stretch    Float 1 to 12, default 1  (how much longer than wide the flakes are (4 = paint on wood, along the grain))
    direction  Enum one of "x", "y", default "x"  (the way long flakes run)
    seed       Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### repeat

![repeat](nodes/img/repeat.png)

`x = repeat(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
repeat  (filter, version 1)
  Shrinks the input to 1/count of the tile and repeats it count x count times (each output texel averages the count x count input texels it covers).
  signature: repeat(x, count=2)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    count  Int 1 to 16, default 2  (copies per side: the input is shrunk to 1/count of the tile and repeated count x count times)
  tileable: yes   same look at every size: yes
```

### rotate90

![rotate90](nodes/img/rotate90.png)

`x = rotate90(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
rotate90  (filter, version 1)
  Rotates the whole tile by turns x 90 degrees clockwise (square tiles). Pixels only: to rotate a normal map, rotate the height and rebuild the normals.
  signature: rotate90(x, turns=1)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    turns  Int 0 to 3, default 1  (quarter turns clockwise: 1 = 90, 2 = 180, 3 = 270 degrees)
  tileable: yes   same look at every size: yes
```

### rub_off

![rub_off](nodes/img/rub_off.png)

`x = rub_off(aggregate(size=0.14, smallest=0.03).height, id=aggregate(size=0.14, smallest=0.03).id, amount=0.4, size=0.1, patch=0.5)`

```
rub_off  (filter, version 1)
  A thin coat worn away by wheels, feet, hands and weather: road and floor markings, painted concrete, limewash, a dusting, oil film. It goes off the tops first and stays in the hollows, stone by stone and in patches, down to single grains. coat: 1 = still there, with a crisp border: mix(ground, paint, p.coat). thin: 0 = full, 1 = nearly through (paler, dirtier). height: the surface with the coat on it, use it in place of the one you gave. area: where it was painted (a mask from layout or text); its border comes out ragged by edge. hole: aggregate(...).hole or crack_open(...).open: no coat down there. id: aggregate(...).id: each stone keeps or loses it on its own. density: 1 = worn first, 0 = never. amount is the share worn away over the whole tile. For a skin that comes off in flakes take peel_off; for both: p.coat * (1 - peel_off(...).gone).
  signature: rub_off(height, area=None, hole=None, id=None, density=None, amount=0.25, size=0.004, patch=0.08, tops=1, patchy=0.7, edge=0.006, thick=0.03, seed=0)
  inputs:   height: Gray, area: Gray (optional), hole: Gray (optional), id: Id (optional), density: Gray (optional)
  outputs:  coat: Gray (default), thin: Gray, height: Gray
  params:
    amount  Float 0 to 1, default 0.25  (share of the coat that is worn away, measured over the whole tile (0.1 = a good old marking, 0.4 = worn through, 0.8 = traces))
    size    Length 0.0005 to 0.1, default 0.004  (width of the stones, bumps or grains whose tops are rubbed bare first)
    patch   Length 0.005 to 1, default 0.08  (size of the patches in which more or less of it is left)
    tops    Float 0 to 2, default 1  (how much it goes off high spots first (and with id: off some stones sooner than off others); 0 = anywhere)
    patchy  Float 0 to 2, default 0.7  (0 = worn evenly, 0.7 = more here than there, 1.5 = whole patches bare, the rest nearly whole)
    edge    Length 0 to 0.1, default 0.006  (how ragged the border of area is: 0 = as drawn)
    thick   Float 0 to 1, default 0.03  (how thick the coat is, in the unit of height)
    seed    Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### seep

![seep](nodes/img/seep.png)

`x = seep(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
seep  (filter, version 1)
  Spreads a stain one way from a source mask (Gray 0..1: joints, edges, cracks, rivets; the source counts where it is above 0.5): salt and damp rising from mortar joints, a stain spreading below a ledge, a tide line. The stain keeps the source's full width (thin runs narrower than their source are trickle). The source stays crisp, the stain fades along angle and ends in fingers of different lengths with a broken, crisp front. out: the stain, 1 at the source fading to 0 at the front (falloff). mask: everything the stain reaches, a hard edge one texel wide. front: 1 on the front (and the fingers' sides) fading back over front_width: the tide line where salt or dirt piles up. height: a crust rising from the front, thicker towards the source. Optional length_by (Gray 0..1) scales the reach per texel; it does not switch the source off: the source stays in mask and front and at half strength or more in out everywhere (every joint stays white): for a stain on part of the source only, multiply the source by the same mask, seep(joints * damp, length_by=damp). Unlike smear, the end is crisp and fingered instead of a soft fade.
  signature: seep(source, length_by=None, angle=-90, length=0.06, fingers=0.6, finger_width=0.012, edge=0.5, falloff=1, front_width=0.006, seed=0)
  inputs:   source: Gray, length_by: Gray (optional)
  outputs:  out: Gray (default), mask: Gray, front: Gray, height: Gray
  params:
    angle         Float -180 to 180, default -90  (direction the stain spreads, degrees (-90 = up the image: salt and damp rising from joints; 90 = down: rust and water runs; 0 = right))
    length        Length 0 to 0.5, default 0.06  (longest reach from the source, fraction of the tile width)
    fingers       Float 0 to 1, default 0.6  (how much the reach varies across the flow (0 = an even band; 1 = some fingers reach length, others stop at the source))
    finger_width  Length 0.002 to 0.1, default 0.012  (typical width of a finger, fraction of the tile width; the front's bays and spurs scale with it)
    edge          Float 0 to 1, default 0.5  (how broken the front is (0 = smooth fingers))
    falloff       Float 0 to 4, default 1  (how out fades from the source to the front: (1 - s)^falloff (0 = no fade, 0.5 = full almost to the front, 2 = mostly near the source))
    front_width   Length 0.0005 to 0.05, default 0.006  (width of the front line (front output) and of the rise of height from the front, fraction of the tile width)
    seed          Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### sharpen

![sharpen](nodes/img/sharpen.png)

`x = sharpen(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
sharpen  (filter, version 1)
  Unsharp mask: x + amount * (x - blur(x, radius)); boosts detail finer than radius (fraction of the tile width). Clamped to [0, 1] unless clamp is off.
  signature: sharpen(x, amount=1, radius=0.002, clamp=True)
  inputs:   x: Gray or Color
  outputs:  out: same type as x
  params:
    amount  Float 0 to 10, default 1  (strength; 0 = unchanged, 1 = doubles fine contrast)
    radius  Length 0 to 0.02, default 0.002  (size of the detail to boost (Gaussian sigma), as a fraction of the tile width)
    clamp   Bool, default True  (clamp the result to [0, 1])
  tileable: yes   same look at every size: yes
```

### slope_blur

![slope_blur](nodes/img/slope_blur.png)

`x = slope_blur(fbm(freq=3, seed=1).levels(0.3, 0.7), fbm(freq=3, seed=2).levels(0.3, 0.7))`

```
slope_blur  (filter, version 1)
  Smears x along the slope of a second field (slope, e.g. a noise): each texel looks along the uphill direction of slope at that texel, for intensity (fraction of the tile width), and combines the values it passes. Flat parts of slope do not move.
  signature: slope_blur(x, slope, intensity=0.02, samples=8, mode="average")
  inputs:   x: Gray or Color, slope: Gray
  outputs:  out: same type as x
  params:
    intensity  Length -0.1 to 0.1, default 0.02  (how far to smear, as a fraction of the tile width; positive follows the slope uphill, negative downhill)
    samples    Int 1 to 32, default 8  (steps along the path; more = smoother, slower)
    mode       Enum one of "average", "min", "max", default "average"  (average blurs; min / max smear dark / bright values along the slope (eroded or melted looks))
  tileable: yes   same look at every size: yes
```

### smear

![smear](nodes/img/smear.png)

`x = smear(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
smear  (filter, version 1)
  Smears x (Gray or Color) one way along a fixed angle: every bright mark keeps its shape and gains a tail of up to length (fraction of the tile) pointing along angle, fading by falloff (max mode), or x is motion-blurred one way (average). Optional length_by (Gray 0..1) scales the length: by default it is read at the mark, so every run gets its own length and fades to 0 at its end (length_by = a noise or the marks' own random value); length_at="tail" reads it where the tail lands instead (tails stop where it is low, cut off flat). Use for dragged dirt and motion (angle 90 runs down the image); every mark keeps its own width all the way down and starts blunt, so thin rain and rust runs that taper and are narrower than their source are trickle. A blur after smear lowers the peak of thin tails (a 2-texel tail blurred by 4 texels keeps about a third): read it with patina stats before levels. length is at most 0.5 of the tile; longer runs: smear the result again (smear(smear(x, angle=90, length=0.5, falloff=0), angle=90, length=0.3)). Runs with crisp, fingered ends and a tide line are seep. Unlike directional_blur it is one-sided; unlike slope_blur the direction is the same everywhere.
  signature: smear(x, length_by=None, angle=0, length=0.05, falloff=1, mode="max", length_at="mark")
  inputs:   x: Gray or Color, length_by: Gray (optional)
  outputs:  out: same type as x
  params:
    angle      Float -180 to 180, default 0  (direction the tails point, degrees (0 = along +x, to the right; 90 = along +y, down the image), as in scratches)
    length     Length 0 to 0.5, default 0.05  (tail length, fraction of the tile width)
    falloff    Float 0 to 4, default 1  (how the tail fades: weight (1 - s)^falloff from the mark (s = 0) to the tail's end (s = 1); 0 = no fade, a hard end)
    mode       Enum one of "max", "average", default "max"  (max: marks stay as they are and gain a fading tail (dragged dirt, rain streaks); average: a one-sided motion blur)
    length_at  Enum one of "tail", "mark", default "mark"  (where length_by is read: mark = at the mark the tail comes from, so each run has its own length and still fades to 0 at its end (runs of different lengths); tail = where the tail lands, so tails stop where length_by is low (confines tails to an area; they end cut off there))
  tileable: yes   same look at every size: yes
```

### trickle

![trickle](nodes/img/trickle.png)

`x = trickle(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
trickle  (filter, version 2)
  Thin runs that trickle one way out of a source mask (Gray 0..1, counts above 0.5): rain and water runs below a ledge or the top edge, rust runs under bolts and holes, resin and oil drips. Unlike smear and seep a run does not keep its source's width: it is a line of its own (width) that leaves the source's lower edge narrow, widens over its first fade_in, then narrows (taper) and fades (falloff) to its tip; runs wander sideways (meander), drift together and merge, and differ in length, width and strength (variation). A source wider than spacing sends several runs. out: the runs, about 1 at their strongest (sum several with max or screen; no blur gain needed). halo: the same runs halo times as wide and soft, for the washed stain around them. along: 0 where a run starts to 1 at its tip (colour a run darker near its source). id: 1 + the run's line (tile_random(id) for per-run colour), 0 where none. Optional length_by (Gray 0..1) scales each run's length, read where it leaves the source. A source that the flow runs along (a vertical seam with direction down) has no lower edge until its end: start="along" starts runs anywhere along it. In a strip (material(tile="x")) sources anywhere in the strip send runs as usual; runs down or up just do not wrap from the bottom edge back to the top (a source on the top edge is a ledge there).
  signature: trickle(source, length_by=None, direction="down", length=0.3, spacing=0.012, chance=0.6, width=0.004, variation=0.6, meander=0.004, taper=0.7, fade_in=0.12, falloff=1, halo=4, start="edge", rough=0.5, seed=0)
  inputs:   source: Gray, length_by: Gray (optional)
  outputs:  out: Gray (default), halo: Gray, along: Gray, id: Id
  params:
    direction  Enum one of "down", "up", "right", "left", default "down"  (which way the runs flow in the image (down = +y, gravity on a wall mapped top to bottom))
    length     Length 0.005 to 1, default 0.3  (longest run, fraction of the tile; each run gets its own length up to this (variation, length_by))
    spacing    Length 0.001 to 0.1, default 0.012  (distance between the lines a run can take across the flow, fraction of the tile; keep it under the source's width so every source sends at least one run (a hole 0.02 wide with spacing 0.006 sends two or three))
    chance     Float 0 to 1, default 0.6  (share of those lines that carry runs (the rest stay dry): fewer, sparser runs below a wide source; drawn anew for every edge (rough=0: the same lines under every ledge); with start="along" the share of possible starts kept)
    width      Length 0.0005 to 0.05, default 0.004  (width of the widest run just below its start, fraction of the tile; runs under 1.5 texels are drawn 1.5 texels wide and fainter)
    variation  Float 0 to 1, default 0.6  (how much runs differ in length, width and strength (0 = all alike))
    meander    Length 0 to 0.05, default 0.004  (how far a run wanders sideways, fraction of the tile; neighbours drift together, so runs closer than this merge)
    taper      Float 0 to 1, default 0.7  (how much a run narrows towards its tip (0 = even width, 1 = to a point))
    fade_in    Float 0 to 1, default 0.12  (share of a run's length over which it widens from a third of width and strengthens from a quarter (0 = a blunt start at full width; 0.3-0.5 = no visible start, for washes from a broad wet area))
    falloff    Float 0 to 4, default 1  (how a run fades along its length: (1 - s)^falloff (0 = full strength to a cut end, 2 = mostly near the source))
    halo       Float 1 to 12, default 4  (halo output: the same runs this many times as wide, soft (the washed stain beside a rust or water run))
    start      Enum one of "edge", "along", default "edge"  (where runs start: edge = where the flow leaves the source (its lower edge for down; a ledge, holes, bolts); along = anywhere along the source, one possible start per line and stretch of about length, each kept with chance (vertical seams and other sources the flow runs along, sparse runs from bed joints); the run is drawn from its start, over the source too)
    rough      Float 0 to 1, default 0.5  (how unlike each other and how uneven the runs are: every edge they leave sends runs of its own (0 = the same lines under every ledge, a comb), they step round bumps, swell and narrow, dry in patches and have frayed sides (0 = clean drawn lines, 1 = ragged))
    seed       Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### warp

![warp](nodes/img/warp.png)

`x = warp(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
warp  (filter, version 1)
  Domain warp: pushes the pixels of x (Gray or Color) around by up to amount (fraction of the tile), wrapping at the borders. With nothing bound it uses its own smooth noise (freq, octaves, seed: give each warp its own seed or two warps move the same way). Bind by (Vec2, components in -1..1, scaled by amount) to move pixels by a vector field, or by_slope (Gray height) to slide x downhill on that height by amount. Output stays within x's value range.
  signature: warp(x, by=None, by_slope=None, amount=0.03, freq=4, octaves=2, seed=0)
  inputs:   x: Gray or Color, by: Vec2 (optional), by_slope: Gray (optional)
  outputs:  out: same type as x
  params:
    amount   Length 0 to 0.5, default 0.03  (largest displacement, as a fraction of the tile width: 0.01-0.03 wobbly edges, 0.05-0.1 swirled and smeared, above 0.2 unrecognisable)
    freq     Int 1 to 64, default 4  (built-in noise only: cells per tile of its largest wobble (whole number); 2-4 broad bends, 16+ fine jitter)
    octaves  Int 1 to 6, default 2  (built-in noise only: layers of finer wobble (each twice the frequency, half the strength))
    seed     Seed 0 to 4294967295, default 0  (pattern variant; two nodes with the same parameters and seed give the identical field, so give each use its own seed (1, 2, 3...))
  tileable: yes   same look at every size: yes
```

### water_stains

![water_stains](nodes/img/water_stains.png)

`x = water_stains(length=0.6, width=0.15)`

```
water_stains  (filter, version 1)
  Rain, soot, algae and rust that ran down a wall: dark at the top edge, in runs of every width, each with an end of its own, where it breaks up into specks instead of fading as if airbrushed. Without inputs the water comes over the top edge (a wall that ends there: material(tile="x")). source: a mask of the places it runs from, ledges, joints, tie holes, bolts (soft or narrow marks give weaker, tapering runs), for walls that tile both ways. amount: 0..1, the share that is stained here, instead of strength and length: a coarse table measured in a photo, as boxes in a layout, will do; the mean comes out as asked for. surface: the tone of the material under it: dirt settles in its pores first. out: the stain, for the colour: mix(grey, dark, w.out) (dark = the wet or grown-over material, never black). growth: the specked part alone, for moss and algae. wet: 1 at the source to 0 at the end of each run (rust paler at the end, damp = smoother). Thin single drips below a bolt: trickle; dirt from the height of a whole wall: weather.
  signature: water_stains(source=None, amount=None, surface=None, length=0.35, strength=0.7, width=0.055, streaky=0.5, uneven=0.5, grain=0.5, speck=0.012, wander=0.3, seed=0)
  inputs:   source: Gray (optional), amount: Gray (optional), surface: Gray (optional)
  outputs:  out: Gray (default), growth: Gray, wet: Gray
  params:
    length    Length 0.01 to 2, default 0.35  (how far the water runs down on average, fraction of the tile width)
    strength  Float 0 to 1, default 0.7  (how dark it is at the source: the share of the wall that is covered there)
    width     Length 0.002 to 0.3, default 0.055  (the broadest runs, fraction of the tile width; there are finer ones down to a twentieth of it)
    streaky   Float 0 to 1, default 0.5  (0 = one even film, 0.5 = weathered wall, 1 = separate hard streaks)
    uneven    Float 0 to 1, default 0.5  (how much runs differ in length and weight, a few heavy ones go far)
    grain     Float 0 to 1, default 0.5  (how much it breaks up into specks and pores: 0 = airbrushed, 0.5 = concrete, plaster, 1 = coarse)
    speck     Length 0.001 to 0.1, default 0.012  (the largest specks, fraction of the tile width)
    wander    Float 0 to 1, default 0.3  (how much the runs sway: 0 = plumb on a smooth wall, 1 = over rough stone)
    seed      Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### weather

![weather](nodes/img/weather.png)

`x = weather(masonry(count=(3, 6)).height, scale=0.02)`

```
weather  (filter, version 5)
  Ages any surface from its height: give it the finished height (m.height, planks, tiles, scan(..).height, base.height) and lay its masks over the clean material. grime: soot and dirt in torn patches that cross joints and units, thicker in hollows, thinner on high spots; with id some units take more than others. runs: rain streaks and a broad stain below ledges, sills and overhangs (not on the back of deep openings). worn: edges and high spots rubbed bare, broken up. drift: slow change over the wall, 0..1, for sun-bleached and damp areas (albedo * (0.8 + 0.4 * w.drift)). The height's units do not matter. Three layers do most of the work: grime (a dark colour, blend_albedo="multiply"), runs (the same, weaker) and worn (paler, fresh material). For floors gravity="none".
  signature: weather(height, id=None, amount=0.35, wear=0.4, settle=1, scale=0.008, run_length=0.15, run_width=0.004, gravity="down", seed=0)
  inputs:   height: Gray, id: Id (optional)
  outputs:  grime: Gray (default), runs: Gray, worn: Gray, drift: Gray
  params:
    amount      Float 0 to 1, default 0.35  (share of the surface under grime (0.2 = kept clean, 0.5 = never washed))
    wear        Float 0 to 1, default 0.4  (how much of the edges and high spots is rubbed bare (1 = about 30 % of the surface))
    settle      Float 0 to 2, default 1  (how much the grime keeps to joints, pits and low ground (0 = patches anywhere, 2 = hollows only))
    scale       Length 0.002 to 0.05, default 0.008  (size of the hollows and edges that count: about the width of a joint)
    run_length  Length 0.01 to 0.8, default 0.15  (how far rain carries dirt down from ledges and overhangs: most runs are about this long, a few twice as long)
    run_width   Length 0.001 to 0.03, default 0.004  (width of one run)
    gravity     Enum one of "down", "none", default "down"  (down: a wall, image top is up; none: a floor, no runs)
    seed        Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

## height

### ao

![ao](nodes/img/ao.png)

`x = ao(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
ao  (height, version 2)
  Ambient occlusion from a height field: the share of an evenly cloudy sky that is left, 1 = open (flat ground and peaks), darker in creases and pits. Searches 8 directions out to radius (fraction of the tile), wrapped.
  signature: ao(height, relief=0.02, radius=0.05, aspect=1)
  inputs:   height: Gray
  outputs:  out: Gray
  params:
    relief  Float 0 to 0.5, default 0.02  (how tall one height unit is, as a fraction of the tile width (use the same value as normal_from_height); larger = darker creases)
    radius  Length 0.005 to 0.25, default 0.05  (how far to look for occluders, as a fraction of the tile width)
    aspect  Float 0.01 to 100, default 1  (how tall the tile is, divided by how wide it is: 1 for a square tile, 2 for one of 1 m x 2 m. material(tile_size=) sets it for the material's own ao)
  tileable: yes   same look at every size: yes
```

### bevel

![bevel](nodes/img/bevel.png)

`x = bevel(shape(shape="star", size=(0.6, 0.6), softness=0.01).mask)`

```
bevel  (height, version 1)
  Turns a mask (shapes where mask >= 0.5) into a height: 0 outside, rising over width (fraction of the tile width) from the shape's edge to 1 inside, with a linear, smooth or round profile. Wrapped.
  signature: bevel(mask, width=0.02, profile="linear")
  inputs:   mask: Gray
  outputs:  out: Gray
  params:
    width    Length 0 to 0.25, default 0.02  (how far in from the mask edge the ramp reaches full height, as a fraction of the tile width)
    profile  Enum one of "linear", "smooth", "round", default "linear"  (shape of the ramp: linear (chamfer), smooth (S-curve), round (quarter circle, a rounded edge))
  tileable: yes   same look at every size: yes
```

### cavity

![cavity](nodes/img/cavity.png)

`x = cavity(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
cavity  (height, version 1)
  Cavity mask: 1 on open and raised ground, darker where the height lies below its blurred surroundings (radius, fraction of the tile width). Multiply into albedo or use as a dirt mask.
  signature: cavity(height, radius=0.01, strength=10)
  inputs:   height: Gray
  outputs:  out: Gray
  params:
    radius    Length 0.002 to 0.1, default 0.01  (size of the surroundings compared against, as a fraction of the tile width (a blur sigma). Against the feature: about a quarter of a dent's or cell's radius marks only creases and the deepest part; about the feature's radius or more darkens whole dents and cells (discs))
    strength  Float 0 to 100, default 10  (gain: how quickly a pit goes black (per height unit of depth))
  tileable: yes   same look at every size: yes
```

### curvature

![curvature](nodes/img/curvature.png)

`x = curvature(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
curvature  (height, version 1)
  Curvature of a height field at three scales (radius, /2, /4). signed: 0.5 flat, brighter on ridges and bumps, darker in creases; convex: ridges only (for edge wear); concave: creases only (for dirt).
  signature: curvature(height, radius=0.01, strength=20)
  inputs:   height: Gray
  outputs:  convex: Gray, concave: Gray, signed: Gray (default)
  params:
    radius    Length 0.002 to 0.1, default 0.01  (largest feature size it responds to, as a fraction of the tile width (it also looks at radius / 2 and radius / 4))
    strength  Float 0 to 100, default 20  (gain; raise it until the ridges you want reach white in convex)
  tileable: yes   same look at every size: yes
```

### normal_from_height

![normal_from_height](nodes/img/normal_from_height.png)

`x = normal_from_height(fbm(freq=3, seed=1).levels(0.3, 0.7))`

```
normal_from_height  (height, version 2)
  Normal map (encoded 0-1 RGB) from a height field, wrapped. relief sets how tall one height unit is (fraction of the tile width); the strength is the same at every resolution. A raised bump is red on its right and green on its top (gl).
  signature: normal_from_height(height, relief=0.02, convention="gl", aspect=1)
  inputs:   height: Gray
  outputs:  out: Color
  params:
    relief      Float 0 to 0.5, default 0.02  (how tall one height unit is, as a fraction of the tile width; 0.02 makes a 0-to-1 bump 2% of the tile tall. Larger = stronger normals)
    convention  Enum one of "gl", "dx", default "gl"  (gl (OpenGL, green = up; Remix and Blender) or dx (DirectX, green = down))
    aspect      Float 0.01 to 100, default 1  (how tall the tile is, divided by how wide it is: 1 for a square tile, 2 for one of 1 m x 2 m. material(tile_size=) sets it for the material's own normals)
  tileable: yes   same look at every size: yes
```

## distance

### distance

![distance](nodes/img/distance.png)

`x = distance(shape(shape="star", size=(0.6, 0.6), softness=0.01).mask)`

```
distance  (distance, version 1)
  Distance from each texel to the nearest mask texel (mask >= 0.5), in tile widths, wrapped across the tile edges; at most 0.71. Use remap or levels to turn it into a 0-1 gradient (e.g. distance 0..0.05 for a glow 5% of the tile wide).
  signature: distance(mask, target="on")
  inputs:   mask: Gray
  outputs:  out: Gray
  params:
    target  Enum one of "on", "off", default "on"  (on: distance to the nearest texel where mask >= 0.5 (0 on the mask, growing outside it); off: distance to the nearest texel where mask < 0.5 (0 outside, growing towards the middle of each shape))
  tileable: yes   same look at every size: yes
```

## id

### mix_id

![mix_id](nodes/img/mix_id.png)

`x = tile_random(mix_id(tiles(count=(3, 6), row_offset=0.5).id, hex(count=(6, 6)).id, recess(size=(0.5, 0.5), shape="round").mask)).value`

```
mix_id  (id, version 1)
  The id of a where the mask t is below 0.5, else the id of b (renumbered, so the two never share a piece). For surfaces made of several patterns, each with pieces of its own: piece = mix_id(wall.id, infill.id, window.mask), then fine_detail(id=piece), palette(id=piece), tile_random(piece) treat every piece as one. Heights and masks go through mix(a, b, t) with the same t.
  signature: mix_id(a, b, t)
  inputs:   a: Id, b: Id, t: Gray
  outputs:  id: Id
  tileable: yes   same look at every size: yes
```

### pick_cells

![pick_cells](nodes/img/pick_cells.png)

`x = pick_cells(tiles(count=(4, 4), seed=1).id, cells=[(1, 1)], count=3, seed=2)`

```
pick_cells  (id, version 1)
  1 on chosen cells of a tiles, planks or hex grid, 0 elsewhere (gap texels count with their cell): one missing brick, three cracked tiles, a parking bay. Easiest through the grid itself: wall.pick(cells=[(4, 9)]), wall.pick(count=3, seed=2), wall.cell(4, 9) (columns and rows are filled in). Cells are (column, row) from 0 at the top-left; id = 1 + row x columns + column. With row_offset, even rows (0, 2, ...) shift by -row_offset/2 and odd rows by +row_offset/2. Multiply by (1 - grid.edge) for the face only.
  signature: pick_cells(id, columns=4, rows=4, cells=[], count=0, seed=0)
  inputs:   id: Id
  outputs:  mask: Gray
  params:
    columns  Int 1 to 128, default 4  (columns of the grid the id comes from (its count[0]))
    rows     Int 1 to 128, default 4  (rows of the grid (its count[1]; hex: count[1] rounded up to even))
    cells    Cells 0 to 127, default []  (cells to pick, as (column, row) counted from 0 (id 1 + row x columns + column): row 0 is the top row (with the default align it straddles the top edge), column 0 the first from the left (with the default align it starts half a cell in); e.g. [(4, 9), (0, 2)])
    count    Int 0 to 4096, default 0  (this many more cells, chosen at random from the rest (0 = only the listed ones; more than there are = all))
    seed     Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

### tile_random

![tile_random](nodes/img/tile_random.png)

`x = tile_random(worley(scale=6, seed=1).id)`

```
tile_random  (id, version 2)
  Gives every id its own random value in [0, 1) (value) and random linear colour (color). Takes the Id output of tiles, masonry, planks, hex and scatter, or the Gray id of worley (in [0, 1)). Id 0 (scatter's 'no stamp') gets a value like any other id. Ids are read per texel, never interpolated, so feed the id output directly.
  signature: tile_random(id, seed=0)
  inputs:   id: Gray or Id
  outputs:  value: Gray (default), color: Color
  params:
    seed  Seed 0 to 4294967295, default 0  (random stream of this node)
  tileable: yes   same look at every size: yes
```

## scan

### scan

![scan](nodes/img/scan.png)

`x = scan("Synthetic_Bricks").albedo   # a made-up test set, not a real scan`

```
scan  (scan, version 1)
  A scanned surface set (albedo, roughness, displacement, normal, ao) from the scan root, as a surface with real physical units.
  signature: scan(name, repeat=None, tile=None, rotate=0, offset=(0, 0), unit="cm", normal_y="gl")
  outputs:  out: Surface (default), albedo: Color, roughness: Gray, metallic: Gray, height: Gray, detail: Vec2, normal: Vec3, normal_x: Gray, normal_y: Gray, normal_z: Gray, ao: Gray
  params:
    name      Str, default None  (folder name of a set under the scan root ($PATINA_SCAN_ROOT, --scan-root; default reference/quixel))
    repeat    IntVec2Param 1 to 64, default None  (whole copies across the tile, n or (x, y); default: the smallest that keeps the scan's aspect ((1, 1) for a square set))
    tile      Float 0.001 to 1000, default None  (the tile's width in metres instead of repeat; must hold the scan a whole number of times)
    rotate    Enum one of "0", "90", "180", "270", default 0  (clockwise quarter turns in degrees; the normal turns with it)
    offset    Vec2Param -1 to 1, default (0, 0)  (moves the scan by tile fractions (+x right, +y down), wrapped)
    unit      Enum one of "mm", "cm", "m", default "cm"  (what one height unit is; the height is 0 at the scan's lowest point and .depth at its highest)
    normal_y  Enum one of "gl", "dx", default "gl"  (green direction of the set's normal map: gl (up; Megascans, measured on every imported set) or dx (down))
```

## stack

### below

```
below  (stack, version 1)
  One channel of the stack under the current layer (below.height, below.albedo, ...).
  signature: below.<channel> (height, albedo, roughness, metallic, emissive, opacity, normal, curvature, ao)
  inputs:   stack: Stack
  outputs:  out: Any
  params:
    channel  Enum one of "height", "albedo", "roughness", "metallic", "emissive", "opacity", "normal", "curvature", "ao", default "height"
```

### layer

```
layer  (stack, version 1)
  One entry of material(layers=[...]): a surface blended over the stack under it by mask, opacity and a height mode.
  signature: layer(name, surface, mask=1, height=keep(), opacity=1, blend_albedo="normal", small=False)
  inputs:   surface: Surface, mask: Gray (optional)
  outputs:  stack: Stack (default), mask: Gray, alpha: Gray
  params:
    opacity       Float 0 to 1, default 1
    blend_albedo  Enum one of "normal", "multiply", default "normal"  ("normal": the layer's albedo; "multiply": below.albedo times the layer's albedo (stains, tints))
    small         Bool, default False  (the layer is meant to cover little (nails, cracks): W210 only when it covers nothing at all)
```

### material

```
material  (stack, version 1)
  The final material: base surface, layers, relief; finalizes height, normal and ao.
  signature: material(base, layers=[], relief=0.01, wrap=True, ao_radius=0.05, height_range=None, tile_size=None, tile="xy")
  inputs:   base: Surface
  outputs:  albedo: Color (default), roughness: Gray, metallic: Gray, height: Gray, normal: Vec3, ao: Gray, emissive: Color, opacity: Gray
  params:
    relief     Float 0 to 0.5, default 0.01  (one height unit as a fraction of the tile width)
    wrap       Bool, default True
    ao_radius  Float 0.005 to 0.25, default 0.05  (how far ao looks for occluders, fraction of the tile width)
```

### surface

```
surface  (stack, version 1)
  A bundle of material channels (albedo, roughness, metallic, height, emissive, opacity); channels left out are not touched by a layer.
  signature: surface(albedo=None, roughness=None, metallic=None, height=None, emissive=None, opacity=None, detail=None)
  inputs:   albedo: Color (optional), roughness: Gray (optional), metallic: Gray (optional), height: Gray (optional), emissive: Color (optional), opacity: Gray (optional), detail: Vec2 (optional)
  outputs:  out: Surface
```

## Names a recipe cannot assign

Words of the language are E105: `below`, `use`.
Names of nodes are free (`erode = fbm(...)`; `x.erode(...)` still calls the node), but inside a `@pixel` function a value of
the recipe hides the built-in word of the same name (`noise`, `box`, `tall`).

Python built-ins that could run code are E104 (reserved): `breakpoint`, `classmethod`, `compile`, `delattr`, `dir`, `eval`, `exec`, `exit`, `getattr`, `globals`, `hasattr`, `help`, `input`, `locals`, `memoryview`, `object`, `open`, `print`, `property`, `quit`, `setattr`, `staticmethod`, `super`, `type`, `vars`, and every name starting with `__`.

`seed` is the recipe seed (a whole number at the top level only). Height modes (`add`, `subtract`, `height_max`, `height_min`, `height_blend`, `replace`, `keep`) can be named values (`flush = replace(level=0.5, scale=0)`).
