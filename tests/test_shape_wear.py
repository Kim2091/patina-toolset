"""Wear that follows the shape: what is measured on it, its own picture, the ready recipes, one's own recipe, export."""

import json

import numpy as np
import pytest

from patina import cli
from patina.shape import ball, box, Model, read, ShapeError
from patina.shape.bake import drips, measure
from patina.shape.run import load
from patina.shape.skin import compile_skin, filled, FOLDER, reach, SkinError, windows

SHAPES = '''
from patina.shape import *
def build():
    m = Model()
    m.stuff("mine", colour="#336699", rough=0.4, coat=1)
    m.stuff("own", colour="#c08040", worn=0.1)
    m.wear(0.7, rust=0.3)
    m.add("body", box(.2, .1, .1, round=.002), "mine")
    m.add("lid", box(.1, .06, .02, round=.001).move(0, 0, .1), "mine")
    m.add("knob", box(.02, .02, .02).move(.08, 0, .1), "own")
    m.add("screw", bolt(.008, "hex").move(-.08, 0, .1), "steel")
    m.add("window", box(.02, .01, .02).move(0, -.055, .05), "glass")
    return m
'''


@pytest.fixture(autouse=True)
def _own_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))


@pytest.fixture
def worn(tmp_path):
    f = tmp_path / "worn.py"
    f.write_text(SHAPES)
    return f


def nets(*parts):
    return [(n.P, n.T) for p in parts for n in p.nets]


def test_what_is_measured_on_a_block_on_a_plate():
    whole = nets(box(1, 1, .1), box(.3, .3, .3).move(0, 0, .1))             # the plate's top at 0.1, the block stands on it
    up, out = (0, 0, 1), (0, -1, 0)
    at = {"edge": ((0, -.499, .1), up), "corner": ((.4985, -.4985, .1), up), "face": ((.35, .35, .1), up), "foot": ((0, -.151, .1), up), "wall": ((0, -.15, .25), out), "below": ((.3, .3, 0), (0, 0, -1))}
    P, N = (np.array([v[i] for v in at.values()], np.float32) for i in (0, 1))
    got = measure(P, N, whole, 0.01)
    v = {k: {m: float(got[m][i]) for m in got} for i, k in enumerate(at)}
    assert v["corner"]["edges"] > v["edge"]["edges"] > 0.5
    assert max(v[k]["edges"] for k in ("face", "foot", "wall")) < 0.05
    assert v["foot"]["hollows"] > 0.7 and max(v[k]["hollows"] for k in ("face", "edge", "wall")) < 0.05
    assert v["corner"]["corners"] > v["face"]["corners"] and v["face"]["ao"] > 0.9 > v["foot"]["ao"]
    assert v["face"]["sky"] > 0.8 and v["below"]["sky"] < 0.05


def test_runs_go_down_from_a_hollow_and_nowhere_else():
    a, z = np.meshgrid(np.linspace(0, 2 * np.pi, 400, endpoint=False), np.linspace(0, 1, 200))
    N = np.stack([np.cos(a), np.sin(a), 0 * a], -1).reshape(-1, 3)
    P = N * .3 + np.stack([0 * a, 0 * a, z], -1).reshape(-1, 3)                          # a pipe with a ring round it at 0.6 m, and a wall that leans
    ring = (np.abs(P[:, 2] - .6) < .01).astype(float)
    v = drips(P, N, ring, .3, .01)
    below = v[(P[:, 2] < .58) & (P[:, 2] > .5)]
    assert below.min() > .5 and below.std() < .15 and v[P[:, 2] > .62].max() == 0 == v[P[:, 2] < .28].max()
    assert np.all(np.diff(v.reshape(200, 400).mean(1)[60:115]) > 0)                      # fades on its way down
    assert drips(P, np.tile([0., 0, 1], (len(P), 1)), ring, .3, .01).max() == 0          # nothing runs along a floor
    y, z = (x.ravel() for x in np.meshgrid(np.linspace(-.5, .5, 200), np.linspace(0, 1, 200)))
    lean = drips(np.stack([-.2 * z, y, z], 1), np.tile([.98, 0, .196], (len(y), 1)), (np.hypot(y, z - .7) < .02).astype(float), .3, .01)
    assert lean[(np.abs(y) < .01) & (np.abs(z - .6) < .02)].min() > .4 and lean[np.abs(y) > .04].max() == 0


def test_wear_reaches_every_stuff_but_glass_and_leaves_an_own_setting(worn):
    M = load(worn).build()
    got = {x.name: x for x in M.meshes}
    assert got["glass"].skin is None and all(got[k].skin is not None for k in ("mine", "own", "dark_steel"))
    assert [got[k].about.wear.worn for k in ("mine", "own", "dark_steel")] == [0.7, 0.1, 0.7]
    assert [got[k].skin.file.stem for k in ("mine", "own", "dark_steel")] == ["painted", "solid", "bare"]
    assert "worn  = 0.7" in got["mine"].skin.text and "rust  = 0.3" in got["mine"].skin.text
    x, flat = got["mine"], load(worn).build(skins=False)
    assert x.UV.min() >= 0 and x.UV.max() <= 1
    a = next(y for y in flat.meshes if y.name == "mine")
    assert len(a.T) == len(x.T) and np.allclose(a.P[a.T], x.P[x.T], atol=1e-6)           # the same triangles in the same order


def test_the_picture_lies_where_it_was_made_for(worn):
    from patina.model.build import pictures

    x = next(y for y in load(worn).build().meshes if y.name == "mine")
    m = x.skin.measured(256)
    c = x.P[x.T].mean(1)                                                    # the middle of each large triangle, looked up in the picture as the model view does it
    big = np.linalg.norm(np.cross(x.P[x.T[:, 1]] - x.P[x.T[:, 0]], x.P[x.T[:, 2]] - x.P[x.T[:, 0]]), axis=1) > 2e-3
    uv = x.UV[x.T].mean(1)[big]
    i = np.clip((uv * 256).astype(int), 0, 255)
    assert big.sum() >= 10 and np.linalg.norm(m["position"][i[:, 1], i[:, 0], :3] - c[big], axis=1).max() < 0.004

    f, on = pictures(x, 256), m["coverage"] > 0
    f = {k: np.asarray(v, float).reshape(256, 256, -1) for k, v in f.items()}
    edge, face = on & (m["edges"] > .6), on & (m["edges"] < .02) & (m["corners"] < .1) & (m["ao"] > .9)
    assert f["metallic"][edge].mean() > 0.2 > 0.05 > f["metallic"][face].mean()          # the steel shows on edges (the primer round it is no metal), not on open faces
    assert f["coat"][edge].mean() < 0.6 < f["coat"][face].mean()


