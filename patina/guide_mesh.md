# patina guide mesh: props (`.asset`)

## Finished models: fences, gratings, plants
Before you build such a thing out of shapes, look at `patina ops --group model` (`list_ops(group="model")`): builders that make the whole thing, down to the last wire or leaf, with
their own textures and no Blender. The page `patina gui FILE.asset` shows it live.
```python
fence = chain_link(width=3, height=1.8, tear=0.35, barbed=3)      # metres; every setting has a range: docs/models.md
model([fence, fence.at(3.05, 0, 0)])                              # .at .rotate .scale .array .radial .mirror as with parts
```
Then `patina look FILE.asset` after every save (front, back, close-ups; `--at X,Y,Z` in metres), `patina mesh` for size and triangles, `patina export` for glTF and Remix. A recipe has
either `model([...])` or `mesh([...])`. Another texture for one piece: `model([fence], looks=[("fence_wire", "my_wire.pat")])`.

## Mesh assets: the workflow
`list_ops()` (`patina ops`) lists every part, profile, method, mesh map and 3D noise, with units (metres, degrees,
+Z up). Pass the recipe text or a `.asset` path every call; with text, give `base_dir` (where `triplanar(...)` and
`capture(...)` paths start) or use absolute paths.

| Step | Tool (CLI) | Look at |
|---|---|---|
| 1 | `check_asset(recipe)` (`patina check`) | every error; `mesh_builds: true` means only the texture half is wrong |
| 2 | `build_mesh(recipe)` (`patina mesh`) | size in metres against the brief, triangles (budget 50k), parts and materials, `manifold`, UV `utilisation` (0.5+ is good), `overlap_texels` 0 |
| 3 | `asset_sheet(recipe, mode="clay")` (`patina sheet`) | the shape from six views; `parts`, `wire`, `uv_checker` (even checker = even texel density), `figure=True` for scale |
| 4 | `asset_sheet(recipe, mode="textured", texture="ao")` | the bakes: AO dark only in real creases, `edge_convex` black on the edges you expect to wear |
| 5 | `asset_sheet(recipe, mode="material", size=512)` | the material on the mesh: wear on edges, dirt in creases, no seams across faces; `focus="part"` for a close-up |
| 5b | `stats(recipe)` / `stats(recipe, targets=["layer:rust.mask", "grime"], parts=["lid"], materials=["paint"])` (`patina stats FILE.asset --parts lid`) | numbers only, no image: channel ranges, layer covers / visible, seams; tune a mask's coverage here before the next sheet |
| 6 | `render_asset(recipe)` (`patina render`) | each channel's range, layer coverage, seam ratios (about 1 seamless, 30+ a 2D noise) |
| 7 | `export_asset(recipe, out_dir, format="usda+glb")` (`patina export`) | the file list; `replaces` = the captured `mesh_<16 hex>` |
| 7b | `patina check FOLDER` | only for USD files you write yourself (a room of several exports): Remix reads hex digits after `mat_` as an ID, so `mat_dyno_floor` and `mat_dyno_wall` become one material; begin with a letter after F: `mat_room_dyno_floor` |

- Edit one thing and repeat from the step it affects (geometry: 2-3; material: 5-6). `size=512` is quick; the
  export uses the atlas resolution. `memory:` says the largest size that fits; without `size=`
  a sheet or render that would not fit drops to half (W418); E505: an explicit size is too big. A/B:
  `asset_sheet(..., against="prop_v1.asset")` (copy the recipe before each edit).
- The server keeps Blender, built meshes and UV packs (repeat calls are fast); full PNGs at the JSON's paths.

Common asset errors:

| Code | What happened | Fix |
|---|---|---|
| E202 / E205 | unknown parameter / value out of range (`bevel` over half a side) | `list_ops(group="part")` shows signatures and units |
| E401 / E403 | `part_mask` / `material_mask` names no part or slot | the hint lists the names; parts are named by variable or `name=` |
| E404 / E405 | a part has no name / two parts share one | assign each part to a variable, or `name="..."` |
| E408 | `.at`, `.rotate` or `.scale` twice on one part | one of each per part (always applied scale, rotate, move); `.array` / `.radial` / `.mirror` for copies |
| E410 | `prop.ao` (or an edge map) without the bake | add it to `mesh(bake=[...])` |
| E402 / E411 | Blender could not build a shape (boolean of open shapes) | booleans need closed shapes that overlap |
| E304 | triplanar tile not found, or it does not compile (`check_asset` compiles it; the message quotes the tile's errors) | `base_dir`, or an absolute path (a preset's path from `list_presets`); fix the tile with `check` |
| E432 | UV islands do not fit at the given `texel_density` | lower it or raise `atlas(resolution=...)` |
| W410 / W411 | over the triangle budget / mesh not closed | fewer segments (`patina mesh --budget hero` for something seen from near); fine for a plane, but AO and booleans expect closed parts |
| W421 / W422 / W423 | many thin triangles / surface that never shows, but takes its share of the atlas / corners that nobody shares | fewer cuts through each other; leave away faces inside other parts; smooth shading on round things |
| W416 | a boolean cutter has no material and the cut shape has several slots | give the cutter `material=`; with one slot it takes that one |
| W417 | a part's facets turn more than `edge_angle`: it looks faceted and edge wear covers all of it | more segments (the hint says how many) or a larger `mesh(edge_angle=...)` |
| W420 | UV overlap | a patina bug; report it |
| E413 | no Blender | the server needs the pinned Blender (`scripts/fetch_toolchain.sh blender`) |

