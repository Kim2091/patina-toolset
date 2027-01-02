"""weave: the drafts of the cloth, thread counts, crammed threads, the yarn (fibres, fuzz, hairs, crossings)."""

import numpy as np
import pytest

from patina.core.registry import get_registry
from patina.testing import properties as P
from patina.tex.reference.weave import counts, float_place, up
from tests.test_wear_kit import border_rank, ev, run  # noqa: F401  (ev is a fixture)


def share(pattern, over, n=80):
    j, i = np.mgrid[0:n, 0:n]
    return 1 - float(up(pattern, over, i, j).mean())


@pytest.mark.parametrize("pattern, over, across", [("plain", 2, 1 / 2), ("twill", 2, 1 / 3), ("twill", 3, 1 / 4), ("basket", 2, 1 / 2), ("satin", 2, 1 / 5)])
def test_share_of_crossings_with_the_across_thread_on_top(pattern, over, across):
    assert share(pattern, over, 60) == pytest.approx(across, abs=1e-6)


def test_twill_steps_one_thread_per_row_and_herringbone_turns_back():
    j, i = np.mgrid[0:48, 0:48]
    t = up("twill", 2, i, j)
    assert (t[1:, :-1] == t[:-1, 1:]).all()                               # the same one row down, one thread to the left
    h = up("herringbone", 2, i, j)
    assert (h[1:, :11] == h[:-1, 1:12]).all() and (h[1:, 13:24] == h[:-1, 12:23]).all()      # 12 threads one way, 12 the other


def test_counts_are_whole_repeats():
    p = dict(count=100, rows=0, pattern="twill", over=2)
    assert counts(p) == (102, 102) and counts({**p, "rows": 50}) == (102, 51) and counts({**p, "pattern": "satin"}) == (100, 100)


def test_crammed_threads_hide_the_ones_they_cross(ev):  # noqa: F811
    kw = dict(count=24, pattern="twill", over=2, rough=0.0)
    even, denim = (run(ev, "weave", **kw, **w) for w in (dict(width=0.95), dict(width=1.5, across_width=0.7)))
    assert denim["across"].mean() < 0.7 * even["across"].mean()
    assert denim["across"].min() == 0.0 and denim["across"].max() == 1.0


def test_every_thread_has_its_id(ev):  # noqa: F811
    out = run(ev, "weave", count=8, rows=12, width=0.9, rough=0.0)
    ids = np.unique(out["id"])
    assert set(ids) - {0} == set(range(1, 1 + 12 + 8)) and ((out["across"] > 0.5) == ((out["id"] > 0) & (out["id"] <= 12))).mean() > 0.97


def test_cloth_finer_than_the_texels_shows_its_mean_not_stripes(ev):  # noqa: F811
    kw = dict(count=531, rows=396, pattern="twill", over=2, width=1.5, across_width=0.72, rough=0.0)
    small, large = (run(ev, "weave", px=px, **kw)["across"] for px in (256, 2048))
    true = large.reshape(256, 8, 256, 8).mean((1, 3))
    assert abs(small.mean() - true.mean()) < 0.01 and np.abs(small - true).mean() < 0.04      # one sample per texel: 0.35


@pytest.mark.parametrize("params", [{}, dict(count=40, rows=30, pattern="twill", rough=1.0), dict(count=30, pattern="satin", width=1.3),
                                    dict(count=48, pattern="herringbone", over=3), dict(count=36, pattern="basket", over=3)])
def test_cloth_runs_on_over_the_border(ev, params):  # noqa: F811
    out = run(ev, "weave", **params)
    for name in ("height", "across", "tone", "hairs", "fray"):
        for axis in (0, 1):
            assert border_rank(out[name], axis) > 0.01, (name, axis)


NET = dict(count=6, width=0.3, rough=1.0, fibres=12, seed=3)


def test_smooth_wire_has_no_fibres(ev):  # noqa: F811
    out = run(ev, "weave", count=8, rough=0.0, hairs=1.0, fibres=8)
    assert out["hairs"].max() == 0 and np.ptp(out["tone"]) == 0 and np.ptp(out["fray"]) == 0
    assert np.array_equal(out["height"], run(ev, "weave", count=8, rough=0.0, hairs=0.0, fibres=40, twist=1.0)["height"])


def test_hairs_grow_with_their_parameter_and_leave_the_threads(ev):  # noqa: F811
    bare, some, many = (run(ev, "weave", px=512, **NET, hairs=v) for v in (0.0, 0.3, 1.0))
    assert bare["hairs"].max() == 0
    assert 0 < some["hairs"].mean() < many["hairs"].mean()
    holes = bare["height"] == 0
    assert holes.mean() > 0.3 and (many["hairs"][holes] > 0.3).mean() > 0.03          # they reach into the holes of the net


