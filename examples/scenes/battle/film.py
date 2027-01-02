"""film.py OUT_FOLDER: the battle as single pictures; film.py --help says what else it takes, README.md how it is made.
Everything is made once; each picture then only moves the walker and the tank, presses prints into the earth and lets the smoke go on."""
import argparse, copy, math, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import march
import numpy as np
import wgpu
import air, light as B
import field, field_ground as G
from gas import Gas
import patina.model.view as VW
from patina.core.behind import Behind, whole as whole_file
from patina.model.trace import tints, towards, Tracer
from patina.mesh.rays import Scene
from patina.shape.motion import Rig
from patina.shape.run import load
import details
import convoy, sand, wound

HERE, FPS = Path(__file__).resolve().parent, 25
w, h, ROUNDS, STEPS, FINE, SAND, KEEP = 1920, 1080, 16, 40, 1.0, 0.0065, None          # main() sets them; FINE: size of the cells of the smoke
T0 = time.time(); say = lambda *a: print(f"{time.time() - T0:6.0f} s", *a, flush=True)


# ---------------------------------------------------------------- what moves
class Mover:
    """The whole scene at a moment; worked out anew is only what moves: the walker, and the earth when a foot presses into it."""
    def __init__(s, rig, ground, field_):
        s.rig, s.ground, s.part = rig, ground, copy.copy(rig); s.which = [i for i, q in enumerate(rig.sets) if (q[4] != field_).any()]; s.part.sets = [rig.sets[i] for i in s.which]
        s.m, s.z = rig.model(0.0, skins=True), None; s.at(0.0)

    def at(s, t):
        """(model, the meshes that changed)"""
        new = list(s.which)
        for i, q in zip(s.which, s.part.model(t, skins=True).meshes): s.m.meshes[i].P, s.m.meshes[i].N = q.P, q.N
        z, n = s.ground.now(t); g = s.m.meshes[s.ground.i]
        if z is not s.z or s.ground.i in s.which:
            g.P[s.ground.at, 2], g.N[s.ground.at] = z, n; new += [s.ground.i] * (s.ground.i not in s.which)
        s.z = z; return s.m, new

    def sort(s, solid, device):
        s.solid = solid; o = np.cumsum([0] + [len(s.m.meshes[i].T) for i in solid]); s.cut = {i: slice(a, b) for i, a, b in zip(solid, o, o[1:])}
        s.C = np.concatenate([s.m.meshes[i].P[s.m.meshes[i].T] for i in solid]).astype(np.float64)
        # the walker, each rocket and each case far away while the tree is built, so that they have boxes of their own
        away = np.array([0.0 if k == "field" else 3000.0 * (2 + i) if k.startswith(("rocket_", "fins_", "case_", "scrap_", "armour_", "tank")) else 3000.0 for i, k in enumerate(s.rig.links)])
        s.hall = Scene.of([(s.C.reshape(-1, 3), np.arange(3 * len(s.C)).reshape(-1, 3))], device, away[np.concatenate([s.rig.sets[i][4][s.rig.sets[i][3][:, 0]] for i in solid])]); return s.hall

    def refit(s, new):
        which = []
        for i in new:
            if i in s.cut:
                c, a = s.m.meshes[i].P[s.m.meshes[i].T], s.cut[i].start; w = a + np.flatnonzero((c != s.C[s.cut[i]]).any((1, 2))); s.C[w] = c[w - a]; which.append(w)
        which = np.concatenate(which) if which else np.zeros(0, int); s.hall.move(s.C[which], which)

    def show(s, on, new):
        for i in new:
            q = s.m.meshes[i]; on.view.device.queue.write_buffer(on.draws[i][0], 0, np.ascontiguousarray(q.P)); on.view.device.queue.write_buffer(on.draws[i][1], 0, on._rest(q))


