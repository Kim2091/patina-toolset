"""Which way the tool went over each place of a machined thing: round the axis of what was turned, along the longest direction of every other face. Each smooth region of the surface (triangles that
meet at less than a crease) is tried as a body of revolution: about the right axis every normal is square to the way that its place would move, a small eigenvalue problem (Pottmann and Wallner,
Computational Line Geometry, 2001). A flat face belongs to the turned ones when it is square to the axis of a round region of the same loose piece: the shoulder and the end of a pin."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

CREASE = 35.0                                            # degrees; a round of 12 sides bends by 30 from one to the next
OFF = 0.06                                               # how far the normals of something turned may be off, as a sine
ROUND = 7                                                # of 24 directions round the axis, so many must be there: more than a hexagon has
LEAST = 0.08                                             # the share of a loose piece that has to be round, for its flat ends to count as turned


def _sums(i: np.ndarray, n: int, a: np.ndarray, w: np.ndarray) -> np.ndarray:
    """For each of n groups the sum of w a a^T; a: (t, d)."""
    d = a.shape[1]
    out = np.zeros((n, d, d))
    for j in range(d):
        for k in range(j, d):
            out[:, j, k] = out[:, k, j] = np.bincount(i, w * a[:, j] * a[:, k], n)
    return out


def _regions(P: np.ndarray, T: np.ndarray, F: np.ndarray) -> np.ndarray:
    """A number for each triangle, the same for those that go over into each other without a crease."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    from patina.shape.net import welded

    t = welded(P)[T].astype(np.int64)
    a, b, m = t.ravel(), np.roll(t, -1, 1).ravel(), int(t.max()) + 1
    key, who = np.minimum(a, b) * m + np.maximum(a, b), np.repeat(np.arange(len(T)), 3)
    order = np.argsort(key, kind="stable")
    key, who = key[order], who[order]
    same = np.flatnonzero(key[1:] == key[:-1])
    i, j = who[same], who[same + 1]
    ok = np.einsum("ij,ij->i", F[i], F[j]) > np.cos(np.radians(CREASE))
    return connected_components(coo_matrix((np.ones(ok.sum(), bool), (i[ok], j[ok])), shape=(len(T), len(T))), directed=False)[1]


def frames(P: np.ndarray, T: np.ndarray, piece: np.ndarray) -> SimpleNamespace:
    """For each triangle: turned (yes or no), axis and a point on it, the long direction of its face and the second longest. piece: the number of each triangle's loose piece."""
    X = np.asarray(P, float)[T]
    C = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
    area = np.linalg.norm(C, axis=1)
    F, area, c = C / np.maximum(area, 1e-30)[:, None], np.maximum(area, 1e-18), X.mean(1)
    r = _regions(P, T, F)
    n = int(r.max()) + 1
    A = np.bincount(r, area, n)
    mean = lambda v: np.stack([np.bincount(r, area * v[:, k], n) for k in range(3)], 1) / A[:, None]  # noqa: E731
    mid = mean(c)
    size = np.sqrt(np.bincount(r, area * ((c - mid[r]) ** 2).sum(1), n) / A) + 1e-9
    q = (c - mid[r]) / size[r, None]

    M = _sums(r, n, np.c_[np.cross(q, F), F], area) / A[:, None, None]                          # a turn about a, and a shift m: no normal may see its place move
    low = np.linalg.pinv(M[:, 3:, 3:], rcond=1e-5, hermitian=True)
    S = M[:, :3, :3] - M[:, :3, 3:] @ low @ M[:, 3:, :3]
    axis = np.linalg.eigh(S)[1][:, :, 0]
    move = -np.einsum("nij,njk,nk->ni", low, M[:, 3:, :3], axis)
    at = np.cross(axis, move)                                                                    # the point of the axis next to the middle: a turn about it moves it nowhere
    arm = np.cross(axis[r], q - at[r])
    off = np.abs(np.einsum("ij,ij->i", arm, F)) / np.maximum(np.linalg.norm(arm, axis=1), 1e-6)
    off = np.bincount(r, area * off, n) / A

    axis *= np.where(np.take_along_axis(axis, np.abs(axis).argmax(1)[:, None], 1) < 0, -1, 1)    # the same way round for every run
    e = np.eye(3)[np.abs(axis).argmin(1)]
    e -= axis * np.einsum("ij,ij->i", e, axis)[:, None]
    e /= np.linalg.norm(e, axis=1, keepdims=True)
    side = F - axis[r] * np.einsum("ij,ij->i", F, axis[r])[:, None]
    way = np.arctan2(np.einsum("ij,ij->i", side, np.cross(axis, e)[r]), np.einsum("ij,ij->i", side, e[r]))
    steep = np.linalg.norm(side, axis=1) > 0.2
    seen = np.zeros((n, 24), bool)
    seen[r[steep], ((way[steep] / (2 * np.pi)) % 1 * 24).astype(int) % 24] = True
    round_ = (off < OFF) & (seen.sum(1) >= ROUND)
    point = mid + at * size[:, None]

    # a flat face takes the axis of the largest round region of its piece
    home, k = np.zeros(n, np.int64), int(piece.max()) + 1
    home[r] = piece
    lead = np.full(k, -1)
    for i in np.flatnonzero(round_)[np.argsort(A[round_], kind="stable")]:
        lead[home[i]] = i
    enough = np.bincount(home, A * round_, k) > LEAST * np.bincount(home, A, k)
    N = mean(F)
    flat = np.linalg.norm(N, axis=1) > 0.9995
    of = lead[home]
    square = (of >= 0) & enough[home] & flat & (np.abs(np.einsum("ij,ij->i", N, axis[of])) > 0.999)
    near = np.linalg.norm(np.cross(mid - point[of], axis[of]), axis=1) < 0.25 * size              # and lies round it, not somewhere beside
    take = ~round_ & square & near
    axis[take], point[take] = axis[of[take]], point[of[take]]

    # the long way over every other face; a face as wide as it is long takes that of its piece
    def long_(group, count, area_):
        w = np.bincount(group, area_, count)
        m = np.stack([np.bincount(group, area_ * c[:, j], count) for j in range(3)], 1) / w[:, None]
        out = 0
        for corner in (c, X[:, 0], X[:, 1], X[:, 2]):
            out = out + _sums(group, count, corner - m[group], area_ * (9 if corner is c else 1))
        v, e = np.linalg.eigh(out)
        return e, v[:, 2] / np.maximum(v[:, 1], 1e-30)

    own, slim = long_(r, n, area)
    whole = long_(piece, k, area)[0][home]
    use = np.where(((slim > 1.3) & flat)[:, None, None], own, whole)                             # what is bent or has rounded edges is seen as one thing
    use = use * np.where(np.take_along_axis(use, np.abs(use).argmax(1)[:, None], 1) < 0, -1, 1)
    return SimpleNamespace(turned=(round_ | take)[r], axis=axis[r], point=point[r], along=use[r, :, 2], second=use[r, :, 1], region=r)


