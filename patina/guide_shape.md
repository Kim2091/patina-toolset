# patina guide shape: detailed meshes from scratch

For things with a form of their own: machines, vehicles, weapons, furniture, devices, statues of metal and plastic. A shape is a **Python file with a `build()`** that puts named
parts together. It needs no Blender. The file is a program and runs with your rights: only build files you trust. (Simple props with one baked texture atlas: `patina guide mesh`.)

```bash
patina shape                          # all tools, one line each
patina shape press                    # one tool in full: what every setting means
patina shape --new thing.py           # a small wall lamp to start from
patina sheet thing.py                 # pictures: corner, far corner, two close-ups. Do this after every change, and open the picture
patina check thing.py                 # what pictures hide: holes, faces that are inside out or flicker, pieces that hang in the air, slits one sees through
patina mesh thing.py                  # triangles, place and building time of every part, and how good the net is: thin triangles, hidden surface, repeats
patina export thing.py -o out/thing   # glTF in metres and an RTX Remix USD for Fallout 4 (70 units per metre); other games: --profile remix:metres; --lods 3: lighter files for far away
```
Worked example, read it next to this page: `examples/shapes/ray_gun.py` (a smooth cast body with everything set on it, ninety lines).
A whole machine with plan, materials, joints and a walk: `examples/shapes/walker/` (start with its README.md).

## What makes it good

1. **Know the thing before you draw.** Write its real measures at the top, from a data sheet or a photo beside something of known size: `m.measures({"whole": (0.54, 0.42, 1.75)}, source="data sheet")`; `patina check` compares. Then the list of parts, and for each: what
   is it made of, how is it made, what holds it? An old low-poly original is a sketch: a painted grille means a real grille with holes, a dark patch an opening. **Build what the sketch means.**
2. **Large to small.** Outline and proportions first, in grey blocks, from all sides. The blocks are measures, not parts: each is drawn again the way it is made before the detail begins. Then lines and openings, then the things on it, largest first, then screws, letters,
   cables. Then materials.
3. **How is it made?** Sheet: 1 to 2 mm thick, smooth, folds and flanges. Moulded: even walls that lean 1 to 2 degrees, a parting line. Cast: thick, soft corners, flat milled pads under the bolts. Turned: round, with crisp steps.
4. **Every edge is round, and not every edge alike:** machined 0.2 to 0.5 mm, a fold in sheet one to two sheet thicknesses, moulded 1 to 3 mm, cast 2 to 6 mm. `box`, `plate` and `turned` break their edges a little by themselves, `fuse` and `carve` only with `round=`. Blades and lips end blunt. `patina check` names what is still sharp (W449).
5. **Detail sits where something happens:** hinges, locks, joints, controls, fillers. Calm faces between them, but none as large as a hand without a trace of how it was made: a seam, a fold, a welt. Nothing is quite symmetrical.
6. **Openings are real**: cut out, with an inside. Gaps between panels are real gaps **with something behind them**: a frame, a lip, a dark inside. Nothing is painted on.
7. **Everything is fixed to something.** Cast or moulded on: `fuse` it, with a `round`. Welded on: `weld`. Bolted on: it sits flat on the skin, `bolt(0.01).on(places, body)`. A pin or a pipe goes into a real hole. A hole and its bolt take place and size from the same variable.
8. **Look, do not believe.** After every change open the picture, whole and close up. Say what is wrong before you say what is good, fix the worst thing, look again.

## The file

