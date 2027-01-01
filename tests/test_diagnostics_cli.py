"""Diagnostics and CLI: W233 only on the scale-term mistake (fills and coats stay
quiet), the W210 height hint without a surface height, thin-stroke notes shown once in `stats`, no
argparse prefix matching (`--out`), E601 for a missing file in a folder that cannot be written, the
W251 opacity route, the noise-alone threshold check and the `covers` share above half."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from patina.cli import main


@pytest.fixture(autouse=True)
def _device(monkeypatch, gpu_spec):
    monkeypatch.setenv("PATINA_DEVICE", gpu_spec)


def _write(tmp_path: Path, text: str, name="r.pat") -> Path:
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def _codes(diags) -> list[str]:
    return [d.code if hasattr(d, "code") else d["code"] for d in diags]


def _stats(tmp_path, capsys, text, size=128, extra=(), name="r.pat"):
    p = _write(tmp_path, text, name)
    assert main(["stats", str(p), "--size", str(size), "--json", *extra]) == 0
    return json.loads(capsys.readouterr().out)


# --------------------------------------------------------------------------- 1. W233: fills and coats are meant

PLANKS = """
seed = 3
b = planks(count=(1, 8), gap=0.006, bevel=0.002, seed=3)
wood = surface(albedo="#8a7a66", roughness=0.8, height=b.height + 0.2 * fbm(freq=8, seed=1).levels(0.3, 0.7))
caulk = surface(albedo="#202020", roughness=0.5{caulk_h})
material(relief=0.004, base=wood, layers=[
    layer("caulk", caulk, mask=b.edge.smoothstep(0.45, 0.6), height={mode}),
])
"""


@pytest.mark.parametrize("caulk_h, mode", [
    (", height=0.82 + 0.02 * fbm(freq=32, seed=9)", "height_max(level=0.8, scale=0.1)"),   # 24's final caulk
    ("", "height_max(level=0.8, scale=0)"),                                                  # the seam-fill idiom
])
def test_w233_quiet_on_a_seam_fill(tmp_path, capsys, caulk_h, mode):
    rep = _stats(tmp_path, capsys, PLANKS.format(caulk_h=caulk_h, mode=mode))
    assert "W233" not in _codes(rep["diagnostics"])


def test_w233_level_counted_twice_with_a_surface_height(tmp_path, capsys):
    # 24's first try: the level and the surface's own height 0.82 are added: 1.64, far above the planks
    rep = _stats(tmp_path, capsys, PLANKS.format(caulk_h=", height=0.82 + 0.02 * fbm(freq=32, seed=9)",
                                                 mode="height_max(level=0.82)"))
    w = next(d for d in rep["diagnostics"] if d["code"] == "W233")
    assert "caulk" in w["message"] and "highest point" in w["message"]
    assert "surface height" in w["hint"] and "height_max(level=0.82, scale=0)" in w["hint"]


BRICK_PLASTER = """
seed = 11
b = tiles(count=(4, 12), row_offset=0.5, gap=0.01, bevel=0.003, height_var=0.15, wear=0.4, seed=1)
brick = surface(albedo="#8c4632", roughness=0.9, height=0.5 * b.height)
plaster = surface(albedo="#d2ccbe", roughness=0.85{plaster_h})
holes = fbm(freq=3, seed=2).smoothstep(0.55, 0.6)
material(relief=0.006, base=brick, layers=[
    layer("plaster", plaster, mask=1 - holes, height={mode}),
])
"""


@pytest.mark.parametrize("plaster_h, mode", [
    ("", "replace(level=1.45, scale=0)"),                                     # a thick flat coat
    (", height=0.25 * fbm(freq=16, seed=3)", "replace(level=1.4, scale=0.4)"),  # 26's coat with texture
    (", height=0.25 * fbm(freq=16, seed=3)", "replace(level=1.4)"),             # level + its own texture
])
def test_w233_quiet_on_a_coat_over_brick(tmp_path, capsys, plaster_h, mode):
    rep = _stats(tmp_path, capsys, BRICK_PLASTER.format(plaster_h=plaster_h, mode=mode))
    assert "W233" not in _codes(rep["diagnostics"])


def test_w233_coat_without_scale_names_the_coat_idiom(tmp_path, capsys):
    # a level near the brick with no surface height: p = 1 puts the coat a full unit higher than written
    rep = _stats(tmp_path, capsys, BRICK_PLASTER.format(plaster_h="", mode="replace(level=0.4)"))
    w = next(d for d in rep["diagnostics"] if d["code"] == "W233")
    assert "p is 1" in w["hint"] and "replace(level=0.4, scale=0)" in w["hint"]
    assert "height_max(level=" in w["hint"] and "a coat over it" in w["hint"]
    assert w["data"]["scale_term"] == pytest.approx(1.0)


# --------------------------------------------------------------------------- 2. W210 height hint without a surface height

FILL = """
seed = 29
ground = surface(albedo="#6a6a6a", roughness=0.9, height=0.4 + 0.5 * fbm(freq=4, seed=1).levels(0.3, 0.7))
soil = surface(albedo="#4a3e30", roughness=0.95)
material(relief=0.004, base=ground, layers=[
    layer("soil", soil, mask={mask}, height={mode}),
])
"""


def test_w210_height_max_without_surface_height_suggests_scale_0(tmp_path, capsys):
    # p = 1: level=-0.8 is a flat 0.2, under all the ground; the fix is scale=0 with a level in the ground's range
    rep = _stats(tmp_path, capsys, FILL.format(mask="1", mode="height_max(level=-0.8)"))
    w = next(d for d in rep["diagnostics"] if d["code"] == "W210")
    assert "p is 1" in w["hint"] and "height_max(level=" in w["hint"] and "scale=0)" in w["hint"]
    lvl = w["data"]["suggested_level"]
    assert 0.4 <= lvl <= 0.9          # a level in the ground's own range, not level - 1


def test_w210_height_max_says_when_the_mask_not_the_height_is_the_cause(tmp_path, capsys):
    # 29: a thin mask and height_max(level=0.35) with no surface height (1.35, above everything): the height
    # is not why it covers little, so no level is suggested
    rep = _stats(tmp_path, capsys, FILL.format(mask="fbm(freq=6, seed=2).smoothstep(0.8, 0.81)",
                                               mode="height_max(level=0.35)"))
    w = next(d for d in rep["diagnostics"] if d["code"] == "W210")
    assert "height is not what hides it" in w["hint"]
    assert "would show it" not in w["hint"]
    assert "height_max(level=0.35, scale=0)" in w["hint"]


# --------------------------------------------------------------------------- 3. stats shows each thin-stroke note once

THIN = """
seed = 12
rock = surface(albedo="#808080", roughness=0.8, height=fbm(freq=4, seed=1))
cr = fractures(width=0.0016, seed=2)
material(relief=0.01, base=rock, layers=[
    layer("crack", surface(albedo="#202020", roughness=0.9), mask=cr.threshold(0.5), height=subtract(depth=0.3),
          small=True),
])
"""


def test_stats_thin_stroke_note_once(tmp_path, capsys):
    p = _write(tmp_path, THIN)
    assert main(["stats", str(p), "--size", "256"]) == 0
    out = capsys.readouterr().out
    assert out.count("texels wide at 256 px") == 1   # one note, not one per channel and one in W210
    w210 = out[out.index("W210"):]
    assert "see its note above" in w210 and "texels wide at 256 px" not in w210
    rep = _stats(tmp_path, capsys, THIN, size=256)
    assert sum(len(it.get("notes", [])) for it in rep["items"]) == 1
    w = next(d for d in rep["diagnostics"] if d["code"] == "W210")
    assert "see its note above" in w["hint"]


# --------------------------------------------------------------------------- 4. no prefix matching on the command line

TINY = 'material(base=surface(albedo="#808080", height=fbm(freq=4, seed=1)), layers=[])\n'


@pytest.mark.parametrize("cmd", ["sheet", "render"])
def test_out_is_an_error_that_names_o(tmp_path, capsys, cmd):
    p = _write(tmp_path, TINY)
    with pytest.raises(SystemExit) as e:
        main([cmd, str(p), "--size", "32", "--out", str(tmp_path / "x.png")])
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "--out is not an option" in err and "-o PATH" in err
    assert "E213" not in err and not (tmp_path / "x.png").exists()


def test_an_option_of_another_command_names_that_command(capsys):
    with pytest.raises(SystemExit):
        main(["look", "walker.py", "--eye", "1,2,3"])
    assert "--eye is an option of patina sheet, not of this command" in capsys.readouterr().err


def test_abbreviated_options_are_refused_with_a_suggestion(tmp_path, capsys):
    p = _write(tmp_path, TINY)
    with pytest.raises(SystemExit):
        main(["stats", str(p), "--siz", "32"])
    assert "did you mean --size" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["sheet", str(p), "--one", "--size", "128"])
    assert "--one-to-one" in capsys.readouterr().err


def test_no_parser_allows_abbreviations():
    import argparse

    from patina.cli import build_parser

    def walk(pp):
        yield pp
        for a in pp._actions:
            if isinstance(a, argparse._SubParsersAction):
                for c in a.choices.values():
                    yield from walk(c)

    assert all(not pp.allow_abbrev for pp in walk(build_parser()))


def test_o_writes_the_sheet(tmp_path, capsys):
    p = _write(tmp_path, TINY)
    assert main(["sheet", str(p), "--size", "32", "-o", str(tmp_path / "s.png")]) == 0
    assert (tmp_path / "s.png").is_file()


# --------------------------------------------------------------------------- 5. E601: a missing file and why


def _both(capsys) -> str:
    c = capsys.readouterr()
    return c.out + c.err

def test_e601_missing_file_in_a_read_only_folder(tmp_path, monkeypatch, capsys):
    import os

    real = os.statvfs

    class RO:
        def __init__(self, st):
            self._st = st
            self.f_flag = st.f_flag | os.ST_RDONLY

    monkeypatch.setattr(os, "statvfs", lambda p: RO(real(p)) if str(p).startswith(str(tmp_path)) else real(p))
    assert main(["check", str(tmp_path / "recipe.pat")]) == 1
    err = _both(capsys)
    assert "E601" in err and "no such file" in err
    assert "read-only" in err and "that write failed" in err


def test_e601_missing_file_in_a_folder_without_permission(tmp_path, capsys):
    import os

    if os.geteuid() == 0:
        pytest.skip("root writes everywhere")
    ro = tmp_path / "ro"
    ro.mkdir()
    ro.chmod(0o555)
    try:
        assert main(["check", str(ro / "recipe.pat")]) == 1
        err = _both(capsys)
        assert "no permission to write" in err and "that write failed" in err
    finally:
        ro.chmod(0o755)


def test_e601_missing_file_names_close_files_and_missing_folders(tmp_path, capsys):
    _write(tmp_path, TINY, "deck_caulk.pat")
    assert main(["check", str(tmp_path / "deck_cauk.pat")]) == 1
    assert "did you mean" in _both(capsys)
    assert main(["check", str(tmp_path / "nope" / "r.pat")]) == 1
    err = _both(capsys)
    assert "does not exist" in err and "nope" in err
    assert main(["check", str(tmp_path / "other.pat")]) == 1
    assert "exists and is writable" in _both(capsys)


def test_e601_write_hint_points_at_the_folder_not_another_name(tmp_path):
    import errno

    from patina.core.diagnostics import write_error_hint

    h = write_error_hint(tmp_path / "x.png", OSError(errno.EROFS, "Read-only file system"))
    assert "read-only" in h and "a different file name in the same folder fails the same way" in h
    assert "choose another path with -o" not in h


# --------------------------------------------------------------------------- 8. covers on soft masks

SOFT = """
seed = 30
wall = surface(albedo="#9a958c", roughness=0.8, height=fbm(freq=4, seed=1))
wet = surface(albedo="#cfc8bc", roughness=0.5)
material(relief=0.01, base=wall, layers=[
    layer("hard", wet, mask=fbm(freq=3, seed=2).threshold(0.5)),
    layer("soft", wet, mask=fbm(freq=3, seed=3).levels(0.3, 0.7), opacity=0.4, blend_albedo="multiply"),
])
"""


def test_covers_is_mean_strength_and_over_half_is_reported(tmp_path, capsys):
    rep = _stats(tmp_path, capsys, SOFT)
    L = {x["name"]: x for x in rep["layers"]}
    assert L["hard"]["over_half"] == pytest.approx(L["hard"]["coverage"], abs=1.0)   # a hard mask: the same
    assert L["soft"]["over_half"] == 0.0 and L["soft"]["coverage"] > 10.0            # 0.4 at most: never over half
    p = _write(tmp_path, SOFT)
    assert main(["stats", str(p), "--size", "128"]) == 0
    out = capsys.readouterr().out
    assert "covers = mean strength" in out and "over half" in out


def test_sheet_readout_marks_soft_layers(tmp_path, capsys):
    p = _write(tmp_path, SOFT)
    assert main(["sheet", str(p), "--size", "64", "-o", str(tmp_path / "s.png"), "--json"]) == 0
    rep = json.loads(capsys.readouterr().out)
    text = json.dumps(rep)
    assert "over_half_pct" in text
    from patina.preview.sheet import soft_share

    assert soft_share(20.0, 0.0) and not soft_share(20.0, 19.5)


# --------------------------------------------------------------------------- 6. W251 names the opacity route

def test_w251_hint_offers_a_normal_blend_at_partial_opacity(tmp_path, capsys):
    text = """
