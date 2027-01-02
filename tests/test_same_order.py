"""A shape file gives the same triangles at each start, so that what was kept on disk is found again; the nearest piece is really the nearest."""

import os
import subprocess
import sys

import numpy as np

from patina.shape.check import _off
from patina.shape.ground import _closest

SHAPE = '''from patina.shape import Model, Part, box

def build():
    m = Model()
    all_ = Part()
    for i, name in enumerate({"left", "right", "top", "bottom", "front", "back", "middle"}):
        all_ += box(0.1, 0.1, 0.1 + 0.01 * len(name)).move(x=0.2 * i)
    m.add("boxes", all_, "grey")
    print("ORDER", [round(float(n.P[:, 2].max()), 3) for n in all_.nets])
    return m
'''


def test_a_set_of_names_has_the_same_order_at_each_start(tmp_path):
    f = tmp_path / "boxes.py"
    f.write_text(SHAPE)
    env = {k: v for k, v in os.environ.items() if k != "PYTHONHASHSEED"} | {"PATINA_CACHE_DIR": str(tmp_path / "cache")}
    said = []
    for _ in range(4):
        r = subprocess.run([sys.executable, "-m", "patina.cli", "check", str(f)], capture_output=True, text=True, timeout=120, env=env)
        assert r.returncode == 0, r.stderr
        said.append([x for x in (r.stdout + r.stderr).splitlines() if x.startswith("ORDER")])
    assert said[0] and all(x == said[0] for x in said)


def test_exit_code_and_arguments_survive_the_second_start(tmp_path):
    f = tmp_path / "broken one.py"
    f.write_text("def build():\n    return nothing\n")
    r = subprocess.run([sys.executable, "-m", "patina.cli", "check", str(f)], capture_output=True, text=True, timeout=120)
    assert r.returncode == 1 and "nothing" in r.stdout + r.stderr


def test_off_finds_the_nearest_triangle():
    rng = np.random.default_rng(3)
    for count, size in ((40, 0.5), (600, 0.03)):         # a few large ones, whose corners are far from what is nearest; many small ones
        A = rng.random((count, 1, 3)) + rng.normal(0, 1, (count, 3, 3)) * size * rng.random((count, 1, 1)) ** 3
        Y = rng.random((200, 3)) * (1, 1, 0.3) + (0, 0, 1.6)
        y, a = np.repeat(np.arange(len(Y)), count), np.tile(np.arange(count), len(Y))
        true = np.linalg.norm(_closest(Y[y], A[a])[0] - Y[y], axis=1)
        d, who = _off(Y, A)
        k = int(d.argmin())
        assert np.isclose(d[k], true.min()) and (y[true.argmin()], a[true.argmin()]) == (k, who[k])
