# Asset export: a Remix mod that replaces a game mesh, and a GLB

`patina export FILE.asset` builds the asset (mesh, UV atlas, bakes), evaluates its atlas material, and writes an
RTX Remix mod that replaces one captured game mesh, plus a GLB for other tools.

```
patina export tests/recipes_assets/ammo_crate.asset -o out/ammo_crate
patina export FILE.asset -o DIR [--size N] [--profile remix:fallout4|remix:metres] [--replaces mesh_<16 hex>]
              [--format usda|glb|usda+glb] [--subsets none|parts|materials] [--double-sided]
              [--lods 1-4] [--interim-preset PRESET.pat] [--no-cache] [--allow-blender-version] [--device ...] [--json]
```

To use the mod, copy `DIR` to `rtx-remix/mods/<your mod>/`. The game mesh named in `replaces` is then drawn as
the asset, wherever the game draws it.

## The recipe's `export(...)`

```python
export(format="usda+glb", profile="remix:fallout4", replaces="mesh_683E86E4F49FBCCE", textures="dds",
       double_sided=False, subsets="none", displacement=False)
```

The statement sets the defaults of `patina export`; command-line flags override it. It never changes the mesh
build (it is not part of the mesh cache key), and a bad argument never stops `patina mesh`.

| Argument | Meaning |
|---|---|
| `format` | `usda` (the Remix mod), `glb`, or `usda+glb` (the default) |
| `profile` | `remix:fallout4` (default: 70 units per metre, Z up) or `remix:metres` (1 unit per metre, Z up) |
| `replaces` | the captured mesh to replace: `mesh_` and 16 hex digits, the name of the mesh in a Remix capture (`captures/meshes/mesh_<HASH>.usd`). Without it, `mod.usda` uses a placeholder hash that matches nothing (W614) |
| `textures` | `dds`, the only format the Remix runtime loads (PNG copies are always written to `png/`) |
| `double_sided` | `False` (default): back faces are culled, right for closed props. `True` for open shells |
| `subsets` | `none` (default): one mesh, one material. `parts` / `materials`: one `GeomSubset` per part or material slot, all bound to the asset's material, for swapping materials per part in the Remix Toolkit later (the runtime makes one draw per subset) |
| `displacement` | `False`. `True` is refused for now (E609): atlases carry their relief in the normal map |

Use the asset's `capture(...)` and `align_to(...)` ([mesh-bake.md](mesh-bake.md)) to put the asset's pivot where
the game mesh's is: the runtime places the replacement in the captured mesh's own object space.

## Files

```
DIR/mod.usda                 /RootNode/meshes/mesh_<HASH>: preserveOriginalDrawCall = 0, child "replacement"
                             that references ./asset.usda
DIR/asset.usda               /<name> (default prim): Looks (references material.usda) and the mesh <name>_mesh
DIR/material.usda            /Looks/mat_<name>: AperturePBR_Opacity
DIR/textures/<name>_*.dds    albedo BC7_UNORM_SRGB, normal BC5_UNORM octahedral, roughness and metallic BC4_UNORM,
                             emissive BC7_UNORM_SRGB when the material emits light; full mip chains
DIR/png/<name>_*.png         the same maps at level 0, plus ao
DIR/<name>.glb               geometry, base colour, roughness/metallic and AO (one ORM image), normal map with tangents (MikkTSpace)
DIR/<name>_lod1.glb ...      with --lods: lighter ones, which use pictures in png/
DIR/export.json              settings, timings, warnings, the material record and the mesh report
```

`mod.usda`:

```
def Xform "RootNode"
{
    def Scope "meshes"
    {
        def Xform "mesh_683E86E4F49FBCCE"
        {
            int preserveOriginalDrawCall = 0

            def Xform "replacement" (
                prepend references = @./asset.usda@</ammo_crate>
            )
            {
            }
        }
    }
}
```

`preserveOriginalDrawCall = 0` hides the game's mesh; `1` would draw both. To add the asset to a mod that already
replaces this hash, add another child under its `replacement` prim that references
`asset.usda`.

