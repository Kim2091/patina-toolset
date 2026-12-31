"""Which way a tool went (patina.mesh.lay), and what becomes of it: the direction of a brushed highlight for every place."""
from __future__ import annotations

import numpy as np

from patina.mesh import lay
from patina.model import surface as S
from patina.shape import Model, bolt, box, turned
from patina.shape.cross import pieces_of
from patina.shape.stuff import stuff

PIN = [(.010, 0), (.0235, 0), (.025, .0015), (.025, .012), (.017, .012), (.017, .078), (.010, .078), (.010, 0)]


def _of(part):
    m = Model()
    m.stuff("a", colour="#8a8a88", metal=1, skin="machined", worn=.3, pixel=.001)
    m.add("x", part.of({"dark_steel": "a"}), "a")
    k = m.build().meshes[0].skin
    X = k.P[k.T].astype(float)
    F = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
    area = np.linalg.norm(F, axis=1)
    on = area > 1e-12
    way, where = lay.places(X.mean(1)[on], (F / np.maximum(area, 1e-30)[:, None])[on], np.flatnonzero(on), lay.frames(k.P, k.T, pieces_of(k.P, k.T)))
    return k, X.mean(1)[on], (F[on] / area[on, None]), area[on], way, where


def test_a_turned_pin_knows_its_axis_wherever_it_points():
    axis = np.array([np.cos(np.radians(-28)), np.sin(np.radians(-28)), 0])
    _, c, n, area, way, where = _of(turned(PIN, n=64, round=0).turn(90, "y").turn(-28, "z").move(.3, -.2, .1))
    assert where[:, 2].min() == 1                                      # its bore, its shoulder and its ends too
    assert np.abs(way @ axis).max() < .02 and np.abs((way * n).sum(1)).max() < 1e-4 and np.allclose(np.linalg.norm(way, axis=1), 1, atol=1e-4)
    far = np.linalg.norm(np.cross(c - [.3, -.2, .1], axis), axis=1)
    assert np.abs(where[:, 0] - far).max() < 2e-4


def test_a_box_and_a_hexagon_are_not_turned():
    _, _, n, area, way, where = _of(box(.20, .06, .03, .002))
    assert where[:, 2].max() == 0
    side = np.abs(n[:, 0]) < .3
    assert np.abs(way[side, 0]).min() > .95                            # along its longest side; on its ends along the next one
    assert np.abs(way[np.abs(n[:, 0]) > .99, 1]).min() > .95
    _, _, n, area, _, where = _of(bolt(.046, high=.028))
    flank = np.abs(n[:, 2]) < .02
    assert area[flank & (where[:, 2] > 0)].sum() < .05 * area[flank].sum()


def test_the_angle_in_the_picture_is_square_to_the_marks():
    k, *_ = _of(turned(PIN, n=48, round=0))
    m, f = k.measured(512), k.evaluate(512).fields
    size = len(f["geometry_tangent"])
    m = {n: np.asarray(m[n])[::len(m["coverage"]) // size, ::len(m["coverage"]) // size] for n in ("position", "normal_ws", "island_id", "coverage")}
    t, P, isle = np.asarray(f["geometry_tangent"], float), m["position"][..., :3].astype(float), m["island_id"]
    at = slice(1, -1), slice(1, -1)
    u, v = P[1:-1, 2:] - P[1:-1, :-2], P[:-2, 1:-1] - P[2:, 1:-1]       # to the right, and up
    whole = np.logical_and.reduce([isle[at] == a for a in (isle[1:-1, 2:], isle[1:-1, :-2], isle[:-2, 1:-1], isle[2:, 1:-1])]) & (isle[at] > 0)
    u, v = (x[whole] / np.linalg.norm(x[whole], axis=1, keepdims=True) for x in (u, v))
    drawn = u * np.cos(t[at][whole])[:, None] + v * np.sin(t[at][whole])[:, None]
    p, n = P[at][whole], m["normal_ws"][at][whole][:, :3].astype(float)
    ring = np.cross([0, 0, 1], p * [1, 1, 0])
    ring /= np.linalg.norm(ring, axis=1, keepdims=True)
    assert np.percentile(np.abs((drawn * ring).sum(1)), 90) < .12      # the marks go round, the highlight across them


def test_programs_get_the_direction():
    k, r = stuff("a", "#808080", .4, 1, anisotropy=.6), np.full((2, 2), .4)
    say = lambda deg: {"geometry_tangent": np.full((2, 2), np.radians(deg)), "specular_roughness_anisotropy": np.ones((2, 2))}  # noqa: E731
    rough, plain, _, _ = S.to_remix(k, r, {})
    for deg, sign in ((0, 1), (90, -1), (180, 1), (45, 0)):
        got, inputs, maps, lost = S.to_remix(k, r, say(deg))
        assert inputs["anisotropy_texture"] == "anisotropy" and np.allclose(maps["anisotropy"], .5 + sign * plain["anisotropy_constant"] / 2, atol=1e-6)
        assert bool(lost) == (deg == 45)
        if sign:
            assert np.allclose(got, rough)
    _, e, pics = S.to_gltf(k, r, say(90))
    assert e["KHR_materials_anisotropy"]["anisotropyTexture"] == "anisotropy" and np.allclose(pics["anisotropy"][0, 0, :2], [.5, 1])
