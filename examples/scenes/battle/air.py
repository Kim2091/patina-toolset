"""The air of the battle for patina.model.trace.Tracer: haze, blown sand, up to eight clouds of smoke."""
from pathlib import Path
import numpy as np
import wgpu
from patina.core.pace import Pace
HERE = Path(__file__).resolve().parent
T, B, S = wgpu.TextureUsage, wgpu.BufferUsage, wgpu.ShaderStage.COMPUTE
VEIL, CELL, EACH = 64, 4, 6          # slices, pixels across a cell, places looked at in each


class Air:
    code, count = (HERE / "air.wgsl").read_text(), 0

    def __init__(s, device, w, h, haze, sand):
        d = s.d = device; s.haze, s.sand = haze, sand; s.numbers = (*haze, 0.0, sand); s.w, s.h = -(-w // CELL), -(-h // CELL); s.made = {}
        t3 = lambda b: {"binding": b, "visibility": S, "texture": {"sample_type": "float", "view_dimension": "3d"}}; u = lambda b: {"binding": b, "visibility": S, "buffer": {"type": "uniform"}}
        smoke = [u(0), {"binding": 1, "visibility": S, "sampler": {"type": "filtering"}}, *(t3(2 + i) for i in range(8))]
        s.layout, s.l_smoke = d.create_bind_group_layout(entries=[*smoke, t3(10), t3(11)]), d.create_bind_group_layout(entries=smoke)
        s.l_made = d.create_bind_group_layout(entries=[{"binding": 0, "visibility": S, "storage_texture": {"access": "write-only", "format": "rgba16float", "view_dimension": "3d"}}, u(1), u(2)])
        s.smp, s.vols = d.create_sampler(mag_filter="linear", min_filter="linear"), d.create_buffer(size=8 * 128, usage=B.UNIFORM | B.COPY_DST)
        s.veil = d.create_texture(size=(s.w, s.h, VEIL), dimension="3d", format="rgba16float", usage=T.TEXTURE_BINDING | T.STORAGE_BINDING); s.lit = None; s.pace = Pace(d, 8, 4, s.h)
        s.each, s.none = d.create_buffer_with_data(data=np.array([EACH, 0, 0, 0], np.uint32).tobytes(), usage=B.UNIFORM), d.create_buffer(size=64, usage=B.UNIFORM)

    def now(s, t, volumes):
        """volumes: (gas, its origin, where, turned how, size, (smoke, dust), glow, colour of the smoke, of the dust), at most 8."""
        s.numbers, s.count, s.inv, raw, z0 = (*s.haze, t, s.sand), len(volumes), [], b"", 0; half = [(np.array(x[0].n) + 1) // 2 for x in volumes]; W, H = (max([x[i] for x in half], default=1) for i in (0, 1))
        for (g, o, at, R, k, thick, glow, smoke, dust), hf in zip(volumes, half):
            M = np.eye(4); M[:3, :3] = R * (np.array(g.n) * g.dx * k); M[:3, 3] = np.asarray(at) + R @ (np.array(o) * k)
            raw += np.linalg.inv(M).astype(np.float32).T.tobytes() + np.array([*thick, glow, k, *smoke, 0, *dust, 0, z0, hf[2], hf[0] / W, hf[1] / H], np.float32).tobytes(); s.inv.append((M, hf)); z0 += int(hf[2])
        s.gas = [x[0].phi for x in volumes]; s.size = (int(W), int(H), max(z0, 1)); s.d.queue.write_buffer(s.vols, 0, raw.ljust(1024, b"\0"))

    def before(s, tr):
        d = s.d
        if "light_up" not in s.made: s.made = {"light_up": tr.pipe("light_up", tr.world, s.l_smoke, s.l_made), "veil_up": tr.pipe("veil_up", tr.world, s.l_smoke, s.l_made)}
        if s.lit is None or s.lit.size != s.size:
            if s.lit is not None: s.lit.destroy()
            s.lit = d.create_texture(size=s.size, dimension="3d", format="rgba16float", usage=T.TEXTURE_BINDING | T.STORAGE_BINDING)
        gas = [s.gas[min(i, len(s.gas) - 1)] if s.gas else s.lit for i in range(8)] if s.gas else [s.veil_empty()] * 8; smoke = tr.bind(s.l_smoke, s.vols, s.smp, *gas); buf = lambda a: d.create_buffer_with_data(data=np.ascontiguousarray(a).tobytes(), usage=B.UNIFORM)
        for k, (M, hf) in enumerate(s.inv): tr.step(s.made["light_up"], [tr.g_world, smoke, tr.bind(s.l_made, s.lit, buf(np.array([k, *hf], np.uint32)), buf(M.astype(np.float32).T))], *[int(x + 3) // 4 for x in hf])
        back = tr.now.back; made = tr.bind(s.l_made, s.veil, s.each, s.none); tr.strips(s.made["veil_up"], [tr.g_world, smoke, made], s.pace, s.h, s.w, lambda a, b: tr.tell(back, 0, a, b), 4)
        s.group = tr.bind(s.layout, s.vols, s.smp, *gas, s.lit, s.veil)

    def veil_empty(s):
        if "empty" not in s.made: s.made["empty"] = s.d.create_texture(size=(1, 1, 1), dimension="3d", format="rgba16float", usage=T.TEXTURE_BINDING)
        return s.made["empty"]
