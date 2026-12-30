"""The ammo crate's atlas material, end to end (Blender build, xatlas pack, bakes, triplanar tiles,
evaluation), and the automated stand-in for the plan's "aligned wear and normals (user check)": the
seam report (patina/tex/seams.py) at every UV cut of the crate.

Needs the pinned Blender.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import numpy as np
import pytest

from mesh_helpers import ROOT, blender_or_skip, cache_dir  # noqa: F401
from patina.lang.asset import compile_asset

SIZE = 512
CRATE = ROOT / "tests" / "recipes_assets" / "ammo_crate.asset"
BAKES = ("ao", "edge_convex", "edge_concave")

THREE_D = '''n = fbm3d(prop.position, scale=6, octaves=5, seed=3)
c = worley3d(prop.position, scale=20, seed=4)
edge = prop.edge_convex.levels(0.0, 0.006).invert()
material(base=surface(albedo=mix("#404830", "#a0a090", n), roughness=0.3 + 0.5 * c.f1, metallic=edge,
                      height=n * 0.0005))
'''


@pytest.fixture(scope="module")
def crate(cache_dir):  # noqa: F811
    blender_or_skip()
    from patina.mesh.client import Worker
    from patina.mesh.pipeline import prepare_file

    w = Worker()
    w.start()
    try:
        st = prepare_file(str(CRATE), size=SIZE, bakes=BAKES, worker=w)
    finally:
        w.close()
    assert not w.alive()
    return st


def _variant(st, material_text: str):
    src = CRATE.read_text()
    r = compile_asset(src[:src.index("grunge =")] + material_text, str(CRATE))
    assert not [d for d in r.diagnostics if d.is_error and d.code != "E212"], r.diagnostics
    return dataclasses.replace(st, ir=r.ir)


def _ratios(rep):
    return {k: round(v["ratio"], 2) for k, v in rep["channels"].items()}


def test_crate_renders_an_atlas_material(crate):
    from patina.tex.atlas import evaluate_asset

    res = evaluate_asset(crate)
    f = res.fields
    for ch in ("albedo", "roughness", "metallic", "height", "normal", "ao"):
        assert np.isfinite(f[ch]).all(), ch
        assert f[ch].shape[:2] == (SIZE, SIZE)
    # gutter filled: no empty texel anywhere, every normal is unit length
    assert np.allclose(np.linalg.norm(f["normal"][..., :3], axis=-1), 1.0, atol=1e-4)
    assert f["albedo"][..., :3].min() > 0.0
    m = res.material
    assert m["wrap"] is False and m["relief"] is None and m["height_units"] == "metres" and m["gutter_filled"]
    lo, hi = m["height_range"]
    assert 0.0 < hi - lo < 0.005                                  # sub-millimetre paint, 0.3 mm wear
    codes = {w["code"] for w in res.warnings}
    assert not codes & {"W330", "W210"}, res.warnings             # the stack's own filters stay quiet
    # the latch is steel (dirt covers its occluded back), the body paint with worn edges
    steel = crate.maps["material_id"] == crate.mesh.materials.index("steel") + 1
    assert f["metallic"][steel].mean() > 0.5 and f["metallic"][crate.maps["material_id"] == 1].mean() < 0.3


def test_crate_wear_and_normals_line_up_across_uv_cuts(crate):
    """The user check of the plan, automated: at every UV seam the wear mask and the normal (its
    height slope along the seam, decoded in each side's runtime frame) agree as closely as one
    texel of the same field does."""
    from patina.tex.atlas import evaluate_asset
    from patina.tex.seams import seam_report

    res = evaluate_asset(crate)
    rep = seam_report(crate.mesh, res.fields, SIZE)
    assert rep["checked"] > 100
    assert rep["channels"]["normal_edge_slope"]["ratio"] < 2.0, _ratios(rep)
    assert rep["channels"]["height"]["ratio"] < 2.5, _ratios(rep)
    wear = evaluate_asset(crate, outputs=["wear_mask"]).fields["wear_mask"]
    rw = seam_report(crate.mesh, {"wear": wear}, SIZE, channels=("wear",))
    assert rw["channels"]["wear"]["ratio"] < 1.5, _ratios(rw)


def test_3d_material_is_seamless_and_2d_noise_is_not(crate):
    """A material made only of 3D inputs (fbm3d, worley3d, edge distance) agrees at every seam, crease
    or not; the same with a 2D perlin albedo (W310) shows seams many times larger."""
    from patina.tex.atlas import evaluate_asset
    from patina.tex.seams import seam_report

    r3 = seam_report(crate.mesh, evaluate_asset(_variant(crate, THREE_D)).fields, SIZE)
    for ch, v in r3["channels"].items():
        assert v["ratio"] < 2.5, (ch, _ratios(r3))
    two_d = THREE_D.replace('mix("#404830", "#a0a090", n)', 'mix("#404830", "#a0a090", perlin(freq=8))')
    r2 = seam_report(crate.mesh, evaluate_asset(_variant(crate, two_d)).fields, SIZE)
    assert r2["channels"]["albedo"]["ratio"] > 10.0, _ratios(r2)


def test_crate_colour_seams_come_from_the_ao_dirt_only(crate):
    """The crate's remaining albedo and metallic differences at seams sit on creases where the baked
    mesh AO (and so the dirt layer) differs from face to face; without the dirt layer they are gone."""
    from patina.tex.atlas import evaluate_asset
    from patina.tex.seams import seam_report

    src = CRATE.read_text()
    mat = src[src.index("grunge ="):src.index("export(")]
    dirt = '''        layer("dirt", surface(albedo="#2b241c", roughness=0.95, metallic=0.0),
              mask=dirt_mask, height=add(thickness=0.0001)),
'''
    assert dirt in mat
    rep = seam_report(crate.mesh, evaluate_asset(_variant(crate, mat.replace(dirt, ""))).fields, SIZE)
    assert rep["channels"]["albedo"]["ratio"] < 2.0 and rep["channels"]["metallic"]["ratio"] < 2.0, _ratios(rep)


def test_cli_render_asset_writes_every_channel(crate, tmp_path_factory, capsys):
    import json

    from patina.cli import main

    out = ROOT / "out" / f"pytest-render-{tmp_path_factory.getbasetemp().name}"
    try:
        assert main(["render", str(CRATE), "--size", str(SIZE), "-o", str(out), "--json"]) == 0
        doc = json.loads(capsys.readouterr().out)
        assert doc["ok"] and doc["size"] == SIZE
        names = sorted(Path(f).name for f in doc["files"])
        assert names == sorted(f"ammo_crate.{c}.png" for c in ("albedo", "normal", "roughness", "metallic",
                                                                "height", "ao"))
        assert doc["material"]["height_units"] == "metres"
        assert doc["seams"]["ratio"]["normal_edge_slope"] < 2.0
    finally:
        import shutil

        shutil.rmtree(out, ignore_errors=True)


def test_cli_sheet_material_modes(crate, tmp_path_factory, capsys):
    from PIL import Image

    from patina.cli import main

    out = ROOT / "out" / f"pytest-sheet-{tmp_path_factory.getbasetemp().name}"
    out.mkdir(parents=True, exist_ok=True)
    try:
        for mode in ("material", "material_normals"):
            png = out / f"{mode}.png"
            assert main(["sheet", str(CRATE), "--mode", mode, "--size", str(SIZE), "--width", "768",
                         "-o", str(png)]) == 0
            text = capsys.readouterr().out
            assert "seams:" in text and "runtime frame per triangle" in text
            img = np.asarray(Image.open(png).convert("RGB"), np.float64)
            top = img[28 + 256 + 96:28 + 512 - 96, 64:192]   # the middle of the top view (row 2, column 1): the lid
            if mode == "material":
                r, g, b = top.reshape(-1, 3).mean(0)
                assert g > r and g > b                       # olive paint, not clay
            else:
                assert top.reshape(-1, 3).mean(0)[2] > 200   # +Z: blue
    finally:
        import shutil

        shutil.rmtree(out, ignore_errors=True)


def test_ready_wear_on_an_asset_without_any_bake(crate):
    """prop.edge_wear and the others, and the maps in metres under them: no seam at the UV cuts, and nothing on an open face."""
    from patina.tex.atlas import evaluate_asset
    from patina.tex.seams import seam_report

    st = _variant(crate, '''chips = prop.edge_wear(amount=0.5, width=0.004)
grime = prop.dirt(amount=0.6, width=0.01)
open_ = prop.ambient_occlusion(0.05)
bend = prop.curvature(0.008)
material(base=surface(albedo=mix("#404830", "#a0a090", chips), roughness=0.4 + 0.5 * grime, metallic=chips, height=0))
''')
    f = evaluate_asset(st, outputs=["chips", "grime", "open_", "bend"]).fields
    on = np.asarray(st.maps["coverage"]) > 0
    flat = on & (f["bend"] == 0.5)
    assert flat.sum() > 1000 and f["chips"][flat].max() == 0 and 0.01 < f["chips"][on].mean() < 0.5
    assert f["grime"][on & (f["open_"] == 1)].max() == 0 and f["grime"][on].mean() > 0.01
    rep = seam_report(st.mesh, {"bend": f["bend"], "open": f["open_"]}, SIZE, channels=("bend", "open"))
    assert max(v["ratio"] for v in rep["channels"].values()) < 2.0, _ratios(rep)
