# How Patina works inside

The technical reference of the formats and rules the code relies on: the compiled recipe, the node registry, fields and devices,
the Blender worker, meshes, the cache, diagnostics, the layer stack and the exports. Comments in the code point to it as "internals 3.2".
To add a node, start with [CONTRIBUTING-NODES.md](CONTRIBUTING-NODES.md); this page is for looking things up.

A change of a format needs a version bump where a version exists (`patina_ir`, node `version`, cache `v1`) and updated tests.

Words used here:
- **field**: a per-texel image a node produces or reads (Gray, Color, Vec2, Vec3, Id).
- **node**: one registry entry; one WGSL compute shader (or a fixed sequence of passes) plus a numpy reference.
- **tile**: the square canvas a tiling material covers once; `wrap=True`.
- **atlas**: a mesh UV layout; `wrap=False` (atlas materials: section 4.4).

---

## 1. IR schema

The compiler turns a recipe into one JSON document. Every tool accepts it with `--ir`.

### 1.1 Document

```json
{
  "patina_ir": 1,
  "kind": "material",
  "seed": 42,
  "wrap": true,
  "nodes": [ { "...": "node records, see 1.2" } ],
  "outputs": { "albedo": "n41.albedo", "roughness": "n41.roughness" },
  "names":   { "grunge": "n12.out", "panels": "n3" },
  "source":  { "path": "painted_metal.pat", "sha256": "<hex of the recipe bytes>" }
}
```

| Key | Type | Meaning |
|---|---|---|
| `patina_ir` | int | Schema version, 1. |
| `kind` | `"material"` or `"asset"` | `"asset"` adds a `mesh` record (section 5.6, `docs/mesh.md`) and the atlas material's `nodes` (section 4.4). |
| `seed` | int, 0 to 2^32-1 | The recipe's global `seed` (default 0). Goes to `ctx.seed`. |
| `wrap` | bool | `true` for tiling materials, `false` for atlas materials. |
| `nodes` | list | Node records in topological order: every input refers to an earlier node. |
| `outputs` | object | Final material channels, by channel name, to an output reference. |
| `names` | object | Recipe variable name to a node (`"n3"`) or output (`"n3.height"`). Used by `inspect`. |
| `source` | object | Where the IR came from. Not hashed. |

### 1.2 Node record

```json
{"id": "n7", "type": "levels", "version": 1,
 "params": {"in_lo": 0.52, "in_hi": 0.68, "gamma": 1.0, "out_lo": 0.0, "out_hi": 1.0},
 "inputs": {"x": "n3.out"},
 "src": [31, 14, 31, 40]}
```

- `id`: `"n"` plus a decimal index, dense from `n0`, in the order of `nodes`.
- `type`, `version`: the registry name and version (section 2).
- `params`: **every** parameter, defaults filled in, coerced to the declared type (an `Int` is a JSON
  integer, a `Float` is always written as a float, also when the recipe wrote `2`).
- `inputs`: every declared field input that is connected, by input name, to a reference `"<id>.<output>"`.
  The compiler always writes the output name, also for the default output. Optional inputs that are not
  connected are left out.
- `src`: `[line, col, end_line, end_col]`, 1-based lines and 1-based columns counted in Unicode code
  points (Python's `ast` gives UTF-8 byte offsets; the compiler converts). For nodes made inside a `def`
  macro, `src` is the call site and `"via"` holds the span inside the macro body.

**Constants.** A number or colour used where a field is expected becomes an explicit node:
`const_gray` (`params.value`, float) or `const_color` (`params.value`, `[r, g, b]` **linear**; `"#rrggbb"`
is sRGB in the recipe and converted at compile time with the exact sRGB curve, in float64, then rounded to
float32). There are no inline constants inside `inputs`. The evaluator may fold constants later; nodes never
see the difference.

**Arithmetic** (`a + b * c`) compiles to the nodes `add`, `sub`, `mul`, `div`, `neg`, `min`, `max` with
inputs `a` and `b`. A Gray and a Color mix by broadcasting Gray to all three channels; the result is Color.

**Bundles.** `Surface` and `Stack` are not textures. They are nodes (`surface`, `layer`, `material`, ...)
whose outputs are bundles of channel references; the evaluator resolves them without dispatching. Only
fields (section 3) are ever stored in textures.

### 1.3 Value types

| Type | Where it lives | Notes |
|---|---|---|
| `Scalar` | `params` (float or int) | Never a texture. |
| `Gray` | field, `r32float` | |
| `Color` | field, `rgba32float` | Linear RGB, A = 1 |
| `Vec2` | field, `rg32float` | Slopes, warp vectors |
| `Vec3` | field, `rgba32float` | W = 0 |
| `Id` | field, `r32uint` | 0 = none |
| `Surface`, `Stack` | bundle | Compile-time records of channel references |
| `Profile2D`, `Part`, `Mesh` | assets | Worker objects, see sections 5 and 6 |

### 1.4 Canonical form and hashing

The canonical byte form of any JSON value:
- objects with keys sorted by Unicode code point; no whitespace (`separators=(",", ":")`);
- strings as UTF-8, not ASCII-escaped (`ensure_ascii=False`);
- integers as integers; floats as Python `repr(float(x))` (shortest round-trip text, so `2.0`, `0.1`,
  `1e-05`); `-0.0` is written as `0.0`; NaN and infinities are a compile error (E2xx);
- lists keep their order.

Hashes are SHA-256, lower-case hex.

- **IR hash**: canonical form of the document **without** `source`, `names` and every node's `src`/`via`.
  Two recipes that differ only in comments, spacing or variable names have the same IR hash.
- **Node key** (Merkle): `sha256(canonical({"type", "version", "params", "inputs": {name: key_of(ref_node) + "." + output}}))`.
  A node's key depends only on its subgraph, not on its id. Section 7 uses it.

The implementation is in `patina/lang/ir.py`, with a golden test that pins the hash of
one fixed IR document.

---

## 2. Registry declaration

### 2.1 Declaration

```python
from patina.core.registry import node, Gray, Color, Id, Int, Float, Bool, Enum, Seed, Vec2Param, ColorParam

@node(
    "value_noise", category="noise", version=1,
    inputs={},                                  # name -> field type, in binding order
    optional_inputs={},                         # name -> field type; may be unbound
    outputs={"out": Gray}, default_output="out",
    params={
        "freq": Int(1, 512, default=8, doc="cells per tile, integer so it wraps"),
        "seed": Seed(),
    },
    tileable=True, res_stable=True,
    neighbourhood=False,                        # True for filters: adds coverage/island_id (2.4)
    wgsl="noise/value_noise.wgsl", entry="main",
    reference="patina.tex.reference.noise:value_noise",
    doc="Smooth periodic value noise on an integer lattice.",
)
def value_noise(ctx, freq, seed): ...           # optional host-side hook; most nodes leave it empty
```

| Field | Meaning |
|---|---|
| `name` | Unique, lower snake case. The recipe function name. |
| `category` | `noise`, `pattern`, `shape`, `filter`, `tone`, `colour`, `height`, `distance`, `id`, `math`, `stack`, `mesh` |
| `version` | Bumped on any change to output pixels. Part of the node key. |
| `inputs` | Required field inputs. |
| `optional_inputs` | Field inputs that may be unbound. When unbound the evaluator binds a 1 x 1 dummy texture and sets the matching `has_<name>` flag in Params (u32, 0 or 1), which the generator adds automatically. |
| `outputs` | One or more fields. `default_output` is what `x` means when the recipe writes `x` instead of `x.name`. |
| `params` | Typed parameters with ranges and defaults. Order is the uniform order (2.3). |
| `tileable` | The output wraps seamlessly when every input does. The harness tests the seam and roll invariance. |
| `res_stable` | The output at 512 and at 2048 (downsampled) agree within tolerance. The harness tests it. |
| `wgsl`, `entry` | Path under `patina/tex/wgsl/` and the entry point. |
| `reference` | `module:function` of the numpy reference used by tests. Signature `fn(ctx, inputs, params) -> {output: ndarray}`; `params` are the values the shader sees (Length in texels, Enum as its name, ColorParam as `(r, g, b, 1)`). |
| `ranges` | `{output: (lo, hi)}` or `fn(ir_params) -> {...}`: the declared output range for inputs in [0, 1]; checked by the harness. `None` = unbounded. |
| `passes`, `kernels` | Multi-pass nodes: `passes(plan)` records dispatches of the listed `kernel(...)` objects on a `PassPlan` (2.4). Single-pass nodes leave both out. |
| `table`, `table_type` | Single-pass nodes with a constant table: `table(ctx, params) -> ndarray`, `table_type` `"f32"` or `"vec4<f32>"` (binding 0/2). |
| `tests` | `TestSpec`: per-node tolerances (`reference_tol`, `roll_tol` value or hook, `res_tol`), test size, skips with a reason, fuzz overrides. |

Files: one module per node, so work on two nodes never touches the same file: declaration in
`patina/tex/nodes/<name>.py` (discovered automatically), WGSL in `patina/tex/wgsl/<category>/<name>.wgsl`,
reference in `patina/tex/reference/<name>.py`. `docs/CONTRIBUTING-NODES.md` is the how-to.

Parameter types: `Float(lo, hi)`, `Int(lo, hi)`, `Bool`, `Enum(*names)`, `Seed`, `Vec2Param(lo, hi)` (float pair),
`IntVec2Param(lo, hi)` (integer pair, e.g. `count=(2, 2)`), `ColorParam` (hex in the recipe, linear in the IR),
`Length` (a `Float` in the wrap-mode length unit, section 4.3). Ranges are checked at compile time (E2xx).

### 2.2 What the generator writes in front of every node shader

For each node, at pipeline build time, the generator concatenates:

1. `patina/tex/wgsl/rng.wgsl` (lowbias32 hash, `hash_seed`, `hash2`, `hash3`, `u01`);
2. `patina/tex/wgsl/common.wgsl` (`wrap_coord`, `load_wrapped`, manual `bilinear_wrap`, `bilinear_clamp`, colour helpers;
   also `bilinear_wrap_texel`, `sample_off`, `wrap_delta`, `seed_d2`, `frac1`, `fmod_floor`);
3. the shared libraries the node file names with comment lines `// #include "lib/<name>.wgsl"`
   (`patina/tex/wgsl/lib/`: `noise`, `pattern`, `morph`), each once, in order; like `common.wgsl` they
   cannot use `ctx`, `params` or bindings;
4. `struct Ctx` (section 4) and the node's generated `struct Params`;
5. the binding declarations (2.4);
6. the node's own WGSL file, which holds helper functions and the entry point only.

A node file **must not** declare `Ctx`, `Params`, bindings, or the RNG. It declares:

```wgsl
@compute @workgroup_size(8, 8)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (gid.x >= ctx.size.x || gid.y >= ctx.size.y) { return; }
    ...
}
```

Workgroup size is 8 x 8 for every 2D node (probe: 16 x 16 gave no measurable gain on lavapipe or on
the RTX 5080). Dispatch is `ceil(w / 8) x ceil(h / 8)`.

### 2.3 Generated uniform struct layout rules

Implemented in `patina/core/uniforms.py` (`layout`, `pack`, `wgsl_struct`); the probe proves them on
lavapipe by echoing every member back through a storage buffer (`probe_uniform_layout`,
`tests/test_uniform_layout.py`).

| Param type | WGSL member | Value |
|---|---|---|
| `Float`, `Length` | `f32` | as given (lengths already converted, 4.3) |
| `Int` | `i32` | |
| `Seed` | `u32` | the node's seed param, 0 to 2^32-1 |
| `Bool` | `u32` | 0 or 1 |
| `Enum` | `u32` | index in declared order |
| `Vec2Param` | `vec2<f32>` | |
| `IntVec2Param` | `vec2<i32>` | |
| `ColorParam` | `vec4<f32>` | linear RGB, w = 1 |
| unbound optional input flag | `u32` | `has_<name>`, appended after all params |

- Allowed WGSL member types: `f32`, `i32`, `u32`, `vec2<f32|i32|u32>`, `vec4<f32|i32|u32>`. **No `vec3`**
  (16-byte alignment with 12-byte size is the classic mismatch; use `vec4`). No arrays in uniforms.
- Members keep the declaration order. Alignment and size: 4 for scalars, 8 for `vec2`, 16 for `vec4`.
  A member's offset is the previous member's end rounded up to its alignment.
- The struct size is rounded up to a multiple of 16 (minimum 16). A node with no params gets
  `_unused: vec4<u32>`.
- Little-endian packing with Python `struct` (`<f`, `<i`, `<I`).
- Constant tables (blur weights, gradient stops, palettes) do not go in uniforms: they go in a
  read-only storage buffer at `@group(0) @binding(2)` as `array<f32>` or `array<vec4<f32>>`.

The test harness catches a mis-declared layout: every node test runs once with a "param echo" variant
of the prelude, or at least the generator's struct and packer are the single source (no hand-written
`struct Params` anywhere in `patina/tex/wgsl/`; a lint test greps for it).

