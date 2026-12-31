"""Finished models (patina.model): the language, the triangles of every builder, the pictures, the files."""

from __future__ import annotations

import json

import numpy as np
import pytest

from patina.export.glb import accessor_array, read_glb
from patina.lang.asset import compile_asset
from patina.model import build as B
from patina.model import check as C
from patina.model.looks import LOOKS
from patina.model.place import places
from patina.model.registry import builders


def codes(text: str) -> list[str]:
    return [d.code for d in compile_asset(text, "x.asset").diagnostics if d.is_error]


def small(op: str, **more) -> dict:
    """The arguments of a builder as a recipe gives them, at a low cost."""
    s = {k: x.default for k, x in builders()[op].settings.items()}
    return {**s, "detail": 0.5, **more}


def model(op: str, **more) -> B.Model:
    return B.build({"parts": [{"op": op, "args": small(op, **more)}]}, use_cache=False)


# ------------------------------------------------------------------ the language


def test_recipe_gives_a_record():
    r = compile_asset("seed = 4\nf = chain_link(width=2, tear=0.3, seed=3).rotate(0, 0, 90).array(3, step=(0, 2, 0))\nmodel([f])\n", "x.asset")
    assert r.ok and r.mesh is None
    (p,) = r.model["parts"]
    assert (p["name"], p["op"], p["args"]["tear"], p["args"]["seed"], len(p["places"])) == ("f", "chain_link", 0.3, 7, 3)
    assert np.allclose(np.array(p["places"][1]) @ [1, 0, 0, 1], [0, 3, 0, 1])                    # turned first, then moved
    json.dumps(r.ir)


@pytest.mark.parametrize("text, code", [
    ("mesh([chain_link()])", "E417"), ("b = box()\nmodel([b])", "E417"), ("x = boolean(box(), chain_link())\nmesh([x])", "E417"), ("model([chain_link()])\nmaterial(base=surface())", "E417"),
    ("model([chain_link(widht=2)])", "E202"), ("model([chain_link(width=400)])", "E205"), ('model([chain_link(age="ancient")])', "E205"), ("model([])", "E409"),
    ("model([chain_link()])\nmodel([chain_link()])", "E409"), ("a = chain_link()\nmodel([a])\nmesh([box()])", "E409"), ('model([chain_link()], looks=[("fence_wir", "a.pat")])', "E205"),
    ("a = 1", "E409")])
def test_mistakes_are_named(text, code):
    assert code in codes(text)


def test_copies_stand_where_a_mesh_would_put_them():
    m = [np.array(x) for x in places({"at": [1, 0, 0]}, [{"op": "mirror", "axes": "x"}, {"op": "radial", "count": 2, "axis": "z", "center": [0, 0, 0], "step": 90.0}])]
    assert np.allclose(sorted((x @ [0, 0, 0, 1])[:3].round(6).tolist() for x in m), sorted([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]]))
    flat = B.build({"parts": [{"op": "chain_link", "args": small("chain_link", width=0.6, height=0.6), "places": [x.tolist() for x in m[:2]]}]}, use_cache=False)
    assert all(C.turned(x) < 0.02 for x in flat.meshes)                                          # a mirrored copy still shows its outside


# ------------------------------------------------------------------ the builders


def test_every_setting_and_look_is_described():
    for b in builders().values():
        assert b.doc and b.example and compile_asset(f"model([{b.example}])", "x.asset").ok, b.name
        assert all(s.doc for s in b.settings.values()), b.name
        for s in b.settings.values():
            assert s.default in s.choices if s.kind == "choice" else s.kind == "bool" or s.lo <= s.default <= s.hi, (b.name, s)
    assert all(x.file.is_file() and x.doc and x.layout for x in LOOKS.values())
    assert {f.stem for f in next(iter(LOOKS.values())).file.parent.glob("*.pat")} == set(LOOKS)              # no file that nothing uses


def sound(m: B.Model, stretch: float = 1.6) -> None:
    for x in m.meshes:
        for a in (x.P, x.N, x.UV, x.C, x.W):
            assert np.isfinite(a).all()
        assert x.T.max() < len(x.P) and len(x.C) == len(x.W) == len(x.P)
        assert np.allclose(np.linalg.norm(x.N, axis=1), 1, atol=1e-3)
        assert C.turned(x) < 0.02, (x.name, C.turned(x))
        assert C.stretched(x) < stretch, (x.name, C.stretched(x))
        assert x.C.min() >= 0.6 and x.C.max() <= 1 and x.W.min() >= 0 and x.W.max() <= 1                    # a tint is a stain, not a shade


