"""docs/shapes.md: every tool of patina.shape with its full text, made from the tools themselves.

    python -m patina.shape.docs            # writes it
    python -m patina.shape.docs --check    # exit 1 when it is out of date
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

from patina.lang.wear_calls import CALLS, signature

DOC = Path(__file__).resolve().parents[2] / "docs" / "shapes.md"

WEAR = "".join(f"| `thing.{signature(k)}` | {w.doc} |\n" for k, w in CALLS.items())
SURFACE = """## What a surface is like

Colour, roughness and metal say what a picture of a thing looks like; how it answers to light is more than that. A stuff follows the
[OpenPBR Surface](https://academysoftwarefoundation.github.io/OpenPBR/) of the Academy Software Foundation (version 1.1): **fuzz over a clear coat over a thin film over metal or a rough body with a reflection on it**.
`colour` is its `base_color`, `rough` its `specular_roughness`, `metal` its `base_metalness`, `coat` its `coat_weight`. The others:

| Argument | OpenPBR input | Default | Range | What it is | RTX Remix (`AperturePBR_Opacity`) | glTF |
|---|---|---|---|---|---|---|
@ROWS@

`m.stuff("receiver", colour="#1c1d1f", rough=0.42, ior=1.7)`, `m.stuff("barrel", colour="#a5a6a8", rough=0.3, metal=1, anisotropy=0.7)`, `m.stuff("stock", colour="#5a3a20", rough=0.5, coat=1, coat_rough=0.15)`.

- **A stuff that is given none of them is drawn and exported as it always was.** One of them is enough for the whole model, and the others then have the defaults of the specification: `coat=1` with `coat_ior=1.6`
  darkens the paint under it as real lacquer does (`coat_darkening=0` leaves that out), and mirrors sharply.
- What is most worth saying: `ior` of dull dark things (a black oxide reflects half as much again as black plastic), `diffuse_rough` of chalky, dusty and rubbery ones, `fuzz` of cloth, a real `coat_rough` of lacquer (0.1 to 0.3; only
  car paint is a mirror), `anisotropy` of what was turned or brushed.
- Aged stuffs (`worn=` and so on) have one surface for all of it: what shows under a chip has the same `ior`, `fuzz` and so on; only the coat goes where the recipe takes it off.

### For every place

A recipe (`picture=` or `skin=`) can say three of them for every place, with a value that has the OpenPBR name: `coat_weight`, `specular_roughness_anisotropy`, `specular_weight`, from 0 to 1, **multiplied with what the stuff says**.
They are read like the older `coat` (which is the same as `coat_weight` in a skin and still works), so the language needs nothing new: a map that means something is a line with a name. These three are the ones that Remix reads
from a texture too. Such a line turns the whole model on by itself.

```
rub = 1 - thing.edge_convex.smoothstep(0.0002, 0.0008)
coat_weight = 1 - rub                                                    # the varnish is gone at the edges
specular_weight = 1 - 0.7 * pores                                        # pits are dark also where they mirror
```

An anisotropy needs a direction: that of `u` in the texture, turned by `anisotropy_turn`. Boxes and turned parts have it along their sides or round them. The texture of an aged stuff is cut into pieces that lie as they fit,
so its recipe has to say the direction itself, along the marks of the tool: `lay = thing.lay`, or any other direction in space. glTF gets it exactly. Remix knows only along `u` and along `v`; where a piece of the texture
lies slantwise the highlight gets round (W619 says how much of the picture that is). `skin="machined"` does all of it.

### Where it departs from the specification

- **Everywhere**: no transmission, subsurface, coat anisotropy or a normal of the coat's own. Glass is `clear=`. `geometry_tangent` is an angle from `u`. `coat_darkening` takes the coat's inner reflection for a rough base also under a
  smooth one. The energy of a brushed lobe is an estimate, within 5 % for what is brushed (roughness up to 0.4).
- **The sheet** shows all of them. Many reflections inside the base are added by Turquin's method, layers by albedo scaling, as the specification proposes; a white thing in a white room stays white under every layer (`tests/test_openpbr_surface.py`). It has no
  light that goes from one place of the thing to another. A film is computed over the spectrum; on a stuff with a picture it takes grey metal or the `ior` for what is under it.
- **RTX Remix**: needs Remix Plus with its energy-conserving BSDF (`bsdf_model = 1` is written only for stuffs with one of these arguments). Its coat has `clear_coat_ior` 1.5 and `clear_coat_darkening` 0 when nothing is
  said, so both are always written. `specular_weight` for every place goes into `specular_occlusion_texture`, which multiplies the reflection straight on and works only while `rtx.specularOcclusion.enable` is on. A film
  replaces the tint of a metal's rim. **An older Remix leaves out inputs that it does not know**: the material is there, without coat, fuzz and film. Its glass has none of it but the refraction.
- **glTF** has no roughness of the body, no colour, refraction or darkening of the coat, and nothing that changes the reflection of a metal.

"""

INTRO = """<!-- generated by python -m patina.shape.docs; do not edit -->
# Shapes: every tool

Detailed meshes, written as a Python file with a `build()`. **How to go about it is on the page `patina guide shape`** ([guide_shape.md](../patina/guide_shape.md)); this is the reference.
On the command line: `patina shape` (one line each), `patina shape NAME` (one in full). Lengths are metres, angles degrees, z is up, the front looks to -y.
Example: [ray_gun.py](../examples/shapes/ray_gun.py).

## Worn stuffs

`m.wear(0.4)` for the whole model, `m.stuff(..., worn=, dirt=, dust=, rust=, under=)` for one stuff (when most of the surface is worn, those that say nothing age along; `worn=0` keeps one new). Such a stuff gets a texture of its own: its triangles are unwrapped, and at every pixel it is measured what the shape
is like there, together with all other parts. A recipe then decides what that place looks like. These come along: `painted` (a `coat`, a colour with a `rust=` of its own, or something `under` it), `painted_wood` (the same with `under="wood"`), `bare` (metal), `wood` (`wood=True`), `leather`, `rubber`, `plaster`, `asphalt`, `armour`, `casting` and `machined` (`skin="leather"` and so on), `solid` (everything else).
`patina shape painted` lists the numbers of a recipe and what they do; `m.stuff(..., tune={"flake": 2, "chip": 0.01})` sets them.
Paint is worked out in the order in which it fails: rust starts at edges, joints and points, creeps below the film, the film cracks into pieces, pieces without hold fall off, the rest curls up. That is decided once
on the shape itself, so every size of the picture shows the same damage. A thick coat such as `plaster` fails the same way, in whole pieces that also go round a corner.
`height=` in a recipe is in metres. The pictures show it as real depth: the triangles are the face of the thing, what lies deeper shifts behind what stands before it and lies in its shadow. At the outline of the thing it stays the mesh's own edge,
and a side steeper than about 45 degrees gets few pixels, so let a break lean.
`patina shape painted --new FILE.pat` writes one to change; `m.stuff("hull", colour=.., skin="FILE.pat", worn=0.6)` uses it. These lines, when it has them, are filled in from what `m.stuff` was told: `base`, `under`, `worn`, `dirt`, `dust`, `rust`; and always `chip` and `big` (metres, from the size of the thing), `s` (the seed) and `light` (how light the colour is, 0 to 1).
`patina sheet FILE.py --mode relief` shows it in grey, heights only: get that right before any colour. It is written like an `.asset` recipe ([asset-ops.md](asset-ops.md)): `fbm3d`, `worley3d`, `scratches3d`
and `triplanar` run over the shape without seams, and `thing` knows:

| Name | What it is |
|---|---|
| `thing.position`, `thing.normal_ws` | metres, and the way the surface looks; +z up |
| `thing.edges` | 0 on a face, about 0.7 along an edge, 1 at a corner; round edges count when they are small against the thing |
| `thing.edge_convex` | **metres** to the nearest outward edge of the same loose piece: a hard one, or a rounding of up to 1.5 mm, all of which is 0. At most 0.05 |
| `thing.edge_concave` | **metres** to the nearest inward corner: a groove, the foot of a wall, the line where another part touches. At most 0.05 |
| `thing.edge_touch` | **metres** to where another loose piece touches this one: a bolt, a washer, a pin, and not the inward corners of the piece itself. At most 0.05 |
| `thing.hollows` | 1 at the foot of a wall, round a bolt, in a groove |
| `thing.corners` | like edges, in the large (6 % of the whole thing, 18 cm at most): what sticks out and is knocked first |
| `thing.drips` | on a wall, 1 right below a hollow that holds water or dirt, fading further down |
| `thing.ao` | 1 open, 0 in the dark |
| `thing.sky` | 1 where nothing is above it, 0 where nothing falls on it |
| `thing.part_mask("lid")`, `thing.piece_id` | one part; a number for each loose piece |
| `thing.pixel` | **metres** that one pixel of the picture covers. A crack or scratch thinner than that has to be drawn one pixel wide and fainter, or it breaks up into dots; sand that is finer melts into its mean |
| `thing.grain`, `thing.grain_end` | where in the log each loose piece was sawn from, metres: x and y from the pith, z along the grain, which is the longest direction of the piece; 1 where the fibres are cut across. `skins/wood.pat` draws rings, fibres and knots with it, and the `thing.film_...` maps of such a recipe are those of paint on wood: strips along the grain |
| `thing.curvature(0.004)` | 0.5 flat, above it an edge (0.83 along a sharp right angle, 1 at the corner of a box), below it a hollow, within so many metres; `.convexity` has only the edges, `.concavity` only the hollows, both 0 when flat |
| `thing.ambient_occlusion(0.05)` | 1 open, 0 shut in; what hides it counts less the farther off it is, nothing beyond so many metres. Exactly 1 on an open face |
| `thing.thickness(0.02)` | metres of material behind the surface, at most so many |
| `thing.runs(0.1)`, `thing.run_start(0.1)` | 1 right below a ledge, a bolt, a seam or a top edge, fading to 0 that many metres further down; where that run comes from |
| `thing.cut_side(0.09)` | on the narrow side of a plate at most that many metres thick, where it was cut: `.x` metres along the cut, `.y` metres from one face to the other, `.z` 1 there and 0 elsewhere |
| `thing.lay` | which way the tool went that made this face, a direction in space: round the axis on what was turned, along the longest side of any other face. A line `lay = thing.lay` beside `specular_roughness_anisotropy` draws the highlight out across it |
| `thing.turned` | on what was turned on a lathe, its flat ends too: `.x` metres from the axis, `.y` metres along it, `.z` 1 there and 0 elsewhere. Found from the shape, for every loose piece |
| `thing.film_front` | what has become of a brittle film of paint on this shape, with the recipe's own `rust`, `chip` and `s`: **metres** that the rust has crept below it from edges, joints and points; below 0 it is still sound |
| `thing.film_crack`, `thing.film_open` | metres to the nearest crack in it; how far that crack gapes, 0 to 1 |
| `thing.film_bare`, `thing.film_primer` | 1 where the film has come off the metal; 1 where only its top coat has |
| `thing.film_lift`, `thing.film_rim` | metres that a loose piece curls up; metres to where the film is gone, below 0 on bare metal (how far it is to the paint: old rust in the middle, young beside it) |
| `thing.position_normalized`, `thing.world_normal`, `thing.id` | 0 to 1 over the box round the whole; another word for `normal_ws`; a number for each part |

**Ready wear**, one line each, with real sizes in metres:

| Call | What it is |
|---|---|
""" + WEAR + """
`amount` runs from 0 (none) to 1, `contrast=1` gives a hard border as of a chip, less lets it fade as dirt does, `seed` puts it elsewhere, `noise=` takes a noise of your own. Example:

```python
bare  = thing.edge_wear(amount=0.4, width=0.002)                # paint is off: 1 - bare is the mask of the paint
grime = thing.dirt(amount=0.5, width=0.006)
rusty = thing.streaks(amount=0.5, length=0.05, width=0.003)
```

A map can also be frayed directly: `wear_mask(thing.convexity(0.004), noise=fbm3d(thing.position, scale=300), level=0.3)`. The noise there **multiplies** the map, so where the map is 0 nothing comes, whatever the noise is.

**Wear of a real width** comes from `thing.edge_convex`: `rub = 1 - thing.edge_convex.smoothstep(0.0002, 0.0008)` is worn all over the rounding and up to 0.8 mm into the faces beside it, on a screw as on a door.
`thing.edges` is made for large marks: it reaches 1.1 % of the thing's size into the faces (2 to 14 mm). Multiply the two for wear that is strongest at corners and stays narrow. A ring of dirt round every bolt:
`1 - thing.edge_concave.smoothstep(0, 0.001)`. The measurement is a general one, [mesh-bake.md](mesh-bake.md#edge-distance-of-any-mesh-patinameshedge_linespy).

The lines `base under worn dirt dust rust chip big light s` at its top (those that are there) are filled in with what `stuff()` was told (`chip`: a typical chip, `big`: the size of the thing, both metres). A value named `coat` says where the clear coat still is; [three more](#for-every-place) are for other sides of the surface.
Such a texture has 256 to 4096 pixels, about one for each 3000th of the thing; `pixel=0.0002` (metres) asks for finer ones. When one picture cannot give that, the stuff gets several by itself, up to six; a single piece that is too large for one, such as a wall, goes over them side by side, never across a face (`hull`, `hull_2`, ..), divided between loose pieces and never across a surface; W323 says when that is still not enough. **There is nothing to lay out by hand:** one material is one stuff, however large; do not split it to make it sharper. An export makes it at most `--size` large. Large ones are made in windows of 1024 pixels, so they need time, not memory.
A close-up only makes the part that shows, and there finer than `pixel=` and the largest picture when the view needs it: from 20 cm away a wall is as sharp as a brick, and a small part is finer than its own small picture. The damage is the same as in an overview; nothing of this goes into an export.

**The maps say where, noise only breaks up the outline.** Chips belong where `edge_convex`, `edges` and `corners` are, dirt where `hollows` are and `ao` is dark, dust where `sky` is open, runs where `drips` are. Multiply such a map by noise; noise that is added puts wear where it has no cause. In the middle of an open face only a scratch or a pinhole starts rust.

**Fine grain.** What is seen from 30 cm has grain of 0.05 to 0.2 mm (blasted alloy, moulded plastic, phosphate): `fbm3d(thing.position, scale=8000)` is one of 0.12 mm, `scale` being waves per metre. Give it height, a third of
its width at most, and enough pixels: three for each wave keep nearly all of its slopes, two keep two thirds, one nearly nothing. An export names a recipe whose noise is finer than that (W311). The way out for small parts is `pixel=0.00004`; a close-up looks for finer pixels by itself.

@SURFACE@## The commands

| Command | What it does |
|---|---|
| `patina shape --new FILE.py` | writes a small shape to start from |
| `patina shape painted --new FILE.pat` | writes the recipe of a worn stuff, to change; also `bare`, `solid` |
| `patina check FILE.py` | runs it and looks from 25 directions for holes, faces that are inside out and faces in the same place; finds pieces that hang in the air and narrow slits between parts that one sees through; for worn stuffs also how well the picture is used (W322), whether it is sharp enough (W323) and whether two places share a spot of it (W324) |
| `patina bake FILE.py [--maps ...]` | the standard maps as pictures, flat and on the object: normal, world normal, ID, ambient occlusion, curvature, position, thickness ([mesh-bake.md](mesh-bake.md#the-standard-maps)) |
| `patina mesh FILE.py [--only PART,PART] [--budget KIND] [-o FILE.npz]` | triangles, place and building time of every part, and how good the net is; `-o`: the raw arrays |
| `patina sheet FILE.py` | pictures. `--mode material, relief, clay, stripes, wire, all`; `--view` a side or `DEGREES_ROUND,DEGREES_ABOVE`; `--focus` a part, a place `x,y,z` as seen from 10 cm away, or a box; `--only`; `--quick`; `--width`; `--picture 2560x1080`; `--eye 0.3,-0.5,0.2 --to 0,0,0.1`; `--sun ROUND,ABOVE`; `--studio`; `--each`; `--against FILE` or `original`. Close up, the height of a worn stuff throws shadows: the lip of a chip, a lifted flake |
| `patina export FILE.py -o FOLDER [--format usda, glb, usda+glb] [--profile remix:metres] [--replaces HASH] [--lods 1-4]` | glTF and RTX Remix files |

**Which light.** The sheet shows a sunny day. Dull metal, lacquer and rubber tell little there: how rough a surface is shows in what it mirrors. `--studio` is a dark room with four large soft lights and
black between them (one high on the left, an upright strip on the right, one above, one behind); they go along with the one who looks, or stand still where `--sun` says. `--eye` and `--to` take the
place of `--view` and `--focus` when a picture has to be seen from an exact place, as from 30 cm. Every picture sees 30 degrees from its lower to its upper border.

All of them take `--json`. A shape file is a program and runs with your rights. `patina gui` and the MCP server do not run it.

## What is exported

One mesh and one material for each stuff. The glTF file is in metres, y up. The USD file is made for **Fallout 4** unless you say otherwise: 70 units per metre, z up.
For another game say `--profile remix:metres` (1 unit per metre, z up).

The parts of one stuff become one mesh, which is what games want. **Which triangle came from which part** is in `export.json` under `parts`: `{"name": "lid", "mesh": 0, "material": "toaster_shell", "first_triangle": 1200, "triangles": 340}`.
`mesh` counts the meshes of `asset.usda` from 0; the triangles are in the file's own order. The glTF file has the same materials in the same order. A part of two stuffs has a line for each.

**Pieces that repeat** (bolts, wheels, letters on both sides) are stored once in the glTF file and placed by nodes, `bolt`, `bolt_2`, ..., when their shape, texture and tint agree.
A node has to save at least 96 triangles, all of them together 500.
Not for worn stuffs: there every copy has its own place on the picture. Copies are found best when they are made in one part (`m.add("bolt", [bolt(.01).move(x=x) for x in ...])`).
`export.json` lists them under `settings.glb_repeats`, and each line of `parts` says under `glb` which triangles are left in the first node.
`asset.usda` always holds every triangle: Remix does read USD point instancers, but it gives each one a ray tracing structure of its own, which it avoids for small meshes on purpose.

**Levels of detail**: `--lods 3` writes `thing_lod1.glb`, `thing_lod2.glb`, `thing_lod3.glb` beside `thing.glb`, see [asset-export.md](asset-export.md#levels-of-detail).

- **glTF**: colour, roughness, metal, normal map; glass, clear coat and light as the usual extensions (`KHR_materials_transmission`, `_clearcoat`, `_emissive_strength`), the rest of the surface as [above](#what-a-surface-is-like).
- **RTX Remix (USD)**: opaque materials with their DDS files, glass as Remix's own glass, light as an emissive colour. A stuff with nothing but `coat=1` becomes glossier instead of getting a coat, so that any Remix shows it; one that is given an argument of
  [the surface](#what-a-surface-is-like) gets `bsdf_model = 1` and the coat, fuzz and film of Remix Plus. An older Remix does not know these inputs and shows such a stuff without them.
- A plain colour is written as a small picture. A `picture=` recipe is rendered at `--size` and repeats over the mesh. A worn stuff has textures that fit only this mesh, in the GLB also its ambient occlusion (red of the roughness and metal picture); its normal map is written twice, in the frame of Remix and in that of glTF ([asset-export.md](asset-export.md), "The GLB"); the clear coat has a map too (glTF), and is glossy only where it is left (Remix).
- An imported mesh (`read`) may be part of a model, `m.add("crate", read("crate.glb", mend=True))`. Its textures (colour, roughness, metal, bumps, light) are shown in the sheet and written again, square and no larger than they came.
  What does not come along: see-through places of a colour picture (leaves on cards become solid), clear coat, glass, textures that are shifted or turned by the file, bones and animation. A USD file brings its form only.

"""


THERE = {                                                # argument: (Remix Plus, glTF)
    "diffuse_rough": ("`base_diffuse_roughness`", "-"),
    "specular": ("`specular_weight`; not on metal", "`KHR_materials_specular` specularFactor; not on metal"),
    "specular_colour": ("`specular_color`; the rim of metal (F82) too", "`KHR_materials_specular` specularColorFactor; not on metal"),
    "ior": ("`specular_ior`", "`KHR_materials_ior`"),
    "anisotropy": ("`anisotropy_constant` or `_texture`, roughness turned into Remix's form", "`KHR_materials_anisotropy`, roughness turned into that of glTF"),
    "anisotropy_turn": ("0 and 90 only (the sign of the anisotropy), else W619", "anisotropyRotation"),
    "coat_rough": ("`clear_coat_roughness`", "`KHR_materials_clearcoat` clearcoatRoughnessFactor"),
    "coat_colour": ("`clear_coat_color`; the same from every side", "-"),
    "coat_ior": ("`clear_coat_ior`", "-; always 1.5"),
    "coat_darkening": ("`clear_coat_darkening`", "-"),
    "fuzz": ("`fuzz_weight`", "`KHR_materials_sheen`, times the colour"),
    "fuzz_colour": ("`fuzz_color`", "`KHR_materials_sheen` sheenColorFactor"),
    "fuzz_rough": ("`fuzz_roughness`", "sheenRoughnessFactor; the lobe there is another one (Charlie)"),
    "film": ("`enable_thin_film`: there from 0.5 on, else W619", "`KHR_materials_iridescence` iridescenceFactor"),
    "film_thick": ("`thin_film_thickness_constant`, in nanometres", "iridescenceThicknessMaximum, in nanometres"),
    "film_ior": ("`thin_film_ior`", "iridescenceIor"),
}


def surface_text() -> str:
    from patina.model.surface import COLOUR, INPUTS

    rows = []
    for k, (name, default, lo, hi, doc) in INPUTS.items():
        d, span = ("white", "a colour") if lo is COLOUR else (f"{default:g}", f"{lo:g} to {hi:g}")
        rows.append(f"| `{k}` | `{name}` | {d} | {span} | {doc} | {THERE[k][0]} | {THERE[k][1]} |")
    return SURFACE.replace("@ROWS@", "\n".join(rows))


def _and(v) -> str:
    from patina.model.surface import INPUTS

    if v.surface is None:
        return ""
    short, said = {x[0]: k for k, x in INPUTS.items()}, v.surface.changed()
    return ", ".join(f"{short[k]} " + (" ".join(f"{c:g}" for c in x) if isinstance(x, tuple) else f"{x:g}") for k, x in said.items()) + (f"; {v.wear.under} under it" if v.wear and v.wear.under else "")


def markdown() -> str:
    import patina.shape as S
    from patina.shape.cli import _importing, catalogue, rare
    from patina.shape.extras import extras
    from patina.shape.stuff import READY

    out = [INTRO.replace("@SURFACE@", surface_text()).rstrip() + "\n"]
    for g, tools in catalogue().items():
        out.append(f"## {g[0].upper() + g[1:]}\n")
        for name, sig, _ in tools:
            n = name.split(".")
            o = getattr(S, n[0]) if len(n) == 1 else getattr(getattr(S, n[0]), n[1])
            out += [f"### `{name}{sig}`\n", " ".join((inspect.getdoc(o) or "").split()) + "\n"]
    out.append("## Extras for rare jobs\n\nNot part of `from patina.shape import *`: a file that needs them imports them by name.\n")
    for g, (_, tools) in rare().items():
        m = extras()[g]
        says, *rest = inspect.getdoc(m).split("\n\n")
        out += [f"### {g}\n", f"{says}\n\n```python\n{_importing(g)}\n```\n"]
        out += [("```python\n" + inspect.cleandoc("\n" + x) + "\n```" if x.startswith("    ") else x) + "\n" for x in rest]
        out += [x for name, sig, _ in tools for x in (f"#### `{name}{sig}`\n", " ".join((inspect.getdoc(getattr(m, name)) or "").split()) + "\n")]
    out += ["## Ready materials\n", "| Name | What it is | Colour (linear) | Roughness | Metal | Coat | Clear | Glow | And |", "|---|---|---|---|---|---|---|---|---|"]
    for k, v in READY.items():
        c, r, m = v.plain or ((), 0, 0)                     # without: it has a picture
        out.append(f"| `{k}` | {v.doc} | {', '.join(f'{x:.2g}' for x in c) or 'a picture'} | {r if c else '-'} | {m:g} | {v.coat:g} | {v.clear:g} | {v.glow:g} | {_and(v)} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    text = markdown()
    if "--check" in (sys.argv[1:] if argv is None else argv):
        ok = DOC.is_file() and DOC.read_text(encoding="utf-8") == text
        print("docs/shapes.md is up to date" if ok else "docs/shapes.md is out of date: run python -m patina.shape.docs")
        return 0 if ok else 1
    DOC.write_text(text, encoding="utf-8")
    print(f"wrote {DOC}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
