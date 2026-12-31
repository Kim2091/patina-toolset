"""The standard maps of a mesh in metres (patina.mesh.maps) and the wear made from them: a map says where, noise only breaks up the outline."""

import json

import numpy as np
import pytest
from PIL import Image

from patina import cli
from patina.lang.wear_calls import CALLS
from patina.mesh.maps import EDGE, asked, edge_level, hollow_level
from patina.mesh.rays import Scene, places
from patina.shape import box
from patina.shape.run import load
from patina.shape.skin import SkinError, compile_skin

SHAPE = '''
from patina.shape import *
def build():
    m = Model()
    m.stuff("test", colour="#5a6b52", skin="wear.pat", pixel=0.0004)
    m.add("plate", box(0.16, 0.10, 0.01, round=0), "test")
    m.add("block", box(0.05, 0.05, 0.05, round=0).move(-0.04, 0, 0.01), "test")
    m.add("bar", tube([(0.045, 0, 0.008), (0.045, 0, 0.06)], 0.01, bend=0.0), "test")
    return m
'''


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))


def nets(*parts):
    return [(n.P, n.T) for p in parts for n in p.nets]


def ask(whole, what, P, N, reach, rays=256):
    s = Scene(whole)
    try:
        return getattr(s, what)(places(np.array(P, np.float32), np.array(N, np.float32)), reach, rays)
    finally:
        s.close()


# ------------------------------------------------------------------ what is measured

UP, OUT = (0, 0, 1), (0, -1, 0)


@pytest.mark.parametrize("big", (0.05, 1.0, 20.0))
def test_an_edge_reads_the_same_on_a_small_thing_and_on_a_large_one(big):
    h, r, by = big / 2, 0.004, 0.00008
    at = [(0, 0, big), (0, -h + by, big), (h - by, -h + by, big), (0, -h + 0.5 * r, big), (0, -h + 1.1 * r, big)]
    face, edge, corner, near, off = np.clip(-ask(nets(box(big, big, big, round=0)), "bend", at, [UP] * 5, r) / EDGE, -1, 1)
    assert face == 0 == off                                                 # exactly: noise times this stays nothing
    assert edge == pytest.approx(2 / 3, abs=0.03) and corner > 0.95
    assert near / edge == pytest.approx(edge_level(0.5), abs=0.04)


def test_the_foot_of_a_wall_is_a_hollow_and_shut_in():
    whole = nets(box(2, 2, 0.1, round=0), box(1, 1, 1, round=0).move(0, 0, 0.1))
    at, r = [(0, -0.5 - d, 0.1) for d in (1e-5, 0.05, 0.1, 0.21)] + [(0, -0.5, 0.6)], 0.2
    N = [UP] * 4 + [OUT]
    bend, light = ask(whole, "bend", at, N, 0.02), ask(whole, "open", at, N, r, 1024)
    assert bend[0] / EDGE == pytest.approx(2 / 3, abs=0.03) and bend[3] == 0 == bend[4]
    assert light[3] == 1 == light[4]                                        # open is 1 to the last digit, so 1 - open is nothing
    for i, d in ((0, 1e-5), (1, 0.05), (2, 0.1)):
        assert 1 - light[i] == pytest.approx(0.5 * hollow_level(d / r), abs=0.02)


def test_thickness_is_in_metres():
    v = ask(nets(box(1, 1, 0.01, round=0)), "thick", [(0, 0, 0.01)], [UP], 0.5, 512)[0]
    assert v == pytest.approx(0.01, abs=1e-4)
    assert ask(nets(box(1, 1, 1, round=0)), "thick", [(0, 0, 1)], [UP], 0.1)[0] == pytest.approx(0.1, abs=1e-3)


