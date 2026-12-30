"""Asset tools: messages and defaults that once misled.

Compiler-only tests here; the ones that need Blender skip without it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from patina.core.diagnostics import format_text
from patina.lang.asset import compile_asset

BOX = ('body = box(size=(0.6, 0.3, 0.2), anchor="bottom_center", material="paint")\n'
       'prop = mesh(parts=[body], uv=atlas(resolution=256))\n')


@pytest.fixture()
def work():
    """A scratch folder inside the repository, removed after the test."""
    import os
    import shutil

    d = Path(__file__).resolve().parents[1] / "out" / f"pytest-b4-{os.getpid()}-{os.urandom(3).hex()}"
    d.mkdir(parents=True)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def codes(r):
    return [d.code for d in r.diagnostics]


# ------------------------------------------------------------------ 1: .x/.y/.z on Vec3 fields


def test_vec3_components_compile_to_split_vec3():
    r = compile_asset(BOX + "up = prop.normal_ws.z.smoothstep(0.5, 0.9)\nh = prop.position.z\n"
                            "material(base=surface(albedo=mix(\"#202020\", \"#808080\", up), "
                            "roughness=h.levels(0, 0.2)))\n")
    assert r.ok, format_text(r.diagnostics)
    types = [n["type"] for n in r.ir["nodes"]]
    assert types.count("split_vec3") == 2


def test_vec3_bad_component_and_e102_hint():
    r = compile_asset(BOX + "a = prop.position.w\nb = prop.position.z\nc = b.foo\n"
                            "material(base=surface(albedo=\"#808080\"))\n")
    by = {d.code: d for d in r.diagnostics}
    assert "E211" in by and ".x, .y and .z" in by["E211"].hint
    assert "E102" in by
    assert "b.foo(...)" not in by["E102"].hint and ".x/.y/.z on Vec3" in by["E102"].hint


def test_e102_hint_names_a_real_node():
    from patina.lang.interp import compile_recipe as compile_text

    r = compile_text("g = tiles(count=(4, 4)).height\nx = g.levels\nmaterial(base=surface(albedo=\"#808080\"))\n")
    hints = [d.hint for d in r.diagnostics if d.code in ("E102", "E204")]
    assert hints and any("levels" in (h or "") for h in hints)


# ------------------------------------------------------------------ 2: describe asset operations


def test_describe_triplanar_and_mesh_ops():
    from patina import cli

    texts, recs, errors = cli.describe_entries(["triplanar", "box", ".rotate", "radial", "bevel"])
    assert not errors
    text = "\n".join(texts)
    assert "metres per tile" in text and "relief x" in text and "world +Y" in text and "example" in text
    assert "box(size=(1, 1, 1)" in text
    assert "rotate  (asset language" in text
    # bevel is a texture node and a mesh combiner: both entries
    assert "bevel  (asset language" in text and "also an asset-language operation" in text
    assert any(r.get("kind") == "asset operation" and r["name"] == "triplanar" for r in recs)


def test_describe_unknown_still_e201():
    from patina import cli

    _, _, errors = cli.describe_entries(["nosuchthing"])
    assert [e.code for e in errors] == ["E201"]


def test_every_listed_asset_op_is_describable():
    from patina import cli
    from patina.lang import asset_ops

    names = [o["name"] for o in asset_ops.listing()["ops"]]
    _, _, errors = cli.describe_entries(names)
    assert not errors, format_text(errors)


# ------------------------------------------------------------------ 5: metre-valued masks


def test_smoothstep_levels_threshold_take_metres():
    r = compile_asset(BOX + "z = prop.position.z\n"
                            "a = z.smoothstep(-0.05, 0.08)\nb = z.levels(-0.2, -0.01)\nc = z.threshold(-0.03)\n"
                            "material(base=surface(albedo=mix(\"#202020\", \"#808080\", a * b * c)))\n")
    assert r.ok, format_text(r.diagnostics)


def test_metre_levels_evaluate_like_shifted_field():
    import numpy as np

    from patina.tex.reference.levels import levels
    from patina.tex.reference.tone import smoothstep

    class Ctx:
        size = (4, 1)

    v = np.array([[-0.3, -0.05, 0.0, 0.2]], np.float32)
    out = smoothstep(Ctx, {"x": v}, {"lo": -0.1, "hi": 0.1})
    out = out["out"] if isinstance(out, dict) else out
    assert np.allclose(out[0], [0.0, 0.15625, 0.5, 1.0], atol=1e-5)
    lv = levels(Ctx, {"x": v}, {"in_lo": -0.1, "in_hi": 0.1, "gamma": 1.0, "out_lo": 0.0, "out_hi": 1.0})
    lv = lv["out"] if isinstance(lv, dict) else lv
    assert np.allclose(lv[0], [0.0, 0.25, 0.5, 1.0], atol=1e-5)


# ------------------------------------------------------------------ 6: check_asset compiles triplanar tiles

TILE_BAD = ('m = fbm(freq=4, seed=1).levels(0.3, 0.7)\nq = fbm(freqs=4)\n'
            'material(relief=0.01, base=surface(albedo=m, roughness=0.5, height=m))\n')
TILE_GOOD = TILE_BAD.replace("q = fbm(freqs=4)\n", "").replace("albedo=m,", 'albedo=mix("#202020", "#a0a0a0", m),')
TRI = BOX + ('t = triplanar("tiles/t.pat", prop.position, prop.normal_ws, scale=0.25)\n'
             'material(base=t)\n')


def test_check_asset_compiles_the_tile(work):
    tmp_path = work
    from patina.lang.asset import compile_asset_file

    (tmp_path / "tiles").mkdir()
    (tmp_path / "tiles" / "t.pat").write_text(TILE_BAD)
    (tmp_path / "a.asset").write_text(TRI)
    r = compile_asset_file(tmp_path / "a.asset")
    e = [d for d in r.diagnostics if d.code == "E304"]
    assert e and "does not compile" in e[0].message and "E202" in e[0].message
    assert r.mesh_ok                       # the mesh still builds
    (tmp_path / "tiles" / "t.pat").write_text(TILE_GOOD)
    assert compile_asset_file(tmp_path / "a.asset").ok
    (tmp_path / "tiles" / "t.pat").unlink()
    r = compile_asset_file(tmp_path / "a.asset")
    assert [d.code for d in r.diagnostics if d.is_error] == ["E304"] and "not found" in r.diagnostics[0].message


def test_text_without_a_folder_skips_the_tile_check():
    assert compile_asset(TRI, "<asset>").ok


def test_mcp_check_asset_with_base_dir(work, monkeypatch):
    tmp_path = work
    import json

    from patina import mcp_assets

    monkeypatch.setenv("PATINA_MCP_OUT", str(tmp_path / "out"))
    (tmp_path / "tiles").mkdir()
    (tmp_path / "tiles" / "t.pat").write_text(TILE_BAD)
    doc = json.loads(mcp_assets.tool_check_asset(TRI, base_dir=str(tmp_path)))
    assert not doc["ok"] and [d["code"] for d in doc["diagnostics"]] == ["E304"]
    assert doc["mesh_builds"] is True


# ------------------------------------------------------------------ 8: boolean cutter materials


def test_cutter_inherits_single_material_and_warns_on_several():
    r = compile_asset('a = box(size=(1, 1, 1), material="concrete")\nc = box(size=(0.2, 0.2, 2))\n'
                      'h = boolean(a, c)\n'
                      'm = boolean(boolean(a, box(size=(2, 0.1, 0.1), material="steel"), operation="union"), c)\n'
                      'u = boolean(a.at(3, 0, 0), c.at(3, 0, 0), operation="union")\n'
                      'own = boolean(a.at(6, 0, 0), box(size=(0.2, 0.2, 2), material="rust").at(6, 0, 0))\n'
                      'prop = mesh(parts=[h, m, u, own])\n')
    parts = {p["name"]: p["shape"] for p in r.ir["mesh"]["parts"]}
    assert parts["h"]["inputs"][1]["material"] == "concrete"
    assert "material" not in parts["m"]["inputs"][1]                     # several slots: stays default
    assert "material" not in parts["u"]["inputs"][1]                     # union: the cutter is a real part
    assert parts["own"]["inputs"][1]["material"] == "rust"
    w = [d for d in r.diagnostics if d.code == "W416"]
    assert len(w) == 1 and "concrete, steel" in w[0].message


# ------------------------------------------------------------------ 10: radial and mirror(center=)


def test_radial_and_mirror_center_records():
    r = compile_asset('b = cylinder(radius=0.01, height=0.02).at(0.2, 0, 0).radial(8)\n'
                      'c = b.radial(4, axis="x", center=(0, 0, 1), step=45)\n'
                      'm = box(size=(0.1, 0.1, 0.1)).mirror("x", center=(2, 0, 0))\n'
                      'm0 = box(size=(0.1, 0.1, 0.1)).mirror("x")\n'
                      'prop = mesh(parts=[b, c, m, m0])\n')
    assert r.ok, format_text(r.diagnostics)
    parts = {p["name"]: p["shape"] for p in r.ir["mesh"]["parts"]}
    assert parts["b"]["post"] == [{"op": "radial", "count": 8, "axis": "z", "center": [0.0, 0.0, 0.0], "step": 45.0}]
    assert parts["c"]["post"][1] == {"op": "radial", "count": 4, "axis": "x", "center": [0.0, 0.0, 1.0],
                                     "step": 45.0}
    assert parts["m"]["post"] == [{"op": "mirror", "axes": "x", "center": [2.0, 0.0, 0.0]}]
    assert parts["m0"]["post"] == [{"op": "mirror", "axes": "x"}]          # unchanged record (mesh hash)


def test_radial_errors():
    for bad, code in (('.radial(0)', "E205"), ('.radial(4, axis="w")', "E205"), ('.radial(4, centre=(0, 0, 0))', "E202"),
                      ('.radial(4, center=(1, 2))', "E204"), ('.mirror("x", center=1)', "E204")):
        r = compile_asset(f'b = box(size=(0.1, 0.1, 0.1)){bad}\nprop = mesh(parts=[b])\n')
        assert code in codes(r), (bad, codes(r))


# ------------------------------------------------------------------ 12: asset_sheet close-ups


def test_clip_to_box_cuts_long_triangles():
    import numpy as np

    from patina.preview.mesh3d import Mesh3D, clip_to_box, focus_mesh

    # a 3 m long quad along Y and a small one inside the box
    P = np.array([[0, -1.5, 0], [0, 1.5, 0], [0, 1.5, 1], [0, -1.5, 1],
                  [0, 1.1, 0.1], [0, 1.2, 0.1], [0, 1.2, 0.2]], np.float32)
    T = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6]], np.uint32)
    uv = P[:, 1:3] / 3.0
    m = Mesh3D(P, T, None, uv, np.array([0, 0, 1], np.uint32), np.zeros(3, np.uint32), np.ones(3, np.uint32))
    c = clip_to_box(m, (-0.1, 1.0, -0.1), (0.1, 1.6, 0.9))
    v = c.position[np.unique(c.triangles)]
    assert v[:, 1].min() >= 1.0 - 1e-6 and v[:, 1].max() <= 1.5 + 1e-6 and v[:, 2].max() <= 0.9 + 1e-6
    # interpolated uv follows the position
    assert np.allclose(c.uv[np.unique(c.triangles)], c.position[np.unique(c.triangles)][:, 1:3] / 3.0, atol=1e-5)
    assert set(c.tri_part.tolist()) == {0, 1}
    sub, lo, hi = focus_mesh(m, part=1)
    assert len(sub.triangles) == 1 and np.allclose(lo, [0, 1.1, 0.1]) and np.allclose(hi, [0, 1.2, 0.2])


def test_parse_focus():
    from patina.mesh import pipeline as PL
    from patina.mesh.cli_mesh import parse_focus

    assert parse_focus("lid") == "lid"
    assert parse_focus("-0.1,0,0,0.1,0.2,0.3") == [-0.1, 0, 0, 0.1, 0.2, 0.3]
    assert parse_focus([0, 0, 0, 1, 1, 1]) == [0, 0, 0, 1, 1, 1]
    assert parse_focus("0.1,-0.2,0.3") == pytest.approx([.07, -.23, .27, .13, -.17, .33])
    with pytest.raises(PL.PipelineError):
        parse_focus([0, 0, 0, 0, 1, 1])
