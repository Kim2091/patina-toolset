# Export

For asset recipes (`.asset`), `patina export` writes a Remix mod that replaces a game mesh, and a GLB:
see [asset-export.md](asset-export.md). This page is about tiling materials. (Their normal maps are right in every program once y points the
right way, `--normal`; only the map of an atlas has to be turned over for other engines, and the GLB export does that.) `--lods` and the other mesh options are described there too.

`patina export` evaluates a recipe's `material(...)` at one size and writes its maps as files: plain
PNG maps, or an RTX Remix material (DDS textures with mips, `material.usda`, `mod.usda`), or PNGs laid
out for the RTX Remix Toolkit's ingest.

```
patina export FILE -o DIR [--size 2048] [--supersample 1|2|4|8] [--profile png|remix|remix-png|sbs|package] [--key HEX16]
              [--normal dx|gl|octa] [--clamp-displace] [--normal-16] [--device cpu|gpu|NAME] [--json]
```

| Option | Meaning |
|---|---|
| `FILE` | A recipe (`.pat`) or a compiled IR document (`.json`). It must have `material(...)` (E209). |
| `-o DIR` | Output folder, created if missing. Files with the same names are overwritten. |
| `--size` | Texture size, a power of two from 16 to 8192 (default 2048). |
| `--supersample` | Render at this many times the size and shrink the maps: finer and cleaner detail (next section). Default 2; 1 at size 8192. |
| `--profile` | `png` (default), `remix`, `remix-png`, `sbs` or `package`; see below. |
| `--key` | `remix`, `remix-png`, `package`: the game material to replace, 16 hex digits (`mat_` is accepted and dropped). The Remix menu logs the key of the material at the crosshair. |
| `--normal` | Normal map convention: `gl` (+y up, the `png` default), `dx` (+y down) or `octa` (Remix octahedral, the default of both Remix profiles). |
| `--clamp-displace` | Clamp the Remix `displace_in` to 0.2 instead of only warning (W610 / W612). |
| `--normal-16` | Write normal PNGs with 16 bits per channel. |
| `--json` | Print the files, settings, timings and warnings as JSON. |

Exit codes: 0 success, 1 recipe or argument errors (printed as diagnostics), 2 internal error.

## Supersampling

A recipe rendered directly at the export size is sampled once per texel: thin lines and hard edges turn into steps,
and the finest relief is measured across two texels, so it comes out weaker than it is. By default an export is
rendered at twice its size and shrunk on the GPU. How each map is shrunk:

- albedo, opacity, normal, roughness and metallic together, so that the result reflects like the texels it replaces
  (the same rule as the mips, below): bumps too small to keep become roughness, small metal spots keep their light;
- height, ao and emissive are averaged. The height range and `displace_in` are those of the full render, so the
  highest texel of the file can lie a little under 1;
- a scan that has fewer texels than the render is not softened: shown at its own resolution it comes out as it is.

Measured on ten recipes at 256 against a render at 8 times the size, lit and then shrunk: the share of the fine detail
that is right (correlation) goes from 0.51 rendered directly to 0.77 with 2 and 0.89 with 4, the mean error of the lit
picture from 9.6 to 7.2 and 4.7 of 255. It costs little: a 2048 Remix export on an RTX 5080 takes 5 to 8 s instead
of 5 to 6, because writing the files takes most of the time, and up to 3.8 GiB of textures. At 4096 it is 4.5 to 8 GiB
of textures and up to 4 GiB of main memory (when the card has less free, more waits in main memory, which is slower).

At 8192 the default is 1, because twice that size does not fit a graphics card; the command prints which one was
used, and `export.json` has it as `supersample`. A size that cannot work is refused before anything is rendered
(E505). `patina sheet FILE --supersample 2` shows what an export will look like; `scripts/compare_reference.py` compares
the supersampled maps by default. Assets (`.asset`) are rendered at their size.

## Profiles

### `png`

`DIR/<name>_<channel>.png` for `albedo`, `normal`, `roughness`, `metallic`, `height`, `ao`, and
`emissive` when the material emits light.

- 8 bits per channel, except `height`, which is 16-bit gray (and `normal` with `--normal-16`).
- `albedo` and `emissive` are sRGB (the PNG carries an `sRGB` chunk); every other map is linear.
- `albedo` has an alpha channel only when the material's opacity is below 1 somewhere; the profiles `png`, `sbs` and
  `package` then also write it as a file of its own, `<name>_opacity.png`.
- `height` is the material's normalised height, 0 = lowest, 1 = highest (see `height_range` below).
- `emissive` is divided by its maximum when that is above 1; the factor is `emissive_intensity` in
  `export.json`.
- `<name>` is the recipe file name without `.pat`, or `material` for recipe text.

### `remix`

