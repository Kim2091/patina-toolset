"""patina start and patina compare: every start renders by itself, takes over a measured original, and the comparison says what differs."""

import re
import numpy as np
import pytest
from PIL import Image, ImageDraw

from patina.cli import main
from patina.core.evaluator import evaluate
from patina.lang import compile_file
from patina.start import starts

STARTS = starts()


def _original(path):
    im = Image.new("RGB", (128, 128), "#b4b2a8")
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(2)
    for x, y in zip(rng.integers(0, 124, 220), rng.integers(60, 126, 220)):
        d.rectangle([x, y, x + 3, y + 1], fill="#4a3a30")
    for y in range(0, 128, 16):
        d.line([(0, y), (127, y)], fill="#181614")
    im.save(path)


@pytest.mark.parametrize("name", STARTS)
def test_every_start_is_described_and_renders_by_itself(name):
    s = STARTS[name]
    assert s.about and s.change and s.path.with_name(f"{name}.measured.pat").is_file()
    res = compile_file(s.path, require_material=True)
    assert res.ok, res.diagnostics
    assert not [d for d in res.diagnostics if d.code.startswith("W")], res.diagnostics
    f = evaluate(res.ir, size=(256, 256), outputs=["albedo", "roughness", "height"]).fields
    assert all(np.isfinite(v).all() for v in f.values())
    assert f["albedo"][..., :3].std() > 0.01 and f["height"].std() > 0.005