### 2.4 Binding convention

| Group | Binding | Content |
|---|---|---|
| 0 | 0 | `var<uniform> ctx: Ctx` |
| 0 | 1 | `var<uniform> params: Params` |
| 0 | 2 | optional `var<storage, read> table: array<...>` |
| 1 | 0..n-1 | inputs, then optional inputs, in declared order, as `texture_2d<f32>` (Gray, Color, Vec2, Vec3) or `texture_2d<u32>` (Id); variable name = input name |
| 1 | next two | `neighbourhood=True` nodes only: `coverage: texture_2d<f32>`, `island_id: texture_2d<u32>` (dummy 1 x 1 when `ctx.has_coverage` / `ctx.has_island_id` is 0) |
| 2 | 0..m-1 | outputs in declared order, `texture_storage_2d<FORMAT, write>`; variable name `out_<name>` |

- Bind group layouts are explicit (never `layout="auto"`), built from the declaration. Group 1 may be empty.
- Inputs are sampled-texture bindings read only with `textureLoad` (sample type `unfilterable-float` or `uint`).
- Outputs are write-only storage. An output texture is never also bound as an input in the same pass
  (no in-place nodes; ping-pong between pool textures).
- A multi-pass node (separable blur, JFA, decimate-blur-upsample) declares its passes in Python; each pass
  follows the same convention and its intermediates come from the pool.

### 2.5 Polymorphic field types

- Input types may be a **union**: `GrayOrColor` (Gray, Color), `Numeric` (Gray, Color, Vec2, Vec3) or
  `GrayOrId` (Gray, Id: an id input that also takes worley's Gray ids).
  Output types may be **`Like("x", ...)`**: the type of the named input(s). With several inputs the
  wider type wins: Gray widens to any other type; two different non-Gray types (Color and Vec2) are an
  error (E204). Unbound optional inputs do not count; at least one named input is required.
- Types are resolved per node instance, never stored in the IR: the compiler resolves `Like` from the
  argument types (so `levels(color).grayscale()` type-checks), and the evaluator resolves them again
  from the actual input fields, in document order. Concrete input types are matched by field type, not
  by texture format (a Vec3 is not accepted where Color is expected).
- **One WGSL source, specialised per resolved type.** `NodeDecl.specialise(types)` gives a declaration
  with concrete types; its kernel has its own generated prelude (output storage format), so each
  resolution is its own pipeline (the pipeline key already holds the source hash). The specialised
  prelude adds, after the bindings: `fetch_<input>(p) -> vec4<f32>` (wrapped load; Gray `(v, v, v, 1)`,
  Color `(r, g, b, 1)`, Vec2 `(x, y, 0, 0)`, Vec3 `(x, y, z, 0)`), `store_<output>(p, v)` (writes `v.r`
  to Gray, A = 1 to Color, W = 0 to Vec3) and `const <name>_channels: u32` (1, 3, 2, 3). Multi-pass
  kernels declare the same types; `PassPlan.dispatch` specialises them on the bound handles.
  An input declared with a union that contains `Id` gets no `fetch_` for its Id member; instead every
  member gets `fn key_<input>(p: vec2<i32>) -> u32` (Id: the texel's value; Gray:
  `u32(clamp(v, 0, 1) * 2^24)`, the inverse of `u01`). A WGSL body cannot branch on a texture's sample
  type, so this is the only way one source reads both. Bind group layouts do change between the two
  (`uint` vs `unfilterable-float`); each resolution is its own pipeline anyway.
- Bind group layouts do not change between float resolutions of an input (Gray, Color, Vec2, Vec3 are
  all `unfilterable-float` `texture_2d<f32>`); outputs change storage format.
- The numpy reference gets `ctx.types` (`ctx.type_of(name)`), host side only; `patina.tex.reference.poly`
  mirrors `fetch`/`store`.
- The property harness runs each polymorphic node once per tested resolution (each member type for
  every input, plus the Gray-broadcast mix for two-input nodes).
- **List parameters** `Points` (`[[x, y], ...]`, x strictly increasing) and `ColorStops`
  (`[[pos, r, g, b], ...]`, linear, positions non-decreasing in [0, 1]) have no uniform member: nodes
  pass them to the shader in the `table` (2.3). The compiler converts recipe hex colours to linear
  and spreads stops given without positions evenly.

---

## 3. Field storage

### 3.1 Formats

| Field | Texture format | Bytes per texel | 512 | 2048 | 4096 |
|---|---|---|---|---|---|
| `Gray` | `r32float` | 4 | 1 MiB | 16 MiB | 64 MiB |
| `Color` | `rgba32float` | 16 | 4 MiB | 64 MiB | 256 MiB |
| `Vec2` | `rg32float` | 8 | 2 MiB | 32 MiB | 128 MiB |
| `Vec3` | `rgba32float` | 16 | 4 MiB | 64 MiB | 256 MiB |
| `Id` | `r32uint` | 4 | 1 MiB | 16 MiB | 64 MiB |

Texture usage for pool textures: `STORAGE_BINDING | TEXTURE_BINDING | COPY_SRC | COPY_DST`.

Probe facts behind the rules (lavapipe, wgpu-native 29.0.1.1):
- `r32float`, `r32uint`, `rg32float`, `rgba32float` all work as write-only storage and as `textureLoad` inputs.
- Read-write storage works for `r32float`/`r32uint`/`r32sint` in core; `rgba32float`/`rg32float` read-write
  needs the native feature `texture-adapter-specific-format-features`, which patina does **not** enable.
  So colour nodes ping-pong, and no node relies on read-write storage. (Atomics or in-place r32 tricks,
  for example in JFA, are not allowed in v1 either: one rule for every format.)
- Hardware filtering of `r32float`/`rgba32float` needs `float32-filterable`; patina does not request it.
  Manual bilinear in WGSL is the only sampling path.
- **Fields never live in storage buffers**: lavapipe's `max-storage-buffer-binding-size` is 128 MiB, and a
  4K Color field is 256 MiB.

### 3.2 Coordinates

- Texel `(0, 0)` is the **top-left** of the image. `x` grows right, `y` grows **down**.
- Texel `(x, y)` covers `[x, x+1) x [y, y+1)` in pixel units; its **centre** is at `(x + 0.5, y + 0.5)`.
- Normalised image coordinates: `uv = ((x + 0.5) / w, (y + 0.5) / h)`. `uv = (0, 0)` is the top-left
  **corner** of texel (0, 0). The image `v` (and the atlas `v'`) increases **down** the image.
- Lattice and frequency maths use the texel centre: `u_cells = (x + 0.5) * freq / w`. For power-of-two sizes
  this is exact in f32 (probe: hash noise is bit-exact against numpy at 512, 2048, 4096).
- Manual bilinear: continuous texel coordinate `t = uv * size - 0.5`; the four taps are `floor(t)` and
  `floor(t) + 1`, wrapped (`wrap=True`) or clamped (`wrap=False`).
- Wrapped integer coordinates: `wrap_coord(p, n)` = floor modulo of `i32` `p` into `[0, n)`, what numpy's
  `p % n` gives. It is computed with unsigned `%` on non-negative values only, because signed `%` with a
  negative dividend is wrong on the NVIDIA Vulkan driver (`-1 % 6 = 3`); node shaders call `wrap_coord`
  and never write `((p % n) + n) % n` themselves (the lint rejects it).
  A kernel whose wrapped size is always a power of two (the render size, or it halved) may call
  `wrap_coord2_p2(p, n)` = `p & (n - 1)` (the same integers, no division) or `sample_off_p2`; it is
  opt-in per kernel and `wrap_coord` stays as it is, because changing a shared helper moves the NVIDIA
  driver's code for unrelated kernels by an ulp.
- Conversion to USD/Remix UVs (`v_usd = 1 - v`) happens only on export; see section 9.

### 3.3 Values

- `Color` is **linear** RGB in RGB; A is written as 1.0 and ignored. sRGB appears only in recipe hex
  constants (converted at compile time) and in exported 8-bit images (`BC7_UNORM_SRGB`, sRGB PNG).
- Fields are not clamped. Masks are expected in [0, 1], heights in "height units" (tiling) or metres
  (atlas); the statistics warnings (W2xx) report values outside the expected range.
- NaN and Inf are errors. The evaluator checks the final channels and, on a hit, bisects to the first node
  whose output contains one (E5xx).
- `Id` 0 means "no id / background".
- RNG: counter-based `lowbias32` (`patina/tex/wgsl/rng.wgsl`, numpy mirror `patina/tex/reference/rng.py`).
  A node's stream starts at `s = hash_seed(ctx.seed, params.seed)`; sub-streams use `hash_seed(s, k)`;
  per-lattice-point values are `hash2(s, ix, iy)` / `hash3(...)`; to [0, 1) with `u01(h)` (top 24 bits,
  exact). Hash values are bit-exact across devices (lavapipe and RTX 5080 both match numpy at 512, 2048,
  4096); float maths after them is not (up to 1.8e-7 off numpy on both, from fused multiply-add), so
  goldens compare floats with tolerances.

### 3.4 Readback and upload

- `queue.read_texture` / `queue.write_texture` with `bytes_per_row = bytes_per_texel * w`; wgpu-py pads to
  256 internally. The evaluator reads its outputs with `patina.core.evaluator.BatchReadback` instead:
  the texture-to-buffer copies (rows padded to 256 bytes) ride in the evaluation's last command buffer,
  one mappable buffer holds them all, one map. The buffer is kept for the next call only while a call
  needs at most `READBACK_KEEP_MAX` (256 MiB); a larger call (a 4K material) gets its own buffer, released
  after the call. Arrays are numpy `float32` (`uint32` for Id), shape `(h, w)` (Gray, Id), `(h, w, 2)` (Vec2)
  or `(h, w, 4)` (Color, Vec3), row 0 = top.
- Minimum field size 16 x 16; sizes are powers of two from 64 to 4096 (8192 allowed by the
  device: `max-texture-dimension-2d` is 16384 on lavapipe).

### 3.5 Device and errors (runner rules)

- Adapter: `patina.core.device.select_adapter()` with `PATINA_DEVICE=cpu|gpu|<name substring>`; only the
  Vulkan backend is enumerated (on macOS only Metal, which has no `cpu` adapter). Unset or `gpu`: DiscreteGPU, else IntegratedGPU, never lavapipe; `gpu` or a
  name with no match is E503. Unset with no hardware adapter at all uses lavapipe with W512. The
  `nvidia-smi` VRAM guard (W510/W511) runs whenever the chosen adapter is NVIDIA, also when it was named
  explicitly. `cpu` also sets `VK_LOADER_DRIVERS_SELECT=*lvp*` before the Vulkan instance
  exists, so the NVIDIA driver is never loaded in CPU runs. Tests default to `cpu`.
- Device: `create_device()` requests the adapter's own maximum for the limits in `REQUESTED_LIMITS`.
  (wgpu-py 0.33 already uses the adapter's value for any limit not given, unlike WebGPU's minimum
  defaults; patina passes them anyway so a wgpu-py change cannot lower them.) It enables
  `timestamp-query` when present and nothing else. Lavapipe limits that bind: 48 storage textures per
  stage, 128 MiB per storage-buffer binding, 2D textures up to 16384.
- `gpu` picks a discrete graphics card before a built-in one.
- Validation errors raise `GPUValidationError` synchronously in the call that caused them (shader module,
  pipeline, bind group, `encoder.finish()`, `queue.write_texture`).
- **A validation error inside `queue.submit` aborts the process** (Rust panic, SIGABRT, not catchable):
  destroyed texture or buffer, command buffer submitted twice, lost device. The evaluator therefore:
  never destroys a pool texture that a not-yet-submitted command buffer uses (destroy after submit is safe),
  never re-submits a command buffer, and builds a fresh encoder per evaluation.
- Tests load `patina.testing.pytest_plugin`: any record at WARNING or above on the `wgpu` logger fails the
  test; it resets wgpu-py's de-duplication counter first (after 10 identical messages wgpu-py stops logging
  them). Opt out with `@pytest.mark.allow_wgpu_log`.
