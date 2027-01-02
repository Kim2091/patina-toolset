<p align="right"><b>Patina is free. Please support it:</b> <a href="https://ko-fi.com/kim20913944">Ko-fi</a> · <a href="https://www.patreon.com/c/sparkles1/membership">Patreon</a></p>

# Patina

**Patina** is a free, open-source toolset for making PBR textures and meshes with LLMs (Claude Code, Codex, Cursor, and others), **without using diffusion**, and with full control by the artist.

[![Watch the trailer on YouTube: a radial engine with its cylinders cut open, built from code](wiki/images/trailer.webp)](https://www.youtube.com/watch?v=SPsoxAKNvJk)

<p align="center"><b><a href="https://www.youtube.com/watch?v=SPsoxAKNvJk">Watch the trailer on YouTube</a></b></p>

### Why?

Now I know what you're thinking: this is just another way to generate slop for game "remasters". It's not. I'm very much for artist control, and typically against AI for textures and meshes. That's exactly *why* I made this.

Each texture is made from scratch, procedurally, like you would do in InstaMAT or Substance Designer. Instead of generating pixels, the LLM writes a short, readable recipe. You can go in and edit any part of it yourself, write the whole thing by hand, or collaborate with the LLM on the same file.

24 materials come with Patina, 20 of them are below. The LLM made them with my guidance and control.

![20 of the 24 materials that come with Patina](docs/gallery.png)

- **Everything is procedural (up to 8K, seamless).** No photos and no diffusion: bricks are laid, chipped and smeared with mortar, cloth is woven thread by thread, rust grows out of bare steel. Any size up to 8K, repeating without a seam.
- **All the PBR maps & exports:** Color, normal, roughness, metallic, height, and AO, exported as PNG, DDS, ready-to-use **RTX Remix** mods, **glTF**, and **Substance Designer** (`.sbs`) files.
- **Start from an existing texture:** Patina measures the colors and layout of an old game texture or photo to give you a starting recipe, then shows yours side by side while you work. Nothing is upscaled.
- **Live browser editor:** Live preview with a movable light, sliders, and version history. Your slider tweaks write straight back to the recipe, and you can click a spot on the material to leave notes for the agent.
- **Fast:** A 512 px preview renders in a fraction of a second on a Vulkan GPU, and a 4K material in a few seconds.
- **Detailed meshes from scratch:** Smooth bodies from a few sketch points, pressed lines, real gaps and openings, and dozens of ready-made details (screws, grilles, lamps, wheels, gauges), written as short Python files you can edit, inspected after every change and measured against an old mesh. Exportable as glTF or for RTX Remix.
- **Props too** (Linux): Crates, barrels and pipes with their mesh, UV layout and textures, built in Blender in the background.

## Install

You need [uv](https://docs.astral.sh/uv/) and a graphics card with a Vulkan driver, or a Mac with Apple silicon (Patina uses Metal there). Without a
graphics card it also runs on the processor (Mesa lavapipe on Linux), only slower.

```
git clone https://github.com/Kim2091/patina-toolset
cd patina-toolset
uv sync --extra mcp
uv run patina sheet presets/old_brick_wall.pat -o brick.png
```

The last line renders one of the included materials: open `brick.png`.

| | Linux | Windows | macOS (Apple silicon) |
|---|---|---|---|
| Textures (`.pat`), PNG, DDS and RTX Remix export | yes | yes | yes |
| Compressed DDS (without it they are four to eight times as large) | `bash scripts/fetch_toolchain.sh bc7enc` once | build [bc7enc_rdo](https://github.com/richgel999/bc7enc_rdo) and put `bc7enc.exe` on the PATH | not tested |
| Detailed meshes (`.py`) | yes | yes | yes |
| Lighter meshes: a third to a half fewer triangles | `bash scripts/fetch_toolchain.sh meshoptimizer` once | not yet; meshes work without it, only heavier | the same command as on Linux, not tested |
| Props with a baked atlas (`.asset`) | `bash scripts/fetch_toolchain.sh blender` once | not yet | not yet |

On macOS there is no processor-only mode: `--device cpu` finds no adapter.

## Use it with an AI agent

Open the folder in your agent and ask for a texture. `AGENTS.md` and `CLAUDE.md` tell it how to work; it starts with `patina guide`, one page.

> Make a mossy cobblestone street, 2 m across, and export it at 2K.

> Remake `textures/wall_old.png` in higher quality. Keep the bricks where they are.

For agents without a shell there is an MCP server with the same functions. For Claude Code:

```
claude mcp add --transport stdio --scope project patina -- /path/to/patina/.venv/bin/patina-mcp --out /path/to/patina/out/mcp
```

Other clients and all tools: [docs/mcp.md](docs/mcp.md).

## Watch it, and change things yourself

```
uv run patina gui
```

opens a page in your browser, or in a tab of VS Code, beside the agent. It shows the material while the agent works on it, under a light you can move.
Compare it with the original, go back to any earlier version, and change sizes, colours, wear and layers with sliders: what you change is written into the
recipe, and the agent goes on from there.

The agent uses the same page. Click a spot to see what it is made of and to write to the agent about it; the agent sees the material exactly as you do
(`patina look`), reads what you wrote and changed, and can turn the page to a spot to show you something. More: [docs/gui.md](docs/gui.md).

![The page of patina gui](docs/gui.png)

## Detailed meshes

![A toy ray gun, made with Patina](docs/shapes.png)

A shape is a short Python file: smooth bodies from a few sketch points, lines and openings worked into them, and ready-made details set on top. After every change `patina sheet` shows it whole
and close up. One line, `m.wear(0.5, rust=0.2)`, makes it old: paint chips where this very shape gets knocked, dirt sits in its hollows and runs down below them, dust lies on top.

The ray gun is [examples/shapes/ray_gun.py](examples/shapes/ray_gun.py), ninety lines. A whole machine, from the plan to the mesh, its materials, joints and walk, is [examples/shapes/walker](examples/shapes/walker/README.md). The whole scene below, with its town, tanks, smoke and film, is [examples/scenes/battle](examples/scenes/battle/README.md):

![A two-legged walker with a cannon, in front of a burning tank in a ruined town](wiki/images/showcase/walker-battle.webp)

Ask your agent:

> Read `patina guide shape`. Remake `models/old_generator.glb` as a detailed mesh, keep its proportions and colours, and compare it with the original.

or start yourself with `uv run patina shape --new thing.py`.

## Use it yourself


A recipe is a few lines that look like Python:

```python
# Glazed floor tiles, 1.2 m across, with sandy grout
t     = tiles(count=(4, 4), gap=0.014, bevel=0.006, seed=1)
own   = tile_random(t.id, seed=2).value                                  # every tile a little different
glaze = mix("#6f857b", "#8fa397", fbm(freq=5, octaves=6, seed=3)) * (0.85 + 0.3 * own)
sand  = fbm(freq=96, octaves=4, seed=4)
material(tile_size=1.2, relief=0.004, base=surface(albedo=glaze, roughness=0.2 + 0.15 * own, height=t.height), layers=[
    layer("grout", surface(albedo=mix("#4d473f", "#7a7266", sand), roughness=0.9, height=sand), height=height_max(level=0.55, scale=0.15)),
])
```

```
uv run patina gui tiles.pat          # look at it while you change it
uv run patina sheet tiles.pat        # one picture with every map
uv run patina export tiles.pat -o tiles --size 2048
```

## The included materials

[docs/cookbook.md](docs/cookbook.md) shows the 24 materials in `presets/` with what makes each of them work. Copy one and change it: size, colours,
wear and random seed are ordinary numbers in the text.

`patina start` has ten more, made for remaking pictures: they take places, colours and wear from the original.

```
patina start                                        # which there are
patina start bricks old_wall.png -o out/wall        # a recipe with the layout of old_wall.png, and the first picture
patina compare out/wall/recipe.pat old_wall.png     # side by side, and what differs
```

## Commands

```
patina sheet FILE                    # one picture with the material lit, repeated, and every map
patina gui [FILE|FOLDER]             # a page in the browser: live picture, sliders, versions, comparing
patina look [FILE]                   # for an agent: the picture of that page, and what the person changed and wrote there
patina check FILE                    # is the recipe right? every mistake at once, each with a hint
patina export FILE -o DIR --size 2048 [--profile png|remix|package]
patina start / measure / compare     # remake an existing picture
patina nodes / describe NAME         # the tools a recipe can use
patina ops --group model             # finished models: fences, gratings; see docs/models.md
patina shape [NAME] [--new FILE.py]  # detailed meshes from scratch: the tools; then sheet, check, mesh, export FILE.py
patina motion check|film FILE.py     # machines that move: joints, cylinders, hoses, collisions, the film
patina guide [shape]                 # how to make a texture, on one page; shape: how to make a mesh
```

All of them, with their options: [docs/cli.md](docs/cli.md).

## Documentation

New here? The [handbook](https://kim2091.github.io/patina-toolset/) goes step by step, with pictures: installing, the page in the browser, your first
recipe, remaking an old texture, meshes and exporting. The pages below are the full reference.

| | |
|---|---|
| [patina/guide.md](patina/guide.md) | How to make a texture, on one page (`patina guide`); longer: [layers](patina/guide_layers.md), [materials](patina/guide_materials.md), [checks](patina/guide_checks.md), [props](patina/guide_mesh.md) |
| [patina/guide_shape.md](patina/guide_shape.md) | How to make a detailed mesh from scratch, on one page (`patina guide shape`); every tool: [docs/shapes.md](docs/shapes.md) |
| [patina/guide_motion.md](patina/guide_motion.md) | How to make a shape move: its joints and cylinders, limits, collisions, and the film (`patina guide motion`) |
| [docs/gui.md](docs/gui.md) | The page that shows the material live |
| [docs/models.md](docs/models.md) | Models with their own textures: fences, nets and gratings, all their settings |
| [docs/cookbook.md](docs/cookbook.md) | The included materials, and tricks learned from many others |
| [docs/language.md](docs/language.md) | The recipe language |
| [docs/cli.md](docs/cli.md) | Every command |
| [docs/nodes.md](docs/nodes.md) | Every tool with its settings and a picture |
| [docs/authoring.md](docs/authoring.md) | Making a material from a reference: measure first, then build |
| [docs/preview.md](docs/preview.md) | The preview sheet, comparisons, close-ups |
| [docs/export.md](docs/export.md) | PNG, DDS, RTX Remix, Substance |
| [docs/mcp.md](docs/mcp.md) | The MCP server |
| [docs/diagnostics.md](docs/diagnostics.md) | Every error and warning, and what to do about it |
| [docs/mesh.md](docs/mesh.md), [asset-library.md](docs/asset-library.md), [asset-ops.md](docs/asset-ops.md), [mesh-uv.md](docs/mesh-uv.md), [mesh-bake.md](docs/mesh-bake.md), [asset-export.md](docs/asset-export.md) | Props with their mesh |
| [docs/internals.md](docs/internals.md) | How Patina works inside |

## Please support Patina

Has Patina helped you? Help keep new versions coming:

- **[Ko-fi](https://ko-fi.com/kim20913944)** for a one-time gift
- **[Patreon](https://www.patreon.com/c/sparkles1/membership)** for monthly support

No money to spare? A star on GitHub, or showing somebody what you made with it, helps too. Thank you!

## Taking part

Bug reports, new tools and new materials are welcome: [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Patina and the recipes in it are under the [Apache License 2.0](LICENSE). Whoever passes Patina on, whole or in part, must include the
[NOTICE](NOTICE) file, as section 4(d) of the licence says. What you make with it is yours: textures and meshes need no notice. The scripts that run inside Blender
(`patina/mesh/blender_worker/`) are under the [GPL 3.0](patina/mesh/blender_worker/LICENSE), because they use Blender's Python interface; Patina
talks to them as a separate program. Blender and bc7enc_rdo are downloaded from their own projects and keep their own licences;
see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