```
DIR/textures/<name>_albedo.dds      BC7_UNORM_SRGB, alpha = opacity (255 when unused)
DIR/textures/<name>_normal.dds      BC5_UNORM, octahedral R/G (with --normal dx|gl: BC7_UNORM RGB)
DIR/textures/<name>_roughness.dds   BC4_UNORM
DIR/textures/<name>_metallic.dds    BC4_UNORM
DIR/textures/<name>_height.dds      BC4_UNORM
DIR/textures/<name>_emissive.dds    BC7_UNORM_SRGB, only when the material emits light
DIR/png/<name>_<channel>.png        the same maps as PNG (level 0; height 16-bit)
DIR/material.usda                   /Looks/mat_<name>, for an asset to reference (mat_patina_<name> when
                                    <name> starts with a hex digit; see asset-export.md "The material name")
DIR/mod.usda                        /RootNode/Looks/mat_<KEY>, replaces a game material
DIR/export.json
```

To use it, copy `DIR` to `rtx-remix/mods/<your mod>/` (or merge `mod.usda`'s `Looks` entry into an
existing mod). Without `--key`, `mod.usda` uses a placeholder key that matches no game material
(W613): export again with the key of the material to replace.

- **No AO.** `AperturePBR_Opacity` has no ambient occlusion input, so AO is not exported for Remix.
- **Shader inputs.** `diffuse_texture`, `reflectionroughness_texture`, `metallic_texture`,
  `normalmap_texture` with `encoding` (0 octahedral, 1 OpenGL, 2 DirectX), `height_texture` with
  `displace_in` and `displace_out = 0`, and `emissive_mask_texture` with `enable_emission = 1` and
  `emissive_intensity` when the material emits light. A flat material gets no height inputs.
- **Displacement.** `displace_in = (H_max - H_min) * relief`: the raw height range of the material
  (`EvalResult.material["height_range"]`) times its `relief`, which is the depth of the full 0..1
  height map as a fraction of the tile width. The MDL annotates 0..0.2; above that, W610 (the runtime
  accepts it, but parallax that deep shows artefacts), or with `--clamp-displace` the value is clamped
  to 0.2 with W612.
- **Octahedral normals.** `q = n / (|n.x| + |n.y| + n.z)`, `p = (q.x + q.y, q.x - q.y)`, stored as
  `p * 0.5 + 0.5` in R and G: the inverse of the runtime's decode (`docs/internals.md` section 9). The
  evaluator's normal is DirectX style (+y down the image), and the code reading of the runtime says
  the octahedral path expects the same, so it is written unchanged. Checked against the Remix runtime source (Remix Plus `src/dxvk/shaders/rtx/utility/math.slangh` `genTangSpace`, and `concept/surface_material/opaque_surface_material_interaction.slangh` normal decode): the tangent-space Y axis is the bitangent `dP/dv`, the direction of increasing v, which runs down the image for the game meshes a material replacement applies to. The switch stays as `OCTA_NORMAL_Y` in `patina/export/__init__.py` (`"down"`, or `"up"` to negate y), and `PATINA_OCTA_Y=up` flips it for one run.

### `remix-png`

`DIR/textures/<name>_<channel>.png` (as `png`, without AO) and `DIR/ingest.json`, which names the
Toolkit texture type of each file (`DIFFUSE`, `NORMAL_OTH` / `NORMAL_OGL` / `NORMAL_DX`, `ROUGHNESS`,
`METALLIC`, `HEIGHT`, `EMISSIVE`), the shader inputs (`encoding`, `displace_in`, `displace_out`,
emission) and, with `--key`, the material it replaces. For users who prefer the Toolkit's own
ingest, which makes the DDS files itself.

### Material names in USD files you write yourself

Remix reads the hex digits (0 to 9, A to F) right after `mat_` as the ID of the material. `mat_dyno_floor` and `mat_dyno_siding` are both number D to it, so one of
them shows on everything, while Blender shows them right. Patina's exports avoid such names (`mat_patina_dyno_floor`). When you put a scene together by hand or with a
script of your own, begin the name with a letter after F, for example `mat_room_dyno_floor`, and check the result: `patina check FOLDER` reads every `.usda` file in it.

### `sbs` and `package`

`sbs`: `<name>.sbs`, a file for Substance 3D Designer that uses the PNG maps written beside it, and a finished `.sbsar` when Adobe's `sbscooker` is
installed (W616 says when it is not). `package`: the Remix files, the PNG maps, the Substance file and a `preview.png` in one folder.

## How the DDS files are made

1. The material is evaluated once at `--size` (all channels).
2. **Mips on the GPU** (`patina/export/mips.wgsl`). A smaller level must reflect like the texels it
   replaces, so albedo, normal, roughness and metallic are shrunk together
   (`patina/tex/wgsl/lib/surface.wgsl`): bumps that vanish from the averaged normals are added to the
   roughness (a glossy bumpy surface keeps a broad highlight instead of turning into a mirror; matte
   surfaces stay as they are), and metal counts by its brightness, so small bare spots keep their
   shine. The colours are averaged in linear light, weighted by opacity, and encoded to sRGB only when
   packed. Height and emission are plain 2 x 2 boxes. Every level is packed to 8 bits on the GPU in its
   final encoding (round to nearest, done by hand so every device gives the same bytes), and only the
   packed bytes are read back. What one texel cannot hold: the sparkle of single bumps (it becomes a
   smooth sheen), and two highlights at once (sharp metal in matte rust keeps about half of its lost peak).
