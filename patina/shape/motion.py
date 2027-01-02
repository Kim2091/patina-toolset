"""A shape that moves: rigid links turned by matrices, hoses bent along their line, whatever else changes drawn anew for each moment; its limits, its collisions and a film, grey or finished. The method: ``patina guide motion``."""

from __future__ import annotations

import math
import subprocess
from dataclasses import replace
from pathlib import Path

import numpy as np

from patina.shape.net import Part, ShapeError


def shift(x: float = 0.0, y: float = 0.0, z: float = 0.0) -> np.ndarray:
    M = np.eye(4)
    M[:3, 3] = x, y, z
    return M


def turn(degrees: float, axis: str = "x") -> np.ndarray:
    a, i = math.radians(degrees), "xyz".index(axis)
    j, k, M = (i + 1) % 3, (i + 2) % 3, np.eye(4)
    M[j, j] = M[k, k] = math.cos(a)
    M[k, j], M[j, k] = math.sin(a), -math.sin(a)
    return M


def at(M, p) -> np.ndarray:
    """Places p (.., 3) of a link in the world."""
    return np.asarray(p, float) @ M[:3, :3].T + M[:3, 3]


def ease(t: float, *keys: tuple[float, float]) -> float:
    """The value at t through (time, value) keys; at rest at each of them, without a jerk."""
    v = keys[0][1]
    for (a, x), (b, y) in zip(keys, keys[1:]):
        u = min(max((t - a) / (b - a), 0.0), 1.0)
        v += (y - x) * u**3 * (10 - 15 * u + 6 * u * u)
    return v


def limits(values, ranges: dict, times) -> dict:
    """values(t) -> {joint or cylinder: value}. For each: (lowest, highest, how many moments lie outside its range, the worst moment). Give joints and cylinders names of their own."""
    seen: dict = {}
    for t in times:
        for k, v in values(float(t)).items():
            seen.setdefault(k, []).append((float(t), float(v)))
    if missing := [k for k in seen if k not in ranges]:
        raise ShapeError("limits: no range for " + ", ".join(missing))
    out = {}
    for k, l in seen.items():  # noqa: E741
        a, (lo, hi) = np.array(l), ranges[k]
        over = np.maximum(lo - a[:, 1], a[:, 1] - hi)
        out[k] = float(a[:, 1].min()), float(a[:, 1].max()), int((over > 1e-9).sum()), float(a[over.argmax(), 0])
    return out


FINE = 200                                               # places on a bent line


def along(line) -> tuple[np.ndarray, np.ndarray]:
    """FINE places spread evenly over a line, and at each a frame (columns: across, across, along) that is carried along it without twisting."""
    L = np.asarray(line, float)
    d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))])
    if not d[-1] > 0:
        raise ShapeError("Rig: a bent link needs a line of two or more places that are apart")
    s = np.linspace(0, d[-1], FINE)
    Q = np.stack([np.interp(s, d, L[:, i]) for i in range(3)], 1)
    Z = np.gradient(Q, axis=0)
    Z /= np.linalg.norm(Z, axis=1, keepdims=True)
    x = np.eye(3)[1 if abs(Z[0, 0]) > 0.75 else 0]
    X = []
    for z in Z:
        x = x - z * (x @ z)
        x = x / np.linalg.norm(x)
        X.append(x)
    X = np.array(X)
    return Q, np.stack([X, np.cross(Z, X), Z], 2)


class Bent:
    """What hangs on a line that changes its form: each corner keeps its place beside the line (share of its length, distance across)."""

    def __init__(self, line, P: np.ndarray, N: np.ndarray):
        Q, F = along(line)
        a, d = Q[:-1], np.diff(Q, axis=0)
        k, u = np.zeros(len(P), int), np.zeros(len(P))
        for i in range(0, len(P), 4096):
            p = P[i:i + 4096, None]
            w = np.clip(((p - a) * d).sum(2) / (d * d).sum(1), 0, 1)
            b = np.linalg.norm(a + w[..., None] * d - p, axis=2).argmin(1)
            k[i:i + 4096], u[i:i + 4096] = b, w[np.arange(len(b)), b]
        self.k, self.u = k, u
        o, R = self._at(Q, F)
        self.P, self.N = np.einsum("nji,nj->ni", R, P - o), np.einsum("nji,nj->ni", R, N)

    def _at(self, Q, F) -> tuple[np.ndarray, np.ndarray]:
        u = self.u[:, None]
        x, z = ((1 - u) * F[self.k][:, :, i] + u * F[self.k + 1][:, :, i] for i in (0, 2))
        z = z / np.linalg.norm(z, axis=1, keepdims=True)
        x = x - z * (x * z).sum(1, keepdims=True)
        x = x / np.linalg.norm(x, axis=1, keepdims=True)
        return (1 - u) * Q[self.k] + u * Q[self.k + 1], np.stack([x, np.cross(z, x), z], 2)

    def on(self, line) -> tuple[np.ndarray, np.ndarray]:
        o, R = self._at(*along(line))
        return np.einsum("nij,nj->ni", R, self.P) + o, np.einsum("nij,nj->ni", R, self.N)


