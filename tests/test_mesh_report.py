"""patina.mesh.report: the numbers about a finished net, and where they are shown."""

import json

import numpy as np
import pytest

from patina import cli
from patina.mesh import report as R
from patina.shape import box, detail


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))
    detail()
    yield
    detail()


CUBE = np.array([[x, y, z] for x in (0, 1) for y in (0, 1) for z in (0, 1)], float)
FACES = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])


def cubes(*places, size=1.0):
    P = np.concatenate([(CUBE - 0.5) * (s if isinstance(s, (int, float)) else size) + p for p, s in places])
    T = np.concatenate([FACES + 8 * i for i in range(len(places))])
    N = P - np.repeat([p for p, _ in places], 8, 0)
    return P, N / np.linalg.norm(N, axis=1)[:, None], T, np.repeat(np.arange(len(places)), 12)


def test_a_plain_cube():
    P, N, T, part = cubes(((0, 0, 0), 1.0))
    r = R.measure(P, N, T, None, part, ["cube"])
    assert (r["triangles"], r["corners"], r["pieces"], r["triangles_in_repeats"]) == (12, 8, 1, 0)
    assert r["thin"]["triangles"] == 0 and r["hidden"]["share_of_surface"] == 0
    assert r["box_fill"] == pytest.approx(1)             # halves of upright rectangles fill their boxes best
    assert R.findings(r) == []


def test_what_lies_inside_is_hidden_and_a_window_shows_it():
    P, N, T, part = cubes(((0, 0, 0), 1.0), ((0, 0, 0), 0.8))
    r = R.measure(P, N, T, None, part, ["shell", "core"])
    assert r["hidden"]["share_of_surface"] == pytest.approx(0.64 / 1.64, abs=0.02)
    assert list(r["hidden"]["parts"]) == ["core"]
    assert "W422" in [c for c, *_ in R.findings(r)]
    glass = R.measure(P, N, T, None, part, ["shell", "core"], clear=part == 0)
    assert glass["hidden"]["share_of_surface"] == 0


def test_faces_pressed_together_are_hidden():
    P, N, T, part = cubes(((0, 0, 0), 1.0), ((1, 0, 0), 1.0))
    r = R.measure(P, N, T, None, part, ["left", "right"])
    assert r["hidden"]["share_of_surface"] == pytest.approx(2 / 12, abs=0.03)


def test_thin_triangles_name_their_part():
    P = np.array([[0, 0, 0], [1, 0, 0], [1, 0.01, 0], [0, 0, 1], [1, 0, 1], [0, 1, 1.0]])
    r = R.measure(P, np.tile([0, 0, 1.0], (6, 1)), [[0, 1, 2], [3, 4, 5]], None, [0, 1], ["needle", "good"])
    assert r["thin"]["triangles"] == r["thin"]["under_1_degree"] == 1 and r["thin"]["parts"] == {"needle": 1}
    assert R.findings(r) and all(c != "W421" for c, *_ in R.findings(r))                        # a few of them are no reason to warn
    r["thin"] |= {"triangles": R.MANY_THIN + 1, "share": 0.5}
    assert "W421" in [c for c, *_ in R.findings(r)]


def test_repeated_pieces_and_what_doubles_corners():
    P, N, T, part = cubes(((0, 0, 0), 1.0), ((3, 0, 0), 1.0), ((6, 0, 0), 0.5))
    r = R.measure(P, N, T, None, part, list("abc"))
    assert (r["pieces"], r["different_pieces"], r["triangles_in_repeats"]) == (3, 2, 12)
    P, N, T, _ = cubes(((0, 0, 0), 1.0))
    loose, own = P[T].reshape(-1, 3), np.arange(36).reshape(-1, 3)
    flat = np.repeat(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), 3, 0)
    r = R.measure(loose, flat, own, np.random.default_rng(0).random((36, 2)))
    assert r["corners_per_triangle"] == 3 and r["split_by"] == {"normals": 16, "texture": 12, "material and part": 0}
    assert "W423" in [c for c, *_ in R.findings(r)]


def test_measures_are_the_same_every_time():
    p = box(0.3, 0.2, 0.1, 0.01).one().nets[0]
    assert R.measure(p.P, p.N, p.T) == R.measure(p.P, p.N, p.T)


def test_budgets():
    assert R.over_budget(100_000, "hero") == [] and R.over_budget(100_001, "hero")[0][0] == "W410"
    assert set(R.BUDGET) == set(R.MEANT)


def test_nothing_is_no_error():
    r = R.measure(np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3), int))
    assert r == {"triangles": 0} and R.lines(r) == [] and R.findings(r) == []


def test_the_commands_show_it(tmp_path, capsys):
    f = tmp_path / "thing.py"
    f.write_text("from patina.shape import *\ndef build():\n    m = Model()\n    m.add('body', box(.3, .2, .1, .01), 'paint')\n    m.add('core', box(.2, .1, .05).move(0, 0, .02), 'steel')\n    return m\n")
    assert cli.main(["mesh", str(f)]) == 0
    out = capsys.readouterr().out
    assert "never seen from outside" in out and "W422" in out and "--budget hero" in out
    assert cli.main(["mesh", str(f), "--json", "--budget", "background"]) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["topology"]["triangles"] == doc["summary"]["triangles"] and list(doc["topology"]["hidden"]["parts"]) == ["core"]
    assert cli.main(["check", str(f)]) == 0
    assert "W422" in capsys.readouterr().out