class Ground:
    """The corners of the earth in the rig's order, and their heights at a moment."""
    def __init__(s, rig):
        for s.i, q in enumerate(rig.sets):
            o = 0
            for name, a, b in q[0].parts:
                v = np.unique(q[0].T[a:b])
                if name == "field_ground": s.at = slice(o, o + len(v)); s.P = q[1][s.at].copy(); s.was = None; return
                o += len(v)
        raise SystemExit("no ground")

    def now(s, t):
        """(heights, normals), or None when nothing has changed since the last picture."""
        k = tuple(round(float(np.clip((t - p[2] + 0.05) / 0.16, 0, 1)), 4) for p in march.PRINTS)
        if k != s.was:
            x, y = s.P[:, 0], s.P[:, 1]; near = np.ones(len(x), bool) if s.was is None else np.zeros(len(x), bool)
            for p, now, was in zip(march.PRINTS, k, s.was or k):                         # a print changes the earth up to 1.2 m round the sole
                if now != was: near |= (abs(x - p[0]) < march.SOLE[2] + 1.3) & (abs(y - p[1]) < march.SOLE[3] + 1.3)
            z, n = (np.zeros(len(x)), np.zeros((len(x), 3))) if s.was is None else (s.last[0].copy(), s.last[1].copy())
            s.was, march.NOW[0] = k, t; x, y = x[near], y[near]; e = 0.02; h = G.height(x, y)
            q = np.stack([-(G.height(x + e, y) - h) / e, -(G.height(x, y + e) - h) / e, np.ones(len(h))], 1); z[near], n[near] = h, q / np.linalg.norm(q, axis=1, keepdims=True); s.last = z, n
        return s.last


# ---------------------------------------------------------------- what burns
class Column:
    """A wreck that burns from its hatch: has burnt for a while when the film begins."""
    c = (9.0, 4.5); dt = 1 / FPS
    def __init__(s):
        s.g, s.i = Gas((13, 13, 26), 0.13 * FINE, lift=15, cool=1.1, swirl=1.5, wind=(-1.5, 0.9, 0), take=0.12), 0; s.origin = (-s.c[0], -s.c[1], 0)
        for _ in range(int(13 / s.dt)): s.on()
    def on(s, t=0):
        i, c = s.i, s.c; s.i += 1; puff = 1 + 0.35 * np.sin(i * 0.21) + 0.25 * np.sin(i * 0.083 + 1)
        s.g.step(s.dt, [dict(at=(*c, 0.5), r=0.75, go=(0, 0, 3.0 * puff), force=4, smoke=4.5 * puff, heat=5.5 * puff, swell=0.8, rough=0.55), dict(at=(c[0] + 1.3, c[1] - 0.4, 0.4), r=0.45, go=(0, 0, 2), force=3, smoke=2.5, heat=5 * (2 - puff), swell=0.4, rough=0.7)])


class Burst:
    """A shell that goes off in the earth at the moment `when`."""
    def __init__(s, when, seed, life=5.5):
        s.life = life; s.when, s.g, s.t = when, None, 0.0; s.c = np.array((6.0, 6.0, 0.0)); s.origin = tuple(-s.c); rng = np.random.default_rng(seed); n = 27; s.n = n
        a, e, v = rng.uniform(0, 6.283, n), np.r_[rng.uniform(0.0, 0.35, 15), rng.uniform(0.35, 1.05, n - 15)], np.r_[rng.uniform(11, 20, 15), rng.uniform(7, 14, n - 15)]
        s.w = np.stack([np.cos(a) * np.sin(e), np.sin(a) * np.sin(e), np.cos(e)], 1) * v[:, None]; s.r = rng.uniform(0.22, 0.5, n)
    def live(s, t): return s.when <= t < s.when + s.life
    def fade(s, t): return float(np.clip((s.when + s.life - t) / 1.8, 0, 1))
    def on(s, t):
        if not s.live(t): 
            if s.g is not None and t > s.when: s.g = None
            return
        if s.g is None: s.g = Gas((12, 12, 13), 0.095 * FINE, lift=10, weight=2.2, cool=5, swirl=2, wind=(-1.2, 0.8, 0), take=0.1)
        at = lambda q: s.c + s.w * q - np.array((0, 0, 4.9 * q * q)) + (0, 0, 0.2)
        for _ in range(5 if s.t < 0.8 else 2):
            dt = 0.008 if s.t < 0.8 else 0.02; q0 = s.t; k = np.exp(-q0 / 0.35); P0, P1 = at(q0), at(q0 + dt); q = []
            if q0 < 0.12: q.append(dict(at=s.c + (0, 0, 0.4), r=1.0, go=(0, 0, 16), force=40, smoke=22, heat=55, dust=45, swell=14 * (1 - q0 / 0.12), rough=0.7))
            elif q0 < 0.45: q.append(dict(at=s.c + (0, 0, 0.3), r=1.1, go=(0, 0, 6), force=6, smoke=5, heat=3, dust=14, swell=1, rough=0.8))
            for j in range(s.n):
                if P0[j, 2] > 0.05 and q0 < 2: q.append(dict(at=P0[j], to=P1[j], r=s.r[j] * (0.7 + 1.1 * q0), go=tuple(s.w[j] - (0, 0, 9.8 * q0)), force=45, dust=34 * k, smoke=3 * k, heat=4 * max(0, 1 - q0 / 0.2), rough=0.9))
            s.g.step(dt, q, 16); s.t += dt