CASES = [("chain_link", {"width": 1.2, "height": 1.0}), ("chain_link", {"width": 1.4, "height": 1.0, "tear": 0.4, "broken": 3, "barbed": 2, "age": "new"}),
         ("chain_link", {"width": 1.4, "height": 1.0, "opening": 8, "bent": 0.2, "pushed": 15, "posts": "left"}), ("chain_link", {"width": 1.0, "height": 1.0, "posts": "none", "rail": False}),
         ("field_fence", {"width": 1.5, "height": 1.0, "broken": 9, "barbed": 1}), ("field_fence", {"width": 1.2, "height": 0.8, "rows": 5, "pushed": 15, "posts": "none", "age": "new"}),
         ("barbed_fence", {"width": 1.5, "broken": 1}), ("barbed_fence", {"width": 1.2, "height": 0.6, "strands": 1, "posts": "right"}),
         ("chicken_wire", {"width": 0.7, "height": 0.6, "torn": 0.8}), ("chicken_wire", {"width": 0.6, "height": 0.5, "opening": 3, "pushed": 6, "posts": "none", "detail": 0.5}),
         ("bar_grating", {"width": 0.5, "length": 0.6, "bent": 1}), ("bar_grating", {"width": 0.4, "length": 0.4, "trodden": 0, "bar": 15, "gap": 15, "rods": 40}),
         ("riveted_grating", {"width": 0.8, "length": 0.9}), ("riveted_grating", {"width": 0.4, "length": 0.4, "cell": 20, "trodden": 3}),
         ("expanded_metal", {"width": 1.0, "height": 1.0, "dent": 5, "torn": 0.8}), ("expanded_metal", {"width": 1.8, "height": 0.7, "field": 0.8, "tube": 4, "opening": 4}),
         ("expanded_metal", {"width": 0.5, "height": 0.5, "frame": False})]


@pytest.mark.parametrize("op, more", CASES)
def test_builder_makes_sound_triangles(op, more):
    m = model(op, **more)
    sound(m)
    lost = C.floating(m)
    assert not lost, lost


def test_every_builder_is_tried():
    from patina.model.registry import builders
    assert set(builders()) == {op for op, _ in CASES}


@pytest.mark.parametrize("op", sorted({op for op, _ in CASES}))
def test_builder_works_at_the_ends_of_its_settings(op):
    """Small and coarse, one setting after the other at its lowest and highest value: nothing breaks, nothing is empty."""
    from patina.model.registry import builders
    b = builders()[op]
    base = {k: v for k, v in {"width": 0.8, "height": 0.7, "length": 0.6, "detail": 0.3}.items() if k in b.settings}
    for k, x in b.settings.items():
        for v in x.choices or ((False, True) if x.kind == "bool" else (x.lo, x.hi)):
            if (k in base and v == x.hi) or k == "seed" or (k == "opening" and v == x.lo):
                continue                                     # large ones are a matter of time only
            for p in b.fn(**{**{n: s.default for n, s in b.settings.items()}, **base, k: int(v) if x.kind == "int" else v}):
                assert len(p.T) and np.isfinite(p.P).all() and np.isfinite(p.UV).all() and p.T.max() < len(p.P), (k, v)


def test_docs_are_up_to_date():
    from patina.model import docs
    assert docs.main(["--check"]) == 0


def test_same_seed_same_model_and_another_seed_another():
    a, b, c = (model("chain_link", width=0.8, height=0.8, seed=s) for s in (1, 1, 2))
    assert all(np.array_equal(x.P, y.P) for x, y in zip(a.meshes, b.meshes))
    assert any(x.P.shape != y.P.shape or not np.array_equal(x.P, y.P) for x, y in zip(a.meshes, c.meshes))


def test_detail_costs_triangles():
    assert model("chain_link", width=0.8, height=0.8, detail=1.0).triangles > 1.5 * model("chain_link", width=0.8, height=0.8, detail=0.5).triangles


def test_parts_are_kept_on_disk(monkeypatch, tmp_path):
    monkeypatch.setattr(B, "_folder", lambda: tmp_path)
    rec = {"parts": [{"op": "chain_link", "args": small("chain_link", width=0.6, height=0.6)}]}
    a, b = B.build(rec), B.build(rec)
    assert not a.cached and b.cached and a.triangles == b.triangles
    assert all(np.array_equal(x.P, y.P) and np.array_equal(x.C, y.C) and x.tell == y.tell for x, y in zip(a.meshes, b.meshes))


