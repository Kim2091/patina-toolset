# patina guide (read this first)

patina makes PBR materials (colour, roughness, metallic, height, normal) from a recipe: a short text in Python's syntax (`.pat`).
Every name in it is a number, a list or a **field** (a value for every pixel). It ends with one `material(...)`.

## Remake a picture

```
patina start                                         # the finished materials, one line each
patina start painted_steel ORIGINAL.png -o FOLDER    # measures the original, writes FOLDER/recipe.pat, renders it
patina compare FOLDER/recipe.pat ORIGINAL.png        # after every change; --at 0.3,0.7 moves the cut, --final at the end
```
1. **Look at the original**, whole and enlarged. How many metres does it show? Which parts is it made of, what lies on them, what is worn?
   In a small picture dark spots are mostly shadow: that is shape, not colour. Add nothing that is not there.
2. **Start** with the material that comes closest. Its first lines say what each value does; the lines `change:` come first.
   **Is only a part of the picture that material** (a brick wall with a window, concrete with a door)? Start with it all the same and
   leave the rest out: `--without "17,34,114,92"` (x0,y0,x1,y1 in pixels). The wall goes on behind it. Then draw the window
   yourself with `@pixel` and add it as the last layers; `start` prints the lines for that, with the place filled in.
3. **Look at the picture `compare` writes**: the original, yours in low light, yours as plain colour, a cut at full size. It says in
   numbers what differs and ends with `NEXT:`, the one thing to do now. Fix the worst thing you see, or that one. Then again.
4. **Nothing comes close?** `patina measure ORIGINAL.png -o FOLDER/original.measured.pat`, `use("original.measured.pat")` in your
   recipe, and build it like the example below. The recipes in `patina/start/` are good models to take parts from.

| `patina measure` | finds | names in the file |
|---|---|---|
| always | colour, brightness, fine contrast by place | `m_color m_tone m_mean m_busy m_palette`, `m_units` (its width in pixels) |
| `--share rust=#6b3a20,#8a4a28` | how much of each area has a colour | `m_rust`, a mask |
| `--rows dark`, `--pieces light` | boards, shingles, bricks (`--rows bricks` finds a wall by itself); stones, slabs (the colour of the joints) | `m_pieces m_piece_color m_joint_color m_piece_size`, `m_boxes` = one `(x0, y0, x1, y1, r, g, b)` for each |
| `--spots light`, `--lines dark`, `--level`, `--marks` | bolts, holes; cracks, seams; level joints; painted lines | `m_spot_at m_spot_size`, `m_lines`, `m_level_at`, `m_mark m_mark_color` |

Without an original: `patina start`, or a recipe of your own.

**After every save: `patina look FILE --about "crisper edges"`, and open the picture it names.** It is what the user sees on the page of `patina gui`, of exactly
what is in the file, with the warnings, and with what they changed and wrote there. Without a page it makes the same picture. `--before`: before and after;
`--only cut,height --at 0.3,0.7`: large, one place; `--show "WORDS" --at X,Y`: say it on their page and turn it there; `--wait`: until they answer.
Their changes are written into the recipe: read the file again before each change, and change single lines. Values worth turning get a name and a
comment at the top (`wear = 0.45  # chipped edges`): they become sliders.

## A recipe

