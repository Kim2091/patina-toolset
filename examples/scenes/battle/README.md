# The battle

A whole scene and its film, made with nothing but Patina: the [walker](../../shapes/walker/README.md) comes through a ruined town, takes aim, fires, is hit in the shoulder, staggers, locks on again and sends its rockets. A second tank crosses behind it, shells go off, a wreck burns, sand blows across.
It is here to show how far one can go and how the parts fit together. Every shape, texture, movement and cloud of smoke is drawn by the code in this folder; there are no photos, scans or foreign models in it.

[Watch the film](https://github.com/Kim2091/patina-toolset/releases/download/v1.2.0/walker-battle.mp4) (16 seconds, 35 MB)

![The walker in front of the burning tank](../../../wiki/images/showcase/walker-battle.webp)

```bash
uv run python examples/scenes/battle/film.py out/battle --draft --still 300      # one small, grainy picture: start with this
uv run python examples/scenes/battle/film.py out/battle --still 300              # the picture above, 1920x1080
uv run python examples/scenes/battle/film.py out/battle                          # the film: 411 pictures, then it prints the ffmpeg line for the video
```

**What it needs:** about 2.25 million triangles and 13 GB of memory. Tested on a graphics card with 16 GB; smaller ones are untested.
**How long it takes** on an RTX 5080: 4 to 6 minutes to build the scene, 5 to 11 minutes for the textures (the first time only), then about 2 seconds for each picture, 13 minutes for the film. Stopped, it goes on where it was.
The small picture also works without a graphics card, in about 15 minutes; for that, get meshoptimizer first (`bash scripts/fetch_toolchain.sh meshoptimizer`), which saves half a million triangles.
`--keep out/battle.scene` keeps the built scene (700 MB), so that the next start skips the building. Delete that file when you change a shape.

| To learn | Look at |
|---|---|
| **Putting a scene together:** several objects, each with wear of its own (`m.thing`), leaving out what the camera never sees | `stage.py` |
| **Ground** from a height function, craters, ruts, thousands of stones in one mesh | `field_ground.py`, `field.py` |
| **Ruins:** walls that break along their bricks, torn slabs with their bars | `field_ruins.py`, `far.py` for the town in the distance |
| **A vehicle in two states**, in service and burnt out, from the same parts | `tank.py`, [TANK.md](TANK.md) for its plan, `tank_wreck.py`, `tank_mats.py` for soot and rust where the fire was |
| **Directing:** walk, aim, recoil, the hit, the stagger, prints that stay in the earth | `march.py`, `convoy.py` for what goes on behind |
| **Damage:** a plate torn open by a shell, and its splinters | `wound.py` |
| **Fire, smoke and dust** as a flow in a box of cells | `gas.py`, `gas.wgsl`; who feeds it is in `film.py` |
| **Light:** sun, sky, haze, blown sand, and from light to a finished picture | `light.py`, `air.py`, `air.wgsl`, `sand.py` |

The tools it is built on: `patina guide shape`, `patina guide mesh`, `patina guide motion`. To begin with something smaller, take [moving_arm.py](../../shapes/moving_arm.py) or the walker alone.
