# patina guide motion: a shape that moves

For machines with joints: walkers, cranes, guns that recoil, doors. A shape has no bones; it is made of **rigid links, each turned by one matrix**, of **hoses that bend along a line**, and, only for a grey film, of things that are **drawn anew for every moment** (chains, bellows). The result is a film, grey or with the finished
stuffs, and a check that says where the shape cannot move. Worked example, copy it: `examples/shapes/moving_arm.py`.
Two legs that walk, stop and fire: `examples/shapes/walker/` (`rig.py` for the joints, `walk.py` for the movement). A whole film with ground, tanks, smoke and damage: `examples/scenes/battle/` (README.md says which file does what).

```bash
patina motion check  examples/shapes/moving_arm.py                   # joints, cylinders, hoses within their limits, collisions on the way
patina motion hoses  FILE.py                                         # lays the hoses named in HOSES, prints them for the file
patina motion stills examples/shapes/moving_arm.py -o out/arm        # single pictures: look at them first
patina motion film   examples/shapes/moving_arm.py -o out/arm.mp4    # the film (needs ffmpeg); stopped, it goes on where it was
```

For the command the file has, beside `build()`: **`J`** (its `Joints`), **`pose(t)`**, **`END`** (seconds), and if it likes `view(t)` (a `Shot`), `scene()` (the ground, grey films only), `HOSES`, `around(t)`, `link(part, stuff)`, `REST` (the moment in which `build()` draws it).

## The order that works

1. **The mesh first.** `patina check` without loose pieces, slits or parts pushed into each other, in the pose at rest and in one bent pose. What is wrong at rest is wrong in every frame, and a link that is not closed cannot be cut or joined.
2. **Real joints.** A pin in a bore with 2 to 5 mm of play, a fork round an eye, both ends of the pin held. Draw every link in **its own frame: the hinge is the origin**, the axis runs along x. A joint that is only drawn, and not built, shows at the first turn.
3. **Write the joints down as a list** (`Joints`, below), with the range of each, before the mesh: does every leg have the freedoms that the motion needs? A foot that is to stand anywhere, turned any way, needs six; without a turning joint in the hip a machine only walks straight on.
4. **The motion is a function of the time:** `pose(t)` gives the angle of each joint. No state from frame to frame: every moment can be looked at alone.
5. **Cylinders are two rigid parts,** barrel and rod: `J.cylinder()` finds their length and stroke and says when one cannot be built or cannot hold its joint, `ram()` draws them. **Limits before pictures:** `J.check(pose, times)` names what leaves its range, and when, in a second.
6. **Then collisions:** `rig.sweep(times)`, every 0.5 to 1 s. It leaves out what already touches at rest (pins in their bores), a rod in its own barrel, and what only lies on something; `all=True` shows that too. What it names is real: change the motion first (a smaller turn, a lower lift), and the mesh when the motion would lose too much.
7. **Single pictures**, one for each camera, and look at them. Then the film, and then one picture per second of the film once more.

## The joints (`from patina.shape.joints import Joints, ram`)

