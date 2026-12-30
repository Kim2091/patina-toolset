# The patina MCP server

`patina-mcp` lets an LLM client (Claude Code, Claude Desktop, any MCP client) make materials without a
shell. It speaks MCP over stdio and calls the same functions as the `patina` command line, so a recipe
behaves the same in both.

## Install

```
cd /path/to/patina
uv sync --extra mcp            # the MCP Python SDK is an optional extra
.venv/bin/patina-mcp --help
```

Options:

| Option | Meaning |
|---|---|
| `--out DIR` | where recipes passed as text and every rendered image go (default `$PATINA_MCP_OUT`, else `patina-out` in the server's working folder) |
| `--device cpu\|gpu\|NAME` | sets `PATINA_DEVICE`: `cpu` is lavapipe, `gpu` the best hardware GPU (the default when unset), or part of an adapter name |

## Register it

### Claude Code

```
claude mcp add --transport stdio --scope project patina -- \
    /path/to/patina/.venv/bin/patina-mcp \
    --out /path/to/patina/out/mcp
```

- `--scope project` writes `.mcp.json` in the current project (shared with the repo); `--scope user` makes
  it available in every project; leave it out for this project only, private to you.
- Add `--device cpu` after `patina-mcp` on a machine without a GPU, or set it with
  `--env PATINA_DEVICE=cpu` before the server name.
- `claude mcp list` shows it; `/mcp` inside a session shows its state and tools.
- Copy `skills/patina/` to `.claude/skills/patina/` in the project (or `~/.claude/skills/patina/`) so
  Claude Code knows the check, render, look, edit loop.

### Any other client (Claude Desktop, Cursor, ...)

Most clients take the same JSON block, in their MCP settings file (`claude_desktop_config.json`,
`.cursor/mcp.json`, a project `.mcp.json`):

```json
{
  "mcpServers": {
    "patina": {
      "command": "/path/to/patina/.venv/bin/patina-mcp",
      "args": ["--out", "/path/to/patina/out/mcp"],
      "env": {"PATINA_DEVICE": "gpu"}
    }
  }
}
```

Use full paths: clients start the server from their own working folder.

## Tools

| Tool | Arguments | Answer |
|---|---|---|
| `guide` | `topic=None` | how to make a texture, on one page (`patina guide`); `topic` = `layers`, `materials`, `checks`, `mesh`: the longer pages |
| `start` | `name=None`, `original`, `folder`, `options=None`, `force=false` | without a name the finished materials; with one: `recipe.pat` with the places, colours and wear of the original in `folder`, what to turn first, and the picture beside the original (`patina start`) |
| `measure` | `original`, `folder`, `options=None` | `original.measured.pat` in `folder`, what was found, and a picture with it drawn on the original (`patina measure`; `options` as in the shell, e.g. `--rows dark --spots light`) |
| `compare` | `recipe`, `original`, `at=[0.5, 0.5]`, `final=false`, `size=2048` | the recipe beside its original, what differs in numbers, and what to do next (`patina compare`) |
| `look` | `recipe=None` (a path), `about=None`, `only=None`, `at=None`, `zoom=None`, `light=None`, `before=None`, `show=None`, `wait=None` | one picture of the recipe as it is in the file now, as the person sees it on the page of `patina gui`; warnings and layers; what the person changed and wrote there (`patina look`, [gui.md](gui.md)). `about="crisper notches"` names the version; `before=true` or a version: before and after; `only=["cut", "height"]`, `at=[0.3, 0.7]`, `light="low"`: fewer and larger pictures, one place, another light; `show="..."` says it on the page and turns the page there; `wait=50` waits first until the person has done something. Without a page the server makes the picture itself |
| `list_nodes` | `category?` | the `patina nodes` table |
| `describe_node` | `names[]`, `thumbnails=false` | the `patina describe` text (nodes, the height modes `add`/`subtract`/`height_max`/`height_min`/`height_blend`/`replace`/`keep`, and `mask_of`/`alpha_of`); with `thumbnails`, the node's picture from `docs/nodes/img/` |
| `list_presets` | none | JSON: name, description and path of each preset in `presets/` |
| `get_preset` | `name` | the preset's recipe text |
| `check` | `recipe` | JSON: `ok`, `ir_hash`, `nodes`, `recipe_path`, `diagnostics`, `text` |
| `render` | `recipe`, `view="sheet"`, `size=512`, `against?`, `width=1536`, `one_to_one=false` | the sheet (or one value) as an image, the readout text, and JSON with the image path and the warning codes (`{"a": [...], "b": [...]}` for an A/B sheet). `one_to_one` lays the sheet out at one texel per pixel (size 128 to 1024; the PNG on disk is 1:1, the image sent back is scaled to the client limit). `panels=[...]` (rake_ul, rake_lr, sphere, tiled, albedo, normal, roughness, metallic, height, ao, emissive) and `crop=[x, y, w(, h)]` (texels) give a small strip of 1:1 panels instead (size 128 to 2048), as `patina sheet --panels/--crop`. `against` takes a recipe, not an image |
| `study_surface` | `subject`, `reference_path=None`, `names=None` | a scan folder alone: how it is built, in sentences (its two parts, the cross-section over their border, what high and low spots do to the colour); a recipe and a scan folder: what the recipe lacks, the most visible first, each with the setting that deals with it. `names="brick,mortar"` names the higher and the lower part. JSON `text`, `describes`, `findings`, `notes`, and the picture |
| `check_realism` | `recipe`, `reference_path=None`, `like=False`, `kind=None` | text: pass, or what still reads as a clean drawing beside the reference (ruled joints, units all alike, faces without detail, dirt in the wrong places, colour shifts, openings that are painted on instead of sunk in; blur, plain noise, missing relief, one roughness everywhere, normals that do not fit the height, patches that repeat), each with what to change. `like=True`: the reference is another sample of the same material, not the exact picture. Without a reference: the natural range of scanned surfaces. `kind`: the kind of material (`masonry`, `asphalt`, ...) |
| `inspect` | `recipe`, `targets[]` (at most 8), `size=512` | statistics per target and one image each |
| `stats` | `recipe`, `targets[]?`, `size=512`, `above?` | JSON, numbers only (no image, does not count as a render): per target min/max/mean, percentiles 1/5/50/95/99, share above each threshold; layer coverage and on-top shares; warnings; `text` (same as `patina stats`). A target that reads `below` comes back once per layer as `NAME@LAYER` with a `context`; thin strokes, dark albedo, `colonies(cover=)` asked/got and thin stamps add `notes`; each layer has its typical albedo `colour`; small layers add `spots` (where they landed, and a crop to look at the largest); with `material(tile_size=...)` also `texel_mm` and `depth_mm`. An asset recipe (`.asset` path, or text calling `mesh(...)`, with `base_dir?`, `parts?`, `materials?`): the readable text first, then the same numbers as indented JSON; the atlas material's channels over the texels inside UV islands (height in mm, no "outside 0..1" share), each layer's `covers` (its alpha summed: a texel at 0.5 counts half), `any` (alpha above 0) and `over half` (alpha above 0.5) shares and visible share, seam ratios (`flat_step` for channels that are one plain value) and the memory line, no image. `parts=["lid"]` / `materials=["paint"]` count only those texels (both: texels in both; the layers then also get a `here` line); a name the asset does not have is E401 / E403 |
| `export` | `recipe`, `out_dir`, `size=2048`, `profile="png"`, `key?`, `normal?` | JSON: the file list with sizes, export warnings |

- **`recipe`** is the recipe text itself or a path to a `.pat` file (or a compiled IR `.json`). Text with a
  line break is always text; one line ending in `.pat`/`.json`, or naming an existing file, is a path.
  Text is saved as `<out>/recipes/<hash>.pat`; diagnostics point into that file, and `check` returns its
  path.
- **`view`** is `"sheet"` or any name `patina inspect` takes: a material channel (`albedo`, `roughness`,
  `height`, `normal`, ...), a recipe variable, `name.output`, `layer:NAME.mask`, `layer:NAME.alpha`,
  `layer:NAME.<channel>`, `base.<channel>`. `against` (a second recipe, text or path) makes the A/B sheet
  of [preview.md](preview.md) and works with `view="sheet"` only.
- **`size`** is the texture size, a power of two from 16 to 2048 for `render`/`inspect`; `export` takes
  16 to 8192 (default 2048).

### Asset tools (mesh recipes, `.asset`)

| Tool | Arguments | Answer | CLI |
|---|---|---|---|
| `list_ops` | `group?`, `as_json=false` | every part, profile, combiner, method, mesh map and the asset texture functions (`fbm3d`, `worley3d`, `triplanar`) with signatures, units and one line each | `patina ops` |
| `check_asset` | `recipe`, `base_dir?` | JSON: `ok`, `parts`, `materials`, `bake`, `atlas`, `has_material`, `export`, `mesh_builds`, `recipe_path`, `diagnostics`, `text` | `patina check FILE.asset` |
| `build_mesh` | `recipe`, `base_dir?`, `no_cache=false`, `save_npz=false` | the `patina mesh` summary, then JSON: `summary` (triangles, vertices, parts, materials, bounds in metres, sharp edges, manifold, ...), `uv` (resolution, islands, texel density, `utilisation`, worst island density, `overlap_texels`), `ghost`, `topology` (budget, thin triangles, hidden surface, repeated pieces), `worker` (pid, starts), warnings | `patina mesh FILE.asset` |
| `asset_sheet` | `recipe`, `mode="clay"`, `texture?`, `figure=false`, `size?`, `width=1536`, `base_dir?`, `no_cache=false`, `focus?`, `against?` | the 3D contact sheet as an image, the readout lines, JSON with the image path and report. Modes: `clay`, `wire`, `normals`, `uv_checker`, `parts`, `textured`, `uv_layout`, `ghost`, `all`, `material`, `material_normals`. `focus`: a close-up of one part (its name; every `.array`/`.radial`/`.mirror` copy belongs to the part) or of a box `[x0, y0, z0, x1, y1, z1]` in metres (the mesh is cut open at the box, cut faces flat dark grey, the views framed on what lies inside the box; the first readout line gives px per mm per flat view). `against`: the earlier recipe (text or a `.asset` path, not a PNG): an A/B sheet with one row per view (3/4 front, front, right, 3/4 back) and columns A, B and what changed (B in grey, the change in red), both framed alike; same mode, size and focus; the readout gives the changed share per view (`report.ab_views`), both sides' warnings and A's layer coverage. Not with `mode="all"` or `uv_layout` (E213) | `patina sheet FILE.asset --mode M [--focus PART] [--against OLD.asset]` |
| `render_asset` | `recipe`, `size?`, `base_dir?`, `no_cache=false` | one image of every atlas channel, the layer summary and seam check, JSON with each channel's PNG path, `layers`, `seams` | `patina render FILE.asset` |
| `export_asset` | `recipe`, `out_dir`, `format?`, `profile?`, `replaces?`, `size?`, `subsets?`, `double_sided?`, `interim_preset?`, `name?`, `base_dir?`, `no_cache=false`, `lods=0` | JSON: `summary`, the file list with sizes, `settings`, `timings_ms`, export warnings | `patina export FILE.asset` |

- **`recipe`** is the `.asset` text or a path to a `.asset` file (or an asset IR `.json`). Text is saved as
  `<out>/recipes/<hash>.asset`. Relative paths inside it (`triplanar("tiles/olive_paint.pat", ...)`,
  `capture("crate.usda")`) resolve from **`base_dir`** when given, else from `<out>/recipes/`: pass
  `base_dir` or write absolute paths. Diagnostics always name the saved file. A recipe file resolves its
  paths from its own folder (`base_dir` with a path is E213).
- **`size`** (asset tools) is a power of two from 64 to 4096, default the recipe's
  `atlas(resolution=...)`; 512 is quick while editing.
- `check` with a `.asset` path answers like `check_asset`; `render`, `inspect` and `export` with a
  `.asset` path give E213 and name the asset tools.
- `export_asset` with recipe text names the asset `asset` unless `name` is given.
- The guide's "Mesh assets: the workflow" section has the order of calls and what to look at after each.

## How it behaves

- **Stateless.** The server keeps no "current recipe". Every call gets the full recipe, so a client can
  retry, branch and compare freely. The evaluator's caches make repeated calls cheap.
- **Images.** Every image is sent as MCP image content, long edge at most 1568 px. It is a PNG when that
  stays under about 1 MB, otherwise a JPEG at the best quality that fits. The full-size PNG is always
  written to `<out>/renders/` and its path is in the answer (`image.path`), for clients that cannot show
  tool images. File names carry a hash of the recipe and the arguments, so earlier renders stay on disk
  for comparison.
- **No structured output on any tool.** Some clients copied image base64 into a JSON text block when a
  tool declared structured output; every patina tool returns plain content blocks.
- **One render at a time.** `render`, `inspect` and `export` run in a worker thread under one lock. A
  call that arrives while another renders waits for it; it never fails because the GPU is busy. The wait
  is reported as `queued_ms`.
- **Errors are diagnostics.** A recipe problem comes back as `{"ok": false, "diagnostics": [...],
  "text": ...}` with the codes of [diagnostics.md](diagnostics.md), exactly as `patina check --json`
  gives them; the tool call itself succeeds. A bug in patina is E506 (its traceback goes to the server's
  stderr, which the client logs); an export call on a build without the exporter is E609. A folder the
  server cannot write (a read-only file system or sandbox, no permission, a full disk) is E601: the
  message names the file, the hint the folder, the cause and the setting that moves it (the cache with
  the Blender worker's logs and jobs: `PATINA_CACHE_DIR`; renders and saved recipes: `--out` /
  `PATINA_MCP_OUT`; the worker socket: `XDG_RUNTIME_DIR`). No answer ever holds a Python traceback.
- **Unknown arguments are errors.** An argument a tool does not take (`asset_sheet(..., againts=...)`)
  is E202 with the closest name and the list of the tool's arguments; nothing is silently dropped.
- **Blender stays warm.** The asset tools share one Blender worker for the life of the server (the CLI
  starts one per command and relies on the disk cache). A worker that crashes is restarted by the next
  call; the worker exits with the server. UV packs are also kept in memory per mesh and atlas setting, so
  `build_mesh`, `asset_sheet`, `render_asset` and `export_asset` of one asset build and pack once (the
  crate: about 3 s for the first call, under 1 s for the next ones on the CPU device). Asset tools run
  under the same one-at-a-time lock as the texture renders.
- **stdout belongs to the protocol.** The server moves anything else that writes to stdout (libraries,
  GPU drivers) to stderr, so stray output cannot break the connection.

## Testing it

- `tests/test_mcp_server.py` drives every tool through an MCP client session (in memory).
- `tests/test_mcp_assets.py` does the same for the asset tools and `list_ops`; its
  `test_stdio_end_to_end` starts `python -m patina.mcp_server` as a subprocess and drives list_ops ->
  check_asset -> build_mesh -> asset_sheet (clay, material) -> render_asset -> export_asset (USD mod + GLB)
  of `tests/recipes_assets/ammo_crate.asset` over stdio, then checks that the Blender worker exited with
  the server (skipped without the pinned Blender).
- `bench/mcp_smoke.py` starts the real `patina-mcp` over stdio and walks through the loop like a client:

  ```
  cd /path/to/patina
  PATINA_DEVICE=cpu .venv/bin/python bench/mcp_smoke.py                    # export may be E609 (accepted)
  PATINA_DEVICE=cpu .venv/bin/python bench/mcp_smoke.py --require-export   # once the exporter is merged
  ```

- `scripts/mcp_call.py` calls one tool through the real server over stdio, for agents or scripts that
  cannot attach an MCP client: it prints the text answer and saves returned images as PNGs.

  ```
  PATINA_DEVICE=cpu .venv/bin/python scripts/mcp_call.py --list
  PATINA_DEVICE=cpu .venv/bin/python scripts/mcp_call.py asset_sheet '{"recipe": "/abs/prop.asset", "mode": "material"}' --out /abs/folder
  ```

### Fresh-agent test

A fresh Claude Code session, with only the MCP server registered and the skill installed, must make and
export a tiling material through MCP alone:

1. Register the server (above) in a scratch project folder that has no patina source, and copy
   `skills/patina/` into its `.claude/skills/`.
2. Start `claude` there and give one brief, for example: "Make a seamless mossy cobblestone material with
   patina and export it as PNGs to `out/fresh-agent/`."
3. Pass when: the agent calls `guide`, renders and looks at a sheet, fixes what it sees, exports, and the
   exported files exist; the session used no shell command on patina. Note the renders used and the
   check errors hit.
