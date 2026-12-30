# patina guide layers: fields, materials, layers, height modes, masks, scans

The long form of `patina guide`. All settings of one tool: `patina describe NAME`.

Natural patches are `colonies(density=...)`, not thresholded noise: `cover=` sets their share of the density,
`form="rosette"`/`"cushion"`, `porosity`, `stretch`, `radial` (0 centre, 1 margin) give them an inside, `feather=`
thins the outline out; runs (rain, rust) are `trickle(src)` (thin, tapering); a front (damp, salt) is `seep(src)`;
marks at chosen spots: `points([(x, y), ...])`, `repeat=(9, 1)` puts them in every cell (two nails per board).

## The language
```python
seed = 7                                     # recipe seed (whole number)
grain = fbm(freq=4, octaves=5, seed=1)       # a node call makes a field; every node tiles
crisp = grain.levels(0.35, 0.65)             # x.f(...) is f(x, ...)
mask  = 1 - crisp.smoothstep(0.4, 0.6)       # + - * / on fields and numbers; min, max, abs, pow, clamp
sharp = crisp.pow(2)                         # on fields too: pow, abs, clamp, fract, mod(x, by=), sin
wavy  = warp(crisp, amount=0.02, freq=4, seed=2)  # push a field around by noise (same args = same push)
tint  = mix("#3c432e", "#585c47", crisp)     # hex colours are sRGB, converted to linear
cells = tiles(count=(4, 4), gap=0.005)       # multi-output: cells.height, cells.id, cells.edge, cells.uv
along = cells.uv.x                           # .x / .y of a Vec2 (.z too on a Vec3) are Gray
def dents(x, lo=0.2):                        # def: assignments, then exactly one return
    return x.levels(lo, 1.0)
```
- Plain Python for numbers and lists: `for`, `while`, `if`, comparisons, lists, tuples, dicts, comprehensions, f-strings.
  On fields: `mix(a, b, t)` for `if`, `threshold`/`smoothstep` for `a > b` (`x.smoothstep(0.6, 0.4)` falls: `x < b`), `a * b` for
  "both", `max(a, b)` for "either", `s.id == 3`, `s.id in [3, 5]` for one piece. No classes, and of the modules only `math`.
- A decision for every pixel (own shapes, joints, paint edges, runs): a function with `@pixel`, see `patina guide`.
- Types: `Gray` (one value), `Color` (linear RGB), `Vec2`/`Vec3`, `Id`. `Color` into a `Gray` input is an
  error: `grayscale(x)`. Gray to colour: `ramp(x, ["#..", "#.."])`. Natural or old surfaces: `palette(id=m.id, colors=["#..", ...])`, never by height.
- Lengths (`sigma`, `radius`, `width`, `gap`) are fractions of the tile width: `blur(0.01)` = 1 %.
  worley distances (`f1`, `edge`, `border`) are cell widths: `d` at `scale=s` is `d / s` of the tile.
- Frequencies and counts are whole numbers (so patterns tile): `freq=8`, never `8.5`. Caps: fbm 256
  (octaves add finer detail), perlin 256, value_noise 512, waves/tiles 64; E205 names the range (in mm with tile_size).
- Image directions: +x right, +y down (`offset(shift=(0, 0.1))` moves content down, `smear(angle=90)` runs down). `waves`
  peak at 1/8 cycle (`phase=0.125`: on the border), `gradient` at 1/4; see `docs/language.md` "Units and conventions".
- Parameters are numbers, not fields (combine fields instead). Same arguments = same noise: own `seed=` each (W270).
- Most noises have low contrast (fbm sits in 0.35-0.65): follow with `levels` or `auto_levels`.
- `tiles` cell borders sit half a cell in from the image edge (`count=(2, 1)`: u = 0 at x 0.25, v = 0 at y 0.5);
  `align="edge"` puts them on the edge. `uv` covers the whole cell, gap included (no jump in the gap). Plain
  top-to-bottom ramp: `pos = tiles(count=(1, 1), gap=0, bevel=0, align="edge").uv.y` (`gradient` only rises and falls).
  One cell: `t.cell(column, row)` (0 at the top-left with `align="edge"`); several: `t.pick(cells=[(1, 0)], count=3,
  seed=1)`. Courses of different heights: `ashlar(course_var=)`.
- **Boards, timber and welds have nodes**; do not build them from `sin()`, `fract()` or warped `fbm` (oil-spill rings,
  rubbery seams). `b = planks(count=(11, 1), direction="y", joints=False, width_var=0.4)`; `wood_grain(uv=b.uv, id=b.id)`:
  own grain, knots and splits per board; `b.gap` = the dark joint. `weld_seam(panels=(2, 2))`: `height bead toe halo`. Cloth: `weave`, `folded`, `sewn_seam`, `tufted`, `pile`.
