"""Clean, economical triangles for any finished mesh: fewer of them within a set error, repeated pieces treated once, levels of detail, a new net.

Everything here works on plain arrays, so shapes (``.py``), props (``.asset``) and models share it. The work is done by meshoptimizer (MIT), a small library that
``scripts/fetch_toolchain.sh meshoptimizer`` fetches and builds, like bc7enc. Without it meshes stay as they were made (W424).
"""

from __future__ import annotations

import ctypes as C
import functools
import math
import os
import sys
from pathlib import Path

import numpy as np

NAMES = {"win32": ("meshoptimizer.dll", "libmeshoptimizer.dll"), "darwin": ("libmeshoptimizer.dylib",)}.get(sys.platform, ("libmeshoptimizer.so",))
VERSION = 1030                                           # 1.3, the one that is fetched
PATCH = 80.0                                             # a shading error of TURN may cover a patch of so many times the allowed distance: with more the reflections break up beside pressed lines
TURN = 5.0                                               # degrees that count as much as the whole error
ABSOLUTE, PRUNE, LOCKED = 1 << 2, 1 << 3, 1
SHELL, SOLVE, SAME_AS_MIKK = 1 << 0, 1 << 1, 1 << 0
S, V = C.c_size_t, C.c_void_p


class NoLibrary(RuntimeError):
    """meshoptimizer is not there."""


def find() -> Path | None:
    """The library: ``PATINA_MESHOPT`` (a file, or none), else ``toolchain/bin`` of this checkout or a folder above it."""
    env = os.environ.get("PATINA_MESHOPT")
    if env:
        return None if env.lower() == "none" else (Path(env) if Path(env).is_file() else None)
    for root in Path(__file__).resolve().parents:
        for n in NAMES:
            if (f := root / "toolchain" / "bin" / n).is_file():
                return f
    return None


@functools.lru_cache(4)
def _open(path: str):
    lib = C.CDLL(path)
    lib.meshopt_simplifyWithAttributes.restype = lib.meshopt_optimizeVertexFetchRemap.restype = lib.meshopt_remesh.restype = S
    lib.meshopt_simplifyWithAttributes.argtypes = [V, V, S, V, S, S, V, S, V, S, V, S, C.c_float, C.c_uint, V]
    lib.meshopt_optimizeVertexCache.argtypes, lib.meshopt_optimizeVertexCache.restype = [V, V, S, S], None
    lib.meshopt_optimizeVertexFetchRemap.argtypes = [V, V, S, S]
    lib.meshopt_generateTangents.argtypes, lib.meshopt_generateTangents.restype = [V, V, S, V, S, S, V, S, V, S, C.c_uint], None
    lib.meshopt_remesh.argtypes = [V, S, V, S, V, S, S, C.c_int, C.c_uint]
    return lib


def ready() -> bool:
    return _library(False) is not None


def _library(needed: bool = True):
    f = find()
    if f is not None:
        try:
            return _open(str(f))
        except (OSError, AttributeError):                # of another system, or built without the C functions
            pass
    if needed:
        raise NoLibrary("meshoptimizer is not there: bash scripts/fetch_toolchain.sh meshoptimizer, or PATINA_MESHOPT=its file")
    return None


def _p(a: np.ndarray):
    return a.ctypes.data


def _f4(a) -> np.ndarray:
    return np.ascontiguousarray(a, np.float32)


def places(P: np.ndarray, near: float = 1e-7) -> np.ndarray:
    """One number for corners at the same place."""
    return np.unique(np.round(np.asarray(P, float) / near).astype(np.int64), axis=0, return_inverse=True)[1].ravel()


def simplify(P, N, T, error: float, UV=None, tint=None, *, turn: float = TURN, patch: float = PATCH, uv_error: float | None = None, least: int = 0, locked=None) -> np.ndarray:
    """The triangles that are needed, of the same corners. error: metres that the surface may move; turn: degrees that its shading may; uv_error: how far the texture may slip, in units of UV.
    least: stop at so many triangles. locked: corners (mask) that stay. Two corners at one place are an edge, a texture seam or a border of materials: it stays closed and in line."""
    lib = _library()
    T = np.ascontiguousarray(T, np.uint32)
    if len(T) < 8:
        return T.astype(np.int64)
    P = np.asarray(P, float)
    g = places(P)
    P = P[np.unique(g, return_index=True)[1]][g]         # the same place: exactly the same numbers, else it counts as an open border
    lo, k = P.min(0), 1 / patch                          # the library counts an error of these numbers times the root of the area it covers, against the distance in metres
    A, w = [np.asarray(N, float)], [k / math.radians(turn)] * 3
    if UV is not None:
        A.append(np.asarray(UV, float).reshape(-1, 2))
        w += [k / 4 / max(uv_error or max(2 * error, 2e-4), 1e-9)] * 2
    if tint is not None:
        A.append(np.asarray(tint, float).reshape(-1, 3))
        w += [30 * k] * 3                                # a tint may be off by 1/30
    A, w, p, out, e = _f4(np.concatenate(A, 1)), _f4(w), _f4(P - lo), np.zeros(T.size, np.uint32), C.c_float()
    lock = None if locked is None else np.ascontiguousarray(locked, np.uint8) * LOCKED
    n = lib.meshopt_simplifyWithAttributes(_p(out), _p(T), T.size, _p(p), len(p), 12, _p(A), A.shape[1] * 4, _p(w), A.shape[1], None if lock is None else _p(lock), least * 3, error, ABSOLUTE, C.byref(e))
    return out[:n].reshape(-1, 3).astype(np.int64)