class Muzzle:
    """The gun fires along +x; origin at the muzzle."""
    m = np.array((1.5, 2.5, 2.3)); origin = tuple(-m)
    def __init__(s, shots): s.shots, s.g = shots, None
    def live(s, t): return s.shots[0] <= t
    def on(s, t):
        if not s.live(t): return
        if s.g is None: s.g = Gas((9, 5, 5), 0.05 * FINE, ground=False, lift=6, cool=22, swirl=9, wind=(0.6, 0.8, 0.3), take=0.4, thin=(0.3, 0.3))
        near = min(abs(t - x) for x in s.shots) < 0.13; n, dt = (16, 0.0025) if near else (2, 0.02)
        for i in range(n):                                                          # the time between the last picture and this one
            now = t - 1 / FPS + i * dt; a = min((now - x for x in s.shots if x <= now + 1e-9), default=9); q = []
            if a < 0.014:
                k = 1 - a / 0.02; q = [dict(at=s.m, to=s.m + (0.7, 0, 0), r=0.20, go=(105 * k, 0, 0), force=900, smoke=95, heat=330, swell=130 * k, rough=0.4)]
                for sy in (1, -1):
                    for j in range(2): q.append(dict(at=s.m + (-0.34 + 0.14 * j, 0.24 * sy, 0), to=s.m + (-0.40 + 0.14 * j, 0.55 * sy, 0), r=0.10, go=(-14, 62 * sy * k, 4), force=900, smoke=80, heat=300, swell=70 * k, rough=0.4))
            s.g.step(dt, q, 14)