- Timing: `patina.core.gpu_timing.GpuTimer` (timestamp writes per compute pass, ticks times
  `wgpuQueueGetTimestampPeriod`), fallback CPU wall time around submit plus `on_submitted_work_done_sync()`.
  With `profile=True` every dispatch gets its own compute pass (its own timestamps); without it, the
  dispatches of one command buffer share one pass (WebGPU makes each dispatch its own usage scope, so a
  write is still synchronised with the next dispatch's read). The uniform blocks (ctx per dispatch size,
  params per dispatch) and the tables of one evaluation live in one buffer each, bound at offsets aligned
  to `min-uniform-buffer-offset-alignment` / `min-storage-buffer-offset-alignment`; each binding sees the
  same bytes as its own buffer did. `EvalResult.stats["phase_ms"]` splits the host time.

---

## 4. Context

### 4.1 Ctx struct

Generated from `patina.core.uniforms.CTX_FIELDS`; bound at `@group(0) @binding(0)` for every node.

```wgsl
struct Ctx {
    size: vec2<u32>,        // (w, h) texels; w == h, power of two
    seed: u32,              // recipe global seed
    wrap: u32,              // 1 = tiling (wrap=True), 0 = atlas (wrap=False)
    texel_density: f32,     // atlas: nominal texels per metre at this render size; tiling: 0
    has_coverage: u32,      // 1 if a real coverage field is bound (atlas)
    has_island_id: u32,     // 1 if a real island_id field is bound (atlas)
};                          // offsets 0, 8, 12, 16, 20, 24; size 32
```

Python side: `Context(size=(w, h), seed, wrap, texel_density=0.0, coverage=None, island_id=None)`;
the evaluator packs it once per evaluation.

### 4.2 Optional atlas inputs

- `coverage`: Gray, 1 inside a UV island (at the texel centre), 0 in the gutter.
- `island_id`: Id, 1-based island index, 0 in the gutter.
- Every `neighbourhood=True` shader has both bindings (2.4). With `ctx.wrap == 1` they are 1 x 1
  dummies and the flags are 0; the shader must check the flag before reading them.

### 4.3 Length units

| | `wrap=True` (tiling) | `wrap=False` (atlas) |
|---|---|---|
| Lengths (`radius`, `gap`, `bevel`, `amount` of warp) | fraction of the tile width: `texels = L * ctx.size.x` | metres: `texels = L * ctx.texel_density` |
| Frequencies of 2D generators | integer count per tile (`Int`), so they wrap | W310 warning (2D generator in an atlas) |
| `fbm3d`, `worley3d` `scale` | n/a | cycles per metre, not periodic |
| Heights | height units; `relief` (fraction of tile width per unit) scales them for normals and `displace_in` | metres; `relief` is a check error |
| `add` / `subtract` depth | height units | metres |

- The host converts a `Length` param to texels before packing it (`f32` texels in Params). Shaders never
  see tile fractions or metres for lengths; they see texels. That keeps node code identical in both modes.
- Lengths of one texel or less are legal; the harness tests resolution stability from 512 up.
- Non-square canvases (later): lengths stay relative to `size.x`; nothing else changes.

### 4.4 Atlas materials

The texture half of an asset recipe (`material(...)` in a `.asset`) is an atlas material: `wrap=False`,
evaluated on the mesh's packed atlas by `patina.tex.atlas.evaluate_asset` (`docs/mesh.md`).

**IR.** The asset document's `nodes` hold the material graph, as in a tiling document, plus two node
types only an asset compile makes:

| Node | Params | Outputs | Meaning |
|---|---|---|---|
| `mesh_map` | `map`, plus `select` (part or material name) for the masks | `out` | an upload of a raster map or bake: `position`, `normal_ws` (Vec3: metres / unit world normal), `part_id`, `material_id`, `island_id` (Id), `coverage`, `ao`, `edge_convex`, `edge_concave` (Gray; edge maps are distances in metres), `part_mask`, `material_mask` (Gray, binary) |
| `triplanar_source` | `path` (a `.pat` relative to the asset), `scale` | `albedo`, `roughness`, `metallic`, `height` | the tiling recipe rendered once at the next power of two at or above `scale * texel_density` (64..2048) and uploaded; `height` is `H * relief * scale` metres |

`triplanar(path, position, normal, scale=1, sharpness=4)` in the language becomes one `triplanar_source`,
one hidden `triplanar_sample` per channel and a `surface`. `triplanar_sample` (category mesh) projects the
tile along the three world axes (x -> (y, -z), y -> (x, -z), z -> (x, -y); `scale` metres per tile) and blends
with weights `(|n_i| / max|n|)^sharpness`, normalised; an even blend where the normal is zero (gutter).
Hidden nodes are otherwise refused (E216); the evaluator allows `triplanar_sample` only when it runs with
an atlas context.

**Neighbourhood filters.** Every `neighbourhood=True` node has an atlas form
(`patina/tex/atlas_modes.py`, kernels in `wgsl/atlas/`): blur, sharpen, cavity, curvature, dilate, erode,
edge_detect, distance, bevel, directional_blur, slope_blur, smear, warp, ao.

- Taps count only on the centre texel's island (`island_id`); sums are divided by the weight of the kept
  taps (normalised convolution). Marches stop at the island border; distances (JFA) never cross islands.
  Nothing wraps around the atlas.
- Gutter texels (island 0) pass their input through; the gutter is filled at the end.
- Lengths are metres (4.3), `texels = L * ctx.texel_density` at the render size. Radii above 96 texels are
  clipped (W331); islands narrower than the radius get W330 (bevel strips: expected, not an error).
- `mirror`, `rotate90`, `repeat`, `offset` and `normal_from_height` are refused with E303 (no tile; no
  tangent frame). Point nodes run unchanged.
- The wrap=True kernels are untouched: tiling materials render bit-identically
  (`scripts/hash_renders.py` before/after).

**3D generators.** `fbm3d(position, scale, octaves, gain, mode, seed)` and `worley3d(position, scale,
jitter, ...)` (and `cracks3d`, which also reads the normal) read a Vec3 position in metres (normally `prop.position`); `scale` is cycles per metre, not
periodic. They are continuous across UV seams by construction. 2D generators (categories noise, pattern,
shape) in an atlas material warn W310; `white_noise` and constants are exempt.

**Finalize (section 10 in atlas mode).**

- Heights are metres; `relief` is E301. `material(wrap=True)` in an asset is E302, and so is a
  `wrap=False` document run without mesh maps.
- Normal (`atlas_normal`): height differences per texel along x and y on the texel's own island (central,
  one-sided at the border), turned into the world gradient in the triangle's plane and expressed in the
  exact per-triangle tangent frame the runtime builds (genTangSpace without vertex averaging):
  `T = normalize(Pu - N (N . Pu))`, `B = sign(dot(N x T, Pv)) * (N x T)`, where `Pu`, `Pv` are dP/dx and dP/dy
  of the triangle (y down the image) and `N` the interpolated normal. The frames come from the packed
  mesh's positions and UVs through the `triangle_id` raster (`mesh:frame_t`, `mesh:frame_b`), not from
  finite differences of the position map, so sheared, mirrored and rotated islands decode right. DX
  convention as in 10.3. Gutter and degenerate frames: (0, 0, 1) before the fill.
- AO: the island-aware height AO times the mesh's baked AO (`mesh:ao`) when the asset bakes it.
- Gutter fill (`atlas_fill`): every channel's gutter texel takes the value of the nearest covered texel
  (JFA over the whole atlas), so mip levels and bilinear filtering never pull in black. The height is
  normalised before the fill, so `height_range` is the islands' range.