seed = 24
wood = surface(albedo="#a89a86", roughness=0.8, height=fbm(freq=4, seed=1))
stain = surface(albedo="#7a6e60", roughness=0.75)
material(relief=0.004, base=wood, layers=[
    layer("stain", stain, mask=fbm(freq=3, seed=2).smoothstep(0.45, 0.6), blend_albedo="multiply"),
])
"""
    rep = _stats(tmp_path, capsys, text)
    w = next(d for d in rep["diagnostics"] if d["code"] == "W251")
    assert "opacity=0.3 to 0.6" in w["hint"] and "normal blend of grey" in w["hint"]
    assert "cannot remove a hue" in w["hint"]


# --------------------------------------------------------------------------- 7. W273: a threshold passed by its noise alone

RING = """
seed = 26
wall = surface(albedo="#b0a898", roughness=0.9, height=fbm(freq=4, seed=1))
holes = colonies(size=0.12, levels=2, amount=0.3, seed=2)
noise = fbm(freq=40, octaves=4, seed=3).levels(0.3, 0.7)
ring = {ring}
material(relief=0.006, base=wall, layers=[
    layer("ring", surface(albedo="#d8d2c4", roughness=0.9), mask=ring),
])
"""


def test_w273_noise_alone_passes_the_threshold(tmp_path, capsys):
    rep = _stats(tmp_path, capsys, RING.format(ring="(holes.mask.blur(0.012) + 0.45 * (noise - 0.5)).smoothstep(0.1, 0.12)"))
    w = next(d for d in rep["diagnostics"] if d["code"] == "W273")
    assert "ring" in w["message"] and "holes.mask.blur(0.012)" in w["message"]
    assert "0.45 * (noise - 0.5)" in w["hint"] and "gate" in w["hint"]
    assert w["data"]["share_pct"] > 2


@pytest.mark.parametrize("ring", [
    # gated near the holes after the threshold (26's fix)
    "(holes.mask.blur(0.012) + 0.45 * (noise - 0.5)).smoothstep(0.1, 0.12) * holes.mask.blur(0.02).smoothstep(0.01, 0.06)",
    # the noise stays under the edge
    "(holes.mask.blur(0.012) + 0.15 * (noise - 0.5)).smoothstep(0.1, 0.12)",
    # a subtracted main term: off is where it is meant to pass
    "(holes.mask.blur(0.012) - holes.mask + 0.02 * noise).levels(0.05, 0.3)",
    # two terms of the same size: a mix, not an edge with noise
    "(fbm(freq=3, seed=5) + noise).smoothstep(0.9, 1.0)",
])
def test_w273_quiet(tmp_path, capsys, ring):
    rep = _stats(tmp_path, capsys, RING.format(ring=ring))
    assert "W273" not in _codes(rep["diagnostics"])
