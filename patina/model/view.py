"""Pictures of a model with its own textures, sun, sky and shadows (view.wgsl).

    img = picture(model, Shot(yaw=30, pitch=10), 1280, 960)              # (h, w, 3) uint8
    look = Drawing(view, 1280, 960); look.aim(shot); look.add(4); look.image()   # the page: a picture that gets better while nobody moves it
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from patina.core.lots import lots
from patina.core.pace import Pace
from patina.model.build import measured, Model, picture_key, pictures
from patina.model.surface import table as surface_table

FRAMES, SKIES = 40, 3                                    # frames of a finished picture; sky lights in each beside the sun
SUN = (-52.0, 42.0)                                      # where it stands: degrees round from the front (-y), to the left; degrees above the ground
SUN_COLOUR, SKY_COLOUR, EXPOSURE = np.array([3.3, 3.05, 2.7]), 1.0, 0.92


@dataclass(frozen=True)
class Shot:
    yaw: float = 25.0                                    # degrees round the model: 0 from the front (-y), 90 from its right side (+x)
    pitch: float = 8.0                                   # degrees above
    zoom: float = 1.0                                    # 1 = all of it, 4 = a quarter of it
    at: tuple[float, float, float] | None = None         # looks at this place (metres); else at the middle
    ground: bool = True
    clay: bool = False                                   # grey, without its textures: the shape alone (triangles seen from behind are pink)
    relief: bool = False                                 # grey like clay, but with the heights of its textures: what a skin is like before it has a colour
    stripes: bool = False                                # mirrors a room of stripes: a dent, a kink or a wave in a surface breaks them
    wire: bool = False                                   # the edges of its triangles on top
    sun: tuple[float, float] = SUN
    bright: float = 0.0                                  # of the picture, in stops
    box: tuple | None = None                             # (lowest, highest corner) to frame instead of the model's own: two versions seen from the same place
    title: str = ""
    eye: tuple[float, float, float] | None = None        # looks from here (metres) at `at`; yaw, pitch and zoom then say nothing
    studio: bool = False                                 # a dark room with large soft lights in place of sun and sky: what dull metal, lacquer and rubber are like shows in what they mirror
    turn: float | None = None                            # degrees that its lights are turned round the thing; None: they go along with the one who looks


TAN = math.tan(math.radians(15))                         # half the height of what is seen, one metre away


BOXES = (((-0.62, -0.50, 0.60), (0.55, 0.38), 5.0), ((0.93, -0.30, 0.22), (0.10, 0.70), 6.0), ((0.05, 0.10, 0.99), (0.60, 0.25), 2.5), ((0.35, 0.88, 0.32), (0.45, 0.12), 6.0))       # the lights of the studio: where, half its width and height one metre away, how bright


def _out(shot: Shot) -> np.ndarray:
    a, b = math.radians(shot.yaw), math.radians(np.clip(shot.pitch, -89, 89))
    return np.array([math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)])


def distance(lo, hi, shot: Shot, width: int, height: int) -> float:
    """How far the eye is away: at zoom 1 all corners of the box lo..hi fit into the picture."""
    lo, hi, out = np.asarray(lo, float), np.asarray(hi, float), _out(shot)
    if shot.eye is not None:
        return max(float(np.linalg.norm(np.asarray(shot.eye, float) - ((lo + hi) / 2 if shot.at is None else shot.at))), 1e-3)
    x = np.array([math.cos(math.radians(shot.yaw)), math.sin(math.radians(shot.yaw)), 0.0])
    y, bottom = np.cross(out, x), max(lo[2], 0.0) if shot.ground else lo[2]
    C = np.array([[a, b, c] for a in (lo[0], hi[0]) for b in (lo[1], hi[1]) for c in (bottom, hi[2])]) - (lo + hi) / 2
    need = max(np.max(np.abs(C @ x) / (TAN * width / height) + C @ out), np.max(np.abs(C @ y) / TAN + C @ out)) * 1.06
    return float(max(need, 1e-3) / max(shot.zoom, 1e-3))


def _halton(i: int, b: int) -> float:
    f, r = 1.0, 0.0
    while i:
        f /= b
        r += f * (i % b)
        i //= b
    return r


def _on_box(k: int, a: float, b: float, turn: float):
    """(direction to a place on a light of the studio, its light x solid angle)"""
    to, half, light = BOXES[k]
    to = _unit(np.array(to))
    x = _unit(np.array([-to[1], to[0], 0.0]))
    q = np.array([2 * a - 1, 2 * b - 1])
    d = to + x * q[0] * half[0] + np.cross(to, x) * q[1] * half[1]
    size = 4 * half[0] * half[1] / np.linalg.norm(d) ** 3 * light * (1 - 0.225 * (q @ q))
    d, c, s = _unit(d), math.cos(turn), math.sin(turn)
    return np.array([c * d[0] - s * d[1], s * d[0] + c * d[1], d[2]]), [size, size, size, 0.0]


def _unit(v):
    return v / np.linalg.norm(v)


def _aim(eye, to, up):
    z = _unit(np.asarray(eye, float) - to)
    x = np.cross(up, z)
    x = _unit(x if np.linalg.norm(x) > 1e-6 else np.cross([0.0, 1.0, 0.01], z))
    y = np.cross(z, x)
    M = np.eye(4)
    M[:3, :3] = [x, y, z]
    M[:3, 3] = -M[:3, :3] @ eye
    return M


def _flat(M) -> bytes:
    return np.asarray(M, np.float32).T.tobytes()          # columns first


class View:
    """The pipelines of one device."""

    _made: dict = {}

    @classmethod
    def of(cls, device=None) -> View:
        if device is None:
            from patina.core.evaluator import get_evaluator

            device = get_evaluator()[0].device
        v = cls._made.get(id(device))
        if v is None or v.device is not device:
            v = cls._made[id(device)] = cls(device)
        return v

    def __init__(self, device):
        import wgpu

        self.device, self.skins, self.high, self._full = device, {}, {}, None
        d = device
        code = Path(__file__).with_name("view.wgsl").read_text(encoding="utf-8")
        mod = d.create_shader_module(label="patina-model-view", code=code)
        S, tex = wgpu.ShaderStage, lambda b, s, kind="float": {"binding": b, "visibility": s, "texture": {"sample_type": kind, "view_dimension": "2d"}}  # noqa: E731
        ub = lambda b, s: {"binding": b, "visibility": s, "buffer": {"type": "uniform"}}  # noqa: E731
        st = lambda b, ro=True: {"binding": b, "visibility": S.COMPUTE, "buffer": {"type": "read-only-storage" if ro else "storage"}}  # noqa: E731
        self.l_cam = d.create_bind_group_layout(entries=[ub(0, S.VERTEX | S.FRAGMENT), {"binding": 7, "visibility": S.FRAGMENT, "buffer": {"type": "read-only-storage"}}])
        self.l_light = d.create_bind_group_layout(entries=[ub(1, S.VERTEX)])
        self.l_look = d.create_bind_group_layout(entries=[ub(0, S.FRAGMENT), tex(1, S.FRAGMENT), tex(2, S.FRAGMENT), {"binding": 3, "visibility": S.FRAGMENT, "sampler": {"type": "filtering"}}, tex(4, S.FRAGMENT), tex(5, S.FRAGMENT)])
        shade = [
            ub(0, S.COMPUTE), tex(2, S.COMPUTE, "unfilterable-float"), tex(3, S.COMPUTE, "unfilterable-float"), tex(4, S.COMPUTE, "unfilterable-float"),
            {"binding": 5, "visibility": S.COMPUTE, "texture": {"sample_type": "depth", "view_dimension": "2d-array"}},
            {"binding": 6, "visibility": S.COMPUTE, "sampler": {"type": "comparison"}}, st(7), st(8), st(9, False), st(10, False)]
        self.l_shade = d.create_bind_group_layout(entries=shade)
        self._more = code, [*shade, st(11), st(12), *(tex(b, S.COMPUTE, "unfilterable-float") for b in (13, 14, 15))]
        place = {"array_stride": 12, "step_mode": "vertex", "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 0}]}
        rest = {"array_stride": 24, "step_mode": "vertex", "attributes": [{"format": "float32x3", "offset": 0, "shader_location": 1}, {"format": "float32x2", "offset": 12, "shader_location": 2},
                                                                         {"format": "unorm8x4", "offset": 20, "shader_location": 3}]}
        layout = lambda *g: d.create_pipeline_layout(bind_group_layouts=list(g))  # noqa: E731
        self.p_shadow = d.create_render_pipeline(
            layout=layout(self.l_light), vertex={"module": mod, "entry_point": "vs_shadow", "buffers": [place]}, primitive={"topology": "triangle-list", "cull_mode": "none"},
            depth_stencil={"format": "depth32float", "depth_write_enabled": True, "depth_compare": "less", "depth_bias": 1, "depth_bias_slope_scale": 1.5}, multisample={"count": 1})
        self.p_main = d.create_render_pipeline(
            layout=layout(self.l_cam, self.l_look), vertex={"module": mod, "entry_point": "vs_main", "buffers": [place, rest]}, primitive={"topology": "triangle-list", "cull_mode": "none"},
            depth_stencil={"format": "depth32float", "depth_write_enabled": True, "depth_compare": "less"}, multisample={"count": 1},
            fragment={"module": mod, "entry_point": "fs_main", "targets": [{"format": "rgba32float"}, {"format": "rgba16float"}, {"format": "rgba16float"}]})
        self.p_wire = d.create_render_pipeline(
            layout=layout(self.l_cam), vertex={"module": mod, "entry_point": "vs_wire", "buffers": [place, rest]}, primitive={"topology": "line-list", "cull_mode": "none"},
            depth_stencil={"format": "depth32float", "depth_write_enabled": False, "depth_compare": "less-equal"}, multisample={"count": 1},
            fragment={"module": mod, "entry_point": "fs_wire", "targets": [{"format": "rgba32float"}, {"format": "rgba16float"}, {"format": "rgba16float"}]})
        self.p_shade, self.p_show = (d.create_compute_pipeline(layout=layout(self.l_shade), compute={"module": mod, "entry_point": e}) for e in ("shade", "show"))
        self._corners = [place, rest]
        self.repeat = d.create_sampler(mag_filter="linear", min_filter="linear", mipmap_filter="linear", address_mode_u="repeat", address_mode_v="repeat", max_anisotropy=8)
        self.whole = self.texture(np.ones((1, 1, 1)), "r8unorm")
        self.level = self.texture(np.zeros((1, 1, 1)), "r16float")
        self.compare = d.create_sampler(mag_filter="linear", min_filter="linear", compare="less-equal")

    @property
    def full(self) -> SimpleNamespace:
        """What stuffs with a Surface take in addition (view_surface.wgsl): made when there is one."""
        if self._full is None:
            import wgpu

            from patina.preview import openpbr

            d, (code, entries), table = self.device, self._more, openpbr.table()
            code = openpbr.source() + code.replace("//+ ", "") + Path(__file__).with_name("view_surface.wgsl").read_text(encoding="utf-8")
            mod, l_shade = d.create_shader_module(label="patina-model-surface", code=code), d.create_bind_group_layout(entries=entries)
            layout = lambda *g: d.create_pipeline_layout(bind_group_layouts=list(g))  # noqa: E731
            p_more = d.create_render_pipeline(
                layout=layout(self.l_cam, self.l_look), vertex={"module": mod, "entry_point": "vs_main", "buffers": self._corners}, primitive={"topology": "triangle-list", "cull_mode": "none"},
                depth_stencil={"format": "depth32float", "depth_write_enabled": True, "depth_compare": "less"}, multisample={"count": 1},
                fragment={"module": mod, "entry_point": "fs_more", "targets": [{"format": "rgba16float"}] * 2})
            t = d.create_texture(size=(table.shape[1], table.shape[0], 1), format="rgba32float", usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)
            d.queue.write_texture({"texture": t}, np.ascontiguousarray(table), {"offset": 0, "bytes_per_row": 16 * table.shape[1]}, (table.shape[1], table.shape[0], 1))
            self._full = SimpleNamespace(l_shade=l_shade, p_more=p_more, table=t, p_shade=d.create_compute_pipeline(layout=layout(l_shade), compute={"module": mod, "entry_point": "shade"}))
        return self._full

    def texture(self, a: np.ndarray, fmt: str):
        """a (h, w, 4) linear, or (h, w, 1) for r8unorm and r16float; with all smaller sizes."""
        import wgpu

        levels = [np.asarray(a, np.float32)]
        while min(levels[-1].shape[:2]) > 1 and all(n % 2 == 0 for n in levels[-1].shape[:2]):
            x = levels[-1]
            levels.append(np.concatenate(lots(lambda q, x=x: 0.25 * (x[0::2, 0::2][q] + x[1::2, 0::2][q] + x[0::2, 1::2][q] + x[1::2, 1::2][q]), x.shape[0] // 2, 128)))
        t = self.device.create_texture(size=(a.shape[1], a.shape[0], 1), format=fmt, mip_level_count=len(levels), usage=wgpu.TextureUsage.TEXTURE_BINDING | wgpu.TextureUsage.COPY_DST)

        def stored(x):
            if fmt in ("rgba16float", "r16float"):
                return x.astype(np.float16)
            if fmt == "r8unorm":
                return np.round(np.clip(x, 0, 1) * 255).astype(np.uint8)
            b = np.clip(x, 0, 1)
            b[..., :3] = np.where(b[..., :3] <= 0.0031308, b[..., :3] * 12.92, 1.055 * np.power(b[..., :3], 1 / 2.4) - 0.055)
            return np.round(b * 255).astype(np.uint8)

        for i, x in enumerate(levels):
            b = np.concatenate(lots(lambda q, x=x: stored(x[q]), x.shape[0], 128))
            self.device.queue.write_texture({"texture": t, "mip_level": i, "origin": (0, 0, 0)}, np.ascontiguousarray(b), {"offset": 0, "bytes_per_row": b.itemsize * b.shape[2] * b.shape[1]}, (b.shape[1], b.shape[0], 1))
        return t

    @staticmethod
    def key(mesh, size: int) -> tuple:
        return *picture_key(mesh, size), mesh.about.surface is not None

    def skin(self, mesh, size: int) -> list:
        """The textures of a mesh on the card, kept for the next model that has the same."""
        key = self.key(mesh, size)
        if key not in self.skins:
            f = pictures(mesh, size, self.device)
            one = lambda k: f[k].reshape(*f["albedo"].shape[:2], 1)  # noqa: E731
            while len(self.skins) >= 32:
                self.high.pop(old := next(iter(self.skins)), None)
                self.skins.pop(old)                      # not destroyed: a model that is still drawn holds on to it
            self.skins[key] = [self.texture(np.concatenate([f["albedo"][..., :3], one("metallic")], 2), "rgba8unorm-srgb"),
                               self.texture(np.concatenate([f["normal"][..., :3], one("roughness")], 2), "rgba16float"),
                               self.texture(f["emissive"], "rgba8unorm-srgb") if "emissive" in f else self.shares(f) if key[-1] else self.texture(one("coat"), "r8unorm") if "coat" in f else self.whole,
                               self.texture(one("relief"), "r16float") if "relief" in f else self.level]
            on = f["relief"][f["relief"] >= 0] if "relief" in f else np.zeros(0)
            self.high[key] = (float(on.max()), float(np.percentile(on[::7], 95))) if len(on) > 7 else (0.0, 0.0)               # its highest place, and the face of the thing: only a curled flake stands above that
        self.skins[key] = self.skins.pop(key)            # used last
        return self.skins[key]

    def shares(self, f: dict):
        """Coat, anisotropy, specular weight as the recipe says them for every place; the anisotropy as an arrow of twice its angle, which can be averaged: brushed one way and the other is the same."""
        one = lambda k: np.asarray(f.get(k, 1.0), np.float32) * np.ones(f["albedo"].shape[:2], np.float32)  # noqa: E731
        a, t = one("specular_roughness_anisotropy"), 2 * np.asarray(f.get("geometry_tangent", 0.0), np.float32)
        return self.texture(np.stack([one("coat") * one("coat_weight"), a * np.cos(t), one("specular_weight"), a * np.sin(t)], 2), "rgba16float")


def closer(mesh, fine: float) -> list:
    """The mesh with only the parts of its picture that a close-up shows (Skin.closer), one for each, or as it is."""
    return [replace(mesh, UV=((np.asarray(mesh.UV, float) * s.cut[3] - s.cut[:2]) / s.cut[2]).astype(np.float32), T=mesh.T[on], skin=s) for s, on in mesh.skin.closer(fine)] or [mesh]


class Loaded:
    """A model on the card."""

    def __init__(self, view: View, model: Model, size: int = 1024, plain: bool = False, fine: float | None = None, near: bool = False):
        """size: of the pictures. plain: without them (they are not even made). fine: pixels per metre that are seen; a picture that was made for its mesh is then as large as that takes. near: only a part of the model
        is looked at, and of such pictures only what shows of them is made."""
        import wgpu

        d, U = view.device, wgpu.BufferUsage
        self.view, self.model, self.draws, self.keep = view, model, [], []
        buf = lambda a, use: d.create_buffer_with_data(data=np.ascontiguousarray(a).tobytes(), usage=use)  # noqa: E731
        through = []
        self.meshes = meshes = [x for m in model.meshes for x in (closer(m, fine) if m.skin is not None and fine and near and not plain else [m])]
        sizes = [size if m.skin is None or not fine else m.skin.pixels if m.skin.cut else m.skin.size_for(fine) for m in meshes]
        if not plain:
            measured(replace(model, meshes=meshes), sizes, d)
        self.described = not plain and any(m.about.surface is not None for m in meshes)
        for i, m in enumerate(meshes):
            if plain:
                grey = np.full((1, 1, 4), 0.5, np.float32)
                tx = [view.texture(grey, "rgba8unorm-srgb"), view.texture(grey, "rgba16float"), view.whole, view.level]
                high = 0.0, 0.0
            else:
                n = sizes[i]
                tx, high = view.skin(m, n), view.high[view.key(m, n)]
            k = m.about
            shines = bool(k.maps and "emissive" in k.maps and not plain)
            solid = 1.0 if not k.clear else 0.3 if plain else 1 - k.clear                       # a pane in grey is a haze: what lies behind it shows
            mine = buf(np.array([(i, k.two_sided, shines, k.surface is not None and not plain)], np.uint32).tobytes() + np.array([solid, *high, math.radians(k.surface.geometry_tangent) if k.surface else 0], np.float32).tobytes(), U.UNIFORM)
            group = d.create_bind_group(layout=view.l_look, entries=[{"binding": 0, "resource": {"buffer": mine, "offset": 0, "size": 32}}, {"binding": 1, "resource": tx[0].create_view()},
                                                                    {"binding": 2, "resource": tx[1].create_view()}, {"binding": 3, "resource": view.repeat}, {"binding": 4, "resource": tx[2].create_view()},
                                                                    {"binding": 5, "resource": tx[3].create_view()}])
            self.draws.append((buf(m.P, U.VERTEX | U.COPY_DST), buf(self._rest(m), U.VERTEX | U.COPY_DST), buf(m.T, U.INDEX), m.T.size, group, solid < 1))
            self.keep.append(mine)
            through.append([*(k.through or (0, 0, 0)), 0.0, k.coat, 1.0 if plain else 1 / solid, k.glow, float(shines)])
        self.looks = buf(np.array(through, np.float32), U.STORAGE)
        self.full = [buf(a, U.STORAGE) for a in surface_table([m.about for m in meshes])]
        self.lines = None
        self.lo, self.hi = model.lo.astype(float), model.hi.astype(float)
        self.middle, self.radius = (self.lo + self.hi) / 2, max(1e-3, float(np.linalg.norm(self.hi - self.lo)) / 2)

    @staticmethod
    def _rest(m) -> np.ndarray:
        rest = np.zeros(len(m.P), [("n", "f4", 3), ("uv", "f4", 2), ("c", "u1", 4)])
        rest["n"], rest["uv"], rest["c"][:, :3], rest["c"][:, 3] = m.N, m.UV, np.round(np.clip(m.C, 0, 1) * 255), 255
        return rest

    def place(self, meshes: list) -> None:
        """The same meshes with their corners elsewhere (a film): their pictures stay on the card. What is the very same object as last time stands still and is not sent again."""
        if [len(m.P) for m in meshes] != [len(m.P) for m in self.meshes]:
            raise ValueError("place: these are not the same meshes")
        for m, was, (place, rest, *_) in zip(meshes, self.meshes, self.draws):
            if m is was:
                continue
            self.view.device.queue.write_buffer(place, 0, np.ascontiguousarray(m.P))
            self.view.device.queue.write_buffer(rest, 0, self._rest(m))
        self.meshes = meshes

    def wires(self) -> list:
        """Every edge once, as lines; made when they are asked for."""
        if self.lines is None:
            import wgpu

            self.lines = []
            for m in self.meshes:
                e = np.unique(np.sort(np.concatenate([m.T[:, [0, 1]], m.T[:, [1, 2]], m.T[:, [2, 0]]]), 1), axis=0).astype(np.uint32)
                self.lines.append((self.view.device.create_buffer_with_data(data=e.tobytes(), usage=wgpu.BufferUsage.INDEX), e.size))
        return self.lines

    def close(self) -> None:
        for p, r, t, *_ in self.draws:
            for b in (p, r, t):
                b.destroy()
        for x in (*self.keep, *self.full, self.looks, *(b for b, _ in self.lines or [])):
            x.destroy()


class Drawing:
    """One picture that is added to frame by frame."""

    def __init__(self, view: View, width: int, height: int, shadow: int = 2048):
        import wgpu

        d, T, B = view.device, wgpu.TextureUsage, wgpu.BufferUsage
        self.view, self.w, self.h, self.map, self.lights = view, width, height, shadow, SKIES + 1
        tex = lambda f, s=(width, height, 1), use=T.RENDER_ATTACHMENT | T.TEXTURE_BINDING: d.create_texture(size=s, format=f, usage=use)  # noqa: E731
        self.g, self.depth = [tex(f, use=T.RENDER_ATTACHMENT | T.TEXTURE_BINDING | T.COPY_SRC) for f in ("rgba32float", "rgba16float", "rgba16float")], tex("depth32float")
        self.shadows = tex("depth32float", (shadow, shadow, self.lights))
        self.layers = [self.shadows.create_view(dimension="2d", base_array_layer=i, array_layer_count=1) for i in range(self.lights)]
        n = width * height
        self.sum, self.shown = d.create_buffer(size=n * 16, usage=B.STORAGE | B.COPY_DST), d.create_buffer(size=n * 4, usage=B.STORAGE | B.COPY_SRC)
        self.cam = d.create_buffer(size=224, usage=B.UNIFORM | B.COPY_DST)
        self.light = [d.create_buffer(size=96, usage=B.UNIFORM | B.COPY_DST) for _ in range(self.lights)]
        self.all = d.create_buffer(size=96 * self.lights, usage=B.STORAGE | B.COPY_DST)
        whole = lambda b: {"buffer": b, "offset": 0, "size": b.size}  # noqa: E731
        self.g_cam = d.create_bind_group(layout=view.l_cam, entries=[{"binding": 0, "resource": whole(self.cam)}, {"binding": 7, "resource": whole(self.all)}])
        self.g_light = [d.create_bind_group(layout=view.l_light, entries=[{"binding": 1, "resource": whole(b)}]) for b in self.light]
        self.whole, self.frame, self.model, self.g2, self.rays = whole, 0, None, [], None
        self._texture = tex

    def aim(self, model: Loaded, shot: Shot) -> None:
        """Starts the picture anew."""
        self.model, self.shot, self.frame = model, shot, 0
        v = self.view
        full = model.described or shot.studio and not (shot.clay or shot.stripes)
        full = full and not shot.relief                   # one grey for all, whatever a stuff is said to be
        if full and not self.g2:
            self.g2 = [self._texture("rgba16float"), self._texture("rgba16float")]
        entries = [
            {"binding": 0, "resource": self.whole(self.cam)}, *({"binding": 2 + i, "resource": t.create_view()} for i, t in enumerate(self.g)),
            {"binding": 5, "resource": self.shadows.create_view(dimension="2d-array")}, {"binding": 6, "resource": v.compare}, {"binding": 7, "resource": self.whole(self.all)},
            {"binding": 8, "resource": self.whole(model.looks)}, {"binding": 9, "resource": self.whole(self.sum)}, {"binding": 10, "resource": self.whole(self.shown)}]
        self.group, self.group_full = v.device.create_bind_group(layout=v.l_shade, entries=entries), None
        if full:
            self.group_full = v.device.create_bind_group(layout=v.full.l_shade, entries=[
                *entries, *({"binding": 11 + i, "resource": self.whole(b)} for i, b in enumerate(model.full)), *({"binding": 13 + i, "resource": t.create_view()} for i, t in enumerate((*self.g2, v.full.table)))])
        v.device.queue.write_buffer(self.sum, 0, bytes(self.sum.size))
        self.tan, out = TAN, _out(shot)
        lo, hi = (np.asarray(x, float) for x in shot.box or (model.lo, model.hi))
        self.to = (lo + hi) / 2 if shot.at is None else np.asarray(shot.at, float)
        self.far = distance(lo, hi, shot, self.w, self.h)
        self.eye = self.to + out * self.far
        if shot.eye is not None:
            self.eye = np.asarray(shot.eye, float)
        d = self.eye - self.to
        self.turn = math.atan2(d[0], -d[1]) if shot.turn is None else math.radians(shot.turn)      # of the lights of the studio
        self.span = self.far * self.tan * max(1.0, self.w / self.h)                                # half of what can be seen at the place looked at

    def _camera(self, jitter) -> np.ndarray:
        reach = 40 * self.model.radius + self.far
        near, far = max(self.far * 0.02, self.far - 1.6 * self.model.radius - np.linalg.norm(self.to - self.model.middle), 1e-4), reach
        f = 1 / self.tan
        P = np.array([[f * self.h / self.w, 0, jitter[0] * 2 / self.w, 0], [0, f, jitter[1] * 2 / self.h, 0], [0, 0, far / (near - far), near * far / (near - far)], [0, 0, -1, 0]])
        return P @ _aim(self.eye, self.to, np.array([0, 0, 1.0]))

    def add(self, frames: int = 1) -> None:
        v, d, m = self.view, self.view.device, self.model
        a, b = math.radians(self.shot.sun[0]), math.radians(self.shot.sun[1])
        sun = np.array([math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)])
        for _ in range(frames):
            i = self.frame = self.frame + 1
            r = [_halton(i, p) for p in (2, 3, 5, 7, 11)]
            close = self.span * 1.5 < m.radius and i % 4 != 0                                       # most frames look closely at the shadows here, some at all of them
            size, mid = (self.span * 1.5, self.to) if close else (m.radius * 1.02, m.middle)
            back, all_ = m.radius * 2 + np.linalg.norm(mid - m.middle) + size, []
            for k in range(self.lights):
                if self.shot.studio:                                                                # a place on each soft light
                    to, colour = _on_box(k, r[2 + k % 3] if k else r[2], _halton(i, 13 + 4 * (k % 2)), self.turn)
                elif k == 0:                                                                        # a point on the sun
                    s, t = np.cross(sun, [0, 0, 1.0]), 2 * math.pi * r[2]
                    s = _unit(s)
                    to, colour = _unit(sun + 0.018 * math.sqrt(r[3]) * (s * math.cos(t) + np.cross(sun, s) * math.sin(t))), [*SUN_COLOUR, 1.0]
                else:                                                                               # a place in the sky, spread evenly over all frames
                    n = (i - 1) * SKIES + k
                    z, t = (_halton(n, 2) + 0.5 / (FRAMES * SKIES)) % 1.0, 2 * math.pi * _halton(n, 3)
                    c = math.sqrt(1 - z * z)
                    to = np.array([c * math.cos(t), c * math.sin(t), z])
                    L = (np.array([0.95, 0.98, 1.0]) * (1 - z**0.6) + np.array([0.42, 0.58, 0.86]) * z**0.6) * min(1.0, z / 0.12 + 0.15)
                    colour = [*(L * SKY_COLOUR * 2 * math.pi / SKIES), 0.0]
                turn = 2 * math.pi * _halton(i * 7 + k, 5)
                M = np.diag([1 / size, 1 / size, -1 / (2 * back), 1.0]) @ _aim(mid + to * back, mid, np.array([math.cos(turn), math.sin(turn), 0.3]))
                raw = _flat(M) + struct.pack("8f", *to, 2 * size / self.map, *colour)
                all_.append(raw)
                d.queue.write_buffer(self.light[k], 0, raw)
            d.queue.write_buffer(self.all, 0, b"".join(all_))
            M = self._camera((r[0] - 0.5, r[1] - 0.5))
            ground = self.shot.ground and self.eye[2] > 0
            self._uniform = _flat(M) + _flat(np.linalg.inv(M)) + struct.pack("4f", *self.eye, 0) + struct.pack("4f", self.w, self.h, 0.0, float(ground)) \
                + struct.pack("4f", *m.middle, 7 * m.radius) + struct.pack("4I", self.lights, i, 2 if self.shot.stripes else 3 if self.shot.relief else int(self.shot.clay), int(close)) + struct.pack("4f", EXPOSURE * 2**self.shot.bright, 8.0 if close else 1.0, float(self.shot.studio), self.turn)
            d.queue.write_buffer(self.cam, 0, self._uniform)
            pace, enc = Pace(d), d.create_command_encoder()
            for view_, g in zip(self.layers, self.g_light):
                p = enc.begin_render_pass(color_attachments=[], depth_stencil_attachment={"view": view_, "depth_clear_value": 1.0, "depth_load_op": "clear", "depth_store_op": "store"})
                p.set_pipeline(v.p_shadow)
                p.set_bind_group(0, g)
                for place, _, tri, n, _, glass in m.draws:
                    if glass:                                                                       # light goes through it
                        continue
                    p.set_vertex_buffer(0, place)
                    p.set_index_buffer(tri, "uint32")
                    p.draw_indexed(n)
                p.end()
                enc = pace.cut(enc)
            p = self._shown(enc, v.p_main, self.g)
            if self.shot.wire:
                p.set_pipeline(v.p_wire)
                p.set_bind_group(0, self.g_cam)
                for (place, rest, *_), (edges, n) in zip(m.draws, m.wires()):
                    p.set_vertex_buffer(0, place)
                    p.set_vertex_buffer(1, rest)
                    p.set_index_buffer(edges, "uint32")
                    p.draw_indexed(n)
            p.end()
            enc = pace.cut(enc)
            if self.group_full is None:
                self._run(enc, v.p_shade)
            else:
                self._shown(enc, v.full.p_more, self.g2).end()
                enc = pace.cut(enc)
                self._run(enc, v.full.p_shade, self.group_full)
            pace.submit(enc)

    def _shown(self, enc, pipe, goal):
        """A pass, still open, that has drawn all meshes into the pictures goal."""
        p = enc.begin_render_pass(color_attachments=[{"view": t.create_view(), "clear_value": (0, 0, 0, 0), "load_op": "clear", "store_op": "store"} for t in goal],
                                  depth_stencil_attachment={"view": self.depth.create_view(), "depth_clear_value": 1.0, "depth_load_op": "clear", "depth_store_op": "discard"})
        p.set_pipeline(pipe)
        p.set_bind_group(0, self.g_cam)
        for place, rest, tri, n, look, _ in self.model.draws:
            p.set_bind_group(1, look)
            p.set_vertex_buffer(0, place)
            p.set_vertex_buffer(1, rest)
            p.set_index_buffer(tri, "uint32")
            p.draw_indexed(n)
        return p

    def places(self, i: int) -> np.ndarray:
        """Only what each pixel shows, from place i inside it, for rays (patina.model.trace). Returns the way back from the picture into the world."""
        v, d, m = self.view, self.view.device, self.model
        self.g2 = self.g2 or [self._texture("rgba16float"), self._texture("rgba16float")]
        M = self._camera((_halton(i, 2) - 0.5, _halton(i, 3) - 0.5))
        back = np.linalg.inv(M)
        a, b = math.radians(self.shot.sun[0]), math.radians(self.shot.sun[1])
        d.queue.write_buffer(self.all, 0, _flat(np.eye(4)) + struct.pack("8f", math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b), 0.01, 1, 1, 1, 1))
        d.queue.write_buffer(self.cam, 0, _flat(M) + _flat(back) + struct.pack("4f", *self.eye, 0) + struct.pack("4f", self.w, self.h, 0, 0) + struct.pack("4f", *m.middle, 7 * m.radius) + struct.pack("4I", 1, i, int(self.shot.clay), 0) + struct.pack("4f", EXPOSURE * 2**self.shot.bright, 1, 0, 0))
        enc, pace = d.create_command_encoder(), Pace(d)
        for pipe, goal in ((v.p_main, self.g), (v.full.p_more, self.g2)):
            self._shown(enc, pipe, goal).end()
            enc = pace.cut(enc)
        pace.submit(enc)
        return back

    def trace(self, rounds: int = 16, denoise: bool = True, apart=None) -> None:
        """The whole picture by rays instead of add(): shade, what bounces and what is mirrored are those of the things themselves. 16 rounds, denoised, are a finished picture.
        apart: for a film, see patina.mesh.rays.Scene."""
        from patina.model.trace import Preview

        self.rays = self.rays or Preview(self)
        light = self.rays.light(rounds, denoise, apart)
        self.view.device.queue.write_buffer(self.sum, 0, np.concatenate([light, np.ones_like(light[..., :1])], -1).tobytes())

    def read(self, i: int) -> np.ndarray:
        """What places() drew: 0 = place and look, 1 = normal and roughness, 2 = colour and metal."""
        import wgpu

        d, t = self.view.device, self.g[i]
        n, kind = (16, np.float32) if t.format == "rgba32float" else (8, np.float16)
        row = (self.w * n + 255) // 256 * 256
        x = d.create_buffer(size=row * self.h, usage=wgpu.BufferUsage.COPY_DST | wgpu.BufferUsage.COPY_SRC)
        enc = d.create_command_encoder()
        enc.copy_texture_to_buffer({"texture": t}, {"buffer": x, "offset": 0, "bytes_per_row": row, "rows_per_image": self.h}, (self.w, self.h, 1))
        d.queue.submit([enc.finish()])
        a = np.frombuffer(d.queue.read_buffer(x), kind).reshape(self.h, -1, 4)[:, :self.w]
        x.destroy()
        return a

    def _run(self, enc, pipe, group=None) -> None:
        p = enc.begin_compute_pass()
        p.set_pipeline(pipe)
        p.set_bind_group(0, group or self.group)
        p.dispatch_workgroups((self.w + 7) // 8, (self.h + 7) // 8)
        p.end()

    def image(self) -> np.ndarray:
        d = self.view.device
        enc = d.create_command_encoder()
        self._run(enc, self.view.p_show)
        d.queue.submit([enc.finish()])
        return np.frombuffer(d.queue.read_buffer(self.shown), np.uint8).reshape(self.h, self.w, 4)[..., :3].copy()

    def close(self) -> None:
        if self.rays:
            self.rays.close()
        for x in (*self.g, *self.g2, self.depth, self.shadows, self.sum, self.shown, self.cam, self.all, *self.light):
            x.destroy()


def _in_view(P: np.ndarray, N: np.ndarray, model: Model, shots: list[Shot], width: int, height: int) -> np.ndarray:
    """Which places with these normals can be seen in one of the pictures; what stands in front of them is not looked at."""
    on = np.zeros(len(P), bool)
    for s in shots:
        lo, hi = (np.asarray(x, float) for x in s.box or (model.lo, model.hi))
        to, far = (lo + hi) / 2 if s.at is None else np.asarray(s.at, float), distance(lo, hi, s, width, height)
        eye = to + _out(s) * far if s.eye is None else np.asarray(s.eye, float)
        x, _, out = _aim(eye, to, np.array([0.0, 0.0, 1.0]))[:3, :3]                 # as Drawing looks
        d = P - eye
        deep = -(d @ out)
        on |= (deep > 0) & (np.abs(d @ x) < 1.1 * TAN * width / height * deep) & (np.abs(d @ np.cross(out, x)) < 1.1 * TAN * deep) & ((d * N).sum(1) < 0.1 * np.linalg.norm(d, axis=1))
    return on


def pictures_of(model: Model, shots: list[Shot], width: int = 1280, height: int = 960, *, frames: int = FRAMES, size: int | None = None, device=None, rays: int = 0) -> list[np.ndarray]:
    """size: of the textures; None: 1024, and as large as it takes from so near for one that was made for its mesh. rays: rounds, for pictures by rays; those in the studio, with stripes, relief or wires are always drawn."""
    view = View.of(device)
    fine = None if size else max(height / (2 * TAN * distance(*(s.box or (model.lo, model.hi)), s, width, height)) for s in shots) * min(1.0, frames / 20)
    draft = frames < 20
    seen = None if size else ((draft, *(repr((s, width, height)) for s in shots)), lambda P, N: _in_view(P, N, model, shots, width, height), draft)
    for m in model.meshes:
        if m.skin is not None:
            m.skin.seen = seen                           # of a texture larger than one window only the windows that show are made
    on = Loaded(view, model, size or 1024, plain=all(s.clay or s.stripes for s in shots), fine=fine, near=all(s.at is not None and s.zoom > 1 for s in shots))
    draw = Drawing(view, width, height)
    try:
        out = []
        for s in shots:
            draw.aim(on, s)
            if rays and not (s.studio or s.stripes or s.relief or s.wire):
                draw.trace(rays)
            else:
                draw.add(frames)
            out.append(draw.image())
        return out
    finally:
        draw.close()
        on.close()


def picture(model: Model, shot: Shot | None = None, width: int = 1280, height: int = 960, **k) -> np.ndarray:
    return pictures_of(model, [shot or Shot()], width, height, **k)[0]


__all__ = ["Drawing", "Loaded", "Shot", "View", "distance", "picture", "pictures_of", "replace"]