- Layer statistics (W210, W212) count covered texels only; W210 in an atlas fires under 0.05 % of the
  mesh (a layer on one small part is meant to cover little).
- `EvalResult.material` gains `"relief": null`, `"height_units": "metres"`, `"depth"` = the height range in
  metres, `"normal"."frame": "genTangSpace per triangle"`, `"gutter_filled": true`.

**Atlas packing.** xatlas `rotate_charts` is on (`docs/mesh-uv.md`): turned charts can come out
mirrored, which the per-triangle bitangent sign handles.

**Seam check** (`patina/tex/seams.py`). For every UV seam edge (one 3D edge whose two triangles lie on
different islands) the channel is sampled bilinearly on both sides at points along the edge and compared
against a baseline: the larger of a one-texel step along the edge and a one-texel step perpendicular into
the triangle. The normal is compared through the height slope along the edge, decoded in each triangle's
own frame. Reported as the ratio of the seam differences' p90 to the baseline's p90
(`patina sheet FILE.asset --mode material` prints it). A 3D-only material stays under about 2; a 2D
generator laid over the atlas is 30-65.

---

## 5. Worker protocol

### 5.1 Process and lifetime

- **Launch**: `<toolchain>/blender/blender --background --factory-startup --python-exit-code 1 --python
  patina/mesh/blender_worker/worker.py -- --socket <path> --jobs-root <dir> [--parent-pid <pid>]
  [--allow-blender-version]`. stdin is `/dev/null`; stdout and stderr go to a log file the client owns
  (Blender prints banners to stdout, so stdio is never the protocol).
- **Version pin**: the worker exits with code 3 unless `bpy.app.version[:2] == (5, 2)` or
  `--allow-blender-version` is given. The client reads the full version with the `version` op and puts
  `bpy.app.version_string` into every cache key.
- **Socket**: the worker is the server. Path `$XDG_RUNTIME_DIR/patina-<client pid>-<8 hex>.sock`;
  created under `umask 0177` and `chmod 0600`; `listen(1)`. The client polls for the file, then connects.
  No `$XDG_RUNTIME_DIR` is an error, not a fallback to `/tmp`.
- **One client, one job at a time.** Requests on a connection are handled strictly in order; there is no
  pipelining or concurrency inside a worker. A second client (another CLI call) starts its own worker.
- **Parent death**: `PR_SET_PDEATHSIG = SIGTERM`, plus a daemon thread that polls every 0.25 s
  (`getppid()` changed, or `kill(parent, 0)` fails) and exits. SIGTERM removes the socket file and exits 0.
  Measured: gone at once with PDEATHSIG, 0.24 s with the poll alone; socket removed in both cases.
- **Shutdown**: `shutdown` op answers, then the worker closes the socket, removes the file and exits 0.
- **Crash or hang**: the client treats a closed socket, a non-zero exit or an op timeout as `E_WORKER_DIED` /
  `E_TIMEOUT`, kills the worker by PID (SIGTERM, then SIGKILL after 5 s), removes the socket file by its
  literal path, and starts a fresh worker on the next call. The failed call is **not** retried: it
  becomes diagnostic E504, so a job that crashes Blender cannot crash it twice. A worker that is found dead
  before a call is replaced without an error. Op timeouts are per op (table below).
- **Launch flags**: the client always passes `--parent-pid <its pid>`; `--jobs-root` is
  `<cache root>/v1/jobs`; `--debug-ops` (tests only) adds `debug_raise`, `debug_exit` and `debug_sleep` to
  the op table. The worker log is `<cache root>/v1/logs/worker-<pid>-<hex>.log`.
- **CLI vs MCP**: MCP keeps one worker warm for the session; the CLI starts one per invocation and relies on the
  disk cache. Spawn to socket ready is 0.3 s (1.2 s with a cold page cache).
- **Which thread forks**: `PR_SET_PDEATHSIG` fires when the *thread* that forked the worker exits, not the
  process. The client forks from the main thread, or else from one long-lived spawner thread
  (`patina.mesh.client.spawn`), so a worker started from a pool thread (the MCP server's tool calls) is not
  killed when that thread retires.

### 5.2 Framing

- Each message is a 4-byte **big-endian** unsigned length followed by that many bytes of UTF-8 JSON (no BOM).
- Maximum frame 64 MiB; larger frames are refused with `E_PROTO_FRAME` and the connection is closed. Bulk data
  never travels in JSON (section 1.4).

### 5.3 Messages

Request:

```json
{"v": 1, "id": 7, "op": "build_bevel_box", "job": "a3f9c2-crate-body",
 "args": {"size": [0.6, 0.3, 0.21], "bevel": 0.004, "segments": 2}}
```

| Field | Meaning |
|---|---|
| `v` | protocol version, 1 |
| `id` | client-chosen integer, echoed back |
| `op` | name from the op table; anything else is `E_OP_UNKNOWN` |
| `job` | job id `[A-Za-z0-9_-]+`; required for ops that read or write arrays. The job folder is `<jobs-root>/<job>/`. |
| `args` | op arguments, JSON only (numbers, strings, lists, objects); array inputs are named files in the job folder |

Success:

```json
{"v": 1, "id": 7, "ok": true, "ms": 1.9,
 "result": {"vertices": 120, "triangles": 108, "source_vertices": 56, "sharp_edges": 60},
 "arrays": {"position": {"file": "position.npy", "dtype": "float32", "shape": [120, 3]}, "...": {}},
 "job_dir": "/abs/path/out/blender_jobs/a3f9c2-crate-body"}
```

Failure (the worker stays alive and its scene is reset):

```json
{"v": 1, "id": 7, "ok": false, "ms": 0.2,
 "error": {"code": "E_ARG", "message": "size must be three positive numbers (metres)",
           "traceback": "only for E_OP_FAILED"}}
```

| Code | Meaning | Mapped to user diagnostics |
|---|---|---|
| `E_PROTO_VERSION` | `v` not supported | internal |
| `E_PROTO_FRAME` | frame too large | internal |
| `E_PROTO_JSON` | body is not valid JSON | internal |
| `E_OP_UNKNOWN` | op not in the table | internal (the compiler only emits known ops) |
| `E_ARG` | an argument is out of range or the wrong type | E411 (the compiler catches these first, E2xx/E4xx) |
| `E_GEOMETRY` | the op ran but produced something invalid (empty boolean, non-manifold where required) | E402 (boolean) or E411 |
| `E_OP_FAILED` | Python exception inside an op; `traceback` included | E506 (internal bug report) |
| `E_TIMEOUT`, `E_WORKER_DIED` | set by the client, never sent by the worker | E504; not retried, the next call starts a fresh worker |

Errors from `build` carry `"where"`: the name of the part whose shape failed, so the CLI can point at the
part's span in the recipe. Client-side codes besides the table: `E_BLENDER_VERSION` (worker exit code 3,
E412), `E_NO_BLENDER` / `E_NO_RUNTIME_DIR` (E413), `E_PROTO` (response id mismatch, E504).
Mesh diagnostics use E4xx/W4xx (section 8.1).

### 5.4 Array transport

- Arrays are `.npy` files (`numpy.save`, `allow_pickle=False`, C order) in the job folder; the response lists
  each with `file`, `dtype`, `shape`. The client loads with `allow_pickle=False` and checks dtype and shape.
- **Dtypes**: real values are `float32`; indices and ids are `uint32`. (Large
  indices as floats would lose exactness above 2^24, so ids and indices are `uint32`.)
- Inputs to the worker (for example xatlas UVs for the AO bake) are written by the client into the job folder
  before the request and named in `args` (`{"uv": "uv.npy"}`); the worker refuses names with `/` or `..`.
- Job folders live under the patina cache directory (section 7), never in `/tmp`; the client deletes a job folder
  once its arrays are loaded or cached.

### 5.5 Reset and isolation

- Before every op except `ping`, `version` and `shutdown`, the worker removes all objects, meshes, materials,
  images, textures, node groups, cameras, lights, curves and child collections, then
  `bpy.data.orphans_purge(recursive)` (counts are all 0 afterwards). This also removes the default
  Cube/Light/Camera that `--factory-startup` still loads.
- An op failure resets the scene before answering.
- Geometry ops use `bmesh` and the data API only. `bpy.ops` is allowed only in `bake_ao` and exporters.
- The worker executes only names from its op table; no argument is ever evaluated as code.

### 5.6 Op table

| Op | Args | Returns | Timeout |
|---|---|---|---|
| `ping` | - | `{pong}` | 5 s |
| `version` | - | Blender version list and string, Python, numpy, protocol | 5 s |
| `reset` | - | datablock counts | 10 s |
| `build_bevel_box` | `size` (m), `bevel` (m), `segments` | frozen mesh (section 2) | 30 s |
| `build` | `{"edge_angle": deg, "parts": [{"name", "shape"}]}`; a shape is `{"op", "args", "material"?, "inputs"?, "xf"?: {"at", "rotate", "scale"}, "post"?: [{"op": "array", "count", "step"} or {"op": "mirror", "axes"}]}` with `op` in `box`, `cylinder`, `sphere`, `plane`, `lathe`, `extrude`, `sweep` (primitives) or `bevel`, `subdivide` (one input), `boolean` (two inputs). Profiles travel as `{"points": [[x, y], ...], "closed": bool}`. Full argument list: `docs/mesh.md`. | `result.mesh` (the section 6 header), `result.stats` (`manifold`, `boundary_edges`, `nonmanifold_edges`, `degenerate_triangles`, `sharp_groups`, `source_vertices`) and the section 6 arrays | 60 s |
| `bake_ao` | `job` folder holding `position.npy`, `normal.npy`, `triangles.npy`, `uv.npy` (the packed frozen mesh); `size` (16-4096), `samples` (1-4096, default 128), `seed` (default 0), `distance` (m, default 0.2, the AO ray length), `threads` (0 = all) | `ao.npy`: `float32` (size, size), row 0 = top (v = 1), -1 where Cycles baked nothing; Cycles on the CPU, no denoising, margin 0. The one op that uses `bpy.ops` (`object.bake`) | 600 s |
| `read_usd_mesh` | `job` folder holding the USD file; `file` (plain `.usd`/`.usda`/`.usdc` name), `prim` (absolute path; default the first mesh prim in traversal order), `space` (`local` default, or `world`) | `points.npy` (`float32` N x 3, file units, as authored), `triangles.npy` (`uint32`, fan-triangulated, `leftHanded` flipped); `result`: `prim`, `mesh_prims`, `mesh_prim_count`, `up_axis`, `meters_per_unit`, `points`, `triangles`. Uses Blender's bundled `pxr`, no `bpy`. Unreadable file or prim: `E_GEOMETRY` (E414 on the main side) | 60 s |
| `shutdown` | - | `{bye}` | 5 s |

## 6. Frozen-mesh format

The output of every geometry op, and the only geometry the rest of the pipeline sees. xatlas, the wgpu UV-space
raster, the AO bake and the USD export all use these exact triangles.

