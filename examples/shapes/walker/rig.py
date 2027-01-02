"""The bones of the walker: frames, joint angles, places of all cylinder eyes. Everything that moves is a function of angles; the poses at the end only name angles.

Frames (metres, z up, front -y): pelvis -> yoke (steering, axis z) -> carrier (hip roll, axis y) -> thigh (hip pitch, axis x) -> shin (knee, axis x) -> cross (ankle pitch, axis x) -> foot (ankle roll, axis y) -> toes.
All angles are those of the left leg (+x); the right one is built as a left one and mirrored inside the frame of the pelvis.
"""
from lib import *

ROLL_X, OUT = 0.72, 0.70                 # the roll axis from the middle, the middle of the leg from the roll axis
THIGH, SHIN, ANKLE = 1.85, 2.00, 1.05    # hip to knee, knee to ankle, ankle to ground
TOE = (-0.92, -0.80)                     # y, z of the toe hinge in the frame of the foot
SLEW = 1.00                              # the plane under the hull above the hip axis
SHOULDER = (2.86, -0.15, 1.58)           # in the frame of the torso
UPPER = 1.05                             # shoulder to elbow

RANGE = {"steer": (-15, 15), "out": (-16, 14), "hip": (-55, 10), "knee": (12, 74), "ankle": (-36, 24), "tilt": (-16, 16), "toe": (-30, 5), "shoulder": (-22, 28), "elbow": (-18, 32), "yaw": (-60, 60)}

# eye places: (frame, y, z ...), found by a search for the largest lever arm
HIP_A, HIP_B, HIP_X = (1.02, 0.12), (0.46, -1.24), 0.50        # arm on the outer end of the hip axle, thigh; outside of the leg
KNEE_A, KNEE_B = (0.60, 1.80), (0.46, -0.52)                   # both from the knee: thigh horn, lever of the shin
ANK_A, ANK_B, ANK_X = (0.46, 1.66), (0.70, -0.16), 0.36        # both from the ankle: shin, heel; one on each side
ROLL_A, ROLL_B = (-1.12, -0.62), (0.14, -0.62)                 # x, z from the roll axis: pelvis (beyond the middle), carrier
STEER_A, STEER_B, STEER_Z = (0.075, 1.04), (0.0, 0.70), 0.40    # x, y: tail of the pelvis; crank of the yoke, from the king pin
ROLL_Y = 0.20                                                  # the two roll cylinders cross, one before the other
SH_A, SH_B = (1.14, -0.42), (0.40, 0.18)                       # y, z from the shoulder: hull, crank of the upper arm
EL_A, EL_B = (0.44, 1.12), (0.44, 0.04)                        # y, z from the elbow: upper arm, weapon


class Leg:
    def __init__(s, steer=0, out=0, hip=0, knee=50, ankle=0, tilt=0, toe=0, sy=1):
        s.a = dict(steer=steer, out=out, hip=hip, knee=knee, ankle=ankle, tilt=tilt, toe=toe)
        for k, v in s.a.items():
            lo, hi = RANGE[k]
            if not lo - 1e-6 <= v <= hi + 1e-6:
                raise ValueError(f"{k} = {v:.1f} is outside {lo} .. {hi}")
        s.yoke = T_(ROLL_X) @ R_(steer, "z")                     # steer: + turns the toes inwards on the left
        s.carrier = s.yoke @ R_(-out, "y")
        s.hub = s.carrier @ T_(OUT)
        s.thigh = s.hub @ R_(hip)
        s.knee = s.thigh @ T_(z=-THIGH) @ R_(knee)
        s.cross = s.knee @ T_(z=-SHIN) @ R_(ankle)
        s.foot = s.cross @ R_(tilt, "y")
        s.toe = s.foot @ T_(0, *TOE) @ R_(toe)
        shin0 = s.knee @ T_(z=-SHIN)
        s.eyes = {"hip": (at(s.hub, (HIP_X, *HIP_A)), at(s.thigh, (HIP_X, *HIP_B))),
                  "knee": (at(s.thigh @ T_(z=-THIGH), (0, *KNEE_A)), at(s.knee, (0, *KNEE_B))),
                  "ankle_o": (at(shin0, (ANK_X, *ANK_A)), at(s.foot, (ANK_X, *ANK_B))),
                  "ankle_i": (at(shin0, (-ANK_X, *ANK_A)), at(s.foot, (-ANK_X, *ANK_B))),
                  "roll": (at(T_(ROLL_X), (ROLL_A[0], sy * ROLL_Y, ROLL_A[1])), at(s.carrier, (ROLL_B[0], sy * ROLL_Y, ROLL_B[1]))),
                  "steer": (np.array([*STEER_A, STEER_Z]), at(s.yoke, (*STEER_B, STEER_Z)))}

    def length(s, k):
        a, b = s.eyes[k]
        return float(np.linalg.norm(b - a))


