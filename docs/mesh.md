# Meshes: asset recipes and the Blender worker

An asset recipe (`*.asset`) describes a prop as named parts. Patina compiles it to a mesh record, builds the
geometry in a headless Blender worker, and returns the **frozen mesh**: the exact triangles every later stage
(UV atlas, bakes, textures, USD export) uses. Units are metres, right-handed, +Z up.

```
patina check  tests/recipes_assets/barrel.asset          # names, types, ranges; no Blender
patina mesh   tests/recipes_assets/barrel.asset          # build and print a summary
patina mesh   tests/recipes_assets/barrel.asset --json -o out/barrel.npz
```

`patina mesh` prints triangles, triangles per part and per material, bounds, sharp edges (convex, concave,
groups) and whether the mesh is closed:

```
built tests/recipes_assets/barrel.asset in 521 ms (Blender 5.2.6 LTS)
triangles  2784  (vertices 2354)
parts      staves 1248, band_low 384, band_mid1 384, band_mid2 384, band_top 384
materials  wood 1248, steel 1536
bounds     min (-0.3000, -0.3000, 0.0000)  max (0.3000, 0.3000, 0.8500)
size       0.6000 x 0.6000 x 0.8500 m
sharp      960 edges (912 convex, 48 concave) in 20 groups, edge angle 20 degrees
manifold   yes (every edge has two triangles)
```

Options: `--json` (summary and diagnostics as JSON), `-o FILE.npz` (write the frozen mesh), `--no-cache`
(always rebuild), `--allow-blender-version` (use a Blender other than the pinned 5.2 LTS). The command also
takes an asset IR document (`.json` with `"kind": "asset"`).

Bakes (`patina bake`: AO, edge distance), the capture ghost with `align_to`, and the 3D contact sheet
(`patina sheet FILE.asset --mode ...`) are in [mesh-bake.md](mesh-bake.md).

## The language

Every operation with its signature, units and one line: [asset-ops.md](asset-ops.md) (generated; also
`patina ops` and the MCP tool `list_ops`). Same syntax and rules as texture recipes ([language.md](language.md)): assignments, calls with keyword
arguments, arithmetic on numbers, tuples, lists, strings and `def` with one `return`. No loops,
conditionals or imports.

### Profiles (`Profile2D`)

2D outlines for `extrude`, `sweep` and `lathe`. They are computed when the recipe compiles, so the IR holds
the points.

| Function | Result |
|---|---|
| `rect(size, center=(0, 0))` | closed rectangle |
| `rounded_rect(size, r, center=(0, 0), segments=4)` | closed, `segments` per quarter circle; `r` up to half the smaller side |
| `circle(r, segments=32, center=(0, 0))` | closed polygon |
| `polygon(points)` | closed; any winding (patina makes it counter-clockwise); concave is fine |
| `polyline(points)` | open; for `lathe` only |

### Paths (for `sweep`)

A path is a list of `(x, y, z)` points. `+` joins two lists (a join point given twice is kept once), and
`spiral(r0, r1, turns, center=(0, 0, 0), plane="xz", start=0, rise=0, segments=24)` computes one: a flat spiral
from radius `r0` to `r1` over `turns` in `plane` (angle `start` 0 on the plane's first axis, counting towards its
second: in `"xz"` from +X towards +Z), with `rise` metres of climb along the third axis for a helix;
`segments` points per turn. An arc is `turns=0.25`. A bench leg ending in a scroll:

```python
leg = sweep(rect((0.012, 0.04)),
            [(0, 0, 0.8), (0, 0, 0.2)] + spiral(0.06, 0.012, 1.25, center=(0.06, 0, 0.2), start=180, plane="xz"),
            material="iron")
```

### Parts (`Part`)