@pytest.mark.parametrize("kind", ["painted", "bare", "solid"])
def test_the_ready_recipes_are_new_at_zero(kind):
    m = Model()
    how = {"painted": {"coat": 1}, "bare": {"metal": 1}, "solid": {}}[kind]
    m.stuff("a", colour=(.2, .3, .4), rough=.4, worn=0, dirt=0, dust=0, rust=0, **how)
    m.add("b", box(.2, .1, .1, round=.003), "a")
    x = m.build().meshes[0]
    assert x.skin.file == FOLDER / f"{kind}.pat"
    r = x.skin.evaluate(256)
    F, on = r.fields, x.skin.measured(256)["coverage"] > 0
    assert "W210" not in {w["code"] for w in r.warnings}                    # none of its layers has a place here, and that is as it should be
    assert np.allclose(np.median(F["albedo"][on][:, :3], 0), (.2, .3, .4), rtol=.12) and np.asarray(F["coat"])[on].min() > .7
    assert abs(np.median(F["roughness"][on]) - .4) < .06 and np.ptp(F["metallic"][on]) < .02


def test_a_texture_keeps_its_relief_when_it_ages(tmp_path):
    (tmp_path / "ribs.pat").write_text('w = fbm(freq=12, seed=1).levels(0.3, 0.7)\nmaterial(albedo=mix("#404040", "#c0c0c0", w), roughness=0.6, metallic=0, height=w)\n')
    f = tmp_path / "a.py"
    f.write_text('from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff("a", picture="ribs.pat", size=0.2, worn=0.3)\n    m.add("b", box(.2, .2, .2), "a")\n    return m\n')
    x = load(f).build().meshes[0]
    F, on = x.skin.evaluate(512).fields, x.skin.measured(512)["coverage"] > 0
    assert F["albedo"][on][:, 0].std() > .05 and np.asarray(F["height"])[on].std() > 1e-5 and F["normal"][on][:, :2].std() > .02


def test_a_recipe_of_ones_own(tmp_path, capsys):
    f, r = tmp_path / "a.py", tmp_path / "my.pat"
    assert cli.main(["shape", "solid", "--new", str(r)]) == 0 and cli.main(["shape", "wooden", "--new", str(tmp_path / "x.pat")]) == 1
    assert "painted" in capsys.readouterr().err
    r.write_text('base = surface(albedo="#00ff00", roughness=0.5)  # was\nworn = 0.2\nmaterial(base=surface(albedo=mix(base.albedo, "#ff0000", thing.part_mask("lid") * worn), roughness=base.roughness))\n')
    f.write_text('from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff("a", skin="my.pat", worn=1)\n    m.add("box", box(.2, .1, .1), "a")\n    m.add("lid", box(.1, .1, .02).move(0, 0, .11), "a")\n    return m\n')
    x = load(f).build().meshes[0]
    F, m = x.skin.evaluate(256).fields, x.skin.measured(256)
    lid = (m["coverage"] > 0) & (m["position"][..., 2] > .115)
    assert np.allclose(F["albedo"][lid][:, :3], (1, 0, 0), atol=.02)          # its base stays, nothing was said about it; worn was
    r.write_text(r.read_text().replace('"lid"', '"lit"'))
    assert cli.main(["check", str(f)]) == 1
    err = capsys.readouterr().err
    assert "E401" in err and "my.pat:3" in err and "box, lid" in err


def test_mistakes():
    with pytest.raises(SkinError, match="there is no such map"):
        compile_skin("material(albedo=thing.edge, roughness=1)", "a.pat", ["x"])
    with pytest.raises(SkinError, match="makes no material"):
        compile_skin("a = thing.edges", "a.pat", ["x"])
    with pytest.raises(ShapeError, match="from 0 to 1"):
        Model().stuff("a", colour="#fff", worn=2)
    with pytest.raises(ShapeError, match="from 0 to 1"):
        Model().wear(0.5, rust=-1)
    assert filled('a = f("#12", 3)  # why\nab = 2\n', a="1") == "a = 1  # why\nab = 2\n"


def test_worn_things_in_files_and_pictures(worn, tmp_path):
    from PIL import Image

    out = tmp_path / "files"
    assert cli.main(["export", str(worn), "-o", str(out), "--format", "usda+glb", "--size", "128"]) == 0
    glb = next(out.rglob("*.glb"))
    raw = glb.read_bytes()
    j = json.loads(raw[20:20 + int.from_bytes(raw[12:16], "little")])
    coat = [m["extensions"]["KHR_materials_clearcoat"] for m in j["materials"] if "KHR_materials_clearcoat" in m.get("extensions", {})]
    assert len(coat) == 1 and "clearcoatTexture" in coat[0]
    assert read(glb).triangles == load(worn).whole().triangles and len(list(out.rglob("*.dds"))) >= 9
    assert cli.main(["sheet", str(worn), "-o", str(tmp_path / "a.png"), "--view", "30,20", "--width", "512", "--quick"]) == 0
    assert np.asarray(Image.open(tmp_path / "a.png").convert("RGB")).std() > 10


def test_a_plain_stuff_has_the_colour_that_was_asked_for():
    from patina.lang import compile_recipe
    from patina.model.build import plain_recipe
    from patina.shape.stuff import linear
    from patina.core.evaluator import evaluate

    want = linear("#144080")
    r = evaluate(compile_recipe(plain_recipe(want, 0.6, 0.0, 2.0), "plain", require_material=True).ir, size=(16, 16))
    for channel in ("albedo", "emissive"):
        assert np.asarray(r.fields[channel])[..., :3].reshape(-1, 3).mean(0) == pytest.approx(want, abs=2e-3)


@pytest.mark.parametrize("kind", ["painted", "bare"])
def test_rust_and_dirt_on_metal_are_no_metal(kind):
    """What lies on steel hides it: a layer that says nothing about metal would keep that of the steel below."""
    def metal(**wear):
        m = Model()
        m.stuff("a", colour=(.2, .3, .4), rough=.4, **{"worn": .7, "dirt": 0, "dust": 0, "rust": 0} | wear, **({"coat": 1} if kind == "painted" else {"metal": 1}))
        m.add("b", box(.16, .08, .055, round=.0025), "a")
        s = m.build().meshes[0].skin
        F, on = s.evaluate(256).fields, s.measured(256)["coverage"] > 0
        A = np.asarray(F["albedo"])
        rusty = on & (A[..., 0] > 1.6 * A[..., 2]) & (np.asarray(F["roughness"]) > .8)       # the stuff itself is blue
        return float(F["metallic"][on].mean()), F["metallic"][rusty]

    clean, _ = metal()
    _, rust = metal(rust=1)
    assert clean > (.02 if kind == "painted" else .98)
    assert len(rust) > 500 and rust.mean() < .05 and (rust > .5).mean() < .01
    assert metal(dust=1)[0] < .9 * clean and metal(dirt=1)[0] < .97 * clean


