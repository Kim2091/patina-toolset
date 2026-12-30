# Mesh bakes, capture ghost and the 3D sheet

After the build and the UV atlas ([mesh.md](mesh.md), [mesh-uv.md](mesh-uv.md)) an asset gets its baked maps
and its 3D preview:

```
build (Blender) -> frozen mesh -> xatlas pack -> [capture ghost, align_to] -> UV-space raster
  -> ao (Cycles, CPU)  edge_convex, edge_concave (wgpu)  -> 3D contact sheet, patina bake
```

```
patina bake  examples/shapes/ray_gun.py                                # the seven standard maps into ray_gun.bake/
patina bake  tests/recipes_assets/crate_ghost.asset --maps ao --size 512 -o out/crate_bake
patina sheet tests/recipes_assets/crate_ghost.asset                    # clay, six views
patina sheet tests/recipes_assets/crate_ghost.asset --mode all --figure
patina sheet tests/recipes_assets/crate_ghost.asset --mode textured --texture edge_convex
patina sheet tests/recipes_assets/crate_ghost.asset --mode ghost --json
```

## The standard maps

`patina bake FILE` writes them for a **shape** (`.py`), an **`.asset`**, or a **mesh from elsewhere** (`.glb .gltf .obj .usd .npz`), one picture each, and in `on_object/` how each looks on the thing itself:

| Map | What it holds |
|---|---|
| `normal` | the bumps of the finished surface in the space of the picture, y up; flat where there is no texture |
| `world_normal` | the way the surface looks; red, green, blue = x, y, z, 0.5 = square to it, z is up |
| `id` | a colour of its own for each part; `id.json` says which is which |
| `ambient_occlusion` | white = open, black = shut in; nothing farther than 0.2 m counts, and what is near counts more |
| `curvature` | grey = flat, brighter = edges, darker = corners and grooves, within 2 mm |
| `position` | red, green, blue = x, y, z over the box round the whole object |
| `thickness` | black = thin, white = 0.1 m or more |

Also `convexity`, `concavity`, `runs`, `piece_id`, `island_id`, `coverage`. A radius or reach goes behind a colon, in metres or as a size: `--maps curvature:0.0005,curvature:medium,ambient_occlusion:0.05`
(`fine` 0.5 mm, `small` 2 mm, `medium` 8 mm, `large` 30 mm). They are measured with rays on the mesh in space (`patina/mesh/maps.py`, `rays.py`), without Blender. So they do not depend on the UV layout,
neighbouring parts count, and an edge has the same grey on a screw and on a ship: a sharp right angle 0.83, the corner of a box 1, the foot of a wall 0.17, a flat face exactly 0.5.
Measures have 16 bits a channel, colours and the normal map 8. A shape that ages keeps the layout of its texture, a mesh from elsewhere its own UVs when no two places share a spot of them; else it is unwrapped anew.

**In a recipe** the same maps are `thing.curvature(0.004)` on a shape and `prop.curvature(0.004)` in an `.asset`; nothing has to be asked for in `bake=[...]`. `prop.ao` and `prop.edge_convex` below are the older bakes and stay as they are.

## Recipe additions

```python
ghost = capture("captures/meshes/mesh_683E86E4F49FBCCE.usda", prim="/RootNode/meshes/mesh_683E86E4F49FBCCE/mesh",
                profile="remix:fallout4")
prop = mesh(parts=[body, lid], uv=atlas(resolution=1024, padding=4),
            bake=["ao", "edge_convex", "edge_concave"], ao_distance=0.15, ao_samples=64, edge_max=0.05)
align_to(ghost, anchor="bottom_center", axes="xyz")
```

