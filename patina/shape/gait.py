"""Ready-made motions for machines: walking on two legs along a path, and the recoil of a gun. Both are functions of the time, for the pose(t) of a Rig. The method: ``patina guide motion``."""

from __future__ import annotations

import math

import numpy as np

from patina.shape.joints import MIRROR, Joints
from patina.shape.motion import ease, shift, turn
from patina.shape.net import ShapeError

HZ = 120                                                 # moments a second that the smooth paths are worked out at


def _soft(a: np.ndarray, s: float) -> np.ndarray:
    """Smoothed with a bell curve of s seconds."""
    n = int(4 * s * HZ) + 1
    k = np.exp(-0.5 * (np.arange(-n, n + 1) / (s * HZ)) ** 2)
    return np.convolve(np.pad(a, n, mode="edge"), k / k.sum(), mode="valid")


def recoil(shots, back: float = 1.0, rise: float = 0.05, home: float = 5.5):
    """f(t) -> how far a barrel is pushed back: to `back` within `rise` seconds of every shot, and home again, slower. shots: their times. The machine gives way too: turn its
    hull back by a degree or so with recoil(shots, 1.0, home=3)."""
    def f(t: float) -> float:
        d = [t - s for s in shots if t > s]
        return back * max((x / rise if x < rise else math.exp(-(x - rise) * home) for x in d), default=0.0)
    return f


