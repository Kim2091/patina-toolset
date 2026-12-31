"""What the shape looks like round every place on it: is there an edge, a hollow, how open is it, how much of the sky does it see.

    m = measure(places, looks, whole, edge=0.004)        # places, looks: (n, 3); whole: [(P, T), ...], everything that stands round them
    m["edges"], m["hollows"], m["corners"], m["ao"], m["sky"]           # one number each, 0 to 1

No ray tracer and no Blender: edges and hollows come from samples on all surfaces (bake.wgsl), openness from shadow maps from all sides.
All parts count together, so there is a hollow round a bolt on a plate, and what lies under another part is dark.
"""

from __future__ import annotations

import math
import struct
from pathlib import Path

import numpy as np

from patina.core.pace import Pace

EDGE, HOLLOW = 0.45, 0.32                                # what a cube's corner gives, and the foot of a wall: these become 1
LOT = 1 << 21                                            # places on the card at once
TURNS = 24                                               # directions in which walls are sorted, for what runs down them
MOST = 6_000_000                                         # samples
SIDES, MAP = 160, 2048                                   # directions one looks from, pixels of each shadow map


def spread_out(whole: list, step: float) -> tuple[np.ndarray, np.ndarray]:
    """Samples on all surfaces, one for each step x step metres: (places, the way the surface looks there)."""
    P = np.concatenate([np.asarray(p, float)[t].reshape(-1, 3, 3) for p, t in whole])
    a, b, c = P[:, 0], P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]
    n = np.cross(b, c)
    area = np.linalg.norm(n, axis=1) / 2
    ends = np.cumsum(area)
    m = max(1, int(ends[-1] / step**2))
    i = np.minimum(np.searchsorted(ends, (np.arange(m) + 0.5) * ends[-1] / m), len(a) - 1)
    k = np.arange(m)
    u, v = (k * 0.7548776662466927 + 0.5) % 1.0, (k * 0.5698402909980532 + 0.5) % 1.0
    over = u + v > 1
    u, v = np.where(over, 1 - u, u), np.where(over, 1 - v, v)
    return a[i] + b[i] * u[:, None] + c[i] * v[:, None], n[i] / np.maximum(2 * area[i], 1e-30)[:, None]


def _packed(P: np.ndarray, N: np.ndarray) -> np.ndarray:
    """Places and directions as the 16 bytes of At in bake.wgsl."""
    N = np.asarray(N, float)
    q = N / np.maximum(np.abs(N).sum(1, keepdims=True), 1e-30)
    o = np.where(q[:, 2:] < 0, (1 - np.abs(q[:, 1::-1])) * np.where(q[:, :2] >= 0, 1.0, -1.0), q[:, :2])
    s = np.round(np.clip(o, -1, 1) * 32767).astype(np.int16).astype(np.uint16).astype(np.uint32)
    out = np.zeros(len(P), [("p", "f4", 3), ("n", "u4")])
    out["p"], out["n"] = P, s[:, 0] | s[:, 1] << 16
    return out


_last: list = []                                         # [the whole thing measured last, {reach: its samples}]