def test_rusty_water_runs_down_from_rust_and_from_nowhere_else():
    def red(rust):
        m = Model()
        m.stuff("a", colour="#5fa08f", rough=.36, coat=1, worn=.3, dirt=0, dust=0, rust=rust)
        m.add("wall", [box(.2, .01, .2, round=.002), box(.1, .02, .015, round=.001).move(0, -.013, .12)], "a")
        s = m.build().meshes[0].skin
        F, M = s.evaluate(1024).fields, s.measured(1024)
        x, y, z = np.moveaxis(np.asarray(M["position"])[..., :3], -1, 0)
        face = (M["coverage"] > 0) & (np.asarray(M["normal_ws"])[..., 1] < -.99) & (abs(y + .005) < 1e-4)
        c = np.asarray(F["albedo"])[..., 0] / np.maximum(np.asarray(F["albedo"])[..., 1], 1e-3)
        below, beside = face & (abs(x) < .045) & (z > .085) & (z < .11), face & (abs(x) > .06) & (abs(x) < .085) & (z > .02) & (z < .05)
        return c[below].mean(), c[beside].mean()

    (new, _), (below, beside) = red(0), red(.8)
    assert below > new * 1.08 and below > beside


def test_a_colour_that_rusts_is_paint_on_steel_but_not_when_the_whole_model_ages(tmp_path):
    f = tmp_path / "two.py"
    f.write_text("""from patina.shape import *
def build():
    m = Model()
    m.stuff("own", colour="#3f6b4a", rust=0.5)
    m.stuff("seal", colour="#161616")
    m.wear(0.5, rust=0.5)
    m.add("a", box(.02, .02, .02), "own")
    m.add("b", box(.02, .02, .02).move(.05, 0, 0), "seal")
    return m
""")
    assert {x.name: x.skin.file.stem for x in load(f).build().meshes} == {"own": "painted", "seal": "solid"}


def test_a_draft_and_a_part_of_the_picture_show_the_same_damage(tmp_path, monkeypatch):
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))
    m = Model()
    m.stuff("paint", colour="#2f6b46", worn=.6, rust=.5, pixel=.0001)
    m.add("plate", box(.12, .02, .12, round=.002), "paint")
    s = m.build().meshes[0].skin
    assert s.pixels > s.WINDOW
    whole = s.evaluate(2048).fields["albedo"]
    for draft in (False, True):
        s.seen = (("left", draft), lambda P, N: (P[:, 0] < -.03) & (N[:, 1] < -.9), draft)
        assert s.draft == draft
        part = s.evaluate(2048).fields["albedo"]
        g = s.measured(2048)
        at = (np.asarray(g["coverage"]) > 0) & (g["position"][..., 0] < -.031) & (g["normal_ws"][..., 1] < -.95)
        off = np.abs(part[at] - whole[at]).max(-1)
        assert at.sum() > 10000 and (off.max() < 2e-3 if not draft else off.mean() < .02), (draft, off.max(), off.mean())


def test_a_close_up_is_sharper_and_shows_the_same(tmp_path, monkeypatch):
    """Only what is seen is made: with the very pixels of the whole picture, or with finer ones where even the largest is too coarse. The paint is gone in the same places."""
    monkeypatch.setenv("PATINA_CACHE_DIR", str(tmp_path / "cache"))
    m = Model()
    m.stuff("paint", colour="#2f6b46", worn=.6, rust=.5, pixel=.0002)
    m.add("plate", box(.12, .02, .12, round=.002), "paint")
    s = m.build().meshes[0].skin
    s.seen = ("near", lambda P, N: (np.abs(P[:, 0]) < .012) & (np.abs(P[:, 2] - .06) < .012) & (N[:, 1] < -.9), False)
    per = s.layout.density_at(2048)
    whole, shape = s.evaluate(2048), s.measured(2048)
    assert s.pixels == 2048 and s.closer(per * .1) == []                                    # an overview needs nothing of the kind
    (same, tri), = s.closer(per)
    x, y, side, S = same.cut
    assert S == 2048 and side <= 640 and tri.all()
    here, r = (slice(y, y + side), slice(x, x + side)), same.evaluate()
    see = (np.asarray(shape["coverage"])[here] > 0) & (np.abs(shape["position"][here][..., 0]) < .011) & (np.abs(shape["position"][here][..., 2] - .06) < .011) & (shape["normal_ws"][here][..., 1] < -.95)
    off = np.abs(r.fields["albedo"][see] - whole.fields["albedo"][here][see]).max(-1)
    assert see.sum() > 20000 and off.mean() < 2e-3 and np.quantile(off, .99) < .02, (off.mean(), np.quantile(off, .99))
    (fine, _), = s.closer(4 * per)
    k = fine.layout.density_at(fine.pixels) / per
    assert k > 4 and fine.pixels <= 4096
    f, g = fine.measured(fine.pixels, view=True), np.asarray(shape["film_bare"])
    v, u = np.nonzero((np.asarray(f["coverage"]) > 0) & (np.abs(f["position"][..., 0]) < .011) & (np.abs(f["position"][..., 2] - .06) < .011))
    old = g[((v + .5 + fine.cut[1]) * 2048 / fine.cut[3]).astype(int), ((u + .5 + fine.cut[0]) * 2048 / fine.cut[3]).astype(int)]
    assert (np.abs(np.asarray(f["film_bare"])[v, u] - old) > .5).mean() < .01


def test_a_small_picture_is_made_finer_for_a_close_up_only(monkeypatch):
    from patina.model import view as V

    m = Model()
    m.stuff("paint", colour="#2f6b46", worn=.6, pixel=.0003)
    m.add("plate", box(.06, .02, .06, round=.002), "paint")
    model = m.build()
    s = model.meshes[0].skin
    s.seen = ("near", lambda P, N: (np.abs(P[:, 0]) < .005) & (np.abs(P[:, 2] - .03) < .005) & (N[:, 1] < -.9), False)
    per = s.layout.density_at(s.pixels)
    assert s.pixels <= 1024 and s.closer(per) == []
    (fine, _), = s.closer(4 * per)
    assert fine.layout.density_at(fine.pixels) > 3 * per
    asked = []
    monkeypatch.setattr(V, "closer", lambda mesh, fine: asked.append(fine) or [mesh])
    V.picture(model, V.Shot(), 160, 120, frames=2)
    assert not asked                                                                        # an overview stays as it is
    V.picture(model, V.Shot(zoom=4, at=(0, 0, .03)), 160, 120, frames=2)
    assert asked


def test_no_window_is_made_for_a_narrow_strip():
    for size, n in ((512, 1), (1024, 1), (2048, 2), (4096, 4)):
        end = round(size * reach(size))
        assert reach(size) > .95 and len(windows(size, np.ones((size, size), bool), (end, end))) == n * n
        assert len(windows(size, np.ones((size, size), bool))) == (n * n if size <= 1024 else (n + 1) ** 2)       # and one that is full to its rim gets it
    m = Model()
    m.stuff("paint", colour="#2f6b46", worn=.4, pixel=.0002)
    m.add("plate", box(.12, .02, .12, round=.002), "paint")
    s = m.build().meshes[0].skin
    on = s.measured(s.pixels)["coverage"] > 0
    assert s.pixels > 1024 and np.argwhere(on).max() < s.pixels * reach(s.pixels) + 1