class Walk:
    """Walks a two-legged machine. The feet decide and the body follows: a foot that carries stands still on the ground, heel first and off over the toes; the body runs evenly along the path, leans over the
    foot that carries and sinks a little at each contact.

    joints: with the legs "_l" and "_r" (Joints.mirror). foot: the last link of the left leg that turns with the sole, "foot_l". stands: where its hinge is when the machine stands, (x, y, height above the
    ground). heel, toe: (y, z) of the two edges it rolls over, in the frame of that link (toe: the hinge of the toes when they bend; then toes= is that joint, "toe_l"). body: height of the "root" when walking.
    path: the steps, each (metres, degrees to the left), the right foot first; at the end it closes its feet. start: seconds before the first step. slow: 1 = as slow as its weight makes a machine of this
    size; less is quicker. wide: of its feet when walking, of those when standing. lift: metres that a foot comes up.

    pose(t) -> all that Rig needs for root and legs; add arms and hull to it. end: when it stands again. swing(t): metres by which the left foot is before the right: arms follow it, later: -4 * swing(t - 0.1).
    jolt(t): 1 falling to 0 after each contact, to and fro, for all that shakes."""

    def __init__(self, joints: Joints, foot: str, stands, heel, toe, body: float, path, toes: str | None = None, start: float = 0.5, slow: float = 1.0, wide: float = 1.0, lift: float | None = None):
        if not foot.endswith("_l") or foot[:-2] + "_r" not in joints.all:
            raise ShapeError(f"Walk: foot is the link of the left foot, its name ends with '_l' and there is a '_r' too (Joints.mirror); not '{foot}'")
        x, y, z = map(float, stands)
        if not path or body <= z:
            raise ShapeError("Walk: it needs a path of one step or more, and a body above its ankles")
        self.joints, self.foot, self.toes, self.z = joints, foot[:-2], toes and toes[:-2], z
        self.heel, self.toe = np.array([0, *heel], float), np.array([0, *toe], float)
        leg = body - z
        self.T = T = math.sqrt(leg / 3.5) * slow                                        # a pendulum twice as long takes 1.4 times as long
        self.L, self.lift = leg / 3.5, 0.2 * leg / 3.5 if lift is None else lift
        self.every, self.air, self.roll, self.flat = 1.3 * T, 1.0 * T, 0.62 * T, 0.24 * T
        # where each foot goes, and when
        steps, c, h = [], np.zeros(2), 0.0
        for i, (go, bend) in enumerate([*path, (0.0, 0.0)]):
            h += bend / 2
            c = c + go * turn(h, "z")[:2, :3] @ (0, -1, 0)
            h += bend / 2
            s = "rl"[i % 2]
            k = (1 if s == "l" else -1) * x * (wide if i < len(path) - 1 else 1)
            steps.append((s, start + i * self.every, start + i * self.every + self.air, (*(c + turn(h, "z")[:2, :3] @ (k, y, 0)), h)))
        self.steps, self.start = steps, {"l": (x, y, 0.0), "r": (-x, y, 0.0)}
        self.end = steps[-1][2] + 1.2 * T
        # the body, worked out once over the whole time
        self.t = np.arange(int((self.end + 1) * HZ) + 1) / HZ
        f = {s: [self._foot(s, t) for t in self.t] for s in "lr"}
        at_ = {s: np.array([q[0] for q in f[s]]) for s in "lr"}
        on = {s: np.array([q[2] for q in f[s]]) for s in "lr"}
        self.turned = _soft(np.mean([[q[3] for q in f[s]] for s in "lr"], 0), 0.30 * T)
        a = np.radians(self.turned)
        right, behind = np.stack([np.cos(a), np.sin(a)], 1), np.stack([-np.sin(a), np.cos(a)], 1)
        share = np.clip((on["l"] + 0.02) / (on["l"] + on["r"] + 0.04), 0, 1)
        lead = int(0.16 * T * HZ)                                                       # the weight goes over before the other foot comes up
        side = np.r_[(2 * share - 1)[lead:], np.zeros(lead)] * 0.14 * x * wide
        mid = (at_["l"][:, :2] + at_["r"][:, :2]) / 2
        way = np.stack([_soft(mid[:, i], 0.34 * T) for i in (0, 1)], 1) - behind * y
        self.xy = way + right * _soft(side, 0.24 * T)[:, None]
        walks = _soft(((self.t > start - 0.5 * T) & (self.t < steps[-1][2])).astype(float), 0.3 * T)
        self.shake = np.zeros(len(self.t))
        for *_, down, _ in steps:
            d = np.clip(self.t - down, 0, None) / T
            self.shake -= np.exp(-d * 3.4) * np.sin(d * 8.0) * (d > 0)
        self.up = body + _soft(self.shake, 0.03 * T) * 0.055 * self.L
        self.leans = -0.8 * _soft(2 * share - 1, 0.22 * T) * walks
        pace = np.hypot(*np.gradient(way, 1 / HZ, axis=0).T)
        self.nods = 1.6 * _soft(pace, 0.25 * T) / max(pace.max(), 1e-9) - 0.5 * self.shake * walks
        self.apart = -_soft(((at_["l"] - at_["r"])[:, :2] * behind).sum(1), 0.18 * T) * walks

    def _foot(self, s: str, t: float) -> tuple[np.ndarray, float, float, float, float]:
        """Place of the hinge, pitch, share of the weight, heading, and how far the toes are bent."""
        here, flat = self.start[s], np.array([0, 0, self.z])
        for who, t1, t2, to in self.steps:
            if who != s:
                continue
            far = min(1.0, math.dist(here[:2], to[:2]) / (2.5 * self.L))
            t0, t3, up, down = t1 - self.roll, t2 + self.flat, 20.0 * far, -7.0 * far
            if t < t0:
                break
            a0, a1 = np.array([*here[:2], 0]) + flat, np.array([*to[:2], 0]) + flat
            over = lambda p, base, h, edge: base + turn(h, "z")[:3, :3] @ (edge - turn(p)[:3, :3] @ edge)  # noqa: E731
            if t < t1:
                u = (t - t0) / (t1 - t0)
                p = up * u * u
                return over(p, a0, here[2], self.toe), p, 1 - 0.7 * u, here[2], -p
            if t < t2:
                u = (t - t1) / (t2 - t1)
                A, B = over(up, a0, here[2], self.toe), over(down, a1, to[2], self.heel)
                q = A + (B - A) * ease(u, (0, 0), (1, 1))
                q[2] += (0.8 + 0.35 * far) * self.lift * math.sin(math.pi * u**0.85) ** 1.5
                return q, ease(u, (0, up), (0.5, 6 * far), (0.95, down)), 0.0, here[2] + (to[2] - here[2]) * ease(u, (0.1, 0), (0.9, 1)), -up * (1 - ease(u, (0, 0), (0.5, 1)))
            if t < t3:
                v = ease(t, (t2, 0), (t3, 1))
                return over(down * (1 - v), a1, to[2], self.heel), down * (1 - v), v, to[2], 0.0
            here = to
        return np.array([*here[:2], 0]) + flat, 0.0, 1.0, here[2], 0.0

    def _now(self, t: float, a: np.ndarray) -> float:
        return float(np.interp(t, self.t, a))

    def swing(self, t: float) -> float:
        return self._now(t, self.apart)

    def jolt(self, t: float) -> float:
        return self._now(t, self.shake)

    def root(self, t: float) -> np.ndarray:
        """The matrix of the body."""
        g = self._now
        return shift(g(t, self.xy[:, 0]), g(t, self.xy[:, 1]), g(t, self.up)) @ turn(g(t, self.turned), "z") @ turn(g(t, self.leans), "y") @ turn(g(t, self.nods))

    def pose(self, t: float) -> dict:
        out = {"root": self.root(t)}
        for s in "lr":
            p, pitch, _, heading, bent = self._foot(s, t)
            goal = shift(*p) @ turn(heading, "z") @ turn(pitch)
            try:
                out |= self.joints.reach(f"{self.foot}_{s}", goal @ MIRROR if s == "r" else goal, {"root": out["root"]})
            except ShapeError as e:
                raise ShapeError(f"Walk, at {t:.2f} s: {e}. Shorter steps, a smaller bend, less lift, or another height of the body (higher when a knee is bent too far, lower when a leg is too short)") from None
            if self.toes:
                lo, hi = self.joints.range[f"{self.toes}_{s}"]
                out[f"{self.toes}_{s}"] = min(max(bent, lo), hi)
        return out


__all__ = ["Walk", "recoil"]
