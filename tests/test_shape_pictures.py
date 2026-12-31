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
