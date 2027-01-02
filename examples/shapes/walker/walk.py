"""The walker walks, stops and fires twice.

    patina motion check walk.py     patina motion film walk.py -o walk.mp4     patina motion hoses walk.py   (then into WAYS of joints.py)
"""
import joints
from patina.model.view import Shot
from patina.shape.gait import recoil, Walk
from rig import *
from walker import *

J, link, REST = joints.JOINTS, joints.link, -1
HOSES = {f"hose_{k}_l": r for k, r in joints.HOSES.items()}
W = Walk(J, "foot_l", (1.5, -0.24, ANKLE), (0.88, -ANKLE), TOE, 4.54, [(0.9, 0), (1.5, 0), (1.5, 0)] + [(1.4, 20)] * 3 + [(1.5, 0), (0.9, 0)], toes="toe_l")
END = W.end + 2.6
SHOTS = [W.end + 0.8, W.end + 1.5]
kick, give = recoil(SHOTS, back=0.34), recoil(SHOTS, 1.2, home=3)


def pose(t):
    if t < 0:
        return joints.pose(STAND)
    late, j = W.swing(t - 0.1), W.jolt(t)
    return W.pose(t) | {"torso": 2.2 * W.swing(t) - give(t), "gun": kick(t), "shoulder_l": -4 - 3.4 * late, "elbow_l": 3.4 * late + 1.6 * j, "shoulder_r": 4 + 3.4 * late, "elbow_r": -2 - 3.4 * late + 1.6 * j}


def view(t):
    c = W.root(t)[:3, 3]
    return Shot(40, 5, 1.05, at=(c[0], c[1] - 0.4, 4.2), box=((-3.9, -2.9, 0), (3.9, 2.9, 9.0)))


def around(t):
    return W.root(t)[:3, 3] * (1, 1, 0) + (0, -0.6, 3.6), 7.4


def scene():
    """Lines on the ground, two metres apart."""
    return join([box(0.04, 40, 0.01).move(x, -5, -0.006) for x in range(-12, 13, 2)] + [box(26, 0.04, 0.01).move(0, y, -0.006) for y in range(-24, 15, 2)]).of("grey")
