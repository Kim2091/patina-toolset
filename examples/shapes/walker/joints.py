"""The whole walker as a list of joints, cylinders and hoses (patina.shape.joints). A pose is {joint: degrees}; POSE gives it from a Pose of rig.py."""
import math
from dataclasses import replace

import numpy as np

import cabin
from lib import cylinder_pair
from rig import *
from rig import CYL, RANGE as R
from patina.shape.joints import Joints

X_, Y_, Z_ = (1, 0, 0), (0, 1, 0), (0, 0, 1)
from details import PINIONS
HOSES = {}                                                       # name without side: radius


WAYS = {                                                         # how each leaves its two fittings, and its length: found by patina.shape.route for a whole step
    "ankle_o0": ((0.057, 0.99, 0.126), (-0.15, -0.944, 0.294), 1.15),   # air 15 mm, bend 5.9 radii
    "ankle_i0": ((-0.051, 0.991, 0.122), (0.161, -0.947, 0.278), 1.153),   # air 15 mm, bend 5.9 radii
    "ankle_i1": ((0.056, 0.884, 0.463), (0.144, -0.807, -0.572), 0.864),   # air 15 mm, bend 5.8 radii
    "ankle_o1": ((-0.036, 0.914, 0.404), (-0.23, -0.786, -0.575), 0.85),   # air 15 mm, bend 5.8 radii
    "over_hip1": ((0.662, 0.747, 0.067), (-0.238, 0.524, 0.818), 2.379),   # air 15 mm, bend 8.7 radii
    "over_knee0": ((-0.232, 0.89, -0.392), (0.438, 0.759, 0.482), 2.289),   # air 15 mm, bend 5.9 radii
    "over_knee1": ((-0.327, 0.775, -0.541), (0.381, 0.892, 0.242), 2.755),   # air 15 mm, bend 4.4 radii
    "over_hip0": ((0.822, 0.544, 0.167), (-0.179, 0.717, 0.674), 2.398),   # air 15 mm, bend 9.4 radii
    "hip0": ((0.006, 1.0, 0.014), (-0.052, -0.98, 0.191), 1.705),   # air 15 mm, bend 5.9 radii
    "arm1": ((0.984, -0.102, -0.144), (-0.509, -0.213, 0.834), 1.818),   # air 15 mm, bend 4.9 radii
    "arm0": ((0.916, -0.177, -0.36), (-0.057, 0.776, 0.628), 2.333),   # air 8 mm, bend 4.1 radii
    "hip1": ((-0.029, 0.915, -0.403), (-0.16, -0.969, 0.188), 1.01),   # air 15 mm, bend 5.8 radii
    "knee1": ((-0.042, 0.997, 0.061), (-0.194, -0.871, -0.452), 0.951),   # air 15 mm, bend 5.9 radii
    "knee0": ((-0.085, 0.994, -0.067), (-0.255, -0.86, 0.442), 0.942),   # air 15 mm, bend 5.9 radii
}


def sleeve(r):
    return 0.04 + 2.4 * r


def ports(J, name, bore, turn=0):
    """Both ports of a cylinder, in the frame of its barrel: (places, direction)."""
    c = J.cylinders[name]
    _, _, e, side = cylinder_pair((0, 0, 0), (0, 0, c.closed + c.stroke / 2), (1, 0, 0), (1, 0, 0), bore, c.closed, c.stroke, turn=turn)
    return e, side


