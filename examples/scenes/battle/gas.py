"""Fire, smoke and dust in a box of cells, worked out on the graphics card: Gas(size, dx, ...).step(dt, sources). The cells hold smoke, heat and dust; gas.wgsl has the steps."""
from pathlib import Path
import numpy as np
import wgpu
from patina.core.evaluator import get_evaluator
from patina.core.pace import Pace
HERE = Path(__file__).resolve().parent


class Gas:
    def __init__(s, size, dx, ground=True, lift=9.0, weight=0.6, cool=1.2, swirl=6.0, wind=(0, 0, 0), take=0.3, thin=(0.02, 0.02)):
        s.d = d = get_evaluator()[0].device
        s.n = tuple(int(round(v / dx / 8)) * 8 for v in size); s.dx, s.t = dx, 0.0
        s.par = (float(ground), lift, weight, cool, swirl, *wind, take, *thin)
        T, B, S = wgpu.TextureUsage, wgpu.BufferUsage, wgpu.ShaderStage.COMPUTE
        mk = lambda: d.create_texture(size=s.n, dimension="3d", format="rgba16float", usage=T.TEXTURE_BINDING | T.STORAGE_BINDING | T.COPY_SRC | T.COPY_DST)
        s.vel, s.phi, s.tmp, s.hat = mk(), mk(), mk(), mk()
        n = int(np.prod(s.n)) * 4
        s.prs, s.div = (d.create_buffer(size=n, usage=B.STORAGE | B.COPY_DST) for _ in range(2))
        s.u = d.create_buffer(size=80, usage=B.UNIFORM | B.COPY_DST)
        s.src = d.create_buffer(size=64 * 32, usage=B.STORAGE | B.COPY_DST)
        s.two = [d.create_buffer_with_data(data=np.array([k, 0, 0, 0], np.uint32).tobytes(), usage=B.UNIFORM) for k in (0, 1)]
        s.smp = d.create_sampler(mag_filter="linear", min_filter="linear")
        t3 = lambda b: {"binding": b, "visibility": S, "texture": {"sample_type": "float", "view_dimension": "3d"}}
        bf = lambda b, k: {"binding": b, "visibility": S, "buffer": {"type": k}}
        s.lay = d.create_bind_group_layout(entries=[bf(0, "uniform"), t3(1), t3(2), t3(3), {"binding": 4, "visibility": S, "sampler": {"type": "filtering"}},
                                                    {"binding": 5, "visibility": S, "storage_texture": {"access": "write-only", "format": "rgba16float", "view_dimension": "3d"}}, bf(6, "storage"), bf(7, "storage"), bf(8, "read-only-storage"), bf(9, "uniform")])
        m, pl = d.create_shader_module(code=(HERE / "gas.wgsl").read_text()), d.create_pipeline_layout(bind_group_layouts=[s.lay])
        s.pipe = {k: d.create_compute_pipeline(layout=pl, compute={"module": m, "entry_point": k}) for k in ("carry", "mend", "carryv", "mendv", "feed", "push", "diverge", "relax", "free")}
        s.spare = mk()

    def run(s, enc, what, out, phi=None, hat=None, two=0):
        d = s.d
        rest = [x for x in (s.spare, s.tmp, s.hat, s.phi, s.vel) if x is not out]
        phi, hat = phi or rest[0], hat or rest[0]
        b = lambda x: {"buffer": x, "offset": 0, "size": x.size}
        vel = s.vel if out is not s.vel else rest[0]
        g = d.create_bind_group(layout=s.lay, entries=[{"binding": i, "resource": r} for i, r in enumerate((b(s.u), vel.create_view(), phi.create_view(), hat.create_view(), s.smp, out.create_view(), b(s.prs), b(s.div), b(s.src), b(s.two[two])))])
        p = enc.begin_compute_pass(); p.set_pipeline(s.pipe[what]); p.set_bind_group(0, g)
        p.dispatch_workgroups(*[(v + k - 1) // k for v, k in zip(s.n, (8, 8, 4))]); p.end()

    def step(s, dt, sources, rounds=24):
        """sources: dicts at, r, go, force, smoke, heat, dust, swell, to, rough"""
        ground, lift, weight, cool, swirl, wx, wy, wz, take, th1, th2 = s.par
        s.d.queue.write_buffer(s.u, 0, np.array([*s.n, len(sources)], np.uint32).tobytes() + np.array([s.dx, dt, s.t, ground, lift, weight, cool, swirl, wx, wy, wz, take, th1, th2, 7.3, 0], np.float32).tobytes())
        a = np.zeros((32, 16), np.float32)
        for i, q in enumerate(sources):
            a[i] = [*q["at"], q["r"], *q.get("go", (0, 0, 0)), q.get("force", 0), q.get("smoke", 0), q.get("heat", 0), q.get("dust", 0), q.get("swell", 0), *q.get("to", q["at"]), q.get("rough", 0.5)]
        s.d.queue.write_buffer(s.src, 0, a.tobytes())
        pace, enc = Pace(s.d), s.d.create_command_encoder()
        s.run(enc, "carry", s.hat, s.phi); s.run(enc, "mend", s.tmp, s.phi, s.hat, 1); enc = pace.cut(enc)
        new = s.tmp; s.tmp = s.phi                                       # the smoke has moved
        s.run(enc, "feed", s.tmp, new); s.phi, s.tmp = s.tmp, new
        s.run(enc, "carryv", s.hat, s.vel); s.run(enc, "mendv", s.tmp, s.vel, s.hat); s.vel, s.tmp = s.tmp, s.vel; enc = pace.cut(enc)
        s.run(enc, "push", s.tmp, s.phi); s.vel, s.tmp = s.tmp, s.vel
        s.run(enc, "diverge", s.tmp)
        for k in range(rounds):
            s.run(enc, "relax", s.tmp, two=0); s.run(enc, "relax", s.tmp, two=1)
            if k % 6 == 5: enc = pace.cut(enc)
        s.run(enc, "free", s.tmp); s.vel, s.tmp = s.tmp, s.vel
        pace.submit(enc); s.t += dt

    def read(s, t=None):
        t = t or s.phi; x, y, z = s.n; row = (x * 8 + 255) // 256 * 256
        b = s.d.create_buffer(size=row * y * z, usage=wgpu.BufferUsage.COPY_DST | wgpu.BufferUsage.COPY_SRC)
        e = s.d.create_command_encoder(); e.copy_texture_to_buffer({"texture": t}, {"buffer": b, "offset": 0, "bytes_per_row": row, "rows_per_image": y}, s.n); s.d.queue.submit([e.finish()])
        a = np.frombuffer(s.d.queue.read_buffer(b), np.float16).reshape(z, y, row // 8, 4)[:, :, :x, :3].copy(); b.destroy(); return a