class Dust:
    """What the feet throw up: each step presses a ring of dust out from under the sole, and the foot that leaves drags some along. A shot shakes some loose as well."""
    corner = np.array((-6.0, -7.0, 0.0))
    def __init__(s):
        s.g = Gas((12, 23, 4.5), 0.1 * FINE, lift=0, weight=0.22, cool=3, swirl=6, wind=(-1.7, 1.1, 0.10), take=0.22, thin=(0.3, 0.33)); s.origin = (0, 0, 0)
        mx, my, hx, hy = march.SOLE; e = [(x, y) for x in (-1, -0.35, 0.35, 1) for y in (-1, 1)] + [(x, y) for x in (-1, 1) for y in (-0.5, 0, 0.5)]
        s.ring = [(np.array((x * hx, y * hy, 0.16)), np.array((x * (1 if abs(x) == 1 else 0.5), y * (0.8 if abs(y) == 1 else 0.4), 0.50))) for x, y in e]
        s.land = [(x, y, t, 1.0) for x, y, t in march.PRINTS[2:]] + [(x, y, t + 0.03, 0.30) for t in march.SHOTS for x, y, _ in march.PRINTS[-3:-1]]
    def on(s, t):
        for i in (1, 0):
            now = t - i / FPS / 2; q = []
            for n, (x, y, when, k) in enumerate(s.land):
                a = now - when
                if 0 <= a < 0.24:
                    for j, (p, v) in enumerate(s.ring):
                        f = k * (1 - a / 0.24) * (0.75 + 0.5 * math.sin(7.3 * j + 2.1 * n) ** 2); p = p + (x, y, 0) - s.corner
                        q.append(dict(at=p, to=p + v * 0.35, r=0.34, go=tuple(v * 5.6 * f), force=28, dust=22 * f, swell=1.2 * f, rough=1.0))
            for side, t1, t2, _ in march.W.steps:
                if t1 - 0.12 < now < t1 + 0.5 * (t2 - t1):
                    p = march.W._foot(side, now)[0] + (march.SOLE[0], 12.0 + march.SOLE[1], -march.ANKLE + 0.05) - s.corner; u = (now - t1 + 0.12) / (0.12 + 0.5 * (t2 - t1))
                    for y in (-0.9, 0, 0.9): q.append(dict(at=p + (-0.5, y, 0), to=p + (0.5, y, 0), r=0.24, go=(0, -1.6, -0.6), force=5, dust=3.6 * (1 - u), rough=1.2))
            s.g.step(0.5 / FPS, q[:32], 14)


class Trail:
    """What the tracks of the tank throw up, over its whole way: coarse, it is far off."""
    corner = np.array((-46.0, -3.0, -0.3)); until = 13.7
    def __init__(s): s.g = Gas((68, 30, 6), 0.22 * max(FINE, 1), lift=0, weight=0.10, cool=3, swirl=5, wind=(-1.7, 1.1, 0.15), take=0.16, thin=(0.3, 0.16))
    def live(s, t): return t < s.until
    def fade(s, t): return float(np.clip((s.until - t) / 1.6, 0, 1))
    def on(s, t):
        if not s.live(t) or t < 1.0: return
        A, B_ = convoy.tank(t - 1 / FPS), convoy.tank(t); q = []
        for x in (-1.3, 1.3):
            for y, k in ((3.5, 1.0), (1.2, 0.45), (-2.2, 0.35)):
                a, b = ((M @ (x, y, 0.35, 1))[:3] - s.corner for M in (A, B_)); back = B_[:3, :3] @ (0, 1, 0); u = 1 + 0.5 * math.sin(5.1 * t + 3 * x + y)
                q.append(dict(at=a, to=b, r=0.55, go=tuple(back * 1.8 + (0, 0, 1.5 * u)), force=16, dust=15 * k * u, swell=0.5, rough=1.1))
        s.g.step(1 / FPS, q, 14)


class Launch:
    """The exhaust of the rockets: along x from the launcher to where each is now."""
    m = np.array((1.9, 2.6, 2.3)); dirs = None
    def __init__(s):
        s.when = {i: t for i, t in march.ROCKETS.items() if t < 1e8}; s.first, s.last = min(s.when.values()), max(s.when.values()); s.g = None
        ends = {i: march.start(i) @ march.shift(0, 0, 1.35) for i in s.when}; M = ends[min(s.when, key=s.when.get)]
        s.R, s.at, s.origin = B.turn_to(M[:3, 2]), np.mean([e[:3, 3] for e in ends.values()], 0), tuple(-s.m)
    def live(s, t): return t >= s.first
    def into(s, p): return s.R.T @ (np.asarray(p) - s.at) + s.m
    def on(s, t):
        if not s.live(t): return
        if s.g is None: s.g = Gas((28, 5.2, 5.2), 0.09 * FINE, ground=False, lift=2.5, cool=10, swirl=9, wind=tuple(s.R.T @ (-2.2, 1.4, 0.25)), take=0.3, thin=(0.65, 0.65))
        n = 10 if t < s.last + 0.75 else 2; dt = 1 / FPS / n
        for j in range(n):
            now = t - 1 / FPS + (j + 1) * dt; q = []
            for i, when in s.when.items():
                a = now - when
                if not 0 <= a < 0.8: continue
                A, E = (s.into(march.rocket(i, x)[:3, 3]) for x in (max(now - dt, when), now)); w = (E - A) / max(np.linalg.norm(E - A), 1e-6) if a > dt else np.array((1.0, 0, 0)); far = np.linalg.norm(E - A) / dt
                burn = min(a / 0.10, 1)
                if E[0] < 27: q.append(dict(at=A - 0.35 * w, to=E - 0.12 * w, r=0.17, go=tuple(-26 * w * burn), force=400, smoke=(22 + 1.9 * far) * burn, heat=(60 + 3.5 * far) * burn, swell=22 * burn, rough=0.5))
                if a < 0.10: m_ = s.into((march.start(i) @ (0, 0, 1.45, 1))[:3]); q.append(dict(at=m_, to=m_ + (0.5, 0, 0), r=0.26, go=(15, 0, 0), force=200, smoke=26, heat=70, swell=16, rough=0.7))
            s.g.step(dt, q, 14)


