"""The left shoulder armour after the hit: the plate torn open between two ribs, the rib behind it bent, a dent in the drum, soot, and the scraps that flew off."""
import march  # noqa: F401
import numpy as np
from dataclasses import replace
from field_lib import fbm, smooth
from patina.shape import *
from patina.shape.cross import pieces_of
from rig import arm_frames, STAND

M0 = STAND.torso @ arm_frames(STAND.arm["l"])[0]                  # the armour's own frame, where the walker stands as built
WAY = np.array((-0.30, 0.94, -0.16))                              # how the shell comes, in that frame
N = np.array((1, -1, 0.5)) / 1.5
AT = np.array((0.60, -0.70, 0.20))                                # on the slanting plate in front
HOLE, WIDE, DEEP = 0.36, 0.76, 0.18


def apart(part):
    """The closed bodies of a part, the biggest first."""
    P, T, o = [], [], 0
    for n in part.nets: P.append(n.P); T.append(n.T + o); o += len(n.P)
    k, out, a = pieces_of(np.concatenate(P), np.concatenate(T)), {}, 0
    for n in part.nets:
        kk = k[a:a + len(n.T)]; a += len(n.T)
        for q in np.unique(kk):
            t = n.T[kk == q]; v, i = np.unique(t, return_inverse=True)
            out.setdefault(int(q), []).append(replace(n, P=n.P[v], N=n.N[v], T=i.reshape(t.shape), **{c: getattr(n, c)[v] for c in ("UV", "C") if getattr(n, c, None) is not None}))
    return sorted((Part(v) for v in out.values()), key=lambda p: -np.ptp(np.concatenate([n.P for n in p.nets]), 0).prod() - 1e-9)


def flat(P):
    """How far from the middle of the hit, measured along the plate."""
    q = P - AT; return np.linalg.norm(q - np.outer(q @ N, N), axis=1)


def sunk(p, k=1.0):
    """What is fastened to the plate goes in with it."""
    from patina.shape.press import move
    return move(p, lambda P: P + (k * DEEP * np.clip(1 - (flat(P) / WIDE) ** 2, 0, 1) ** 2)[:, None] * WAY)


def torn(whole):
    """whole: the armour in its own frame, already painted."""
    out, done = Part(), 0
    for p in apart(whole):
        X = np.concatenate([n.P for n in p.nets]); span = np.ptp(X, 0); r = flat(X); near = abs((X - AT) @ N) < .3
        if span.max() > 1.0 and not done:
            p, done = hit(p, AT, WAY, WIDE, DEEP, hole=HOLE, tongues=8, stuff="steel_torn", seed=5), 1
        elif (r[near] < HOLE * 1.08).any() if near.any() else False:
            if span.max() < .3: continue                                                              # a bolt that sat there is gone
            tool = turned([(0, -1), (HOLE * 1.0, -1), (HOLE * 1.0, 1), (0, 1)], n=24).on(place(AT, N)).of("steel_torn")
            p = sunk(carve(p, tool))
        elif near.any() and (r[near] < WIDE).any(): p = sunk(p)
        out += p
    return out


def scraps():
    """What was in the hole: seven pieces of the plate, each about its own middle."""
    g, out = np.random.default_rng(3), []
    for i in range(9):
        n = int(g.integers(4, 7)); a = np.sort(g.uniform(0, 2 * np.pi, n)) if i > 1 else np.arange(5) * 2 * np.pi / 5; a = (np.arange(len(a)) + g.uniform(-.3, .3, len(a))) * 2 * np.pi / len(a); s = (0.11, .09, .08, .07, .06, .055, .05, .04, .035)[i]
        ring = np.stack([np.cos(a) * s * g.uniform(.7, 1.5), np.sin(a) * s * g.uniform(.6, 1.1)], 1) * g.uniform(.75, 1.15, (len(a), 1))
        out.append(plate(ring, 0.05 if i < 6 else .025, 0.003).of("steel_torn" if i % 3 == 2 else "paint_a"))
    return out


def build():
    from body import arm_armour, upper_arm
    m = Model(); m.stuff("paint_a", "#b59a6e", .6); m.stuff("paint_b", "#6b5a40", .6); m.stuff("steel_torn", "#4d4945", .5, 1); m.stuff("soot_thin", "#6a5b45", .8); m.stuff("soot_thick", "#1f1c19", .9); m.stuff("frame", "#3a3a3a", .5, 1); m.stuff("steel", "#77777a", .4, 1); m.stuff("steel_worn", "#77777a", .4, 1)
    for k in {n.stuff for n in (arm_armour() + upper_arm()).nets} - {"paint_a", "paint_b", "frame", "steel", "steel_worn"}: m.stuff(k, "#55504a", .5, .5)
    w = arm_armour()
    for p in apart(w)[:6]: print({n.stuff for n in p.nets}, np.round(np.ptp(np.concatenate([n.P for n in p.nets]), 0), 2), sum(len(n.T) for n in p.nets))
    m.add("armour", torn(w)); m.add("upper", upper_arm()); 
    for i, s in enumerate(scraps()): m.add(f"scrap_{i}", s.move(-.8 + .22 * i, -1.2, -.8))
    return m
