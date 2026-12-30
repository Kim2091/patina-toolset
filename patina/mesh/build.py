"""Build a mesh record in the Blender worker, with the disk cache of internals 7, and summarise it.

A *mesh record* is the `mesh` object of an asset IR document (docs/mesh.md, internals 5.6):
``{"edge_angle": 20.0, "parts": [{"name": "body", "shape": {...}}, ...]}``. The result is the
frozen mesh of internals 6: a dict of arrays plus the JSON header.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import patina
from patina.lang.ir import canonical, sha256_hex
from patina.mesh.client import Worker, WorkerError, cache_root, find_blender, new_job_id
from patina.mesh.report import BUDGET

FROZEN_ARRAYS = ("position", "normal", "triangles", "tri_part", "tri_material", "sharp_segments",
                 "sharp_convex", "sharp_part", "sharp_normals", "sharp_group")
CACHE_VERSION = 1
# Bumped when the worker builds a record differently, so stale cached meshes are not reused
# (2: fix of .array/.mirror on bevelled shapes, append_mesh).
WORKER_REVISION = 2
TRIANGLE_BUDGET = BUDGET["prop"]   # W410


@dataclass
class MeshBuild:
    arrays: dict[str, np.ndarray]
    header: dict
    stats: dict
    key: str | None = None
    cached: bool = False
    ms: float = 0.0
    warnings: list = field(default_factory=list)

    @property
    def parts(self) -> list[str]:
        return list(self.header["parts"])

    @property
    def materials(self) -> list[str]:
        return list(self.header["materials"])

    def array_hashes(self) -> dict[str, str]:
        """sha256 of each array's dtype, shape and C-order bytes (the determinism goldens)."""
        out = {}
        for k in FROZEN_ARRAYS:
            a = np.ascontiguousarray(self.arrays[k])
            h = hashlib.sha256(f"{a.dtype.str}{a.shape}".encode())
            h.update(a.tobytes())
            out[k] = h.hexdigest()
        return out

    def summary(self) -> dict:
        p = self.arrays["position"]
        t = self.arrays["triangles"]
        tp = self.arrays["tri_part"]
        tm = self.arrays["tri_material"]
        sc = self.arrays["sharp_convex"]
        lo = p.min(0) if len(p) else np.zeros(3)
        hi = p.max(0) if len(p) else np.zeros(3)
        a, b, c = (p[t[:, i]].astype(np.float64) for i in range(3))
        volume = float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)
        r6 = lambda v: [round(float(x), 6) for x in v]  # noqa: E731
        return {
            "triangles": int(len(t)),
            "vertices": int(len(p)),
            "parts": {n: int(np.sum(tp == i)) for i, n in enumerate(self.parts)},
            "materials": {n: int(np.sum(tm == i)) for i, n in enumerate(self.materials)},
            "bounds": {"min": r6(lo), "max": r6(hi), "size": r6(hi - lo)},
            "sharp_edges": {"total": int(len(sc)), "convex": int(np.sum(sc == 1)),
                            "concave": int(np.sum(sc == 0)), "groups": int(self.stats.get("sharp_groups", 0))},
            "manifold": bool(self.stats["manifold"]),
            "boundary_edges": int(self.stats["boundary_edges"]),
            "nonmanifold_edges": int(self.stats["nonmanifold_edges"]),
            "degenerate_triangles": int(self.stats["degenerate_triangles"]),
            "volume_m3": round(volume, 9),
            "edge_angle_deg": self.header["edge_angle_deg"],
            "blender": self.header["blender"],
        }

    def save_npz(self, path: str | Path) -> Path:
        """internals 6 on disk: the arrays by name plus `header` (a 0-d string array holding the JSON)."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        hdr = dict(self.header, stats=self.stats)
        tmp = path.with_name(path.name + f".tmp-{os.getpid()}.npz")
        np.savez(tmp, header=np.array(json.dumps(hdr, sort_keys=True)),
                 **{k: self.arrays[k] for k in FROZEN_ARRAYS})
        os.replace(tmp, path)
        return path


def topology(b: MeshBuild) -> dict:
    """The report about its net (patina/mesh/report.py), before the texture atlas cuts it."""
    from patina.mesh.report import measure

    a = b.arrays
    return measure(a["position"], a["normal"], a["triangles"], None, a["tri_part"], b.parts)


def load_npz(path: str | Path) -> MeshBuild:
    with np.load(path, allow_pickle=False) as z:
        hdr = json.loads(str(z["header"]))
        arrays = {k: z[k] for k in FROZEN_ARRAYS}
    stats = hdr.pop("stats", {})
    return MeshBuild(arrays, hdr, stats)


# --------------------------------------------------------------------------- cache


def blender_version_string(blender: Path | None = None) -> str:
    """`bpy.app.version_string` of the Blender binary, remembered per binary (path, size, mtime) so a cache
    hit does not start Blender."""
    blender = Path(blender or find_blender()).resolve()
    st = blender.stat()
    ident = f"{blender}|{st.st_size}|{st.st_mtime_ns}"
    memo = cache_root() / "v1" / "blender-version.json"
    try:
        d = json.loads(memo.read_text())
        if d.get("ident") == ident:
            return d["version"]
    except (OSError, ValueError, KeyError):
        pass
    out = subprocess.run([str(blender), "--version"], capture_output=True, text=True, timeout=60,
                         stdin=subprocess.DEVNULL)
    first = out.stdout.strip().splitlines()[0] if out.stdout.strip() else ""
    version = first.removeprefix("Blender ").strip() or "unknown"
    try:
        memo.parent.mkdir(parents=True, exist_ok=True)
        memo.write_text(json.dumps({"ident": ident, "version": version}))
    except OSError:
        pass
    return version


def mesh_key(record: dict, blender_version: str) -> tuple[str, dict]:
    rec = {"cache": CACHE_VERSION, "kind": "mesh", "subgraph": sha256_hex(canonical(record)), "settings": {},
           "tool": {"blender": blender_version, "patina": patina.__version__, "worker": WORKER_REVISION}, "device": ""}
    return sha256_hex(canonical(rec)), rec


def _cache_dir(key: str) -> Path:
    return cache_root() / f"v{CACHE_VERSION}" / "mesh" / key[:2] / key


def cache_get(key: str, rec: dict) -> MeshBuild | None:
    d = _cache_dir(key)
    try:
        meta = json.loads((d / "meta.json").read_text())
        if meta.get("record") != json.loads(json.dumps(rec)):
            return None
        b = load_npz(d / "mesh.npz")
    except (OSError, ValueError, KeyError):
        return None
    b.key, b.cached = key, True
    return b


def cache_put(key: str, rec: dict, build: MeshBuild) -> bool:
    """Atomic write (tmp folder then rename). False when the cache root is not writable (W530)."""
    d = _cache_dir(key)
    if d.exists():
        return True
    tmp = d.with_name(d.name + f".tmp-{os.getpid()}")
    try:
        tmp.mkdir(parents=True, exist_ok=True)
        build.save_npz(tmp / "mesh.npz")
        (tmp / "meta.json").write_text(json.dumps({"record": rec, "created": time.time(),
                                                   "bytes": (tmp / "mesh.npz").stat().st_size}, indent=1))
        os.replace(tmp, d)
        return True
    except OSError:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)
        return d.exists()


# --------------------------------------------------------------------------- build


CLEANED = 2                                              # goes up when cleaned() works differently, so that kept meshes are made again


def cleaned(b: MeshBuild, clean: dict) -> None:
    """mesh(hidden="drop", lighter=METRES, keep=[...]): takes away faces that nobody can see and triangles that nobody needs, before the atlas is made, so that they take no place in it."""
    from patina.mesh import lean
    from patina.mesh.report import unseen

    a = b.arrays
    P, N, T, part, mat = a["position"], a["normal"], a["triangles"].astype(np.int64), a["tri_part"], a["tri_material"]
    stay, before = np.isin(part, [b.parts.index(k) for k in clean["keep"]]), len(T)
    if clean["hidden"]:
        on = stay | ~unseen(P, T)
        T, part, mat, stay = T[on], part[on], mat[on], stay[on]
    if clean["lighter"] and not lean.ready():
        b.warnings.append(("W424", "mesh(lighter=...) needs meshoptimizer, which is not there; all triangles stay"))
    elif clean["lighter"]:
        out = []
        for i in np.unique(np.stack([part, mat], 1), axis=0):
            m = (part == i[0]) & (mat == i[1])
            F = T[m]
            if not stay[m].any():
                used, F = np.unique(F, return_inverse=True)
                F = used[lean.careful(P[used], N[used], F.reshape(-1, 3), clean["lighter"])]
            out.append((F, np.full(len(F), i[0], part.dtype), np.full(len(F), i[1], mat.dtype)))
        T, part, mat = (np.concatenate(x) for x in zip(*out))
    used, T = np.unique(T, return_inverse=True)
    a |= {"position": P[used], "normal": N[used], "triangles": T.reshape(-1, 3).astype(np.uint32), "tri_part": part, "tri_material": mat}
    b.header = dict(b.header, counts=dict(b.header.get("counts", {}), V=len(used), T=len(part)))
    b.stats["cleaned"] = {"triangles_before": before, "triangles": len(part)}


def build_record(record: dict, *, worker: Worker | None = None, use_cache: bool = True,
                 allow_blender_version: bool = False) -> MeshBuild:
    """Build one mesh record. With ``worker`` it is used (warm); else a worker is started and stopped (cold).
    Raises WorkerError."""
    key = rec = None
    if record.get("clean"):
        record = dict(record, clean=dict(record["clean"], version=CLEANED))
    t0 = time.perf_counter()
    if use_cache:
        try:
            key, rec = mesh_key(record, blender_version_string(worker.blender if worker else None))
        except (OSError, subprocess.SubprocessError):
            key = None
        if key:
            hit = cache_get(key, rec)
            if hit is not None:
                hit.ms = (time.perf_counter() - t0) * 1000
                return hit
    own = worker is None
    w = worker or Worker(allow_blender_version=allow_blender_version)
    try:
        resp = w.call("build", {k: v for k, v in record.items() if k != "clean"}, job=new_job_id("build"))
        arrays = w.load_arrays(resp)
    finally:
        if own:
            w.close()
    res = resp["result"]
    b = MeshBuild(arrays, res["mesh"], res["stats"], key=key, ms=(time.perf_counter() - t0) * 1000)
    if record.get("clean"):
        cleaned(b, record["clean"])
        b.ms = (time.perf_counter() - t0) * 1000
    if use_cache and key:
        if b.header.get("blender") != rec["tool"]["blender"]:
            return b          # binary changed under us: do not store under the wrong key
        if not cache_put(key, rec, b):
            b.warnings.append(("W530", f"the disk cache at {cache_root()} is not writable; meshes are rebuilt "
                                       "every time"))
    return b


__all__ = ["MeshBuild", "WorkerError", "build_record", "load_npz", "FROZEN_ARRAYS", "TRIANGLE_BUDGET"]
