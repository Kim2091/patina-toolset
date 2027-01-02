# Mesh atlases: frozen mesh, UV pack, UV-space raster

This is the step between a built mesh and atlas texturing:

```
Blender build -> frozen mesh (.npz) -> xatlas pack (uv, xref, tri_island) -> wgpu UV-space raster
  -> position, normal_ws, part_id, material_id, island_id, coverage (fields for the texture recipe)
```

Everything here runs in the main venv (the Apache-2.0 side). The Blender worker (GPL, `patina/mesh/blender_worker/`)
only produces the frozen mesh.

```python
from patina.mesh import frozen, uv, raster

mesh = frozen.load("tests/data/frozen_sample_box2.npz")
layout = uv.pack(mesh, resolution=2048, padding=4)        # texel_density=None: largest that fits
maps = raster.rasterize(layout.mesh, 2048)                # PATINA_DEVICE picks the adapter
maps["position"], maps["island_id"], maps.overlap_texels  # numpy arrays, internals 3.4 shapes
```

## Frozen mesh (`patina/mesh/frozen.py`)

The format is internals section 6: split-vertex `position` and `normal`, `triangles` (counter-clockwise
seen from outside), `tri_part`, `tri_material`, the sharp-edge arrays, and after the pack `uv`, `xref` and
`tri_island`. One uncompressed `.npz`; the JSON header is the string under the key `header`
(`"frozen_mesh": 1` is the format version).

- `frozen.load(path)` and `frozen.from_arrays(arrays, header)` validate everything and return a
  `FrozenMesh`. `FrozenMesh.save(path)` writes it back (atomic, byte-deterministic);
  `content_hash()` is a sha256 over arrays and header.
- Problems raise `FrozenMeshError`, whose `.diagnostics` list every problem found, each naming the array
  and the first bad rows:

| Code | When |
|---|---|
| E430 | missing or unknown array, wrong dtype or shape, row counts that disagree, index past the vertices, a triangle repeating a vertex, NaN/Inf, non-unit normals, ids past the part or material names, a header that is not metres / +Z up / right-handed / ccw, an unknown format version |
| E431 | triangles wound against their corner normals |
| W430 | zero-area triangles (kept; they get no UV space) |

Wider dtypes are accepted and converted when no value changes (float64 positions, int64 indices).
Unknown header keys are allowed.

## UV pack (`patina/mesh/uv.py`)

`uv.pack(mesh, resolution=2048, texel_density=None, padding=4)` packs once at the atlas size and returns
a `UVLayout`: the packed mesh, the nominal texel density, per-island statistics and warnings. The layout
is reused at every render size; `layout.density_at(size)` is the nominal texels per metre at that size
(the `Ctx.texel_density` of internals 4.1).

