"""Shapes that move: the example keeps its limits, a collision and a broken limit are found."""
import runpy
import shutil
from pathlib import Path

import numpy as np
import pytest

from patina.cli import main
from patina.shape import Model, box, tube
from patina.shape.motion import Rig, ease, limits, shift, turn
from patina.shape.net import ShapeError
from patina.shape.run import load

ARM = Path(__file__).resolve().parents[1] / "examples" / "shapes" / "moving_arm.py"


def test_ease_rests_at_its_keys():
    assert ease(-1, (0, 2), (1, 5)) == 2 and ease(3, (0, 2), (1, 5), (2, 4)) == pytest.approx(4)
    assert abs(ease(1.001, (0, 2), (1, 5), (2, 4)) - 5) < 1e-6


def test_limits_name_the_worst_moment():
    r = limits(lambda t: {"knee": 10 * t, "rod": 0.5}, {"knee": (0, 25), "rod": (0, 1)}, [0, 1, 2, 3])
    assert r["knee"] == (0, 30, 1, 3) and r["rod"][2] == 0
    with pytest.raises(ShapeError, match="elbow"):
        limits(lambda t: {"elbow": 1}, {}, [0])


def test_the_arm_moves_without_a_collision():
    a = runpy.run_path(str(ARM), run_name="arm")
    rig = Rig(load(ARM), a["pose"], joints=a["J"])
    assert set(rig.links) == {"base", "boom", "stick", "lift_barrel", "lift_rod"} and rig.sweep([0, 3]) == []
    assert a["J"].check(a["pose"], np.arange(0, a["END"], 0.1)) == {}
    at_rest, later = rig.model(0), rig.model(3)
    assert at_rest.triangles > 5000 and later.hi[2] < at_rest.hi[2] - 0.3                # the arm has come down
    assert np.allclose(at_rest.lo[2], later.lo[2], atol=1e-6)                            # its foot has not


def test_a_collision_is_found_where_it_is():
    m = Model()
    m.stuff("paint", colour="#888888")
    m.add("wall", box(0.1, 1, 1), "paint")
    m.add("bar", box(0.6, 0.1, 0.1).move(0.5, 0, 0.5), "paint")
    rig = Rig(m, lambda t: {"wall": np.eye(4), "bar": shift(x=-t) @ turn(0)}, lambda name, stuff: name)
    (a, b, n, hits, t, lo, hi), = rig.sweep([0, 0.1, 0.3])
    assert {a, b} == {"wall", "bar"} and n == 1 and t == pytest.approx(0.3) and hits > 0
    with pytest.raises(ShapeError, match="door"):
        Rig(m, lambda t: {"wall": np.eye(4)}, lambda name, stuff: "door")


def test_what_touches_at_rest_is_no_collision():
    m = Model()
    m.stuff("paint", colour="#888888")
    m.add("wall", box(0.1, 1, 1), "paint")
    m.add("bar", box(0.6, 0.1, 0.1).move(0.3, 0, 0.5), "paint")                          # its end is let into the wall
    m.goes_into("bar")
    rig = Rig(m, lambda t: {"wall": np.eye(4), "bar": shift(z=-0.3 * t)}, lambda name, stuff: name)
    assert rig.sweep([0]) == [] and len(rig.sweep([0], all=True)) == 1
    (*_, n, hits, t, lo, hi), = rig.sweep([0, 1])                                        # now it cuts through the wall somewhere else
    assert n == 1 and t == 1 and hits > 0


def _hose(sag):
    x = np.linspace(0, 1, 30)
    return np.stack([x, 0 * x, -sag * np.sin(np.pi * x)], 1)


def test_a_hose_bends_and_keeps_its_thickness():
    m = Model()
    m.stuff("rubber", colour="#222222")
    m.add("hose", tube(_hose(0.1), 0.02), "rubber")
    rig = Rig(m, lambda t: {"hose": (shift(z=1 + t), _hose(0.4 + 0.3 * t))}, lambda name, stuff: name, rest=-1)
    same, later = rig.model(-1), rig.model(0)
    line = np.stack([np.linspace(0, 1, 2000), np.zeros(2000), 1 - 0.4 * np.sin(np.pi * np.linspace(0, 1, 2000))], 1)
    away = np.linalg.norm(later.meshes[0].P[:, None] - line[None], axis=2).min(1)
    assert away.max() == pytest.approx(0.02, abs=0.0015)
    assert np.allclose(np.linalg.norm(later.meshes[0].N, axis=1), 1, atol=1e-5) and len(same.meshes[0].T) == len(later.meshes[0].T)


def test_at_rest_a_bent_link_is_where_it_was():
    m = Model()
    m.stuff("rubber", colour="#222222")
    m.add("hose", tube(_hose(0.2), 0.02), "rubber")
    rig = Rig(m, lambda t: {"hose": (np.eye(4), _hose(0.2))}, lambda name, stuff: name)
    q, v = rig.sets[0][0], rig.sets[0][5]
    assert np.allclose(rig.model(0).meshes[0].P, q.P[v], atol=1e-5)