**Space**: metres, right-handed, +Z up (patina's internal frame; profiles convert on export, section 3).

| Array | dtype | shape | Meaning |
|---|---|---|---|
| `position` | float32 | V x 3 | split-vertex positions |
| `normal` | float32 | V x 3 | unit corner normals (Blender `Mesh.corner_normals` after `shade_smooth` + `set_sharp_from_angle(edge_angle)`) |
| `triangles` | uint32 | T x 3 | vertex indices, **counter-clockwise seen from outside** (geometric normal agrees with the corner normals) |
| `tri_part` | uint32 | T | index into `result.parts` (names) |
| `tri_material` | uint32 | T | index into `result.materials` (slot names) |
| `sharp_segments` | float32 | E x 6 | sharp edge endpoints `(x0, y0, z0, x1, y1, z1)` |
| `sharp_convex` | uint32 | E | 1 convex, 0 concave |
| `sharp_part` | uint32 | E | part id of the edge |
| `sharp_normals` | float32 | E x 6 | the two adjacent face normals `(n1, n2)` |
| `sharp_group` | uint32 | E | edges of one feature line share a group id (dense from 0): the parallel sharp rails of a bevel strip, and sharp edges that continue through a vertex turning less than 30 degrees (a lathe rim, a bevelled cylinder rim). Bevel corner patches can join the strips that meet there. The edge-distance pass does not use it (a minimum over single segments; see the rules below). |
| `uv` | float32 | V' x 2 | added after xatlas, in the main venv; USD convention (origin bottom-left, v up) |
| `xref` | uint32 | V' | added after xatlas: the frozen vertex each atlas vertex came from (xatlas `vmapping`) |
| `tri_island` | uint32 | T | added after xatlas: 1-based UV island (xatlas chart) of each triangle; 0 only for a zero-area triangle xatlas ignored |

Rules:
- **Split vertices**: one vertex per distinct (source vertex, corner normal quantised to 1e-5). xatlas may split
  further at UV seams; afterwards `position`, `normal` and every per-vertex array are re-indexed through `xref`
  and `triangles` is replaced by xatlas's indices. Triangle count and order do not change.
- **Triangle order** is Blender's `loop_triangles` order after `bmesh.ops.triangulate(quad_method='BEAUTY',
  ngon_method='BEAUTY')`. It is identical across runs. Every later stage keeps it, so
  per-triangle data (ids, the Remix tangent frame) stays aligned.
- **Sharp edge**: a manifold edge whose face normals differ by at least `edge_angle` (default 20 degrees).
  Convex when the second face's centre lies behind the first face's plane. Boundary and non-manifold edges are
  never sharp edges; `check` reports them.
- **Ids**: `result.parts` and `result.materials` are ordered name lists; ids index them. A part's name is its
  `name=`, else the variable it was given to.
- **Result header** (JSON, in `result.mesh`): `{"frozen_mesh": 1, "units": "m", "up": "+Z", "handedness": "right",
  "winding": "ccw", "edge_angle_deg": 20, "counts": {"V", "T", "E"}, "parts": [...], "materials": [...],
  "blender": "5.2.6 LTS"}`. `frozen_mesh` is the format version.
- **On disk** (`.npz`, the mesh cache and `patina mesh -o`): `numpy.savez` (not compressed) with the arrays
  above by name plus `header`, a 0-d unicode array holding the header JSON (`json.dumps(..., sort_keys=True)`),
  which may carry extra keys (`stats`); readers ignore keys they do not know. Loads with
  `allow_pickle=False`.
- **Normals and sharp edges** are computed on the triangulated mesh: `shade_smooth()` +
  `set_sharp_from_angle(edge_angle)` for the corner normals; the sharp-edge test uses float64 triangle
  normals of the welded vertices (`dot(n1, n2) <= cos(edge_angle)`), so both agree.
- **Edge distance** (`edge_convex`, `edge_concave`, float32 metres, capped at `edge_max`, default
  0.05; gutter 0): per covered texel, the 3D distance from `position` to the nearest sharp segment that
  (1) has the texel's `part_id`, (2) has both face normals within 100 degrees of `normal_ws`,
  and (3) runs across the texel normal: `|dot(normal_ws, direction)| <= cos(60 degrees)`.
  Without rule 3 a thin shell's vertical corner edges reach the faces across the shell
  (the thin-lid test). `sharp_group` is not used: joining a bevel strip's rails or corner patches into one
  group changes nothing for a minimum over segments, and each rail counting on its own is what makes the
  strip read as an edge.

---

## 7. Cache keys and directory layout

### 7.1 What is cached (v1)

| Cache | Where | Key |
|---|---|---|
| Compiled pipelines | in process (dict) | `(node name, node version, sha256 of the full generated WGSL, workgroup size, device label)` |
| Mesh builds | disk | 7.2 |
| Bakes: Cycles AO (raw bake, before the coverage fix-up) | disk | 7.2 |
| UV-space raster maps, edge distance | not cached | cheaper to recompute (raster 0.4 s, edges < 0.1 s at 1024 on lavapipe) than to read |
| Capture ghost meshes | disk | 7.2 (`ghost`) |
| Triplanar source tiles | disk | 7.2 |
| Node textures | not cached | A full 512 re-render is cheap |

### 7.2 Disk keys

`key = sha256(canonical(record))` with canonical form from 1.4 and `record`:

```json
{"cache": 1, "kind": "bake",
 "subgraph": "<node key of the IR subgraph that produces the input, section 1.4>",
 "settings": {"map": "ao", "samples": 256, "size": 2048, "margin": 0, "seed": 0},
 "tool": {"blender": "<exact version string of the pinned LTS>", "patina": "0.1.0"},
 "device": "cpu"}
```

| `kind` | `subgraph` | `settings` | `tool` | `device` |
|---|---|---|---|---|
| `mesh` | key of the mesh IR subgraph | `{}` | Blender version, patina version, worker revision (`WORKER_REVISION` in `patina/mesh/build.py`, raised when the worker's output for the same IR changes) | none (`""`) |
| `bake` | `content_hash()` of the packed frozen mesh (the pack and `align_to` change the baked surface, so the build's key is not enough) | `{"map": "ao", "size", "samples", "seed", "distance", "margin": 0}` | Blender version (Cycles bakes), patina version | Cycles device (`cpu`/`optix`/`cuda`) or wgpu device class (`cpu`/`gpu`) |
| `ghost` | sha256 of the USD file's bytes | `{"prim", "space": "local"}` | Blender version (its `pxr`), patina version | none (`""`) |
| `triplanar_tile` | IR hash of the source `.pat` | tile size, seed | patina version | wgpu device class (`cpu`/`gpu`) |

The wgpu device class is in the key because lavapipe and the GPU agree only within tolerance (3.3);
a cached tile must stay bit-identical to a fresh render on the same device.

### 7.3 Directory layout

```
$PATINA_CACHE_DIR                      default: $XDG_CACHE_HOME/patina, else ~/.cache/patina
  v1/
    mesh/<key[0:2]>/<key>/meta.json    record above + created time + sizes
                          mesh.npz     (format: section 6)
    bake/<key[0:2]>/<key>/meta.json
                          <map>.npy    float32 (h, w) or (h, w, 4); uint32 for ids (ao.npy, raw, -1 = unbaked)
    ghost/<key[0:2]>/<key>/meta.json   record + the op's result (prim, mesh prims, up axis, metersPerUnit)
                           points.npy, triangles.npy
    triplanar_tile/<key[0:2]>/<key>/meta.json
                          <channel>.npy
```

- Writes are atomic: write into `<key>.tmp-<pid>` in the same parent, then `rename`.
- No automatic eviction in v1. `patina cache info` and `patina cache clear [--kind K]`.
- If the cache root is not writable, patina warns once (W530) and runs without the disk cache.
  Set `PATINA_CACHE_DIR` to a folder that can be written.
- `meta.json` holds the full key record, so a key can be re-derived and checked when read; a mismatch is
  treated as a miss.

---

## 8. Diagnostics

### 8.1 Code ranges

The letter is the severity: `E` error (nothing is rendered or written), `W` warning (rendered, but likely
not what was meant), `I` info.

| Range | Stage | Examples |
|---|---|---|
| E100-E199 | Syntax and whitelist | E100 parse error, E101 forbidden construct (loop, import, conditional), E102 forbidden attribute access, E103 `def` without a single `return` |
| E200-E299 | Names, types, values | E201 unknown node (did-you-mean), E202 unknown parameter, E203 missing required input, E204 type mismatch (Gray vs Color), E205 value out of range, E206 non-integer frequency, E207 `below` outside a layer, E208 `mask_of` names a later or missing layer, E209 missing `material(...)`, E210 NaN/Inf literal, E217 recipe or IR document over a size limit |
| W200-W299 | Texture statistics (render time) | W210 mask nearly empty, W211 retired (never used), W220 clipped channel, W230 height uses little of its range, W231 height outside a fixed `height_range` (clipped), W240 metallic between 0.1 and 0.9 over large areas, W250 albedo outside plausible PBR range, W260 angle snapped to a tileable direction, W280 normal map very steep, W281 normals not unit length; compile time: W270 two seeded generators with the same type, parameters and seed |
| E300-E399 / W300-W399 | Atlas (`wrap=False`) | E301 `relief` given in an atlas material, E302 atlas material without its mesh (or `wrap=True` in an asset), E303 node not available in atlas materials, E304 triplanar source cannot be used, W310 2D generator in an atlas, W311 3D noise finer than the texels, W320 island texel density more than 20% off nominal, W330 island narrower than the filter radius, W331 atlas filter radius clipped, W340 displacement enabled on an atlas export |
| E400-E499 / W400-W499 | Mesh, worker, bakes. E401-E429/W401-W429: Blender worker side; E430-E449/W430-W449 and W420: frozen mesh, UV pack, UV-space raster | E401 unknown part name, E402 boolean failed, W410 triangle count over budget, W420 UV overlap, E430 malformed frozen mesh, E431 winding against the normals, W430 zero-area triangles, E432 islands do not fit the atlas, E433 bad atlas settings, E434 raster size out of range, E435 mesh has no atlas |
| E400-E499 / W400-W499 | Mesh, worker, bakes | E401 unknown part name, E402 boolean failed, E403 unknown material name, E404 part has no name, E405 duplicate part name, E406 bad name, E407 bad profile, E408 transform given twice, E409 bad or missing mesh, E410 unknown or missing mesh map, E411 geometry op failed, E412 wrong Blender version, E413 worker cannot start, W410 triangle count over budget, W411 mesh not closed, W412 triangles without area. B1 UV agent: E430-E449, W430-W449, W420 UV overlap. B2 (E414-E419, W413-W419): E414 capture ghost cannot be read, E415 capture or align_to given twice, E416 bake failed, W413 mesh and ghost sizes differ by more than 10%, W414 capture has several mesh prims, W415 mesh off its ghost without align_to |
| E500-E599 / W500-W599 | Device and runtime | E501 NaN/Inf in a node output (names the node), E502 wgpu validation error, E503 `PATINA_DEVICE` matches no adapter, E504 worker crashed, E505 texture pool budget exceeded, W510 VRAM guard fell back to lavapipe, W511 free VRAM unknown (`nvidia-smi` unavailable), W512 `PATINA_DEVICE` unset and no hardware GPU visible (lavapipe used), W530 disk cache not writable |
| E600-E699 / W600-W699 | Export and files | E601 output path not writable, E602 encoder (`bc7enc_rdo`) failed, E603 bad export argument (size, profile, key, normal), W610 `displace_in` above 0.2, W611 bc7enc missing (uncompressed DDS), W612 `displace_in` clamped to 0.2, W613 no `--key` (placeholder material key) |

Codes are stable: a retired code is never reused. Each code has a doc entry generated into `docs/`.

### 8.2 JSON shape

`--json` prints one object:

```json
{
  "ok": false,
  "ir_hash": "9f2c...e1",
  "diagnostics": [
    {
      "code": "E202",
      "severity": "error",
      "message": "levels(): unknown parameter 'low'",
      "hint": "did you mean 'in_lo'? signature: levels(x, in_lo=0, in_hi=1, gamma=1, out_lo=0, out_hi=1)",
      "file": "painted_metal.pat",
      "span": [31, 22, 31, 25],
      "node": "n7",
      "related": [{"file": "lib/wear.pat", "span": [4, 5, 4, 30], "message": "inside macro 'edge_wear'"}],
      "data": {"param": "low", "suggestions": ["in_lo"]}
    }
  ]
}
```

| Key | Required | Meaning |
|---|---|---|
| `ok` | yes | `true` when there is no `E` diagnostic. |
| `ir_hash` | when compiled | IR hash (1.4); absent if compilation failed. |
| `code` | yes | `E202` etc. |
| `severity` | yes | `error`, `warning`, `info` (matches the letter). |
| `message` | yes | One plain sentence; names the node or parameter. |
| `hint` | no | What to do instead. |
| `file`, `span` | when known | Span as in 1.2 (1-based line and column, code points). |
| `node` | when known | IR node id. Render-time diagnostics have it whenever one node was running (E205 parameter checks, E501, E502 from a pipeline or a pass, E505); document-level checks (size, seed, `wrap`, E217) and wgpu log messages collected after the submit have none. |
| `related` | no | Further locations (macro bodies, the layer a `mask_of` points to). |
| `data` | no | Machine-readable details per code (statistics values, suggestions, timings). |

- All diagnostics of a stage are collected in one pass, not only the first. Stages: syntax, names/types/values,
  render. Later stages run only when earlier ones have no errors.
- Order: by `file`, then `span`, then `code`; render-time diagnostics without a span come last, in node order.
- Text form (default), one diagnostic per entry:

```
E202 painted_metal.pat:31:22  levels(): unknown parameter 'low'
     did you mean 'in_lo'?   signature: levels(x, in_lo=0, in_hi=1, gamma=1, out_lo=0, out_hi=1)