def test_what_says_nothing_ages_like_the_most_worn():
    def looks(big=.02, **screws):
        m = Model()
        m.stuff("paint", colour="#2f6b46", worn=.6, rust=.5)
        m.stuff("lid", colour="#806040", worn=.1)
        if screws:
            m.stuff("dark_steel", colour="#58595d", rough=.4, metal=1, **screws)
        for i, n in enumerate(("paint", "lid", "dark_steel", "glass")):
            m.add(n, box(.02, .02, big if n == "dark_steel" else .02).move(.05 * i, 0, 0), n)
        return {x.name: x.about.wear for x in m.build(skins=False).meshes}
    k = looks()
    assert (k["dark_steel"].worn, k["dark_steel"].rust) == (.6, .5) and k["lid"].worn == .1 and k["glass"] is None
    assert looks(worn=0)["dark_steel"].worn == 0 and looks(big=.2)["dark_steel"] is None                 # there most of it is new


def test_the_glb_knows_how_open_a_worn_shape_is(tmp_path):
    from io import BytesIO

    from PIL import Image

    from patina.model.export import export_model

    m = Model()
    m.stuff("paint", colour="#2f6b46", worn=.4)
    m.add("plate", box(.05, .05, .01), "paint")
    m.add("knob", box(.02, .02, .02).move(0, 0, .01), "paint")
    m.add("light", box(.01, .01, .01).move(0, 0, .03), "glass")
    export_model(m.build(), {}, "thing", tmp_path, size=256, format="glb")
    raw = (tmp_path / "thing.glb").read_bytes()
    n = int.from_bytes(raw[12:16], "little")
    doc, data = json.loads(raw[20:20 + n]), raw[28 + n:]
    mats = {x["name"]: x for x in doc["materials"]}
    assert "occlusionTexture" not in mats["glass"]
    at = mats["paint"]["occlusionTexture"]["index"]
    assert at == mats["paint"]["pbrMetallicRoughness"]["metallicRoughnessTexture"]["index"]
    v = doc["bufferViews"][doc["images"][doc["textures"][at]["source"]]["bufferView"]]
    red = np.asarray(Image.open(BytesIO(data[v.get("byteOffset", 0):][:v["byteLength"]])))[..., 0]
    assert red.min() < 170 and np.median(red) > 240                                    # dark at the knob's foot, open elsewhere


def test_a_bent_normal_is_rounded_up_and_down():
    from patina.export.frames import eight

    n = np.zeros((64, 64, 3))
    n[:, :32, 0] = .3 / 127.5 + .1                                                  # between two steps of 8 bits
    n[..., 2] = np.sqrt(1 - n[..., 0] ** 2)
    a = eight(n)
    want = (n[0, 0, 0] * .5 + .5) * 255
    assert set(np.unique(a[:, :32, 0])) == {int(want), int(want) + 1} and abs(a[:, :32, 0].mean() - want) < .03
    assert (a[:, 32:, :2] == 128).all()


def test_a_finished_picture_outlives_the_run_until_something_changes(tmp_path, monkeypatch):
    """Another look at the same thing, by another run of the program, does not make its texture again."""
    from patina.model import build as B
    from patina.shape.skin import Skin

    f, tile = tmp_path / "a.py", tmp_path / "tile.pat"
    tile.write_text('material(albedo="#336699", roughness=0.5)\n')
    (tmp_path / "over.pat").write_text('base = triplanar("tile.pat", thing.position, thing.normal_ws, scale=0.1)\nmaterial(base=base)\n')
    f.write_text('from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff("a", skin="over.pat", worn=1)\n    m.add("box", box(.2, .1, .1), "a")\n    return m\n')
    made, evaluate = [], Skin.evaluate
    monkeypatch.setattr(Skin, "evaluate", lambda self, *a, **k: made.append(self.name) or evaluate(self, *a, **k))

    def look():
        B._PICTURES.clear()
        return B.pictures(load(f).build().meshes[0], 256)

    first = look()
    again = look()
    assert made == ["a"] and set(first) == set(again) and all(np.array_equal(first[k], again[k]) for k in first)
    tile.write_text('material(albedo="#996633", roughness=0.5)\n')
    third = look()
    assert made == ["a", "a"] and third["albedo"][128, 128, 0] > third["albedo"][128, 128, 2]


def test_a_hole_knows_how_far_its_middle_is_from_the_paint():
    """film_rim goes below 0 on bare metal: the rust in the middle is old, that beside the paint young."""
    from patina.mesh.pieces import Film

    x, y = np.meshgrid(np.linspace(0, .1, 260), np.linspace(0, .1, 260))
    P, n = np.stack([x.ravel(), y.ravel(), 0 * x.ravel()], 1), x.size
    N, far = np.tile([0, 0, 1.0], (n, 1)), np.full(n, .05)
    got = Film(P, N, far, far, rust=.9, chip=.004, seed=1).at(P, N, far, far)
    bare = got["bare"] > 0
    assert 0.01 < bare.mean() < 0.9 and (got["rim"][bare] < 0).all() and (got["rim"][~bare] >= 0).all() and got["rim"].min() < -.001


def test_wood_is_sawn_from_a_log():
    """The grain runs along each board whichever way it lies, no two boards are the same, and wood has its picture also when it is new."""
    m = Model()
    m.stuff("oak", colour="#9a7448", wood=True)
    m.add("boards", [box(.2, .05, .01), box(.2, .05, .01).move(0, .06, 0), box(.05, .01, .2).move(0, .2, 0)], "oak")
    x = m.build().meshes[0]
    assert x.skin is not None and "Solid wood" in x.skin.text
    d = x.skin.measured(256)
    on = d["coverage"] > 0
    P, G, N, end = d["position"][on][:, :3], d["grain"][on][:, :3], d["normal_ws"][on][:, :3], d["grain_end"][on]
    flat, up = P[:, 1] < .1, P[:, 1] > .1
    assert (np.abs(np.abs(N[flat, 0]) - end[flat]) < 1e-3).all() and (np.abs(np.abs(N[up, 2]) - end[up]) < 1e-3).all()
    one, two = flat & (P[:, 1] < .03), flat & (P[:, 1] > .03)
    assert np.ptp(G[one, 2]) == pytest.approx(.2, abs=.004) and np.abs(G[one].mean(0) - G[two].mean(0)).max() > .01
    F = x.skin.evaluate(256).fields["albedo"][x.skin.measured(256)["coverage"] > 0]
    assert F[:, 1].std() > .1 * F[:, 1].mean()
    with pytest.raises(ShapeError, match="wood=True"):
        Model().stuff("a", colour="#ffffff", metal=1, wood=True)


