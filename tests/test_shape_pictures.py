"""patina sheet for shapes: a picture of any size, from an exact place, in other light."""

import numpy as np
import pytest
from PIL import Image

from patina.cli import main

SHAPE = """from patina.shape import *
def build():
    m = Model()
    m.add("block", box(0.1, 0.1, 0.1, round=0.01).move(z=0.05), "chrome")
    m.add("ball", ball(0.03).move(x=0.12, z=0.03), "phosphated")
    return m
"""


@pytest.fixture
def shape(tmp_path):
    f = tmp_path / "thing.py"
    f.write_text(SHAPE)
    return f


def _sheet(shape, *more):
    out = shape.with_name("s.png")
    assert main(["sheet", str(shape), "--quick", "--each", "-o", str(out), *more]) == 0
    return [np.asarray(Image.open(p)).astype(float) for p in sorted(out.with_suffix("").iterdir())]


def test_size_eye_sun_and_studio(shape, gpu_device):
    eye = ["--picture", "480x200", "--eye", "-0.3,-0.4,0.2", "--to", "0,0,0.05"]
    a, = _sheet(shape, *eye)
    assert a.shape == (200, 480, 3)
    b, = _sheet(shape, *eye, "--sun", "-20,60")
    c, = _sheet(shape, *eye, "--studio")
    d, = _sheet(shape, *eye, "--studio", "--sun", "80,40")
    assert min(np.abs(x - y).mean() for x, y in ((a, b), (a, c), (c, d))) > 1


def test_eye_is_where_it_says(gpu_device):
    """From the place that --view stands at it is the same picture."""
    from patina.model.view import _out, Shot, distance, picture
    from patina.shape import Model, ball

    m = Model()
    m.add("b", ball(0.05).move(z=0.05), "brass")
    M = m.build()
    s = Shot(yaw=40, pitch=20)
    eye = (M.lo + M.hi) / 2 + _out(s) * distance(M.lo, M.hi, s, 160, 120)
    a, b = picture(M, s, 160, 120, frames=4), picture(M, Shot(eye=tuple(eye)), 160, 120, frames=4)
    assert np.abs(a.astype(int) - b).max() <= 2


def test_what_shows_is_what_the_eye_sees(tmp_path):
    """Only what shows of a skin is measured: from --eye that is what is seen from there, and the picture is not kept for another place."""
    from patina.model.build import picture_key
    from patina.model.view import _in_view, _out, distance, Shot
    from patina.shape import Model, box

    m = Model()
    m.stuff("iron", colour="#3b3e40", skin="casting", rough=0.6, worn=0.2)
    m.add("block", box(0.1, 0.1, 0.1).move(z=0.05), "iron")
    M = m.build()
    P, N = np.array([[0, -0.05, 0.05], [0, 0.05, 0.05], [0, 0, 0.1]]), np.array([[0, -1.0, 0], [0, 1.0, 0], [0, 0, 1.0]])
    front, back = Shot(eye=(0, -0.4, 0.05), at=(0, 0, 0.05)), Shot(eye=(0, 0.4, 0.05), at=(0, 0, 0.05))
    assert _in_view(P, N, M, [front], 160, 120).tolist() == [True, False, False]
    assert _in_view(P, N, M, [back], 160, 120).tolist() == [False, True, False]
    s = Shot(yaw=40, pitch=20)
    eye = tuple((M.lo + M.hi) / 2 + _out(s) * distance(M.lo, M.hi, s, 160, 120))
    assert (_in_view(P, N, M, [s], 160, 120) == _in_view(P, N, M, [Shot(eye=eye)], 160, 120)).all()

    part, keys = M.meshes[0], []
    for shot in (front, back):
        part.skin.seen = ((False, repr(shot)), lambda P, N, shot=shot: _in_view(P, N, M, [shot], 160, 120), False)
        keys.append([picture_key(part, n) for n in (512, 1024)])
    assert keys[0][0] == keys[1][0], "measured whole: good for every place"
    if part.skin.fine(1024) > part.skin.WINDOW:
        assert keys[0][1] != keys[1][1]


@pytest.mark.parametrize("bad", [["--picture", "5000x100"], ["--picture", "big"], ["--eye", "1,2"], ["--to", "0,0,0"], ["--sun", "a,b"], ["--eye", "0,0,1", "--to", "0,0,1"]])
def test_mistakes_are_named(shape, bad, capsys, gpu_device):
    assert main(["sheet", str(shape), *bad]) == 1
    assert "E205" in capsys.readouterr().err


def test_modes_from_an_eye(shape, gpu_device):
    assert len(_sheet(shape, "--picture", "200x160", "--eye", "0.3,-0.4,0.2", "--mode", "all")) == 4


def test_studio_lights_are_the_same_in_both_languages():
    """What the shader mirrors (BOXES in view.wgsl) is what lights the thing (BOXES in view.py)."""
    import re

    from patina.model import view

    text = (view.Path(view.__file__).with_name("view.wgsl")).read_text(encoding="utf-8")
    there = [float(x) for b in re.findall(r"Box\((vec3.*?\), [\d.]+)\)", text) for x in re.findall(r"(?<![\w.])-?\d+\.\d+", b)]
    assert there == [x for to, half, light in view.BOXES for x in (*to, *half, light)]


def test_relief_is_grey_and_shows_what_clay_does_not(tmp_path, gpu_device):
    """The heights of a worn stuff without its colours: neither the smooth mesh nor the finished surface."""
    f = tmp_path / "old.py"
    f.write_text('from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff("hide", colour="#7a2a10", skin="leather", worn=0.6)\n    m.add("pad", box(0.1, 0.03, 0.1, round=0.003).move(z=0.05), "hide")\n    return m\n')
    view = ["--picture", "320x240", "--view", "20,15", "--focus", "-0.01,-0.015,0.05"]
    relief, clay, full = (_sheet(f, *view, "--mode", k)[0][30:90, 100:280] for k in ("relief", "clay", "material"))
    spread = lambda x: (x.max(-1) - x.min(-1)).mean()  # noqa: E731
    assert spread(relief) < 0.4 * spread(full)
    assert relief.mean(-1).std() > 1.5 * clay.mean(-1).std()