def _placed(f) -> tuple[np.ndarray, np.ndarray | None]:
    return (np.asarray(f[0], float), np.asarray(f[1], float)) if isinstance(f, tuple) else (np.asarray(f, float), None)


def _write(path, picture: np.ndarray) -> None:
    from PIL import Image

    Image.fromarray(picture).save(path, compress_level=3)


class Rig:
    """model: a loaded shape (patina.shape.run.load) in its pose at the time ``rest``. frames(t) -> {link: 4x4 matrix into the world}, and for a link that bends (a hose, a cable) (matrix, line): the places
    of its middle line in the frame of that matrix. link(part name, stuff) -> the link it belongs to, or None for what is drawn anew. moving(t) -> Part: chains, gears at that time, in the world.
    joints: a patina.shape.joints.Joints; then frames(t) gives a pose, {joint: angle}, and the parts find their links by their names.
    skins: build it with the pictures of its worn stuffs at once. Otherwise that happens at the first model(skins=True) or film(skins=...), and the corners in ``sets`` are others from then on."""

    def __init__(self, model, frames, link=None, moving=None, rest: float = 0.0, joints=None, skins: bool = False):
        if joints is not None:                                            # frames(t) is then a pose, {joint: angle}
            pose, frames, link = frames, lambda t: joints.frames(pose(t)), link or joints.link
        self.joints = joints
        self.frames, self.moving, self.rest, self.link, self._model = frames, moving, rest, link, model
        self._take(skins)

    def _take(self, skins: bool) -> None:
        """Hangs the built model on its links. skins: with worn stuffs as they are finished; their pictures cut the surface into other pieces, so the corners are not those of the grey one."""
        link, self.built, self.skins = self.link, self._model.build(0, skins), skins
        self._closed = None
        self._last, self._made = None, []                                 # the moment before: what stands still since then is not worked out again
        M0, self.links, self.sets = {k: _placed(f) for k, f in self.frames(self.rest).items()}, [], []
        for q in self.built.meshes:
            V, T, own, o = [], [], [], 0
            for name, a, b in q.parts:
                if (l := link(name, q.look)) is None:  # noqa: E741
                    continue
                if l not in M0:
                    raise ShapeError(f"Rig: frames() has no link '{l}' (for the part {name}); there are: " + ", ".join(map(str, M0)))
                if l not in self.links:
                    self.links.append(l)
                v, F = np.unique(q.T[a:b], return_inverse=True)
                V.append(v)
                T.append(F.reshape(-1, 3) + o)
                own.append(np.full(len(v), self.links.index(l)))
                o += len(v)
            if not V:
                continue
            V, T, own = map(np.concatenate, (V, T, own))
            I = np.array([np.linalg.inv(M0[l][0]) for l in self.links])[own]  # noqa: E741
            P, N, bent = np.einsum("nij,nj->ni", I[:, :3, :3], q.P[V]) + I[:, :3, 3], np.einsum("nij,nj->ni", I[:, :3, :3], q.N[V]), []
            for i in np.unique(own):
                if (line := M0[self.links[i]][1]) is not None:
                    on = np.flatnonzero(own == i)
                    bent.append((i, on, Bent(line, P[on], N[on])))
            self.sets.append((q, P, N, T, own, V, bent))

    def _at(self, t: float) -> list[tuple[np.ndarray, np.ndarray]]:
        """Corners and normals of every mesh at one moment."""
        M = self.frames(t)
        M, out = [_placed(M[k]) for k in self.links], []
        A, last = np.array([m for m, _ in M]), self._last
        for k, (_, P, N, _, own, _, bent) in enumerate(self.sets):
            ends = np.r_[0, np.flatnonzero(np.diff(own)) + 1, len(own)]
            if last is not None and not bent and np.array_equal(A[own[ends[:-1]]], last[0][own[ends[:-1]]]):
                out.append(last[1][k])
                continue
            if bent:
                P, N = P.copy(), N.copy()
                for i, on, b in bent:
                    P[on], N[on] = b.on(M[i][1])
            p, n = np.empty(P.shape), np.empty(N.shape)
            for a, b in zip(ends, ends[1:]):                                     # the corners of a link lie together
                R = A[own[a]]
                p[a:b], n[a:b] = P[a:b] @ R[:3, :3].T + R[:3, 3], N[a:b] @ R[:3, :3].T
            out.append((p, n))
        self._last = A, out
        return out

    def model(self, t: float, scene: Part | None = None, skins: bool = False):
        """All of it at one moment, for patina.model.view. Everything has the grey of clay and panes stay clear; skins=True: each stuff as it is finished, and its picture is the one of the shape at rest."""
        if skins and not self.skins and not (self.moving or scene):
            self._take(True)
        f, out, now = np.float32, [], self._at(t)
        if skins:
            if self.moving or scene:
                raise ShapeError("Rig: with skins nothing is drawn anew: make cylinders two rigid parts (barrel, rod) and hoses bent links, and put the ground into the shape as a link that stands still")
            made = self._made or [(None, None)] * len(now)
            self._made = [(x, m) if x is was else (x, replace(q, P=x[0].astype(f), N=x[1].astype(f), T=T.astype(q.T.dtype), UV=q.UV[V], C=q.C[V], W=q.W[V], parts=[], kind=replace(q.about, two_sided=True)))
                          for (q, _, _, T, _, V, _), x, (was, m) in zip(self.sets, now, made)]
            return replace(self.built, meshes=[m for _, m in self._made])
        more = [n for p in (self.moving(t) if self.moving else None, scene) if p is not None for n in p.nets]
        for clear in (False, True):
            on = [(s[0], P, N, s[3]) for s, (P, N) in zip(self.sets, now) if bool(s[0].about.clear) == clear]
            if not on:
                continue
            all_ = [(P, N, T) for _, P, N, T in on] + ([] if clear else [(n.P, n.N, n.T) for n in more])
            o = np.cumsum([0] + [len(P) for P, _, _ in all_])
            P, N, T = (np.concatenate(x) for x in zip(*((P, N, T + a) for (P, N, T), a in zip(all_, o))))
            q = on[0][0]
            out.append(replace(q, P=P.astype(f), N=N.astype(f), T=T.astype(q.T.dtype), UV=np.zeros((len(P), 2), f), C=np.ones((len(P), 3), f), W=np.zeros(len(P), f), parts=[], skin=None,
                               kind=replace(q.about, two_sided=True)))
        return replace(self.built, meshes=out)

    def sweep(self, times, all: bool = False, near: float | None = None) -> list[tuple]:  # noqa: A002
        """Links that run into each other on the way: (link, link, at how many moments, most hits, when, lowest and highest corner of the place in the frame of the first), the most frequent first.
        Left out is what only lies on the other, what touches within ``near`` metres (None: a hundredth of the machine) of where it does at rest too, seen from both links (pins in their bores, a hose on its
        fitting), and the rod in its own barrel (links "lift_barrel" and "lift_rod"). all=True: everything that touches."""
        from scipy.spatial import cKDTree

        from patina.shape.cross import closed, crossings, pushed_in

        solid = [i for i, q in enumerate(self.sets) if not q[0].about.clear]
        T = [self.sets[i][3] for i in solid]
        lab, found = np.concatenate([self.sets[i][4][q[:, 0]] for i, q in zip(solid, T)]), {}

        def hits(t, light=all):
            now, M = self._at(t), self.frames(t)
            X = np.concatenate([now[i][0][q] for i, q in zip(solid, T)])
            out: dict = {}
            H = crossings(X, lab)
            if not light and len(H):
                H = pushed_in(H, X, lab, self._whole(closed, X, lab))
            for h in H:
                out.setdefault(tuple(sorted((int(h[0]), int(h[1])))), []).append(h[2:5])
            M = [np.linalg.inv(_placed(M[k])[0]) for k in self.links]
            return {(a, b): (at(M[a], v), at(M[b], v)) for (a, b), v in out.items()}

        near = near if near is not None else 0.01 * float(np.linalg.norm(self.built.hi - self.built.lo))
        pair = lambda a, b: str(a).replace("_barrel", "_rod") == str(b) or str(b).replace("_barrel", "_rod") == str(a)  # noqa: E731
        bends = {i for s in self.sets for i, _, _ in s[6]}
        rest = {} if all else {k: [cKDTree(x) for x in v] for k, v in hits(self.rest, True).items()}
        for t in map(float, times):
            for k, (a, b) in hits(t).items():
                if not all and pair(self.links[k[0]], self.links[k[1]]):
                    continue
                if k in rest:
                    far = [q.query(x)[0] for i, q, x in zip(k, rest[k], (a, b)) if i not in bends] or [rest[k][0].query(a)[0]]       # the frame of a hose says nothing about a place on it
                    new = np.max(far, 0) > near
                    if not new.any():
                        continue
                    a = a[new]
                found.setdefault(k, []).append((len(a), t, a.min(0).round(3).tolist(), a.max(0).round(3).tolist()))
        return [(self.links[a], self.links[b], len(v), *max(v)) for (a, b), v in sorted(found.items(), key=lambda q: -len(q[1]))]

    def _whole(self, closed, X, lab) -> np.ndarray:
        """Which links have no open border; the same at every moment."""
        if self._closed is None:
            self._closed = closed(X.reshape(-1, 3), np.arange(3 * len(X)).reshape(-1, 3), lab)
            self._closed = np.r_[self._closed, np.ones(len(self.links) - len(self._closed), bool)]
        return self._closed

    def _apart(self, far: float) -> np.ndarray:
        """For each triangle that hides light a height of its own link, so that the tree of the rays keeps together what moves together."""
        return np.concatenate([s[4][s[3][:, 0]] * 4.0 * far for s in self.sets if not s[0].about.clear])

    def film(self, out, times, view, scene: Part | None = None, fps: int = 30, size: tuple[int, int] = (1920, 1080), frames: int = 40, around=None, skins: float = 0, rays: int = 0) -> Path:
        """view(t) -> patina.model.view.Shot, with a box= that stays the same. out: a .mp4 (needs ffmpeg), or a folder for single pictures: look at some of those first.
        around: (middle, radius) that holds the shadows still, or a function of the time; else the model at the first moment.
        frames: looks at each moment, every one with three other places of the sky: below 20 the shade gets blotches.
        skins: 0 = grey; else the pixels per metre that its pictures need, 400 for a machine that fills the film.
        rays: rounds of rays for each picture instead of looks, 16 for a finished film: real shade, bounced light and mirrored things (patina.model.trace)."""
        from patina.core.behind import Behind
        from patina.model.view import Drawing, Loaded, View

        out, v, pipe, on, files = Path(out), View.of(None), None, None, None
        draw = Drawing(v, *size, 3072)
        if out.suffix:
            pipe = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "{}x{}".format(*size), "-r", str(fps), "-i", "-", "-c:v", "libx264",
                                     "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        else:
            out.mkdir(parents=True, exist_ok=True)
            files = Behind(_write, 2, threads=True)                                # packing a picture takes as long as drawing it
        try:
            for t in map(float, times):
                now = self.model(t, scene, bool(skins))
                if on is not None and not self.moving:                            # chains are drawn anew: other triangles
                    on.place(now.meshes)
                else:
                    if on is not None:
                        on.close()
                    on = Loaded(v, now, plain=not skins, fine=skins or None)
                around = around or (on.middle, on.radius * 1.3)
                on.middle, on.radius = around(t) if callable(around) else around
                on.middle = np.asarray(on.middle, float)
                draw.aim(on, replace(view(t), clay=not skins))
                if rays:
                    draw.trace(rays, apart=None if self.moving or scene else self._apart(on.radius))
                else:
                    draw.add(frames)
                picture = draw.image()
                if pipe:
                    pipe.stdin.write(picture.tobytes())
                else:
                    files.put(out / f"{t:07.2f}.png", picture)
            if files:
                files.close()
        finally:
            if on is not None:
                on.close()
            draw.close()
            if pipe:
                pipe.stdin.close()
                pipe.wait()
        if pipe and pipe.returncode:
            raise ShapeError(f"ffmpeg stopped with {pipe.returncode}; {out} is not complete")
        return out


__all__ = ["Rig", "at", "ease", "limits", "shift", "turn"]