def test_what_runs_down_starts_right_below_a_ledge():
    whole = nets(box(1, 1, 1, round=0), box(0.4, 0.1, 0.02, round=0).move(0, -0.55, 0.6))
    at = [(0, -0.5, 0.59), (0, -0.5, 0.5), (0, -0.5, 0.35), (0.35, -0.5, 0.5), (0.35, -0.5, 0.95), (0, 0, 1)]
    v = ask(whole, "runs", at, [OUT] * 5 + [UP], 0.2, 48)
    assert v[0, 0] > 0.9 and v[1, 0] == pytest.approx(0.5, abs=0.05) and v[2, 0] == 0 == v[3, 0]
    assert 0.3 < v[4, 0] < 0.6 and v[5, 0] == 0                             # a top edge gives less than a ledge, a floor nothing
    assert v[1, 1:] == pytest.approx((0, -0.5, 0.6), abs=0.003)


def test_the_cut_side_of_a_plate_knows_the_way_along_it():
    from patina.mesh.maps import _side, facing

    whole = nets(box(1, 0.05, 0.8, round=0), box(0.6, 0.6, 0.6, round=0).move(3, 0, 0))              # a plate that stands, and a block
    at = np.array([(0.2, 0.01, 0.8), (0.3, 0.01, 0.8), (0.5, 0.01, 0.4), (0, -0.025, 0.4), (3, 0, 0.6)])
    out = np.array([UP, UP, (1, 0, 0), OUT, UP], float)
    s = Scene(whole)
    try:
        v = _side(s, at, out, np.concatenate([facing(P, T) for P, T in whole]), 0.09, 12)
    finally:
        s.close()
    assert list(v[:, 7]) == [1, 1, 1, 0, 0]                                 # neither the face of the plate nor the block
    along = np.einsum("ij,ij->i", v[:, :3], at)
    assert abs(along[1] - along[0]) == pytest.approx(0.1, abs=1e-5) and abs(v[2, 2]) == pytest.approx(1, abs=1e-5)
    through = np.einsum("ij,ij->i", v[:, 3:6], at) - v[:, 6]
    assert min(through[0], 0.05 - through[0]) == pytest.approx(0.015, abs=1e-5)


def test_the_radius_that_is_asked_for():
    assert [asked("curvature"), asked("curvature", ["medium"]), asked("thickness", [], {"radius": 0.02}), asked("world_normal")] == ["0.002", "0.008", "0.02", ""]
    for name, args in (("curvature", ["huge"]), ("curvature", [0]), ("curvature", [1, 2]), ("curvature", [True]), ("id", [1]), ("ambient_occlusion", [float("nan")])):
        assert asked(name, args).startswith("!")


# ------------------------------------------------------------------ what it does to a surface


class Worn:
    """The test shape, with masks written into its metal channel."""

    def __init__(self, folder):
        self.pat = folder / "wear.pat"
        self.py = folder / "thing.py"
        self.py.write_text(SHAPE)

    def __call__(self, mask):
        self.pat.write_text(f'material(albedo="#808080", roughness=0.5, metallic={mask})\n')
        s = load(self.py).build().meshes[0].skin
        a = s.evaluate(1024).fields["metallic"]
        m = s.measured(1024)
        self.P, self.N, self.on = np.asarray(m["position"])[..., :3], np.asarray(m["normal_ws"])[..., :3], np.asarray(m["coverage"]) > 0
        return a if a.ndim == 2 else a[..., 0]

    def places(self):
        x, y, z = np.moveaxis(self.P, -1, 0)
        up, side = self.N[..., 2] > 0.99, np.abs(self.N[..., 2]) < 0.01
        far = np.maximum(np.maximum(-0.065 - x, x + 0.015), np.abs(y) - 0.025)               # metres from the block
        bar = np.hypot(x - 0.045, y)
        rim = np.minimum(0.08 - np.abs(x), 0.05 - np.abs(y))                                 # metres from the edge of the plate
        plate = self.on & up & (np.abs(z - 0.01) < 1e-4)
        wall = self.on & side & (np.abs(y + 0.025) < 1e-4) & (np.abs(x + 0.04) < 0.017)
        return {"open": plate & (far > 0.02) & (bar > 0.03) & (rim > 0.012), "edge": plate & (rim < 0.0008), "foot": plate & (far > 0) & (far < 0.0015) & (rim > 0.012),
                "wall": wall & (z > 0.03) & (z < 0.05), "bar": self.on & side & (np.abs(bar - 0.01) < 3e-4) & (z > 0.03) & (z < 0.048), "below": self.on & (self.N[..., 2] < -0.99)}


