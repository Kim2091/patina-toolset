"""The joints of a machine as a list: from it come the matrix of every link, the mirrored side, the limits, the size of each cylinder, and the angles that put a foot or a hand in its place. The method: ``patina guide motion``."""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, replace

import numpy as np

from patina.shape.motion import at, limits, shift, turn
from patina.shape.net import Part, ShapeError

MIRROR = np.diag([-1.0, 1.0, 1.0, 1.0])


def _side(name: str) -> tuple[str, str]:
    """("thigh", "_l") of "thigh_l"; the second is empty for what stands in the middle."""
    return (name[:-2], name[-2:]) if name.endswith(("_l", "_r")) else (name, "")


def _half(cylinder: str, what: str) -> str:
    head, side = _side(cylinder)
    return f"{head}_{what}{side}"


@dataclass(frozen=True)
class Joint:
    name: str
    on: str | None
    at: tuple
    axis: str
    range: tuple
    slide: bool
    parts: tuple
    follows: tuple | None = None
    mirrored: bool = False

    def matrix(self, v: float) -> np.ndarray:
        """In the frame of the link it sits on."""
        s, a = (-1 if self.axis[0] == "-" else 1), self.axis[-1]
        M = shift(*self.at) @ (shift(**{a: s * v}) if self.slide else turn(s * v, a))
        return MIRROR @ M if self.mirrored else M


@dataclass(frozen=True)
class Cylinder:
    a: tuple
    b: tuple
    pin: tuple
    closed: float
    stroke: float
    lever: float


@dataclass(frozen=True)
class Hose:
    a: tuple
    b: tuple
    length: float
    sleeve: float = 0.0


def _bow(A, B, a, b, long: float, n: int = 48) -> np.ndarray:
    """A line of that length from A to B, leaving along a and arriving along b (unit, both away from their fittings): it bows out as far as its length asks for."""
    u = np.linspace(0, 1, n)[:, None]
    ends, out, back = A + (B - A) * (u * u * (3 - 2 * u)), a * (u * (1 - u) ** 2), b * (u * u * (1 - u))
    lo, hi = 0.0, 6 * long
    for _ in range(24):
        k = (lo + hi) / 2
        lo, hi = (k, hi) if np.linalg.norm(np.diff(ends + k * (out + back), axis=0), axis=1).sum() < long else (lo, k)
    return ends + lo * (out + back)


