"""The walker comes over the battlefield, takes aim while it stops, fires twice and sends four rockets: its walk, and the ground that gives way below each foot. Import this before `field`."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "shapes/walker")]                   # the walker is an example of its own
import numpy as np
import field_ground as G
import joints
from patina.shape.gait import recoil, Walk
from patina.shape.motion import ease, shift, turn
from details import BORE_Z, TUBES
from rig import ANKLE, arm_frames, STAND
from walker import TOE

J, link, REST = joints.JOINTS, joints.link, -1
W = Walk(J, "foot_l", (1.5, -0.24, ANKLE), (0.88, -ANKLE), TOE, 4.54, [(0.9, 0)] + [(1.5, 0)] * 7 + [(0.9, 0)], toes="toe_l")
FROM = shift(0, 12.0, 0)                                          # it ends where it stands in the picture
LAND = W.steps[-1][2]                                             # the last foot is down; from here on it only settles
END = LAND + 6.25
on_picture = lambda x: round((LAND + x) * 25) / 25 - 0.018        # a picture shows the flash 18 ms after the shot
SHOTS = [on_picture(x) for x in (0.60, 1.20)]
HIT = on_picture(1.76)                                           # the answer: a shell on the left shoulder
ROCKETS = {1: on_picture(4.25), 3: on_picture(4.47), 5: on_picture(4.69), 0: on_picture(4.91), 2: 1e9}         # tube: when; tube 4 was empty before
kick, give = recoil(SHOTS, back=0.34), recoil(SHOTS, 1.2, home=3)
knock, slump = recoil([HIT], 1.0, rise=0.17, home=1.55), recoil([HIT + 0.05], 1.0, rise=0.24, home=1.5)          # the blow, and the knees that give way under it a moment later
sway = lambda t: 0.0 if t < HIT else float(np.exp(-1.35 * (t - HIT)) * np.sin(4.4 * (t - HIT)))            # it finds its balance again
STEP = (HIT + 0.24, HIT + 0.88, 0.78, 0.22)                            # the left foot, below the shoulder that was struck, comes up, and is down again so many metres further back and out: it catches the fall
caught = recoil([STEP[1]], 1.0, rise=0.10, home=3.2)              # the weight comes down on it
push = recoil([t for t in ROCKETS.values() if t < 1e8], 1.0, rise=0.06, home=4)


def aim(t):
    """Hull, gun and launcher look for the target while the last steps are still made: fast round, a little too far, back onto it; then the launcher comes up while the gun fires, and the hull goes over to the second target."""
    k = lambda *q: ease(t, *((LAND + a, b) for a, b in q))
    return (k((-1.9, 0), (-0.45, -27.5), (-0.12, -27.5), (0.25, -24)) + k((1.80, 0), (2.45, -7), (3.15, -7), (3.62, 7.5), (3.92, 5.5)),
            k((-1.6, 0), (-0.55, -8), (-0.05, -8), (0.40, -2.6)) + k((1.80, 0), (2.30, 9), (3.10, 8), (3.70, 0)),
            k((0.80, 0), (1.66, -7), (1.76, -7), (1.93, 5), (2.50, 9), (3.15, 8), (3.66, -13), (3.94, -10)))


_root = W.root


def root(t):
    """The body after the blow: thrown back and round, the struck shoulder goes back and the leg below it steps behind, it falls onto that foot, goes down in the knees there and comes up again."""
    if t < HIT: return _root(t)
    k, s, w, c, b = knock(t), slump(t), sway(t), caught(t), ease(t, (HIT + 0.1, 0), (STEP[1] + 0.15, 1))
    return shift(-0.10 * s + 0.10 * w + 0.4 * STEP[3] * b, 0.52 * k + 0.18 * w + 0.5 * STEP[2] * b, -0.15 * s - 0.17 * c - 0.05 * b) @ _root(t) @ turn(-11.0 * k + 5.5 * w + 5.0 * c) @ turn(5.5 * b * s + 3.0 * w, "y") @ turn(7.0 * k + 3.0 * s, "z")


_foot = W._foot


def foot(side, t):
    """The feet of the walk, and the one step back after the blow."""
    p, pitch, share, heading, bent = _foot(side, t)
    if side == "r" or t <= STEP[0]: return p, pitch, share, heading, bent
    u = min((t - STEP[0]) / (STEP[1] - STEP[0]), 1.0)
    return p + (STEP[3] * ease(u, (0, 0), (1, 1)), STEP[2] * ease(u, (0, 0), (1, 1)), 0.27 * np.sin(np.pi * u**0.85)**1.5), ease(u, (0, 0), (0.45, 5), (0.95, 0)), 1.0, heading, bent


W.root, W._foot = root, foot


def pose(t):
    if t < 0:
        return joints.pose(STAND)
    late, j, (hull, gun, pod) = W.swing(t - 0.1), W.jolt(t), aim(t)
    p = W.pose(t) | {"torso": 2.2 * W.swing(t) - give(t) + hull + 0.8 * push(t) + 24 * knock(t) + 7.0 * slump(t) - 5.0 * sway(t), "gun": kick(t), "shoulder_l": -4 - 3.4 * late + 1.2 * push(t) + 9.0 * knock(t) - 3.5 * sway(t), "elbow_l": 3.4 * late + 1.6 * j + pod,
                     "shoulder_r": 4 + 3.4 * late - 0.7 * give(t) + 5.0 * knock(t - 0.06) - 4.0 * sway(t - 0.06), "elbow_r": -2 - 3.4 * late + 1.6 * j + gun}
    return p | {"root": FROM @ p["root"]}


# ---------------------------------------------------------------- what leaves the walker: rockets with their fins, the empty cases of the gun
FRONT = lambda i: np.array([[1, 0, 0, TUBES[i][0]], [0, 0, -1, -1.40 - 0.06 + 1.35], [0, 1, 0, TUBES[i][1]], [0, 0, 0, 1.0]])         # z of the rocket is -y of the launcher, its tip 6 cm inside
GUN0 = np.linalg.inv(J.frames(joints.pose(STAND))["gun"]) @ STAND.torso @ np.diag([-1.0, 1, 1, 1]) @ arm_frames(STAND.arm["r"])[1]
AWAY = shift(0, 0, -60.0)
far_ = lambda a: 14 * a + 0.5 * 95 * a * a                        # metres from the tube after a seconds: thrown out, then the motor pulls
_cache = {}


def start(i):
    """The rocket of tube i at the moment it is fired."""
    if i not in _cache:
        _cache[i] = J.frames(pose(ROCKETS[i]))["elbow_l"] @ FRONT(i)
    return _cache[i]


def rocket(i, t, F=None):
    a = t - ROCKETS[i]
    if a < 0:
        return (F or J.frames(pose(t)))["elbow_l"] @ FRONT(i)
    if a > 1.6:
        return AWAY
    M = start(i) @ shift(0, 0, far_(a)) @ turn(200 * a, "z")
    M[2, 3] -= 1.2 * a * a
    return M


def case(i, t):
    a = t - SHOTS[i] - 0.05
    if a < 0:
        return AWAY
    G0 = J.frames(pose(SHOTS[i]))["gun"] @ GUN0
    p, v = (G0 @ (-0.40, -0.45, BORE_Z + 0.05, 1))[:3], G0[:3, :3] @ np.array((-0.06, -0.80, 0.42)) * (4.6 + 0.5 * i)
    fall = (v[2] + np.sqrt(v[2]**2 + 2 * 9.81 * (p[2] - 0.16))) / 9.81; b = min(a, fall)
    q = p + v * b - (0, 0, 4.905 * b * b)
    return shift(*q) @ turn(70 + 40 * i, "z") @ turn(90 + (b - fall) * 760, "x")


def blow():
    """Where the shell strikes, and the frame of the armour at that moment."""
    if "blow" not in _cache: _cache["blow"] = J.frames(pose(HIT))["shoulder_l"]
    return _cache["blow"]


def scrap(i, t):
    """A scrap of the plate: thrown out, turning, until it lies."""
    import wound
    a = t - HIT
    if a < 0: return AWAY
    M = blow(); g = np.random.default_rng(60 + i); p = (M @ (*(wound.AT + 0.12 * wound.N), 1))[:3]
    v = M[:3, :3] @ (wound.N * g.uniform(4, 9) + g.normal(0, 2.6, 3)) + (0, 0, g.uniform(1.5, 5)); v[0] = min(v[0], 2.2 - 0.25 * i)          # none of them into the camera
    ground = lambda q: float(G.height(np.array([q[0]]), np.array([q[1]]))[0]) + 0.05
    fall = (v[2] + np.sqrt(v[2]**2 + 2 * 9.81 * (p[2] - 0.1))) / 9.81; z = ground(p + v * fall); fall = (v[2] + np.sqrt(max(v[2]**2 + 2 * 9.81 * (p[2] - z), 0))) / 9.81; b = min(a, fall)
    q = p + v * b - (0, 0, 4.905 * b * b); w = g.uniform(300, 900, 2)
    return shift(*q) @ turn(g.uniform(0, 360), "z") @ turn((b - fall) * w[0], "x") @ turn((b - fall) * w[1], "y")


def frames(t):
    F = J.frames(pose(t)); out = {"field": np.eye(4)}
    for i in ROCKETS:
        if t < 0:                                                 # at rest: where build() puts them
            out[f"rocket_{i}"], out[f"fins_{i}"] = F["elbow_l"] @ FRONT(i), shift(4.0 * i, 0, 30)
        else:
            a = t - ROCKETS[i]; M = rocket(i, t, F); k = ease(a, (0.10, 0.45), (0.20, 1))
            out[f"rocket_{i}"], out[f"fins_{i}"] = M, M @ np.diag([k, k, 1, 1]) if a > 0 else AWAY
    for i in range(len(SHOTS)):
        out[f"case_{i}"] = shift(-4.0 * i, 6, 30) if t < 0 else case(i, t)
    out["armour_whole"] = F["shoulder_l"] if t < HIT else AWAY     # the whole plate goes and the torn one comes in the picture of the flash
    out["armour_torn"] = shift(-9, 6, 30) @ F["shoulder_l"] if t < 0 else AWAY if t < HIT else F["shoulder_l"]
    import convoy
    out |= convoy.links(t)
    for i in range(9): out[f"scrap_{i}"] = shift(3.0 + 1.2 * i, 10, 30) if t < 0 else scrap(i, t)
    return F | out


def link_of(name, stuff=""):
    if name.startswith(("field_", "wreck_")):
        return "field"
    if name.startswith("tank_"):
        import convoy
        return convoy.link_of(name)
    if name in ("arm_armour_l", "torn_armour"):
        return "armour_whole" if name == "arm_armour_l" else "armour_torn"
    if name.startswith(("rocket_", "fins_", "case_", "scrap_")):
        return name
    return None if name == "launcher_pod" and stuff in ("missile", "mark_o") else link(name, stuff)              # the dummies in the tubes make room for real ones


# ---------------------------------------------------------------- the ground: a levelled way, and a print for each step
SOLE = (0.0, -0.50, 0.94, 1.43)                                   # middle of the sole from the hinge, half width, half length
PRINTS = [(x + SOLE[0], y + 12.0 + SOLE[1], -9.0) for x, y, _ in W.start.values()] + [(to[0] + SOLE[0], to[1] + 12.0 + SOLE[1], t2) for _, _, t2, to in W.steps]
STRUCK = [to for s, _, _, to in W.steps if s == "l"][-1]; PRINTS.append((STRUCK[0] + STEP[3] + SOLE[0], STRUCK[1] + STEP[2] + 12.0 + SOLE[1], STEP[1]))      # the last one: the step back
NOW = [1e9]                                                       # the moment whose prints height() shows
_rest, _free = G._rest, G.free


def way(x, y):
    """1 on the levelled strip, 0 away from it."""
    return 1 - G.smooth(0.0, 2.2, G.box_far(x, y - 6.0, 2.6, 8.6, 0.8))


def rest(x, y):
    h, k = _rest(x, y), way(x, y)
    return h * (1 - 0.72 * k) + 0.075 * k


def feet(x, y, h):
    for i, (cx, cy, when) in enumerate(PRINTS):
        deep = float(np.clip((NOW[0] - when + 0.05) / 0.16, 0, 1)); deep = deep * deep * (3 - 2 * deep)
        if deep <= 0:
            continue
        sd = G.box_far(x - cx, y - cy, SOLE[2], SOLE[3], 0.35); on = sd < 1.2
        if on.any():
            X, Y, S = x[on], y[on], sd[on]
            inner = 1 - G.smooth(0.0, 0.14, S)
            rim = 0.10 * np.exp(-((S - 0.27) / 0.17)**2) * np.clip(0.9 + 0.8 * G.fbm(X, Y, 0.7, 3, .6, 160 + i), 0.15, 2)
            new = h[on] * (1 - inner) + rim * (1 - inner)
            h[on] = h[on] * (1 - deep) + np.minimum(new, 0.20 + 0.25 * (new - 0.20)) * deep
    return h


def free(x, y, r=0.0):
    ok = _free(x, y, r)
    for cx, cy, _ in PRINTS[:-1]:                                 # not the step back: every stone would come to lie elsewhere
        ok = ok & (G.box_far(x - cx, y - cy, SOLE[2], SOLE[3], 0.35) > r + 0.05)
    return ok


G._rest, G._feet, G.free = rest, feet, free