### The mesh

What every exported mesh carries, and why:

| Attribute | Value | Why |
|---|---|---|
| `points` | `point3f[]` in the profile's units (Fallout 4: metres x 70), Z up | the runtime ignores `metersPerUnit` and `upAxis` (they are still written, for other tools) |
| `faceVertexCounts`, `faceVertexIndices` | patina's frozen triangles, counter-clockwise seen from outside, in frozen order | the runtime keeps them; the same triangles were rasterised and baked |
| `orientation` | `"rightHanded"`, always authored | the runtime reads it for its triangle order and front face; an explicit value leaves nothing to fallbacks |
| `doubleSided` | always authored | an authored value overrides the game's cull mode for this mesh |
| `normals` | `normal3f[]`, `interpolation = "vertex"` | the runtime reads the `normals` attribute, not `primvars:normals`; an unauthored interpolation means one constant normal |
| `primvars:st` | `texCoord2f[]`, `interpolation = "vertex"`, origin bottom-left, v up | the first UV name the runtime tries; it flips v on load, so texel row 0 is the top of the DDS |
| `subdivisionScheme` | `"none"` | the runtime does not subdivide; other USD tools would smooth the mesh otherwise |
| `material:binding` | `</<name>/Looks/mat_<name>>`, with `MaterialBindingAPI` | bound inside the asset, so the binding survives the reference from `mod.usda` |
| tangents | none | the runtime makes a tangent frame per triangle from positions and UVs (`genTangSpace`) |

### The material name

An asset's material is `mat_<name>`, except when `<name>` starts with a hex digit (`a`-`f`, `0`-`9`): then it is
`mat_patina_<name>`. The runtime reads the text after `mat_` as a hexadecimal number and, if that is not zero,
uses it as the material's key instead of its path: `mat_ammo_crate` would become key `0xA` and share one cached
material with every other `mat_a...` in every mod. `mat_<16 hex digits>` is only for replacing a game material
(`patina export FILE.pat --profile remix --key ...`, [export.md](export.md)). The same rule now applies to the
tiling `material.usda`.

### Normals

The atlas normal map is DirectX style in the runtime's own frame: tangent-space +x along dP/du, +y along dP/dv'
where v' = 1 - v runs down the image, with the bitangent sign matched per triangle as `genTangSpace` does (so
mirrored and turned UV islands are right). It is written octahedral (`encoding = 0`) unchanged
(`OCTA_NORMAL_Y = "down"`, [export.md](export.md)).

### The GLB

glTF 2.0 binary: metres, +Y up (`(x, y, z) -> (x, z, -y)`, a rotation, so winding is kept), counter-clockwise
front faces, UV origin top-left (`v_gltf = 1 - v`). One mesh, one material (pieces that repeat are stored once only for shapes
and models: on an atlas every copy has its own place): `baseColorTexture` (sRGB),
`metallicRoughnessTexture` (G roughness, B metallic) and, when the asset bakes AO, `occlusionTexture` (R of the
same image) and `normalTexture` (+y up).

The normal map is not the one that Remix gets. Patina bakes it in the Remix `genTangSpace` frame (one per triangle), glTF
tools use MikkTSpace (one per corner, smooth across triangles). `patina/export/frames.py` reads each texel the Remix way,
which gives a direction in space, and writes it down in the MikkTSpace frame; the file carries those frames as `TANGENT`,
and corners that need two are split. Both maps then show the same surface: within 0.4 degrees on turned, sheared and mirrored
UV islands (`tests/test_mesh_export.py`; the 8 bits of the picture account for most of it). Outside of the islands every
texel holds what the nearest one inside has. This needs meshoptimizer (`scripts/fetch_toolchain.sh meshoptimizer`);
without it the GLB has no normal map (W617, and `asset.extras.normal_map` in the file). The Remix files never change.

### Levels of detail