def test_leather_and_rubber():
    """Leather has its grain also when it is new and goes pale on its edges; new rubber is a plain colour, old rubber has cracks."""
    def one(name, **kw):
        m = Model()
        m.stuff("a", colour="#2a1d16", skin=name, **kw)
        m.add("strap", box(.12, .03, .004, .001), "a")
        return m.build().meshes[0].skin

    assert one("rubber") is None and Model().look("rubber").wear.kind == "rubber"
    new, old = one("leather"), one("leather", worn=.8)
    assert new.text.count("\nmaterial(") == 1 and new.evaluate(512).fields["height"][new.measured(512)["coverage"] > 0].std() > .02
    d = old.measured(512)
    on, F = d["coverage"] > 0, old.evaluate(512).fields["albedo"][..., :3].mean(-1)
    assert F[on & (d["edges"] > .6)].mean() > 1.3 * F[on & (d["edges"] < .05)].mean()
    deep = []                                            # the share that lies in cracks; heights run from 0 to 1 here
    for w in (.2, .9):
        r = one("rubber", worn=w)
        H = r.evaluate(1024).fields["height"][r.measured(1024)["coverage"] > 0]
        deep.append((H < np.median(H) - .4).mean())
    assert deep[0] < .02 and .05 < deep[1] < .3
    with pytest.raises(ShapeError, match="skin='leather'"):
        Model().stuff("a", colour="#ffffff", metal=1, skin="leather")


def test_a_named_skin_stays_what_it_is():
    """Rust or a coat on it must not turn it into painted steel; what does not go together is said."""
    from patina.shape.skin import FOLDER, NAMED, RECIPES
    from patina.shape.stuff import READY, skin_text, stuff

    def text(**kw):
        return skin_text(stuff("a", "#6a5a4a", worn=.4, **kw), READY.get, .004, .1)[0]

    for k in NAMED:
        own = (FOLDER / f"{k}.pat").read_text(encoding="utf-8").strip().splitlines()[0]
        for kw in ({}, {"rust": .3}, {"coat": 1}):
            assert own in text(skin=k, **kw), (k, kw)
    assert "Solid wood" in text(wood=True, coat=1)
    with pytest.raises(ShapeError, match="leave under= out"):
        stuff("a", "#6a5a4a", skin="leather", under="steel")
    guide = (FOLDER.parents[1] / "guide_shape.md").read_text(encoding="utf-8")
    assert not [k for k in NAMED if k != "wood" and f'skin="{k}"' not in guide]
    assert {f.stem for f in FOLDER.glob("*.pat")} == set(RECIPES)


def test_a_coat_that_would_never_show_is_named(tmp_path):
    (tmp_path / "a.pat").write_text("coat_weight = thing.ao\nmaterial(albedo=color(0.2, 0.2, 0.2), roughness=0.5, metallic=0, height=0)\n")
    m = Model()
    with pytest.raises(ShapeError, match="give it coat=1"):
        m.stuff("a", colour="#444444", skin=str(tmp_path / "a.pat"), worn=.3)
    m.stuff("b", colour="#444444", skin=str(tmp_path / "a.pat"), worn=.3, coat=1)


def test_many_small_pieces_get_a_picture_that_is_sharp_enough():
    """Screws and letters need room between them: a picture that is only as large as their area asks for would be far too coarse."""
    m = Model()
    m.stuff("ink", colour="#d0d0d0", worn=.4, pixel=.001)
    m.add("words", [box(.004, .001, .006).move(.012 * i, 0, .012 * j) for i in range(24) for j in range(24)], "ink")
    x = m.build().meshes[0].skin
    assert x.pixels <= 1024 and 1 / x.layout.density_at(x.pixels) <= 1.8 * x.pixel
    assert not [w for w in x.thin(x.pixels) if w["code"] in ("W322", "W323")]


def test_a_stuff_is_not_replaced_without_a_word():
    m = Model()
    m.stuff("steel", colour="#777777", metal=1)              # one of the ready ones may be
    for _ in range(2):
        m.stuff("pipe", colour="#803020", worn=.4)           # said again in the same words
    with pytest.raises(ShapeError, match="there already"):
        m.stuff("pipe", colour="#803020", worn=.5)


def test_a_sheet_says_how_to_look_closer(tmp_path, capsys):
    from patina.cli import main

    f = tmp_path / "a.py"
    for worn, side, want in ((.5, (.2, .01, .1), "--view 0,0"), (.5, (.2, .2, .01), "--view 20,60"), (0, (.2, .01, .1), None)):
        f.write_text(f"from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff('a', colour='#803020', coat=1, worn={worn})\n    m.add('a', box(*{side}, .002), 'a')\n    return m\n")
        assert main(["sheet", str(f), "--quick", "--width", "512", "-o", str(tmp_path / "a.png")]) == 0
        last = capsys.readouterr().out.strip().splitlines()[-1]
        assert last.startswith("closer") == bool(want) and (not want or want in last)


def test_plaster_and_asphalt():
    """Plaster falls off its bricks, more the older it is, and what is left keeps its colour. Asphalt is black when new; then pale stones come out of the tar."""
    def one(name, colour, body, **kw):
        m = Model()
        m.stuff("a", colour=colour, skin=name, pixel=.002, **kw)
        m.add("a", body, "a")
        x = m.build().meshes[0].skin
        d = x.measured(1024)
        on = d["coverage"] > 0
        return {k: v[on] for k, v in d.items() if v.shape[:2] == on.shape}, x.evaluate(1024).fields["albedo"][..., :3][on]

    gone = []
    for w in (.2, .6, .9):
        d, F = one("plaster", "#8fb0ab", box(1.6, .2, 1.2, .01), worn=w)
        off = d["film_bare"] > 0
        gone.append(off.mean())
        if w == .6:                                      # bricks are red, what is left of the colour is not
            assert np.median(F[off, 0] / F[off, 2]) > 1.5 > 1.1 > np.median(F[~off, 0] / F[~off, 2])
    print(gone)
    assert gone[0] < .05 and .1 < gone[1] < .5 and gone[2] > gone[1]
    new, old = (one("asphalt", "#2b2b2c", box(1, 1, .06, .005), worn=w)[1].mean(-1) for w in (.05, .8))
    assert old.mean() > 1.5 * new.mean() and np.percentile(old, 95) > 2 * np.median(new)


def test_a_flat_face_out_of_several_pieces_is_one_piece_of_the_picture():
    """Strips that lie side by side with corners of their own, as cutting and joining leaves them: 920 pieces for the foot of a walker, with a dark dashed line along every border."""
    from patina.shape.net import Net, Part

    def strip(x):
        P = np.array([(x, 0, 0), (x + .1, 0, 0), (x + .1, 1, 0), (x, 1, 0)], float)
        return Net(P, np.tile([0., 0, 1], (4, 1)), np.array([(0, 1, 2), (0, 2, 3)]), P[:, :2], "a")
    m = Model()
    m.stuff("a", colour="#777777", worn=.3, pixel=.004)
    tiny = Net(np.array([(0, 0, 0), (2e-6, 0, 0), (0, 1, 0)], float), np.tile([0., 0, 1], (3, 1)), np.array([(0, 1, 2)]), np.zeros((3, 2)), "a")       # cutting leaves such ones too
    m.add("plate", Part([*(strip(.1 * i) for i in range(8)), tiny]))
    s = m.build().meshes[0].skin
    lay = s.layout.mesh
    assert len(np.unique(lay.tri_island[:16])) == 1
    assert np.allclose(lay.position[lay.triangles], s.P[s.T], atol=1e-6) and np.array_equal(s.layout.corner[lay.triangles], s.T)      # the model itself stays as it was


