# patina guide motion: a shape that moves

For machines with joints: walkers, cranes, guns that recoil, doors. A shape has no bones; it is made of **rigid links, each turned by one matrix**, of **hoses that bend along a line**, and, only for a grey film, of things that are **drawn anew for every moment** (chains, bellows). The result is a film, grey or with the finished
stuffs, and a check that says where the shape cannot move. Worked example, copy it: `examples/shapes/moving_arm.py`.

```bash
python examples/shapes/moving_arm.py check             # joints and cylinders within their limits, collisions on the way
python examples/shapes/moving_arm.py film out/arm      # single pictures: look at them first
python examples/shapes/moving_arm.py film out/arm.mp4  # the film (needs ffmpeg)
```

## The order that works

1. **The mesh first.** `patina check` without loose pieces, slits or parts pushed into each other, in the pose at rest and in one bent pose. What is wrong at rest is wrong in every frame, and a link that is not closed cannot be cut or joined.
2. **Real joints.** A pin in a bore with 2 to 5 mm of play, a fork round an eye, both ends of the pin held. Draw every link in **its own frame: the hinge is the origin**, the axis runs along x. A joint that is only drawn, and not built, shows at the first turn.
3. **The rig is a function of the time:** `joints(t)` gives angles, `frames(t)` a matrix for each link, from the ground up: `boom = shift(z=0.5) @ turn(lift)`, `stick = boom @ shift(z=1) @ turn(bend)`. No state from frame to frame: every moment can be looked at alone.
4. **Cylinders are two rigid parts,** barrel and rod, each in the frame of its own eye with z along the rod. Draw the rod at its full length: it must sit in the gland when it is run out, and must not reach the bottom of the barrel when it is run in (`stroke < closed length - both eyes - gland`); a cylinder that breaks this is one that nobody could build.
5. **Limits before pictures.** Each joint gets a range, and so does each cylinder (its length run in, its stroke). `limits(values, RANGE, times)` finds the worst moment in a second. A cylinder and a joint need different names, or their numbers get mixed.
6. **Then collisions:** `rig.sweep(times)`, every 0.5 to 1 s. Hits at a pin that are there all the time are the joint itself. What comes and goes is real: change the motion first (a smaller turn, a lower lift), and the mesh when the motion would lose too much.
7. **Single pictures**, one for each camera, and look at them. Then the film, and then one picture per second of the film once more.

## The pieces (`from patina.shape.motion import Rig, at, ease, limits, shift, turn`)

```python
rig = Rig(load("arm.py"), frames, lambda name, stuff: None if name == "cylinder" else name, cylinder)
```
- The second function says which link a part belongs to; `None`: `cylinder(t)` draws it anew, in the world. One part can be divided by its stuff: the barrel of a gun recoils, its cradle stays. Take what lies inside along too (the dark bore of the barrel).
- The links are the finished mesh, so they look in the film as in `patina sheet`. A mirrored right side needs no rule of its own: put the mirror into its matrix, at rest and later alike.
- **A hose is a bent link:** `frames(t)` gives `(matrix, line)` for it instead of a matrix: the places of its middle line at that time, in the frame of the matrix. Every corner keeps its place beside the line, so the hose keeps its thickness, its fittings and its picture. The line may have any number of places.
- **The finished film:** `film(..., skins=400)`: each stuff as in `patina sheet`, 400 pixels per metre. The pictures are made once, for the pose at `rest`, and then ride along: dirt and rain runs belong to the machine as it stands. Nothing may be drawn anew then: no `moving`, no `scene`; the ground lines or a person become a part of the shape, with a link that stands still.
- `ease(t, (0, 0), (2, 35), (3, 35), (5, 0))`: through times and values, at rest at each of them.
- `film(out, times, view, scene=, around=)`: `view(t)` gives a `Shot`; keep its `box=` the same, or the picture breathes. `scene`: lines on the ground every 2 m and a person of 1.80 m, without them nobody sees speed or size. For a thing that walks away, `around=lambda t: (middle, radius)`.

## Walking

- **The feet decide, the body follows.** Fix footsteps (place, lift-off, contact), let the foot stand still in the world while it carries, and find hip, knee and ankle backwards from it (law of cosines for two bones). Feet never slide that way.
- Roll over the heel at contact and over the toes at lift-off: the ankle turns about that edge, not about itself.
- The pelvis runs at an even pace, sways towards the foot that carries and sinks a little after each contact (`-0.05 * exp(-3.4 d) * sin(8 d)`). Smooth its path with a wide bell curve.
- Weight shows in what comes late: the arms follow the hips by a tenth of a second, the torso turns against the legs, a shot pushes the barrel back in 0.05 s, lets it return slowly and rocks the whole machine.
- **Plan room for the stride while modelling:** the thigh must be able to come up without meeting the hull, and without a turning joint in the hip a machine can only walk straight on.

## What goes wrong

| What one sees | Why | What to do |
|---|---|---|
| pink or dark bits stay behind | a stuff inside of a moving part belongs to another link | give it to the same link |
| gears run through each other | both turn as one body with their link | draw the small one anew: its phase follows from the angle |
| a wall of grey where the skin was | the part is drawn anew by `moving` | make it a rigid part or a bent link |
| hoses cross | their middle points differ only along their own direction | set them apart across it, and measure the distance of the lines in several poses |
| two poses, two results of the check | a body closed in one pose only | tell us: a closed body has to stay closed however it is turned |
| flickering shadows | the shadows follow the size of the model | `around=` |
| the film takes long | each moment is drawn from nothing | about a second for 350,000 triangles; try `frames=6` and every fifth moment first |

Not there yet: bones or animation in the export.