def test_a_damaged_file_in_the_cache_does_no_harm(monkeypatch, tmp_path):
    monkeypatch.setattr(B, "_folder", lambda: tmp_path)
    rec = {"parts": [{"op": "chain_link", "args": small("chain_link", width=0.6, height=0.6)}]}
    n = B.build(rec).triangles
    for f in tmp_path.rglob("*.npz"):
        f.write_bytes(f.read_bytes()[:300])
    assert B.build(rec).triangles == n


# ------------------------------------------------------------------ pictures and files


@pytest.fixture(scope="module")
def tiny() -> B.Model:
    return model("chain_link", width=0.6, height=0.6, opening=8)


@pytest.mark.gpu
def test_picture_shows_the_model(tiny):
    from patina.model.view import Shot, picture

    a = picture(tiny, Shot(20, 8), 160, 120, frames=3, size=64)
    b = picture(tiny, Shot(20, 8, clay=True), 160, 120, frames=3, size=64)
    assert a.shape == (120, 160, 3) and a.std() > 8 and abs(a.astype(int) - b).mean() > 0.5
    assert np.abs(a[2, 2].astype(int) - a[2, -3]).max() < 6                                      # nothing but backdrop in the corners


@pytest.mark.gpu
def test_grey_pictures_show_what_lies_behind_a_pane():
    from patina.model.view import Shot, picture
    from patina.shape import Model, ball, box

    def middle(*more):
        m = Model()
        m.add("pane", box(.1, .002, .1).move(y=-.05), "glass")
        m.add("wall", box(.1, .002, .1).move(y=.05), "steel")
        for p in more:
            m.add("ball", p, "steel")
        return picture(m.build(0, False), Shot(0, 0, clay=True, ground=False), 160, 120, frames=16)[50:70, 70:90].astype(int)

    assert np.abs(middle() - middle(ball(.012).move(z=.05))).max() > 12
    assert np.ptp(middle(), axis=2).max() < 8                                                    # the far side of the pane is not a face seen from behind