`--lods N` (1 to 4) writes `<name>_lod1.glb` and so on, with about a half, a quarter, an eighth and a sixteenth of the triangles. For props,
shapes and models. Each is made from the full mesh and uses some of its corners with their UVs, tangents and tint, so all levels share
one set of textures. They do not hold the pictures again but name files in `png/` (`<name>_albedo.png`, `_orm.png`, `_normal_gltf.png`, `_coat.png`):
keep that folder beside them. The full GLB has everything inside.

The command and `export.json` (`settings.lods`) say for each level how many triangles it has, how far its surface is off, and from where on that is
no more than a pixel (1440 lines, 60 degrees high):

```
level 2: 25,303 triangles (24%), off by about 2.35 mm: from 2.9 m away, or when the thing is smaller than 750 pixels on the screen
```

`error_m` is what 99 of 100 places keep to; single ones are up to 2.5 times as far off. The error may grow with the level to 0.4, 1, 2.5 and 6 % of the
longest side. Large pieces keep their shading, small ones may lose it. Every material keeps most of its surface, so a tree does not lose its leaves; such
things cannot be made much lighter this way. When a level would keep more than 80 % of the triangles of the one before, it takes the next larger of these errors; when none helps, it is not written (W618). An atlas
of many small islands stops it early too: their borders stay where they are.

Only GLB: the Remix runtime has no levels of detail for replacements. A game that has its own far-away mesh has another hash for it; replace that one with a
separate export.

## Interim material (`--interim-preset`)

Until atlas texturing (`patina.tex.atlas`) is in the build, or to check the mesh and mod layout alone,
`--interim-preset presets/scaling_rust.pat` lays a tiling preset on the atlas as one image and darkens it by the
AO bake. It is not world-aligned and shows seams at UV cuts (W615).

## Checking a mod without the game

`scripts/validate_asset_mod.py DIR` opens `mod.usda` with the `pxr` bundled with Blender and walks it as the
runtime's loader does: the `mesh_<HASH>` names and `preserveOriginalDrawCall`, every mesh under them (points,
triangles, authored orientation and doubleSided, `normals` and UV primvars with their interpolation and counts),
the transform up to `/RootNode/meshes`, the bound material (a `Material` with an `AperturePBR_Opacity` shader, a
name that is not a hex key, DDS textures that resolve, octahedral encoding) and subset coverage. It prints JSON
and exits 1 on any problem.

```
toolchain/blender-5.2.6-linux-x64/5.2/python/bin/python3.13 -I \
    scripts/validate_asset_mod.py DIR [--arrays]
```

`tests/test_asset_export.py` adds a numpy model of the runtime (`patina/usd/runtime_model.py`: v flip on load,
triangle order and front face, `genTangSpace`, the octahedral decode and `T*x + B*y + N*z`) and checks, on
meshes with mirrored and turned UV islands:

- every covered texel centre falls inside its own triangle in the runtime's UVs, at the 3D point the UV-space
  raster put there (within 1e-5 m), so wear painted from `position`, edge distance or AO lands where it was made;
- the runtime's shading of the exported normal map matches the analytic normal of a world-space height wave
  (mean error about 0.14 degrees, the 8-bit encoding); with the Y axis flipped it is off by 6-8 degrees, and
  the test fails;
- points are the frozen mesh times 70, faces in frozen order, UVs unchanged, winding agrees with the normals.

## Library use

```python
from patina.export.asset import export_asset

r = export_asset("/abs/ammo_crate.asset", "/abs/out", size=None, format=None, profile=None, replaces=None,
                 double_sided=None, subsets=None, device=None, fallback_preset=None, lods=0)
r.files, r.warnings, r.timings, r.settings, r.material, r.state     # state: patina.mesh.pipeline.AssetState
```

Errors: `ExportError` (E601, E603, E609), `patina.mesh.pipeline.PipelineError` (recipe and mesh errors),
`patina.core.evaluator.EvaluationError` (render errors). `write_asset_files(device, out, name, mesh, fields,
material, size, settings, profile)` writes the files for an already evaluated material.