Old slabs with soil in the joints. Places come from the original, everything else grows on them.
```python
rows = [(0, 34, [0, 43, 90]), (34, 62, [18, 58, 104]), (62, 97, [6, 60, 97]), (97, 128, [30, 71, 112])]
slabs = [(xs[i], y0, xs[i + 1] if i < 2 else xs[0] + 128, y1) for y0, y1, xs in rows for i in range(3)]      # x0 y0 x1 y1, in pixels of the original

@pixel(units=128, out="height id edge")                  # runs for every pixel; x and y from 0 to 128
def laid(x, y):
    edge, me, side = -9, 0, 0
    for i, (x0, y0, x1, y1) in enumerate(slabs):
        px = x - (x0 + x1) / 2
        px -= 128 * round(px / 128)                      # the short way round: a slab may cross the border
        e = min((x1 - x0) / 2 - abs(px), y - y0, y1 - y) - 0.5 + 0.2 * fbm(x, y, 1, 1, i, 4)             # a straight edge with fine grit
        e -= 2.2 * smoothstep(fbm(x, y, 7, 7, 20 + i, 6), 0.2, 0.7)                                       # and single pieces broken out of it
        if e > edge:
            edge, me, side = e, i, px
    lie = 1.6 * rnd(me, 1, 5) + 0.05 * (rnd(me, 2, 5) - 0.5) * side                                     # each slab lies higher, lower, tilted
    chip = (1 - smoothstep(edge, 0, 2.5)) * smoothstep(fbm(x, y, 9, 9, 40 + me, 4), 0, 0.3)             # pieces broken off along the edge
    face = 0.5 * fbm(x, y, 22, 22, 60 + me, 6, 0.6) + 0.5 * scoop(x, y, 14, 9, 80 + me)
    return (lie + face - 1.6 * chip * scoop(x, y, 4, 3, 90) if edge > 0 else -3), me + 1, edge

s     = laid()
d     = fine_detail(id=s.id, size=0.03, specks=0.6, pits=0.5, seed=2)                    # detail down to one pixel, each slab its own
w     = weather(s.height, id=s.id, amount=0.5, seed=3)                                   # dirt and wear that follow the shape
stone = palette(id=s.id, colors=["#8a857b", "#777570", "#968e80", "#6c6c69"], size=0.1, seed=4)
soil  = rocks(size=0.02, smallest=0.002, seed=6)
base  = surface(albedo=stone * (0.45 + 1.1 * d.tone), roughness=0.82 + 0.12 * d.tint, metallic=0, height=s.height + 0.25 * d.height)
earth = surface(albedo=palette(id=soil.id, colors=["#4b3f31", "#5d4e3c", "#3b332a"], size=0.02, seed=7) * (0.5 + d.tone), roughness=0.95, height=soil.height)
material(relief=1 / 128, tile_size=2.5, base=base, layers=[                              # the function's heights are pixels of the original, so relief = 1 / units
    layer("grime", surface(albedo="#2f2b25", roughness=0.92), mask=0.65 * w.grime),
    layer("soil", earth, height=height_max(covers=0.2, ragged=0.5)),      # no mask: fills what is low
])
```
- Fields: `a * b`, `max(a, b)`, `mix(a, b, t)`, `x.levels(lo, hi)`, `x.smoothstep(lo, hi)`, `x.clamp(0, 1)`, `x.blur(0.004)`, `x.pow(2)`,
  `s.id in [3, 5]`. `x.f(...)` is `f(x, ...)`. A tool with several results: `d.tone`, `d.height`.
- Lengths (`size`, `width`, `blur`, `relief`) are fractions of the picture's width; x to the right, y down.
- Colours are `"#hex"`. Plain numbers are linear light: brightness v of the picture (0 to 255) is `(v / 255) ** 2.2`, so 128 is 0.22.
- Everything random takes its own `seed=`. Do not name a value like a tool (`split`, `noise`, `open`).
- `material(tile="x")` repeats sideways only (`patina start` and `measure` see by its borders which way the original repeats), `"none"` not at all (parts of a mesh, trim); `tile_size`: metres across.
- Layers lie on each other from bottom to top. **`height_max(covers=0.2)`: the higher surface shows, so soil, mortar, mud, snow, moss,
  sand fill what is low** until a fifth is hidden, with no mask. `add(thickness=0.05)` a coat, `subtract(depth=0.2)` carved, nothing: colour only.
  In a layer `below.height` is what lies under it. More: `patina guide layers`.

## Your own code for every pixel: `@pixel`

Use it for the shape of the things in the picture; let tools add what is close up (`fine_detail`), dirt, colour and layers.
- Inside: numbers, colours, lists and fields of the recipe, `for`, `while`, `if`. `h` is the field at this pixel, `h(x, y - 3)` three units
  further up: that is how rust runs down or dirt collects below something. More arguments are handed in at the call: `laid(m=w.grime)`.
- A name may hold a colour, a place, a row: `col = mix(col * tone, "#6b3a20", rust)`, `for x0, y0, x1, y1, col in rows`,
  `for (x0, y0), (x1, y1) in cracks`, `for kx, ky in knots[me]` (a list for each piece). `col[0]` or `col.r` is one of its numbers.
- Results, named in `out=`: `id` is a piece (0 = none), a name ending in `color` is `(r, g, b)` from 0 to 255, the rest are numbers.
- `noise(x, y, sx, sy, seed)` -1 to 1, spots `sx` wide and `sy` tall; `fbm(x, y, sx, sy, seed, octaves, gain)` in many sizes;
  `rnd(i, j, seed)` 0 to 1, one number per piece; `scoop(x, y, sx, sy, seed)` broken rock; `d, who = cells(x, y, size, seed)`, d = distance
  to the cell's border; `d, t = line(x, y, x0, y0, x1, y1)`; `d = box(px, py, half_w, half_h)`, below 0 inside; `mix clamp smoothstep(x, from, to) min max abs floor sin ..`.
