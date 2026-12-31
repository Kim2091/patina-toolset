"""Paint that rusts, cracks and comes off (patina/mesh/pieces.py): the same damage at every size of the picture, and in the order in which it happens."""

import numpy as np
import pytest

from patina.mesh.pieces import Cuts, Film, noise

W, CHIP = 0.2, 0.004


def plate(n):
    a = (np.arange(n) + 0.5) / n * W
    x, y = (q.ravel() for q in np.meshgrid(a, a))
    return np.c_[x, y, 0 * x], np.tile([0, 0, 1.0], (n * n, 1)), np.min([x, y, W - x, W - y], 0), np.full(n * n, 1.0)


@pytest.fixture(scope="module")
def film():
    return Film(*plate(300), rust=0.6, chip=CHIP, seed=3)


def test_every_size_shows_the_same_damage(film):
    small, large = (film.at(*plate(n))["bare"].reshape(n, n) for n in (200, 600))
    a, b = small > 0, large.reshape(200, 3, 200, 3).mean((1, 3)) > 0.5
    assert 0.05 < a.mean() < 0.6 and (a & b).sum() > 0.95 * (a | b).sum()


def test_same_number_same_damage_and_another_number_another_one(film):
    q = plate(200)
    a = film.at(*q)
    b = Film(*plate(300), rust=0.6, chip=CHIP, seed=3).at(*q)
    c = Film(*plate(300), rust=0.6, chip=CHIP, seed=4).at(*q)
    assert all(np.array_equal(a[k], b[k]) for k in a)
    assert ((a["bare"] > 0) & (c["bare"] > 0)).sum() < 0.8 * (a["bare"] > 0).sum()


def test_no_rust_leaves_the_film_sound_and_more_rust_takes_more(film):
    q = plate(200)
    none, little = (Film(*plate(300), rust=r, chip=CHIP, seed=3).at(*q) for r in (0.0, 0.25))
    assert not none["bare"].any() and not none["primer"].any() and not none["lift"].any() and (none["front"] < 0).all()
    assert little["bare"].mean() < film.at(*q)["bare"].mean()


def test_paint_comes_off_only_where_the_rust_has_got_below_it(film):
    d = film.at(*plate(400))
    lost = (d["bare"] > 0) | (d["primer"] > 0)
    assert not ((d["bare"] > 0) & (d["primer"] > 0)).any() and not d["lift"][lost].any()
    assert d["lift"].max() < 0.004 and (d["front"][d["lift"] > 0] > -1.5 * CHIP).all()
    assert d["bare"][d["front"] < -5 * CHIP].sum() == 0
    assert (d["rim"][~lost] > 0).all() and d["rim"].max() <= CHIP * 1.0001


def test_pieces_are_about_as_large_as_asked_for():
    P, N, *_ = plate(300)
    c = Cuts(P, N, np.full(len(P), 0.02), seed=1)
    assert 40 < c.count < 250                            # 100 squares of 2 cm
    number, near = c.at(P, N)
    assert (number == c.number).all() and near.min() < 0.001 and (near >= 0).all()


def test_noise_is_even():
    x = noise(plate(300)[0], 0.01, 4, 0.5, 1)
    assert abs(x.mean()) < 0.25 and 0.7 < x.std() < 1.3


def test_flake_and_curl_turn_what_they_say(film):
    q = plate(300)
    large, flat = (Film(*plate(300), rust=0.6, chip=CHIP, seed=3, **k) for k in ({"flake": 2.0}, {"curl": 0.0}))
    assert large.cuts.count < 0.5 * film.cuts.count
    assert flat.at(*q)["lift"].max() == 0 < film.at(*q)["lift"].max() and np.array_equal(flat.at(*q)["bare"], film.at(*q)["bare"])


def test_a_thick_coat_breaks_round_a_corner_in_one_piece():
    a, z = (q.ravel() for q in np.meshgrid((np.arange(200) + .5) / 200 * .5, (np.arange(200) + .5) / 200 * .5))
    o, n = 0 * a, len(a)
    P, N = np.r_[np.c_[a, o, z], np.c_[o, a, z]], np.r_[np.tile([0, -1., 0], (n, 1)), np.tile([-1., 0, 0], (n, 1))]
    near = np.minimum.reduce([a, z, .5 - z])
    q = P, N, np.minimum(np.r_[near, near], .05), np.full(2 * n, .05)

    def differs(thick):                                  # just left and just right of the corner: is it off on one side only?
        total, some = 0, 0
        for seed in range(6):
            b = Film(*q, rust=.35, chip=.05, points=.3, seed=seed, thick=thick).at(*q)
            assert not (thick and b["primer"].any())     # it has no top coat of its own
            left, right = (b["bare"][k:k + n][a < .005] > 0 for k in (0, n))
            some += left.mean()
            total += (left != right).mean()
        assert .5 < some < 5.5
        return total / 6
    assert differs(True) < .10 and differs(True) < .5 * differs(False)
