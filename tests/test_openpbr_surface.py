"""The whole OpenPBR surface of a stuff (patina/model/surface.py, op_full in patina/preview/openpbr.wgsl): no light gained or lost, the shader is its reference, the arguments of stuff()."""

from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from patina.model import surface as S
from patina.preview import openpbr as O
from patina.shape import Model, box
from patina.shape.net import ShapeError
from patina.shape.stuff import READY, stuff

WHITE = {"base": (1.0, 1.0, 1.0)}


def returned(nv, turn=0.0, n=60000, seen=0.0, **inputs):
    """Light that a surface in a white room sends to one who looks at it, (3,): directions of the base's lobe, of the coat's and a cosine, weighed together."""
    v = np.array([np.sqrt(1 - nv * nv) * np.cos(turn), np.sqrt(1 - nv * nv) * np.sin(turn), nv])
    r = O.ready(v, seen, **inputs)
    i = np.arange(n) + 0.5
    xi = np.stack([i / n, i * 0.6180339887498949 % 1], -1)
    c, s = np.sqrt(xi[:, 0]), 2 * np.pi * xi[:, 1]
    lobes = [r.alpha, np.full(2, float(r.coat_alpha))]

    def density(l, a):  # noqa: E741
        h = l + v
        h = h / np.linalg.norm(h, axis=-1, keepdims=True)
        k = (h[:, 0] / a[0]) ** 2 + (h[:, 1] / a[1]) ** 2 + h[:, 2] ** 2
        return 1 / (np.pi * a[0] * a[1] * k * k) / (2 * (nv + np.sqrt((a[0] * v[0]) ** 2 + (a[1] * v[1]) ** 2 + nv * nv)))

    out = np.zeros(3)
    for l in (np.stack([c * np.cos(s), c * np.sin(s), np.sqrt(1 - xi[:, 0])], -1), *(O.reflected(v, a, xi)[0] for a in lobes)):  # noqa: E741
        p = np.maximum(l[:, 2], 0) / np.pi + sum(density(l, a) for a in lobes)
        out += np.where((l[:, 2] > 1e-6)[:, None], O.full(r, v, l, seen) / np.maximum(p, 1e-9)[:, None], 0).mean(0)
    return out


@pytest.mark.parametrize("nv", [0.15, 0.5, 0.98])
@pytest.mark.parametrize("rough", [0.1, 0.4, 1.0])
@pytest.mark.parametrize("what", [{}, {"metal": 1}, {"ior": 1.2}, {"ior": 2.2}, {"specular_weight": 0.4}, {"diffuse_rough": 1}, {"coat": 1}, {"coat": 0.5, "coat_rough": 0.4}, {"coat": 1, "coat_rough": 0.5, "metal": 1},
                                  {"fuzz": 1}, {"fuzz": 1, "fuzz_rough": 0.2, "coat": 1}, {"fuzz": 0.5, "fuzz_rough": 0.1, "metal": 1}], ids=str)
def test_white_furnace(what, rough, nv):
    """White in white light stays white, whatever lies on it."""
    assert returned(nv, rough=rough, **WHITE, **what) == pytest.approx(1.0, abs=0.012)


@pytest.mark.parametrize("turn", [0.0, 0.8, np.pi / 2])
@pytest.mark.parametrize("nv", [0.3, 0.6, 0.98])
def test_brushed_metal_keeps_its_light(nv, turn):
    """The energy of a stretched lobe is an estimate: good to 5 % for what is brushed, not for what is rough as chalk and brushed."""
    for rough, aniso in ((0.2, 0.9), (0.4, 0.7)):
        assert returned(nv, turn, rough=rough, metal=1, aniso=aniso, **WHITE) == pytest.approx(1.0, abs=0.05)