```python
J = Joints()
J.joint("pelvis")
J.joint("thigh_l", "pelvis", at=(0.7, 0, 0), range=(-55, 10))                 # on what, where its hinge is, how far it turns (axis "x")
J.joint("shin_l", "thigh_l", at=(0, 0, -1.8), range=(12, 74), parts=("knee_guard_l",))
c = J.cylinder("lift_l", ("thigh_l", (0, 0.6, 0)), ("shin_l", (0, 0.46, -0.5)), room=0.5)   # its eyes; c.closed, c.stroke, c.lever
J.hose("feed_l", ("pelvis", (0.2, 0.3, 0.2), (0, 1, 0)), ("thigh_l", (-0.2, 0.3, -0.4), (0, 1, 0)))       # its two fittings, and the way it leaves each
J.joint("pinion", "pelvis", at=(0.5, 0.8, 0), axis="z", follows=("torso", -5)) # a gear: five turns against one of "torso" (a joint above)
J.mirror()                                                                    # all that ends with _l once more as .._r

barrel, rod = ram(0.1, c.closed, c.stroke)                                    # m.add("lift_barrel_l", barrel.put(J.frames(rest)["lift_barrel_l"])) ..
rig = Rig(load("walker.py"), pose, joints=J)                                  # pose(t) -> {"thigh_l": -20, "root": matrix of the whole machine}
```
- **Parts find their links by name:** `thigh_plate_l` moves with `thigh_l`, `snow_thigh_l` too. Other names: `parts=`.
- **`J.reach("foot_l", goal, {"root": body})`** gives the pose in which the foot stands at `goal` (a 4x4 matrix, or only three numbers), under a millisecond for a leg. It keeps every range, and says which joint is at its end when the place is out of reach.
- `c.lever` is the shortest distance between the cylinder and the axis: twice as much, twice as strong. Move the eyes and look at it again.
- **A hose keeps its length** and bows out when its ends come together. Draw it at rest: `M, line = J.frames(rest)["feed_l"]`, `m.add("feed_l", tube(line, 0.02).put(M))`. Draw it along all places of that line, also where it is straight: with fewer rings it turns into a polygon when it bends. Let it leave its fittings away from the machine, and `rig.sweep` says where it rubs.
  `sleeve=0.1` keeps that much straight at both ends, inside of the metal fitting. An end may sit on a cylinder: `("lift_barrel_l", place, direction)`.
- **Do not lay hoses by hand: `HOSES = {"feed_l": 0.02}` in the file (outside radius) and `patina motion hoses FILE.py`** tries directions and lengths until each hose stays clear of all parts and of the other hoses in all these moments, and does not bend tighter than 6 of its radii. It gives `{name: (direction, direction, length, air, bend)}`:
  write those into the file, so that the search is not run again, **and run `patina motion check` afterwards**. When only left hoses are named, it looks at what the right side does as well (`J.mirrored(pose)`). Air below the gap or a bend below 5 says that the fittings sit in the wrong place: their metal ends are half as thick again as the hose, so put them at least 4 of its radii apart.
- Links whose matrix you make yourself: give `Rig` your own `frames(t)` as below, `{**J.frames(pose(t)), "chain": matrix}`, with `link=J.link` for the rest.

## The pieces (`from patina.shape.motion import Rig, at, ease, limits, shift, turn`)

```python
rig = Rig(load("arm.py"), frames, lambda name, stuff: None if name == "cylinder" else name, cylinder)
```
- The second function says which link a part belongs to; `None`: `cylinder(t)` draws it anew, in the world. One part can be divided by its stuff: the barrel of a gun recoils, its cradle stays. Take what lies inside along too (the dark bore of the barrel).
- The links are the finished mesh, so they look in the film as in `patina sheet`. A mirrored right side needs no rule of its own: put the mirror into its matrix, at rest and later alike.
- **A hose is a bent link:** `frames(t)` gives `(matrix, line)` for it instead of a matrix: the places of its middle line at that time, in the frame of the matrix. Every corner keeps its place beside the line, so the hose keeps its thickness, its fittings and its picture. The line may have any number of places.
- **The finished film:** `film(..., skins=400)`: each stuff as in `patina sheet`, 400 pixels per metre. When you draw the moments yourself: `Rig(..., skins=True)`, and look at one of them close up before the film is made: rust, dirt and chipped edges must be there. The pictures are made once, for the pose at `rest`, and then ride along: dirt and rain runs belong to the machine as it stands. Nothing may be drawn anew then: no `moving`, no `scene`; the ground lines or a person become a part of the shape, with a link that stands still. What stands still costs nothing after the first picture, however large it is: give the surroundings a link of their own (`"field": np.eye(4)`).
- **What leaves the machine** (a rocket, an empty case, a plate that comes off) is a part with a link of its own. Until its moment its matrix is that of the link it sits in, `frames["pod"] @ place_in_it`; from then on it is a function of the seconds since. What is not seen yet waits below the ground. Run `rig.sweep` over the first 0.3 s: fins open in the tube, cases hit the hull.
- **Damage** is two parts, the whole plate and the torn one (`hit()`, `patina guide shape`), each with a link of its own: one of them waits below the ground, and they change places in the picture of the flash, which hides it. At rest the second one stands free in the air, not inside the first, or each bakes its shadow into the other. Scraps are parts that leave the machine.
- `ease(t, (0, 0), (2, 35), (3, 35), (5, 0))`: through times and values, at rest at each of them.
- **By rays:** `--rays 16`, or `film(..., rays=16)`: shade, bounced light and what metal mirrors come from the machine itself. `frames=` then says nothing. 16 rounds are finished, 4 enough to judge a movement. Only what moved is sorted again from picture to picture. For an air of your own (dust, smoke, another sky) see `Air` in `patina/model/trace.py`.
- `film(out, times, view, scene=, around=)`: `view(t)` gives a `Shot`; keep its `box=` the same, or the picture breathes. `scene`: lines on the ground every 2 m and a person of 1.80 m, without them nobody sees speed or size. For a thing that walks away, `around=lambda t: (middle, radius)`.