```

---

## 9. Remix profile record

One record per game. **fact**: follows from the runtime's source. **expected**: read from the source and from a mod that works in the game;
check it in the game when something looks wrong.

```json
{
  "name": "remix:fallout4",
  "units_per_metre": 70.0,
  "up_axis": "Z",
  "point_transform": "scale 70, no rotation (patina is Z-up metres)",
  "handedness": "rightHanded",
  "front_face": "ccw",
  "double_sided_default": false,
  "uv_convention": "usd_st_bottom_left",
  "uv_v_flip_on_export": false,
  "normal_encoding": "octahedral_hemisphere",
  "normal_y": "down",
  "tangent_frame": "per_triangle_genTangSpace",
  "write_tangents": false,
  "stage_metadata": {"upAxis": "Z", "metersPerUnit": 0.0142857142857},
  "textures": {"albedo": "BC7_UNORM_SRGB", "emissive": "BC7_UNORM_SRGB", "normal": "BC5_UNORM",
               "roughness": "BC4_UNORM", "metallic": "BC4_UNORM", "height": "BC4_UNORM",
               "dds_header": "DX10", "mips": "full chain"},
  "layout": {"mesh_prim": "/RootNode/meshes/mesh_<HASH>", "preserveOriginalDrawCall": 0,
             "replacement_child": "replacement", "material_prim": "<asset>/Looks/mat_<name>",
             "shader": "AperturePBR_Opacity"}
}
```

| Field | Value | Source | Status |
|---|---|---|---|
| `units_per_metre` | 70 | Fallout 4 convention; a working test mod scales by 70 | **expected** |
| `up_axis` | Z | a working test mod maps its Y-up to the game's Z-up; `stage_metadata` is written for tools but ignored by the runtime (only `rtx_game_capturer.cpp:1184` writes it) | **expected** |
| `handedness` | `rightHanded`, always authored | the runtime takes right-handed only when `GetOrientationAttr().Get()` succeeds with `rightHanded` (`usd_mesh_importer.cpp:129,183`). pxr's `Get` also succeeds on the schema fallback, which is `rightHanded` (checked with pxr 0.26.3), so an unauthored orientation is right-handed too; authoring it keeps that independent of fallbacks | fact |
| `front_face` | counter-clockwise seen from outside | planes with `cross(p1-p0, p2-p0)` along their normals render single-sided in a working mod; for `rightHanded` the runtime stores each triangle as `(i0, i2, i1)` (`hd/usd_mesh_util.cpp:54-56,109`, `next = {2, 1}` unless flipped) and sets `VK_FRONT_FACE_CLOCKWISE` (`rtx_mod_usd.cpp:2418`), so a counter-clockwise authored triangle is front-facing; shading flips vertex normals to the view-facing side of the triangle (`surface_interaction.slangh:494-496`), so they must agree with the winding | **expected** |
| `uv_convention`, `uv_v_flip_on_export` | USD `st`, origin bottom-left, v up; the exporter writes `v = 1 - row/H` and nothing else | the runtime flips on load, `v' = 1 - v` (`usd_mesh_importer.cpp:522-523`); labels in a working mod use this convention and read correctly in the game | **expected** |
| `normal_encoding` | octahedral hemisphere: `q = n / (|x|+|y|+z)`, `p = (q.x+q.y, q.x-q.y)`, stored `p*0.5+0.5` in R, G | decoder `packing.slangh:324-330` (`t = ((p.x+p.y)/2, (p.x-p.y)/2)`, `z = 1-|t.x|-|t.y|`), called through `unsignedOctahedralToHemisphereDirection` (`packing.slangh:367-372`) from `opaque_surface_material_interaction.slangh:1141` unless the API-only `NORMAL_TANGENT_XY` flag is set | fact |
| `normal_y` | **down** (DirectX style): +y of the decoded tangent normal points down the image (increasing row) | `genTangSpace` (`math.slangh:415-500`) builds T = dP/du and B = dP/dv' with v' = 1 - v, i.e. the image-down direction (raw bitangent `math.slangh:448`, sign match `math.slangh:496-499`); the shader applies `normal = T*x + B*y + N*z` (`opaque_surface_material_interaction.slangh:1144-1146`, `worldToTangent` rows T, B, N at line 965); OpenToolkit negates Y for OpenGL input (`godot_extension.cpp:122`) | **expected** |
| `tangent_frame`, `write_tangents` | per triangle from UVs; mirrored islands handled by the bitangent sign; no tangent primvar | `math.slangh:496-499` | **expected** |
| `textures.albedo` | `BC7_UNORM_SRGB` (DXGI 99) | USD textures load with `ColorSpace::AUTO` (`rtx_mod_usd.cpp:647`), so the DDS format decides whether the GPU decodes sRGB (`rtx_texture.cpp:147`) | open question: some working mods use DXGI 98 (`BC7_UNORM`) |
| `layout` | mesh replacement under `RootNode/meshes/mesh_<HASH>` with `preserveOriginalDrawCall = 0` and a `replacement` child that references the asset; materials inside the asset (`<asset>/Looks/mat_<name>`), bound with a path inside the asset | the layout of a working mod | **expected** |

`RootNode/Looks/mat_<KEY>` in a `mod.usda` is the slot for **replacing a game material** keyed by its texture
hash. A new asset's own material does not go there: a binding from inside a referenced asset to a prim outside
it does not survive the reference. Exports put the material inside the asset.

---

## 10. Layer stack and the evaluated material

### 10.1 IR of the material constructs

These four are
**bundle nodes**: the registry lists them (`BundleDecl`, category `stack`, version 1) but they have no
shader. The evaluator expands them into field nodes before it dispatches anything
(`patina/core/stack.py`, 10.3).