- **Old walls**: `m = masonry(count=(8, 20), wear=0.6)` (`style="rubble"`: field stones), not `tiles` plus noise. **Close-up detail
  of any surface**: `d = fine_detail(id=m.id)`, `colour * (0.5 + d.tone)`. **Openings, pillars**: `r = recess(positions=[..], size=(w, h),
  shape="arch")`; `relief=0.01 / tile_size` makes a height unit 1 cm. Own pattern in there: `mix(m.height * 5, b.height * 5 - 25 * r.depth, r.mask)`, `mix_id`. **Dirt, wear**:
  `w = weather(height, id=m.id)`: `grime runs worn drift`. **Paint, plaster coming off**: `p = peel_off(height, id=m.id)`: `gone edge height`. **Loose stones**: `rocks(size=0.05)`. **Sticks, wood chips, litter**: `debris(size=0.1)`. **Layered rock, slate, rust scale**: `broken_plates(size=0.3)`. **Grass**: `plants(habit="grass", count=5000, size=0.08, leaf=0.003, fullness=0.1)`, two layers, a shade per blade (cookbook "A lawn"). **Parts at exact places** (girders, panels, rivet rows, cut-outs, copying an existing texture): `g = layout(units=256, parts="""box 0 0 256 60 h=0.2 ..""")`, cookbook "Riveted girder".
- Up-facing mask from any height: `(h.offset(shift=(0, -d)) - h).levels(0, k)` (snow, dust on ledges; `(0, d)` = undersides).
- Real sizes: `material(..., tile_size=2.0)` (metres across) shows texels and thin strokes in mm; `patina
  units --tile 2 5mm 3cm` turns sizes into widths (`5 mm` = 0.0025), scatter sizes (a radius: half of that) and
  frequencies (every 10 cm on 2 m = `freq=20`). `(2.0, 2.5)`: square texture on 2 m x 2.5 m, lengths down / 2.5.

## Materials: base, layers, height modes
```python
wall  = fbm(freq=3, seed=2).levels(0.3, 0.7)
off   = peel_off(wall, amount=0.35, seed=3)                       # where a coat has come off, in pieces
rock  = surface(albedo="#6b6259", roughness=0.8, height=wall)
paint = surface(albedo="#2f5d3a", roughness=0.45)
material(relief=0.012, base=rock, layers=[
    layer("paint", paint, mask=1 - off.gone, height=add(thickness=0.05)),
])
```
- `surface(...)` sets any of `albedo roughness metallic height emissive opacity`; a layer only touches the
  channels its surface sets. `relief` = how tall one height unit is (fraction of the tile width).
- Layers stack bottom to top. Inside a layer, `below.height` (and `.curvature`, `.ao`, `.albedo`, ...) is
  the stack under it; `mask_of("paint")` / `alpha_of("paint")` read an earlier layer.
- Normals and AO are computed once from the final height; never blend normals.
- Tied to an edge (rising damp, streaks from the top, rust along a bottom edge)? It cannot repeat down:
  `material(..., tile="x")` is a strip (a wall floor to ceiling) that repeats across only; filters, normals and
  AO stop at the top and bottom edge (cookbook "rising damp on a wall strip"). `tile="none"`: a picture for an existing mesh (atlas, trim sheet, cut-outs): all four edges.
- `blend_albedo="multiply"` darkens and keeps the grain and hue under it. The factor is the colour in **linear**,
  hex is sRGB: `#808080` multiplies by 0.22, `#4a4643` by 0.06 (near black, W251); `#e0d8cc` ~0.7, `#cbc4b8` ~0.57,
  `#b0a89f` ~0.4 (strong). Darkening stain (water on wood, damp, dirt film): multiply a light tint, or a normal
  blend of the stain colour at `opacity=0.3`-`0.6`. Greying a colour (damp on green paint): a normal blend of grey
  at partial opacity (multiply cannot remove a hue). A dark deposit that hides the surface: a normal blend.
- `small=True` marks a layer meant to cover little (nails, cracks): no W210 unless it covers nothing at all,
  or its stroke is under one texel at the render size (the hint then says from which size it shows).