class Blast:
    """The shell on the shoulder: a flash, black smoke, the dust of a long way shaken off the armour; afterwards the hole smokes."""
    c = np.array((5.2, 3.2, 3.4)); origin = (0, 0, 0)
    def __init__(s):
        s.g = None; s.hole = (march.blow() @ (*(wound.AT + 0.02 * wound.N), 1))[:3]; s.out = march.blow()[:3, :3] @ wound.N; s.at = s.hole - s.c; g = np.random.default_rng(4)
        s.skin = s.c + g.normal(0, 1, (14, 3)) * (0.9, 0.8, 1.0) - s.out * 0.5 + (-0.6, 0.3, 0)                   # places on the hull and arm round it
    def live(s, t): return march.HIT <= t
    def on(s, t):
        if not s.live(t): return
        if s.g is None: s.g = Gas((9, 8.5, 9), 0.075 * FINE, ground=False, lift=7, weight=0.5, cool=9, swirl=6, wind=(-2.0, 1.3, 0.1), take=0.25, thin=(0.25, 0.4))
        n, dt = (12, 1 / FPS / 12) if t < march.HIT + 0.2 else (2, 1 / FPS / 2)
        M = march.J.frames(march.pose(t))["shoulder_l"]; h = (M @ (*(wound.AT + 0.06 * wound.N), 1))[:3] - s.at; o = M[:3, :3] @ wound.N
        for i in range(n):
            a = t - 1 / FPS + (i + 1) * dt - march.HIT; q = []
            if a < 0: continue
            if a < 0.035: k = 1 - a / 0.04; q.append(dict(at=h, to=h + o * 0.5, r=0.34, go=tuple(o * 42 * k), force=700, smoke=85, heat=330, dust=30, swell=110 * k, rough=0.5))
            elif a < 0.30: k = 1 - a / 0.30; q.append(dict(at=h, to=h + o * 0.25, r=0.26, go=tuple(o * 7 * k), force=60, smoke=34 * k, heat=26 * k, swell=3 * k, rough=0.8))
            else: k = 0.35 + 0.65 * math.exp(-(a - 0.3) * 0.8); q.append(dict(at=h, r=0.24, go=(0, 0, 1.2), force=5, smoke=(30 + 8 * math.sin(7 * a)) * k, heat=7.0 * k * k, rough=0.9))
            if a < 0.22:
                k = 1 - a / 0.22
                for p in s.skin: d_ = p - s.c + s.out * 0.5; q.append(dict(at=p, r=0.36, go=tuple(1.6 * d_ / (np.linalg.norm(d_) + .2) * k), force=14, dust=13 * k, rough=1.1))
            s.g.step(dt, q, 14)