def test_no_layer_makes_light():
    rng = np.random.default_rng(1)
    for _ in range(40):
        x = rng.random(16)
        got = returned(0.05 + 0.95 * x[0], x[1] * 3, 20000, seen=x[15] * np.ones(3), base=tuple(rng.random(3)), metal=round(x[2]), rough=0.1 + 0.4 * x[3], specular_color=tuple(rng.random(3)), coat=x[4], coat_color=tuple(rng.random(3)),
                       coat_rough=x[5], coat_ior=1 + x[6], coat_dark=x[7], fuzz=x[8], fuzz_rough=x[9], diffuse_rough=x[10], specular_weight=x[11], ior=1 + 1.5 * x[12], aniso=0.8 * x[13], film=round(x[14]))
        assert (got < 1.01).all() and (got >= 0).all()


def test_metal_edge_tint():
    """specular_color is what the metal's rim is multiplied with at 82 degrees; straight on it does nothing."""
    f0, tint = np.array([0.9, 0.6, 0.3]), np.array([1.0, 0.7, 0.4])
    white, bent = (O.f82(f0, O.f82_bend(f0, t), np.array(1 / 7)) for t in (np.ones(3), tint))
    np.testing.assert_allclose(bent / white, tint, atol=1e-6)
    np.testing.assert_allclose(O.f82(f0, O.f82_bend(f0, tint), 1.0), f0)


def test_coat_darkens_and_tints():
    base = {"base": (0.5, 0.5, 0.5), "rough": 0.5}
    plain, dark, pale = (returned(0.9, **base, **k)[0] for k in ({"coat": 0.0}, {"coat": 1.0}, {"coat": 1.0, "coat_dark": 0.0}))
    assert dark < 0.85 * pale and pale < 1.03 * plain
    red = returned(0.9, **base, coat=1.0, coat_color=(1.0, 0.25, 0.25))
    assert red[1] < 0.4 * red[0]


def test_film():
    """Without a thickness it is not there; a quarter wave of low refraction on glass takes the reflection away, green most."""
    mu = np.linspace(0.05, 1, 24)
    bare = S.film_table([0.04] * 3, 0.0, 1.38, mu=mu)
    np.testing.assert_allclose(bare[:, 1], O.fresnel(mu, 1.5), atol=2e-3)
    f0 = ((1.7 - 1) / 2.7) ** 2
    lens = S.film_table([f0] * 3, 0.55 / 4 / 1.38, 1.38)[-1]
    assert lens.max() < 0.45 * f0 and lens[1] < lens[0] and lens[1] < lens[2]
    assert ((S.film_table([0.9, 0.5, 0.2], 0.3, 2.4) <= 1) & (S.film_table([0.9, 0.5, 0.2], 0.3, 2.4) >= 0)).all()


