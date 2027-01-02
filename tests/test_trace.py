"""Pictures by rays (patina.model.trace), on any card and on the processor."""
import numpy as np
import pytest

from patina.shape import box, Model
from patina.shape.motion import Rig, turn


def still():
    m = Model()
    m.stuff("red", colour="#c01010", rough=0.6)
    m.stuff("steel", colour="#b0b0b8", rough=0.25, metal=1)
    m.add("block", box(0.5, 0.5, 0.5).move(z=0.25), "red")
    m.add("plate", box(0.5, 0.05, 0.9).move(x=0.6, z=0.45), "steel")
    return m


@pytest.fixture(scope="module")
def drawn():
    from patina.model.view import Drawing, Loaded, Shot, View

    v = View.of()
    on, d = Loaded(v, still().build(), 64), Drawing(v, 160, 120)
    d.aim(on, Shot(25, 18))
    yield d
    d.close()
    on.close()


def lit(d, rounds, denoise):
    d.trace(rounds, denoise)
    return d.rays.light(rounds, denoise)


@pytest.mark.gpu
def test_the_denoiser_keeps_the_light_and_takes_the_grain(drawn):
    far, plain, clean = lit(drawn, 128, False), lit(drawn, 8, False), lit(drawn, 8, True)
    assert np.isfinite(clean).all() and abs(clean.mean() / far.mean() - 1) < 0.02 and abs(plain.mean() / far.mean() - 1) < 0.02
    err = lambda a: np.abs(a - far).mean()  # noqa: E731
    assert err(clean) < 0.8 * err(plain)


@pytest.mark.gpu
def test_more_rounds_come_closer(drawn):
    far = lit(drawn, 256, False)
    a, b = (np.sqrt(((lit(drawn, n, False) - far) ** 2).mean()) for n in (4, 64))
    assert b < 0.45 * a


@pytest.mark.gpu
def test_a_thing_throws_its_shadow_on_the_ground(drawn):
    """Everything is where a ray from the eye says it is, and the ground behind the block, away from the sun, is darker than the one before it."""
    light = lit(drawn, 32, True)
    M = drawn._camera((0, 0))

    def at(x, y):
        p = M @ [x, y, 0, 1]
        return light[round((0.5 - p[1] / p[3] / 2) * 120), round((p[0] / p[3] / 2 + 0.5) * 160)].mean()

    assert at(-0.4, -0.1) > 2 * at(0.3, -0.05)                 # between block and plate no sun arrives


@pytest.mark.gpu
def test_a_film_by_rays_is_the_same_as_each_picture_alone(tmp_path):
    from PIL import Image

    from patina.model.view import Shot

    def rig():
        m = Model()
        m.stuff("red", colour="#c01010", rough=0.6)
        m.stuff("blue", colour="#1010c0", rough=0.6)
        m.add("bar", box(0.6, 0.3, 0.3), "red")
        m.add("foot", box(0.5, 0.5, 0.1).move(z=-0.3), "blue")
        return Rig(m, lambda t: {"bar": turn(40 * t), "foot": np.eye(4)}, lambda name, stuff: name)

    view = lambda t: Shot(30, 20, box=((-0.4,) * 3, (0.4,) * 3))  # noqa: E731
    for skins in (0, 200):
        rig().film(tmp_path / "row", [0, 1, 2], view, size=(160, 120), skins=skins, around=((0, 0, 0), 1), rays=4)
        rig().film(tmp_path / "alone", [2], view, size=(160, 120), skins=skins, around=((0, 0, 0), 1), rays=4)
        x, y = (np.asarray(Image.open(tmp_path / k / "0002.00.png"), int) for k in ("row", "alone"))
        assert x.std() > 8 and np.abs(x - y).mean() < 0.5