def test_start_measures_writes_the_recipe_and_compares(tmp_path, capsys):
    _original(tmp_path / "old.png")
    out = tmp_path / "work"
    args = ["start", "painted_boards", str(tmp_path / "old.png"), "-o", str(out), "--wrap", "x", "--without", "10,10,30,30", "--size", "512"]
    assert main(args) == 0
    said = capsys.readouterr().out
    assert (out / "recipe.compare.png").is_file() and (out / "recipe.height.png").is_file() and "brightness in 8 x 8 fields" in said
    assert "--wrap x --rows dark --uncut --without 10,10,30,30" in said                         # its own settings and the user's
    assert 'use("original.measured.pat")' in (out / "recipe.pat").read_text()
    alb = np.asarray(Image.open(out / "recipe.albedo.png"), float).mean(2)
    n = len(alb)
    assert abs(alb[: n // 3].mean() - 0xB0) < 30 and alb[: n // 3].mean() > alb[2 * n // 3:].mean() + 8      # its colours, and the damage where it is
    assert main(args) != 0 and "exists already" in "".join(capsys.readouterr())                # never over somebody's recipe
    assert main([*args, "--force"]) == 0


def test_the_list_and_a_wrong_name(capsys):
    assert main(["start"]) == 0
    assert all(n in capsys.readouterr().out for n in ("painted_boards",))
    assert main(["start", "nothing", "x.png"]) != 0 and "painted_boards" in "".join(capsys.readouterr())


def test_the_comparison_names_the_field_that_is_wrong():
    from patina.preview.beside import numbers

    a = np.full((256, 256, 3), 100, np.uint8)
    b = np.full((512, 512, 3), 100, np.uint8)
    b[128:192, 64:128] = 160                                                                    # field row 3, column 2
    b[:, -1] = 200
    said = "\n".join(numbers(a, b, "x"))
    assert "row 3, column 2 is too bright: 100 in the original, 160 in yours" in said
    assert "THE BORDER SHOWS" in said and "top and bottom" not in said


def test_the_level_comes_from_the_original(tmp_path):
    """an original half as bright as the start's own colours: the start follows; a recipe without the line stays as it is"""
    from patina.start import match_level

    a = np.random.default_rng(3).integers(50, 110, (128, 128, 3)).astype(np.uint8)
    Image.fromarray(a).save(tmp_path / "old.png")
    r = tmp_path / "r.pat"
    text = "level = rgb(1, 1, 1)  # note\nmaterial(base=surface(albedo=level * \"#c8c8c8\" * (0.8 + 0.4 * fbm(freq=30)), roughness=0.8))\n"
    r.write_text(text)
    level = match_level(r, tmp_path / "old.png", 256)
    assert 0.1 < level[0] < 0.4 and "# note" in r.read_text() and f"rgb({level[0]:g}," in r.read_text()
    alb = evaluate(compile_file(r, require_material=True).ir, size=(256, 256), outputs=["albedo"]).fields["albedo"][..., :3]
    assert abs(alb.mean() - ((a / 255.0) ** 2.2).mean()) < 0.03
    r.write_text(text.replace("level = rgb(1, 1, 1)", "level = 1"))
    assert match_level(r, tmp_path / "old.png", 256) is None and "level = 1" in r.read_text()


def test_compare_prints_warnings_as_sentences(tmp_path, capsys):
    _original(tmp_path / "old.png")
    (tmp_path / "r.pat").write_text("material(base=surface(albedo=\"#808080\" * fbm(freq=7.5), roughness=0.8, height=fbm(freq=9)))\n")
    assert main(["compare", str(tmp_path / "r.pat"), str(tmp_path / "old.png"), "--size", "256"]) == 0
    said = capsys.readouterr().out
    assert "W205" in said and "Diagnostic(" not in said and "NEXT: " in said


def test_the_level_follows_only_what_counts(tmp_path):
    """a blue window in a red wall must not tint the wall"""
    from patina.start import match_level
    a = np.full((64, 64, 3), (140, 80, 60), np.uint8)
    a[16:48, 16:48] = (40, 60, 200)
    Image.fromarray(a).save(tmp_path / "wall.png")
    r = tmp_path / "r.pat"
    text = 'level = rgb(1, 1, 1)\nmaterial(base=surface(albedo="#8c503c" * level, roughness=0.8, metallic=0))\n'
    r.write_text(text)
    assert match_level(r, tmp_path / "wall.png", 256, without=[(16, 16, 48, 48)]) == pytest.approx([1, 1, 1], abs=0.03)
    r.write_text(text)
    red, _, blue = match_level(r, tmp_path / "wall.png", 256)
    assert blue > 1.15 * red                                          # without being told, it takes the window for a part of the wall


def test_what_was_left_out_can_be_drawn_with_the_printed_lines(tmp_path):
    from patina.lang.interp import compile_recipe
    from patina.start import own_things
    t = own_things([(1, 1, 5, 5), (17, 34, 114, 92)], 128)
    assert "17,34,114,92" in t and "x - 17" in t
    code, layers = t.split("Before material(...):\n")[1].split("and as the last layers")
    dedent = lambda s: "\n".join(line[4:] for line in s.splitlines())
    recipe = dedent(code) + '\nmaterial(relief=0.02, base=surface(albedo="#884433", roughness=0.9, metallic=0, height=fbm(freq=8)), layers=[\n' + layers.split("\n", 1)[1] + "\n])\n"
    res = compile_recipe(recipe, require_material=True)
    assert res.ok, res.diagnostics


def test_the_material_repeats_the_way_the_original_does():
    from patina.start import starts

    for s in starts().values():
        said = {k: re.findall(r'\nmaterial\(.*', s.recipe("m.pat", k))[-1] for k in ("both", "x", "none")}
        assert 'tile="' not in said["both"] and said["x"].count('tile="x"') == 1 and said["none"].count('tile="none"') == 1, s.name


def test_a_start_without_a_picture_or_a_folder_says_so(tmp_path, monkeypatch, capsys):
    from patina.cli import main
    from patina.start import starts

    monkeypatch.chdir(tmp_path)
    (tmp_path / "start").write_text("a script of somebody's")
    (tmp_path / "wall.png").write_bytes(b"")
    name = next(iter(starts()))
    for args, words in ((["start", name], "needs a picture"), (["start", name, "wall.png", "-o", "start"], "is a file"), (["start", name, "none.png", "-o", "new"], "no such file")):
        assert main(args) != 0
        got = capsys.readouterr()
        assert words in got.out + got.err
    assert sorted(x.name for x in tmp_path.iterdir()) == ["start", "wall.png"]                    # and nothing was written
