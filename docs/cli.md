# The command line

Every command also has `--help`.

```
patina guide [layers|materials|checks|mesh|shape]   # how to make a texture, on one page; the longer pages
patina start [NAME ORIGINAL -o DIR]     # a finished material with the places, colours and wear of a picture
patina measure ORIGINAL -o FILE.pat     # what stands where in a picture, as values for a recipe
patina compare FILE ORIGINAL            # a recipe beside its original, what differs, what to do next
patina gui [FILE|FOLDER] [--original PICTURE] [--size 1024] [--port 7870] [--no-browser] [--stay] [--device cpu|gpu|NAME]
                                        # a page in the browser that shows the material live, with sliders and versions: gui.md
patina look [FILE] [--about WORDS] [--before [VERSION]] [--only PICTURE,..] [--at X,Y] [--zoom N] [--light WHERE] [--show WORDS] [--wait [SECONDS]] [-o PNG] [--json]
                                        # for an agent: what that page shows of the saved recipe, what the person changed and wrote there: gui.md
patina --scan-root DIR COMMAND ...      # where scan("name") finds scanned sets (default reference/quixel)
patina check FILE [--json]              # validate; every error of a stage at once
patina compile FILE [--canonical]       # print the JSON IR
patina render FILE [--output NAME | --all] [--size 512] [-o out.png|DIR] [--device cpu|gpu|NAME] [--profile]
patina inspect FILE NAME... [--size 512] [-o DIR] [--json]
patina stats FILE [NAME...] [--size 512] [--above 0.05,0.5,0.95] [--json]   # numbers only, no image
patina sheet FILE [--size 512] [--supersample 1] [--width 1536 | --one-to-one] [-o out.png] [--against FILE2] [--profile] [--json]
patina sheet FILE --size 1024 [--panels albedo,rake_ul] [--crop X,Y,W[,H]]   # 1:1 panels, cropped
patina units [FILE] LENGTH... [--tile METRES] [--size 512]   # 5mm, 3cm -> widths, scatter sizes, frequencies
patina export FILE -o DIR [--size 2048] [--supersample 1|2|4|8] [--profile png|remix|remix-png|sbs|package] [--key HEX16] [--normal dx|gl|octa]
              [--clamp-displace] [--normal-16] [--device cpu|gpu|NAME] [--json]
patina nodes [--category C] [--json]    # every node with its signature
patina describe NAME... [--json]        # parameters, ranges, defaults, inputs, outputs (also height modes)
patina mesh FILE.asset [--budget background|prop|hero|vehicle|wide] [--json] [-o out.npz] [--no-cache] [--allow-blender-version]
patina bake FILE.py|FILE.asset|FILE.glb [--size N] [--maps curvature:0.004,ambient_occlusion,...] [-o DIR] [--flat] [--raw] [--json]   # normal, world normal, ID, AO, curvature, position, thickness
patina export FILE.asset -o DIR [--replaces mesh_<HEX16>] [--format usda|glb|usda+glb] [--profile remix:fallout4] [--lods 1-4]
patina sheet FILE --mode relief [--size 1024] [--crop X,Y,W]                 # deep relief from a low angle, steep places marked
patina sheet FILE.asset [--mode clay|wire|normals|uv_checker|parts|textured|uv_layout|ghost|all]
             [--texture ao|edge_convex|edge_concave|IMAGE] [--figure] [-o out.png] [--json]
patina ops [--group G] [--json]         # the asset language: parts, profiles, methods, maps, units
patina shape [NAME] [--new FILE.py]     # detailed meshes written as Python: the tools, one in full, a file to start from
patina shape painted|bare|solid --new FILE.pat    # the recipe of a worn stuff, to change
patina motion check|hoses|stills|film FILE.py [-o OUT] [--skins 400]    # a shape that moves: limits and collisions, the way of its hoses, pictures, a film
patina check FILE.py [--budget background|prop|hero|vehicle|wide] [--no-cache] [--json]
patina mesh FILE.py [--only PART,PART] [--budget background|prop|hero|vehicle|wide] [-o out.npz] [--no-cache] [--json]
patina sheet FILE.py [--mode material|relief|clay|stripes|wire|all] [--view SIDE|ROUND,ABOVE] [--focus PART|x,y,z|x0,y0,z0,x1,y1,z1] [--only PART,PART] [--cut x=0.1]
             [--picture 2560x1080] [--eye X,Y,Z --to X,Y,Z] [--sun ROUND,ABOVE] [--studio] [--rays 16]                # a picture of any shape, from an exact place, in other light
             [--against FILE|original] [--quick] [--width 1536] [--height 1152] [--each] [--size 1024] [-o out.png] [--no-cache] [--json]
patina export FILE.py -o DIR [--format usda|glb|usda+glb] [--replaces mesh_<HEX16>] [--size 2048] [--lods 1-4]
```

- `check` also takes an asset recipe (`.asset`); `mesh` builds its geometry in the pinned headless Blender
  (fetch it with `scripts/fetch_toolchain.sh blender`) and prints triangles, parts, materials, bounds, sharp
  edges and whether it is closed. See [mesh.md](mesh.md).
- `bake` writes the standard maps of a shape, an `.asset` or a mesh from elsewhere, flat and as they lie on the object; `sheet` on an `.asset` draws the 3D contact sheet (six views of one mode, or every mode), with the
  capture ghost's size and pivot difference in the readout. See [mesh-bake.md](mesh-bake.md).
