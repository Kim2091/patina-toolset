"""Rays against a mesh, on whichever device Patina uses: what the mesh maps are measured with (patina.mesh.maps).

    s = Scene.of([(P, T), ...])                          # everything that stands round the places: metres, triangles
    s.open(at, 0.2)      s.thick(at, 0.1)      s.bend(at, 0.002)          # one number for each place

`at` comes from places(P, N, F): where, the smooth and the flat direction of the surface there.
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np

from patina.core.pace import Pace
from patina.mesh.bvh import Tree, triangles

LOT = 1 << 17                                            # places in one go: a short one, so that a card in use stays usable
TURNS = 16                                               # patterns of directions: neighbours look in different ones (4 x 4 pixels)
KIND = np.dtype([("p", "f4", 3), ("n", "u4"), ("f", "u4"), ("k", "u4"), ("a", "u4"), ("b", "u4")])


def _packed(N: np.ndarray) -> np.ndarray:
    """Directions as two 16 bit numbers each, as direction() in rays.wgsl reads them."""
    N = np.asarray(N, np.float32)
    q = N / np.maximum(np.abs(N).sum(1, keepdims=True), 1e-30)
    o = np.where(q[:, 2:] < 0, (1 - np.abs(q[:, 1::-1])) * np.where(q[:, :2] >= 0, 1.0, -1.0), q[:, :2])
    s = np.round(np.clip(o, -1, 1) * 32767).astype(np.int16).astype(np.uint16).astype(np.uint32)
    return s[:, 0] | s[:, 1] << 16


def places(P, N, F=None, pattern=None) -> np.ndarray:
    """What the measurements take: places (n, 3) in metres, the smooth directions there, those of the flat triangles, and which of the 16 patterns each uses."""
    out = np.zeros(len(P), KIND)
    out["p"], out["n"] = P, _packed(N)
    out["f"] = out["n"] if F is None else _packed(F)
    if pattern is not None:
        out["k"] = pattern
    return out


class Rays:
    """The pipelines of one device."""

    _made: dict = {}

    @classmethod
    def of(cls, device=None) -> Rays:
        if device is None:
            from patina.core.evaluator import get_evaluator

            device = get_evaluator()[0].device
        r = cls._made.get(id(device))
        if r is None or r.device is not device:
            r = cls._made[id(device)] = cls(device)
        return r

    def __init__(self, device):
        import wgpu

        self.device, self.pipes, self.use = device, {}, wgpu.BufferUsage
        self.code = device.create_shader_module(label="patina-mesh-rays", code="\n".join(Path(__file__).with_name(x).read_text(encoding="utf-8") for x in ("rays.wgsl", "bvh.wgsl")))
        self.auto = wgpu.AutoLayoutMode.auto

    def pipe(self, name: str):
        if name not in self.pipes:
            self.pipes[name] = self.device.create_compute_pipeline(layout=self.auto, compute={"module": self.code, "entry_point": name})
        return self.pipes[name]

    def buffer(self, a, use: str = "STORAGE"):
        return self.device.create_buffer_with_data(data=a if isinstance(a, bytes) else np.ascontiguousarray(a).tobytes(), usage=getattr(self.use, use) | self.use.COPY_SRC | self.use.COPY_DST)


class Scene:
    """The triangles that hide light and give shape, ready for rays."""

    def __init__(self, whole: list, device=None, apart=None):
        """apart: for each triangle how far up it is thought to be while the tree is built (metres, the same for what moves together). Then move() changes the sizes of few boxes."""
        C = np.concatenate([np.asarray(p, np.float64)[np.asarray(t, np.int64)] for p, t in whole if len(t)])
        self.lo, self.hi = C.min((0, 1)), C.max((0, 1))
        self.mid, size = (self.lo + self.hi) / 2, float(np.linalg.norm(self.hi - self.lo))
        self.lift = max(2e-6, 3e-7 * size)               # metres above the surface at which rays start: just more than what a 32 bit number loses
        self.first = C[:, 0].copy()
        C = C - self.mid
        self._low, self._high = C.min(1).astype(np.float32), C.max(1).astype(np.float32)
        if apart is None:
            self.tree = Tree(self._low, self._high)
        else:
            up = np.zeros((len(C), 3), np.float32)
            up[:, 2] = apart
            self.tree = Tree(self._low + up, self._high + up)
            self.tree.room = self.lift
            self.tree.fit(self._low, self._high)
        self.order, self.rays = self.tree.order, Rays.of(device)
        self._rows = triangles(C[self.order])
        self.boxes, self.corners = self.rays.buffer(self.tree.nodes), self.rays.buffer(self._rows)

    @classmethod
    def of(cls, whole: list, device=None, apart=None) -> Scene:
        return cls(whole, device, apart)

    def move(self, C: np.ndarray, which: np.ndarray) -> None:
        """Triangles that are elsewhere now: which (k,) of all, and their corners C (k, 3, 3). Only what belongs to them is worked out and sent again."""
        if not len(which):
            return
        c = (C - self.mid).astype(np.float32)
        self._low[which], self._high[which] = c.min(1), c.max(1)
        at = self.tree.place[which]
        self._rows[at] = triangles(c)
        for changed, rows, buffer in ((self.tree.fit(self._low, self._high, which), self.tree.nodes, self.boxes), (np.sort(at), self._rows, self.corners)):
            for g in np.split(changed, np.flatnonzero(np.diff(changed) > 256) + 1):                # a few that did not change go along: fewer pieces
                self.rays.device.queue.write_buffer(buffer, int(g[0]) * rows[0].nbytes, rows[g[0]:g[-1] + 1])

    def corner(self, tri) -> np.ndarray:
        """The first corner of these triangles, counted as hits() does."""
        return self.first[tri]

    def close(self) -> None:
        self.boxes.destroy(), self.corners.destroy()

    def _run(self, name: str, at: np.ndarray, reach: float, rays: int, extra: float = 0.0) -> np.ndarray:
        R, d, out = self.rays, self.rays.device, []
        pipe = R.pipe(name)
        at = at.copy()
        at["p"] -= self.mid.astype(np.float32)
        pace, i = Pace(d, 1 << 14, 1 << 10, LOT), 0
        while i < len(at):
            lot = at[i:i + pace.size]
            i += len(lot)
            here, got = R.buffer(lot), R.buffer(bytes(16 * len(lot)))
            u = R.buffer(struct.pack("4I4f", len(lot), 0, rays, TURNS, reach, self.lift, extra, 0), "UNIFORM")
            group = d.create_bind_group(layout=pipe.get_bind_group_layout(0), entries=[
                {"binding": b, "resource": {"buffer": x, "offset": 0, "size": x.size}} for b, x in enumerate((u, here, self.boxes, self.corners, got))])
            enc = d.create_command_encoder()
            p = enc.begin_compute_pass()
            p.set_pipeline(pipe)
            p.set_bind_group(0, group)
            p.dispatch_workgroups((len(lot) + 63) // 64, 1, 1)
            p.end()
            pace.submit(enc, len(lot))
            out.append(np.frombuffer(d.queue.read_buffer(got), np.float32).reshape(-1, 4).copy())
            for x in (here, got, u):
                x.destroy()
        return np.concatenate(out) if out else np.zeros((0, 4), np.float32)

    def open(self, at, reach: float, rays: int = 32) -> np.ndarray:
        """1 = nothing within reach metres hides it, 0 = shut in. What is near hides more than what is far."""
        return self._run("open", at, reach, rays)[:, 0]

    def thick(self, at, reach: float, rays: int = 16) -> np.ndarray:
        """Metres of material behind the surface, at most reach."""
        return self._run("thick", at, reach, rays)[:, 0]

    def bend(self, at, reach: float, rays: int = 32) -> np.ndarray:
        """Below 0 at edges, above 0 in corners and grooves, 0 where it is flat within reach metres; about -1/3 along a right-angled edge."""
        return self._run("bend", at, reach, rays)[:, 0]

    def runs(self, at, reach: float, steps: int = 48, over: float = 0.0006) -> np.ndarray:
        """(n, 4): 1 right below a ledge, a groove or the top edge of a wall, fading to 0 reach metres further down; and where that place is, metres."""
        r = self._run("runs", at, reach, steps, over)
        r[:, 1:] += self.mid.astype(np.float32)
        return r

    def hits(self, start, to, reach: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """What rays from start (n, 3) towards to (n, 3) meet first: metres (below 0: nothing within reach), the triangle (counted through all of the scene), and the shares of its three corners."""
        at = np.zeros(len(start), KIND)
        at["p"] = start
        d = np.ascontiguousarray(np.asarray(to, np.float32)).view(np.uint32).reshape(-1, 3)
        at["f"], at["a"], at["b"] = d[:, 0], d[:, 1], d[:, 2]
        r = self._run("hits", at, reach, 1)
        t, met = r[:, 0].copy(), r[:, 0] >= 0
        tri = np.where(met, self.order[np.minimum(np.ascontiguousarray(r[:, 1]).view(np.uint32), len(self.order) - 1)], -1)
        return t, tri, np.stack([1 - r[:, 2] - r[:, 3], r[:, 2], r[:, 3]], 1)


__all__ = ["Rays", "Scene", "places"]