@pytest.fixture
def worn(tmp_path):
    return Worn(tmp_path)


@pytest.mark.parametrize("noise", ("", ", noise=1", ", noise=fbm3d(thing.position, scale=900, octaves=6, seed=9)", ", seed=5"))
def test_an_open_flat_face_stays_clean_whatever_the_noise(worn, noise):
    a = worn(f"thing.edge_wear(amount=0.6, width=0.0018{noise})")
    at = worn.places()
    assert all(at[k].sum() > 200 for k in at)
    assert a[at["open"]].max() == 0 == a[at["wall"]].max() == a[at["foot"]].max()
    lost = a[at["edge"]].mean()
    assert lost > 0.9 if "noise=" in noise else 0.25 < lost < 0.95          # a broken line, unless the noise given is never low
    assert a[at["bar"]].max() == 0                                          # a round bar bends everywhere and is no edge
    d = worn(f"thing.dirt(amount=0.6, width=0.004{noise})")
    assert d[at["open"]].max() == 0 == d[at["wall"]].max() == d[at["edge"]].max() == d[at["bar"]].max() and d[at["foot"]].mean() > 0.6


def test_dust_lies_on_top_and_what_ran_down_is_on_walls(worn):
    a = worn("thing.dust(amount=0.6)")
    at = worn.places()
    assert a[at["open"]].min() > 0.02 and a[at["open"]].std() < 0.2         # everywhere, not in islands
    assert a[at["foot"]].mean() > a[at["open"]].mean() and a[at["wall"]].max() == 0 == a[at["below"]].max()
    s = worn("thing.streaks(amount=0.7, length=0.02, width=0.003)")
    assert s[at["open"]].max() == 0 == s[at["below"]].max()
    wall = np.abs(worn.P[..., 1] + 0.025) < 1e-4
    top, low = (wall & worn.on & (np.abs(worn.P[..., 0] + 0.04) < 0.02) & (worn.P[..., 2] > a) & (worn.P[..., 2] < b) for a, b in ((0.05, 0.058), (0.015, 0.018)))
    assert s[top].mean() > 0.05 and s[low].max() == 0


@pytest.mark.parametrize("name", CALLS)
def test_more_wear_means_more_and_none_means_none(worn, name):
    more = ", contrast=0" if name != "edge_wear" else ""
    share = [float(worn(f"thing.{name}(amount={a}{more if not a else ''})")[worn.on].mean()) for a in (0, 0.3, 0.6, 1)]
    assert share[0] == 0 and all(b > a for a, b in zip(share, share[1:], strict=False))


def test_the_width_is_where_the_bare_band_ends(worn):
    for w in (0.002, 0.005):
        a = worn(f"thing.edge_wear(amount=0.5, width={w}, contrast=1, noise=0.5)")
        plate = worn.on & (worn.N[..., 2] > 0.99) & (np.abs(worn.P[..., 2] - 0.01) < 1e-4) & (np.abs(worn.P[..., 0]) < 0.05)
        assert (0.05 - np.abs(worn.P[..., 1][plate & (a > 0.9)])).max() == pytest.approx(w, abs=0.0006)


def test_mistakes_say_what_to_write():
    for line, words in (("thing.edge_ware()", "E102"), ("thing.curvature(\"huge\")", "medium"), ("thing.dirt(wide=1)", "wide")):
        with pytest.raises(SkinError) as e:
            compile_skin(f"material(albedo=\"#808080\", roughness=0.5, metallic={line})\n", "x.pat", ["a"])
        assert words in str(e.value) or any(words in f"{d.code} {d.message} {d.hint}" for d in e.value.diagnostics)


# ------------------------------------------------------------------ patina bake