## Walking (`from patina.shape.gait import Walk, recoil`)

```python
W = Walk(J, "foot_l", stands=(1.5, -0.24, 1.05), heel=(0.88, -1.05), toe=(-0.92, -0.80), body=4.54, toes="toe_l",
         path=[(0.9, 0), (1.5, 0), (1.5, 0), (1.4, 20), (1.4, 20), (0.9, 0)])            # each step: metres, degrees to its left
kick = recoil([W.end + 1, W.end + 2], back=0.34)

def pose(t):
    return {**W.pose(t), "torso": 2.2 * W.swing(t), "arm_l": -3.4 * W.swing(t - 0.1), "barrel": kick(t)}
```
`J.check(pose, times)` and `rig.sweep(times)` say whether the machine can do it. Times follow from the length of the legs (a step of a 4 m leg takes 1.3 s, of a 1 m leg 0.7 s); `slow=` changes them. What it does, and what to keep to in a motion of your own:

- **The feet decide, the body follows.** Fix footsteps (place, lift-off, contact), let the foot stand still in the world while it carries, and find hip, knee and ankle backwards from it (`J.reach`). Feet never slide that way.
- **No pause between two actions.** A machine that stops, stands and then fires looks switched off: the next action begins while the last one ends. Hull and gun start to turn about two seconds before the last foot is down, go 3 degrees too far, come back onto the target, and the shot follows about half a second after the feet are still.
- **A blow or a push** goes into the body, and the legs follow: put your own function in the place of `W.root`, `W.root = lambda t: shift(0, 0.36 * k(t), -0.2 * s(t)) @ old(t) @ turn(-4.5 * k(t))`, and the feet stay where they stand. `k = recoil([when], 1, rise=0.09, home=2.3)` is the blow, `s`, 0.05 s later and slower, the knees that give way, and a damped sine is how it finds its balance. The side that was struck goes back furthest: turn hull and arm too. Then it takes aim again before it answers.
- Roll over the heel at contact and over the toes at lift-off: the ankle turns about that edge, not about itself.
- The pelvis runs at an even pace, sways towards the foot that carries and sinks a little after each contact (`-0.05 * exp(-3.4 d) * sin(8 d)`). Smooth its path with a wide bell curve.
- Weight shows in what comes late: the arms follow the hips by a tenth of a second, the torso turns against the legs, a shot pushes the barrel back in 0.05 s, lets it return slowly and rocks the whole machine.
- **Plan room for the stride while modelling:** the thigh must be able to come up without meeting the hull, and without a turning joint in the hip a machine can only walk straight on.

## What goes wrong

| What one sees | Why | What to do |
|---|---|---|
| pink or dark bits stay behind | a stuff inside of a moving part belongs to another link | give it to the same link |
| gears run through each other | both turn as one body with their link | the small one is a joint that `follows` the other, drawn with a tooth in a gap |
| a wall of grey where the skin was | the part is drawn anew by `moving` | make it a rigid part or a bent link |
| hoses cross | their middle points differ only along their own direction | set them apart across it, and measure the distance of the lines in several poses |
| two poses, two results of the check | a body closed in one pose only | tell us: a closed body has to stay closed however it is turned |
| flickering shadows | the shadows follow the size of the model | `around=` |
| the film takes long | the pose, not the drawing: working out the matrices, and the hoses | half a second for 400,000 triangles; look at every fifth moment first. Fewer `frames=` save next to nothing and make the shade blotchy |

Not there yet: bones or animation in the export.