def places(P: np.ndarray, N: np.ndarray, tri: np.ndarray, f: SimpleNamespace) -> tuple[np.ndarray, np.ndarray]:
    """(which way the tool went, a direction in the surface; metres from the axis, metres along it, 1 where it was turned) for places on these triangles."""
    on, a, d = f.turned[tri], f.axis[tri], P - f.point[tri]
    z = np.einsum("ij,ij->i", d, a)
    arm = d - a * z[:, None]
    ends = np.abs(np.einsum("ij,ij->i", f.along[tri], N)) > 0.75                                 # there the longest direction points out of the surface
    way = np.where(on[:, None], np.cross(a, arm), np.where(ends[:, None], f.second[tri], f.along[tri]))
    way = way - N * np.einsum("ij,ij->i", way, N)[:, None]
    size = np.linalg.norm(way, axis=1, keepdims=True)
    return (way / np.maximum(size, 1e-9)).astype(np.float32), (np.c_[np.linalg.norm(arm, axis=1), z, np.ones(len(z))] * on[:, None]).astype(np.float32)


def angles(way: np.ndarray, tri: np.ndarray, P: np.ndarray, uv: np.ndarray, T: np.ndarray) -> np.ndarray:
    """For directions along the tool's marks: the angle from u of the picture to where a highlight is drawn out, which is across them; counter-clockwise, radians. tri: whose place it is, uv: with v up."""
    e, d = P[T[:, 1:]] - P[T[:, :1]], (uv[T[:, 1:]] - uv[T[:, :1]]).astype(float)
    det = d[:, 0, 0] * d[:, 1, 1] - d[:, 0, 1] * d[:, 1, 0]
    det = np.where(np.abs(det) < 1e-20, 1e-20, det)[:, None]
    u, v = (e[:, 0] * d[:, 1, 1:] - e[:, 1] * d[:, 0, 1:]) / det, (e[:, 1] * d[:, 0, :1] - e[:, 0] * d[:, 1, :1]) / det
    u, v = (x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-20) for x in (u, v))
    x, y = np.einsum("ij,ij->i", way, u[tri]), np.einsum("ij,ij->i", way, v[tri])
    return np.arctan2(x, -y).astype(np.float32)                                                  # (x, y) a quarter turn on


__all__ = ["angles", "frames", "places"]
