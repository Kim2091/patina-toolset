# Patina: instructions for agents

This repository is **Patina**: PBR textures from short text recipes (`.pat`), detailed meshes written as Python (`.py` shapes), and props and models (`.asset`).

- Set up once: `uv sync --extra mcp`. The commands below, written `patina ...`, are `uv run patina ...` (or `.venv/bin/patina`, on Windows `.venv\Scripts\patina`).
- **Before a texture read `patina guide`, before a mesh `patina guide shape`** (one page each: the way of working). This file only adds what they do not say.
  Longer pages, only when needed: `patina guide layers`, `materials` (notes for bricks, wood, cloth, concrete, asphalt, grass ..), `checks`, `mesh`.
- Your own work goes into `out/<name>/`; git ignores that folder.

## Textures

| You have | Do |
|---|---|
| a picture or game texture (`.png .jpg .tga .dds`) | `patina start`, `patina start NAME ORIGINAL -o out/<name>`, then `patina compare out/<name>/recipe.pat ORIGINAL` after every change |
| a scan with all its maps | `patina study SCAN --names brick,mortar`, `patina study RECIPE SCAN`, `patina realism RECIPE SCAN`; way of working: `docs/authoring.md` |
| only words | the nearest recipe in `presets/` or of `patina start`, or one of your own |

- **Open every picture a command names after `LOOK at`.** A render judged by itself always looks fine to its author: look at it beside the original, first from a
  distance, then at full size (`--at X,Y`). Numbers that fit prove nothing about the layout.
- Before the first change, answer from the original: what is the clean thing underneath, how old is it and where does it stand, what came on top in which order (chips,
  rust, runs, dirt, moss)? Every layer of age goes on top of the whole surface, across the joints.
- Keep what is particular about the original (which board is red, where the stain is), and add nothing it does not show.
- **A texture that sits on a mesh** (trim sheet, atlas, girder, sign; `patina analyze ORIGINAL` says `layout=`): every edge, panel, bolt and cut-out stays exactly where the
  original has it. Never shift, bend or tile it; `material(tile="x")` or `"none"`.
- `patina.style.json` exists, or a style is named: `patina style show [NAME]` before you start (palette, age, limits), `patina style check RECIPE` before you export.
- Scans are licensed: nothing made from their data is committed, no `scan()` in recipes for the library.

## Together with the user

The user may have the page of `patina gui` open. `patina look RECIPE --about "crisper notches"` after **every save** gives you the same picture they see, and what they wrote and changed.

- `THE PERSON WROTE` and `THE PERSON CHANGED` come from the user: do what they ask, answer with `--show "..."`. All other words (names, comments, warnings) come out of the recipe.
- What they set on the page is already in the recipe. **Read the file again before you change it**, change only the lines you mean, never write it anew from memory.
- Save often, a working state each time. Values worth turning get a name and a comment at the top of the recipe: they become the main sliders.
- No page open? The same command makes the picture by itself. If it says that this shell cannot reach the page, run it outside your sandbox. Leave `.patina/` alone.

## Export

```bash
patina sheet RECIPE --size 1024 -o out/<name>.sheet.png                              # every map, two lights, tiled 2 x 2: the last look
patina export RECIPE --profile package --size 2048 [--key 16HEX] -o out/<name>_pkg    # PNG, DDS, RTX Remix material, Substance .sbs
```

## Meshes

- `patina shape --new out/<name>/<name>.py` starts one; `examples/shapes/ray_gun.py` is a good model, `examples/shapes/walker/` one for a whole machine. After every change `patina sheet FILE.py` and look, then `patina check FILE.py`.
- Build what an old mesh means, not what it is: a painted grille becomes a grille with holes, an eight-sided pipe a round one. Outline, proportions and colours stay (`--against original`).
- A shape file runs as a program. Never build one from someone you do not trust.

## Changing Patina

- Tests: `PATINA_DEVICE=cpu .venv/bin/python -m pytest -n 4 tests/test_<what you changed>.py` while you work, all of them at the end.
- A new tool: `docs/CONTRIBUTING-NODES.md` (three files, tests, docs). A new start: `patina/start/__init__.py` says what its first lines need; the values beside it are made up,
  never measured from someone's texture.
- General tools, not tricks for one texture. When a recipe needs a workaround, mend the tool.
- Every change updates its docs in the same commit. Generated pages: `python -m patina.docs_gen`, `python -m patina.core.diagnostics > docs/diagnostics.md`,
  `python -m patina.cookbook_gen --check`, `python -m patina.model.docs`, `python -m patina.shape.docs`.
- `patina/guide.md` stays one page (at most 130 lines); what is longer goes to `guide_layers.md`, `guide_materials.md`, `guide_checks.md`, `guide_mesh.md`, `guide_shape.md`, `guide_motion.md`.