- **xatlas** is the `xatlas` package 0.0.11 from PyPI (Python bindings by Markus Worchel around
  Jonathan Young's xatlas), MIT licence for both, so it fits the Apache-2.0 main package. Wheels exist up to
  CPython 3.13, the project's pinned Python.
- **Joined and cut (`patina/mesh/charts.py`).** xatlas leaves rounded forms in hundreds of strips, and stretches a few of them by half or more. A chart with more than 5% of its area off by more than the limit below is taken apart and made anew. Neighbours inside a face group
  are joined, longest common border first, when the joined piece can be laid flat with no length off by more than 20 to 25% and
  without lying on itself. Hoops around empty room and pieces longer than the picture are cut first, where the cut is shortest.
  Measured on 12 surfaces of real models: the used share of the picture went from 15 to 58% up to 39 to 71%.
- **Units.** xatlas ignores triangles under about 1.2e-7 square units. It is given millimetres, so that this is far
  below anything visible (in metres it was 0.12 mm², and small bolts lost their texture). Triangles without any area
  still get no place: `tri_island` 0.
- **Boundaries.** Before xatlas sees the mesh, triangles are split into face groups: two triangles stay
  together only if they share an edge by vertex index (split vertices already differ across a sharp edge),
  have the same part and material, and the edge is not on the sharp-edge list. Each group goes to xatlas
  as its own mesh, so no island can cross a part, material or sharp-edge boundary. xatlas may still cut a
  group further (a cylinder's smooth side becomes several strips).
- **Remap.** xatlas only adds vertices at UV seams. `xref` maps every packed vertex to the frozen vertex
  it came from; `position` and `normal` (the split normals) are re-indexed through it. Triangle count and
  order do not change, so `tri_part`, `tri_material` and later per-triangle data stay aligned.
- **Mirrored islands are allowed.** Stage 1 lets xatlas cut charts once and keeps them in
  metres; a chart with negative signed UV area is flipped in u. Stage 2 packs those charts as a UV mesh
  with `rotate_charts` and `rotate_charts_to_axis` on. xatlas's 90-degree turn is a transpose, so a
  turned chart is mirrored as a whole (never part of an island; a test pins it). That is safe: the
  atlas material's normal is built in the runtime's per-triangle frame, whose bitangent sign follows
  the mirror (internals 9, `tests/test_atlas_dome.py`), and no tangent primvar is exported. The turn
  gains texel density on box-like props: ammo_crate 1112 -> 1179 texels per metre (+6%), sample_box2
  1366 -> 1480 (+8%), the cylinder sample +4%; the barrel and the bevelled box pair lose under 1%.
- **Padding** is in texels at the pack resolution. With xatlas's bilinear margin, islands end up
  `2 * padding + 1` gutter texels apart (measured on every test mesh; a test pins it).
- **Texel density** is texels per metre at the pack resolution. Given, every chart is scaled to it, and
  if the islands do not fit one atlas square the pack fails with E432, whose hint names the largest
  density that fits. xatlas shrinks an island larger than the square without a word, so the packed edges are
  measured: a shrunken island does not fit. Left out, the largest density that fits is found by bisection over the stage 2
  pack. Each island's own density, `sqrt(uv_area_texels / area_m2)`, is reported with its ratio to the
  nominal one; an island more than 20% off is W320 (islands under 64 texels are not checked, because
  xatlas gives every chart a minimum size).
- **Determinism.** Every xatlas option is written out in `CHART_OPTIONS` and `PACK_OPTIONS` (none left to
  the binding's defaults), groups and vertices go in in a fixed order, and xatlas's packer has a fixed
  seed. Same mesh and settings, same bytes, also in a fresh process. `layout.settings.record()` is the
  settings part of a cache key (internals 7.2) and includes the xatlas version.
- **Shapes.** Each worn stuff of a shape (`.py`) has a layout of its own, kept on disk until its own surface changes; a change elsewhere on
  the thing leaves it. What is missing is worked out in up to 8 helper processes at once (`patina.shape.skin.spread_all`), with the same
  bytes as in one.
- A sliver can come out a kilometre long and push the other pieces hundreds of metres away, where single precision rounds them by 0.1 mm. Each piece is then moved to the origin before it is stored.
- Islands are numbered 1..N by their first triangle (`tri_island`).

| Code | When |
|---|---|
| E432 | the islands do not fit one atlas at the given density |
| E433 | resolution not a power of two from 64 to 8192, padding not 0..64 texels, density not positive, or the mesh is already packed |
| W320 | an island's texel density is more than 20% off nominal |
| W322 | the islands cover less than 35% of the picture |

## UV-space raster (`patina/mesh/raster.py`)

`raster.rasterize(packed_mesh, size)` samples the atlas once at every texel centre and returns
`RasterMaps`. All maps are fields in the internals 3 formats; every map is 0 in the gutter.

| Map | Field type | Format | Value at a covered texel |
|---|---|---|---|
| `position` | Vec3 | `rgba32float` | metres, barycentric interpolation of the triangle's corners; W = 0 |
| `normal_ws` | Vec3 | `rgba32float` | interpolated split corner normals, renormalised; W = 0 |
| `part_id` | Id | `r32uint` | `tri_part + 1` |
| `material_id` | Id | `r32uint` | `tri_material + 1` |
| `island_id` | Id | `r32uint` | `tri_island` |
| `coverage` | Gray | `r32float` | 1 |
| `triangle_id` | Id | `r32uint` | triangle index + 1 |

Part and material ids are shifted by one because Id 0 means "no id / background" (internals 3.3).
`maps.feeds()` gives `{name: (array, field type)}` for an evaluator `__feed__` node; the arrays round
trip through the evaluator bit-identical. `maps.overlap` counts the triangles covering each texel centre
and `maps.overlap_texels` the texels covered more than once (W420 when non-zero).

**How it works.** Two compute passes, no hardware rasteriser, so the rule is the same on every device:

1. One workgroup per triangle walks the texel centres in its bounding box. Vertices are first snapped
   to a fixed-point grid of 1/256 texel (int32); a texel centre `(x + 0.5, y + 0.5)`
   is exactly `(256 x + 128, 256 y + 128)` on that grid. The three edge functions are evaluated in exact
   64-bit integer arithmetic (WGSL has no i64, so products are built from 16-bit halves; coordinates up
   to 2^29 steps, also far beyond a picture that is only a cut-out of an atlas, fit in every product). A centre is inside when all three are
   positive; a centre exactly on an edge belongs to the triangle for which that edge is a **top edge**
   (horizontal, interior below it; image y grows down) or a **left edge** (interior to its right): the
   top-left fill rule. Because the arithmetic is exact, two triangles sharing an edge get exactly
   opposite values on any device, and a shared edge is covered exactly once. (A first version used f32
   edge functions with canonical endpoint order; the RTX 5080 driver contracted them into fused
   multiply-adds differently per call site and covered a few shared-edge texels twice.) UV winding does
   not matter; zero-area triangles cover nothing. Per covered centre the pass adds 1 to a count buffer and
   keeps the largest triangle number in an owner buffer (`atomicMax`, so the result does not depend on
   scheduling). These atomics live in storage buffers of a bake pass, not in a texture node, so the v1
   node rule against atomics is not touched.
2. One invocation per texel reads the owner and writes the maps from barycentric weights at the texel
   centre.

No sample jitter, one sample per texel. Shaders: `patina/mesh/wgsl/uv_common.wgsl`, `uv_count.wgsl`,
`uv_resolve.wgsl`. Sizes run from 16 to 4096 texels (E434: two 4-byte buffers per texel, and lavapipe
binds at most 128 MiB); a mesh without `uv` is E435.

**Exactness, as tested.** The owner and count maps equal an exact int64 numpy reference on the same
snapped grid (`raster.reference_owner`) bit for bit, on lavapipe and on the RTX 5080, including random
fans at 2048 px whose products need the high word; a test also checks the WGSL 64-bit helpers against
numpy int64. Barycentric weights for the maps are f32 from the snapped vertices: positions within 1e-5 m
of the float64 reference (`raster.reference_maps`; seen: under 1e-7), normals unit length and within
1e-5, ids constant per triangle, covered texels within a tenth of the island perimeter of the analytic
UV area. Snapping moves a vertex by at most 1/512 texel.

**Atlas reuse.** The layout is packed at one resolution and can be rasterised at any size. Below the
pack resolution islands can come closer than one texel and share texels (W420); at or above it they
cannot.

## Goldens

`tests/goldens/mesh_uv/<sample>.json` holds the packed-mesh hash, the pack numbers and the sha256 of
every map at 512 px for the numpy samples in `patina/testing/mesh_samples.py` (a chamfered box pair
with two parts and two materials, and a smooth cylinder with flat caps). Map hashes are compared on
lavapipe only, the golden device; other devices check the pack and the covered texel count.
`tests/goldens/mesh_uv/<sample>/<map>.png` are the previews (position over the mesh bounds, normals as
`n * 0.5 + 0.5`, ids as a colour per id). Regenerate with

```
PATINA_DEVICE=cpu .venv/bin/python scripts/update_mesh_uv_goldens.py
```

and look at the previews before committing.

The Blender worker's sample (`tests/data/frozen_sample_box2.npz`) is checked for zero overlap, boundary
respect and the reference owner when present; `PATINA_WORKER_SAMPLE=<path>` points the tests at
another copy.