| Call / argument | Meaning |
|---|---|
| `capture(path, prim=None, profile="remix:fallout4")` | the game mesh this asset replaces (a `.usd`, `.usda` or `.usdc`), relative to the recipe's folder. `prim`: absolute prim path; without it the first mesh prim is used (W414 when there are several). One per recipe (E415) |
| `profile` | `remix:fallout4` (70 units per metre, Z up), `metres` (1 unit = 1 m, Z up), `stage` (the file's own `metersPerUnit` and `upAxis`; Remix captures write neither, so Remix captures need a game profile) |
| `align_to(ghost, anchor="bottom_center", axes="xyz")` | move the mesh so the `anchor` point of its bounding box lands on the ghost's, on the listed axes only. Anchors: `center`, `bottom_center`, `top_center`, `min_corner`. Top level, once (E415). It moves the vertices; UVs and the atlas stay the same |
| `ao_distance` | AO ray length in metres (default 0.2, up to 10): occluders farther away do not count |
| `ao_samples` | AO samples per texel (default 128, 1-4096) |
| `edge_max` | edge-distance cap in metres (default 0.05, up to 1) |
| `atlas(texel_density=...)` | the default is now `None`: the largest density that fits (it was 1024 px/m, which failed with E432 on props larger than the atlas allowed) |

The IR's `mesh` record gains `ghost` (`{path, prim, profile}`), `align` (`{anchor, axes}`) and `bake_settings`
(`{ao_distance, ao_samples, edge_max}`). None of them is in the build's cache key, so changing them never
rebuilds the mesh.

## `patina bake`

```
patina bake FILE [--size N] [--maps NAME[:RADIUS],...] [-o DIR] [--flat] [--raw] [--json] [--no-cache]
                 [--only PART,PART]  [--scale METRES_PER_UNIT] [--up y|z]  [--allow-blender-version]
```

Without `--maps` it writes the seven standard maps above, at 1024 pixels (an `.asset`: at its atlas resolution). `--flat` leaves out the pictures on the object, `--raw` adds each map as numbers (`.npy`).
`--scale` and `--up` are for a mesh from elsewhere, `--only` for a shape.

An `.asset` can also be asked for `ao`, `edge_convex` and `edge_concave`, the bakes that its `mesh(bake=[...])` uses. For these it writes `<map>.npy` (float32, row 0 = top, metres for edges) and `<map>.png` (8-bit preview: AO as is, edges
divided by `edge_max`) for every bake, plus the UV-space raster maps and their previews (`position.png`,
`coverage.png`, ...). The default folder is `<recipe>.bake/` next to the recipe; `--size` defaults to the
atlas resolution. The readout:

```
UV atlas 512 px, padding 4, 11 islands, density 714.8 px/m (at 512), utilisation 0.58, worst island density x1.02
AO (Cycles, CPU) 512 px, 128 samples, seed 0, ray length 0.2 m, 1111 border texels filled; mean 0.783
edges: 24 sharp segments, capped at 0.05 m; texels within reach: convex 64%, concave 38%
device llvmpipe (LLVM 23.1.5, 256 bits); time build 318 ms | pack 71 ms | raster 437 ms | ao 489 ms | edges 27 ms
```

## AO (`patina/mesh/bake.py`, worker op `bake_ao`)

- **Cycles on the CPU**, `bpy.ops.object.bake(type="AO")`: fixed seed (0), fixed sample count, no denoising,
  bake margin 0, into a float image pre-filled with -1 so unbaked texels are visible. The ray length is the
  world's AO distance (`ao_distance`). The one op in the worker that uses `bpy.ops` (baking has no data-API
  route); the scene is emptied before and after like every other op.
- The worker rebuilds the exact frozen triangles (no merging, custom split normals, the atlas UVs per
  corner), so Cycles bakes the same surface our raster covers.
- **Cosine weighted.** Checked against the analytic AO beside an infinite wall:
  `1 - (acos s - s sqrt(1 - s^2)) / pi`, `s = min(x / R, 1)`, within 0.0005 per 1 cm band at 256 samples.
