"""UV pieces that are joined and cut by themselves (patina.mesh.charts), and a stuff that gets several pictures when one cannot be sharp enough."""

import numpy as np
import pytest

from patina.mesh import charts as C


def grid(fn, n, m, wrap=False):
    """fn(u, v) over n x m quads, u and v from 0 to 1; wrap: the first direction closes on the same corners."""
    a = n if wrap else n + 1
    u, v = np.meshgrid(np.arange(a) / n, np.arange(m + 1) / m, indexing="ij")
    P = np.stack(fn(u, v), -1).reshape(-1, 3)
    i, j = (x.ravel() for x in np.meshgrid(np.arange(n), np.arange(m), indexing="ij"))
    k = (i + 1) % a
    a0, b0, c0, d0 = i * (m + 1) + j, k * (m + 1) + j, k * (m + 1) + j + 1, i * (m + 1) + j + 1
    return P, np.concatenate([np.stack([a0, b0, c0], 1), np.stack([a0, c0, d0], 1)])


def tube(n=24, m=4, r=0.05, h=0.2):
    return grid(lambda u, v: (r * np.cos(2 * np.pi * u), r * np.sin(2 * np.pi * u), h * v), n, m, wrap=True)


def alone(P, T):
    """Every triangle a piece of its own, laid flat."""
    return np.arange(1, len(T) + 1), C.flat(P, T)[0]


def sound(P, T, piece, uv):
    q, area = C.flat(P, T)
    hi, lo = C.lengths(q, area, uv)
    assert lo.min() >= C.LIMIT[0] - 1e-9 and hi.max() <= C.LIMIT[1] + 1e-9                  # nothing stretched, nothing turned over
    for c in np.unique(piece):
        t = np.flatnonzero(piece == c)
        v, F = np.unique(T[t], return_inverse=True)
        F = F.reshape(-1, 3)
        at = np.zeros((len(v), 2))
        at[F.ravel()] = uv[t].reshape(-1, 2)
        assert np.abs(at[F] - uv[t]).max() < 1e-9                                           # one place for each corner of a piece
        assert not C.crosses(at, C.rim(F))


def test_a_flat_sheet_becomes_one_piece():
    P, T = grid(lambda u, v: (u, v, 0 * u), 8, 8)
    piece, uv = C.join(P, T, *alone(P, T))
    assert len(np.unique(piece)) == 1
    sound(P, T, piece, uv)
    assert np.allclose(C.lengths(*C.flat(P, T), uv), 1, atol=1e-6)


def test_a_tube_is_unrolled_and_never_closed():
    P, T = tube()
    piece, uv = C.join(P, T, *alone(P, T))
    assert len(np.unique(piece)) <= 3
    sound(P, T, piece, uv)


def test_a_ball_needs_few_pieces():
    P, T = grid(lambda u, v: tuple(0.1 * x for x in (np.sin(np.pi * (0.02 + 0.96 * v)) * np.cos(2 * np.pi * u), np.sin(np.pi * (0.02 + 0.96 * v)) * np.sin(2 * np.pi * u), np.cos(np.pi * (0.02 + 0.96 * v)))), 32, 16, wrap=True)
    piece, uv = C.join(P, T, *alone(P, T))
    assert len(np.unique(piece)) <= 24
    sound(P, T, piece, uv)


def test_corners_of_their_own_keep_pieces_apart():
    """A hard edge has two corners at one place: the pieces beside it stay two."""
    P, T = grid(lambda u, v: (u, v, 0 * u), 4, 4)
    Q, S = np.concatenate([P, P + [1, 0, 0]]), np.concatenate([T, T + len(P)])
    piece, _ = C.join(Q, S, *alone(Q, S))
    assert len(np.unique(piece)) == 2
    assert not set(piece[: len(T)]) & set(piece[len(T):])


def test_a_hoop_is_cut_and_not_joined_again():
    P, T = grid(lambda u, v: ((1 + 0.03 * v) * np.cos(2 * np.pi * u), (1 + 0.03 * v) * np.sin(2 * np.pi * u), 0 * u), 64, 1, wrap=True)
    uv = P[T][:, :, :2]
    piece = C.shorten(T, np.ones(len(T), int), uv, np.inf)
    assert len(np.unique(piece)) >= 4
    again, uv = C.join(P, T, piece, uv)
    whole = C.flat(P, T)[1].sum()
    for c in np.unique(again):
        a, b = C.box(uv[again == c].reshape(-1, 2))
        assert a * b < 0.9 * 4 * 1.03 ** 2                                                 # none lies around nothing
        assert C.flat(P, T[again == c])[1].sum() >= C.EMPTY * a * b or a * b <= C.LARGE * whole


