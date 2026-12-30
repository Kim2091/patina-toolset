"""Asset export: mesh USD writer, mod.usda, GLB, and the offline check of the mod against a numpy model of
the Remix runtime (patina/usd/runtime_model.py), in place of an in-game test.

The chain test builds a material whose normal map comes from an analytic world-space height field, writes it
through the real exporter (octahedral DDS/PNG, asset.usda, mod.usda), reads the files back through pxr (Blender's
bundled Python) and through the runtime model (v flip on load, the runtime's triangle order, genTangSpace from
the USD's own points and UVs, octahedral decode), and compares the shaded normal with the analytic one. It also
checks that every texel centre lands, through the USD's UVs, on the 3D point the UV-space raster put there (the
"aligned wear" half), that units follow the profile, and that the winding agrees with the normals.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from mesh_helpers import ROOT, blender_or_skip, cache_dir  # noqa: F401  (fixture)
from patina.export import usd as U
from patina.export.asset import resolve_settings, write_asset_files
from patina.export.glb import accessor_array, read_glb, write_glb
from patina.mesh import raster, uv
from patina.testing import mesh_samples
from patina.usd import mesh as M
from patina.usd import runtime_model as RT
from patina.usd.profiles import get_profile

SCRIPT = ROOT / "scripts" / "validate_asset_mod.py"


def _blender_py() -> Path | None:
    for d in (ROOT, *ROOT.parents):
        p = d / "toolchain" / "blender-5.2.6-linux-x64" / "5.2" / "python" / "bin" / "python3.13"
        if p.is_file():
            return p
    return None


BLENDER_PY = _blender_py()
needs_pxr = pytest.mark.skipif(BLENDER_PY is None, reason="Blender's bundled pxr not fetched (toolchain/)")


def pxr_report(out: Path, arrays: bool = True) -> tuple[int, dict]:
    args = [str(BLENDER_PY), "-I", str(SCRIPT), str(out)] + (["--arrays"] if arrays else [])
    r = subprocess.run(args, capture_output=True, text=True, timeout=180)
    try:
        return r.returncode, json.loads(r.stdout)
    except json.JSONDecodeError:
        raise AssertionError(r.stdout[-2000:] + r.stderr[-2000:]) from None


# --------------------------------------------------------------------------- runtime model and names


def test_named_hash_model_matches_strtoull():
    assert RT.named_hash("mesh_683E86E4F49FBCCE", "mesh_") == 0x683E86E4F49FBCCE
    assert RT.named_hash("mat_ammo_crate", "mat_") == 0xA          # 'a' parses, 'm' stops it
    assert RT.named_hash("mat_painted_metal", "mat_") == 0
    assert RT.named_hash("mat_0x1F", "mat_") == 0x1F
    assert RT.named_hash("Looks", "mat_") == 0


@pytest.mark.parametrize("name", ["ammo_crate", "barrel", "crate", "dirt", "E7", "a", "f00d", "painted metal",
                                  "steel", "x9", "_x"])
def test_asset_material_prim_is_never_a_named_key(name):
    prim = U.material_prim(name)
    assert prim.startswith("mat_") and RT.named_hash(prim, "mat_") == 0, prim


def test_material_prim_keeps_safe_names():
    assert U.material_prim("painted metal") == "mat_painted_metal"
    assert U.material_prim("ammo_crate") == "mat_patina_ammo_crate"


def test_check_finds_names_that_remix_reads_as_numbers(tmp_path, capsys):
    """a room put together by hand: mat_dyno_floor and mat_dyno_siding were one material in the game"""
    from patina.cli import main

    good = 'over "mat_6A9474D3CF7EFDE1"\n{\n}\ndef Material "mat_room_dyno_floor"\n{\n}\ndef Material "mat_painted"\n{\n}\ndef Material "mat_0_x"\n{\n}\n'
    (tmp_path / "room.usda").write_text("#usda 1.0\n" + good)
    assert main(["check", str(tmp_path)]) == 0 and "1 USD file" in capsys.readouterr().out
    bad = 'def Scope "Looks"\n{\n    def Material "mat_dyno_floor"\n    {\n    }\n    def Material "mat_dyno_siding" (\n    )\n    {\n    }\n}\n'
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "walls.usda").write_text("#usda 1.0\n" + good + bad)
    found = U.names_read_as_ids((tmp_path / "sub" / "walls.usda").read_text())
    assert [(n, d) for _, n, d in found] == [("mat_dyno_floor", "D"), ("mat_dyno_siding", "D")]
    assert all(RT.named_hash(n, "mat_") == int(d, 16) for _, n, d in found)
    assert main(["check", str(tmp_path)]) != 0
    said = capsys.readouterr().out
    assert said.count("E620") == 2 and "mat_patina_dyno_floor" in said and "walls.usda:" in said


def test_mesh_hash_parsing():
    assert M.mesh_hash("mesh_683e86e4f49fbcce") == "683E86E4F49FBCCE"
    assert M.mesh_hash("683E86E4F49FBCCE") == "683E86E4F49FBCCE"
    for bad in ("mesh_683E86E4F49FBCC", "mat_683E86E4F49FBCCE", "mesh_683E86E4F49FBCCG", ""):
        with pytest.raises(ValueError):
            M.mesh_hash(bad)


def test_runtime_triangle_order_and_front_face():
    t = np.array([[0, 1, 2]])
    assert RT.runtime_triangles(t, "rightHanded").tolist() == [[0, 2, 1]]
    assert RT.runtime_triangles(t, "leftHanded").tolist() == [[0, 1, 2]]
    assert RT.front_face("rightHanded") == "clockwise"


def test_gen_tang_space_on_a_plain_quad():
    # a unit quad in XY, u along +x, USD v along +y: runtime v' = 1 - v runs along -y
    pos = np.array([[[0, 0, 0], [1, 0, 0], [1, 1, 0]]], float)
    st = np.array([[[0, 0], [1, 0], [1, 1]]], float)
    T, B, bad = RT.gen_tang_space(RT.runtime_uv(st), pos, np.array([[0, 0, 1.0]]))
    assert not bad.any()
    assert np.allclose(T, [[1, 0, 0]]) and np.allclose(B, [[0, -1, 0]])   # B points down the image


def test_octa_decode_inverts_the_exporter_encode():
    from patina.export.mips import octa_encode

    rng = np.random.default_rng(1)
    n = rng.normal(size=(500, 3))
    n[:, 2] = np.abs(n[:, 2]) + 0.05
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    back = RT.octa_decode_hemisphere(octa_encode(n))
    assert np.max(np.linalg.norm(back - n, axis=1)) < 1e-6


# --------------------------------------------------------------------------- USD text


def _quad_mesh(**kw):
    p = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]], float)
    return M.MeshData(name="q", points=p, normals=np.tile([0, 0, 1.0], (4, 1)), st=p[:, :2],
                      triangles=np.array([[0, 1, 2], [0, 2, 3]]), **kw)


def test_mesh_prim_text():
    t = M.mesh_prim(_quad_mesh(material="/A/Looks/mat_patina_a"))
    for line in ('uniform token orientation = "rightHanded"', "uniform bool doubleSided = 0",
                 'uniform token subdivisionScheme = "none"', "normal3f[] normals =", 'interpolation = "vertex"',
                 "texCoord2f[] primvars:st =", "point3f[] points =", "rel material:binding = </A/Looks/mat_patina_a>",
                 'prepend apiSchemas = ["MaterialBindingAPI"]', "int[] faceVertexCounts = [3, 3]",
                 "int[] faceVertexIndices = [0, 1, 2, 0, 2, 3]"):
        assert line in t, line
    assert "primvars:normals" not in t and "tangent" not in t


def test_mesh_prim_subsets_must_partition():
    ok = _quad_mesh(subsets=[M.Subset("a", np.array([0]), "/A/m1"), M.Subset("b", np.array([1]), "/A/m2")])
    t = M.mesh_prim(ok)
    assert t.count('def GeomSubset') == 2 and 'familyName = "materialBind"' in t and "familyType = \"partition\"" in t
    with pytest.raises(ValueError, match="exactly once"):
        M.mesh_prim(_quad_mesh(subsets=[M.Subset("a", np.array([0]))]))
    with pytest.raises(ValueError, match="exactly once"):
        M.mesh_prim(_quad_mesh(subsets=[M.Subset("a", np.array([0, 1])), M.Subset("b", np.array([1]))]))
    with pytest.raises(ValueError, match="rightHanded"):
        M.mesh_prim(_quad_mesh(orientation="leftHanded"))
    bad = _quad_mesh()
    bad.points = bad.points.copy()
    bad.points[0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        M.mesh_prim(bad)


def test_mod_usda_layout():
    t = M.mod_usda("mesh_683e86e4f49fbcce", "asset.usda", "ammo crate", stage_metadata="")
    assert 'def Xform "mesh_683E86E4F49FBCCE"' in t
    assert "int preserveOriginalDrawCall = 0" in t
    assert 'def Xform "replacement" (\n                prepend references = @./asset.usda@</ammo_crate>' in t


def test_profiles():
    fo4 = get_profile("remix:fallout4")
    assert fo4.units_per_metre == 70 and fo4.up_axis == "Z" and fo4.orientation == "rightHanded"
    assert np.allclose(fo4.points([[1.0, 2.0, 3.0]]), [[70, 140, 210]])
    assert "metersPerUnit = 0.0142857142857" in fo4.stage_metadata()
    from patina.mesh.ghost import PROFILES as GHOST

    assert GHOST["remix:fallout4"]["units_per_metre"] == fo4.units_per_metre     # export and ghost agree


def test_resolve_settings():
    s = resolve_settings({"export": {"replaces": "mesh_683e86e4f49fbcce", "format": "usda"}}, format="glb")
    assert s["replaces"] == "683E86E4F49FBCCE" and s["format"] == "glb" and s["profile"] == "remix:fallout4"
    from patina.export import ExportError

    for bad in ({"replaces": "mesh_1"}, {"textures": "png"}, {"format": "obj"}, {"profile": "remix"},
                {"subsets": "x"}):
        with pytest.raises(ExportError) as e:
            resolve_settings({"export": bad})
        assert e.value.code == "E603"


# --------------------------------------------------------------------------- recipe language


def test_export_statement_compiles(tmp_path):
    from patina.lang.asset import compile_asset

    src = ('b = box(size=(0.3, 0.2, 0.1))\nprop = mesh(parts=[b])\n'
           'export(format="usda", replaces="mesh_683e86e4f49fbcce", subsets="parts")\n')
    r = compile_asset(src, str(tmp_path / "x.asset"))
    assert r.ok, r.diagnostics
    assert r.ir["export"]["replaces"] == "mesh_683E86E4F49FBCCE" and r.ir["export"]["subsets"] == "parts"
    assert r.ir["export"]["profile"] == "remix:fallout4" and r.ir["export"]["displacement"] is False
    plain = compile_asset("b = box(size=(0.3, 0.2, 0.1))\nprop = mesh(parts=[b])\n", str(tmp_path / "y.asset"))
    assert "export" not in plain.ir and plain.mesh_hash == r.mesh_hash      # export never changes the mesh key


@pytest.mark.parametrize("call,code", [('export(replaces="mesh_123")', "E205"), ('export(format="obj")', "E205"),
                                       ('export(textures="png")', "E205"), ("export(double_sided=1)", "E204"),
                                       ("export()\nexport()", "E214")])
def test_export_statement_errors(tmp_path, call, code):
    from patina.lang.asset import compile_asset

    r = compile_asset(f"b = box(size=(0.3, 0.2, 0.1))\nprop = mesh(parts=[b])\n{call}\n", str(tmp_path / "x.asset"))
    assert code in [d.code for d in r.diagnostics]
    assert r.mesh_ok                       # a bad export(...) never stops the mesh build


# --------------------------------------------------------------------------- GLB


def test_glb_roundtrip(tmp_path):
    fm = mesh_samples.beveled_box_pair()
    L = uv.pack(fm, 128, padding=2)
    m = L.mesh
    png = np.zeros((4, 4, 3), np.uint8)
    from patina.export.glb import png_bytes

    p = tmp_path / "x.glb"
    n = write_glb(p, "x", m.position, m.normal, m.uv, m.triangles, base_color_png=png_bytes(png),
                  metallic_roughness_png=png_bytes(png), occlusion_png=None)
    assert p.stat().st_size == n and n % 4 == 0
    doc, binary = read_glb(p)
    prim = doc["meshes"][0]["primitives"][0]
    pos = accessor_array(doc, binary, prim["attributes"]["POSITION"])
    nrm = accessor_array(doc, binary, prim["attributes"]["NORMAL"])
    tex = accessor_array(doc, binary, prim["attributes"]["TEXCOORD_0"])
    idx = accessor_array(doc, binary, prim["indices"]).reshape(-1, 3)
    assert np.allclose(pos[:, 0], m.position[:, 0]) and np.allclose(pos[:, 1], m.position[:, 2])
    assert np.allclose(pos[:, 2], -m.position[:, 1])                      # Z-up -> Y-up
    assert np.allclose(tex[:, 1], 1 - m.uv[:, 1])                          # v down in glTF
    assert np.array_equal(idx, m.triangles)
    a, b, c = (pos[idx[:, i]].astype(np.float64) for i in range(3))
    agree = np.einsum("ij,ij->i", np.cross(b - a, c - a), nrm[idx[:, 0]] + nrm[idx[:, 1]] + nrm[idx[:, 2]])
    assert np.all(agree > 0)                                               # CCW front faces, as glTF wants
    acc = doc["accessors"][prim["attributes"]["POSITION"]]
    assert np.allclose(acc["min"], pos.min(0)) and np.allclose(acc["max"], pos.max(0))
    assert "normalTexture" not in doc["materials"][0] and "MikkTSpace" in doc["asset"]["extras"]["normal_map"]


# --------------------------------------------------------------------------- the offline mod check

K = np.array([31.0, -17.0, 23.0])     # rad/m: a height wave with a gradient along every axis
AMP = 0.004                           # m: slope up to AMP * |K| ~ 0.17


def _height_grad(p):
    return AMP * np.cos(p @ K)[..., None] * K


def _transform_islands(mesh):
    """Mirror island 1 in u, island 2 in v, turn island 3 by 180 degrees (same footprint, so the pack stays
    overlap-free): the runtime must get the tangent frame right on mirrored and turned islands."""
    import dataclasses

    uvs = mesh.uv.astype(np.float64).copy()
    done = []
    for k, how in ((1, "u"), (2, "v"), (3, "uv")):
        tris = np.nonzero(mesh.tri_island == k)[0]
        if len(tris) == 0:
            continue
        vs = np.unique(mesh.triangles[tris])
        lo, hi = uvs[vs].min(0), uvs[vs].max(0)
        if "u" in how:
            uvs[vs, 0] = lo[0] + hi[0] - uvs[vs, 0]
        if "v" in how:
            uvs[vs, 1] = lo[1] + hi[1] - uvs[vs, 1]
        done.append(k)
    return dataclasses.replace(mesh, uv=uvs.astype(np.float32)), done


def _patina_frame(mesh, tid, n):
    """Per texel: T along dP/du, B along dP/dv' (v' = 1 - v, down the image), orthonormalised around n with B's
    sign kept (solved directly, independent of runtime_model.gen_tang_space)."""
    t = mesh.triangles[tid]
    P = mesh.position.astype(np.float64)[t]                    # (N, 3, 3)
    q = mesh.uv.astype(np.float64)[t].copy()
    q[..., 1] = 1.0 - q[..., 1]
    E = np.stack([P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]], axis=1)        # (N, 2, 3)
    D = np.stack([q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]], axis=1)        # (N, 2, 2) rows (du, dv')
    J = np.linalg.solve(D, E)                                            # rows dP/du, dP/dv'
    dpu, dpv = J[:, 0], J[:, 1]
    T = dpu - np.sum(dpu * n, 1, keepdims=True) * n
    T /= np.linalg.norm(T, axis=1, keepdims=True)
    B = np.cross(n, T)
    B *= np.where(np.sum(B * dpv, 1) < 0, -1.0, 1.0)[:, None]
    return T, B


def _chain_export(tmp_path, device, fm, size=256, octa_env=None, monkeypatch=None):
    L = uv.pack(fm, size, padding=4)
    mesh, turned = _transform_islands(L.mesh)
    maps = raster.rasterize(mesh, size, device=device)
    assert maps.overlap_texels == 0
    cov = maps["coverage"] > 0.5
    rows, cols = np.nonzero(cov)
    P = maps["position"][rows, cols, :3].astype(np.float64)
    N = maps["normal_ws"][rows, cols, :3].astype(np.float64)
    N /= np.linalg.norm(N, axis=1, keepdims=True)
    tid = maps["triangle_id"][rows, cols].astype(np.int64) - 1
    T, B = _patina_frame(mesh, tid, N)
    g = _height_grad(P)
    n_ts = np.stack([-np.sum(g * T, 1), -np.sum(g * B, 1), np.ones(len(P))], 1)
    n_ts /= np.linalg.norm(n_ts, axis=1, keepdims=True)
    F = {"albedo": np.full((size, size, 4), 0.5, np.float32), "normal": np.zeros((size, size, 4), np.float32),
         "roughness": np.full((size, size), 0.5, np.float32), "metallic": np.zeros((size, size), np.float32),
         "height": np.zeros((size, size), np.float32), "emissive": np.zeros((size, size, 4), np.float32),
         "ao": np.ones((size, size), np.float32)}
    F["normal"][..., 2] = 1.0
    F["normal"][rows, cols, :3] = n_ts
    st = resolve_settings({}, replaces="mesh_683E86E4F49FBCCE")
    if octa_env:
        monkeypatch.setenv("PATINA_OCTA_Y", octa_env)
    out = tmp_path / "mod"
    out.mkdir()
    files, warns, mo, ph, _t = write_asset_files(device, out, "chain", mesh, F, {}, size, st,
                                                 get_profile("remix:fallout4"))
    expected = N - g + np.sum(g * N, 1, keepdims=True) * N       # N minus the tangential height gradient
    expected /= np.linalg.norm(expected, axis=1, keepdims=True)
    return dict(out=out, mesh=mesh, rows=rows, cols=cols, P=P, tid=tid, expected=expected, turned=turned,
                size=size, files=files, warns=warns)


def _runtime_view(c, rep):
    """What the runtime model makes of the files: per sampled texel, the world point its UV maps to and the
    shaded normal from the exported normal map."""
    m = rep["meshes"][0]["meshes"][0]
    arr = m["arrays"]
    pts = np.asarray(arr["points"], np.float64)
    nrm = np.asarray(arr["normals"], np.float64)
    st = np.asarray(arr["st"], np.float64)
    tri_rt = RT.runtime_triangles(arr["faceVertexIndices"], m["orientation"])
    uvr = RT.runtime_uv(st)
    size = c["size"]
    t = tri_rt[c["tid"]]                                       # same face order as the frozen mesh
    q = uvr[t]                                                 # (N, 3, 2)
    x = np.stack([(c["cols"] + 0.5) / size, (c["rows"] + 0.5) / size], 1)
    # barycentrics of the texel centre in the runtime's UV triangle
    d1, d2, dx = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0], x - q[:, 0]
    det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    b1 = (dx[:, 0] * d2[:, 1] - dx[:, 1] * d2[:, 0]) / det
    b2 = (d1[:, 0] * dx[:, 1] - d1[:, 1] * dx[:, 0]) / det
    bary = np.stack([1 - b1 - b2, b1, b2], 1)
    side = np.linalg.norm(q[:, [2, 0, 1]] - q[:, [1, 2, 0]], axis=2)                         # opposite each corner
    inside = (bary * np.abs(det)[:, None] / side).min(1) * size                             # texels to the nearest side, negative: outside
    world = np.einsum("ni,nij->nj", bary, pts[t]) / 70.0
    n_interp = np.einsum("ni,nij->nj", bary, nrm[t])
    n_interp /= np.linalg.norm(n_interp, axis=1, keepdims=True)
    T, B, bad = RT.gen_tang_space(uvr[t], pts[t], n_interp)
    img = np.asarray(Image.open(c["out"] / "png" / "chain_normal.png").convert("RGB"), np.float64) / 255.0
    rg = img[c["rows"], c["cols"], :2]
    shaded = RT.shade_normal(T, B, n_interp, RT.octa_decode_hemisphere(rg))
    hand = np.sign(np.einsum("ij,ij->i", np.cross(T, B), n_interp))
    return dict(m=m, pts=pts, nrm=nrm, st=st, idx=np.asarray(arr["faceVertexIndices"]).reshape(-1, 3), inside=inside,
                world=world, shaded=shaded, bad=bad, hand=hand)


def _angles(a, b):
    return np.degrees(np.arccos(np.clip(np.einsum("ij,ij->i", a, b), -1, 1)))


@needs_pxr
@pytest.mark.parametrize("sample", ["cylinder", "beveled_box_pair"])
def test_offline_mod_chain(tmp_path, gpu_device, sample):
    fm = mesh_samples.SAMPLES[sample]()
    c = _chain_export(tmp_path, gpu_device, fm)
    assert len(c["turned"]) == 3
    rc, rep = pxr_report(c["out"])
    assert rc == 0 and rep["problems"] == [], rep["problems"]
    rv = _runtime_view(c, rep)
    m, mesh = rv["m"], c["mesh"]

    # structure the runtime needs
    assert rep["meshes"][0]["hash"] == "683E86E4F49FBCCE" and rep["meshes"][0]["preserveOriginalDrawCall"] == 0
    assert m["orientation_authored"] and m["doubleSided_authored"] and m["subdivisionScheme"] == "none"
    assert m["normals"]["interpolation"] == "vertex" and m["uv"]["name"] == "primvars:st"
    assert np.allclose(m["relative_transform"], np.eye(4))
    assert m["material"]["named_key"] == 0 and m["material"]["encoding"] == 0
    assert set(m["material"]["textures"]) == {"diffuse_texture", "normalmap_texture", "reflectionroughness_texture",
                                              "metallic_texture"}     # no height: atlases get no displacement

    # units (Fallout 4: 70 per metre, Z up, no rotation) and the face order the per-texel ids rely on
    assert np.allclose(rv["pts"] / 70.0, mesh.position, atol=1e-6)
    assert np.array_equal(rv["idx"], mesh.triangles)
    assert np.allclose(rv["st"], mesh.uv, atol=1e-7)

    # winding: the authored triangles are counter-clockwise seen from where the normals point; the runtime's
    # own order (i0, i2, i1) is clockwise from there, and it marks clockwise as the front for rightHanded
    p, idx = rv["pts"], rv["idx"]
    nsum = rv["nrm"][idx].sum(1)
    assert np.all(np.einsum("ij,ij->i", np.cross(p[idx[:, 1]] - p[idx[:, 0]], p[idx[:, 2]] - p[idx[:, 0]]), nsum) > 0)
    tr = RT.runtime_triangles(idx.reshape(-1), m["orientation"])
    assert np.all(np.einsum("ij,ij->i", np.cross(p[tr[:, 1]] - p[tr[:, 0]], p[tr[:, 2]] - p[tr[:, 0]]), nsum) < 0)
    assert RT.front_face(m["orientation"]) == "clockwise"

    # aligned: every covered texel centre lies in its triangle in the runtime's UVs, at the raster's 3D point
    assert rv["inside"].min() > -1 / 256                       # the raster snaps corners to 1/256 texel
    err = np.linalg.norm(rv["world"] - c["P"], axis=1)
    assert err.max() < 1e-5, err.max()

    # normals: the runtime's shading of the exported octahedral map matches the analytic surface normal
    ok = ~rv["bad"]
    assert ok.mean() > 0.99
    ang = _angles(rv["shaded"][ok], c["expected"][ok])
    assert np.mean(ang) < 0.6 and np.percentile(ang, 99) < 2.0, (np.mean(ang), np.percentile(ang, 99))
    assert (rv["hand"] < 0).any() and (rv["hand"] > 0).any()   # mirrored islands were exercised


@needs_pxr
def test_offline_mod_chain_detects_wrong_y(tmp_path, gpu_device, monkeypatch):
    """Teeth: with the octahedral Y flipped (PATINA_OCTA_Y=up), the same check fails clearly."""
    c = _chain_export(tmp_path, gpu_device, mesh_samples.cylinder(), octa_env="up", monkeypatch=monkeypatch)
    rc, rep = pxr_report(c["out"])
    rv = _runtime_view(c, rep)
    ok = ~rv["bad"]
    ang = _angles(rv["shaded"][ok], c["expected"][ok])
    assert np.mean(ang) > 3.0


@needs_pxr
def test_validator_finds_problems(tmp_path, gpu_device):
    """The pxr walk reports what the runtime would get wrong: no orientation, normals as a primvar without
    interpolation, a hex-named material, a missing texture, a kept game mesh."""
    c = _chain_export(tmp_path, gpu_device, mesh_samples.beveled_box_pair(), size=128)
    out = c["out"]
    a = (out / "asset.usda").read_text()
    a = a.replace('uniform token orientation = "rightHanded"\n', "")
    a = a.replace("normal3f[] normals =", "normal3f[] primvars:normals =", 1)
    (out / "asset.usda").write_text(a)
    mt = (out / "material.usda").read_text().replace("mat_patina_chain", "mat_beef")
    mt = mt.replace("chain_roughness.dds", "missing.dds")
    (out / "material.usda").write_text(mt)
    (out / "asset.usda").write_text((out / "asset.usda").read_text().replace("mat_patina_chain", "mat_beef"))
    (out / "mod.usda").write_text((out / "mod.usda").read_text().replace("preserveOriginalDrawCall = 0",
                                                                          "preserveOriginalDrawCall = 1"))
    rc, rep = pxr_report(out, arrays=False)
    text = "\n".join(rep["problems"])
    assert rc == 1
    for frag in ("orientation must be authored", "primvars:normals is ignored", "no normals",
                 "parses as key 0xbeef", "missing.dds", "preserveOriginalDrawCall"):
        assert frag in text, (frag, text)


# --------------------------------------------------------------------------- end to end (Blender worker)


@needs_pxr
def test_export_asset_end_to_end(tmp_path, cache_dir):  # noqa: F811
    blender_or_skip()
    from patina.export.asset import export_asset

    rec = ROOT / "tests" / "recipes_assets" / "export_box.asset"
    r = export_asset(rec, tmp_path / "box", size=256, fallback_preset=str(ROOT / "tests" / "data" / "painted_metal.pat"))
    codes = [w["code"] for w in r.warnings]
    assert "W615" in codes and "W614" not in codes
    names = sorted(str(f.path.relative_to(tmp_path / "box")) for f in r.files)
    for want in ("asset.usda", "material.usda", "mod.usda", "export_box.glb", "export.json",
                 "textures/export_box_albedo.dds", "textures/export_box_normal.dds",
                 "png/export_box_ao.png"):
        assert want in names, names
    assert not any("height" in n for n in names)
    rc, rep = pxr_report(tmp_path / "box")
    assert rc == 0, rep["problems"]
    m = rep["meshes"][0]["meshes"][0]
    assert rep["meshes"][0]["hash"] == "0123456789ABCDEF"
    assert len(m["subsets"]) == 2 and {s["material"] for s in m["subsets"]} == {
        "/RootNode/meshes/mesh_0123456789ABCDEF/replacement/Looks/mat_patina_export_box"}
    pts = np.asarray(m["arrays"]["points"], np.float64)
    assert np.allclose(pts / 70.0, r.state.mesh.position, atol=1e-6)
    # asset.usda read back as a capture ghost (Fallout 4 profile) is the exported mesh
    from patina.mesh.ghost import load_ghost

    g = load_ghost(tmp_path / "box" / "asset.usda", "/export_box/export_box_mesh", "remix:fallout4",
                   use_cache=False)
    assert np.allclose(g.lo, r.state.mesh.position.min(0), atol=1e-5)
    assert np.allclose(g.hi, r.state.mesh.position.max(0), atol=1e-5)
    man = json.loads((tmp_path / "box" / "export.json").read_text())
    assert man["settings"]["mesh_hash"] == "0123456789ABCDEF" and man["settings"]["units_per_metre"] == 70
    doc, _ = read_glb(tmp_path / "box" / "export_box.glb")
    assert doc["materials"][0]["pbrMetallicRoughness"]["metallicRoughnessTexture"]["index"] == 1
    assert doc["materials"][0]["occlusionTexture"]["index"] == 1        # AO packed in R of the ORM image
    from patina.mesh import lean

    prim = doc["meshes"][0]["primitives"][0]["attributes"]
    assert ("normalTexture" in doc["materials"][0]) == ("TANGENT" in prim) == lean.ready()


def test_export_asset_refuses_displacement(tmp_path):
    from patina.export import ExportError
    from patina.export.asset import export_asset

    rec = tmp_path / "d.asset"
    rec.write_text("b = box(size=(0.3, 0.2, 0.1))\nprop = mesh(parts=[b])\nexport(displacement=True)\n")
    with pytest.raises(ExportError) as e:
        export_asset(rec, tmp_path / "o")
    assert e.value.code == "E609"


@needs_pxr
def test_glb_imports_in_blender(tmp_path):
    """Blender's own glTF importer reads the GLB: vertex count, one material with base colour."""
    blender = blender_or_skip()
    fm = mesh_samples.cylinder()
    m = uv.pack(fm, 128, padding=2).mesh
    from patina.export.glb import png_bytes

    p = tmp_path / "c.glb"
    write_glb(p, "c", m.position, m.normal, m.uv, m.triangles,
              base_color_png=png_bytes(np.full((8, 8, 3), 200, np.uint8)),
              metallic_roughness_png=png_bytes(np.zeros((8, 8, 3), np.uint8)))
    script = ("import bpy, json, sys\n"
              "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
              f"bpy.ops.import_scene.gltf(filepath={str(p)!r})\n"
              "o=[x for x in bpy.data.objects if x.type=='MESH'][0]\n"
              "mt=o.data.materials[0]\n"
              "print('RESULT', json.dumps({'tris': sum(len(pl.vertices)-2 for pl in o.data.polygons), "
              "'dims': list(o.dimensions), 'mat': mt.name, "
              "'tex': any(n.type=='TEX_IMAGE' for n in mt.node_tree.nodes)}))\n")
    r = subprocess.run([str(blender), "--background", "--factory-startup", "--python-exit-code", "1",
                        "--python-expr", script], capture_output=True, text=True, timeout=180,
                       env=dict(os.environ, BLENDER_USER_CONFIG=str(tmp_path), BLENDER_USER_SCRIPTS=str(tmp_path)))
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith("RESULT ")), None)
    assert r.returncode == 0 and line, r.stdout[-2000:] + r.stderr[-2000:]
    res = json.loads(line[7:])
    assert res["tris"] == m.n_triangles and res["tex"] and res["mat"] == "c"
    size = m.position.max(0) - m.position.min(0)        # Blender converts glTF Y-up back to Z-up
    assert np.allclose(sorted(res["dims"]), sorted(size), atol=1e-4)
