# Command reference

The everyday commands, by task. If `patina` alone is not found, write `uv run patina`. Every command has `--help`, and all options are in [docs/cli.md](../docs/cli.md).

## Learn

| Command | What it does |
|---|---|
| `patina guide` | how to make a texture, on one page (`patina guide shape` for meshes, `patina guide motion` for machines that move) |
| `patina nodes --category pattern` | the building blocks of one kind (leave out `--category` for all) |
| `patina describe colonies` | one node: its settings and ranges |
| `patina units --tile 1 2cm` | what 2 cm is as a recipe number on a 1 m picture |

## Look at a recipe

| Command | What it does |
|---|---|
| `patina check floor.pat` | find mistakes |
| `patina sheet floor.pat` | one picture with every map (`floor.sheet.png`) |
| `patina sheet floor.pat --against old.pat -o ab.png` | before and after |
| `patina gui floor.pat` | live page in the browser, with sliders |
| `patina render floor.pat -o colour.png` | one picture (the plain colour) |
| `patina render floor.pat --all -o maps` | every map into a folder |
| `patina inspect floor.pat low` | a picture and numbers for one named value |
| `patina stats floor.pat low` | numbers only, quicker |

## Remake a texture

| Command | What it does |
|---|---|
| `patina start` | list the starts |
| `patina start bricks old.png -o wall` | a recipe from an old picture |
| `patina measure old.png -o original.measured.pat` | only measure it |
| `patina compare wall/recipe.pat old.png` | side by side, with what differs |

## Export

| Command | What it does |
|---|---|
| `patina export floor.pat -o out --size 2048` | PNG maps |
| `patina export floor.pat -o mod --profile remix` | DDS files and an RTX Remix mod |
| `patina export floor.pat -o pkg --profile package` | everything at once: PNG, Remix, a Substance file and a preview |

For the game replacement key and other choices see [Exporting](Exporting.md).

## Meshes, models and props

| Command | What it does |
|---|---|
| `patina shape --new lamp.py` | a starter shape |
| `patina shape lamp` | one shape tool in full |
| `patina sheet lamp.py` | pictures of it |
| `patina check lamp.py` | holes and other faults |
| `patina mesh lamp.py` | triangles, sizes, and how good the mesh is: thin triangles, hidden surface, repeats |
| `patina export lamp.py -o lamp_out` | glTF and Remix USD |
| `patina export lamp.py -o lamp_out --lods 3` | also three lighter glTF files for far away |
| `patina ops --group model` | ready-made fences and gratings |
| `patina sheet presets/assets/crate.asset --mode textured -o crate.png` | a prop (Linux, needs Blender) |

A `.py` shape runs as a program with your rights. Only run ones you trust. See [Detailed meshes](Detailed-Meshes.md).

## Where it runs

| Command | What it does |
|---|---|
| `patina render floor.pat --device cpu -o colour.png` | draw on the processor instead of the graphics card |

Setting the variable `PATINA_DEVICE=cpu` does the same for every command.