| Function | Notes |
|---|---|
| `box(size=(1, 1, 1), anchor="center", bevel=0, segments=2, material=, name=)` | `bevel` rounds every edge (metres), `segments` per bevel |
| `cylinder(radius=0.5, height=1, segments=32, anchor="bottom_center", bevel=0, bevel_segments=2, material=, name=)` | axis along Z |
| `sphere(radius=0.5, segments=32, rings=16, anchor="center", material=, name=)` | poles on Z |
| `plane(size=(1, 1), anchor="center", material=, name=)` | one quad facing +Z (open: W411) |
| `lathe(profile, segments=32, angle=360, material=, name=)` | profile points are (radius, height); points with radius 0 lie on the axis and close the shape there; a closed profile makes a ring; `angle` below 360 leaves both cut ends open (W411), see "Recipes for common shapes" |
| `extrude(profile, depth, material=, name=)` | closed profile in XY, extruded from z = 0 to z = depth |
| `sweep(profile, path, fillet=0, fillet_segments=4, material=, name=)` | closed profile along a 3D polyline, mitred at corners; `fillet` rounds the path's corners (metres) |
| `bevel(shape, width, segments=2, angle=30, name=)` | bevels every edge sharper than `angle` degrees |
| `subdivide(shape, levels=1, smooth=True, name=)` | Catmull-Clark (`smooth=False`: plain split) |
| `boolean(a, b, operation="difference", solver="manifold", name=)` | `union`, `difference`, `intersect`; Blender's Manifold solver by default (`exact`, `float` also exist); both shapes must be closed |

- **Anchors** (`anchor=`): `center`, `bottom_center`, `top_center`, `min_corner`. The anchor is the part's
  local origin: transforms happen about it.
- **Materials** (`material="paint"`): a material slot name per primitive; parts without one use
  `"default"`. Faces made by a boolean keep the material of the shape they came from. A `difference` or
  `intersect` cutter without its own `material=` takes the material of the shape it cuts when that shape
  has one slot, so the walls of a hole or recess match it; when the cut shape has several slots the cutter
  stays `"default"` and W416 says so (give the cutter a material).