def test_a_plate_of_a_large_machine_is_no_corner():
    """What sticks out is measured round a hand's breadth, however large the whole is: at 6 % of 14 m the middle of every plate counted, and paint came off there."""
    m = Model()
    m.stuff("a", colour="#777777", worn=.4, pixel=.01)
    m.add("plate", box(1.2, .06, 1.2, .005), "a")
    m.add("mast", box(.1, .1, 12, round=0).move(5, 0, 6), "a")
    d = m.build().meshes[0].skin.measured(1024)
    p = d["position"][..., :3]
    middle = (d["coverage"] > 0) & (np.abs(p[..., 0]) < .3) & (np.abs(p[..., 2] - p[(d["coverage"] > 0) & (np.abs(p[..., 0]) < .61)][:, 2].mean()) < .2)
    assert middle.sum() > 100 and d["corners"][middle].max() < .02 and d["corners"].max() > .3


@pytest.mark.parametrize("kw", [dict(metal=1), dict(under="steel"), dict(), dict(wood=True)])
def test_a_thing_as_large_as_a_house_can_be_worn(kw):
    """Its scratches are not longer than those of a car: else there are more in a cell than scratches3d takes."""
    m = Model()
    m.stuff("a", colour="#777777", worn=1, pixel=.02, **kw)
    m.add("wall", box(12, .1, 9, .01), "a")
    assert np.isfinite(m.build().meshes[0].skin.evaluate(512).fields["albedo"]).all()


def test_armour_is_paint_on_primer_on_steel():
    """The paint of a thick plate keeps its colour, new and used; knocked off its edges there is metal; it brings its own surface along, and rust= does not turn it into another recipe."""
    def one(**kw):
        m = Model()
        m.stuff("a", colour="#45544a", skin="armour", pixel=.002, tune={"mud": 0}, **kw)
        m.add("plate", box(1.0, .05, .8, .008), "a")
        x = m.build().meshes[0].skin
        d, o = x.measured(1024), x.evaluate(1024).fields
        on = d["coverage"] > 0
        return {k: v[on] for k, v in d.items() if v.shape[:2] == on.shape}, o["albedo"][..., :3][on], o["metallic"][on].reshape(on.sum(), -1)[:, 0], x.text

    bare = []
    for w in (0, .4, .9):
        d, F, metal, text = one(worn=w, rust=.1)
        assert "mill " in text                           # its own recipe, not `painted`
        want = np.array([.060, .089, .069])
        assert np.abs(np.median(F, 0) / want - 1).max() < .45
        bare.append((metal > .5).mean())
        if w == .4:
            assert metal[d["edges"] > .5].mean() > 4 * metal[d["edges"] < .05].mean()
    assert bare[0] == 0 and bare[1] < .08 and bare[2] > bare[1]
    m = Model()
    m.stuff("a", colour="#45544a", skin="armour")
    k = m.look("a")
    assert k.coat > 0 and k.surface.base_diffuse_roughness > .3 and k.surface.coat_darkening == 0


def test_casting():
    """A steel casting has grain and faults of its own when it is new, steel comes out on it the more it is worn, and it may be metal and rust without turning into painted metal."""
    def one(**kw):
        m = Model()
        kw = {"rough": .6, "worn": 0, "dirt": 0, "dust": 0} | kw
        m.stuff("a", colour="#3b3e40", skin="casting", pixel=.0008, **kw)
        m.add("a", box(.3, .3, .3, .01), "a")
        s = m.build().meshes[0].skin
        on = s.measured(1024)["coverage"] > 0
        e = s.evaluate(1024)
        lo, hi = e.material["height_range"]                                      # the field goes from 0 to 1
        h = e.fields["height"] * (hi - lo)
        bend = np.abs(h[:, 16:] - 2 * h[:, 8:-8] + h[:, :-16])[on[:, 16:] & on[:, 8:-8] & on[:, :-16]]
        return {k: v[on] for k, v in e.fields.items() if np.shape(v)[:2] == on.shape} | {"grain": np.median(bend)}

    new, smooth, old = one(), one(tune={"sand": .3, "faults": 0, "ground": 0, "parting": 0}), one(worn=.7, rust=.3, dirt=.4)
    rubbed = one(worn=.7)                                                        # rust would hide the steel again
    print({k: float(f["metallic"].mean()) for k, f in (("new", new), ("rubbed", rubbed), ("old", old))})
    assert new["grain"] > 1.5 * smooth["grain"]                                  # metres that a point stands off the middle of those 6 mm beside it: grain, not slopes
    assert new["metallic"].mean() < .01 < .03 < rubbed["metallic"].mean() < .5            # the coat covers it, then steel shows here and there
    red = lambda f: (f["albedo"][..., 0] > 1.5 * f["albedo"][..., 2]).mean()  # noqa: E731
    assert red(new) < .01 < red(old)
    m = Model()
    m.stuff("b", colour="#8a8b8d", metal=1, skin="casting", rust=.2)             # not refused


