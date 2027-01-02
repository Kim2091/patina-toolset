"""Pictures by rays: the sun, the sky, what bounces and what is mirrored, for a film as for a single picture, on every card and on the processor (trace.wgsl, denoise.wgsl).

    t = Tracer(view, width, height, air)             # air: what fills it (Air, or a class of your own with the same members)
    light, far = t.picture(drawing, scene, tint, sun=..., rounds=16)

drawing: a patina.model.view.Drawing that is aimed at a Loaded model; scene: its triangles (patina.mesh.rays.Scene); tint: tints() of the same. A round looks once at every pixel, from another
place inside it. 16 rounds with the denoiser are about as clean as 80 to 100 without it; rounds should be a power of two, for then the directions are spread most evenly.
"""

from __future__ import annotations

import math
import struct
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from patina.core.pace import Pace
from patina.mesh.rays import Scene
from patina.shape.net import ShapeError
from patina.model.view import SKY_COLOUR, SUN_COLOUR

HERE = Path(__file__).parent
SUM = 128                                                # bytes for each pixel in trace.wgsl


def _flat(M) -> bytes:
    return np.asarray(M, np.float32).T.tobytes()


class Air:
    """Clear air under a plain sky. Another air has its own code with the same functions, entries of a group of its own, and before() for what it works out once for each picture."""

    code = """
fn sky(d: vec3f) -> vec3f { let s = max(dot(d, c.sun.xyz), 0.0); return mix(vec3f(0.95, 0.98, 1.0), vec3f(0.42, 0.58, 0.86), pow(max(d.z, 0.0), 0.6)) * c.skycol.rgb + c.suncol.rgb * 0.02 * pow(s, 6.0); }
fn calm(d: vec3f) -> vec3f { return select(sky(d), c.skycol.rgb * vec3f(0.24, 0.22, 0.195), d.z < 0.0); }
fn behind(id: vec2u, d: vec3f) -> vec3f { return sky(normalize(vec3f(d.xy, max(d.z, 0.0)))); }
fn sunlit(p: vec3f) -> f32 { return 1.0; }
fn medium(id: vec2u, d: vec3f, far: f32) -> vec4f { return vec4f(0.0, 0.0, 0.0, 1.0); }
"""
    layout = None                                        # of group 1
    group = None
    numbers = (0.0, 0.0, 0.0, 0.0)                       # c.haze
    count = 0                                            # c.num.x

    def before(self, tracer) -> None:
        pass


class Day(Air):
    """The bright day of the previews (view.wgsl), before their plain grey wall."""

    code = """
fn sky(d: vec3f) -> vec3f {
    let up = mix(vec3f(0.95, 0.98, 1.0), vec3f(0.42, 0.58, 0.86), pow(clamp(d.z, 0.0, 1.0), 0.6)) * c.skycol.rgb;
    return mix(vec3f(0.16, 0.17, 0.14), up, smoothstep(-0.02, 0.02, d.z - 0.10 - 0.03 * d.x));
}
fn calm(d: vec3f) -> vec3f {
    if d.z < 0.0 { return c.skycol.rgb * vec3f(0.24, 0.22, 0.195); }
    return mix(vec3f(0.95, 0.98, 1.0), vec3f(0.42, 0.58, 0.86), pow(d.z, 0.6)) * min(1.0, d.z / 0.12 + 0.15) * c.skycol.rgb;
}
fn behind(id: vec2u, d: vec3f) -> vec3f { return mix(vec3f(0.42, 0.46, 0.52), vec3f(0.60, 0.62, 0.64), (f32(id.y) + 0.5) / c.size.y); }
fn sunlit(p: vec3f) -> f32 { return 1.0; }
fn medium(id: vec2u, d: vec3f, far: f32) -> vec4f { return vec4f(0.0, 0.0, 0.0, 1.0); }
"""