- `texel` is the size of a pixel, `units` the width, `tall` the height. `@helper` above a `def` that `@pixel` functions call.
- Give each piece its own noise (`seed` + its number), tilt, height, colour and wear. All of it: docs/language.md.

## Tools (`patina describe NAME`: settings and results; all: `patina nodes`)

| For | Tool: results |
|---|---|
| parts at exact places | `layout(units, parts)`: height mask id edge; lines `box x0 y0 x1 y1 h=`, `disc x y r=`, `bar`, `poly`, `row .. step=` |
| values by place | `by_place(values)`, `m_tone`: a small table, blended or in cells |
| rows of units | `masonry(count, style, wear)`: height id gap tone; `bricks(count, torn, creased, smear)`: walls with their mortar; `stone_faces(id)`, `fill_joints(height, id)`; `planks(count, direction)`: height id edge gap uv; `tiles` |
| concrete, asphalt, gravel | `cast_concrete()`; `aggregate(size, proud)`; `rocks(size)`: height id |
| loose things, plants | `debris(size, amount)`: height id cover; `plants(habit, count, size, lean)`: height leaf id tip dry; `scatter(count, size, stamp)` |
| broken rock, layers, coats | `broken_plates(size, stretch)`: height id scar; `peel_off(height, id, amount)`: gone edge height |
| wood, cloth | `wood_grain(uv, id)`: grain height knots checks; `weave`, `folded`, `sewn_seam`, `tufted`, `pile` |
| dirt, wear, water | `weather(height, id, amount)`: grime runs worn drift; `water_stains`; `trickle(source, length)` |
| patches, cracks, scratches | `colonies(density, size)`: mask height; `crack_line(start, end)`; `crack_open`; `scratches(count, length, width)` |
| edges and creases | `curvature(height, radius)`: convex concave; `cavity(height, radius)`: 1 open, 0 deep |
| close-up detail | `fine_detail(id, size, specks, pits)`: tone tint height; never one more `fbm` |
| colour | `palette(id, colors, size)`; `ramp(x, colors)`; `tile_random(id, seed).value`: one number per piece |
| noise, bending | `fbm(freq, octaves, gain, seed)` 0 to 1 (inside `@pixel` -1 to 1); `aniso_noise(scale=(200, 4))` upright streaks; `warp(x, amount, freq)` |

## What makes it look real

**Make it in the order in which it happened, colour last.** 1. what it is built of, each layer with its thickness; 2. the pieces it breaks into; 3. where damage starts: edges, joints, hollows, points where water stays;
4. how far it has crept from there, so that every place has an age; 5. whole pieces fall off or stand up; 6. water, dirt and dust follow that relief; 7. colour and gloss from layer, age and wetness.
Noise never decides **where**: it only roughens an outline or makes a grain. A mask that is `fbm(..)` cut at a level looks like spilled oil.
- **From a distance first**: whole pieces lighter, darker, higher, tilted, more or less worn; light and dark areas where the original has them.
- **True size**: a blade, a grain, a crack is as large as it would be at that distance. Cracks are thin and not black.
- **Edges of bricks, tiles, boards are straight**, with fine grit and a few single chips and whole edge between them: never wavy all along, never round, never with an even bright or dark line.
- **One cause, several effects**: height, colour and gloss change together, from one field (`gone`, `age`), not from three noises.
- **Dirt lies where it is low** or where water runs, in torn patches; it does not lie everywhere.
- **Close up** every piece has detail down to one pixel, in the height too, and none is like its neighbour.

## More

`patina guide materials` (what works for bricks, wood, cloth, concrete, asphalt, grass ..), `patina guide layers` (height modes, masks, scans), `patina guide checks` (reading the sheet, scans, every warning and its fix),
`patina guide mesh` (props, `.asset`), **`patina guide shape`** (detailed meshes from scratch, written as Python: machines, vehicles, devices). docs/language.md, docs/authoring.md, docs/cookbook.md (worked examples with pictures).
`patina export FOLDER/recipe.pat --profile remix|png|package --size 4096 -o OUT` writes the finished maps.