class Joints:
    """joint() for every link, from the ground up; then cylinder() and hose(), then mirror(). A pose is {joint: degrees, or metres when it slides}, what it leaves out stands at 0 or at the nearest end of its range.
    "root" in a pose: the matrix of everything."""

    def __init__(self):
        self.all: dict[str, Joint] = {}
        self.cylinders: dict[str, Cylinder] = {}
        self.hoses: dict[str, Hose] = {}

    def joint(self, name: str, on: str | None = None, at=(0, 0, 0), axis: str = "x", range=(0, 0), slide: bool = False, parts=(), follows: tuple | None = None) -> None:  # noqa: A002
        """A link and the hinge it turns about. on: the link that carries it (None: the ground); at: the hinge in the frame of that link, and the origin of this one; axis: "x", "y", "z", or "-x" to turn the
        other way; range: lowest and highest, in degrees or, with slide=True, metres along the axis. parts: first words of the names of its parts, when they do not begin with the name of the link.
        follows: (joint, how much) for what has no will of its own: a gear of 12 teeth that runs on a ring of 60 turns by ("yaw", -5); at rest it stands as it was drawn."""
        if name in self.all or name in self.cylinders or name in self.hoses:
            raise ShapeError(f"Joints: there are two called '{name}'")
        if on is not None and on not in self.all:
            raise ShapeError(f"Joints: '{name}' sits on '{on}', which comes later or not at all; there are: " + ", ".join(self.all))
        if axis.lstrip("-") not in ("x", "y", "z"):
            raise ShapeError(f"Joints: axis of '{name}' is '{axis}', not x, y or z")
        if range[0] > range[1]:
            raise ShapeError(f"Joints: the range of '{name}' begins above its end")
        if follows:
            if follows[0] not in self.all:
                raise ShapeError(f"Joints: '{name}' follows '{follows[0]}', which comes later or not at all")
            range = sorted(follows[1] * v for v in self.all[follows[0]].range)  # noqa: A001
        self.all[name] = Joint(name, on, tuple(map(float, at)), axis, tuple(map(float, range)), slide, tuple(parts), follows)

    def _up(self, name: str) -> list[str]:
        """From the ground to this link."""
        out = []
        while name is not None:
            out.append(name)
            name = self.all[name].on
        return out[::-1]

    def _value(self, pose: dict, name: str) -> float:
        if f := self.all[name].follows:
            return f[1] * self._value(pose, f[0])
        lo, hi = self.all[name].range
        return float(pose[name]) if name in pose else min(max(0.0, lo), hi)

    def _links(self, pose: dict, names=None) -> dict[str, np.ndarray]:
        M: dict = {}
        root = pose.get("root", np.eye(4))
        for n in names or self.all:
            j = self.all[n]
            M[n] = (root if j.on is None else M[j.on]) @ j.matrix(self._value(pose, n))
        return M

    def frames(self, pose: dict) -> dict[str, np.ndarray]:
        """The matrix of every link into the world, for Rig; a cylinder "lift_l" gives two, "lift_barrel_l" and "lift_rod_l", each at its own eye with z along the rod and x along the pin; a hose gives
        (matrix, line), its middle line in the frame of the link where it begins."""
        if wrong := [k for k in pose if k != "root" and k not in self.all]:
            raise ShapeError("Joints: no joint called " + ", ".join(wrong) + "; there are: " + ", ".join(self.all))
        M = self._halves(self._links(pose), self.cylinders)
        out: dict = dict(M)
        for k, h in self.hoses.items():
            A, B = M[h.a[0]], M[h.b[0]]
            back = np.linalg.inv(A) @ B                                                   # in the frame of its beginning, so that it never twists when the machine turns
            out[k] = A, _bow(np.array(h.a[1]), at(back, h.b[1]), np.array(h.a[2]), back[:3, :3] @ h.b[2], h.length)
            if h.sleeve:
                line = out[k][1]
                out[k] = A, np.concatenate([line[:1] - np.array(h.a[2]) * h.sleeve, line, line[-1:] - back[:3, :3] @ h.b[2] * h.sleeve])
        return out

    def _halves(self, M: dict, names) -> dict:
        """The same with the two halves of these cylinders."""
        for k in names:
            c = self.cylinders[k]
            A, B = at(M[c.a[0]], c.a[1]), at(M[c.b[0]], c.b[1])
            z, R = (B - A) / np.linalg.norm(B - A), M[c.a[0]][:3, :3]
            x = R @ np.asarray(c.pin, float)
            x = x - z * (x @ z)
            x /= np.linalg.norm(x)
            for what, o in (("barrel", A), ("rod", B)):
                F = np.eye(4)
                F[:3] = np.stack([x, np.cross(z, x) * np.sign(np.linalg.det(R)), z, o], 1)
                M[_half(k, what)] = F
        return M

    def _on(self, link: str) -> tuple[list[str], list[str]]:
        """The joints that move a link, and the cylinder it is half of."""
        for k, c in self.cylinders.items():
            if link in (_half(k, "barrel"), _half(k, "rod")):
                return self._up(c.a[0]) + self._up(c.b[0]), [k]
        if link not in self.all:
            raise ShapeError(f"Joints: no link is called '{link}'")
        return self._up(link), []

    def _length(self, pose: dict, c: Cylinder | Hose) -> float:
        (a, i), (b, j) = self._on(c.a[0]), self._on(c.b[0])
        M = self._halves(self._links(pose, dict.fromkeys(a + b)), i + j)
        return float(np.linalg.norm(at(M[c.a[0]], c.a[1]) - at(M[c.b[0]], c.b[1])))

    def cylinder(self, name: str, a: tuple, b: tuple, room: float, pin=(1, 0, 0), spare: float = 0.02) -> Cylinder:
        """A hydraulic cylinder between two links. a, b: (link, place of the eye in its frame), the barrel sits at a. room: metres that its length run in must have beyond its stroke, for both eyes, the
        piston and the gland: about 5 times its bore (inside radius), and 7 times the radius of its pins. Its length run in and its stroke follow from the ranges of all joints between the two, with `spare` at each end. Gives (.closed, .stroke, .lever): lever
        is the shortest distance of its line from the axis of a joint between, in metres; the force at the joint is as weak as that. An error when the stroke does not fit, or when it cannot hold the joint."""
        c = Cylinder((a[0], tuple(map(float, a[1]))), (b[0], tuple(map(float, b[1]))), tuple(pin), 0.0, 0.0, 0.0)
        between, sweep, L = self._lengths(name, c)
        # the change of length for a turn of one is the distance of the line from the axis; where that changes its sign, the cylinder pushes the joint neither way
        slope = [np.gradient(L, (s[1] - s[0]) * (1.0 if self.all[k].slide else math.pi / 180), axis=i) for i, (k, s) in enumerate(zip(between, sweep))]
        k = int(np.argmax([np.abs(q).mean() for q in slope]))
        main = slope[k]
        if main.min() < 0 < main.max():
            raise ShapeError(f"cylinder '{name}': its line crosses the axis of '{between[k]}' within the range, there it cannot move the joint; put an eye farther from the axis")
        closed, stroke = float(L.min()) - spare, float(np.ptp(L)) + 2 * spare
        if closed < stroke + room:
            raise ShapeError(f"cylinder '{name}': run in it is {closed:.3f} m long, but its stroke of {stroke:.3f} m and the room of {room:.3f} m need {stroke + room:.3f}; move the eyes apart or nearer to the axis")
        c = self.cylinders[name] = replace(c, closed=closed, stroke=stroke, lever=float(np.abs(main).min()))
        return c

    def _between(self, name: str, c: Cylinder | Hose) -> tuple[list[str], list[np.ndarray]]:
        """The joints between its two ends, and values all over their ranges."""
        ways = []
        for e in (c.a, c.b):
            k = self._on(e[0])[1]
            ways += [self._up(x[0]) for x in (self.cylinders[k[0]].a, self.cylinders[k[0]].b)] if k else [self._up(e[0])]
        between = [n for n in self.all if 0 < sum(n in w for w in ways) < len(ways) and self.all[n].range[0] < self.all[n].range[1] and not self.all[n].follows]
        if not between:
            raise ShapeError(f"Joints: '{name}': nothing moves between '{c.a[0]}' and '{c.b[0]}'")
        n = {1: 41, 2: 15, 3: 9}.get(len(between), 5)
        return between, [np.linspace(*self.all[k].range, n) for k in between]

    def _lengths(self, name: str, c: Cylinder | Hose) -> tuple[list[str], list[np.ndarray], np.ndarray]:
        """The same, and its length at each combination of them."""
        between, sweep = self._between(name, c)
        return between, sweep, np.array([self._length(dict(zip(between, v)), c) for v in itertools.product(*sweep)]).reshape([len(s) for s in sweep])

    def hose(self, name: str, a: tuple, b: tuple, length: float | None = None, sleeve: float = 0.0) -> float:
        """A hose or cable between two links, made of rubber: it keeps its length and bows out when its ends come together. a, b: (link, place of the fitting, direction in which the hose leaves it), in the
        frame of that link; a cylinder has two, "lift_barrel_l" and "lift_rod_l". length: metres (None: a tenth more than the farthest that its ends get apart). sleeve: metres at both ends that stay straight, inside of the
        metal fitting. Gives its length. Draw it at rest: M, line = J.frames(rest)[name];
        m.add(name, tube(line, 0.02).put(M)). check() names it when its ends get too far apart."""
        if name in self.all or name in self.cylinders or name in self.hoses:
            raise ShapeError(f"Joints: there are two called '{name}'")
        end = lambda e: (e[0], tuple(map(float, e[1])), tuple(np.asarray(e[2], float) / np.linalg.norm(e[2])))  # noqa: E731
        a, b = end(a), end(b)
        a, b = ((e[0], tuple(np.add(e[1], np.multiply(e[2], sleeve)).tolist()), e[2]) for e in (a, b))     # the soft part lies between the mouths of the sleeves
        h = Hose(a, b, 0.0, sleeve)
        length = length or 2 * sleeve + 1.1 * float(self._lengths(name, h)[2].max())
        if length <= 2 * sleeve:
            raise ShapeError(f"hose '{name}': {length:.3f} m is not longer than its two sleeves")
        self.hoses[name] = replace(h, length=length - 2 * sleeve)
        return length

    def mirror(self, one: str = "_l") -> None:
        """Every joint and cylinder whose name ends with "_l" once more on the other side (x against -x), ending with "_r"; one="_r": the other way round. The same angle is the same movement seen in a mirror."""
        if one not in ("_l", "_r"):
            raise ShapeError(f"Joints: a side is '_l' or '_r', not '{one}'")
        name = lambda n: n[:-2] + ("_r" if one == "_l" else "_l") if n is not None and n.endswith(one) else n  # noqa: E731
        side = [j for j in self.all.values() if j.name.endswith(one)]
        if not side:
            raise ShapeError(f"Joints: no name ends with '{one}'")
        for j in side:
            self.all[name(j.name)] = replace(j, name=name(j.name), on=name(j.on), mirrored=name(j.on) == j.on, parts=tuple(map(name, j.parts)), follows=j.follows and (name(j.follows[0]), j.follows[1]))
        for kind in (self.cylinders, self.hoses):
            for k, c in list(kind.items()):
                if not k.endswith(one):
                    continue
                ends = [(name(e[0]), e[1] if name(e[0]) != e[0] else tuple(np.multiply(e[1], (-1, 1, 1)).tolist()), *([e[2] if name(e[0]) != e[0] else tuple(np.multiply(e[2], (-1, 1, 1)).tolist())] if len(e) > 2 else []))
                        for e in (c.a, c.b)]                                              # an end on a link in the middle goes to its other side
                kind[name(k)] = replace(c, a=ends[0], b=ends[1])

    def mirrored(self, pose: dict) -> dict:
        """The same pose seen in a mirror: left does what right did. Without its root."""
        other = lambda n: n[:-2] + {"_l": "_r", "_r": "_l"}.get(n[-2:], n[-2:])  # noqa: E731
        return {other(k): v if other(k) != k or (self.all[k].axis[-1] == "x") != self.all[k].slide else -v for k, v in pose.items() if k != "root"}

    def link(self, part: str, stuff: str = "") -> str:
        """The link of a part, by its name: the longest beginning that fits, on the same side: `thigh_plate_l` goes with `thigh_l`, snow with what it lies on."""
        part = part.removeprefix("snow_")
        best, long = None, 0
        for l, words in [(j.name, (j.name, *j.parts)) for j in self.all.values()] + [(h, (h,)) for k in self.cylinders for h in (_half(k, "barrel"), _half(k, "rod"))] + [(k, (k,)) for k in self.hoses]:  # noqa: E741
            for w in words:
                head, end = _side(w)
                if (part == w or part.startswith(head + "_") and part.endswith(end) or part == head and not end) and len(w) > long:
                    best, long = l, len(w)
        if best is None:
            raise ShapeError(f"Joints: no link for the part '{part}'; begin its name with that of its link, or name it in parts= of the joint")
        return best

    def values(self, pose: dict) -> dict[str, float]:
        """Every joint of a pose, how far each cylinder is run out (0 to 1), and how far each hose is stretched (1: straight)."""
        return {k: self._value(pose, k) for k in self.all} | {k: (self._length(pose, c) - c.closed) / c.stroke for k, c in self.cylinders.items()} | {k: self._length(pose, h) / h.length for k, h in self.hoses.items()}

    @property
    def range(self) -> dict[str, tuple]:
        return {k: j.range for k, j in self.all.items()} | {k: (0.0, 1.0) for k in self.cylinders} | {k: (0.0, 0.97) for k in self.hoses}

    def check(self, pose, times) -> dict:
        """What limits() says about pose(t): only those that leave their range, {name: (lowest, highest, at how many moments, the worst moment)}. Empty: all is well."""
        return {k: v for k, v in limits(lambda t: self.values(pose(t)), self.range, times).items() if v[2]}

    def reach(self, link: str, goal, start: dict | None = None, off: float = 1e-4) -> dict:
        """The pose in which a link stands at `goal`: a 4x4 matrix (place and turn, six joints or more on the way) or three numbers (only the place of its hinge). Only joints that `start` does not name are moved,
        and none leaves its range. start: the rest of the pose, with its "root". off: metres, or radians, that it may miss. An error when it is out of reach."""
        if link not in self.all:
            raise ShapeError(f"reach: no link called '{link}'")
        given, names, goal = dict(start or {}), self._up(link), np.asarray(goal, float)
        whole = goal.shape == (4, 4)
        free = [n for n in names if n not in given and not self.all[n].follows and self.all[n].range[0] < self.all[n].range[1]]
        if not free:
            raise ShapeError(f"reach: nothing on the way to '{link}' may move")
        unit = np.array([1.0 if self.all[n].slide else math.pi / 180 for n in free])
        lo, hi = np.array([self.all[n].range for n in free]).T * unit
        best = (np.inf, None)
        for share in (0.5, 0.25, 0.75, 0.05, 0.95):
            q, damp, was = lo + (hi - lo) * share, 1e-3, None
            for _ in range(60):
                e, J = self._miss(given | dict(zip(free, q / unit)), names, free, goal, whole)
                n = float(np.linalg.norm(e))
                if was is not None and n >= was[0]:                                       # worse than before: a shorter step from there
                    damp *= 8
                    if damp > 1e6:
                        break
                    n, q, e, J = was
                else:
                    damp = max(damp / 6, 1e-9)
                    was = (n, q, e, J)
                if n < best[0]:
                    best = (n, q)
                if n < off * 1e-3:
                    break
                stuck = ((q <= lo) & (J.T @ e < 0)) | ((q >= hi) & (J.T @ e > 0))         # at the end of its range, and it wants to go on
                K = J * ~stuck
                q = np.clip(q + np.linalg.solve(K.T @ K + damp * np.eye(len(q)), K.T @ e), lo, hi)
            if best[0] < off:
                return given | {n: float(v) for n, v in zip(free, best[1] / unit)}
        end = [n for n, v, a, b in zip(free, best[1], lo, hi) if v - a < 1e-6 or b - v < 1e-6]
        raise ShapeError(f"reach: '{link}' misses its place by {best[0]:.3f} (metres and radians together)" + (", at the end of their range: " + ", ".join(end) if end else ""))

    def _miss(self, pose, names, free, goal, whole) -> tuple[np.ndarray, np.ndarray]:
        """What is missing to the goal, and how each joint changes the place and the turn."""
        M = self._links(pose, names)
        F = M[names[-1]]
        J = np.zeros((6, len(free)))
        for i, n in enumerate(free):
            j, R = self.all[n], M[n][:3, :3]
            a = R[:, "xyz".index(j.axis[-1])] * (-1 if j.axis[0] == "-" else 1)
            if j.slide:
                J[:3, i] = a
            else:
                a = a * np.sign(np.linalg.det(R))
                J[:3, i], J[3:, i] = np.cross(a, F[:3, 3] - M[n][:3, 3]), a
        if not whole:
            return goal - F[:3, 3], J[:3]
        D = goal[:3, :3] @ F[:3, :3].T
        w = np.array([D[2, 1] - D[1, 2], D[0, 2] - D[2, 0], D[1, 0] - D[0, 1]])
        s, c = np.linalg.norm(w) / 2, (np.trace(D) - 1) / 2
        w = w / (2 * s) * math.atan2(s, c) if s > 1e-9 else w / 2
        return np.r_[goal[:3, 3] - F[:3, 3], w], J