def sparks_at(t, muzzle):
    """Bright specks at a moment: what flies out of the muzzle, the tracer, the nozzles of the rockets. (from, to, width in metres, colour)"""
    out = []
    for n, when in enumerate(march.SHOTS):
        a = t - when
        if not 0 <= a < 0.45: continue
        m, d = muzzle(when); rng = np.random.default_rng(40 + n)
        if a < 0.2: out.append((m + d * (a * 640 - 2.6), m + d * a * 640, 0.03, np.array((1, .50, .18)) * 24))
        for _ in range(150):
            v = d * rng.uniform(4, 34) + rng.normal(0, 3.6, 3); life = rng.uniform(0.05, 0.45)
            if a < life: p = m + v * a + (0, 0, -4.9 * a * a); out.append((p, p + v * 0.012, 0.008, np.array((1, .58, .22)) * rng.uniform(6, 40) * (1 - a / life)))
    a = t - march.HIT
    if 0 <= a < 1.3:                                              # what the shell strikes out of the plate
        M = march.blow(); m = (M @ (*(wound.AT + 0.1 * wound.N), 1))[:3]; n = M[:3, :3] @ wound.N; rng = np.random.default_rng(77)
        for _ in range(420):
            v = n * rng.gamma(2.0, 4.5) + rng.normal(0, 5.0, 3); life = 0.10 + 0.95 * rng.uniform() ** 3.2; g = 1 - a / life      # most are out at once, a few fall a long way
            if g > 0: p = m + v * (1 - np.exp(-1.6 * a)) / 1.6 + (0, 0, -4.4 * a * a); u = v * np.exp(-1.6 * a) - (0, 0, 8.8 * a); out.append((p, p + u * 0.022, 0.003 + 0.006 * g, np.array((1, .16 + .44 * g, .02 + .23 * g * g)) * rng.uniform(8, 60) * g ** 2.2))      # cooling: white to dark orange
    if -0.06 < a < 0: M = march.blow(); m = (M @ (*wound.AT, 1))[:3]; w = M[:3, :3] @ wound.WAY; out.append((m + w * (a * 420 - 7), m + w * a * 420, 0.03, np.array((1, .42, .16)) * 26))      # and how it comes
    out += sand.grains(t, B.EYE, look(t).at) + convoy.tracers(t)
    for i, when in march.ROCKETS.items():
        a = t - when
        if 0.03 < a < 1.4: M = march.rocket(i, t); p, z = M[:3, 3], M[:3, 2]; out.append((p - z * 0.55, p - z * 0.05, 0.10, np.array((1, .72, .40)) * 34))
    return out


def look(t):
    """The camera stands near the ground and turns with the walker."""
    c = (march.FROM @ march._root(t))[:3, 3]; jolt = 0.16 * math.exp(-6 * max(t - march.HIT, 0)) * math.sin(55 * (t - march.HIT)) if t >= march.HIT else 0.0; return VW.Shot(eye=tuple(B.EYE), at=(-1.2, c[1] * 0.92 - 1.2, 4.5 + jolt), ground=False, sun=B.SUN_AT)


# ---------------------------------------------------------------- the film
def finish(file, rgb, far, cam, sparks, said):
    """In a process of its own: light -> picture."""
    t = time.time(); B.grade(file, (rgb, far, cam), sparks); print(said + f", finished behind it {time.time() - t:.2f}", flush=True)