def solve(M):
    """Angles that put the foot where M says (its place and turn in the frame of the pelvis, left leg)."""
    steer = math.degrees(math.atan2(M[1, 0], M[0, 0]))
    for _ in range(12):                                          # six angles for six freedoms: what is left of the turn goes to the king pin
        F = R_(-steer, "z") @ T_(-ROLL_X) @ M                    # seen from the yoke
        dx, y, dz = F[:3, 3]
        D = math.hypot(dx, dz); h = math.sqrt(D * D - OUT * OUT)
        out = math.degrees(math.atan2(dx, -dz) - math.atan2(OUT, h))
        A = R_(out, "y") @ F                                     # = turn about x by pitch, then about y by tilt
        left = math.degrees(math.atan2(-A[0, 1], math.hypot(A[1, 1], A[2, 1])))
        steer += left
        if abs(left) < 1e-4:
            break
    L = math.hypot(y, h)
    if L > THIGH + SHIN - 1e-3:
        raise ValueError(f"the leg is too short: {L:.2f}")
    kn = math.pi - math.acos((THIGH ** 2 + SHIN ** 2 - L * L) / 2 / THIGH / SHIN)
    hip = math.degrees(math.atan2(y, h) - math.acos((THIGH ** 2 + L * L - SHIN ** 2) / 2 / THIGH / L))
    pitch, tilt = math.degrees(math.atan2(A[2, 1], A[1, 1])), math.degrees(math.atan2(A[0, 2], A[0, 0]))
    return dict(steer=steer, out=out, hip=hip, knee=math.degrees(kn), ankle=pitch - hip - math.degrees(kn), tilt=tilt)


# what each cylinder needs over its whole range
CYL = {}                                 # name: (inside radius, closed length, stroke)


def _spans():
    def far(k, sweep):
        L = [Leg(**a).length(k) for a in sweep]
        return min(L), max(L)
    g = lambda k, n=15: np.linspace(*RANGE[k], n)
    spec = {"hip": (0.100, [dict(hip=v) for v in g("hip")]), "knee": (0.125, [dict(knee=v) for v in g("knee")]),
            "ankle_o": (0.090, [dict(ankle=v, tilt=t) for v in g("ankle") for t in g("tilt", 5)]), "roll": (0.095, [dict(out=v, steer=w, sy=k) for v in g("out") for w in g("steer", 5) for k in (-1, 1)]), "steer": (0.050, [dict(steer=v) for v in g("steer")])}
    for k, (r, sw) in spec.items():
        lo, hi = far(k, sw)
        CYL[k] = (r, lo - 0.02, hi - lo + 0.04)
    CYL["ankle_i"] = CYL["ankle_o"]


_spans()


SIDE = {"l": np.eye(4), "r": np.diag([-1.0, 1, 1, 1])}


class Pose:
    def __init__(s, name, pelvis, lean, left, right, yaw=0.0, nod=0.0, arm_l=(0, 0), arm_r=(0, 0)):
        """pelvis: its place; lean: degrees round y (+ = the left side goes down). left, right: dict(ankle=(x, y, z) in the world, pitch=, toe=)."""
        s.name = name
        s.yaw = yaw
        s.pelvis = T_(*pelvis) @ R_(lean, "y")
        inv = np.linalg.inv(s.pelvis)
        s.leg = {}
        for side, k, g in (("l", 1, left), ("r", -1, right)):
            F = inv @ T_(*g["ankle"]) @ R_(g.get("head", 0), "z") @ R_(g.get("pitch", 0))
            s.leg[side] = Leg(**solve(SIDE[side] @ F @ SIDE[side]), toe=g.get("toe", 0), sy=-k)
        s.torso = s.pelvis @ T_(z=SLEW) @ R_(yaw, "z")
        s.arm = {"l": arm_l, "r": arm_r}


def arm_frames(angles):
    """Shoulder, elbow of a left arm in the frame of the torso."""
    a, b = angles
    sh = T_(*SHOULDER) @ R_(a)
    el = sh @ T_(0.0, 0.0, -UPPER) @ R_(b - a)                   # b: the weapon against the horizon of the hull
    return sh, el


STAND = Pose("standing", (0, 0.14, 4.50), 0.0, dict(ankle=(1.86, -0.24, ANKLE)), dict(ankle=(-1.86, 0.10, ANKLE)), yaw=0, arm_l=(-4, -4), arm_r=(4, 2))
STEP = Pose("step", (0.66, 0.0, 4.46), 1.0, dict(ankle=(1.22, -0.16, ANKLE)), dict(ankle=(-1.08, -1.05, ANKLE + 0.45), pitch=-8, toe=0), yaw=-7, arm_l=(10, 0), arm_r=(-12, 4))