def test_bake_writes_the_seven_maps_of_a_shape(worn, tmp_path, capsys):
    worn("0")
    out = tmp_path / "maps"
    assert cli.main(["bake", str(worn.py), "--size", "512", "-o", str(out), "--json"]) == 0
    doc = json.loads(capsys.readouterr().out)
    seven = {"normal", "world_normal", "id", "ambient_occlusion", "curvature", "position", "thickness"}
    assert {f.stem for f in out.glob("*.png")} == seven == {f.stem for f in (out / "on_object").glob("*.png")}
    assert set(doc["ids"]) == {"plate", "block", "bar"}
    c = np.asarray(Image.open(out / "curvature.png"), np.float64) / 65535
    assert abs(np.median(c) - 0.5) < 1e-4 and c.max() > 0.8 and c.min() < 0.3


def test_bake_reads_a_mesh_from_elsewhere_and_refuses_what_is_not_there(tmp_path, capsys):
    f = tmp_path / "cube.obj"
    f.write_text("".join(f"v {x} {y} {z}\n" for x in (0, 1) for y in (0, 1) for z in (0, 1)) + "f 1 2 4 3\nf 5 7 8 6\nf 1 5 6 2\nf 3 4 8 7\nf 1 3 7 5\nf 2 6 8 4\n")
    out = tmp_path / "maps"
    assert cli.main(["bake", str(f), "--size", "256", "--maps", "curvature:0.05,ao", "--flat", "--raw", "-o", str(out)]) == 0
    assert {p.name for p in out.iterdir()} == {"curvature_50mm.png", "curvature_50mm.npy", "ambient_occlusion.png", "ambient_occlusion.npy"}
    assert np.load(out / "ambient_occlusion.npy").min() > 0.99              # nothing hides a cube from itself
    capsys.readouterr()
    for bad in ("shine", "curvature:huge", "id:0.1", "edge_convex"):
        assert cli.main(["bake", str(f), "--maps", bad, "-o", str(out)]) != 0
    assert cli.main(["bake", str(tmp_path / "none.glb"), "-o", str(out)]) != 0


def test_the_start_of_a_run_does_not_jump_from_pixel_to_pixel():
    """Noise that is asked there (rusty water) would come out as rows of dots."""
    from patina.mesh.maps import facing, measure
    from patina.shape import Model

    m = Model()
    m.stuff("a", colour="#777777", worn=.5, pixel=.001)
    m.add("wall", box(.4, .1, .4, round=.03), "a")             # over a round edge the rays of neighbouring pixels start at different heights
    s = m.build().meshes[0].skin
    d = s.measured(512)
    r = measure(d, facing(s.P, s.T), s.whole, ["runs@0.1"], s.layout.density_at(512))["runs@0.1"]
    on = (np.asarray(d["normal_ws"])[..., 1] < -.9) & (r[..., 0] > .1)
    both = on[:, 1:] & on[:, :-1]
    step = np.linalg.norm(np.diff(r[..., 1:], axis=1), axis=2)[both]
    apart = np.linalg.norm(np.diff(np.asarray(d["position"])[..., :3], axis=1), axis=2)[both]
    assert both.sum() > 1000 and np.percentile(step / apart, 95) < 3


@pytest.mark.parametrize("n", [1, 5, 33, 700])
def test_an_empty_box_of_the_tree_is_out_of_every_rays_way(n, gpu_device):
    """The tree is filled up to a power of two. An empty box with its corners the wrong way round let every ray in: a place of a large part looked into 267,000 of them, and a step on the card took a third of a second."""
    P = np.random.default_rng(3).random((3 * n, 3))
    s = Scene.of([(P, np.arange(3 * n).reshape(-1, 3))], gpu_device)
    b = np.frombuffer(gpu_device.queue.read_buffer(s.boxes), np.float32).reshape(-1, 2, 4)[1:, :, :3]
    assert (b[:, 0] <= b[:, 1]).all()
    assert (np.abs(b) < 10).all((1, 2)).sum() < 4 * n                             # the boxes that hold something
    s.close()
