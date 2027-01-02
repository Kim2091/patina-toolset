# Detailed meshes

Patina can also build 3D models: machines, devices, furniture, vehicles. You write them as a short Python file called a **shape**. It needs no Blender.

> **A shape file runs as a program on your computer, with your rights.** It can do anything you can do. Never build a shape from someone you do not trust, and read one you were sent before you run it.

![A toy ray gun](../docs/shapes.png)

## Your first one

```
patina shape                    # every tool, one line each
patina shape press              # one tool in full
patina shape --new lamp.py      # writes a small wall lamp to start from
patina sheet lamp.py            # pictures: from two corners and close up
patina check lamp.py            # what pictures hide: holes, inside-out faces, pieces in the air, slits one sees through
patina mesh lamp.py             # triangles and size of each part, thin triangles, hidden surface
```

Open the picture after every change.

A shape file has a `build()` function that returns a model. This is a very small one:

```python
from patina.shape import *

def build():
    detail(0.00015)                                    # how far curves may stray, in metres
    m = Model()
    m.stuff("shell", colour="#c9d6cf", rough=0.35, coat=1)
    m.add("body", box(0.3, 0.2, 0.1, round=0.01), "shell")   # name, part, what it is made of
    return m
```

Lengths are metres, z is up, and the front of the model looks towards -y. Things stand on the ground at z = 0.

## The method

Work from large to small. It keeps mistakes cheap.

1. **Form.** Get the proportions and outline right first, in plain grey (`patina sheet lamp.py --mode clay`). Know what the thing is made of and how large it really is.
2. **Lines and openings.** Real things have seams, ribs, vents and gaps. `press` pushes a line into the surface, `seam` cuts a real gap, `punch` cuts an opening. Give every opening an inside, and every gap between panels something behind it.
3. **Parts.** Then put things on it, largest first: handles, lamps, dials, then screws and cables. There are ready ones: `bolt`, `grille`, `knob`, `lamp`, `gauge`, `wheel` and many more.
   Things cast or welded in one piece are fused: `fuse(block, pipe, round=0.008)` gives one body with a rounded inner edge, `carve(block, tool, round=0.001)` bores a hole with a soft rim.
   `remesh(part, size=0.004)` draws one new, closed skin round a tangle of pieces; the texture layout is made anew.
4. **Materials.** Plain colours until the form is right, then textures. A texture recipe works too: `m.stuff("shell", picture="paint.pat", size=0.5)`.

Two useful views: `--mode stripes` shows dents and kinks as broken stripes, and `--mode wire` shows the triangles. `--focus lamp` zooms to one part, `--only lamp` builds only that part.

For a last look, add `--rays 16`. The light is then ray traced: soft shadows, light that bounces, and metal that mirrors what stands beside it. It runs on the graphics card as ordinary compute work, so it needs no ray tracing hardware.

The full method: [patina/guide_shape.md](../patina/guide_shape.md). Every tool: [docs/shapes.md](../docs/shapes.md).

## Wear

One line makes it old:

```python
    m.wear(0.6, rust=0.3)      # put it just before "return m"
```

`0` is new, `0.4` used every day, `0.7` left outside, `1` a wreck. Paint chips on the edges of this very shape, dirt sits in its hollows, dust lies on top. Add wear last, when the form is finished.

![The starter lamp new, and with one line of wear](images/mesh-wear.png)

*The starter lamp from `patina shape --new`, before and after `m.wear(0.6, rust=0.3)`.*

You can also age one material only: `m.stuff("hull", colour="#8c2a1c", coat=1, worn=0.6, dirt=0.3, rust=0.2)`. To change how wear looks, `patina shape painted --new hull.pat` writes a recipe to edit; use it with `skin="hull.pat"`.

## Snow, and materials for larger machines

- `m.snow(deep=0.06, melt=0.3)` lets snow fall from above. It lies only where it could land, and where it melts, water runs down and leaves rust.
- There are ready materials for the parts of a machine: `armour`, `casting`, `machined`, `rubber`, `leather`, `wood`, `plaster` and more. Each wears in its own way. `patina shape painted` and [docs/shapes.md](../docs/shapes.md) say how to set them.
- `hit()` dents a plate or tears it open, as a shell would.

## Machines that move

A shape can have joints, hydraulic cylinders and hoses. Patina checks that everything stays within its limits and that nothing runs into anything else, and then makes a film.

```
patina motion check examples/shapes/moving_arm.py                  # limits of joints and cylinders, collisions on the way
patina motion film  examples/shapes/moving_arm.py -o out/arm.mp4   # the film (needs ffmpeg)
```

![A two-legged walker with a cannon, in front of a burning tank in a ruined town](images/showcase/walker-battle.webp)

*A picture from a film made with Patina: meshes, textures, movement and light. The whole scene comes with Patina, see [examples/scenes/battle](../examples/scenes/battle/README.md).*

The movement stays inside Patina for now: the exported glTF and USD files hold the model standing still, without bones.

How to build one: [patina/guide_motion.md](../patina/guide_motion.md). Two worked examples: [moving_arm.py](../examples/shapes/moving_arm.py), which is small, and the [walker](../examples/shapes/walker/README.md), which walks and fires. The scene of the picture, with its town, tanks, smoke and film: [examples/scenes/battle](../examples/scenes/battle/README.md).

## Export

```
patina export lamp.py -o lamp_out                                          # glTF, and an RTX Remix USD for Fallout 4
patina export lamp.py -o lamp_m --profile remix:metres --format glb        # glTF only
patina export lamp.py -o lamp_out --lods 3                                 # and three lighter ones for far away
```

- The glTF file (`.glb`) is in metres.
- `--lods 3` also writes `lamp_lod1.glb`, `lamp_lod2.glb`, `lamp_lod3.glb` with about a half, a quarter and an eighth of the triangles. The command says from which distance each one is good enough. They use the pictures in the `png` folder, so keep it beside them. Remix does not use them.
- The Remix USD is made for Fallout 4 unless you say otherwise (70 units per metre). For other games use `--profile remix:metres`.
- To replace a mesh in a game, give its captured hash: `--replaces mesh_<16 hex digits>`. Without it the export warns (W614) that the Remix mod matches no game mesh.

See [Exporting](Exporting.md).

## Remaking an old mesh

Load the old one to measure and compare against:

```python
old = m.original(read("old.glb"))     # .glb .gltf .obj .usd .npz; a file in centimetres: read("old.glb", scale=0.01)
```

It is not part of your model. `patina sheet thing.py --against original` shows both from the same places and how far apart they are. Keep the outline and proportions; the rest may be better than before.

A mesh from a file can also be a part of the model: `m.add("crate", read("crate.glb", mend=True))`. It keeps its own textures, and `mend` cleans it. `print(faults(part))` says what is wrong with a mesh, such as holes.

## The example

[examples/shapes/ray_gun.py](../examples/shapes/ray_gun.py): a smooth cast body, with everything else set on it, in ninety lines.

[examples/shapes/walker](../examples/shapes/walker/README.md): a whole machine, from the plan to the mesh, its materials, joints and walk.

```
patina sheet examples/shapes/ray_gun.py
```

Slow steps are kept on disk, so after the first build only what you changed is made again.

## Limits

No bones in the exported files, no hair or leaves. `patina gui` does not run shape files; use the commands.