INNER = np.array([[1, 1, 1], [4, 1, 1], [1, 4, 1], [1, 1, 4], [2, 5, 5], [5, 2, 5], [5, 5, 2]], float)
INNER /= INNER.sum(1, keepdims=True)


def _samples(P, N, T, many: int = 6) -> tuple[np.ndarray, np.ndarray]:
    """Places spread evenly over a surface, and its direction there: the corners, and random ones by area."""
    X, M = P[T], N[T]
    a = np.linalg.norm(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]), axis=1)
    rng = np.random.default_rng(1)
    t = rng.choice(len(T), many * len(T), p=a / a.sum())
    u = rng.random((len(t), 2))
    u = np.where(u.sum(1)[:, None] > 1, 1 - u, u)
    w = np.column_stack([1 - u.sum(1), u])
    used = np.unique(T)
    return np.concatenate([P[used], np.einsum("nk,nkd->nd", w, X[t])]), np.concatenate([N[used], np.einsum("nk,nkd->nd", w, M[t])])


def _wrong(P, N, F, tree, there, limit: float, least: float) -> np.ndarray:
    """Places inside new triangles whose shading is more than limit degrees off the old surface over most of the triangle. Only triangles higher than least metres: a tilted corner of a groove
    drags a calm plate along, and that shows; in the narrow strips of the groove itself it does not."""
    n, X = N[F], P[F]
    cosine = np.min([(n[:, i] * n[:, i - 1]).sum(1) for i in range(3)], 0)
    f = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
    a = np.linalg.norm(f, axis=1)
    t = np.flatnonzero((cosine < math.cos(math.radians(limit))) & (a / np.maximum(np.linalg.norm(X - np.roll(X, -1, 1), axis=2).max(1), 1e-30) > least))
    if not len(t):
        return np.zeros((0, 3))
    Q, m = (INNER @ X[t]).reshape(-1, 3), (INNER @ n[t]).reshape(-1, 3)
    _, j = tree.query(Q, k=4)
    o = there[j]
    o = (o * ((o * (f[t] / a[t, None]).repeat(len(INNER), 0)[:, None]).sum(2) > 0)[..., None]).sum(1)             # not the back of a thin sheet; and where the old surface itself has several directions (long_), nothing can be said
    long_ = np.linalg.norm(o, axis=1)
    c = (m * o).sum(1) / np.maximum(np.linalg.norm(m, axis=1) * long_, 1e-30)
    off = np.where(long_ > 3.9, np.degrees(np.arccos(np.clip(c, -1, 1))), 0).reshape(len(t), -1)
    return Q.reshape(len(t), -1, 3)[np.median(off, 1) > limit].reshape(-1, 3)


def _same(F, T, n: int) -> np.ndarray:
    """Which triangles of F are also in T."""
    key = lambda t: (lambda s: s[:, 0] * n * n + s[:, 1] * n + s[:, 2])(np.sort(np.asarray(t, np.uint64), 1))  # noqa: E731 — runs over for more than 2.6 million corners, which only costs a look
    return np.isin(key(F), key(T))


def careful(P, N, T, error: float, UV=None, tint=None, after=None, rounds: int = 4, **more) -> np.ndarray:
    """simplify(), then a look at the shading of what came out: round every place that shades differently now the old corners stay, and it is done again. after: a last step on the triangles."""
    from scipy.spatial import cKDTree

    P, N, T, turn = np.asarray(P, float), np.asarray(N, float), np.asarray(T, np.int64), more.get("turn", TURN)
    lock, tree, there, corners, best = np.zeros(len(P), bool), None, None, None, None
    for _ in range(rounds):
        F = simplify(P, N, T, error, UV, tint, locked=lock if lock.any() else None, **more)
        if after is not None and len(F) > 1:
            F = after(F)
        if len(F) < 2 or len(F) == len(T):
            return F
        if tree is None:
            X, there = _samples(P, N, T)
            tree, corners = cKDTree(X), cKDTree(P)
        X = _wrong(P, N, F[~_same(F, T, len(P))], tree, there, 1.6 * turn, 6 * error)                     # what was there before is as it was meant
        if best is None or len(X) < best[0]:
            best = len(X), F
        if not len(X):
            break
        lock[np.unique(corners.query(X, k=min(4, len(P)))[1])] = True
    return best[1]