```python
from patina.shape import *                       # also brings np, math, mm, cm

def build():
    detail(0.00015)                              # how far curves may stray, metres: 0.0003 for 0.3 to 5 m, 0.0001 for a watch, 0.002 for a house. First line
    m = Model()
    m.stuff("shell", colour="#c9d6cf", rough=0.35, coat=1)
    m.add("body", box(0.3, 0.2, 0.1, round=0.01), "shell")         # name, part, what it is made of
    m.add("feet", turned([(0, 0), (.01, 0), (.012, .01), (0, .01)]).move(.12, .07).both("x").both("y"), "rubber")
    return m
```
- **Metres, z up. The front looks to -y**, so its own left side is +x. Things stand on z = 0.
- Parts are made lying on z = 0 and growing towards +z, then set on a surface. A part never changes: `.move .turn .scale .mirror .both .row .round .of .tint` each give a new one; `a + b` is both. `.turn(90, "x")`: degrees, then the axis (z if you name none), about the origin.
- Names with a common beginning belong together: `--only lamp` builds `lamp`, `lamp_glass`, `lamp_rim`. `m.add("engine", lambda: engine())` is not even made when it is not wanted.
- Numbers that belong together go to the top or into a function; for two of a kind write a function, not a copy.
- Slow steps (`sheet press seam cut punch over lighter fuse carve remesh`) are kept on disk: change one thing and only what follows from it is made again, and only the stuffs whose own surface changed are unwrapped anew. At the end all finished parts are cleaned by several processes at once, so many middling parts are ready sooner than one huge one. The first build of a large thing takes minutes; the command names each line that takes long while it works. Random numbers need a fixed seed (`np.random.default_rng(4)`), or everything after them is made again each time; the order of a `set` is the same at each start of a `patina` command, but not of a script of your own: walk through `sorted(the_set)` there.

## The body

**Simple forms:** `box`, `plate` (any outline, real holes), `block` (flat sides that lie any way: hulls, turrets, wedges; from its corners or its sides, `round=` for all edges), `turned` (a profile round z), `tube`, `sweep` (a section along a line), `loft` (a skin through a row of outlines).

**One body of several:** `a + b` only puts parts together. `fuse(a, b, round=0.006)` makes one closed skin of them with a fillet where they meet, as on a cast part; `weld(a, b, wide=0.006)` does the same with a rippled weld bead along the joint (`stuff="steel"`: bare on painted walls); `carve(a, tool, round=0.001)` takes a bore, a slot or a pocket
out of a body and softens its rim. All of them must be closed; a sheet first gets a lid or its thickness.
```python
cast = fuse(box(0.2, 0.2, 0.05, 0.004), tube([(0, 0, 0.02), (0, 0, 0.14)], 0.04), round=0.008)
cast = carve(cast, tube([(0, 0, -0.1), (0, 0, 0.2)], 0.025), round=0.001)
```
`round` is the radius of a ball that rolls along the joint: it must find room there (not in a bore narrower than itself). What is pushed into another part of the model is cut off at its surface when the model is loaded, and nothing stays hidden inside; but the joint is then a bare line. **So never push a ring, a word or a pipe into a body and leave it so**: it was cast or welded on and needs its rounding (`fuse`). A cutter runs at least 1 mm past the surface. A `sheet` is open below: `thick(body, 0.002)` or a `cap` first, then `fuse`. What moves in another part (a piston in its cylinder) or must stay whole inside it: `m.goes_into("piston")`; it is not cut and not named (W447).