def test_machined_steel_stays_metal_and_shines_across_the_marks():
    """Bare or under a dark film it is metal nearly everywhere; the film is darker and duller and rubbed through at the edges first; highlights have a direction."""
    def one(film, worn, colour=None, rough=.4, **tune):
        m = Model()
        m.stuff("a", colour=colour or ("#33353a" if film else "#8a8a88"), rough=rough, metal=1, skin="machined", pixel=.0004, worn=worn, dirt=.2, tune={"film": film, **tune})
        m.add("block", box(.12, .08, .05, .001), "a")
        x = m.build().meshes[0].skin
        d, o = x.measured(512), x.evaluate(512).fields
        n = len(o["metallic"])
        d = {k: np.asarray(v)[::len(v) // n, ::len(v) // n] for k, v in d.items() if k in ("coverage", "edges")}
        on = d["coverage"] > 0
        assert {"specular_roughness_anisotropy", "geometry_tangent"} <= set(o)
        return d["edges"][on], *(np.asarray(o[k], float).reshape(n, n, -1)[on][:, :3].mean(1) for k in ("albedo", "roughness", "metallic", "specular_roughness_anisotropy"))

    _, bright, rough, metal, drawn = one(0, .3)
    assert np.median(metal) > .8 and np.median(drawn) > .4 and .2 < np.median(bright) < .32
    edges, dark, dull, metal, _ = one(1, .4)
    assert np.median(dark) < .6 * np.median(bright) and np.median(dull) > np.median(rough) and np.median(metal) > .6
    rubbed = dark > 2 * np.median(dark)
    assert .005 < rubbed.mean() < .4 and rubbed[edges > .5].mean() > 3 * rubbed[edges < .05].mean()
    assert .02 < rubbed[edges > .5].mean() < .9             # in places, not a line all round
    chrome = one(0, .2, tarnish=0, tool=.12, drag=.35, colour="#d6d7d8", rough=.12)
    assert np.median(chrome[1]) > .6 and np.median(chrome[2]) < .2 and np.median(chrome[3]) > .95        # bright, a mirror, all metal


def test_the_numbers_of_a_recipe_can_be_tuned(capsys):
    from patina.shape.skin import settings
    from patina.cli import main

    def text(**kw):
        m = Model()
        m.stuff("a", colour="#803020", coat=1, **kw)
        m.add("a", box(.05, .04, .03), "a")
        return m.build().meshes[0].skin.text

    got = settings(text(worn=.5, tune={"flake": 2, "chip": .01}))
    assert (got["flake"][0], got["chip"][0], got["curl"][0]) == (2, .01, 1)
    with pytest.raises(ShapeError, match="flake"):
        text(worn=.5, tune={"flakes": 2})
    assert main(["shape", "painted"]) == 0
    said = capsys.readouterr().out
    assert all(k in said for k in ("chip", "flake", "curl", "craze", "scratch"))


def test_many_stuffs_are_measured_together():
    """In one go, with the same result as one after the other."""
    from patina.shape.skin import measure_all

    def skins():
        m = Model()
        for i, c in enumerate(("#803020", "#205080", "#406030")):
            m.stuff(c[1:], colour=c, worn=.4)
            m.add(c[1:], [box(.05, .04, .03).move(.05 * i, 0, 0), ball(.01).move(.05 * i, 0, .035)], c[1:])
        return [x.skin for x in m.build().meshes]

    names = ("edges", "hollows", "corners", "ao", "sky", "drips")
    alone = [{k: s.measured(256)[k].copy() for k in names} for s in skins()]
    for s in skins():
        s._file("maps256").unlink()
    new = skins()
    measure_all([(s, 256) for s in new])
    assert all(s._file("maps256").exists() for s in new)
    for s, a in zip(new, alone):
        assert all(np.abs(s.measured(256)[k] - a[k]).max() < 1e-4 for k in names)


def test_paint_on_wood_comes_off_in_strips_along_the_grain():
    """under= a wooden stuff: its own recipe, with the colours of both, and holes that are longer along the boards than across them."""
    m = Model()
    m.stuff("pine", colour="#b08a5a", wood=True)
    m.stuff("blue", colour="#2c6a92", under="pine", worn=.6)
    m.add("boards", [box(.08, .02, .3).move(.081 * i, 0, 0) for i in range(3)], "blue")
    x = m.build().meshes[0]
    assert "The paint on it".lower() in x.skin.text.lower() and x.skin.text.count("\nmaterial(") == 1
    d = x.skin.measured(1024)
    on = (d["coverage"] > 0) & (d["normal_ws"][..., 1] < -.9)
    P, bare = d["position"][on][:, :3], d["film_bare"][on] > 0
    assert .03 < bare.mean() < .7
    grid = np.full((300, 243), np.nan)
    grid[np.clip((P[:, 2] * 1000).astype(int), 0, 299), np.clip(((P[:, 0] + .04) * 1000).astype(int), 0, 242)] = bare
    across, along = (np.nanmean(np.abs(np.diff(grid, axis=a))) for a in (1, 0))
    assert across > 1.6 * along
    F = x.skin.evaluate(512).fields["albedo"]
    assert np.isfinite(F).all()


def test_ready_recipes_can_be_written_out(tmp_path):
    from patina.cli import main

    from patina.shape.skin import RECIPES

    for k in RECIPES:
        assert main(["shape", k, "--new", str(tmp_path / f"{k}.pat")]) == 0
        assert not [e for e in compile_skin((tmp_path / f"{k}.pat").read_text(), "x.pat", ["a"])["nodes"] if e is None]


def test_a_wall_gets_a_picture_for_each_of_its_large_sides():
    from patina.shape.skin import pictures, SMALLEST

    m = Model()
    m.stuff("a", colour="#8fb0ab", worn=.5, pixel=.0006)
    m.add("wall", box(2.4, .2, 1.8, .01), "a")
    x = m.build().meshes
    front = [(s.N[s.T].mean(1)[:, 1] < -.9).any() for s in x]
    assert len(x) == 2 and sum(front) == 1                                                  # one of them has all of the front
    assert 1 / x[front.index(True)].skin.layout.density_at(4096) < 1.4 * .0006
    assert all(s.skin.every is not None for s in x)                                         # what breaks off is decided for both together
    small = m.build().meshes[0].skin
    lots, divided = pictures(small.P, small.T, .01)
    assert len(lots) == 1 and not divided and len(lots[0]) == len(small.T)
    s = x[front.index(True)].skin
    s.seen = ("behind", lambda P, N: N[:, 1] > .9, False)                                   # what does not show costs nothing
    assert s.size_for(1e4) == SMALLEST
    s.seen = ("before", lambda P, N: N[:, 1] < -.9, False)
    assert s.size_for(1e4) == s.pixels


def test_a_recipe_knows_how_large_its_pixels_are(tmp_path):
    (tmp_path / "p.pat").write_text('material(base=surface(albedo="#808080", roughness=0.5, height=thing.pixel))\n')
    (tmp_path / "a.py").write_text('from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff("a", skin="p.pat")\n    m.add("b", box(.2, .2, .2), "a")\n    return m\n')
    s = load(tmp_path / "a.py").build().meshes[0].skin
    for size in (256, 512):
        assert np.isclose(s.evaluate(size).material["height_range"][1], 1 / s.layout.density_at(size), rtol=1e-3)


def test_a_deep_hole_has_sides_and_a_whole_shadow(tmp_path):
    """The relief is seen from the side: what lies deep shifts behind what stands before it, and its shadow is as long as it is deep."""
    from patina.model.view import picture, Shot

    def seen(deep):
        (tmp_path / f"p{deep}.pat").write_text(f'''P = split_vec3(thing.position)
hole = (0.05 - max(abs(P.x), abs(P.z - 0.1))).smoothstep(-0.0005, 0.0005)
material(base=surface(albedo=mix("#c0c0c0", "#c01010", hole), roughness=1, height=0 - 0.001 * {deep} * hole))
''')
        f = tmp_path / f"a{deep}.py"
        f.write_text(f'from patina.shape import *\ndef build():\n    m = Model()\n    m.stuff("a", skin="p{deep}.pat", pixel=.0005)\n    m.add("b", box(.2, .02, .2), "a")\n    return m\n')
        i = picture(load(f).build(), Shot(yaw=30, pitch=0, ground=False), 400, 400).astype(float)
        return i[..., 0] > 2 * i[..., 1], i[..., 0]

    flat, _ = seen(0)
    red, light = seen(15)
    x0, x1 = np.flatnonzero(flat.sum(0) > 20)[[0, -1]]
    row, bright = red[190:210].mean(0) > .5, light[190:210].mean(0)
    at = lambda mm: bright[int(x0 + (x1 - x0) * mm / 100)]                                  # noqa: E731
    assert .8 < row[x0:x1].sum() / (x1 - x0) < .97                                          # its right side hides a strip of the floor
    assert at(20) < .75 * at(60)                                                            # the sun stands on the left: 19 mm of shadow, and the floor lies 9 mm further left than its rim


@pytest.mark.parametrize("kind, more", [("painted", {"coat": 1}), ("bare", {"metal": 1}), ("solid", {})])
def test_uneven_0_gives_a_new_surface_exactly_what_was_asked_for(kind, more):
    from patina.core.evaluator import get_evaluator

    ev, _ = get_evaluator(spec="cpu")
    m = Model()
    m.stuff("new", colour=(.2, .3, .4), rough=.4, worn=0, dirt=0, dust=0, rust=0, tune={"uneven": 0}, **more)
    m.add("block", box(.16, .08, .055, round=.0025), "new")
    skin = m.build().meshes[0].skin
    on, f = skin.measured(128, ev.device)["coverage"] > 0, skin.evaluate(128, ev.device).fields
    assert np.allclose(f["roughness"][on], .4, atol=1e-3) and np.allclose(f["albedo"][on][:, :3], (.2, .3, .4), atol=1e-3)


def test_water_from_snow_leaves_a_wall_its_paint():
    """Water takes the paint off where it stands and runs, not from a whole wall; without it nothing changes there."""
    def paint(melt):
        m = Model()
        m.stuff("a", "#c6c7c2", 0.6, skin="armour", worn=0.3, dirt=0, dust=0, rust=0.8, tune={"mud": 0, "melt": melt}, seed=10)
        m.add("a", box(2, 0.3, 2, 0.01), "a")
        got = m.build().meshes[0].skin.evaluate(512).fields
        seen = got["albedo"][..., 3] > 0.5 if got["albedo"].shape[-1] == 4 else slice(None)
        return float((got["albedo"][..., :3][seen].mean(-1) > 0.35).mean())
    dry, wet = paint(0), paint(1)
    print(dry, wet)
    assert dry > 0.7 and 0.45 * dry < wet < 0.98 * dry


def test_a_thing_in_a_large_scene_wears_as_if_it_stood_alone():
    """A box on a field of 300 m got the stains of something 300 m large, and its edges were not found at all."""
    from patina.shape import Model, box

    def made(scene):
        m = Model()
        m.stuff("paint", "#4d6a50", 0.5, worn=0.5, dirt=0.4, pixel=0.01)
        m.stuff("earth", "#6a5b45", 0.9)
        m.add("box", box(1, 0.7, 0.5, 0.01).move(0, 0, 0.5).of("paint"))
        if scene:
            m.thing("field")
            m.add("field", box(300, 300, 1).move(0, 0, -1).of("earth"))
            m.add("post", box(0.1, 0.1, 2).move(20, 0, 1).of("paint"))
        return m.build()

    alone, scene = made(False).meshes[0], made(True)
    there = scene.meshes[0]
    assert [q.look for q in scene.meshes] == ["paint", "earth", "paint_field"]
    assert there.skin.text == alone.skin.text and there.skin.shape_key == alone.skin.shape_key


def test_a_blast_bares_the_steel_and_its_soot_fades():
    """burn in the armour: steel in the middle, black beside it, and the paint as it was further out."""
    from patina.shape import Model, box
    def look(**tune):
        m = Model()
        m.stuff("hull", colour="#b59a6e", rough=0.7, skin="armour", worn=0.0, dirt=0.0, dust=0.0, rust=0.0, pixel=0.01, tune={"mud": 0, **tune})
        m.add("plate", box(3, 0.05, 3), "hull")
        x = m.build().meshes[0].skin
        d, o = x.measured(512), x.evaluate(512).fields
        on = d["coverage"] > 0
        return np.linalg.norm(d["position"][on], axis=1), o["albedo"][..., :3][on].mean(1), o["metallic"][on].reshape(on.sum(), -1)[:, 0]
    (r, new, _), (_, lit, metal) = look(), look(burn=0.25)
    middle, beside, out = r < 0.15, (r > 0.40) & (r < 0.5), r > 1.45
    assert metal[middle].mean() > 0.4 > 0.1 > metal[beside].mean() and metal[out].mean() < 0.001
    dark = [float((lit / new)[(r > a) & (r < a + 0.1)].mean()) for a in np.arange(0.4, 1.4, 0.1)]
    assert dark[0] < 0.55 and dark[-1] > 0.9 and max(a - b for a, b in zip(dark, dark[1:])) < 0.06 and max(b - a for a, b in zip(dark, dark[1:])) < 0.3, dark      # no border anywhere


def test_a_laid_out_skin_can_be_kept_in_a_file():
    """A large scene is built once and then drawn in many runs."""
    import pickle
    m = Model()
    m.stuff("hull", colour="#b59a6e", worn=0.3, pixel=0.01)
    m.add("plate", box(1, 0.05, 1), "hull")
    x = m.build().meshes[0].skin
    size = x.pixels
    y = pickle.loads(pickle.dumps(x))
    assert y.pixels == size and y.size_for(100) == x.size_for(100)


def test_things_of_a_scene_do_not_cut_each_other():
    """A post stands in the ground of its own object and ends there; a machine that only passes keeps its feet."""
    def triangles(apart):
        m = Model()
        m.add("ground", box(4, 4, 0.5), "steel")
        m.thing("machine" if apart else "")
        m.add("foot", box(0.3, 0.3, 1).move(z=0.4), "paint")
        m.tidy()
        return float(next(x.part for x in m.parts if x.name == "foot").nets[0].P[:, 2].min())
    assert abs(triangles(False) - 0.5) < 0.01 and abs(triangles(True) - 0.4) < 0.01


@pytest.mark.parametrize("more", [{"coat": 1}, {"metal": 1}, {}, {"wood": True}, *({"skin": k} for k in ("armour", "casting", "machined", "leather", "rubber", "plaster", "asphalt"))], ids=lambda m: "-".join(map(str, *m.items())) if m else "solid")
def test_a_wreck_can_be_made_of_anything(more):
    """All of worn, dirt, dust and rust at 1: machined steel asked for more scratches than can be drawn."""
    m = Model()
    m.stuff("a", "#8a8a88", 0.5, **more, worn=1.0, dirt=1.0, dust=1.0, rust=1.0, pixel=0.004)
    m.add("a", box(0.5, 0.2, 0.3, 0.004), "a")
    got = m.build().meshes[0].skin.evaluate(256).fields
    assert np.isfinite(got["albedo"]).all() and np.isfinite(got["height"]).all()