def film(out, first, last, every, behind):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    if KEEP and Path(KEEP).exists():
        import pickle; rig, field.SMOKE[:] = pickle.load(open(KEEP, "rb")); say("built before")
    else:
        rig = Rig(load(HERE / "stage.py"), march.frames, march.link_of, rest=march.REST, skins=True); say("built")
        if KEEP: import pickle; rig._model = None; whole_file(KEEP, lambda p: pickle.dump((rig, field.SMOKE), open(p, "wb"), 5)); say("kept as", KEEP)
    ground = Ground(rig); field_ = rig.links.index("field")
    say(len(rig.sets), "meshes,", sum(len(q[3]) for q in rig.sets), "triangles; film", round(march.END, 2), "s")
    v = B.patched(); d = v.device; U, S = wgpu.BufferUsage, wgpu.ShaderStage.COMPUTE
    if 48 * (n := sum(len(q[3]) for q in rig.sets)) > (most := d.limits["max-storage-buffer-binding-size"]):
        raise SystemExit(f"{n:,} triangles are too many for this device, it takes {most // 48:,}. Get meshoptimizer, then the scene needs a fifth fewer: bash scripts/fetch_toolchain.sh meshoptimizer" + (" (and delete " + KEEP + ")" if KEEP else ""))
    times = [i / FPS for i in range(first, last, every)]
    mover = Mover(rig, ground, field_); m = mover.m; near = float(np.linalg.norm(B.EYE - B.TO)); fine = h / (2 * VW.TAN * near)
    poses = [look(t) for t in np.linspace(times[0], times[-1], 5)]
    for q, s in zip(m.meshes, rig.sets):                                            # of the field only what the camera passes; the walker turns, so all of it
        if q.skin is not None and (s[4] == field_).all(): q.skin.seen = ((ROUNDS < 20, repr((poses, w, h))), lambda P_, N_: VW._in_view(P_, N_, m, poses, w, h), ROUNDS < 20)
    on = VW.Loaded(v, m, 1024, fine=fine, near=False); say("pictures of all stuffs are on the card"); on.middle, on.radius = np.array((-1.0, 4.0, 4.0)), 40.0
    pic = VW.Drawing(v, w, h, 64); pic.aim(on, poses[0])
    solid = [i for i, x in enumerate(on.draws) if not x[5]]; which = np.concatenate([np.full(len(m.meshes[i].T), i) for i in solid])
    hall = mover.sort(solid, d); say("sorted for the rays;", len(which), "triangles")
    # fire
    def muzzle(t): M = march.J.frames(march.pose(t))["gun"] @ march.GUN0; return (M @ (0, -3.53, details.BORE_Z, 1))[:3], M[:3, :3] @ (0, -1, 0)
    hatch = [[*q[:2], q[2] - 0.35] for q, what in field.SMOKE if "engine deck, open" in what] or [[-9, -8, 2.2]]
    g_ = lambda x, y: (x, y, float(G.height(np.array([x]), np.array([y]))[0]) - 0.1)
    column = Column(); say("the wreck burns"); gun = Muzzle(march.SHOTS); at_gun = muzzle(march.SHOTS[0]); tread, launch, blast = Dust(), Launch(), Blast()
    trail, puffs = Trail(), [(Muzzle([f]), convoy.muzzle(f), f, l) for f, l in zip(convoy.FIRES, (2.4, 1.6))]
    bursts = [(Burst(4.5, 5, 4.2), g_(9, 28), np.eye(3), 1.15), (Burst(6.8, 8, 4.2), g_(-17, 24), B.spun(140), 1.35), (Burst(8.7, 11, 4.0), g_(-3, 40), B.spun(60), 1.7), (Burst(10.7, 17, 4.0), g_(5, 17), B.spun(300), 0.9), (Burst(12.5, 14, 4.2), g_(-20, 20), B.spun(220), 1.5), (Burst(18.0, 21), g_(-21, 74), B.spun(30), 2.6)]
    sky = air.Air(d, w, h, B.HAZE, SAND); tracer = Tracer(v, w, h, sky); sun = towards(B.SUN_AT)
    tint = None
    for i in range(0, last):
        t = i / FPS; blast.on(t); column.on(t); gun.on(t); tread.on(t); launch.on(t); trail.on(t); [q[0].on(t) for q in bursts]; [q[0].on(t) for q in puffs if t < q[2] + q[3]]                # the smoke goes on, also through pictures that are left out
        file = out / f"{i:05d}.png"
        if i < first or (i - first) % every or file.exists(): continue
        s0 = time.time(); m, new = mover.at(t); mover.show(on, new); mover.refit(new); pic.aim(on, look(t)); s1 = time.time()
        V = [(column.g, column.origin, hatch[0], np.eye(3), 1.0, (2.2, 0), .75, B.BLACK, B.SOIL), (column.g, column.origin, g_(-46, 62), B.spun(70), 2.1, (.8, 0), .9, B.BLACK * 1.3, B.SOIL), (column.g, column.origin, g_(52, 88), B.spun(200), 2.6, (.6, 0), .7, B.BLACK * 1.5, B.SOIL)]
        if gun.live(t) and t < march.SHOTS[-1] + 4: V.append((gun.g, gun.origin, at_gun[0], B.turn_to(at_gun[1]), 1.35, (1.3, 0), 1.9, B.GREY, B.SOIL))
        V.append((tread.g, tread.origin, tread.corner + (0, 0, 0.0), np.eye(3), 1.0, (0, 0.95), 0.0, B.GREY, B.SOIL * 1.35))
        if trail.live(t): V.append((trail.g, (0, 0, 0), trail.corner, np.eye(3), 1.0, (0, 0.95 * trail.fade(t)), 0.0, B.GREY, B.SOIL * 1.35))
        for q, (at, d_), when, life in puffs:
            if when <= t < when + life: k_ = min((when + life - t) / 0.9, 1); V.append((q.g, q.origin, at, B.turn_to(d_), 1.2, (1.2 * k_, 0), 1.9, B.GREY, B.SOIL))
        if launch.live(t): V.append((launch.g, launch.origin, launch.at, launch.R, 1.0, (0.95, 0), 2.6, np.array((.58, .56, .54)), B.SOIL))
        if blast.live(t): V.append((blast.g, blast.origin, blast.at, np.eye(3), 1.0, (1.5, 1.0), 2.0, np.array((.20, .19, .18)), B.SOIL * 1.35))
        for q, at, R, k in bursts:
            if q.live(t) and len(V) < 8: V.append((q.g, q.origin, at, R, k, (.9 * q.fade(t), 1.1 * q.fade(t)), 1.2, B.BLACK * 2, B.SOIL))
        sky.now(t, V)
        if tint is None: tint = tints(pic, m.meshes, which, np.concatenate([m.meshes[j].C[m.meshes[j].T].mean(1) for j in solid]), hall)
        rgb, far = tracer.picture(pic, hall, tint, sun, B.SUN, B.SKY, ROUNDS, i, STEPS, 1); far[far <= 0] = 1e4
        s3 = time.time(); behind.put(file, rgb, far, pic._camera((0, 0)), sparks_at(t, muzzle), f"{s3 - T0:6.0f} s picture {i} ({t:.2f} s): moved {s1 - s0:.2f}, light {s3 - s1:.2f}")
        say(f"picture {i}: waited {time.time() - s3:.2f} for the finishing of earlier ones")


