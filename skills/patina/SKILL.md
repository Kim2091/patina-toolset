---
name: patina
description: Make game-ready PBR materials (albedo, roughness, metallic, height, normal, AO), detailed meshes and textured props with Patina recipes, through the patina command line or the patina MCP server. Use when asked to create, edit, remake, match or export a procedural texture or material, or when a .pat, .asset or Patina shape (.py) file is involved.
---

# Patina

A short recipe becomes a finished material. You write the recipe, Patina checks it and renders it, **you look at the picture** and improve it.

**First read the guide: `patina guide`, or the MCP tool `guide`.** One page with the way of working, a whole recipe and the tools; do not write a recipe before. Longer pages:
`layers`, `materials`, `checks`, `mesh`; for detailed meshes `shape`. In a checkout of Patina also read its `AGENTS.md`.

## Which way

| Task | Shell | MCP |
|---|---|---|
| remake a picture or game texture | `patina start`, `patina start NAME ORIGINAL -o DIR`, then `patina compare RECIPE ORIGINAL` | `start()`, `start(name, original, folder)`, `compare(recipe, original)` |
| nothing comes close to it | `patina measure ORIGINAL -o FILE`, own `@pixel` functions | `measure(original, folder, options)` |
| match a scan with all its maps | `patina study SCAN`, `patina study RECIPE SCAN`, `patina realism RECIPE SCAN` | `study_surface`, `check_realism` |
| a material from words | copy a preset, or write a recipe | `list_presets`, `get_preset` |
| the settings of a tool | `patina nodes`, `patina describe NAME` | `list_nodes`, `describe_node([..])` |
| a machine, vehicle, device; an old mesh to remake | `patina guide shape`, `patina shape --new FILE.py`, `patina sheet FILE.py`, `patina check FILE.py` | shell only: a shape file runs as a program |
| a machine that moves, a film of it | `patina guide motion`, examples `examples/shapes/moving_arm.py`, `examples/shapes/walker/` | shell only |
| a prop (`.asset`: crate, barrel, pipe) | `patina guide mesh`, `patina ops`, `patina sheet FILE.asset` | `list_ops`, `check_asset`, `build_mesh`, `asset_sheet`, `render_asset`, `export_asset` |

## The loop

1. Save a working state, then `patina look FILE --about "crisper notches"` (MCP: `look(path, about=...)`) and **open the picture**. It shows exactly what is in the file, the warnings, and
   what the user changed and wrote on the page of `patina gui`. For a remake `compare` as well.
2. Say what is worst, from a distance first, then at full size (`--at X,Y`). Change that one thing.
3. A part looks wrong: `patina inspect FILE layer:rust.alpha` shows it alone, `patina stats` gives its numbers without a picture.
4. Before you call it done: `patina sheet FILE --size 1024 --one-to-one`. Relief in the raking light, no seam and no obvious repeat in the 2 x 2 tiles, roughness that varies, metallic 0 or 1,
   no layer at 0 %, no warnings left.
5. `patina export FILE --size 2048 --profile png -o DIR` (or `remix` with `--key` and the 16 digits of the game's material, or `package` for everything). Give the user the list of files.

## What saves rounds

- The user's changes are in the file already: read it again before you write, change single lines. Answer them with `--show "..."`.
- Every generator gets its own `seed=`; the same call twice is the same noise.
- Chips, stains and scratches come from `scatter`, `colonies`, `peel_off`, `scratches`, not from thresholded noise.
- Frequencies and counts are whole numbers; lengths are fractions of the tile's width (`patina units --tile 2 5mm 3cm`).
- MCP: pass the whole recipe or its path in every call, the server remembers nothing. Pictures are written to disk too; if you cannot see one in the answer, open the file.
- No graphics card: `--device cpu`.

Setting up the MCP server: `docs/mcp.md`.