def test_the_side_of_a_thread_is_frayed(ev):  # noqa: F811
    """Along the side of a thread the border moves in and out from fibre to fibre; that of a wire is straight."""
    def ragged(**kw):
        h = run(ev, "weave", px=1024, **{**NET, **kw})["height"] > 0.1
        row = h[1024 * 5 // 12 - 40:1024 * 5 // 12 + 40, 1024 // 3 - 85:1024 // 3 + 85]             # a thread running down, between two crossings
        return np.abs(np.diff(row.sum(1).astype(float))).mean()
    assert ragged(rough=0.0) == 0 and ragged(hairs=0.6) > 0.5        # texels per row; 0.92 measured


def test_tone_and_fray_vary_along_a_thread(ev):  # noqa: F811
    out = run(ev, "weave", px=1024, count=8, width=0.9, rough=0.8, hairs=0.2)
    for v in np.unique(out["id"])[1:]:
        on = out["id"] == v
        assert out["tone"][on].std() > 0.08 and out["fray"][on].std() > 0.05, v
    assert 0.3 < out["tone"].mean() < 0.55


def test_fibres_too_fine_to_see_leave_the_mean(ev):  # noqa: F811
    """The same cloth from afar: as light, as high and as worn as from close up."""
    kw = dict(count=24, rough=0.8, fibres=24, hairs=0.3)
    small, large = (run(ev, "weave", px=px, **kw) for px in (256, 2048))
    for name in ("height", "tone", "fray", "hairs"):
        assert abs(small[name].mean() - large[name].mean()) < 0.025, name


def test_the_upper_thread_rests_on_the_lower_one(ev):  # noqa: F811
    """At a crossing of a net the cloth is higher than either thread beside it, and never above 1."""
    out = run(ev, "weave", px=1024, **{**NET, "rough": 0.5}, hairs=0.0)
    h, at = out["height"], [round(1024 * i / 6) for i in range(6)]
    def top(y, x):
        return h[np.ix_(np.arange(y - 28, y + 28) % 1024, np.arange(x - 28, x + 28) % 1024)].max()
    crossing = np.mean([top(y, x) for y in at for x in at])
    between = np.mean([top(y, x + 85) for y in at for x in at] + [top(y + 85, x) for y in at for x in at])
    assert crossing > between + 0.1 and h.max() <= 1.0


def test_a_thread_covers_the_one_below_over_its_whole_width(ev):  # noqa: F811
    """Where a thread is on top it shows from side to side, as wide as beside the crossing: no stripe of the lower one along its flanks."""
    out = run(ev, "weave", px=1024, **{**NET, "rough": 0.4}, hairs=0.0)
    for i in range(1, 6):
        for j in range(1, 6):
            y, x, down = round(1024 * j / 6), round(1024 * i / 6), (i + j) % 2
            mine = (out["id"] == (1 + 6 + i if down else 1 + j))[y - 60:y + 60, x - 60:x + 60]
            mine = mine if down else mine.T                                       # each row crosses the thread
            spans = [np.nonzero(row)[0] for row in mine]
            assert np.mean([len(s) / (s[-1] - s[0] + 1) for s in spans[52:68]]) > 0.95, (i, j)       # a frayed side may gap in a row
            assert np.mean([len(s) for s in spans[52:68]]) > 0.85 * np.mean([len(s) for s in spans[:8] + spans[-8:]]), (i, j)


def test_shrunk_cloth_bows_its_floats_and_leans_them_along_the_diagonal(ev):  # noqa: F811
    i, j = np.meshgrid(np.arange(1, 5), np.arange(4))
    place = float_place("twill", 3, i, j)
    assert sorted(place[:, 0]) == [-1, 0, 0, 1] and (place[up("twill", 3, i, j) == 0] == 0).all()         # first, middle, last crossing, and the dip
    kw = dict(count=8, rows=8, pattern="twill", over=3, width=0.7, across_width=0.5, rough=0.0, hairs=0.0)
    flat, bowed = (run(ev, "weave", shrunk=s, **kw) for s in (0.0, 1.0))
    px = flat["height"].shape[0]
    at = px // 8
    # thread 2 lies on top at rows 3, 4, 5 and dips at 2 and 6: seen at its middle it is as high as before, at its first crossing lower
    column = lambda o, row: o["height"][row * at, 2 * at - at // 2:2 * at + at // 2]                      # noqa: E731
    assert column(bowed, 4).max() == pytest.approx(column(flat, 4).max(), abs=1e-3)
    assert column(bowed, 3).max() < column(flat, 3).max() - 0.1 and column(bowed, 5).max() < column(flat, 5).max() - 0.1
    down = lambda row: np.average(np.arange(at), weights=(bowed["id"][row * at, 2 * at - at // 2:2 * at + at // 2] == 1 + 8 + 2).astype(float))  # noqa: E731
    assert down(3) - down(5) > 0.3 * at                                   # its upper end leans to the right, as the diagonal climbs


@pytest.mark.parametrize("params", [dict(pattern="twill", over=3), dict(pattern="herringbone", count=32), dict(pattern="satin", count=10), dict(pattern="basket")])
def test_shrunk_cloth_is_the_same_in_shader_and_reference(ev, params):  # noqa: F811
    decl = get_registry().lookup("weave")
    p = decl.full_params({**dict(count=12, rows=12, width=1.4, across_width=0.7, rough=0.5, hairs=0.3, shrunk=0.9), **params})
    shader, ctx = P.run_node(ev, decl, p, {}, (128, 128)), P._ctx((128, 128), decl=decl)
    numpy_ = decl.reference_fn()(ctx, {}, decl.kernel_values(p, ctx))
    for name in ("height", "across", "tone", "fray"):
        assert (np.abs(shader[name] - numpy_[name]) > 4.5e-3).mean() < 0.01, name
