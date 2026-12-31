"""An excavator's arm that moves: two rigid links and a hydraulic cylinder that is drawn anew from eye to eye.

    patina sheet examples/shapes/moving_arm.py                           # the pose at rest
    python examples/shapes/moving_arm.py check                           # limits of joints and cylinder, collisions on the way
    python examples/shapes/moving_arm.py film out/arm                    # some pictures; out/arm.mp4: the film
"""
from patina.shape import *
from patina.shape.motion import Rig, at, ease, limits, shift, turn

FOOT, BOOM = 0.50, 1.00                                                  # height of the first hinge, length of the boom
EYE_A, EYE_B = (0, 0.21, 0.28), (0, 0.24, 0)                             # of the cylinder: on the boom, on the lever of the stick
CLOSED, STROKE, END = 0.60, 0.42, 6.0                                    # its length run in, how far it runs out; seconds
RANGE = {"lift": (-10, 45), "bend": (10, 60), "cylinder": (0, 1)}


# ---- the motion: everything follows from the time
def joints(t):
    return {"lift": ease(t, (0, 0), (2, 35), (3, 35), (5.5, 0)), "bend": ease(t, (0, 20), (1.5, 15), (3.2, 58), (5, 20))}


def frames(t):
    j = joints(t)
    boom = shift(z=FOOT) @ turn(j["lift"])
    return {"base": shift(z=FOOT), "boom": boom, "stick": boom @ shift(z=BOOM) @ turn(j["bend"])}


def eyes(t):
    M = frames(t)
    return at(M["boom"], EYE_A), at(M["stick"], EYE_B)


# ---- the parts, each in the frame of its link: its hinge is the origin, the axis is x
def bar(a, b, x0, x1):
    return tube([(x0, *a), (x1, *a)], b, n=32)


def slab(points, x0, x1):
    return plate(outline(points, 0.02), x1 - x0, 0.004, back="round").turn(90, "x").turn(90).move(x=x0)


def base():
    ears = join([slab([(-0.14, -0.42), (0.14, -0.42), (0.09, 0.09), (-0.09, 0.09)], x, x + 0.05) for x in (-0.13, 0.08)])
    return carve(fuse(box(0.6, 0.6, 0.10, 0.01).move(z=-0.5), *[Part([n]) for n in ears.nets], round=0.01), bar((0, 0), 0.036, -0.3, 0.3), round=0.002)


def bracket(y, z, foot):
    """Two ears for an eye of the cylinder."""
    return [slab([(foot, z - 0.09), (y + 0.035, z - 0.035), (y + 0.035, z + 0.035), (foot, z + 0.09)], x, x + 0.018) for x in (-0.043, 0.025)]


def boom():
    b = fuse(slab([(-0.10, -0.09), (0.09, -0.09), (0.08, 1.08), (-0.08, 1.08)], -0.07, 0.07), *bracket(EYE_A[1], EYE_A[2], 0.05), round=0.006)
    return carve(b, box(0.092, 0.6, 0.6).move(z=0.87), bar((0, BOOM), 0.031, -0.2, 0.2), bar(EYE_A[1:], 0.0165, -0.2, 0.2), round=0.002) + pin(0.035, 0.30, (0, 0)) + pin(0.030, 0.18, (0, BOOM)) + pin(0.0155, 0.11, EYE_A[1:])


def stick():
    s = fuse(slab([(-0.07, -0.07), (0.08, -0.07), (0.05, 0.85), (-0.05, 0.85)], -0.04, 0.04), *bracket(EYE_B[1], EYE_B[2], 0.03), round=0.006)
    return carve(s, bar((0, 0), 0.034, -0.2, 0.2), bar(EYE_B[1:], 0.0165, -0.2, 0.2), round=0.002) + pin(0.0155, 0.11, EYE_B[1:])


def pin(r, long, where):
    return turned([(0, -long / 2), (r, -long / 2), (r, long / 2), (0, long / 2)], round=0.002).turn(90, "y").move(0, *where)


def cylinder(t):
    a, b = eyes(t)
    d = (b - a) / np.linalg.norm(b - a)
    eye = turned([(0.0165, -0.02), (0.034, -0.02), (0.034, 0.02), (0.0165, 0.02)], closed=True).turn(90, "y")
    return eye.move(*a) + eye.move(*b) + tube([a + d * 0.030, a + d * (CLOSED - 0.05)], 0.034) + tube([a + d * 0.3, b - d * 0.030], 0.018)


def build():
    detail(0.0006)
    m = Model()
    m.stuff("paint", colour="#c98a1c", rough=0.4)
    M = frames(0)
    for name, part in (("base", base), ("boom", boom), ("stick", stick)):
        m.add(name, part().put(M[name]), "paint")
    m.add("cylinder", cylinder(0), "steel")
    m.goes_into("boom", "stick", "cylinder")                             # pins in their bores stay whole
    m.see_through("boom")                                                # the play beside the stick in its fork
    return m


if __name__ == "__main__":
    import sys

    from patina.model.view import Shot
    from patina.shape.run import load

    def values(t):
        a, b = eyes(t)
        return {**joints(t), "cylinder": (np.linalg.norm(b - a) - CLOSED) / STROKE}

    rig = Rig(load(__file__), frames, lambda name, stuff: None if name == "cylinder" else name, cylinder)
    if sys.argv[1] == "check":
        for k, v in limits(values, RANGE, np.arange(0, END, 0.05)).items():
            print(f"{k}: {v[0]:.2f} .. {v[1]:.2f}, {v[2]} moments outside {RANGE[k]}" + (f", worst at {v[3]:.2f} s" if v[2] else ""))
        print(*rig.sweep(np.arange(0, END, 0.5)) or ["no link touches another"], sep="\n")
    else:
        film = sys.argv[2].endswith(".mp4")
        rig.film(sys.argv[2], np.arange(0, END, 1 / 30 if film else 1.0), lambda t: Shot(60, 8, 1.0, (0, -0.3, 1.0), box=((-0.8, -1.3, 0), (0.8, 0.7, 2.2))))