- **Transforms**: `.at(x, y, z)`, `.rotate(x, y, z)` and `.scale(s)` or `.scale(x, y, z)` make one
  transform about the anchor, always applied as scale, then rotate, then move, whatever order they are
  written in; each appears at most once per part (E408). `.at` puts the anchor at (x, y, z).
  `.rotate(x, y, z)` turns about world X, then world Y, then world Z (extrinsic XYZ, Blender's XYZ Euler),
  counter-clockwise looking down each axis: `rotate(90, 0, 0)` turns +Z to -Y, `rotate(0, 90, 0)` turns +Z
  to +X, `rotate(0, 0, 90)` turns +X to +Y. Rotations by multiples of 90 degrees are exact.
- **Copies**: `.array(count, step=(x, y, z))`, `.radial(count, axis="z", center=(0, 0, 0), step=360 / count)`
  and `.mirror("x", center=(0, 0, 0))` apply after the transform, in world coordinates, in call order
  (so `.array(...).at(...)` is the same as `.at(...).array(...)`). `array` keeps the original plus
  `count - 1` copies, each `step` further. `radial` keeps the original plus `count - 1` copies turned by
  `step` degrees each about the line along `axis` through `center` (bolts round a flange:
  `bolt.at(0.2, 0, 0.05).radial(8)`; off the origin: `.radial(6, center=(1, 0, 0))`). `mirror` adds a
  mirrored copy of everything so far per axis letter, about the plane through `center`: `"x"` gives 2
  pieces, `"xy"` 4 (the 4th is the point mirror in x and y), `"xyz"` 8.
- **Origins of the other shapes**: `extrude` and `lathe` have no anchor: their origin is the profile's
  (0, 0) (for lathe the axis at height 0), and `boolean`, `bevel` and `subdivide` keep the coordinates of
  their inputs (the origin is the world origin), so a transform on them turns and moves about (0, 0, 0).
  A side profile drawn in (x, z) and stood up: `extrude(p, depth=d).rotate(90, 0, 0)` puts profile y on +Z
  and the depth on -Y (y from -d to 0). `lathe(circle(r, center=(R, 0)))` is a torus (ring radius R, tube
  radius r).
- Transforms return a new part; `b = a.at(1, 0, 0)` leaves `a` unchanged.

### Recipes for common shapes

- **Sweep frame** (measured in Blender): profile x goes along the world axis least aligned with the path's
  first segment, made square to it (ties: X, then Y, then Z); profile y is the first direction crossed with it.
  Path along +X: profile x on +Y, y on +Z. Along +Y: x on +X, y on -Z. Along +Z: x on +X, y on +Y. A path in
  the XZ plane puts profile x across the plane (+Y) unless its first segment is exactly vertical; then x lies
  in the plane (+X) and y across it, as in the bench leg above (12 mm in the plane, 40 mm wide on Y). The frame
  follows the path without twist; corners are mitred (`fillet` rounds them).
- **Closed segments around an axis** (barrel staves, sectors): a partial `lathe(angle=...)` is open at both
  cut ends, so intersect a full lathe ring with a radial array of extruded wedges:

  ```python
  ring   = lathe(polygon([(0.27, 0), (0.30, 0), (0.30, 0.8), (0.27, 0.8)]), segments=96, material="wood")
  sector = extrude(polygon([(0, 0), (0.4, -0.06), (0.4, 0.06)]), depth=0.9).at(0, 0, -0.05)
  staves = boolean(ring, sector.radial(20), "intersect")   # 20 closed staves, gaps of about 4 mm
  ```

  The gap at radius r is `2 pi r / count - 2 x half-width x r / wedge length`. Put the ring first so the
  wedges take its material.
- **Dents**: texture height under about a centimetre barely reads on a half-metre prop; subtract a sphere that
  just breaks the surface: `boolean(drum, sphere(radius=0.13, segments=48, rings=24).at(0.40, 0, 0.5))` is a
  1 cm dent in a drum of radius 0.279 m.

### The mesh (`Mesh`)

```python
prop = mesh(parts=[body, lid, ribs, latch],
            uv=atlas(resolution=2048, texel_density=1024, padding=8),
            bake=["ao", "edge_convex", "edge_concave"],
            edge_angle=20, ao_distance=0.2, ao_samples=128, edge_max=0.05)
```

- **Part names**: `name="..."` on the part, else the variable name when the list item is a bare name, else
  E404. Names are unique (E405) and made of letters, digits and `_` (E406).
- `edge_angle` (degrees, default 20): an edge whose two triangles' normals differ by at least this is
  sharp: normals split there, and it goes into the sharp-edge list.
- `uv` and `bake` are recorded for the next stages (atlas, bakes). `bake` takes `ao`, `edge_convex`,
  `edge_concave`; `position`, `normal_ws`, `part_id`, `material_id`, `island_id`, `piece_id` and `coverage`
  always exist.
  `atlas(resolution=2048, texel_density=None, padding=8)`: without `texel_density` the pack uses the largest
  density that fits (E432 when a given density does not fit).
- `ao_distance` (metres, default 0.2), `ao_samples` (default 128) and `edge_max` (metres, default 0.05)
  set the bakes ([mesh-bake.md](mesh-bake.md)).
- `hidden="drop"` takes away faces that cannot be seen from any side, before the atlas is made, so that the visible surface gets its place.
  `lighter=0.0005` takes away triangles as long as the surface moves by about so many metres (single spots up to three times that). `keep=["door"]` names parts that stay whole: whatever
  moves or gets uncovered, because the insides of closed things are otherwise gone. `lighter` needs meshoptimizer (W424). The bakes see the mesh as it is afterwards.
- `capture("file.usda", prim=..., profile="remix:fallout4")` and `align_to(ghost, anchor="bottom_center")`
  load the game mesh this asset replaces and move the mesh onto it ([mesh-bake.md](mesh-bake.md)).
- `prop.part_mask("lid")` and `prop.material_mask("steel")` select by part or material slot (binary,
  aliased in v1). An unknown name is E401 / E403 and the hint lists the valid names.
- One `mesh(...)` per asset, at the top level (E409).

### The texture half

`material(...)` in an asset paints the mesh's atlas (an atlas material, internals 4.4). The language is the
`.pat` language plus the mesh maps, 3D noise and triplanar:

```python
grunge = fbm3d(prop.position, scale=3, octaves=6, seed=2)          # cycles per metre, seamless
paint  = triplanar("tiles/olive_paint.pat", prop.position, prop.normal_ws, scale=0.5)
steel  = triplanar("tiles/bare_steel.pat",  prop.position, prop.normal_ws, scale=0.5)
edge   = prop.edge_convex.levels(0.0, 0.012).invert()              # metres from a convex edge
material(base=paint, layers=[
    layer("edge_wear", steel, mask=edge.smoothstep(0.6, 0.7), height=subtract(depth=0.0002)),
    layer("dirt", surface(albedo="#2b241c", roughness=0.95), mask=(1 - prop.ao).levels(0.3, 0.8)),
])
```

- **Mesh maps**: `prop.position` and `prop.normal_ws` (Vec3, metres and world normal), `prop.ao`,
  `prop.edge_convex`, `prop.edge_concave` (Gray; edges are distances in metres), `prop.part_id`,
  `prop.material_id`, `prop.island_id`, `prop.piece_id`, `prop.coverage`, `prop.part_mask(name)`,
  `prop.material_mask(name)`, `prop.angle(axis="z", center=(0, 0, 0))`, `prop.radius(axis="z", center=...)`.
- **One value per copy**: `prop.piece_id` numbers the connected pieces of geometry within each part (vertices
  welded by position), so every `.array` / `.radial` / `.mirror` copy that touches no other copy is its own
  piece, and so is each stave left by a boolean. `tile_random(prop.piece_id).value` (or `seed=`) gives one
  random value per piece: a tone per slat, per stave, per bolt. Copies that touch merge into one piece; then
  `tile_random(prop.island_id).value` (one value per UV island) or a position band is the fallback.
- **Around an axis**: `prop.angle(axis="z", center=(0, 0, 0))` is degrees 0 to 360 counter-clockwise looking
  down the axis (0 on +x for `"z"`, on +y for `"x"`, on +z for `"y"`); `prop.radius(...)` is metres from the
  axis. A sector of a lathe or `.radial` part: `prop.angle().smoothstep(80, 85) * (1 - prop.angle().smoothstep(95,
  100))`; a ring: `prop.radius().smoothstep(0.12, 0.125)`. The angle jumps from 360 to 0 on the +x side.
- **3D noise**: `fbm3d(position, scale, octaves, gain, mode, seed)` and `worley3d(position, scale, jitter,
  ...)`. They run straight across UV cuts. 2D generators (`perlin`, `fbm`, `tiles`, ...) still work but
  follow the UV islands and show seams: W310.
- **Cracks**: `cracks3d(position, normal, scale, jitter, seed)`: `far` is the distance to the nearest crack along the
  surface in cell widths, so `far / scale` is metres and a line keeps its width everywhere; `id` is one gray per piece.
  Bend the position with `fbm3d` first, else the cracks are straight.
- **Scratches**: `scratches3d(position, normal, density, length, width, depth, direction, spread,
  bundle_size, bundle_width, fan, breakup, taper, seed)`: hairlines and scuff bundles measured on the
  surface (density in strokes per square metre, lengths and widths in metres), continuous across UV
  cuts. `direction` is a world vector projected onto each face (random where the face looks along it),
  `spread` the random turn in degrees. A width under one texel at the atlas's texels per metre renders as a
  fainter line, so a threshold above that removes it: a layer that then covers almost nothing gets W210 with
  the cause and the atlas size from which the strokes are a full texel (`stats` adds the same as a note).
  Likewise an `fbm3d` / `worley3d` / `cracks3d` whose first octave or cell is under about 2 texels (4 for `ridged` /
  `turbulence` crests) is W311, and `stats` notes octaves finer than 2 texels. Use `out` as a mask, `id` for a
  per-stroke variation:

  ```python
  s = scratches3d(prop.position, prop.normal_ws, density=300, length=(0.03, 0.15), width=0.0008, seed=4)
  layer("scratches", surface(albedo="#b8a58c", roughness=0.3), mask=s.smoothstep(0.1, 0.4),
        height=subtract(depth=0.00005))
  ```
- **Chipped paint as bites, not a band**: `edge_convex` plus noise, thresholded, gives an even rim along every
  edge. Chips that look knocked off come one per `worley3d` cell: the edge decides how far a chip may reach, an
  exposure mask (corners, handles) and a slow noise (runs) decide where, and `cells.f1` rounds each bite.
  [examples/assets/chipped_paint.asset](../examples/assets/chipped_paint.asset) has the whole idiom:

  ```python
  reach = prop.edge_convex.levels(0.0, 0.015).invert()          # 1 on the edge, 0 at 15 mm
  cells = worley3d(prop.position, scale=60, seed=12)             # ~17 mm cells, one bite each
  field = reach * expose * (0.3 + 0.7 * runs) * cells.id.smoothstep(0.30, 0.36) * 1.6 \
          - cells.f1 * 0.9 + ragged * 0.25
  chip  = field.smoothstep(0.10, 0.13)
  ```

  For a box, a corner is near the x, y *and* z extremes at once (`cx * cy * cz`); a product of two marks
  whole edges, since one factor is 1 over a whole face. Squaring `expose` leaves plain edges a few small bites.
  Check it with a close-up: `asset_sheet(..., focus=[x0, y0, z0, x1, y1, z1], size=2048)`.
- **`triplanar(path, position, normal, scale=1, sharpness=4)`**: a tiling `.pat` recipe (path relative to
  the asset) projected along the three world axes, `scale` metres per tile, blended by the normal. It
  returns a surface (albedo, roughness, metallic, height in metres). The tile is rendered once at the next
  power of two at or above `scale` times the atlas density (at most 2048). A missing or broken tile is E304, reported by `patina check` / `check_asset` (it compiles the tile).
- **Lengths and heights are metres**: `blur(radius=0.002)`, `subtract(depth=0.0002)`. `relief` is E301;
  `wrap` is always `False` in an asset (the compiler sets it; `wrap=True` is E302).
- **Filters never cross UV islands** and never wrap around the atlas. On islands narrower than a filter's
  radius (bevel strips) the filter only sees the strip: W330. `mirror`, `rotate90`, `repeat`, `offset`
  and `normal_from_height` have no meaning on an atlas: E303.
- **The normal** is tangent space in the runtime's own per-triangle frame (genTangSpace), so it decodes
  right on sheared, mirrored and rotated islands. Every channel's gutter is filled from the nearest island.
- `export(...)` compiles into the IR's `export` record: the defaults of `patina export FILE.asset`
  ([asset-export.md](asset-export.md)).

### Rendering the texture half

```
patina render tests/recipes_assets/ammo_crate.asset              # PNGs in ammo_crate.render/
patina render ammo_crate.asset --size 1024 -o out/crate --json   # smaller atlas, machine-readable
patina sheet ammo_crate.asset --mode material                    # lit 3D views of the textured mesh
```

`patina render FILE.asset` builds, packs and bakes the mesh (cached), evaluates the material at the atlas
resolution (`--size` overrides it) and writes `<name>.<channel>.png` for albedo, roughness, metallic,
height, normal (`0.5 + 0.5 n`, DirectX) and ao. It prints the height range in millimetres, the layer
summary and the **seam check**: for every UV cut, the difference across the cut divided by the
difference within one texel, per channel. About 1 is seamless; a 2D noise laid over the atlas scores 30
or more. Colour steps on hard creases (AO dirt, a triplanar face change) are real and score higher. A
channel that is one plain value inside the islands has no change within a texel to divide by: it reads
`flat`, with the step at the cuts if there is one (`metallic flat, step 1 at cuts` for a per-face
material change); JSON `flat_step`.
`--no-cache` rebuilds and rebakes.
A second line repeats the check on the cuts across smooth surfaces only (no crease sharper than the mesh's
`edge_angle`), where about 1 is required; when every cut lies on a crease it says so. Finished examples:
[asset-library.md](asset-library.md).

## IR

An asset compiles to an IR document with `"kind": "asset"`, `"wrap": false`, the atlas material's `nodes`
(with `mesh_map`, `triplanar_source` and `triplanar_sample` records, internals 4.4), its `outputs` and
`names`, and a `mesh` record:

```json
{"edge_angle": 20.0, "uv": {"resolution": 2048, "texel_density": 2048.0, "padding": 8},
 "bake": ["ao", "edge_convex", "edge_concave"],
 "parts": [{"name": "lid", "shape": {"op": "box",
            "args": {"size": [0.606, 0.306, 0.07], "anchor": "bottom_center", "bevel": 0.004, "segments": 2},
            "material": "paint", "xf": {"at": [0.0, 0.0, 0.21]}}}]}
```

Every argument is written out with its default. Shapes nest through `inputs` (bevel, subdivide: one;
boolean: two). The worker receives `{"edge_angle", "parts"}`; its canonical hash (internals 1.4) is the mesh
cache key's subgraph, so `uv` and `bake` changes do not rebuild the mesh.

## The frozen mesh

The `.npz` written by `patina mesh -o` (and stored in the cache) holds the arrays of internals section 6 by
name, plus `header`, a 0-d string array with the JSON header (`np.load(path, allow_pickle=False)` reads it):

| Array | dtype, shape | Meaning |
|---|---|---|
| `position`, `normal` | float32 V x 3 | split vertices: one per (vertex, corner normal) |
| `triangles` | uint32 T x 3 | counter-clockwise seen from outside |
| `tri_part`, `tri_material` | uint32 T | indices into `header.parts` / `header.materials` |
| `sharp_segments` | float32 E x 6 | sharp edge endpoints |
| `sharp_convex` | uint32 E | 1 convex, 0 concave |
| `sharp_part` | uint32 E | part of the edge |
| `sharp_normals` | float32 E x 6 | the two triangle normals |
| `sharp_group` | uint32 E | edges of one feature line share an id: the rails of a bevel strip, and edges that run on through a vertex turning less than 30 degrees (a lathe rim) |

Header keys: `frozen_mesh` (format version, 1), `units`, `up`, `handedness`, `winding`, `edge_angle_deg`,
`counts` (`V`, `T`, `E`), `parts`, `materials`, `blender` (version string) and `stats` (`manifold`,
`boundary_edges`, `nonmanifold_edges`, `degenerate_triangles`, `sharp_groups`, `source_vertices`).

## Determinism

The crate and the barrel build bit-identically on the pinned Blender: twice in one worker and again in a
fresh one. `tests/data/mesh_goldens.json` pins the sha256 of every array and the summary; a change in Blender,
the worker or the recipe compiler that moves one byte fails `tests/test_mesh_ops.py::test_determinism_goldens`.
Rewrite the goldens on purpose with `PATINA_UPDATE_GOLDENS=1` and say why in the commit.

## The worker

`patina/mesh/blender_worker/worker.py` (GPL-3.0; it imports `bpy`) runs inside the pinned Blender 5.2.6 LTS:

```
blender --background --factory-startup --python-exit-code 1 --python worker.py -- \
    --socket $XDG_RUNTIME_DIR/patina-<pid>-<hex>.sock --jobs-root <cache>/v1/jobs --parent-pid <pid>
```

- **Protocol** (internals 5): one Unix socket in `$XDG_RUNTIME_DIR` (mode 0600), 4-byte big-endian length
  plus UTF-8 JSON, arrays as `.npy` files in a job folder (float32 values, uint32 indices and ids).
- **Fixed op table**: `ping`, `version`, `reset`, `build`, `build_bevel_box` (one bevelled box),
  `bake_ao` and `read_usd_mesh` ([mesh-bake.md](mesh-bake.md)), `shutdown`. Nothing in a request is ever run as code. Debug ops (`debug_raise`, `debug_exit`,
  `debug_sleep`) exist only when the worker is started with `--debug-ops` (tests).
- **Isolation**: every op except `ping`/`version`/`shutdown` starts from an empty scene (the default Cube,
  Light and Camera are removed too) and leaves an empty scene behind, also after an error.
- **Geometry**: bmesh and the data API; booleans and subdivision through modifiers evaluated with the
  depsgraph (`new_from_object`). No `bpy.ops` except `bpy.ops.object.bake` in `bake_ao` (baking has no
  data-API route).
- **Lifetime**: the worker exits when its parent dies (`PR_SET_PDEATHSIG` plus a 0.25 s parent-pid poll)
  and removes its socket. A crash, a closed socket or an op timeout during a call is error E504; the client
  stops the worker by PID and the next call starts a fresh one. A worker found dead between calls is
  replaced without an error.
- **Version pin**: the worker exits with code 3 unless Blender is 5.2.x; `--allow-blender-version`
  overrides (E412 otherwise). The full version string is part of every mesh cache key.
- **Client** (`patina/mesh/client.py`, Apache-2.0): `Worker()` is a cold worker for one CLI call
  (`with Worker() as w: ...`); `warm_worker()` is one shared worker for long-lived processes such as the MCP
  server, closed at exit. Blender is found through `$PATINA_BLENDER`, else `toolchain/blender/blender` in
  the repo or a parent folder (a worktree finds the main repo's toolchain).
- **Cache** (internals 7): `$PATINA_CACHE_DIR` (default `$XDG_CACHE_HOME/patina`) `/v1/mesh/<key>/`
  holds `meta.json` and `mesh.npz`. A hit does not start Blender. The worker log is in `v1/logs/`, job
  folders in `v1/jobs/` (deleted once loaded). Without a writable cache the build still works (W530).

Warm timings on this machine: crate 5-7 ms, barrel 16-18 ms per build; spawn to ready 0.35 s.

## Tangents

A `.asset` has one atlas, and its normal map is baked in the frame that RTX Remix builds. The GLB gets a map of its own in the MikkTSpace frame
([asset-export.md](asset-export.md), "The GLB"); `patina.mesh.lean.tangents` makes the frames as Blender does.

`patina export FILE.asset --lods 3` writes lighter GLBs for far away ([asset-export.md](asset-export.md#levels-of-detail)).

## Diagnostics

E401 unknown part name, E402 boolean failed, E403 unknown material name, E404 part has no name, E405 duplicate
part name, E406 bad name, E407 bad profile, E408 transform given twice, E409 bad or missing mesh, E410 unknown
or missing mesh map, E411 geometry op failed, E412 wrong Blender version, E413 worker cannot start, E504
worker crashed; W410 over the triangle budget (50 000; `--budget`), W411 mesh not closed, W412 triangles without area, W421 many thin
triangles, W422 much hidden surface, W423 corners that are not shared. The report behind them is `patina/mesh/report.py`, the same for shapes, props and models.
Bakes and ghosts: E414-E416, W413-W415 ([mesh-bake.md](mesh-bake.md)). Details: [diagnostics.md](diagnostics.md). E430-E449 and W430-W449 belong to the UV atlas stage.