Height modes (`H` = height below, `p` = the layer surface's height, 1 if unset, `m` = mask):

| Mode | Use | One line |
|---|---|---|
| `add(thickness=t)` | paint, dust, moss on top | `height=add(thickness=0.05)` |
| `subtract(depth=d)` | carve: pits, scratches, grooves | `height=subtract(depth=0.2)` with `height=scratches(...)` in the surface |
| `height_max(covers=0.3)` | the higher surface shows: soil, mortar, mud, snow, moss, sand fill the gaps until 30 % is hidden. No mask. `level`, `scale` take a map or brush strokes; `ragged` border (water: 0). `follow`: level counts from the softened surface below (sunk pieces get covered); `fillet`: banks up at contacts | `height=height_max(level=-0.02, follow=0.035, fillet=0.1)`; fixed level: `height_max(level=0.3)` |
| `height_min(level, scale, softness)` | press or stamp a shape in | `height=height_min(level=0.2, scale=-0.5)` |
| `height_blend(level, scale, range, softness, covers, ragged)` | soft mask becomes a height-following edge | `height=height_blend(range=0.5, softness=0.05)` |
| `replace(level, scale)` | blend to `level + scale * p` (with no surface height `p` = 1: `level=0.5` gives 1.5) | `height=replace(level=0.5, scale=0)` = a flat 0.5 |
| `keep()` (default) | colour/roughness only, no relief | `height=keep()` |

`level`, `scale`, `thickness`, `depth`, `range`, `softness` are raw stack height units (surface heights, 0..1 for
most patterns; readout `raw lo..hi`). With `level`: `level + scale * p` (`scale=0`: flat); `patina describe height_max`.
- **Flush pieces** (terrazzo chips, inlays): `keep()`, or `replace(level=H, scale=0)` with `H` the height under
  the layer (`patina stats FILE layer:NAME.height`); a slight lip: `add(thickness=0.01)`. **Filled seams** (deck
  caulk, grout): `height_max(level=L, scale=0)`, `L` just under the faces. **A thick coat broken through** (plaster
  over brick): `replace(level=L, scale=0)`, `L` above the brick (`add` prints the joints through). Without `scale=0`
  `p` is added to `L` (1 with no surface height): W233. Named modes: `flush = replace(level=0.51, scale=0)`.
- A value that reads `below` exists once per layer: `patina stats FILE low` shows each as `low@LAYER`.

Masks that read the stack (the idioms), in a full material:
```python
edges = curvature(below.height, radius=0.006, strength=40).convex   # edge wear
dirt  = 1 - cavity(below.height, radius=0.012, strength=25)          # dirt in creases
stones   = worley(scale=6, seed=8)
per_cell = tile_random(stones.id).value                              # one value per cell
material(relief=0.012, base=rock, layers=[
    layer("paint", paint, mask=1 - edges.smoothstep(0.3, 0.5), height=add(thickness=0.05)),
    layer("rust", surface(albedo="#6b3214", roughness=0.9),
          mask=(1 - mask_of("paint")).blur(0.008), height=subtract(depth=0.1)),  # spreads from chips
    layer("dirt", surface(albedo="#8a7a60"), mask=dirt.levels(0.05, 0.45) * per_cell, blend_albedo="multiply"),
])
```
Dirt on bare metal: metal stays bright (sRGB 120+); dirt is a light multiply film (no metallic) or thick
non-metal dirt with a hard mask. Soft mask on `metallic=0` = in-between metal (W240); dark multiply = W250.
```python
plates = tiles(count=(2, 2), gap=0.01, bevel=0.02)
steel  = surface(albedo="#a9abae", metallic=1, roughness=0.35, height=plates.height + 0.05 * fbm(freq=16, seed=1))
film   = surface(albedo="#d6cfc4", roughness=0.6)                 # factor ~0.65: dulls, metal stays metal
caked  = surface(albedo="#5a4e42", metallic=0, roughness=0.95)    # thick dirt is not metal
creases = 1 - cavity(below.height, radius=0.01, strength=25)
material(relief=0.01, base=steel, layers=[
    layer("film", film, mask=fbm(freq=6, seed=2).levels(0.35, 0.65), blend_albedo="multiply"),
    layer("caked", caked, mask=(creases + 0.2 * fbm(freq=48, seed=3)).smoothstep(0.55, 0.58),
          height=add(thickness=0.01)),
])
```
`cavity` radius against the feature: about a quarter of a dent's radius catches only creases and the deepest
part; a radius near the dent size darkens whole dents (discs).

## Scanned surfaces: `scan("Set_Name")`
`b = scan("Brick_Modern_vhjmeaf")` (sets: `patina describe scan`): a surface in real units, use `relief=b.relief`;
heights in cm (`add(thickness=2)` = 2 cm of snow); masks `b.height/.albedo/.roughness/.ao/.normal_y` (`0 - b.normal_y`
faces up on a wall). Renders stay in `out/` (licensed data). More: docs/language.md "Scanned surfaces".