def test_a_finished_film_keeps_stuff_and_picture(tmp_path):
    from patina.model.view import Shot

    m = Model()
    m.stuff("red", colour="#c01010", rough=0.6)
    m.add("bar", box(0.6, 0.3, 0.3), "red")
    rig = Rig(m, lambda t: {"bar": turn(40 * t)}, lambda name, stuff: name)
    q = rig.model(1, skins=True).meshes[0]
    assert np.array_equal(q.UV, rig.built.meshes[0].UV[rig.sets[0][5]])
    rig.film(tmp_path / "f", [0, 1], lambda t: Shot(30, 20, box=((-0.4,) * 3, (0.4,) * 3)), size=(160, 120), frames=2, skins=200)
    from PIL import Image
    a, b = (np.asarray(Image.open(f), float) for f in sorted((tmp_path / "f").glob("*.png")))
    r = a[50:70, 70:90].mean((0, 1))
    assert r[0] > 1.6 * r[1] and np.abs(a - b).mean() > 0.5
    with pytest.raises(ShapeError, match="drawn anew"):
        rig.model(0, scene=box(1, 1, 0.1), skins=True)


def test_worn_stuffs_keep_their_pictures_when_they_move():
    """The films showed the plain colours of worn stuffs: the rig built the model without their pictures, and nothing said so."""
    m = Model()
    m.stuff("paint", colour="#4d6a50", rough=0.5, worn=0.6, dirt=0.5, pixel=0.01)
    m.add("bar", box(0.6, 0.3, 0.3, 0.01), "paint")
    want = m.build().meshes
    for rig in (Rig(m, lambda t: {"bar": turn(40 * t)}, lambda name, stuff: name, skins=k) for k in (False, True)):
        got = rig.model(1, skins=True).meshes
        assert [q.look for q in got] == [q.look for q in want] and all(q.skin is not None and q.skin.shape_key == w.skin.shape_key for q, w in zip(got, want))
        assert all(len(q.P) == len(q.UV) for q in got)
        assert rig.built.meshes[0].skin is not None


def test_what_stands_still_is_not_worked_out_again(tmp_path):
    from PIL import Image

    from patina.model.view import Shot

    def rig():
        m = Model()
        m.stuff("red", colour="#c01010", rough=0.6)
        m.stuff("blue", colour="#1010c0", rough=0.6)
        m.add("bar", box(0.6, 0.3, 0.3), "red")
        m.add("foot", box(0.5, 0.5, 0.1).move(z=-0.3), "blue")
        return Rig(m, lambda t: {"bar": turn(40 * max(t - 1, 0)), "foot": np.eye(4)}, lambda name, stuff: name)

    r = rig()
    a, b, c = (r.model(t, skins=True).meshes for t in (0, 1, 2))
    still, moves = (next(i for i, q in enumerate(r.sets) if r.links[q[4][0]] == k) for k in ("foot", "bar"))
    assert a[still] is b[still] is c[still] and a[moves] is b[moves] and c[moves] is not b[moves]
    assert np.array_equal(r.model(0, skins=True).meshes[moves].P, a[moves].P)                # and back again
    view = lambda t: Shot(30, 20, box=((-0.4,) * 3, (0.4,) * 3))  # noqa: E731
    for skins in (0, 200):                                                                     # in a row as each alone
        rig().film(tmp_path / "row", [0, 1, 2], view, size=(160, 120), frames=2, skins=skins, around=((0, 0, 0), 1))
        rig().film(tmp_path / "alone", [2], view, size=(160, 120), frames=2, skins=skins, around=((0, 0, 0), 1))
        x, y = (np.asarray(Image.open(tmp_path / k / "0002.00.png"), int) for k in ("row", "alone"))
        assert np.abs(x - y).max() <= 1


MOVER = """
from patina.shape import *
from patina.shape.joints import Joints
J = Joints()
J.joint("base")
J.joint("arm", "base", (0, 0, 1), range=(0, 40))
END = 1.0
def pose(t): return {"arm": %s * t}
def build():
    m = Model()
    m.add("base", box(0.3, 0.3, 0.8))
    m.add("arm", box(0.2, 0.2, 0.5).move(z=1))
    return m
"""


def test_the_command_checks_a_file(tmp_path, capsys):
    f = tmp_path / "mover.py"
    f.write_text(MOVER % 30)
    assert main(["motion", "check", str(f)]) == 0 and "0 leave their range, 0 pairs touch" in capsys.readouterr().out
    f.write_text(MOVER % 60)
    assert main(["motion", "check", str(f)]) == 1 and "arm leaves its range" in capsys.readouterr().out
    f.write_text("from patina.shape import *\ndef build(): return box(1, 1, 1)\n")
    assert main(["motion", "check", str(f)]) != 0 and "needs J, pose, END" in "".join(capsys.readouterr())


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_stopped_film_goes_on(tmp_path, capsys, monkeypatch):
    from patina.shape import motion_cli

    f, made, film = tmp_path / "mover.py", [], Rig.film
    f.write_text((MOVER % 30))
    monkeypatch.setattr(motion_cli, "PIECE", 0.5)

    def once(self, out, times, *a, **k):
        if made == [1]:
            made.append(2)
            raise KeyboardInterrupt
        made.append(1 if not made else 3)
        return film(self, out, times, *a, **k)

    monkeypatch.setattr(Rig, "film", once)
    ask = ["motion", "film", str(f), "-o", str(tmp_path / "a.mp4"), "--size", "64x48", "--fps", "4", "--looks", "1"]
    try:
        main(ask)
    except KeyboardInterrupt:
        pass
    assert made == [1, 2] and not (tmp_path / "a.mp4").exists()
    assert main(ask) == 0 and made == [1, 2, 3] and (tmp_path / "a.mp4").stat().st_size > 500 and not (tmp_path / "a.parts").exists()