- **Deterministic.** Bit-identical across runs and thread counts on one machine.
- **Coverage.** Our raster decides which texels belong to the mesh (top-left rule at texel centres).
  Cycles' bake rasteriser breaks ties the other way on island edges that pass exactly through texel centres
  (xatlas puts chart corners on half-texel positions), so it bakes one row past some island borders and
  misses the row on the other side. A covered texel Cycles missed takes the mean of its baked 8-neighbours of
  the same island (up to 8 rings, then the island's mean, then 1.0); a texel Cycles baked that our raster
  calls gutter is dropped. The counts are in the readout (`border texels filled`) and the report. The baked
  values themselves sit on the same texel grid as the raster: shifting the bake by one texel along a steep
  AO gradient raises the error 10x (tested on rows and columns).
- **Gutter** texels are 0, like every raster map. An atlas material fills the gutter of every channel it
  writes (internals 4.4); the maps themselves stay 0 there.
- **Golden.** `tests/goldens/mesh_bake/ao_scene.*`: `tests/recipes_assets/ao_scene.asset` (a block on
  a slab beside a wall, a shelf) at 256 px, 64 samples, ray 0.12 m. Tolerance: mean |difference| at most
  1/255 over the occluded texels (golden < 0.98), 99.9th percentile at most 0.02 over all covered texels.
  The same bake differs by 1.5e-6 (float16 storage); the same scene with seed 1 differs by 0.016 / 0.094 and
  fails both bounds 4x over, so the test catches a changed sampler or seed, not only a broken bake.
  Rewrite with `PATINA_DEVICE=cpu .venv/bin/python scripts/update_mesh_bake_goldens.py`, look at
  `ao_scene.png`, and say why in the commit.
- **Cost** on this machine (wall time of the step, worker start included): 256 px / 64 samples 0.3 s,
  512 px / 128 samples 0.5 s (lid), 1024 px / 64 samples 0.7-0.8 s (crate).

## Edge distance (`patina/mesh/edges.py`, `wgsl/edge_distance.wgsl`)

A wgpu compute pass over the raster's `position`, `normal_ws`, `part_id` and `coverage`. Each covered texel
gets the 3D distance in metres to the nearest **sharp edge** (the frozen mesh's sharp-edge list) that passes
all three rules, split into `edge_convex` and `edge_concave` by the edge's flag and capped at `edge_max`:

1. **Own part.** Only edges of the texel's part.
2. **Both normals**: both face normals of the edge within 100 degrees of the texel's normal.
3. **Edge axis**: the edge runs across the texel's normal: the angle between the edge's direction
   and the texel normal is at least 60 degrees (`|dot(n, dir)| <= cos 60`). An edge that runs along the
   normal pierces the surface and can touch it only at an end point, where that surface's own edges are
   just as near, so the rule never removes a true nearest edge of a face.

Why rule 3: the **thin-lid test** (`mesh_samples.thin_lid()` and `tests/recipes_assets/b2_thin_lid.asset`,
an upside-down tray with 3 mm walls). With rules 1-2 only, the inner vertical corner edges of the cavity
(concave; both faces are vertical walls, 90 degrees from the outer top's normal) reach the outer top within
3-4 mm of its corners, and the outer vertical corner edges (convex) reach the inner ceiling the same way:
both normals of a vertical edge pass a horizontal face's 100 degree test. Rule 3 removes exactly those edges.
With rules 1-3 every texel of every face of the lid equals its analytic distance (outer top: distance to its
four rim edges; outer walls: top, bottom and corner edges; inner ceiling: its four concave edges; inner walls:
the rim below and the ceiling and corner edges), within 2e-5 m, both for the numpy lid and for the lid
Blender builds with a boolean. The test also shows the leaks without rule 3 (> 100 texels each way) and
that the looser "either normal" rule leaks more still.

**`sharp_group` is not used** (decision, recorded in internals 6). The distance is a minimum over single
segments, and the parallel rails of a bevel strip are each sharp edges, so the strip reads as near-zero
distance and a face's distance starts at the strip's outer rail. Joining strips through corner patches
changes nothing for a minimum. A bevel whose segment steps are each below `edge_angle` (a round bevel with
many segments) has no sharp edges at all, and then gives no edge distance; that is the frozen mesh's
definition of sharp, not something the edge pass can recover.

- **Grid.** Segments go into a uniform 3D grid (cells at least `edge_max` wide, at most 64 per axis), each
  into every cell its bounding box grown by `edge_max` touches; a texel reads only its own cell. The result
  equals the brute-force `reference_edge_distance` (numpy, float64) within 1e-6 m (tests: lid, cylinder).
- **Cost** on lavapipe: 512 px lid 27-72 ms, 1024 px crate (144 edges) 44 ms.
- Not cached on disk: it is cheaper than reading the cache.

## Capture ghost (`patina/mesh/ghost.py`, worker op `read_usd_mesh`)

The original game mesh, read in the worker with the `pxr` module that ships inside Blender (no `usd-core`
dependency in the main venv). The op opens the stage, takes the prim (`prim=` or the first mesh prim),
triangulates its faces (fans), flips `leftHanded` winding, and returns its local points. The main side
converts units by the profile. Cached on disk by the file's sha256 and the prim (`ghost/<key>/`).

The sheet and `patina bake` print, and `--json` reports under `report.ghost`:

```
ghost ../data/ghost_crate.usda /RootNode/meshes/mesh_0123456789ABCDEF/mesh (remix:fallout4): size 0.6200 x 0.3000 x 0.2900 m;
  ours 0.6060 x 0.3060 x 0.3000 m; difference x -0.0140 m (-2.3%), y +0.0060 m (+2.0%), z +0.0100 m (+3.5%)
pivot: ghost bottom centre at (+0.1900, -0.1500, +0.0000) m from the pivot, ours at (+0.1900, -0.1500, +0.0000);
  align_to(bottom_center, xyz) moved the mesh by (+0.1900, -0.1500, +0.0200) m; boxes differ by up to 0.0100 m
```

JSON keys: `ghost_bounds`, `mesh_bounds` (`min`, `max`, `size`), `size_difference` (mesh minus ghost, metres),
`size_difference_pct`, `min_difference`, `max_difference`, `centre_difference`,
`ghost_bottom_centre_from_pivot`, `mesh_bottom_centre_from_pivot`, `align_to` (`anchor`, `axes`, `offset`, or
null) and `max_abs_box_difference`. The pivot is the origin both meshes share: the game places the
replacement at the original's pivot.

Warnings: W413 when a size differs by more than 10% on an axis (check `profile=`); W415 when there is no
`align_to` and the bottom centres are more than 5 mm apart (its data holds the offset `align_to` would
apply); W414 for several mesh prims without `prim=`. E414 for a missing or unreadable file or prim.

## The 3D contact sheet (`patina/preview/mesh3d.py`)

`patina sheet FILE.asset [--mode MODE] [--texture T] [--figure] [--width W] [--size N] [--focus PART | --focus x0,y0,z0,x1,y1,z1] [--against OLD.asset] [--json] [--no-cache]`
writes `<recipe>.<mode>.sheet.png` by default. Six views (front -Y, right +X, back +Y, top +Z: orthographic,
so sizes read off the 0.1 m grid; two three-quarter views: perspective) of one mode, or `--mode all`: the
three-quarter view of every mode.

| Mode | Shows |
|---|---|
| `clay` (default) | grey clay, key and fill light |
| `wire` | clay with every triangle edge |
| `normals` | the frozen mesh's split normals as `n * 0.5 + 0.5`, with the wire |
| `uv_checker` | a checker over the atlas (32-texel cells), tinted by u (red) and v (green) |
| `parts` | one colour per part (the `part_id` preview colours) |
| `textured` | `--texture ao` (default), `edge_convex`, `edge_concave` (unlit, edges divided by `edge_max`), or an image file (lit) on the atlas UVs |
| `uv_layout` | the atlas: islands in their colours, every triangle edge, overlapping texels red |
| `material` | the asset's atlas material: albedo, roughness, metallic and the tangent-space normal, lit by a key and a fill light (GGX), mipmapped. Not part of `--mode all` (it evaluates the whole material). The readout adds the height range, the layer summary and the seam check |
| `material_normals` | the material's normal map decoded in the runtime's per-triangle frame and shown in world space (`n * 0.5 + 0.5`): a face reads as one flat colour where the map is flat, and a wrong frame (a mirrored island) would show as a colour flip. Not part of `--mode all` |
| `ghost` | the mesh with the capture ghost as an orange translucent shell and wire; both bounding boxes (orange ghost, blue mesh), the pivot (white cross) and both bottom centres (circles). Without a capture the panel says so |

- `--focus PART` draws only that part (with every `.array` / `.radial` / `.mirror` copy: copies belong to their part), framed to fill every view; `--focus x0,y0,z0,x1,y1,z1` cuts the mesh to that box (metres) so a region of a long prop fills the views. The views frame what really lies inside the box (a generous box around a leg zooms on the leg); the flat views fit their own two axes, the 3/4 views fit the box's corners. The inside of the cut shows as a flat dark grey cap, not black. The first readout line says what is shown and the px per mm of each flat view (front, right, top).
- `--against OLD.asset` (MCP `against=`) makes an A/B sheet: one row per view (3/4 front, front, right, 3/4 back), columns A (the earlier recipe), B (this one) and what changed (B in grey, the change in red, 4x). Both sides share one frame, mode, size and focus. The readout gives the share of changed pixels per view, both sides' warning codes, B's full readout and A's memory and layer lines. Not with `--mode all` or `uv_layout`.
- Every 3D view has a grid (0.1 m minor, 1 m major lines) and an axis gizmo. `--figure` stands a 1.8 m
  figure beside the mesh for scale.
- wgpu render pipeline: depth buffer, 4x MSAA, sRGB target; labels, boxes and the gizmo are drawn with PIL.
  The same code runs on lavapipe (tests) and the GPU.
- `--size` sets the raster, bake and material size of the sheet (default: the atlas resolution, so the
  sheet shows what export writes; `--size 1024` for a quicker look. The atlas itself is always packed at
  the recipe's resolution).
- The readout under the views: triangles against the budget, parts, materials, size and bounds, the atlas
  (density, utilisation, overlap), the bakes, the ghost difference, the device and per-step timings.
- When the recipe's texel density does not fit the atlas (E432), the sheet still packs at the largest
  density that fits and lists E432 as a warning, so the shape can be looked at; `patina bake` fails instead.
- Textured mode spreads each island's border texels 4 texels into the gutter before upload, for display
  only, so bilinear sampling does not pull the black gutter into thin bevel strips. The baked maps are not
  changed.

## Edge distance of any mesh (`patina/mesh/edge_lines.py`)

The same two maps, `edge_convex` and `edge_concave` in metres, at most 0.05, for meshes without a list of sharp edges: shapes (`thing.edge_convex` in a skin) and whatever comes from a file.

```python
lines = EdgeLines.of([(P, N, T), ...])                                   # everything that stands together
convex, concave = lines.distance(places, looks, lines.pieces(P[T[:, 0]])[triangle])
```

- **An edge** is a side where the surface turns by 35 degrees or more, or a rounding with a radius of at most 1.5 mm (`tight`) that turns that far and has something calmer on both sides. From every triangle that bends
  so tightly a walk goes straight over the net to both sides until the surface is calm. The side of a 2 mm pin bends as tightly, but the walk finds no calm side: a pin has edges at its ends only. The kind of net does not matter:
  three strips along a rounding, a remeshed one, a flat shaded one.
- **Distance 0** is the whole rounding, not the middle of it, so that wear has the same width beside a hard edge and beside a round one.
- **An inward corner** is the same turned inside out, and every line where two loose pieces touch (up to 0.3 mm apart, so with a small rounding at the foot) or go into each other.
- An edge counts only for its own loose piece; not when it stands above the surface (the top of a step, seen from its foot), and not when an inward corner lies in front of it (the foot of a block on a plate).
- It is a straight distance, not one along the surface. Numpy and SciPy, no graphics card; 0.1 s for a small thing, some seconds for 100,000 triangles and a picture of 2048.

## Caches (internals 7)

| Kind | Key subgraph | Settings |
|---|---|---|
| `bake` (AO) | `content_hash()` of the packed (and aligned) frozen mesh | map, size, samples, seed, distance, margin 0; Blender version; device `cpu` |
| `ghost` | sha256 of the USD file | prim; Blender version |

The cached AO is the raw bake (with its -1 texels); the coverage fix-up runs on every read. A hit does not
start Blender.

## Diagnostics

E414 capture ghost cannot be read, E415 capture or align_to given twice (or align_to inside a `def`), E416
bake failed, W413 mesh and ghost sizes differ by more than 10%, W414 capture has several mesh prims, W415 mesh
off its ghost without align_to. Details: [diagnostics.md](diagnostics.md).
