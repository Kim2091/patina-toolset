# The reference machine

A two-legged walker about 9 m high, with a cockpit one can climb into, a cannon and a launcher: 124 parts, about 480,000 triangles, every joint on a bearing and moved by a cylinder that fits. An own design.
It is here to be read and copied: one model that shows all four steps, from the bare form to the film.

```bash
WALKER=form patina sheet examples/shapes/walker/walker.py                  # 1. the form alone (the first time takes minutes, later ones seconds)
patina sheet examples/shapes/walker/walker.py                              # 2. with its materials
WALKER_SCHEME=winter patina sheet examples/shapes/walker/walker.py         #    other paint and wear: desert, winter, industrial, navy, dark, trans_flag
patina sheet examples/shapes/walker/walker_step.py                         # 3. posed in mid-step
patina motion film examples/shapes/walker/walk.py -o out/walk.mp4          # 4. it walks, stops and fires twice
```

| To learn | Look at |
|---|---|
| **Planning a machine** before modelling it: bones, joints, cylinders, load | [SCHEMATIC.md](SCHEMATIC.md) |
| **The mesh:** castings with fillets, plates on spacers, a room with a way in | `legs.py`, `body.py`, `details.py`, `cabin.py`; the blocks they share are in `lib.py`, the plates are Patina's own (`Planes`, `clad`, `folded`, `rib`) |
| **Materials:** one for each kind of part (armour, casting, machined steel, rubber, glass), and how wear differs between colour schemes | `stuffs()` in `walker.py`, `schemes.py` |
| **Rigging:** the range of every joint, cylinders that stretch, hoses that bend | `rig.py`, `joints.py` |
| **Animation:** feet that stay where they stand, a body that follows, recoil | `walk.py` |

The same machine in a film, in a ruined town: [examples/scenes/battle](../../scenes/battle/README.md).

The guides that go with it: `patina guide shape`, `patina guide mesh`, `patina guide motion`.
Textures at their full size need a lot of memory. `WALKER_PIXEL=0.004` (metres per pixel) gives a draft.