def test_what_is_too_long_is_cut_in_lengths():
    P, T = grid(lambda u, v: (u, 0.01 * v, 0 * u), 100, 1)
    uv = P[T][:, :, :2]
    piece = C.shorten(T, np.ones(len(T), int), uv, 0.3)
    assert 4 <= len(np.unique(piece)) <= 8
    piece, uv = C.join(P, T, piece, uv, 0.3)
    assert max(C.box(uv[piece == c].reshape(-1, 2))[0] for c in np.unique(piece)) <= 0.3


def test_the_cut_goes_where_it_is_shortest():
    """Two sheets with a narrow neck: the neck is cut, not a sheet."""
    P, T = grid(lambda u, v: (u, (v - 0.5) * np.where(np.abs(u - 0.4) < 0.03, 0.02, 0.4), 0 * u), 40, 2)
    uv = P[T][:, :, :2]
    x = uv[:, :, 0].mean(1)
    assert 0.36 <= C._shortest(T, uv, x) <= 0.44


@pytest.fixture
def many():
    """Forty loose balls in two parts: more surface than one small picture can hold."""
    from patina.shape import Model, ball

    def make(pixel):
        m = Model("many")
        m.stuff("hull", colour="#406040", worn=0.4, pixel=pixel)
        for name, x in (("left", 0.0), ("right", 2.0)):
            m.add(name, [ball(0.06).move((x + 0.2 * i, 0.2 * j, 0.1)) for i in range(5) for j in range(4)], "hull")
        return m

    return make


def test_one_stuff_gets_as_many_pictures_as_it_needs(many, monkeypatch):
    from patina.shape import skin as S

    monkeypatch.setattr(S, "LARGEST", 256)
    m = many(0.001).build(skins=True)
    one = many(0.02).build(skins=True)
    assert len(one.meshes) == 1 and one.meshes[0].name == "hull"
    assert 2 <= len(m.meshes) <= S.PICTURES
    assert [x.name for x in m.meshes] == ["hull"] + [f"hull_{i}" for i in range(2, len(m.meshes) + 1)]
    assert sum(len(x.T) for x in m.meshes) == len(one.meshes[0].T)
    for x in m.meshes:                                                                     # each ball is whole, and each part says which triangles are its own
        assert abs(sum(b - a for _, a, b in x.parts) - len(x.T)) == 0
        c = np.round((x.P[x.T].mean(1)[:, :2]) / 0.2).astype(int)
        assert len(x.T) % (len(one.meshes[0].T) // 40) == 0 and len(np.unique(c, axis=0)) == len(x.T) // (len(one.meshes[0].T) // 40)
    sizes = [len(x.T) for x in m.meshes]
    assert max(sizes) <= 2 * min(sizes)


def test_a_slit_that_closes_over_itself_is_seen():
    from patina.mesh.charts import crosses, laps, rim

    # a square plate with a slit in its middle, from (1, 1) to (3, 1): its lower lip runs through c, its upper one through d
    def plate(c, d):
        uv = np.array([[0, 0], [4, 0], [4, 2], [0, 2], [1, 1], [3, 1], [2, c], [2, d]], float)
        F = np.array([[0, 1, 6], [0, 6, 4], [1, 5, 6], [1, 2, 5], [2, 3, 7], [2, 7, 5], [3, 4, 7], [3, 0, 4]])
        return uv, F

    uv, F = plate(0.9, 1.1)
    assert not laps(uv, F) and not crosses(uv, rim(F))
    uv, F = plate(1.1, 0.9)
    assert laps(uv, F) and not crosses(uv, rim(F))
    # two plates that touch in one corner only, beside each other and then over each other
    F = np.array([[0, 1, 2], [0, 3, 4]])
    assert not laps(np.array([[0, 0], [1, 0], [1, 1], [-1, 0], [-1, -1]], float), F)
    assert laps(np.array([[0, 0], [1, 0], [0, 1], [1, 0.5], [-1, 0.6]], float), F)
