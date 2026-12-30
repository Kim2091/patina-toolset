"""Atlas normal maps for other engines: from the frame of RTX Remix to that of MikkTSpace, which glTF, Blender, Unity and Unreal use.

A normal map only says how far the surface leans to the right and down in its picture; the frame says which directions in space those are. Remix makes a frame
for each triangle (``genTangSpace``: T along dP/du, at a right angle to the normal, B with the side of the picture), MikkTSpace one for each corner, smooth
across the triangles. Each texel is read the Remix way, which gives a direction in space, and written down again in the other frame, so that both show the same.
Pictures that repeat (no atlas) need none of this.
"""

from __future__ import annotations

import numpy as np

from patina.mesh import lean

ROWS = 256                                               # of the picture at a time: the numbers of a whole one take gigabytes


def _dot(a, b):
    return np.einsum("ij,ij->i", a, b)[:, None]


def corners(P, N, UV, T) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(which old corner each new one is, triangles, tangent (v, 4) of each new corner): corners that need two tangents are split. UV with v up. Raises lean.NoLibrary."""
    T = np.asarray(T, np.int64)
    G = lean.tangents(P, N, UV, T).reshape(-1, 4).astype(np.float64)
    n = np.asarray(N, float)[T.ravel()]
    bad = np.linalg.norm(np.cross(n, G[:, :3]), axis=1) < 1e-3                                         # a triangle without area on the picture has none: any will do
    G[bad, :3] = np.cross(n[bad], np.eye(3)[np.abs(n[bad]).argmin(1)])
    G[:, :3] /= np.maximum(np.linalg.norm(G[:, :3], axis=1, keepdims=True), 1e-12)
    G[:, 3] = np.where(G[:, 3] < 0, -1, 1)
    _, first, inv = np.unique(np.column_stack([T.ravel(), np.round(G * 1e5).astype(np.int64)]), axis=0, return_index=True, return_inverse=True)
    return T.ravel()[first], inv.reshape(-1, 3), G[first].astype(np.float32)


def to_mikk(normal, owner, P, N, UV, T, tangent) -> np.ndarray:
    """(h, w, 3) unit normals, +y up in the picture, for these tangents. normal: (h, w, 3 or 4) as patina bakes it: Remix's frame, +y down. owner: (h, w) triangle + 1, 0 = none
    (the raster's triangle_id). The mesh is that of corners(). Outside of the islands each texel takes what the nearest one inside has, so that filtering finds no border."""
    from scipy.ndimage import distance_transform_edt

    from patina.tex.atlas import triangle_frames

    class M:
        triangles, position, uv = np.asarray(T), np.asarray(P), np.asarray(UV)

    h, w = np.shape(owner)
    owner, T = np.asarray(owner).astype(np.int64), M.triangles.astype(np.int64)
    P, N, G = M.position.astype(float), np.asarray(N, float), np.asarray(tangent, float)
    du, dv = triangle_frames(M, w)                       # to the right and down in the picture
    X = np.stack([M.uv[:, 0].astype(float) * w, (1 - M.uv[:, 1].astype(float)) * h], 1)[T]
    e, f = X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]
    det = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
    out = np.zeros((h, w, 3), np.float32)
    out[..., 2] = 1
    for r in range(0, h, ROWS):
        y, x = np.nonzero(owner[r:r + ROWS])
        y += r
        t = owner[y, x] - 1
        ok = np.abs(det[t]) > 1e-12
        y, x, t = y[ok], x[ok], t[ok]
        if not len(t):
            continue
        q = np.stack([x + 0.5, y + 0.5], 1) - X[t, 0]
        b, c = (q[:, 0] * f[t, 1] - q[:, 1] * f[t, 0]) / det[t], (e[t, 0] * q[:, 1] - e[t, 1] * q[:, 0]) / det[t]
        share = np.stack([1 - b - c, b, c], 1)
        n, g = (np.einsum("ij,ijk->ik", share, A[T[t]]) for A in (N, G[:, :3]))                        # as a shader gets them: not made to length one again
        side = G[T[t, 0], 3:]
        m = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        a = du[t] - m * _dot(m, du[t])                   # genTangSpace
        a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-30)
        d = np.cross(m, a)
        d *= np.where(_dot(d, dv[t]) < 0, -1, 1)
        v = np.asarray(normal[y, x], float)
        way = a * v[:, :1] + d * v[:, 1:2] + m * v[:, 2:3]                                             # the direction in space
        B = side * np.cross(n, g)                        # and what of g, B, n makes it
        s = np.stack([_dot(way, np.cross(B, n)), _dot(way, np.cross(n, g)), _dot(way, np.cross(g, B))], 1)[..., 0] * np.sign(_dot(g, np.cross(B, n)))
        s[:, 2] = np.maximum(s[:, 2], 1e-6)
        out[y, x] = s / np.linalg.norm(s, axis=1, keepdims=True)
    if (owner == 0).any() and (owner > 0).any():
        i = distance_transform_edt(owner == 0, return_distances=False, return_indices=True)
        out = out[i[0], i[1]]
    return out


def eight(n: np.ndarray) -> np.ndarray:
    """Unit normals (h, w, 3) as a picture of 8 bits. Where they bend they are rounded up or down by a fine even grain, else a gently curved, glossy face shows steps; flat places stay flat."""
    y, x = np.mgrid[:n.shape[0], :n.shape[1]].astype(np.float32)
    grain = np.stack([np.modf(52.9829189 * np.modf(0.06711056 * (x + 5.588238 * i) + 0.00583715 * (y + 5.588238 * i))[0])[0] - 0.5 for i in range(3)], 2)      # interleaved gradient noise (J. Jimenez, 2014)
    bent = np.abs(n[..., :2]).max(-1, keepdims=True) > 1e-3
    return np.round(np.clip((n * 0.5 + 0.5) * 255 + grain * bent, 0, 255)).astype(np.uint8)


__all__ = ["corners", "eight", "to_mikk"]