## Mesh assets (`.asset`): texturing the atlas
An asset recipe builds a mesh (`docs/mesh.md`), then paints its UV atlas with the same language.
```python
body = box(size=(0.6, 0.3, 0.2), anchor="bottom_center", bevel=0.004, material="paint")
prop = mesh(parts=[body], uv=atlas(resolution=1024, padding=8), bake=["ao", "edge_convex"])
grime = fbm3d(prop.position, scale=3, octaves=5, seed=2)            # cycles per metre, no seams
paint = triplanar("tiles/olive_paint.pat", prop.position, prop.normal_ws, scale=0.5)
edge  = prop.edge_convex.levels(0.0, 0.01).invert()                 # metres from a convex edge
material(base=paint, layers=[
    layer("wear", surface(albedo="#8a8a86", roughness=0.35, metallic=1.0),
          mask=(edge * 0.8 + grime.levels(0.3, 0.7) * 0.3).smoothstep(0.6, 0.66),
          height=subtract(depth=0.0002)),
    layer("dirt", surface(albedo="#2b241c", roughness=0.95), mask=(1 - prop.ao).levels(0.3, 0.8)),
])
```
- Patterns: `fbm3d` / `worley3d` on `prop.position`, or `triplanar("tile.pat", ...)` for repeating
  detail from a tiling recipe. 2D noises (`fbm`, `perlin`, `tiles`) follow the UV islands and seam (W310).
- Cracks: `cracks3d(prop.position, prop.normal_ws, scale=200).far / 200`, metres to the nearest one, along the surface
- Scratches: `scratches3d(prop.position, prop.normal_ws, density=300, length=(0.03, 0.15), width=0.0008)`
  (per m2, metres; `direction=(0, 0, 1)` runs down walls); not 2D `scratches` (W310). Under a texel: W210 / W311.
- Ready wear: `prop.edge_wear(amount=0.4, width=0.002)`, `.dirt(width=0.006)`, `.dust()`, `.streaks(length=0.05)`; the maps under them need no bake: `prop.curvature(0.004)`, `.ambient_occlusion(0.05)`, `.thickness(0.02)`.
- Mesh masks: `prop.ao`, `prop.edge_convex`/`.edge_concave` (metres), `prop.part_mask("lid")`, `.material_mask("steel")`;
  one value per `.array`/`.radial` copy `tile_random(prop.piece_id).value`; round parts `prop.angle(axis="z")` (deg),
  `prop.radius()` (m); `prop.position.z` (metres up), `prop.normal_ws.z` (1 on tops). `smoothstep`/`levels` take
  metres: `prop.position.z.smoothstep(-0.05, 0.08)`.
- Streaks: `fbm3d(vec3(p.x, p.y, p.z * 0.08), scale=40)` (p = `prop.position`) runs 12x longer down than across; it blotches on tops: `* (1 - abs(prop.normal_ws.z).smoothstep(0.5, 0.8))`.
- Chunky chips, not an even edge band: one `worley3d` cell per bite, clustered at corners:
  `examples/assets/chipped_paint.asset`. Geometry tips (dents, staves, sweep frame, spiral): describe_node.
- Metres (`depth=0.0002` = 0.2 mm). No `relief` (E301), `wrap` (E302), `mirror`/`repeat`/`offset`/`rotate90`/`normal_from_height` (E303) on an atlas.

## Reading the asset sheet
- Panels: front (-Y), right (+X), back (+Y), top (+Z) flat, then two 3/4 views; gizmo X red, Y green, Z blue;
  grid 0.1 m squares, 1 m lines. `material_normals` shows only the normal map. `focus="lid"` (all its copies)
  or `focus=[x0, y0, z0, x1, y1, z1]` (metres; cut faces grey) fills the views; line 1 gives px per mm.
- Readout: triangles (budget 50k), parts, slots, bounds; `UV atlas` utilisation (0.5+), worst island density
  (x1 even, W320), overlap 0; `AO` mean; `edges` share near convex/concave edges (high convex: W417);
  material size, height in mm, `memory:` (largest size that fits, W418 when it dropped).
- Layers: `covers` = mean alpha (0.5 everywhere is 50 %; `stats` adds `any`, `over half`), `visible` = not overwritten.
- `seams`: ~1 seamless, 2-6 on creases fine (AO, triplanar), 30+ a 2D noise; on smooth cuts well above 1 is real.