def main():
    global w, h, ROUNDS, STEPS, FINE, KEEP
    p = argparse.ArgumentParser(description="The battle as single pictures, 25 a second. Pictures that are there already are not made again, so a stopped film goes on where it was.")
    p.add_argument("out", help="folder for the pictures"); p.add_argument("--first", type=int, default=75); p.add_argument("--last", type=int, default=485)
    p.add_argument("--every", type=int, default=1, help="only every so many-th picture"); p.add_argument("--still", type=int, metavar="N", help="only picture N")
    p.add_argument("--draft", action="store_true", help="small and grainy, with coarse smoke: 640x360, 4 rounds"); p.add_argument("--size", default="1920x1080"); p.add_argument("--rounds", type=int, default=16, help="rays for each pixel")
    p.add_argument("--keep", metavar="FILE", help="keep the built scene in this file (700 MB) and take it from there next time; delete it when you change a shape"); a = p.parse_args()
    w, h = map(int, ("640x360" if a.draft else a.size).split("x")); ROUNDS, STEPS, FINE, KEEP = (4, 20, 2.0, a.keep) if a.draft else (a.rounds, 40, 1.0, a.keep)
    first, last = (a.still, a.still) if a.still is not None else (a.first, a.last)
    with Behind(finish, workers=2) as behind: film(a.out, first, last + 1, a.every, behind)
    if a.still is None and a.every == 1: print(f"As a video: ffmpeg -framerate {FPS} -start_number {first} -i {Path(a.out) / '%05d.png'} -c:v libx264 -preset slow -crf 14 -pix_fmt yuv420p battle.mp4")


if __name__ == "__main__":
    main()