def ram(bore: float, closed: float, stroke: float, pin: float | None = None, stuff: str = "paint", rod: str = "steel") -> tuple[Part, Part]:
    """A hydraulic cylinder as two rigid parts, (barrel, rod), each with the middle of its eye as the origin and z along the rod: for the frames "_barrel" and "_rod" of Joints. bore: inside radius;
    closed, stroke: what Joints.cylinder() gave; pin: radius of the hole in its eyes (None: 0.55 of bore)."""
    from patina.shape.solids import turned

    pin = pin or bore * 0.55
    eye, out, r = pin * 1.75, bore * 1.24, bore * 0.62
    foot, gland = eye * 1.9, closed - eye * 1.9                                          # a neck on both sides, thinner than the eye is wide: room for the ears that hold it
    long = closed - foot - bore * 0.9                                                    # the rod from its eye to the piston, run in
    if gland - foot - bore * 1.1 < stroke + bore * 0.5:
        raise ShapeError(f"ram: a stroke of {stroke:.3f} m does not fit into {closed:.3f} m with a bore of {bore:.3f}; Joints.cylinder(room=) says how much is needed")
    ring = lambda: turned([(pin, -bore * 0.7), (eye, -bore * 0.7), (eye, bore * 0.7), (pin, bore * 0.7)], closed=True, round=bore * 0.06).turn(90, "y")  # noqa: E731
    tube_ = turned([(0, eye * 0.8), (bore * 0.66, eye * 0.8), (bore * 0.66, foot), (out * 0.85, foot), (out, foot + out * 0.15), (out, gland - bore * 0.9), (out * 1.1, gland - bore * 0.85), (out * 1.1, gland), (r * 1.02, gland),
                    (r * 1.02, gland - bore * 0.2), (bore, gland - bore * 0.2), (bore, foot + bore * 0.4), (0, foot + bore * 0.4)])
    staff = turned([(0, -long), (bore * 0.98, -long), (bore * 0.98, -long + bore * 0.5), (r, -long + bore * 0.5), (r, -eye * 0.8), (0, -eye * 0.8)])
    return ring().of(stuff) + tube_.of(stuff), ring().of(rod) + staff.of(rod)


__all__ = ["Joints", "ram"]