@pytest.mark.gpu
def test_relief_of_a_worn_skin_throws_shadows(monkeypatch):
    """A wall of 4 cm with an upright rib in its texture, 2 mm wide and 1 mm high; the sun stands 60 degrees to the left."""
    from patina.model import view as V
    from patina.model.looks import Look

    n, half = 512, 0.02
    P = np.array([[-half, 0, 0], [half, 0, 0], [half, 0, 2 * half], [-half, 0, 2 * half]], np.float32)
    wall = B.Mesh("wall", {}, P, np.tile(np.float32([0, -1, 0]), (4, 1)), np.float32([[0, 1], [1, 1], [1, 0], [0, 0]]), np.uint32([[0, 1, 2], [0, 2, 3]]),
                  np.ones((4, 3), np.float32), np.zeros(4, np.float32), B.Path("wall.pat"), kind=Look("wall", "", (1, 1), "", plain=((0.5,) * 3, 0.8, 0.0)))
    rib = np.zeros((n, n), np.float16)
    rib[:, n // 2 - 13:n // 2 + 13] = 1.0
    flat = {"albedo": np.full((n, n, 3), 0.5, np.float16), "normal": np.tile(np.float16([0, 0, 1]), (n, n, 1)),
            "roughness": np.full((n, n), 0.8, np.float16), "metallic": np.zeros((n, n), np.float16)}

    def shot(relief, zoom=1.0):
        monkeypatch.setattr(V, "pictures", lambda *a: flat | relief)
        monkeypatch.setattr(V, "picture_key", lambda *a: ("a wall for a test", len(relief), float(sum(np.abs(np.float64(x)).sum() for x in relief.values()))))
        return V.picture(B.Model([wall]), V.Shot(0, 0, zoom, ground=False, sun=(-60, 0)), 320, 240, frames=8, size=n)[..., 1].astype(float)

    plain, ribbed = shot({}), shot({"relief": rib})
    seen = np.flatnonzero(np.abs(shot({"relief": rib * 0 - 1000})[120] - plain[120]) > 0)
    assert seen.size == 0                                                                        # a place beside the shape throws none
    dark = np.flatnonzero((plain - ribbed)[110:130].mean(0) > 0.2 * plain[120, 160])
    far = V.distance(*(f(P, 0) for f in (np.min, np.max)), V.Shot(0, 0), 320, 240)
    mm = 1000 * 2 * V.TAN * far / 240                                                            # millimetres in a pixel
    assert dark.size, (plain[120, 160], (plain - ribbed)[120, 150:190].round())
    assert 160 + 0.7 / mm < dark.min() < 160 + 1.4 / mm                            # it begins where the rib ends, on the far side from the sun
    assert abs(np.ptp(dark) * mm - np.tan(np.radians(60))) < 0.5                                 # and is as long as the sun says: 1.7 mm
    assert np.abs(shot({"relief": rib}, 0.02) - shot({}, 0.02)).max() <= 2                       # from far away nothing of it is left


@pytest.mark.gpu
def test_a_dark_thing_in_the_shade_keeps_its_colour():
    """A dull dark green (0.060, 0.089, 0.069) that the sun does not reach was #0d1c15 in the picture: nearly black, and three times as green."""
    from patina.model import view as V
    from patina.shape import Model, box

    m = Model()
    m.stuff("a", colour="#45544a", rough=.8)
    m.add("wall", box(1, .1, 1, round=0), "a")
    s = V.picture(m.build(), V.Shot(0, 0, 3, ground=False, sun=(180, 30)), 160, 120, frames=16, size=256)[60, 80, :3] / 255
    c = np.where(s < .04045, s / 12.92, ((s + .055) / 1.055) ** 2.4)
    assert c.min() > .008 and c.max() / c.min() < 2.6, c


@pytest.mark.gpu
@pytest.mark.parametrize("studio", [False, True])
def test_a_close_look_has_no_borders_on_the_floor(studio):
    """From near most frames see shadows in a square round the place looked at, each turned another way. Where such a square ended there was a hard line on the floor: 24 of 765 steps at once, now 3."""
    from patina.model import view as V
    from patina.shape import Model, box

    m = Model()
    m.stuff("a", colour="#777777", rough=.8)
    m.add("floor", box(2, 2, .02, round=0), "a")
    im = V.picture(m.build(), V.Shot(0, 25, 8, at=(0, 0, .01), ground=False, clay=True, studio=studio), 480, 360, size=256)[60:, :, :3].astype(float).sum(2)
    assert np.abs(np.diff(im, axis=1)).max() <= 8


@pytest.mark.gpu
def test_export_holds_the_whole_model(tiny, tmp_path):
    from patina.model.export import export_model

    r = export_model(tiny, {}, "my fence", tmp_path, size=64, source="x.asset")
    doc, data = read_glb(tmp_path / "my_fence.glb")
    prims = doc["meshes"][0]["primitives"]
    assert len(prims) == len(tiny.meshes) == len(doc["materials"])
    assert sum(len(accessor_array(doc, data, p["indices"])) // 3 for p in prims) == tiny.triangles
    p = accessor_array(doc, data, prims[0]["attributes"]["POSITION"])
    assert np.allclose(p, np.stack([tiny.meshes[0].P[:, 0], tiny.meshes[0].P[:, 2], -tiny.meshes[0].P[:, 1]], 1))
    usd, looks = (tmp_path / "asset.usda").read_text(), (tmp_path / "material.usda").read_text()
    assert usd.count("def Mesh") == looks.count("def Material") == len(tiny.meshes)
    for n in r.settings["materials"]:
        assert f"mat_{n}>" in usd and f'"mat_{n}"' in looks
    assert all((tmp_path / f.path).is_file() for f in r.files)
    assert "W614" in [w["code"] for w in r.warnings]


def test_own_texture_for_a_piece(tmp_path):
    from patina.model import cli_model

    (tmp_path / "mine.pat").write_text("hooks = 2\nmaterial(base=surface(albedo=\"#808080\"))\n")
    (tmp_path / "f.asset").write_text('model([chain_link(width=0.6, height=0.6)], looks=[("fence_wire", "mine.pat")])\n')
    from patina.lang.asset import compile_asset_file

    m = cli_model.make(compile_asset_file(tmp_path / "f.asset"), textures=True)
    assert "mine" in [x.name for x in m.meshes]
    (tmp_path / "mine.pat").write_text('material(base=surface(albedo="#808080"))\n')
    with pytest.raises(cli_model.ModelError, match="hooks"):
        cli_model.make(compile_asset_file(tmp_path / "f.asset"), textures=True)