class Tracer:
    def __init__(self, view, width: int, height: int, air=None):
        import wgpu

        from patina.preview import openpbr

        self.view, self.device, self.w, self.h, self.air = view, view.device, width, height, air or Air()
        if width * height > (most := self.device.limits["max-storage-buffer-binding-size"] // SUM):
            raise ShapeError(f"{width} x {height} pixels by rays are more than this graphics card takes at once ({most / 1e6:.1f} million): a smaller picture, or one without rays")
        d, B, S = self.device, wgpu.BufferUsage, wgpu.ShaderStage.COMPUTE
        read = lambda p: p.read_text(encoding="utf-8")  # noqa: E731
        self.code = "\n".join((openpbr.source(), read(HERE / "trace.wgsl"), read(HERE.parent / "mesh/bvh.wgsl"), self.air.code))
        buffer = lambda b, kind: {"binding": b, "visibility": S, "buffer": {"type": kind}}  # noqa: E731
        picture = lambda b: {"binding": b, "visibility": S, "texture": {"sample_type": "unfilterable-float", "view_dimension": "2d"}}  # noqa: E731
        self.layout = d.create_bind_group_layout(entries=[buffer(0, "uniform"), *(buffer(i, "read-only-storage") for i in range(1, 7)), buffer(7, "storage"), *(picture(i) for i in range(8, 14))])
        self.world = d.create_bind_group_layout(entries=[buffer(0, "uniform"), buffer(1, "read-only-storage"), buffer(2, "read-only-storage")])       # for what an air works out: only the camera and the triangles
        self.module = d.create_shader_module(label="patina-trace", code=self.code)
        self.p_follow = self.pipe("follow", self.layout, *([self.air.layout] if self.air.layout else []))
        n = width * height
        self.cam = d.create_buffer(size=208, usage=B.UNIFORM | B.COPY_DST)
        self.sums = d.create_buffer(size=n * SUM, usage=B.STORAGE | B.COPY_SRC | B.COPY_DST)
        self.parts = [d.create_buffer(size=n * 48, usage=B.STORAGE) for _ in range(2)]
        self.guide, self.shown = d.create_buffer(size=n * 16, usage=B.STORAGE), d.create_buffer(size=n * 16, usage=B.STORAGE | B.COPY_SRC)
        self.how = [d.create_buffer(size=112, usage=B.UNIFORM | B.COPY_DST) for _ in range(6)]
        mod = d.create_shader_module(label="patina-denoise", code=read(HERE / "denoise.wgsl"))
        self.l_smooth = d.create_bind_group_layout(entries=[buffer(0, "uniform"), buffer(1, "read-only-storage"), buffer(2, "storage"), buffer(3, "read-only-storage"), buffer(4, "storage"), buffer(5, "storage")])
        self.p_part, self.p_smooth, self.p_join = (d.create_compute_pipeline(layout=d.create_pipeline_layout(bind_group_layouts=[self.l_smooth]), compute={"module": mod, "entry_point": x}) for x in ("part", "smooth_", "join"))
        self.pace = Pace(d, 64, 8, height)

    def pipe(self, entry: str, *layouts):
        d = self.device
        return d.create_compute_pipeline(layout=d.create_pipeline_layout(bind_group_layouts=list(layouts)), compute={"module": self.module, "entry_point": entry})

    @staticmethod
    def whole(b) -> dict:
        return {"buffer": b, "offset": 0, "size": b.size}

    def bind(self, layout, *what, first: int = 0):
        """A group of buffers and pictures, in order."""
        return self.device.create_bind_group(layout=layout, entries=[{"binding": first + i, "resource": self.whole(x) if hasattr(x, "map_state") else x.create_view() if hasattr(x, "create_view") else x} for i, x in enumerate(what)])

    def step(self, pipe, groups, x: int, y: int, z: int = 1, pace: Pace | None = None, work: int | None = None) -> None:
        enc = self.device.create_command_encoder()
        p = enc.begin_compute_pass(**self.timed())
        p.set_pipeline(pipe)
        for i, g in enumerate(groups):
            p.set_bind_group(i, g)
        p.dispatch_workgroups(x, y, z)
        p.end()
        (pace or self.small).submit(enc, work)

    timed = staticmethod(lambda: {})                     # a test puts timestamps in here

    def strips(self, pipe, groups, pace: Pace, high: int, wide: int, told, group: int = 8) -> None:
        """A dispatch over wide x high, in strips of rows that fit a short step. told(first, last): writes which."""
        a = 0
        while a < high:
            rows = max(group, pace.size // group * group)
            told(a, min(a + rows, high))
            self.step(pipe, groups, (wide + group - 1) // group, (min(rows, high - a) + group - 1) // group, 1, pace, rows)
            a += rows

    def tell(self, back, number: int, first: int = 0, last: int = 0) -> None:
        s = self.now
        self.device.queue.write_buffer(self.cam, 0, struct.pack("4f", *s.eye, 1) + _flat(back) + struct.pack("4f", self.w, self.h, number, s.steps) + struct.pack("4f", *s.sun, s.disc) + struct.pack("4f", *s.sun_colour, s.ground[0])
                                       + struct.pack("4f", *s.sky_colour, s.ground[1]) + struct.pack("4f", *self.air.numbers) + struct.pack("4I", self.air.count, s.seed, first, last) + struct.pack("4f", *s.mid, 0))

    def rounds(self, groups, rounds: int, places) -> None:
        """places(round) -> the way back from the picture into the world, after it has drawn what each pixel shows."""
        for r in range(rounds):
            back = places(r)
            self.strips(self.p_follow, groups, self.pace, self.h, self.w, lambda a, b, back=back, r=r: self.tell(back, r, a, b))

    def begin(self, scene, eye, back, sun, sun_colour, sky_colour, seed: int, steps: int, disc: float, ground=(0.0, 0.0)) -> None:
        self.now, self.small = SimpleNamespace(eye=np.asarray(eye, float), back=back, sun=sun, sun_colour=sun_colour, sky_colour=sky_colour, seed=seed, steps=steps, disc=disc, mid=scene.mid, ground=ground), Pace(self.device)
        self.tell(back, 0)
        self.g_world = self.bind(self.world, self.cam, scene.boxes, scene.corners)
        self.air.before(self)
        enc = self.device.create_command_encoder()
        enc.clear_buffer(self.sums)
        self.small.submit(enc)

    def groups(self, scene, tint, fulls, films, looks, pictures) -> list:
        return [self.bind(self.layout, self.cam, scene.boxes, scene.corners, tint, fulls, films, looks, self.sums, *pictures)] + ([self.air.group] if self.air.layout else [])

    def finish(self, tan: float, denoise: bool = True) -> tuple[np.ndarray, np.ndarray]:
        """(light (h, w, 3), metres to what stands there, 0 = nothing)."""
        put, steps = self.device.queue.write_buffer, (0, 1, 2, 4, 8) if denoise else (0,)
        size, (a, b) = ((self.w + 7) // 8, (self.h + 7) // 8), self.parts
        for i, step in enumerate(steps):
            put(self.how[i], 0, _flat(self.now.back) + struct.pack("4f", *self.now.eye, 0) + struct.pack("4I", self.w, self.h, step, 0) + struct.pack("4f", 2 * tan / self.h, float(denoise), 0, 0))
            self.step(self.p_smooth if i else self.p_part, [self.bind(self.l_smooth, self.how[i], self.sums, self.guide, a, b, self.shown)], *size)
            a, b = b, a
        self.step(self.p_join, [self.bind(self.l_smooth, self.how[0], self.sums, self.guide, a, b, self.shown)], *size)
        p = np.frombuffer(self.device.queue.read_buffer(self.shown), np.float32).reshape(self.h, self.w, 4)
        return p[..., :3].copy(), p[..., 3].copy()

    def picture(self, drawing, scene, tint, sun, sun_colour, sky_colour, rounds: int = 16, seed: int = 0, steps: int = 40, denoise: bool = True, disc: float = 0.0075, ground=(0.0, 0.0)) -> tuple[np.ndarray, np.ndarray]:
        """ground: height and reach of the flat ground that a preview stands on; the scene needs it as well."""
        on = drawing.model
        self.begin(scene, drawing.eye, np.linalg.inv(drawing._camera((0, 0))), sun, sun_colour, sky_colour, seed, steps, disc, ground)
        self.rounds(self.groups(scene, tint, *on.full, on.looks, (*drawing.g, *drawing.g2, self.view.full.table)), rounds, lambda r: drawing.places(r + 1))
        return self.finish(drawing.tan, denoise)

    def close(self) -> None:
        for x in (self.cam, self.sums, *self.parts, self.guide, self.shown, *self.how):
            x.destroy()


class Preview:
    """The pictures of a Drawing by rays (Drawing.trace): keeps the triangles of its model on the card, and sends only what moved."""

    def __init__(self, drawing):
        self.d, self.t, self.on, self.scene = drawing, Tracer(drawing.view, drawing.w, drawing.h, Day()), None, None

    def _scene(self, apart) -> None:
        m, ground = self.d.model, self.d.shot.ground and self.d.eye[2] > 0
        solid = [i for i, x in enumerate(m.draws) if not x[5]]                # light goes through glass
        if self.on == (id(m), ground):
            new = [i for i, a in zip(solid, self.meshes) if m.meshes[i] is not a]
            if new:
                self.scene.move(np.concatenate([m.meshes[i].P[m.meshes[i].T] for i in new]), np.concatenate([np.arange(self.first[solid.index(i)], self.first[solid.index(i) + 1]) for i in new]))
        else:
            if self.scene:
                self.scene.close(), self.tint.destroy()
            whole, which = [(m.meshes[i].P, m.meshes[i].T) for i in solid], np.repeat(solid, [len(m.meshes[i].T) for i in solid])
            self.first = np.cumsum([0, *(len(t) for _, t in whole)])
            colour = np.concatenate([m.meshes[i].C[m.meshes[i].T].mean(1) for i in solid])
            if ground:
                r, (x, y, _) = 7 * m.radius, m.middle
                whole.append((np.array([(x + a * r, y + b * r, 0) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]), np.array([(0, 1, 2), (0, 2, 3)])))
                which, colour = np.append(which, (-1, -1)), np.vstack([colour, [(0.21, 0.20, 0.185)] * 2])
                apart = None if apart is None else np.append(apart, (0, 0))
            self.scene = Scene(whole, self.d.view.device, apart)
            self.tint, self.on = tints(self.d, m.meshes, which, colour, self.scene), (id(m), ground)
        self.meshes = [m.meshes[i] for i in solid]

    def light(self, rounds: int, denoise: bool, apart=None) -> np.ndarray:
        self._scene(apart)
        d = self.d
        return self.t.picture(d, self.scene, self.tint, towards(d.shot.sun), SUN_COLOUR, [SKY_COLOUR] * 3, rounds, denoise=denoise, ground=(0.0, 7.0 * d.model.radius if self.on[1] else 0.0))[0]

    def close(self) -> None:
        self.t.close()
        if self.scene:
            self.scene.close(), self.tint.destroy()


def tints(drawing, meshes, which: np.ndarray, colour: np.ndarray, scene):
    """What colour each triangle of the scene has on average, for the light that bounces off it: measured where the picture shows its stuff, shaded by the tint of its corners. which: the mesh of each triangle, -1: its colour is known; colour: the
    mean of its corners' tint."""
    drawing.places(1)
    who, seen = drawing.read(0)[..., 3].astype(int).ravel(), drawing.read(2).astype(np.float32)
    k = len(meshes) + 1
    n = np.maximum(np.bincount(who, minlength=k)[:k], 1e-9)
    mean = np.stack([np.bincount(who, seen[..., j].ravel(), k)[:k] / n for j in range(3)], 1)[1:]
    mean[n[1:] < 30] = 0.16
    base = np.array([q.C.mean(0) for q in meshes])
    c = np.where(which[:, None] < 0, colour, mean[which] * colour / np.maximum(base[which], 0.05))
    c = np.round(np.clip(c, 0, 1) ** (1 / 2.2) * 255).astype(np.uint32)[scene.order]
    return scene.rays.buffer(c[:, 0] | c[:, 1] << 8 | c[:, 2] << 16)


def towards(sun) -> np.ndarray:
    """The direction to the sun from (turn, height) in degrees, as a Shot has it."""
    a, b = math.radians(sun[0]), math.radians(sun[1])
    return np.array([math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)])


__all__ = ["Air", "Day", "Preview", "Tracer", "tints", "towards"]