def ordered(T, corners: int) -> tuple[np.ndarray, np.ndarray]:
    """(triangles, which old corner each new one is): in the order that a graphics card reads quickest, without corners that nobody uses."""
    lib = _library()
    T = np.ascontiguousarray(T, np.uint32)
    a = np.zeros_like(T)
    lib.meshopt_optimizeVertexCache(_p(a), _p(T), T.size, corners)
    to = np.zeros(corners, np.uint32)
    n = lib.meshopt_optimizeVertexFetchRemap(_p(to), _p(a), a.size, corners)
    used = to != 0xFFFFFFFF
    old = np.zeros(n, np.int64)
    old[to[used]] = np.flatnonzero(used)
    return to[a].astype(np.int64), old


# ------------------------------------------------------------------ pieces


def pieces(P, T, near: float = 1e-6) -> np.ndarray:
    """A number per triangle: what hangs together."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    W = places(P, near)[T]
    n = int(W.max()) + 1
    c = connected_components(coo_matrix((np.ones(2 * len(T), bool), (np.r_[W[:, 0], W[:, 1]], np.r_[W[:, 1], W[:, 2]])), shape=(n, n)), directed=False)[1]
    return np.unique(c[W[:, 0]], return_inverse=True)[1].ravel()


def fitted(A: np.ndarray, B: np.ndarray, near: float) -> np.ndarray | None:
    """The turn and shift (4, 4) that lays the places A exactly on B, or None. No mirrored copies."""
    a, b = A.mean(0), B.mean(0)
    U, _, Vt = np.linalg.svd((A - a).T @ (B - b))
    R = Vt.T @ np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T)) or 1]) @ U.T
    if np.abs((A - a) @ R.T + b - B).max() > near:
        return None
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, b - R @ a
    return M


def repeats(P, N, T, of: np.ndarray, more=None, near: float = 2e-6) -> list[tuple[np.ndarray, list[tuple[np.ndarray, np.ndarray]]]]:
    """Pieces (``of``: a number per triangle) that are the same but for their place: [(triangles of the first, [(triangles of a copy, how it was moved), ...]), ...].
    more: other numbers per corner that have to agree too, such as UVs and the tint."""
    X = np.asarray(P, float)[T]
    size = np.linalg.norm(X - np.roll(X, -1, 1), axis=2)
    count, long_ = np.bincount(of), np.bincount(of, size.sum(1))
    o = np.argsort(of, kind="stable")
    ends = np.r_[0, np.cumsum(count)]
    groups: dict = {}
    out: list = []
    for i in range(len(count)):
        t = o[ends[i]:ends[i + 1]]
        key = (len(t), round(math.log(max(long_[i], 1e-30)) * 2e3))
        for q in ((key[0], key[1] + d) for d in (0, -1, 1)):                      # a number may fall on either side of a step
            for j in groups.get(q, ()):
                first, copies = out[j]
                if np.abs(size[first] - size[t]).max() > 4 * near:
                    continue
                M = fitted(X[first].reshape(-1, 3), X[t].reshape(-1, 3), near)
                if M is None or np.abs(np.asarray(N, float)[T[first]] @ M[:3, :3].T - np.asarray(N, float)[T[t]]).max() > 2e-3:
                    continue
                if more is not None and np.abs(more[T[first]] - more[T[t]]).max() > 1e-4:
                    continue
                copies.append((t, M))
                break
            else:
                continue
            break
        else:
            groups.setdefault(key, []).append(len(out))
            out.append((t, []))
    return out


# ------------------------------------------------------------------ frames and a new net


def tangents(P, N, UV, T) -> np.ndarray:
    """(t, 3, 4) as MikkTSpace makes them, for glTF, Blender, Unity, Unreal: direction and side for each corner of each triangle. UV with v up."""
    lib = _library()
    T, p, n, u = np.ascontiguousarray(T, np.uint32), _f4(P), _f4(N), _f4(UV)
    out = np.zeros((T.size, 4), np.float32)
    lib.meshopt_generateTangents(_p(out), _p(T), T.size, _p(p), len(p), 12, _p(n), 12, _p(u), 8, SAME_AS_MIKK)
    return out.reshape(-1, 3, 4)


def voxels(P, T, resolution: int, shell: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """A new closed net round the old triangles, whatever state they are in: (places, triangles). resolution: cells along the longest side, 4 to 256. shell: a skin round open sheets."""
    lib = _library()
    P = np.asarray(P, float)
    lo = P.min(0)
    T, p, flags = np.ascontiguousarray(T, np.uint32), _f4(P - lo), SOLVE | (SHELL if shell else 0)
    most = lib.meshopt_remesh(None, 0, _p(T), T.size, _p(p), len(p), 12, int(resolution), flags)
    out = np.zeros((most * 3, 3), np.float32)
    n = lib.meshopt_remesh(_p(out), most, _p(T), T.size, _p(p), len(p), 12, int(resolution), flags)
    X, inv = np.unique(out[:n * 3], axis=0, return_inverse=True)
    F = inv.reshape(-1, 3)
    return X.astype(float) + lo, F[(F != np.roll(F, 1, 1)).all(1)]


__all__ = ["NoLibrary", "careful", "find", "fitted", "ordered", "pieces", "places", "ready", "repeats", "simplify", "tangents", "voxels"]
