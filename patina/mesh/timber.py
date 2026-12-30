"""Where in the log each place of a wooden thing was: the longest direction of every loose piece runs along the grain, and each piece is sawn from another spot. With that a recipe can draw wood
as the solid that it is: stripes and arches on the faces, rings on the ends, and the same ring going round an edge."""

from __future__ import annotations

import hashlib

import numpy as np


def frames(P: np.ndarray, T: np.ndarray, piece: np.ndarray, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """For each piece: its axes (n, 3, 3), the last one along the grain, and what is added (n, 3) so that the pith is at x = y = 0. piece: the number of each triangle's piece."""
    X = P[T].astype(float)
    area = np.maximum(np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1), 1e-30)
    n = int(piece.max()) + 1
    axes, add = np.zeros((n, 3, 3)), np.zeros((n, 3))
    order = np.argsort(piece, kind="stable")
    for on in np.split(order, np.flatnonzero(np.diff(piece[order])) + 1):
        i, x, a = piece[on[0]], X[on], area[on]
        corners = x.reshape(-1, 3)
        mid = (corners.min(0) + corners.max(0)) / 2
        d = np.concatenate([x[:, k] - mid for k in range(3)] + [x.mean(1) - mid])
        v = np.linalg.eigh((d * np.r_[a, a, a, 9 * a][:, None]).T @ d)[1]                                 # thin, wide, long; 1 and 9: exact for triangles
        v = v * np.where(v[np.abs(v).argmax(0), np.arange(3)] < 0, -1, 1)                          # the same way round for every run
        rng = np.random.default_rng(int.from_bytes(hashlib.sha256(np.round(np.r_[mid, np.ptp(corners, 0)] * 1e4).astype(np.int64).tobytes() + bytes([seed % 256])).digest()[:8], "little"))
        wide = float(np.ptp(corners @ v[:, 1]))
        pith = np.array([rng.uniform(-0.35, 0.35) * wide, rng.choice([-1, 1]) * rng.uniform(0.03, 0.10), rng.uniform(0, 20)])           # beside its wide face, as most boards are sawn
        axes[i] = np.stack([v[:, 1], v[:, 0], v[:, 2]], 1)
        add[i] = pith - mid @ axes[i]
    return axes, add


def places(P: np.ndarray, N: np.ndarray, piece: np.ndarray, axes: np.ndarray, add: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(metres from the pith in x and y, and along the grain in z; how squarely the surface cuts the grain: 0 a side, 1 an end)."""
    A = axes[piece]
    return (np.einsum("ni,nij->nj", P, A) + add[piece]).astype(np.float32), np.abs(np.einsum("ni,ni->n", N, A[:, :, 2])).astype(np.float32)


__all__ = ["frames", "places"]