| Node | Inputs | Params | Outputs |
|---|---|---|---|
| `surface` | optional, one per channel it sets: `albedo` (Color), `roughness`, `metallic`, `height`, `opacity` (Gray), `emissive` (Color) | none | `out` (Surface) |
| `layer` | `below` (the stack under it: the previous layer's `stack`, or the base surface's `out`), `surface` (Surface), optional `mask` (Gray) | `name` (string, unique), `height` (object: `{"mode": M, ...}`), `opacity` (float 0..1), optional `blend_albedo` (`"normal"` default, or `"multiply"`; the compiler writes it only when not `"normal"`), optional `small` (bool, default false; written only when true: no W210 unless the layer covers less than one texel's worth) | `stack` (Stack), `mask`, `alpha` (Gray) |
| `below` | `stack` (the stack under the layer that reads it) | `channel`: `height`, `albedo`, `roughness`, `metallic`, `emissive`, `opacity`, `normal`, `curvature`, `ao` | `out` (type of the channel) |
| `material` | `stack` (the last layer's `stack`, or the base surface's `out`) | `relief` (0..0.5, default 0.01), `wrap` (`true` in a `.pat`; an asset's material is always `false`, 4.4, E302), `ao_radius` (0.005..0.25, default 0.05), optional `height_range` (`[lo, hi]`, lo < hi, within +-10000; written only when given) | `albedo`, `roughness`, `metallic`, `height`, `normal`, `ao`, `emissive`, `opacity` |

- `layer.params.height` modes and their parameters (all floats; defaults in brackets):
  `add` (`thickness` [1]), `subtract` (`depth` [1]), `height_max` / `height_min` (`level` [0], `scale` [1],
  `softness` [0]), `height_blend` (`level` [0], `scale` [1], `range` [1], `softness` [0.1]),
  `replace` (`level` [0], `scale` [1]), `keep` (none). No mode given means `keep`.
- `mask_of("x")` / `alpha_of("x")` are references `"<layer x id>.mask"` / `".alpha"`; no node.
- A value that reads `below` or an earlier layer is lowered once per layer that uses it.
- `doc.outputs` maps each material channel to `"<material id>.<channel>"`.

### 10.2 The maths

**State.** After `k` layers the stack is `S_k = (H, C)`.
- `H` is an unbounded float32 height field in "height units".
- `C` holds the channels: albedo (linear RGB), roughness, metallic, emissive, opacity.
- `S_0` comes from the base surface. Defaults: height 0, albedo 0.5, roughness 0.5, metallic 0, emissive 0, opacity 1.

**Layer inputs.**
- mask `m`, clamped to [0, 1] and multiplied by the layer's `opacity`;
- the layer surface's channels `C_L`, only those it defines;
- the layer's height profile `p`, defaulting to 1 when the surface has no height;
- a height mode.

`smoothstep(a, b, x)` is the usual cubic. `s` is softness, in height units.

| Mode | In words | Candidate height | Coverage `alpha` | New height `H'` |
|---|---|---|---|---|
| `add(thickness=t)` | add | n/a | `m` | `H + m * t * p` |
| `subtract(depth=d)` | subtract (carve) | n/a | `m` | `H - m * d * p` |
| `height_max(level=l, scale=t, softness=s)` | max (fill up) | `Hc = l + t * p` | `m * smoothstep(-s, s, Hc - H)` | `H + alpha * (Hc - H)` |
| `height_min(level=l, scale=t, softness=s)` | press in | `Hc = l + t * p` | `m * smoothstep(-s, s, H - Hc)` | `H + alpha * (Hc - H)` |
| `height_blend(level=l, scale=t, range=r, softness=s)` | height-blend | `Hc = l + t * p` | `smoothstep(-s, s, (Hc - H) + (2m - 1) * r)`, then endpoint fix | `H + alpha * (Hc - H)` |
| `replace(level=l, scale=t)` | plain lerp | `Hc = l + t * p` | `m` | `H + m * (Hc - H)` |
| `keep()` | no height change | n/a | `m` | `H` |

What each mode is for:
- **`add`** deposits material on top: paint, dust, moss.
- **`subtract`** carves into whatever is below: rust pits, scratches, wave grooves, erosion. The profile `p` is any generator.
- **`height_max`** shows the layer only where its own surface is higher than what is there: sand between cobbles, water in low spots, mortar. With `s -> 0` it is a hard `max`.
- **`height_min`** is the mirror: stamping or pressing a shape in.
- **`height_blend`** turns a soft mask into a height-following edge.
  - At `m = 0.5` it is a pure height comparison.
  - As `m` goes to 1 the layer wins even where it is up to `r` lower; as `m` goes to 0 it loses even where it is up to `r` higher.
  - Defaults: `r = 1.0`, `s = 0.1`.
  - Endpoint fix, so mask 0 and mask 1 are exact: `alpha = alpha * smoothstep(0, 0.02, m)`, then `alpha = 1 - (1 - alpha) * smoothstep(0, 0.02, 1 - m)`.

The details:

- **Mask and opacity.** `m0 = clamp(mask, 0, 1)` (1 when unbound) and `m = m0 * opacity`. The `mask`
  output is `m`.
- **Coverage.** For `add`, `subtract`, `height_max`, `height_min`, `replace` and `keep`, coverage
  `alpha` is computed from `m`, exactly as in the table. For `height_blend`, `alpha` is computed
  from `m0`, endpoint fix included, and then multiplied by `opacity`.
- **Profile.** `p` is the layer surface's height, or 1 if the surface has none. The candidate height
  is `Hc = level + scale * p`.
- **Softness.** `smoothstep(-s, s, x)` is the usual cubic. With `s = 0` it is a hard step: 1 for
  `x > t`, 0 for `x < -t`, and 0.5 in the tie band `|x| <= t`, with
  `t = 4 * 2^-23 * max(1, |H|, |level|, |scale * p|)` (height_blend also takes `range` into the max).
  The band keeps an intended tie (`Hc == H`) at 0.5 on every device: a driver that fuses
  `level + scale * p` into one FMA moves `Hc` by an ulp or two.
- **Channels.** Every channel the layer surface sets, except height:
  `C' = C + alpha * (C_L - C)`. Albedo is blended in linear RGB. A per-channel weight exists in the
  node (`stack_mix.weight`) but has no recipe syntax yet.
- **Albedo multiply.** With `blend_albedo="multiply"` the layer's albedo target is `C * C_L`
  (per channel, linear RGB): `C' = C + alpha * (C * C_L - C)`. Only albedo; the other channels
  stay as above. The node is `stack_mix` with `mode="multiply"` (an Enum after `weight`).
- **Unset channels.** The base fills what it leaves out: height 0, albedo linear 0.5, roughness 0.5,
  metallic 0, emissive 0, opacity 1.
- **Finalize.**
  - `height` = `(H - lo) / (hi - lo)`, with `lo` and `hi` the minimum and maximum of the final
    `H`; it is 0 when `hi == lo`.
  - `normal` = `normal_from_height(H, relief, convention="dx")` decoded to a unit vector.
  - `ao` = `ao(H, relief, radius=ao_radius)`.
  - `below.normal`, `below.ao` and `below.curvature` (`curvature(...).signed`, default parameters)
    are computed in the same way from that layer's stack.

### 10.3 The evaluated material (what `evaluate()` returns)

`evaluate(doc, size=..., outputs=None)` on a material document. `outputs=None` means every material
channel.

`EvalResult.fields[name]` is a numpy array as in 3.4:

| Channel | Field | Content |
|---|---|---|
| `albedo` | Color `(h, w, 4)` | linear RGB, A = 1 |
| `roughness`, `metallic`, `opacity` | Gray `(h, w)` | as blended, not clamped |
| `emissive` | Color `(h, w, 4)` | linear RGB |
| `height` | Gray `(h, w)` | normalised to 0..1 (10.2) |
| `normal` | Vec3 `(h, w, 4)` | unit tangent-space XYZ in -1..1, W = 0. **DirectX convention**: +Y points down the image (row 0 is the top), so the top side of a raised dome has y < 0. z > 0. Not encoded: the exporter makes octahedral (section 9) or `0.5 + 0.5 n` RGB. |
| `ao` | Gray `(h, w)` | 1 = open |

`EvalResult.material` is present when at least one material channel was requested, else `None`:

```json
{"relief": 0.012, "wrap": true, "ao_radius": 0.05,
 "height_range": [-0.21, 1.07],
 "depth": 0.01536,
 "normal": {"space": "tangent", "convention": "dx", "encoding": "xyz"},
 "layers": [{"name": "paint", "index": 0, "node": "n31", "mode": "add",
             "channels": ["height", "albedo", "roughness", "metallic"],
             "coverage": 63.2, "visible": 41.0, "on_top": 38.5, "mask_mean": 70.1,
             "mask": "n31.mask", "alpha": "n31.alpha"}],
 "base_on_top": 12.4}
```

- `height_range` is in raw height units before normalisation; it is for USD displacement. With
  `material(height_range=(lo, hi))` it is that fixed range: the height is `clamp((H - lo) / (hi - lo),
  0, 1)` (hidden node `stack_hrange`), the record adds `measured_range` (the height's own min and max)
  and `height_range_fixed: true`, and W231 reports a height outside the range.
- `depth` is `(hi - lo) * relief`, as a fraction of the tile width.
- Per layer:
  - `channels`: what the layer writes. `height` is listed unless the mode is `keep`.
  - `coverage`: percent of the tile, the mean of `alpha`.
  - `mask_mean`: the mean of `m`.
  - `visible`: the mean of `alpha` times `(1 - alpha)` of every later layer that overwrites
    everything this layer writes. A later layer covers `height` only in `height_max`, `height_min`,
    `height_blend` and `replace`.
  - `on_top`: the mean of `alpha` times `(1 - alpha)` of every later layer, whatever it writes:
    where this layer is the uppermost one showing. `base_on_top` (material record) is the mean of
    `(1 - alpha)` over all layers; it and the layers' `on_top` add up to 100.
  - `small: true` when the layer was marked `small=True`.
- The statistics are GPU reductions (16 x 16 blocks, then 2 x 2 sums) read back as 1 x 1 fields.
- Statistics warnings are appended to `EvalResult.warnings` (8.2 dicts; `node` = the layer's or the
  material's IR id; `data` holds `layer`, `coverage`, `visible` or `height_range`):
  - W210: a layer's coverage is under 0.5 % of the tile; for a `small` layer, under one texel's
    worth. `data` adds `mode`, `mask_mean`, `small`. The CLI (and so the MCP server) then rewrites
    its hint with the measured cause (`patina/core/explain.py`, one extra evaluation of the values
    involved) and adds `data.causes`, `data.factors`, `data.mask_range`, and for height-comparing
    modes `data.height_below`, `data.layer_height`, `data.suggested_level`.
  - W212: a layer that writes channels covers at least 0.5 %, but under 0.5 % stays visible.
  - W230: the material's height is flat, although the base or some layer sets a height.

**Extra output names**, accepted by `evaluate(outputs=[...])` on material documents and resolved
by the expansion:

| Name | Meaning |
|---|---|
| `layer:<name>.mask`, `layer:<name>.alpha` | that layer's `m` and `alpha` |
| `layer:<name>.<channel>` | the stack after that layer: `height` (raw units), `albedo`, `roughness`, `metallic`, `emissive`, `opacity`, and `normal`, `ao`, `curvature` derived from its height |
| `base.<channel>` | the same for the stack before any layer |
| `n31.mask`, `n31.alpha` | the IR references of a `layer` node |

**Expanded nodes.**
- Their ids are `<bundle id>:<part>` (`n31:h`, `n31:albedo`, `n40:hn`).
- Diagnostics report them as the bundle id, with `data.part` set to the part.
- The internal field nodes are **hidden** nodes of the global registry
  (`patina/tex/nodes/stack_internal.py`, declared with `hidden=True`):
  `stack_height`, `stack_mix`, `stack_occlude`, `stack_decode_normal`, `stack_hnorm`, `stack_stats`.
  - `Registry.lookup`, `names()`, iteration and `in` skip hidden nodes, so recipes (E201 unknown name),
    `patina nodes` and `describe` never see them. `Registry.lookup_internal(name)` finds them (the
    evaluator), and `Registry.all_nodes()` lists them (the property harness).
  - IR documents cannot name them either: the evaluator accepts them only from the stack expansion
    and refuses them elsewhere as an unknown node type (E216). `Evaluator.evaluate(...,
    allow_internal=True)` lifts this for tests and the property harness.
  - `tests/test_node_properties.py` runs every property check on them, fresh-process included.
- `NodeDecl.output_sizes` (`{output: (w, h)}`) declares fixed-size outputs, such as the 1 x 1
  reductions. The evaluator allocates those outputs at that size. A fixed-size output can only be
  requested; an IR edge from one into a node input is E204.

---

## 11. Export

`patina/export/` (docs/export.md). The library entry points, for the CLI and the MCP server:

```python
from patina.export import export_material, export_material_full, ExportError, ExportedFile, ExportResult

export_material(recipe, out_dir, size=2048, profile="png", key=None, normal=None, *,
                device=None, clamp_displace=False, normal16=False, name=None) -> list[ExportedFile]
export_material_full(<same arguments>) -> ExportResult
```

| Argument | Values |
|---|---|
| `recipe` | `str` / `PathLike` path to a `.pat` or IR `.json` file, or the recipe text itself (a `str` with a newline, or one that is not an existing file and does not end in `.pat`/`.json`) |
| `out_dir` | created if missing; files of the same names are overwritten |
| `size` | power of two, 16..8192 (E603) |
| `profile` | `"png"`, `"remix"`, `"remix-png"` (E603) |
| `key` | `None` or 16 hex digits, `mat_` prefix accepted; stored upper case (E603) |
| `normal` | `None` (profile default: `gl` for png, `octa` for the remix profiles), `"dx"`, `"gl"`, `"octa"` (E603) |

- `ExportedFile(path: Path (absolute), bytes: int, kind: "png"|"dds"|"usda"|"json", channel: str | None)`,
  frozen. `ExportResult(files, warnings (8.2 dicts), timings (ms), material (EvalResult.material),
  settings)`.
- Errors: `ExportError(code, message, hint=None, data=None)` with `.code`, `.message`, `.hint`, `.data`,
  `.diagnostic` (E601, E602, E603); `patina.cli.RecipeErrors` (compile errors, E209 without
  `material(...)`); `patina.core.evaluator.EvaluationError` (render errors, E503 included).
- Every export writes `out_dir/export.json`: `{"patina_export": 1, "settings", "timings", "warnings",
  "material", "files": [{"path" (relative), "bytes", "kind", "channel"}]}`.
- Encodings: albedo and emissive sRGB (PNG `sRGB` chunk; DDS `BC7_UNORM_SRGB`); everything else
  linear. PNG 8-bit, height 16-bit. DDS: our DX10 container (148-byte header, `mipMapCount` = full
  chain, `DDSD_LINEARSIZE` for block formats, `DDSD_PITCH` otherwise), normal `BC5_UNORM`
  octahedral, roughness/metallic/height `BC4_UNORM`; uncompressed fallback `R8G8B8A8_UNORM_SRGB`,
  `R8G8_UNORM`, `R8_UNORM` (W611).
- Mips: 2 x 2 box in linear space on the GPU; normals averaged and renormalised; 8-bit
  quantisation `floor(clamp(v, 0, 1) * 255 + 0.5)`.
- Octahedral Y: the evaluator's DirectX normal is written unchanged (`OCTA_NORMAL_Y = "down"`, section
  9 `normal_y`); `PATINA_OCTA_Y=up` negates y for one run.
- Remix USD: section 9 layout. `material.usda` defines `/Looks/mat_<name>` (for assets);
  `mod.usda` defines `/RootNode/Looks/mat_<KEY>` inline (game-material replacement) with stage
  metadata `upAxis = "Z"`, `metersPerUnit = 1/70`. `displace_in = (H_max - H_min) * relief` from the
  material record, `displace_out = 0`; no height inputs for a flat material; no AO.

## 12. Asset export

`patina/usd/` (mesh writer, profiles, runtime model), `patina/export/asset.py`, `patina/export/glb.py`
(docs/asset-export.md).

```python
from patina.export.asset import export_asset, write_asset_files, resolve_settings, AssetExportResult
export_asset(recipe, out_dir, *, size=None, format=None, profile=None, replaces=None, double_sided=None,
             subsets=None, device=None, worker=None, use_cache=True, material_fn=None, fallback_preset=None,
             name=None, allow_blender_version=False, lods=0) -> AssetExportResult   # files, warnings, timings, settings,
                                                                           # material, state (AssetState)
```

- **IR**: an asset document may carry `export` (from the recipe's `export(...)`): `{"format": "usda" | "glb" |
  "usda+glb", "profile": "remix:fallout4" | "remix:metres", "replaces": "mesh_<16 upper hex>" | null,
  "textures": "dds", "double_sided": bool, "subsets": "none" | "parts" | "materials", "displacement": bool}`,
  every key present. Not in the mesh build key (7.2). Arguments override it; `displacement: true` is E609.
- **Atlas material** comes from `patina.tex.atlas.evaluate_asset(state, size, device=...)`:
  10.3 shapes, gutter filled, normal DirectX style in the `genTangSpace` frame. Without it, only
  `fallback_preset` (W615) or `material_fn` (tests) can export.
- **Files**: `mod.usda`, `asset.usda`, `material.usda`, `textures/<name>_{albedo,normal,roughness,metallic
  [,emissive]}.dds`, `png/<name>_*.png` (plus `ao`), `<name>.glb`, `export.json` (`{"patina_asset_export": 1,
  "settings", "timings", "warnings", "material", "mesh", "files"}`). No height map unless displacement.
- **Layout** (section 9): `/RootNode/meshes/mesh_<HASH>` (`def Xform`, `int preserveOriginalDrawCall = 0`) with a
  `replacement` child that references `./asset.usda</<name>>`; `asset.usda` default prim `/<name>` (`kind =
  "component"`) with `Looks` (references `./material.usda</Looks>`) and the mesh `<name>_mesh` bound to
  `/<name>/Looks/<material prim>`. No transforms; points in profile units.
- **Mesh prim**: as docs/asset-export.md "The mesh" (points, triangles, authored `orientation = "rightHanded"`
  and `doubleSided`, `normals` and `primvars:st` with `interpolation = "vertex"`, `subdivisionScheme = "none"`,
  `MaterialBindingAPI`). Optional `GeomSubset`s (`elementType "face"`, `familyName "materialBind"`, family type
  `partition`) must hold every face exactly once.
- **Material prim of an asset**: `mat_<name>`, or `mat_patina_<name>` when `<name>` starts with a hex digit
  (the runtime's `getNamedHash` would key it by that number). Also used by `material.usda`.
- **Profiles** (`patina.usd.profiles`): `remix:fallout4` 70 units per metre Z up; `remix:metres` 1, Z up. Both
  write stage metadata `upAxis`, `metersPerUnit` (ignored by the runtime).
- **GLB**: glTF 2.0, +Y up (`(x, z, -y)`), `v = 1 - v`, base colour + ORM (R AO, G roughness, B metallic), and the
  normal map turned from the `genTangSpace` frame to MikkTSpace with `TANGENT` (`patina/export/frames.py`; needs meshoptimizer, else W617
  and `asset.extras.normal_map`). `patina/export/scene.py`: pieces that repeat (models and shapes) and levels of detail.
- **Codes**: W614 placeholder mesh hash, W615 interim material, W617 left out of the GLB without meshoptimizer, W618 fewer levels of detail than asked for; E603 extended to the asset arguments.

## 13. Scanned surface sets (`scan`)

`patina/tex/scan.py` (host side: resolving, units, sampling, cache), `patina/tex/nodes/scan.py`
(the `scan` bundle declaration and the hidden `stack_detail_normal`), docs/language.md "Scanned surfaces".

- **IR record.** `{"type": "scan", "version": 1, "params": {"set": str, "repeat": [x, y], "rotate": 0 | 90 |
  180 | 270, "offset": [x, y], "unit": "mm" | "cm" | "m", "normal_y": "gl" | "dx", "size_m": [w, h],
  "height_m": float}, "inputs": {}}`, every key present. Outputs: `albedo` (Color, linear), `roughness`,
  `height` (units), `ao`, `normal` (Vec3, unit, DirectX), `normal_x`, `normal_y`, `normal_z` (Gray),
  `detail` (Vec2). `size_m` and `height_m` (metres from the lowest to the highest point) are what the compiler
  read from the set; the evaluator reads the files again.
- **Evaluation.** Before the stack expansion, `prepare_document` replaces each `scan` record with a
  `__feed__` record of the same id and uploads only the outputs some edge or requested name uses. The
  arrays are computed on the host (numpy + Pillow), so CPU and GPU devices get identical bytes. Errors
  are E218/E219/E220 with `node` set; W290 is returned in `EvalResult.warnings`.
- **Root.** `$PATINA_SCAN_ROOT` (the CLI's `--scan-root` sets it), else `<repo>/reference/quixel`, else
  (in a git worktree) the main checkout's. Set names are one path component; anything that resolves
  outside the root (absolute, `..`, symlinks of the folder or of a file) is E219.
- **Depth.** `height_m` is `depth_m` of the set's `height.json`; without the file it is fitted to the set's normal map
  (`patina/tex/height_fit.py`: slopes per octave, weighted by how well they agree); `asset.json`'s `height` only when
  the two show different reliefs. The map is `height.png` (16 bit), else `displacement.png`.
- **Units.** `height = (d - min d) / (max d - min d) * height_m / unit_m`, 0 at the lowest point; `relief = unit_m / (size_m[0] * repeat[0])`
  (the scan's `.relief`); `.tile = size_m * repeat`; `.depth = height_m / unit_m`. A `repeat` that does
  not keep the scan's aspect stretches it (W291, compile time).
- **Sampling.** Wrapped mip pyramid per channel (antialiased bicubic 2x reductions, Pillow), then a
  bicubic resize over a wrap-padded copy from the smallest level at least 4x the target per repeat.
  Albedo decoded sRGB -> linear first. Normals decoded (`gl`: y flipped to DirectX), filtered as
  vectors, renormalised; slopes for `detail` use `nz >= 0.05`. Rotation in quarter turns, vectors
  rotated with the image. Byte-bounded LRU (`$PATINA_SCAN_CACHE_MB`, default 1024) over pyramids and
  samples; keys hold each file's mtime and size.
- **`detail`.** `detail = G_normal - N * dH` in height units per tile width, where `G_normal = -(nx, ny)
  / (nz * relief)` is the normal map's slope and `N * dH` the Scharr slope of the height at render size
  N. A new surface channel (Vec2, optional; `surface(detail=...)`).
- **Stack (10.1-10.3 additions).** The base's `detail` is carried through the layers: a layer whose
  surface sets `detail` blends it, `D' = D + alpha * (D_L - D)` (with no `D` below: `alpha * D_L`); a
  layer without it, mode other than `keep`, fades it, `D' = D * (1 - alpha)`; `keep` layers leave it.
  When the final stack has `detail`, the normal is the hidden node `stack_detail_normal(height, detail,
  relief)`: Scharr as `normal_from_height`, then `normalize(-relief * (N * gx + dx), -relief * (N * gy +
  dy), 1)`. Without `detail` nothing changes (byte-identical). The material record (10.3) gains
  `normal.detail: true` when the scan detail went into the normal. `below.normal`, `.curvature` and `.ao`
  still come from the height only.
- **Assets.** `scan()` in an `.asset` recipe is E303 (atlas forms are not defined for it).
- **Licence.** Scan files, and anything rendered from them, never enter the repository; tests build
  a synthetic set (`write_synthetic_scan`) in a temporary folder.