- `FILE.py` is a **shape**: a Python file with a `build()`, made with the tools of `patina.shape`. It is run as a program, with your rights. See
  [guide_shape.md](../patina/guide_shape.md) and [shapes.md](shapes.md).
- `FILE` is a recipe (`.pat`) or a compiled IR document (`.json` from `patina compile`).
- `NAME` is a variable of the recipe, `variable.output` (for example `panels.height`), a material
  channel, `layer:<name>.<part>` (`mask`, `alpha`, or a channel of the stack after that layer) or
  `base.<channel>`.
- `render` writes `<recipe>.<NAME>.png` next to the recipe unless `-o` is given: Gray fields as 8-bit
  gray (clamped to 0..1), Color as sRGB. It prints the adapter it ran on; `--profile` adds per-node GPU
  times (layer stack nodes named like `layer:rust:albedo` or `material:ao`). Without `--output` it renders the material's albedo, or, when a recipe has no `material(...)`,
  the recipe's last assigned value. `--all` renders every material channel (`-o` is then a folder) and
  prints the height range and each layer's coverage. Normals are tangent space, DirectX convention.
- Colour: `palette` lays 3 to 6 colours over a surface in patches within patches, every piece its own mix; `patina analyze` reads
  them off a photo.
- Ground: `rocks` (scree, gravel, slabs, river pebbles, every stone its own broken solid) and `plants` (grass, creepers and
  rosettes grown leaf by leaf).
- Brick walls: `bricks`. Old walls: `masonry` (block, ashlar, field stones, in mortar that sags between them), `recess` (windows, arches,
  pillars with real depth, frames of cut stones) and `weather` (soot, rain runs and rubbed edges read from any height); `fine_detail` gives any
  surface close-up detail that holds up at one pixel; recipes in [cookbook.md](cookbook.md).
- `patina study SCAN` reads a scan's maps the way a texture artist does: its parts, the cross-section over their border, what high and low
  spots do to the colour. `patina study FILE SCAN` ranks what a recipe lacks beside it and names the setting that deals with each.
- `patina realism FILE REF` compares a recipe with a photo or scan and names what still looks fake (exit code 1): blur, plain
  noise, missing relief, plastic gloss, normals that do not fit, empty faces. Without `REF` it uses the natural range of real scans.
- Scanned surface sets: `scan("Set_Name")` loads a Megascans surface folder (albedo, roughness, normal,
  displacement, `asset.json`) as a surface in real units, for a base, a layer or masks; procedural layers
  in cm or mm stack on it at the right depth. Sets are found under `--scan-root DIR` (any command) or
  `$PATINA_SCAN_ROOT`, by default `reference/quixel`; `patina describe scan` lists them. No scans come with Patina, and
  scans you bought may not be passed on: do not put them, or renders of them, into a public repository. See
  [language.md](language.md#scanned-surfaces).
- Asset library (`presets/assets/`, game-ready props with mesh, atlas material and Remix export):
  `crate.asset` (military ammo crate in worn olive drab, yellow band, chipped edges and handles),
  `barrel.asset` (55-gallon oil drum, faded blue enamel, rust at the hoops and chimes, runs down the side)
  and `pipe.asset` (flanged 6-inch process pipe with bolted joints, peeling grey paint, rust at the joints).
  Their triplanar tiles are in `presets/assets/tiles/`. See [asset-library.md](asset-library.md).
- `sheet` writes `<recipe>.sheet.png`: raking light from two sides, a lit sphere, a 2 x 2 tile, every
  channel, and a readout with statistics, layer coverage, warnings and timings. `--against` makes an
  A/B sheet with difference views. See [preview.md](preview.md).
- `inspect` writes one PNG per name and prints min, max, mean, the 1st/50th/99th percentiles and the
  resolved field type (`--json` adds a histogram). Besides recipe names it reads the layer stack:
  `layer:paint.mask`, `layer:paint.alpha`, `layer:paint.height` (the stack after that layer) and
  `base.albedo`.
- `export` evaluates the material at `--size` and writes its maps. `png`: one PNG per channel (8-bit;
  height 16-bit; albedo and emissive sRGB; normals OpenGL style unless `--normal`). `remix`: DDS files
  with full mip chains made on the GPU (albedo and emissive `BC7_UNORM_SRGB`, normal `BC5_UNORM`
  octahedral, roughness, metallic and height `BC4_UNORM`, encoded by `toolchain/bin/bc7enc`), PNG
  copies, `material.usda` and `mod.usda` (replaces the game material `mat_<KEY>`; no AO, Remix has no
  AO input). `remix-png`: PNGs for the RTX Remix Toolkit's ingest plus `ingest.json`. `sbs`: a Substance Designer
  file with PNG maps; `package`: all of `remix`, `png` and `sbs` together. Every export
  writes `export.json` with the settings, warnings and timings. See [export.md](export.md).
- `--device` sets `PATINA_DEVICE`: `cpu` (lavapipe), `gpu` (the best hardware GPU), or part of an
  adapter name.
- Patina gives the graphics card short steps (8 ms), one at a time, so that the desktop stays usable. While nobody else wants
  the card it works without a pause; when a game or a film does, it rests as long as it works. `PATINA_GPU_SHARE=0.5` keeps it to
  half of the time in any case (0.05 to 1; unset or `auto`: no fixed limit).
- Exit codes: 0 success, 1 recipe errors (printed as diagnostics, never a traceback), 2 internal error.