3. **Block encoding.** `toolchain/bin/bc7enc` (bc7enc_rdo, `scripts/fetch_toolchain.sh bc7enc`) encodes
   each level, split into strips of about 512 x 512 texels, in a bounded pool of worker threads
   (`PATINA_EXPORT_JOBS`, default `min(12, CPU count)`). Its header (148 bytes DX10, or 128 bytes DX9
   for BC4/BC5) is stripped and the blocks are written into patina's own DX10 container with the full
   mip chain and the right format, `BC7_UNORM_SRGB` included (bc7enc never writes sRGB). Levels smaller
   than a block are tiled up to 4 x 4.
4. **Fallback.** Without bc7enc (or with `PATINA_BC7ENC=none`) the levels are written uncompressed:
   `R8G8B8A8_UNORM_SRGB`, `R8G8_UNORM`, `R8_UNORM` (W611). `PATINA_BC7ENC=/path/to/bc7enc` picks
   another build.

Scratch files go to a `.patina-work-*` folder inside `DIR` and are removed at the end.

## `material(height_range=(lo, hi))`

By default the exported height is normalised to the material's own height range. `height_range`
fixes the normalisation in raw height units: `lo` maps to 0 and `hi` to 1, and heights outside are
clipped (W231). `displace_in` then uses `hi - lo`. Use it to keep several materials on one
displacement scale:

```python
material(base=steel, layers=[...], relief=0.012, height_range=(-0.5, 1.5))
```

`EvalResult.material` reports the fixed range as `height_range`, the measured one as
`measured_range`, and `height_range_fixed: true`.

## Library use

The MCP server and other tools call the same code:

```python
from patina.export import export_material, export_material_full, ExportError

files = export_material("/abs/path/painted_metal.pat", "/abs/out", size=2048, profile="remix",
                        key="6A9474D3CF7EFDE1", normal=None)
for f in files:
    print(f.path, f.bytes, f.kind, f.channel)       # absolute Path, size, png|dds|usda|json, channel

r = export_material_full(...)                       # same arguments
r.files, r.warnings, r.timings, r.material, r.settings
```

- `recipe` is a path (`str` or `PathLike`) to a `.pat` or IR `.json` file, or the recipe text itself.
- Keyword-only extras: `device` (a wgpu device; default: `PATINA_DEVICE` selection),
  `clamp_displace`, `normal16`, `supersample` (default: 2, 1 at size 8192), `name` (the file and prim name instead of the recipe's).
- Errors: `ExportError` (`.code`, `.message`, `.hint`, `.data`, `.diagnostic`) for E601 (output not
  writable), E602 (bc7enc failed) and E603 (bad argument); `patina.cli.RecipeErrors` for recipe
  errors; `patina.core.evaluator.EvaluationError` for render errors (E5xx, E205...).
- Memory: textures get 2 GiB up to 2K, 4 GiB at 4K and 8 GiB at 8K. A recipe that needs more is run in
  a better order, and fields that wait for a later step are kept in main memory; this costs time and
  changes no value. Whether it fits is worked out before anything is rendered; what cannot fit is
  refused (E505) with the size that would.

## Timings

`export.json` and `--json` report, in milliseconds:

| Key | What |
|---|---|
| `evaluate_ms` | the material evaluation, readback of the channels included |
| `mips_ms` | GPU mips and packing: upload, dispatch and packed readback (`mips_*_ms` split it) |
| `evaluate_and_mips_ms` | the target: under 2 s at 4K on the RTX 5080, warm |
| `files_ms` | file encoding, reported separately: bc7enc, PNG, DDS and USD writing |
| `bc7enc_busy_ms`, `png_busy_ms` | summed time of those jobs (they run in parallel) |

`bench/export_timing.py` prints these for `tests/data/painted_metal.pat` (warm, median of `--repeat`
runs): `PATINA_DEVICE=5080 .venv/bin/python bench/export_timing.py --size 4096`. `bench/targets.py` times the
same evaluate-plus-mips steps without the file stage, for many recipes at once and with an
interleaved A/B mode (see docs/preview.md, Speed).

## Checking an export

`scripts/validate_export_usd.py DIR` opens `material.usda` and `mod.usda` with the `pxr` bundled
with Blender (`toolchain/blender-5.2.6-linux-x64/5.2/python/bin/python3.13 -I ...`) and checks that
the material composes, its shader is `AperturePBR_Opacity`, and every texture resolves.