def test_shader_is_the_reference(gpu_device):
    import wgpu

    rng, k = np.random.default_rng(5), 4096
    unit = lambda x: x / np.linalg.norm(x, axis=-1, keepdims=True)  # noqa: E731
    v, l = (unit(rng.normal(size=(k, 3)) * [1, 1, 0] + [0, 0, 1] * rng.random((k, 1)) * 2 + [0, 0, 0.1]) for _ in range(2))  # noqa: E741
    x, c = rng.random((k, 16)), rng.random((k, 5, 3))
    s = {"base": c[:, 0], "metal": x[:, 0], "specular_color": c[:, 1], "rough": 0.08 + 0.92 * x[:, 1], "coat_color": c[:, 2], "coat": np.where(x[:, 2] < 0.3, 0, x[:, 2]), "fuzz_color": c[:, 3], "fuzz": np.where(x[:, 3] < 0.3, 0, x[:, 3]),
         "diffuse_rough": x[:, 4], "specular_weight": x[:, 5], "ior": 1.01 + 1.9 * x[:, 6], "aniso": np.where(x[:, 7] < 0.3, 0, 0.95 * x[:, 7]), "coat_rough": 0.05 + 0.95 * x[:, 8], "coat_ior": 1.05 + x[:, 9], "coat_dark": x[:, 10], "fuzz_rough": x[:, 11],
         "film": np.where(x[:, 12] < 0.5, 0, x[:, 13])}
    film = c[:, 4]
    rows = np.concatenate([s["base"], s["metal"][:, None], s["specular_color"], s["rough"][:, None], s["coat_color"], s["coat"][:, None], s["fuzz_color"], s["fuzz"][:, None],
                           *(s[n][:, None] for n in ("diffuse_rough", "specular_weight", "ior", "aniso", "coat_rough", "coat_ior", "coat_dark", "fuzz_rough")), s["film"][:, None], film, v, 0 * x[:, :1], l, 0 * x[:, :1]], 1).astype(np.float32)
    code = O.source() + """
struct Row { a: vec4<f32>, b: vec4<f32>, c: vec4<f32>, d: vec4<f32>, e: vec4<f32>, f: vec4<f32>, film: vec4<f32>, v: vec4<f32>, l: vec4<f32> };
@group(0) @binding(0) var<storage, read> rows: array<Row>;
@group(0) @binding(1) var<storage, read_write> res: array<vec4<f32>>;
@group(0) @binding(2) var t: texture_2d<f32>;
@compute @workgroup_size(64)
fn main(@builtin(global_invocation_id) id: vec3<u32>) {
    let r = rows[id.x];
    let s = OpSurface(r.a.xyz, r.a.w, r.b.xyz, r.b.w, r.c.xyz, r.c.w, r.d.xyz, r.d.w, r.e.x, r.e.y, r.e.z, r.e.w, r.f.x, r.f.y, r.f.z, r.f.w, r.film.x);
    res[id.x] = vec4<f32>(op_full(op_ready(s, r.v.xyz, r.film.yzw, t), r.v.xyz, r.l.xyz, r.film.yzw), 0.0);
}"""
    d, B, T, table = gpu_device, wgpu.BufferUsage, wgpu.TextureUsage, O.table()
    src, dst = d.create_buffer_with_data(data=rows.tobytes(), usage=B.STORAGE), d.create_buffer(size=k * 16, usage=B.STORAGE | B.COPY_SRC)
    size = (table.shape[1], table.shape[0], 1)
    tex = d.create_texture(size=size, format="rgba32float", usage=T.TEXTURE_BINDING | T.COPY_DST)
    d.queue.write_texture({"texture": tex}, np.ascontiguousarray(table), {"offset": 0, "bytes_per_row": 16 * size[0]}, size)
    pipe = d.create_compute_pipeline(layout="auto", compute={"module": d.create_shader_module(code=code), "entry_point": "main"})
    bg = d.create_bind_group(layout=pipe.get_bind_group_layout(0), entries=[{"binding": 0, "resource": {"buffer": src}}, {"binding": 1, "resource": {"buffer": dst}}, {"binding": 2, "resource": tex.create_view()}])
    enc = d.create_command_encoder()
    cp = enc.begin_compute_pass()
    cp.set_pipeline(pipe)
    cp.set_bind_group(0, bg)
    cp.dispatch_workgroups(k // 64)
    cp.end()
    d.queue.submit([enc.finish()])
    got = np.frombuffer(d.queue.read_buffer(dst), np.float32).reshape(k, 4)[:, :3]
    want = O.full(O.ready(v, film, **s), v, l, film)
    assert (want > 0).any(1).mean() > 0.9
    np.testing.assert_allclose(got, want, rtol=6e-3, atol=3e-4)


# ------------------------------------------------------------------ the arguments


def test_defaults_are_those_of_openpbr():
    for arg, (name, default, lo, hi, doc) in S.INPUTS.items():
        assert getattr(S.Surface(), name) == default and doc
        assert lo is S.COLOUR or lo <= default <= hi
    assert S.Surface().changed() == {}


def test_a_stuff_without_them_is_what_it_was():
    assert stuff("a", "#808080", coat=1).surface is None
    old = ("grey", "paint", "enamel", "steel", "cast", "chrome", "brass", "rubber", "glass", "lit")
    assert all(READY[k].surface is None for k in old)


def test_arguments():
    k = stuff("a", "#808080", 0.4, 1, anisotropy=0.6, anisotropy_turn=90, coat_colour="#ffffff")
    assert k.surface.changed() == {"specular_roughness_anisotropy": 0.6, "geometry_tangent": 90.0}
    m = Model()
    m.stuff("b", "#808080", fuzz=0.5, fuzz_colour=(0.2, 0.1, 0))
    assert m.stuffs["b"].surface.fuzz_color == (0.2, 0.1, 0.0)
    for bad in ({"ior": 0.9}, {"fuzz": 1.5}, {"film_thick": 80}, {"coat_colour": (2, 0, 0)}):
        with pytest.raises(ShapeError):
            stuff("a", "#808080", **bad)


def test_all_arguments_reach_stuff():
    """Model.stuff hands on every argument, in the right order."""
    import inspect

    a, b = (list(inspect.signature(f).parameters) for f in (stuff, Model.stuff))
    assert [x for x in a if x not in ("doc", "base")] == b[1:]
    said = {k: (0.1, 0.2, 0.3) if lo is S.COLOUR else (lo + hi) / 3 + 0.1 for k, (_, _, lo, hi, _) in S.INPUTS.items()}
    m = Model()
    m.stuff("all", "#808080", **said)
    for k, v in said.items():
        assert getattr(m.stuffs["all"].surface, S.INPUTS[k][0]) == pytest.approx(v), k


# ------------------------------------------------------------------ in the sheet


def _drawn(**k):
    from patina.model.view import Shot, picture

    m = Model()
    m.stuff("s", **k)
    m.add("block", box(0.1, 0.1, 0.1, round=0.02).move(z=0.05), "s")
    return picture(m.build(), Shot(yaw=30, pitch=20), 160, 120, frames=6).astype(float)


def test_sheet_with_defaults_is_close_to_the_plain_one(gpu_device):
    """The same grey plastic with and without an argument that changes nothing."""
    a, b = _drawn(colour="#8c8c8a", rough=0.5), _drawn(colour="#8c8c8a", rough=0.5, ior=1.5)
    assert np.abs(a - b).mean() < 2.5 and np.abs(a - b).max() > 0


def test_sheet_shows_them(gpu_device):
    dark = _drawn(colour="#101010", rough=0.6, ior=1.5)
    assert _drawn(colour="#101010", rough=0.6, fuzz=1.0).mean() > dark.mean() + 0.5
    assert np.abs(_drawn(colour="#a0a0a0", rough=0.4, metal=1, anisotropy=0.8) - _drawn(colour="#a0a0a0", rough=0.4, metal=1, anisotropy=0.8, anisotropy_turn=90)).max() > 15


def test_a_skin_says_it_for_every_place(tmp_path, gpu_device):
    """Values of a recipe with the names of OpenPBR are multiplied with those of the stuff; the recipe alone turns the full surface on."""
    from patina.model.build import pictures

    f = tmp_path / "spots.pat"
    f.write_text("coat_weight = fbm(freq=4).smoothstep(0.45, 0.55)\nspecular_weight = coat_weight * 0 + 0.5\nmaterial(albedo=color(0.2, 0.2, 0.2), roughness=0.5, metallic=0, height=0)\n")
    m = Model()
    m.stuff("s", picture=f, size=0.1, coat=1)
    m.add("block", box(0.1, 0.1, 0.1).move(z=0.05), "s")
    assert m.stuffs["s"].surface == S.Surface()
    got = pictures(m.build().meshes[0], 64)
    assert got["coat_weight"].min() < 0.01 and got["coat_weight"].max() > 0.99 and got["specular_weight"].mean() == pytest.approx(0.5)
    numbers, films = S.table([m.stuffs["s"], SimpleNamespace(surface=None, coat=0.0)])
    assert numbers.shape == (2, 20) and numbers[0, 3] == 1 and numbers[1, 3] == 0 and not films.any()


def test_a_number_in_a_recipe_belongs_into_the_stuff(tmp_path):
    f = tmp_path / "a.pat"
    f.write_text("specular_weight = 0.5   # half\nmaterial(albedo=color(0.2, 0.2, 0.2), roughness=0.5, metallic=0, height=0)\n")
    with pytest.raises(ShapeError, match="specular="):
        stuff("s", picture=f)


# ------------------------------------------------------------------ in files


def _exported(tmp_path, **k):
    from patina.export.glb import read_glb
    from patina.model.export import export_model

    m = Model()
    m.stuff("s", **k)
    m.add("block", box(0.1, 0.1, 0.1).move(z=0.05), "s")
    r = export_model(m.build(), {}, "t", tmp_path, size=64, format="usda+glb")
    doc, _ = read_glb(tmp_path / "t.glb")
    usd = (tmp_path / "material.usda").read_text()
    inputs = {ln.split("inputs:")[1].split(" =")[0]: ln.split("= ")[1] for ln in usd.splitlines() if "inputs:" in ln}
    return inputs, doc, [w["code"] for w in r.warnings], r


def test_an_old_stuff_is_written_as_before(tmp_path, gpu_device):
    inputs, doc, codes, r = _exported(tmp_path, colour="#8f2219", rough=0.4, coat=1)
    assert "bsdf_model" not in inputs and not any("coat" in k for k in inputs)
    assert doc["materials"][0]["extensions"] == {"KHR_materials_clearcoat": {"clearcoatFactor": 1.0, "clearcoatRoughnessFactor": 0.03}}
    assert "W619" not in codes


def test_remix_and_gltf_get_all_of_it(tmp_path, gpu_device):
    inputs, doc, codes, _ = _exported(tmp_path, colour="#8f2219", rough=0.4, coat=0.8, coat_rough=0.2, coat_colour=(1.0, 0.9, 0.8), ior=1.7, specular=0.5, diffuse_rough=0.6, fuzz=0.5, fuzz_colour=(0.4, 0.2, 0.2), fuzz_rough=0.3,
                                      film=1, film_thick=0.12, film_ior=1.38)
    want = {"bsdf_model": "1", "base_diffuse_roughness": "0.6", "specular_ior": "1.7", "specular_weight": "0.5", "clear_coat_weight": "0.8", "clear_coat_roughness": "0.2", "clear_coat_color": "(1.0, 0.9, 0.8)", "clear_coat_ior": "1.6",
            "clear_coat_darkening": "1.0", "fuzz_weight": "0.5", "fuzz_color": "(0.4, 0.2, 0.2)", "fuzz_roughness": "0.3", "enable_thin_film": "1", "thin_film_thickness_constant": "120.0", "thin_film_ior": "1.38"}
    assert {k: inputs.get(k) for k in want} == want and "W619" not in codes
    e = doc["materials"][0]["extensions"]
    assert set(e) == set(doc["extensionsUsed"]) == {f"KHR_materials_{x}" for x in ("specular", "ior", "clearcoat", "sheen", "iridescence")}
    assert e["KHR_materials_sheen"]["sheenColorFactor"] == pytest.approx([0.2, 0.1, 0.1]) and e["KHR_materials_iridescence"]["iridescenceThicknessMaximum"] == pytest.approx(120)


def test_names_are_those_of_the_mdl():
    """Every input that is written is one that Remix reads: names from its documents (Remix Plus, EnergyConservingBsdf.md, ClearCoatMaterial.md, AperturePBR_Opacity.mdl)."""
    known = {"base_diffuse_roughness", "specular_weight", "specular_color", "specular_ior", "specular_occlusion_texture", "anisotropy_constant", "anisotropy_texture", "clear_coat_weight", "clear_coat_roughness", "clear_coat_color",
             "clear_coat_ior", "clear_coat_darkening", "clear_coat_weight_texture", "clear_coat_weight_texture_channel", "fuzz_weight", "fuzz_color", "fuzz_roughness", "enable_thin_film", "thin_film_thickness_constant", "thin_film_ior"}
    k = stuff("a", "#808080", 0.4, coat=1, specular=0.5, specular_colour="#ff0000", ior=1.4, anisotropy=0.5, diffuse_rough=1, fuzz=1, film=1)
    here = np.linspace(0, 1, 16).reshape(4, 4)
    a, b = S.to_remix(k, np.full((4, 4), 0.4), {})[1], S.to_remix(k, np.full((4, 4), 0.4), dict.fromkeys(S.PLACES, here))[1]
    assert set(a) | set(b) == known


@pytest.mark.parametrize("a", [0.2, 0.5, 0.9])
def test_a_brushed_highlight_is_as_long_everywhere(a):
    """The two alphas of OpenPBR come out of the numbers written for Remix (alpha x (1 + a), alpha x (1 - a)) and for glTF (mix(alpha, 1, strength^2), alpha)."""
    k, r = stuff("a", "#808080", 0.4, 1, anisotropy=a), np.full((2, 2), 0.4)
    want = np.array(S.aniso_split(a)) * 0.16
    rough, inputs, _, lost = S.to_remix(k, r, {})
    x = inputs["anisotropy_constant"]
    np.testing.assert_allclose([rough[0, 0] ** 2 * (1 + x), rough[0, 0] ** 2 * (1 - x)], want, rtol=1e-6)
    rough, e, _ = S.to_gltf(k, r, {})
    s = e["KHR_materials_anisotropy"]["anisotropyStrength"]
    np.testing.assert_allclose([rough[0, 0] ** 2 * (1 - s * s) + s * s, rough[0, 0] ** 2], want, rtol=1e-6)
    assert not lost and S.to_remix(replace(k, surface=S.Surface(specular_roughness_anisotropy=a, geometry_tangent=90)), r, {})[1]["anisotropy_constant"] == -x
    assert "along u" in S.to_remix(replace(k, surface=S.Surface(specular_roughness_anisotropy=a, geometry_tangent=30)), r, {})[3][0]


def test_places_become_textures(tmp_path, gpu_device):
    f = tmp_path / "spots.pat"
    f.write_text("coat_weight = fbm(freq=4).smoothstep(0.45, 0.55)\nspecular_weight = coat_weight * 0.5 + 0.5\nspecular_roughness_anisotropy = coat_weight * 1\nmaterial(albedo=color(0.2, 0.2, 0.2), roughness=0.5, metallic=0, height=0)\n")
    out = tmp_path / "out"
    inputs, doc, codes, r = _exported(out, picture=f, size=0.1, coat=1, anisotropy=0.8)
    for k, what in (("clear_coat_weight_texture", "coat_weight"), ("specular_occlusion_texture", "specular_occlusion"), ("anisotropy_texture", "anisotropy")):
        assert inputs[k] == f"@./textures/t_s_{what}.dds@ (" and (out / "textures" / f"t_s_{what}.dds").is_file()
    e = doc["materials"][0]["extensions"]
    assert "clearcoatTexture" in e["KHR_materials_clearcoat"] and "specularTexture" in e["KHR_materials_specular"] and e["KHR_materials_anisotropy"]["anisotropyStrength"] == 1.0


# ------------------------------------------------------------------ fine grain


def test_finer_turns_lost_bumps_into_roughness(tmp_path, gpu_device):
    f = tmp_path / "grain.pat"
    f.write_text("h = fbm3d(thing.position, scale=5000, octaves=1).levels(0.2, 0.8)\ncoat_weight = h * 1\nmaterial(base=surface(albedo=color(0.05, 0.05, 0.05), roughness=0.4, metallic=0, height=0), "
                 "layers=[layer('grain', surface(albedo=color(0.05, 0.05, 0.05), roughness=0.4, metallic=0), mask=h, height=add(thickness=0.00007))])\n")

    def fields(**k):
        m = Model()
        m.stuff("s", colour="#222222", skin=f, pixel=0.00002, **k)
        m.add("b", box(0.025, 0.015, 0.01), "s")
        return m.build().meshes[0].skin.evaluate(256, gpu_device).fields

    a, b = fields(), fields(finer=2)
    assert {k: v.shape for k, v in a.items()} == {k: v.shape for k, v in b.items()}
    assert a["roughness"].mean() == pytest.approx(0.4, abs=1e-3) and b["roughness"].mean() > 0.42
    np.testing.assert_allclose(np.linalg.norm(b["normal"][..., :3], axis=-1), 1, atol=1e-4)
    with pytest.raises(ShapeError, match="finer"):
        stuff("s", "#222222", finer=2)
