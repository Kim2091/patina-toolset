"""A shape that moves: rigid links turned by matrices, whatever stretches or bends drawn anew for each moment; its limits, its collisions and a grey film. The method: ``patina guide motion``."""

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


class Rig:
    """model: a loaded shape (patina.shape.run.load) in its pose at the time ``rest``. frames(t) -> {link: 4x4 matrix into the world}. link(part name, stuff) -> the link it belongs to,
    or None for what is drawn anew. moving(t) -> Part: cylinders, hoses, chains at that time, in the world."""

    def __init__(self, model, frames, link, moving=None, rest: float = 0.0):
        self.frames, self.moving, self.built = frames, moving, model.build(0, False)
        M0, self.links, self.sets = frames(rest), [], []
        for clear in (False, True):
            P, N, T, own, o = [], [], [], [], 0
            meshes = [q for q in self.built.meshes if bool(q.about.clear) == clear]
            for q in meshes:
                for name, a, b in q.parts:
                    if (l := link(name, q.look)) is None:  # noqa: E741
                        continue
                    if l not in M0:
                        raise ShapeError(f"Rig: frames() has no link '{l}' (for the part {name}); there are: " + ", ".join(map(str, M0)))
                    if l not in self.links:
                        self.links.append(l)
                    v, F = np.unique(q.T[a:b], return_inverse=True)
                    I = np.linalg.inv(M0[l])  # noqa: E741
                    P.append(at(I, q.P[v]))
                    N.append(q.N[v] @ I[:3, :3].T)
                    T.append(F.reshape(-1, 3) + o)
                    own.append(np.full(len(v), self.links.index(l)))
                    o += len(v)
            if P:
                self.sets.append((meshes[0], *map(np.concatenate, (P, N, T, own))))

    def _links(self, t: float) -> np.ndarray:
        M = self.frames(t)
        return np.array([M[k] for k in self.links])

    def model(self, t: float, scene: Part | None = None):
        """All of it at one moment, for patina.model.view. Everything has the grey of clay; panes stay clear."""
        M, out = self._links(t), []
        more = [n for p in (self.moving(t) if self.moving else None, scene) if p is not None for n in p.nets]
        for i, (q, P, N, T, own) in enumerate(self.sets):
            R = M[own]
            P, N = np.einsum("nij,nj->ni", R[:, :3, :3], P) + R[:, :3, 3], np.einsum("nij,nj->ni", R[:, :3, :3], N)
            if i == 0 and more:
                o = len(P) + np.cumsum([0] + [len(n.P) for n in more])
                P, N, T = np.concatenate([P, *(n.P for n in more)]), np.concatenate([N, *(n.N for n in more)]), np.concatenate([T, *(n.T + a for n, a in zip(more, o))])
            f = np.float32
            out.append(replace(q, P=P.astype(f), N=N.astype(f), T=T.astype(q.T.dtype), UV=np.zeros((len(P), 2), f), C=np.ones((len(P), 3), f), W=np.zeros(len(P), f), parts=[], skin=None,
                               kind=replace(q.about, two_sided=True)))
        return replace(self.built, meshes=out)

    def sweep(self, times) -> list[tuple]:
        """Links that run into each other on the way: (link, link, at how many moments, most hits, when, lowest and highest corner of the place in the frame of the first), the most frequent first.
        A pin that turns in its bore may touch it all the time, with few hits at the axis; what comes and goes is a real collision."""
        from patina.shape.cross import crossings

        _, P, _, T, own = self.sets[0]
        lab, found = own[T[:, 0]], {}
        for t in map(float, times):
            M = self._links(t)
            R = M[own]
            say: dict = {}
            for h in crossings((np.einsum("nij,nj->ni", R[:, :3, :3], P) + R[:, :3, 3])[T], lab):
                say.setdefault(tuple(sorted((int(h[0]), int(h[1])))), []).append(h[2:5])
            for (a, b), v in say.items():
                w = at(np.linalg.inv(M[a]), v)
                found.setdefault((a, b), []).append((len(v), t, w.min(0).round(3).tolist(), w.max(0).round(3).tolist()))
        return [(self.links[a], self.links[b], len(v), *max(v)) for (a, b), v in sorted(found.items(), key=lambda q: -len(q[1]))]

    def film(self, out, times, view, scene: Part | None = None, fps: int = 30, size: tuple[int, int] = (1920, 1080), frames: int = 10, around=None) -> Path:
        """view(t) -> patina.model.view.Shot, with a box= that stays the same. out: a .mp4 (needs ffmpeg), or a folder for single pictures: look at some of those first.
        around: (middle, radius) that holds the shadows still, or a function of the time; else the model at the first moment."""
        from PIL import Image

        from patina.model.view import Drawing, Loaded, View

        out, v, pipe = Path(out), View.of(None), None
        draw = Drawing(v, *size, 3072)
        if out.suffix:
            pipe = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "{}x{}".format(*size), "-r", str(fps), "-i", "-", "-c:v", "libx264",
                                     "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        else:
            out.mkdir(parents=True, exist_ok=True)
        try:
            for t in map(float, times):
                on = Loaded(v, self.model(t, scene), plain=True)
                try:
                    around = around or (on.middle, on.radius * 1.3)
                    on.middle, on.radius = around(t) if callable(around) else around
                    draw.aim(on, replace(view(t), clay=True))
                    draw.add(frames)
                    picture = draw.image()
                finally:
                    on.close()
                if pipe:
                    pipe.stdin.write(picture.tobytes())
                else:
                    Image.fromarray(picture).save(out / f"{t:07.2f}.png")
        finally:
            draw.close()
            if pipe:
                pipe.stdin.close()
                pipe.wait()
        if pipe and pipe.returncode:
            raise ShapeError(f"ffmpeg stopped with {pipe.returncode}; {out} is not complete")
        return out


__all__ = ["Rig", "at", "ease", "limits", "shift", "turn"]