def _sorted(whole: list, reach: float, fine: float) -> tuple[np.ndarray, np.ndarray, int]:
    """(samples on all surfaces, packed and sorted into cells; where each cell starts; how many cells). Kept for the thing measured last: each of its stuffs asks for them."""
    if not _last or _last[0] is not whole:
        _last[:] = [whole, {}]
    if (reach, fine) in _last[1]:
        return _last[1][reach, fine]
    area = sum(float(np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1).sum() / 2) for p, t in ((np.asarray(p, float), t) for p, t in whole))
    P, N = spread_out(whole, max(reach / fine, math.sqrt(area / MOST)))
    c = np.floor(P / reach).astype(np.int64).astype(np.uint32)
    buckets = max(1024, min(1 << 22, len(P) // 4)) | 1
    with np.errstate(over="ignore"):
        b = (c[:, 0] * np.uint32(73856093) ^ c[:, 1] * np.uint32(19349663) ^ c[:, 2] * np.uint32(83492791)) % np.uint32(buckets)
    order = np.argsort(b, kind="stable")
    start = np.concatenate([[0], np.cumsum(np.bincount(b, minlength=buckets))]).astype(np.uint32)
    _last[1][reach, fine] = got = _packed(P[order], N[order]), start, buckets
    return got


class Bake:
    """The pipelines of one device."""

    _made: dict = {}

    @classmethod
    def of(cls, device=None) -> Bake:
        if device is None:
            from patina.core.evaluator import get_evaluator

            device = get_evaluator()[0].device
        b = cls._made.get(id(device))
        if b is None or b.device is not device:
            b = cls._made[id(device)] = cls(device)
        return b

    def __init__(self, device):
        import wgpu

        self.device = d = device
        mod = d.create_shader_module(label="patina-shape-bake", code=Path(__file__).with_name("bake.wgsl").read_text(encoding="utf-8"))
        auto = wgpu.AutoLayoutMode.auto
        self.p_bends, self.p_opens = (d.create_compute_pipeline(layout=auto, compute={"module": mod, "entry_point": e}) for e in ("bends", "opens"))
        self.p_depth = d.create_render_pipeline(
            layout=auto, vertex={"module": mod, "entry_point": "vs", "buffers": [{"array_stride": 12, "step_mode": "vertex", "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 0}]}]},
            primitive={"topology": "triangle-list", "cull_mode": "none"}, depth_stencil={"format": "depth32float", "depth_write_enabled": True, "depth_compare": "less"}, multisample={"count": 1})

    def _buffer(self, a, use: str = "STORAGE"):
        import wgpu

        return self.device.create_buffer_with_data(data=a if isinstance(a, bytes) else np.ascontiguousarray(a).tobytes(), usage=getattr(wgpu.BufferUsage, use) | wgpu.BufferUsage.COPY_SRC | wgpu.BufferUsage.COPY_DST)

    def _group(self, pipe, *resources):
        return self.device.create_bind_group(layout=pipe.get_bind_group_layout(0), entries=[
            {"binding": b, "resource": {"buffer": r, "offset": 0, "size": r.size} if hasattr(r, "size") and not hasattr(r, "texture") else r} for b, r in resources])

    def _run(self, enc, pipe, group, n: int) -> None:
        p = enc.begin_compute_pass()
        p.set_pipeline(pipe)
        p.set_bind_group(0, group)
        g = (n + 63) // 64
        p.dispatch_workgroups(min(g, 65535), (g + 65534) // 65535, 1)
        p.end()

    def bends(self, places: np.ndarray, whole: list, reach: float, fine: float = 5.0) -> np.ndarray:
        """(n, 2): how much the surface bends away (edge) and towards one (hollow) within reach metres. places: packed."""
        samples, start, buckets = _sorted(whole, reach, fine)
        d, out = self.device, []
        s, f = self._buffer(samples), self._buffer(start)
        pace, i = Pace(d, 1 << 16, 1 << 12, LOT), 0
        while i < len(places):
            lot = places[i:i + pace.size]
            i += len(lot)
            here, got = self._buffer(lot), self._buffer(bytes(8 * len(lot)))
            u = self._buffer(struct.pack("fIII", reach, buckets, len(lot), 0), "UNIFORM")
            enc = d.create_command_encoder()
            self._run(enc, self.p_bends, self._group(self.p_bends, (0, u), (1, here), (2, s), (3, f), (4, got)), len(lot))
            pace.submit(enc, len(lot))
            out.append(np.frombuffer(d.queue.read_buffer(got), np.float32).reshape(-1, 2).copy())
            for x in (here, got, u):
                x.destroy()
        s.destroy(), f.destroy()
        return np.concatenate(out)

    def opens(self, places: np.ndarray, whole: list, sides: int = SIDES, pixels: int = MAP) -> np.ndarray:
        """(n, 2): the share of its half of the world that a place sees, and how much of what comes down from the sky lands on it (1 = on an open table top)."""
        import wgpu

        from patina.model.view import _aim, _flat

        d = self.device
        P = np.concatenate([np.asarray(p, np.float32) for p, _ in whole])
        first = np.cumsum([0] + [len(p) for p, _ in whole])
        T = np.concatenate([np.asarray(t, np.uint32) + np.uint32(o) for (_, t), o in zip(whole, first)])
        mid, r = (P.min(0) + P.max(0)) / 2, float(np.linalg.norm(np.ptp(P, axis=0))) / 2 * 1.02
        corners, tri = self._buffer(P, "VERTEX"), self._buffer(T, "INDEX")
        tex = d.create_texture(size=(pixels, pixels, 1), format="depth32float", usage=wgpu.TextureUsage.RENDER_ATTACHMENT | wgpu.TextureUsage.TEXTURE_BINDING)
        lots = [places[i:i + LOT] for i in range(0, len(places), LOT)]
        here, got = [self._buffer(x) for x in lots], [self._buffer(bytes(16 * len(x))) for x in lots]
        u = [self._buffer(bytes(96), "UNIFORM") for _ in lots]
        g_depth = self._group(self.p_depth, (0, u[0]))
        g_open = [self._group(self.p_opens, (0, a), (1, b), (2, tex.create_view()), (3, c)) for a, b, c in zip(u, here, got)]
        pace = Pace(d)
        for k in range(sides):
            z, a = 1 - (2 * k + 1) / sides, k * math.pi * (3 - math.sqrt(5))
            to = np.array([math.sqrt(1 - z * z) * math.cos(a), math.sqrt(1 - z * z) * math.sin(a), z])
            M = np.diag([1 / r, 1 / r, -1 / (2.2 * r), 1.0]) @ _aim(mid + to * r * 1.1, mid, np.array([math.cos(3 * a), math.sin(3 * a), 0.3]))
            for x, lot in zip(u, lots):
                d.queue.write_buffer(x, 0, _flat(M) + struct.pack("4f", *to, 2 * r / pixels) + struct.pack("4I", len(lot), pixels, 0, 0))
            enc = d.create_command_encoder()
            p = enc.begin_render_pass(color_attachments=[], depth_stencil_attachment={"view": tex.create_view(), "depth_clear_value": 1.0, "depth_load_op": "clear", "depth_store_op": "store"})
            p.set_pipeline(self.p_depth)
            p.set_bind_group(0, g_depth)
            p.set_vertex_buffer(0, corners)
            p.set_index_buffer(tri, "uint32")
            p.draw_indexed(T.size)
            p.end()
            for g, lot in zip(g_open, lots):
                enc = pace.cut(enc)
                self._run(enc, self.p_opens, g, len(lot))
            pace.submit(enc)
        o = np.concatenate([np.frombuffer(d.queue.read_buffer(x), np.float32).reshape(-1, 4) for x in got])
        for x in (corners, tri, tex, *here, *got, *u):
            x.destroy()
        flat = sum(max(z, 0) ** 4 for z in (1 - (2 * k + 1) / sides for k in range(sides))) / max(sum(max(z, 0) ** 3 for z in (1 - (2 * k + 1) / sides for k in range(sides))), 1e-9)
        return np.stack([o[:, 0] / np.maximum(o[:, 1], 1e-6), o[:, 2] / np.maximum(o[:, 3], 1e-6) / flat], 1)


def drips(P, N, source, long: float, wide: float) -> np.ndarray:
    """What runs down from it: at each place of a wall the strength of the next source above it (0 to 1, such as hollows), fading over `long` metres.
    wide: of one run, metres. Places are looked up in upright strips, for walls that lean and bend as well as for straight ones."""
    P, N, source = np.asarray(P, np.float64), np.asarray(N, np.float64), np.asarray(source, np.float32)
    out = np.zeros(len(P), np.float32)
    wall = np.flatnonzero(np.hypot(N[:, 0], N[:, 1]) > 0.35)
    if not len(wall):
        return out
    P, N, source = P[wall], N[wall], source[wall]
    turn, z = np.arctan2(N[:, 1], N[:, 0]) / (2 * math.pi) * TURNS, P[:, 2] - P[:, 2].min()
    tall, on = float(z.max()) + 1.0, source > 0.2
    got = np.zeros(len(P), np.float32)
    for side in (0, 1):                                                                          # the two nearest directions, faded into each other: no seam round a pipe
        k = np.floor(turn).astype(np.int64) + side
        part = 1 - np.abs(turn - k)
        a = k % TURNS * (2 * math.pi / TURNS)
        strip, off = np.floor((P[:, 1] * np.cos(a) - P[:, 0] * np.sin(a)) / wide).astype(np.int64), P[:, 0] * np.cos(a) + P[:, 1] * np.sin(a)
        strip -= strip.min()
        key = (k % TURNS * (strip.max() + 1) + strip) * tall + z                                 # sorted: strip by strip, from below
        near = on & (part > 0.02)
        order = np.flatnonzero(near)[np.argsort(key[near], kind="stable")]
        if not len(order):
            continue
        i = np.searchsorted(key[order], key, side="right")
        j = order[np.minimum(i, len(order) - 1)]
        down = key[j] - key
        ok = (i < len(order)) & (down < long) & (np.abs(off[j] - off) < 0.35 * down + long / 16)
        got += np.where(ok, source[j] * (1 - np.clip(down / long, 0, 1)) ** 1.5 * part, 0).astype(np.float32)
    out[wall] = np.clip(got, 0, 1)
    return out


def measure(places, looks, whole: list, edge: float, corner: float | None = None, far: float = 0.18, sides: int = SIDES, device=None) -> dict[str, np.ndarray]:
    """For each of the places (n, 3), where the surface looks to looks (n, 3): edges (0.7 along a sharp or slightly rounded edge, 1 at a corner), hollows (1 at the foot
    of a wall, round a bolt), corners (the same as edges, but in the large: what sticks out of the whole thing and gets knocked), ao (1 = open, 0 = in the dark), sky (1 = an open
    top, 0 = nothing falls on it from above). edge: metres round a place that count; corner: the same for corners, else 6 % of the
    whole thing, but not more than far: on a machine of 9 m half of every plate was a corner."""
    b = Bake.of(device)
    at = _packed(np.asarray(places, float), looks)
    size = float(np.linalg.norm(np.max([p.max(0) for p, t in whole if len(t)], 0) - np.min([p.min(0) for p, t in whole if len(t)], 0)))
    near = b.bends(at, whole, edge)
    wide = b.bends(at, whole, corner or max(min(0.06 * size, far), 3 * edge))
    o = b.opens(at, whole, sides)
    clip = lambda x: np.clip(x, 0, 1).astype(np.float32)  # noqa: E731
    return {"edges": clip(near[:, 0] / EDGE), "hollows": clip(near[:, 1] / HOLLOW), "corners": clip(wide[:, 0] / EDGE), "ao": clip(o[:, 0]), "sky": clip(o[:, 1])}


__all__ = ["Bake", "measure", "spread_out"]