**Plates on a body** (armour, a machine's housing, cladding): name the flat sides of the body once with `Planes`, and plates lie true on them, at any angle.
```python
B = Planes({"top": ((0, 0, 1), (0, 0, 1.3)), "front": ((0, -1, 0.35), (0, -1, 0.6)), "side": ((1, 0, 0.15), (0.8, 0, 0.5)),      # direction outwards, a place on that side
            "corner": ((1, -1, 0.2), (0.6, -0.8, 0.5)), "back": ((0, 1, 0), (0, 0.9, 0)), "low": ((0, 0, -1), (0, 0, 0))}, mirror=True)      # "side_r", "corner_r" come by themselves
m.add("body", B.body(round=0.03), "cast")
m.add("lid", clad(B, "top", holes=[circle(0.2)]))                     # one side: cut corners, bolts, on spacers
m.add("nose", folded(B, ["front", "corner", "corner_r"], ribs=(0.9,)))               # several sides in one piece, welded along the folds
```
`B.on("side")` is the place for what stands on a side, `rib(B, 0.9)` the frame behind `ribs=`. The sizes given are those of a vehicle: on a small thing set `stand thick gap corner edge bolt`.

`remesh(part, size=0.004)` draws a new closed net round anything: pieces that merely stand in each other, a tangled scan, a sheet with holes. The surface stays within about detail() (single spots at sharp
edges a little more), hard edges stay hard, materials and tints stay. Lost are the old layout of the textures (UV) and all that lies inside. A line must be two cells wide to survive and about five to look crisp. An open
sheet becomes a plate, two and a half cells thick. For a sound part that only has too many triangles, `lighter(part)` is the right tool.

**Smooth forms:** a `Cage` is a sketch of few places; `sheet` lays a calm skin over it, with round edges where you say so.
```python
lines = [ring(wide, deep, z, square=3.2, n=16) for z, wide, deep in  # sixteen places round the body at each height; square: 2 = an ellipse, 5 = a box with round corners
         ((0.012, .276, .148), (0.020, .290, .162), (0.034, .301, .173), (0.060, .306, .178), (0.090, .308, .180), (0.140, .300, .170), (0.168, .276, .144), (0.178, .244, .112))]
cage = Cage().rows(lines, closed=True).cap(lines[-1])                 # faces between the lines, a flat lid on the last one
cage.edge([*lines[0], lines[0][0]], round=0.002)                      # this row is an edge
body = sheet(cage, sharp=80, hem=0.006)                               # hem: the open border below turns in by 6 mm
```
- `rows` wants lines that run **to the right seen from outside, each next one higher**. Pink in the grey picture: say `flip=True`.
- Few places, closer together only where it really bends. Waves come from places that do not lie in one calm curve: take the lines from `ring`, `curve(points, n=..)` or a formula, not from the eye.
- **A turn needs a line every 20 to 25 degrees**, up the profile as well as round about. A tight lower edge drawn with two lines gets notches; with four it is calm.
- **A body along any line** (grip, horn, tank, limb, fuselage): `r = rings(points, wide, high, square=2.5, n=16, up=(0, 0, 1))`, one outline across the line at each point, then `Cage().rows(r, closed=True).cap(r[0], flip=True).cap(r[-1])`. A small last ring makes a round end.
- A car or a boat: half of it with lines that run from front to back, and `mirrored()`.
- Half a thing is enough: `cage.mirrored()`. `face(points, flat=True)` stays a plane; `soft(points)` never becomes an edge; `edge(points, round=0)` is knife-sharp.
- Crisp edges come by themselves where faces meet at more than `sharp` degrees.
- Several stuffs in one sheet: `rows(..., stuff=["paint", "chrome", ...])` or `cage.where(lambda p: p[:, 2] > 0.8, "glass")`.

## Working on the surface

```python
front  = ground(body, look=(0, -1, 0), at=(0, 0, 0.12))               # a drawing board over the side one sees from there: x to the right, y up, (0, 0) at that place
door   = rect(0.10, 0.06, 0.01)
body   = seam(body, front.line(door, closed=True), 0.002)             # a real gap round a door
body   = press(body, around(body, (0, 0, 0.06)), bead(0.005, 0.0016)) # a raised line all the way round at that height
body   = press(body, front.line(rect(0.2, 0.1, 0.02), closed=True), step(-0.004, 0.003))         # a sunk panel
body, piece = punch(body, front, door)                                # an opening, and what was in it
m.add("room", dark_room(front, door, deep=0.05))                      # its closed inside. Every opening gets one, or an inside of your own
m.add("vent", (grille(door, 0.008, 0.002, 0.002) + frame(door, 0.004, 0.003)).over(front), "steel")       # built flat, laid onto the curve
m.add("screws", [bolt(0.006, "cross", turn=70 * i).on(front.place(x, 0.04), body) for i, x in enumerate((-0.09, 0.09))])
```
| For | Tool |
|---|---|
| lines in the skin | `press` with `groove(wide, deep)`, `bead(wide, high)`, `crest(high, left, right)` (the crisp line along a car's side), `step(high, wide)` for all that lies inside, or your own `[(distance, height), ...]` |
| gaps between panels | `seam(part, line, wide)` |
| openings | `punch(part, ground, outline)`: straight in like a cookie cutter, also over steps, ribs and round corners. Then `thick(part, 0.002)` if one sees how thick the sheet is |
| one clean skin round a tangle | `remesh(part, size=0.004)` |
| a bore, slot or pocket in a closed body | `carve(part, tool, round=0.001)` |
| a dent, or a hole that a shell tore | `hit(plate_, at, way, wide=0.45, deep=0.09, hole=0.24, stuff="torn")`: tongues of metal bent in, round at least their own thickness. One plate at a time. **Bare steel, charred paint and soot round it come from the paint itself:** give the hit plate a stuff of its own, `m.stuff("hull_hit", colour=.., skin="armour", worn=.5, tune={"burn": 0.3, "burn_x": x, "burn_y": y, "burn_z": z})`: how far the paint is off and where the middle was, metres in the model; never colour triangles for it, one sees their edges |
| two parts from one | `cut(part, around(part, (0, 0, 0.9)))`: along a line that lies on the surface, for two colours or a lid. Not along a line that runs over a pressed step: cut first, then `low.of("red") + up.of("cream")` is one part again and lines may be pressed across both. A piece cut out of it later keeps its paint; `pane.of({"cream": "glass_dark"})` turns it into glass |
| a whole piece bent onto a curve | `part.over(ground)`; round a pipe or bottle `part.wrapped(radius)` |
| one thing at one place | `part.on(ground.place(x, y))`, `part.on(land(body, at=(0.3, -2, 0.8), towards=(0, 1, 0)))`: where a ray meets the body. **Never guess a height on a curved body** |
| rows of rivets, stitches, studs | `rivet(0.004).on(along(body, line, step=0.03), body)`: with the body named, each underside follows its curve |
| a trim, a seal along a border | `tube(rims(body)[0].points, 0.002, closed=True)`, `sweep(section, line)` |
| bends, bulges, tapers of your own | `move(part, lambda P: new_places)` |

**Order:** sheet, wide presses, narrow presses, seams, openings, then things. Make the `ground` anew after a deep press. Lines for `press` may run out over the border of the part. A press needs its line to lie on the surface: `ground.line(...)`, `around(...)`, `sheet(...).line(sketch places)`.

## Ready-made details

`bolt nut washer rivet thread` | `grille slats fins frame dark_room` | `handle knob button switch hinge valve_wheel` | `lamp gauge letters` | `flange clamp gear fan` | `tyre wheel` | `cushion stitches` | `spring bellows rope chain`.
Each has settings (`patina shape lamp`) and brings its materials; `knob(0.01, 0.01).of({"plastic": "brass"})` changes one into another. They are a start: a thing people look at closely deserves its own shape. What is still missing you build from `turned`, `plate`, `sweep`, `loft`: a row of 5 to 10 points already makes a good profile.

## Materials

Ready ones have names: `paint paint_white paint_dark enamel steel cast dark_steel chrome aluminium brass copper gold plastic plastic_grey rubber leather cloth wood glass glass_dark lens_red lens_amber lens_clear mirror lit dark grey`; with their whole surface, for close looks: `anodised phosphated blued polymer rubber_matte lens_coated painted_steel cast_iron brass_polished chrome_plated webbing`. Wood is solid: `m.stuff("oak", colour="#9a7448", wood=True, worn=0.5)`; its grain runs along each loose piece, so make every board a piece of its own. Leather and rubber of your own colour: `skin="leather"` (a pebbled grain, folds across each piece, colour rubbed off the edges) and `skin="rubber"` (worn, it blooms grey and splits in fine cracks across each piece). A painted wall is `skin="plaster"`: rain wears the colour down to an older coat and to the grey plaster, which cracks and falls off the bricks in pieces (`tune={"shell": .08}` larger ones; worn 0.6 lays about a third of the bricks bare). A road is `skin="asphalt"`: stones come out of the tar, and it breaks into a net of pieces (`"failed"`, `"piece"`, `"stone"`). Thick plate under matt paint (tanks, ships, cranes, bridges) is `skin="armour"`: rolled steel with its pits and islands of mill scale, sides cut with a torch, primer (`under="#6a3a2e"`), an older coat, the top coat and brushed patches, each with its thickness; `"mill"`, `"rough_"`, `"cutting"`, `"peel"`, `"patches"`, and `"mud"`: up to how many metres above 0 it is splashed. It brings the surface of matt paint along (`diffuse_rough`, a dull `coat`), and takes it off where it is worn, rusty or dusty.
Steel that was turned, milled or ground is `metal=1, skin="machined"`: it finds out what was turned and which way the tool went on every other face, and draws the highlights out across those marks, for every place. `"tool"` how strongly, `"feed"` metres between marks, `"milled": 0` ground in lines instead of arcs, `"film": 1` a dark film of oxide, phosphate or blueing in the stuff's colour, rubbed through to steel at the edges, `"drag"` how much has slid over it lengthwise (chutes, rails, rods), `"oil"`, `"tarnish": 0` for what does not go straw coloured. Hard chrome: `colour="#d6d7d8", rough=0.12, tune={"tool": .12, "drag": .35, "tarnish": 0}`. Judge it with `--studio` or from eye level: by day metal mirrors a sky and one brown ground, not the things beside it.
Heavy cast parts (housings, legs, bogies, couplers) are `m.stuff("housing", colour="#3b3e40", rough=0.6, skin="casting", worn=0.35, dirt=0.4, dust=0.3, rust=0.2)`: the print of the sand, blow holes, laps, the seam of the mould, ground gates, faces cut flat round pins, all under one thin coat; oil creeps out below the joints. `"sand"` 0.5 is a small neat casting, `"faults": 0` a perfect one, `"machined"` how wide the cut faces are, `"mud": 0` for what never stands on the ground. A thing larger than about a metre also gets broad ground facets and waves, and a paler, more even paint, so that it reads from a few steps away; `"seam_at": 0.2` moves the seam of the mould 20 cm off the middle when it falls on an edge or out of sight. Look at it once with `worn=0, dirt=0, dust=0, rust=0` in light grey, and never with `--quick`: a draft melts the grain.
**Each component its own surface.** Colour alone makes everything look like one plastic. Split where the material changes and say how each reflects, with the inputs of OpenPBR: `ior=1.7` a dull oxide, `coat=1, coat_rough=0.2` lacquer, `diffuse_rough=1, fuzz=0.1`
rubber, `fuzz=0.5` webbing, `metal=1, anisotropy=0.7` what was turned or brushed, `film=1` a coated lens. All of them: "What a surface is like" in [shapes.md](../docs/shapes.md). They reach RTX Remix (Remix Plus) and glTF. Look at the result with `--studio`.
Your own: `m.stuff("shell", colour="#c9d6cf", rough=0.35, metal=0, coat=1)`, glass `clear=0.8`, light `glow=3`. **A texture: `m.stuff("shell", picture="worn_paint.pat", size=0.5)`** takes any recipe of
Patina (`patina guide`); one picture covers `size` metres. It lies on by itself, true to size; `part.picture(turn=90, shift=(0.1, 0))` moves it. `part.tint(lambda P: ...)` makes places darker or dirtier. First plain colours until the form is right, then textures.

**Wear that follows the shape:** one line, `m.wear(0.4)`, ages everything but glass and lights, from 0 (new) over 0.2 looked after, 0.4 used daily, 0.7 left outside to 1 (a wreck); `dirt= dust= rust=` on their own. Paint chips
in runs along edges and corners down to primer and metal, dirt sits in hollows and round bolts, dust on what is open to the sky. One stuff by itself: `m.stuff("hull", colour="#8c2a1c", coat=1, worn=0.6, dirt=0.3, rust=0.2)`, and when that is most of the surface, those that say nothing (screws) age along, `worn=0` stays new;
`under="#d8d2c4"` or a stuff: what shows under it (paint, that is a `coat` or a `rust=` of its own, has steel); **painted wood: `under="wood"`** or a `wood=True` stuff of your own: it cracks along the grain and comes off in strips; `seed=2` puts it elsewhere. Wear comes last, when the form is done. Your own recipe: `patina shape painted --new hull.pat`
(or `bare`, `solid`, `wood`, `painted_wood`, `leather`, `rubber`; for one number no file is needed: `tune={"flake": 2, "chip": 0.01}`; `patina shape painted` lists what each has: size of the flakes, how far they curl, cracks, knots, folds; `"uneven": 0`: no variation in tone and gloss where nothing is worn), then `skin="hull.pat"`; heights are metres (a coat of paint: 0.0001 to 0.0003), and close up they throw shadows. Give a layer its thickness with `height=add(thickness=...)` and its surface no `height`, or the two are multiplied. It is a texture recipe that also knows `thing.edges .edge_convex .edge_concave .hollows .corners .drips .ao .sky .position .part_mask("lid")`.
**A scene of several objects:** `m.thing("tank")` before the parts of each one (`""` is the first). Each then ages by its own size and its own edges; a vehicle that shares a 300 m battlefield without this line looks new.
**One line each, sizes in metres:** `thing.edge_wear(amount=0.4, width=0.002)` chips the paint along edges, `thing.dirt(width=0.006)` sits in corners and round bolts, `thing.dust()` on what faces up, `thing.streaks(length=0.05)` runs down
from ledges and seams. Under them lie `thing.curvature(0.004)`, `.ambient_occlusion(0.05)`, `.thickness(0.02)`, `.runs(0.1)`; `patina bake FILE.py` shows these maps. The maps say where; noise only frays the outline.
Thin bare metal along the edges only: `1 - thing.edge_convex.smoothstep(0.0002, 0.0008)`, metres from the edge (it knows roundings up to a radius of 1.5 mm; on rounder borders take `thing.edges`); `thing.edges` alone reaches many millimetres into the faces.

## Remaking an old mesh

```python
old = m.original(read("old.glb", scale=0.01, up="z", turn=90))         # lies beside the file; .glb .gltf .obj .usd .npz. It is not part of the model, only there to be measured and compared
wrong = faults(old)                                                   # print it: holes, edges with three faces, faces turned round, triangles without area
m.add("crate", read("crate.glb", mend=True))                          # or it is part of the model: with its own textures, texture layout and tints. mend makes one corner of those that are the same;
                                                                      # without it a file of loose triangles does not get lighter
```
- `old.size`, `old.lo`, `old.hi`, `land(old, ...)`, `ground(old, ...)` give you its measures: take proportions, places and outlines from them, not from memory.
- `patina sheet thing.py --against original` (or `--against old.glb`): both from the same places, the three outlines over each other, and how far apart they are in millimetres.
- `Cage.of(old)` takes its triangles as the sketch. Good for a smooth body with sensible triangles (`.where(...)` picks a part of it); anything small or hard is better drawn anew.
- Keep the outline, the proportions, the colours and what makes it itself. Everything between may become better than it was.

## Looking

`--mode clay` grey: the form alone (glass is a haze, one sees what lies behind it), and **pink where one sees the back of a face**. `--cut x=0.1` opens it there: walls without thickness, buried parts and two parts in the same place (red) show at once. `--mode stripes`: a mirror; a dent, kink or wave breaks the stripes, a good sheet lets them run calmly.
`--mode relief`: grey too, but with the heights of the worn stuffs (clay shows the mesh alone); judge a skin there before its colour. `--mode wire`: the triangles. `--mode all`: material, clay, stripes and wire. `--view 40,20` or `--view "front;left"` (sides: front back left right top below corner far_corner), `--focus lamp`, `--focus x,y,z` (that place from 10 cm away) or `--focus x0,y0,z0,x1,y1,z1` for close-ups,
`--only lamp,lamp_glass` for a part alone, `--quick` while trying (the same damage and colours, several times as fast, but coarser: grain finer than its pixels melts away, so judge grain and fine relief without it:
`patina sheet FILE.py --quick --mode material --view 20,15 --focus x,y,z` is the way to judge one worn place), `--width 2400 --each` for large pictures, each also in its own file (one view alone: `--width 2560 --height 1440`). A look at what has not changed takes seconds: its textures are kept.
`--studio`: large soft lights in a dark room; dull metal, lacquer and rubber only show there how they differ. `--eye 0.3,-0.5,0.2 --to 0,0,0.1` from an exact place, `--picture 2560x1080` in any proportion, `--sun -20,60` other light. `--rays 16`: real shade, bounced light, and metal that mirrors its neighbours; take it for the last look at chrome, lacquer and deep gaps.

| What one sees | Why | What to do |
|---|---|---|
| pink, black or missing faces | inside out | `flip=True` in `rows`, or `part.flip()`; an open `turned` looks to the right of the way its profile is drawn |
| one looks into a hollow body | an opening without an inside (W440) | `dark_room`, `thick`, a back wall |
| daylight between two parts | nothing lies behind the gap (W446) | a strip or frame behind it, or let one part reach under the other; a vent is meant to be open: `m.see_through("vent")` |
| shimmering spots | two faces in the same place (W441) | let them only touch, or `fuse` them |
| a bolt or a foot stands off a round or sloping body | flat below, the body is not | `body, spot = boss(body, land(body, ...), circle(0.009))`, then `bolt(...).on(spot)`: a cast pad, one skin with the body |
| a ring, a word or a pipe looks stuck into the body | it was only pushed in (W447) | `fuse(body, ring, round=0.001)`, `fuse(body, letters("MK 2", 0.012, 0.002, back="flat"), round=0.0003)`; engraved: `carve` |
| stripes with waves | sketch places off the calm curve, or too many | fewer places, from `ring` or a formula; `loose=0.001` lets the sheet pass them more freely. Small teeth in the stripes on a polished show piece: `sheet(.., turn=8)` |
| a frame or plate is crumpled at its border | it was laid over the foot of a step or a rib | a little smaller: keep 4 mm away from the step |
| a flat wall bulges | the sheet runs on round over it | `face(..., flat=True)`, or an `edge` round it |
| an edge disappears | `sharp` is larger than its angle, or the light has nothing to catch | `cage.edge(points, round=0.002)` |
| it looks like a toy | everything has the same size, edges too round, no lines | rounding 0.5 to 3 mm, seams, three sizes of detail: large, hand, finger |
| a bolt or a plate hangs over on a curve | its underside is flat | `.on(place, body)`; a larger one gets a flat pad: `fuse(body, box(..).on(place), round=0.002)` |
| corners along curves | too coarse | smaller `detail()`; `n=` of one `circle` or `turned` |
| too many triangles | `patina mesh` says where (W443) | larger `detail()`, `lighter(part, to=2000)`: at most so many, with the smallest change that allows; fewer copies; hidden sides away: `back="open"` |
| "does not divide the part" | the line ends inside, or crosses a steep step | close it, run it from border to border, or `punch` |
| "the line lies .. mm off the surface" | the ground is older than the last press, or the line belongs to another part | make the `ground` anew |
| a press makes a jagged border | two profiles run into each other | more distance, a smaller `round`, or press the wide one first |

Every finished part is brought down to the triangles it needs by itself, within about `detail()`, so set `detail()` to the size of the thing first: 0.0001 a pistol, 0.0003 a toaster, 0.001 a car. `m.keep("part")` leaves a part as it is.
A thing that is looked at from near may have 20,000 to 100,000 triangles; what stands in the background a tenth of that (`--budget background`). A vehicle may have 250,000. `patina check` warns above that (W410),
about many thin triangles (W421) and about surface that never shows (W422).

## Your own tools

Everything is NumPy: outlines are `(n, 2)`, lines `(n, 3)`, a `Part` holds `Net`s with places `P`, directions `N`, triangles `T`. `Soup()` collects loose triangles and grids and `.part()` makes a clean part of them.
Helper files beside yours can be imported. An error names the line of your file.

What it does by itself: UVs. Cutting, laying out, sharpness and the number of pictures are not your work: one material is one stuff, and a worn one gets as many pictures as it needs. Make a second stuff only when it is another material.

What it does not do: no single texture for the whole thing (each stuff has its own, repeating or, when worn, unwrapped), no bones in the export (machines that move, and a film of them: `patina guide motion`), no hair or leaves. `patina gui` and the MCP server do not run Python files; use the commands.