def walker():
    J = Joints(); j, c = J.joint, J.cylinder
    j("pelvis", parts=("block_pelvis",))
    j("torso", "pelvis", (0, 0, SLEW), "z", R["yaw"], parts=("hull", "cockpit", "arm_seat", "block_arm", "arm_seat_l", "arm_seat_r", "block_arm_l", "block_arm_r"))
    j("yoke_l", "pelvis", (ROLL_X, 0, 0), "z", R["steer"], parts=("hip_yoke_l",))
    j("carrier_l", "yoke_l", axis="-y", range=R["out"], parts=("hip_carrier_l",))
    j("hub_l", "carrier_l", (OUT, 0, 0), parts=("hip_arm_l",))
    j("thigh_l", "hub_l", range=R["hip"], parts=("block_thigh_l",))
    j("knee_l", "thigh_l", (0, 0, -THIGH), range=R["knee"], parts=("shin_l", "knee_guard_l", "block_shin_l"))
    j("shin_end_l", "knee_l", (0, 0, -SHIN))
    j("cross_l", "shin_end_l", range=R["ankle"], parts=("ankle_l",))
    j("foot_l", "cross_l", axis="y", range=R["tilt"])
    j("toe_l", "foot_l", (0, *TOE), range=R["toe"], parts=("foot_toes_l",))
    j("shoulder_l", "torso", SHOULDER, range=R["shoulder"], parts=("arm_upper_l", "arm_armour_l"))
    j("elbow_l", "shoulder_l", (0, 0, -UPPER), range=(-25, 25), parts=("launcher_pod_l",))
    c("cyl_hip_l", ("hub_l", (HIP_X, *HIP_A)), ("thigh_l", (HIP_X, *HIP_B)), .4)
    c("cyl_knee_l", ("thigh_l", (0, KNEE_A[0], KNEE_A[1] - THIGH)), ("knee_l", (0, *KNEE_B)), .5)
    for n, s in (("o", 1), ("i", -1)):
        c(f"cyl_ankle_{n}_l", ("shin_end_l", (s * ANK_X, *ANK_A)), ("foot_l", (s * ANK_X, *ANK_B)), .35)
    c("cyl_steer_l", ("pelvis", (*STEER_A, STEER_Z)), ("yoke_l", (*STEER_B, STEER_Z)), .2, pin=Z_)
    c("cyl_roll_l", ("pelvis", (ROLL_X + ROLL_A[0], -ROLL_Y, ROLL_A[1])), ("carrier_l", (ROLL_B[0], -ROLL_Y, ROLL_B[1])), .4, pin=Y_)
    c("cyl_lift_l", ("torso", np.add(SHOULDER, (-0.45, *SH_A))), ("shoulder_l", (-0.45, *SH_B)), .3)
    c("cyl_bend_l", ("shoulder_l", (0, EL_A[0], EL_A[1] - UPPER)), ("elbow_l", (0, *EL_B)), .3)
    hoses(J)
    J.mirror()
    k = J.cylinders["cyl_roll_r"]                                # the two cross, one before the other
    J.cylinders["cyl_roll_r"] = replace(k, a=(k.a[0], (k.a[1][0], ROLL_Y, k.a[1][2])), b=(k.b[0], (k.b[1][0], ROLL_Y, k.b[1][2])))
    j("gun", "elbow_r", axis="y", range=(0, 0.4), slide=True)
    H = cabin.hatch_hinge()                                      # the lid: shut at 0, open at 105; its axis leans with the plate, which is the x of the torso
    j("hatch", "torso", H[:3, 3], "-x", range=(0, 110), parts=("hatch_lid",))
    for n, x in PINIONS.items():                               # 12 teeth on a ring of 60
        j(f"hull_pinion_{n}", "torso", (x, 0.86, 0), "z", follows=("torso", 5))
    return J


def hoses(J):
    def h(name, r, a, b, length=None):
        HOSES[name] = r
        if name in WAYS:
            da, db, length = WAYS[name]; a, b = (*a[:2], da), (*b[:2], db)
        J.hose(f"hose_{name}_l", a, b, length, sleeve(r))
    for i in (0, 1):
        h(f"over_hip{i}", 0.026, ("pelvis", (0.485 - 0.085 * i, 0.80, 0.60 + 0.07 * i), (0.5, 1, 0.1)), ("thigh_l", (-0.27 + 0.10 * i, 0.41, -0.665), (0, 0.6, 1)))
        h(f"over_knee{i}", 0.024, ("thigh_l", (-0.27 + 0.10 * i, 0.41, -0.815), (0, 0.5, -1)), ("knee_l", (-0.215 + 0.10 * i, 0.30, -1.16), (0, 0.7, 1)))
        h(f"arm{i}", 0.024, ("torso", (2.10, 0.62 + 0.095 * i, SHOULDER[2] - 0.60), (1, 0.3, -0.3)), ("elbow_l", (-0.21 + 0.095 * i, 0.32, -0.22), (0, 0.15, 1)))
    for key, s in (("knee", -1), ("hip", 1)):
        e, side = ports(J, f"cyl_{key}_l", CYL[key][0])
        for i, q in enumerate(e):
            h(f"{key}{i}", 0.019, ("thigh_l", (s * (0.27 - 0.08 * i), 0.462, -0.74), (0, 1, 0)), (f"cyl_{key}_barrel_l", q, side))
    for key, s in (("ankle_o", 1), ("ankle_i", -1)):
        e, side = ports(J, f"cyl_{key}_l", CYL[key][0])
        for i, q in enumerate(e):
            h(f"{key}{i}", 0.017, ("knee_l", (s * (0.10 + 0.075 * i), 0.325, -1.26), (0, 1, 0)), (f"cyl_{key}_barrel_l", q, side))


JOINTS = walker()
NAMES = dict(steer="yoke", out="carrier", hip="thigh", knee="knee", ankle="cross", tilt="foot", toe="toe")


def pose(P):
    """A Pose of rig.py as joint values."""
    q = {"root": P.pelvis, "torso": P.yaw, "gun": getattr(P, "back", 0.0)}
    for s in "lr":
        q |= {f"{b}_{s}": P.leg[s].a[a] for a, b in NAMES.items()} | {f"shoulder_{s}": P.arm[s][0], f"elbow_{s}": P.arm[s][1] - P.arm[s][0]}
    return q


def link(name, stuff=""):
    if name == "cannon_gun":
        return "gun" if stuff in ("gunsteel", "dark") else "elbow_r"                        # it recoils in its cradle
    return "elbow_l" if name == "launcher_pod" else "torso" if name.startswith(("arm_seat", "block_arm")) else JOINTS.link(name)
