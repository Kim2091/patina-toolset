# Exporting

Exporting writes your material as picture files for a game.

**On the page:** press **Export ...**, pick size, kind, normal map and folder.

**In a terminal:**

```
uv run patina export out/first/wall.pat -o out/first/maps --size 2048
```

The maps are made new at the size you ask for, not scaled up from the preview. Files with the same names are overwritten.

![The export window](images/gui-export.png)
*The export window.*

## Sizes

On the page: 1K, 2K, 4K and 8K. In the terminal any power of two from 16 to 8192 (512, 1024, 2048, 4096 ...). 2048 is the default. Large sizes need more graphics memory; if it cannot fit, Patina says so and names a size that does.

## Kinds

| On the page | In the terminal | For |
|---|---|---|
| PNG pictures | `--profile png` (default) | Blender, Unity, Godot, Unreal and most tools |
| RTX Remix mod (DDS and USD) | `--profile remix` | RTX Remix |
| Everything (Remix mod, PNG, Substance) | `--profile package` | All at once |
| Substance file (.sbs) | `--profile sbs` | Substance Designer |
| (terminal only) | `--profile remix-png` | Importing with the RTX Remix Toolkit |

## What each file is

| Map | File ends in | What it says |
|---|---|---|
| Colour (albedo) | `_albedo` | The colour without light or shadow |
| Normal | `_normal` | Which way each point faces; makes small bumps catch light |
| Roughness | `_roughness` | White is dull, black is shiny |
| Metallic | `_metallic` | White is metal |
| Height | `_height` | White is high; PNG is 16 bit |
| Ambient occlusion | `_ao` | Darkening in hollows and corners |
| Glow | `_emissive` | Only if the material gives light |
| Opacity | `_opacity` | Only if the material has see-through parts (PNG, Substance, Everything). It is also the alpha of the colour map. |
| | `export.json` | The settings and warnings of this export |

Files are named after your recipe: `wall.pat` gives `wall_albedo.png`.

## Which normal map

Engines disagree about which way "up" is in a normal map. If bumps look like dents, you have the wrong one.

| Your tool | Choose | Terminal |
|---|---|---|
| Blender, Unity, Godot | OpenGL | `--normal gl` (default for PNG) |
| Unreal and most games | DirectX | `--normal dx` |
| RTX Remix | nothing to choose | the Remix kinds use Remix's own form (`octa`) |

The page offers this choice for **PNG pictures** only. In **Everything**, the pictures in `maps/` are OpenGL and the DDS files in `textures/` are in Remix's form.

## RTX Remix

```
uv run patina export out/first/wall.pat -o out/first/remix --size 2048 --profile remix --key 0123456789ABCDEF
```

`--key` is the game material you want to replace: 16 characters of 0 to 9 and A to F (`mat_` in front is accepted). The Remix menu logs the key of the material at the crosshair. The number above is only an example. On the page, choose **RTX Remix mod** and put the key into **Material of the game that it replaces**.

![The export window with RTX Remix chosen and a material key](images/gui-export-remix.png)
*Exporting a Remix mod from the page.*

You get:

- `textures/*.dds`: the textures, with mip maps (smaller copies for far away). Compressed if you have the encoder, see [Installation](Installation.md).
- `png/*.png`: the same maps as PNG.
- `mod.usda`: replaces the game material with your key.
- `material.usda`: the material on its own, for a model to use.
- `export.json`.

To use it, copy the whole folder into `rtx-remix/mods/<your mod>/` in the game. If you already have a mod, merge the `Looks` entry of `mod.usda` into yours.

Without `--key` the export still works, but `mod.usda` uses a stand-in key that matches nothing in the game, so you will not see it. The page says so when you leave the box empty.

Remix has no ambient occlusion input, so that map is not part of a Remix mod.

If the relief is very deep, Patina warns that Remix may show artefacts. `--clamp-displace` limits it.

`--profile remix-png` writes PNGs and an `ingest.json` naming each file's type, for the Toolkit's own import.

## Substance

`--profile sbs` writes a `.sbs` graph that links the PNG maps (in `maps/`) to Substance's standard PBR outputs. A `.sbsar` is only made if Adobe's `sbscooker` tool is installed; without it Patina says so and writes the `.sbs` alone.

## Meshes and models

The normal maps in the glTF file are right for Blender, Unity, Unreal and Godot, those in `textures/` for RTX Remix. Do not swap them for worn meshes and props: the two look alike, but they are not the same.

For a mesh, `export.json` also lists which triangles came from which of your parts, for your own tools and for giving single parts another material later.

In the glTF file, pieces that repeat (bolts, wheels) are stored once and placed many times, so the file is smaller.

Detailed meshes and models export as glTF and/or RTX Remix, see [Detailed meshes](Detailed-Meshes.md) and [Models and props](Models-and-Props.md).

All options and details: [docs/export.md](../docs/export.md).
