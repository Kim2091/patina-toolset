"""From the ``model`` record of a recipe to triangles and pictures.

A record is ``{"parts": [{"op": "chain_link", "args": {...}, "places": [[4 x 4 matrix], ...], "name": "fence"}, ...], "looks": {"fence_wire": "/path/my.pat"}}``.
All parts with the same look become one mesh, so a model has as many materials as it has looks. What a builder makes is kept on disk
(``patina cache`` folder, v1/model), because plants take a while.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

from patina.model import looks as looks_
from patina.model.registry import Piece, builders
from patina.model.surface import PLACES, places

REMEMBERED = 600 << 20                                   # bytes of pictures in memory
KEEP_BYTES = 1 << 30                                     # of built parts on disk, and as much of pictures; the oldest go first


@dataclass
class Mesh:
    look: str                                            # name in patina.model.looks
    tell: dict
    P: np.ndarray                                        # metres, +Z up
    N: np.ndarray
    UV: np.ndarray                                       # repeats of the picture, v down
    T: np.ndarray
    C: np.ndarray                                        # tint, 1 = none
    W: np.ndarray                                        # sway, 0 = none
    file: Path                                           # the recipe of its picture
    parts: list[tuple[str, int, int]] = field(default_factory=list)              # (name, first triangle, end)
    kind: looks_.Look | None = None                      # a look that this model brings along, and that is not in LOOKS
    skin: object = None                                  # patina.shape.skin.Skin: a picture made for this very mesh, UV runs over it once

    @property
    def about(self) -> looks_.Look:
        return self.kind or looks_.LOOKS[self.look]

    @property
    def name(self) -> str:
        return self.look if self.kind or self.file == self.about.file else self.file.stem


@dataclass
class Model:
    meshes: list[Mesh]
    ms: float = 0.0
    cached: bool = False

    @property
    def lo(self) -> np.ndarray:
        return np.min([m.P.min(0) for m in self.meshes], 0)

    @property
    def hi(self) -> np.ndarray:
        return np.max([m.P.max(0) for m in self.meshes], 0)

    @property
    def triangles(self) -> int:
        return sum(len(m.T) for m in self.meshes)

    def summary(self) -> dict:
        r = lambda v: [round(float(x), 3) for x in v]  # noqa: E731
        return {"triangles": self.triangles, "corners": sum(len(m.P) for m in self.meshes), "looks": {m.name: len(m.T) for m in self.meshes},
                "size_m": r(self.hi - self.lo), "lowest_m": round(float(self.lo[2]), 3)}


@lru_cache(1)
def _sources() -> str:
    """Changes when any builder changes: what was built with the old ones is built again."""
    h = hashlib.sha256()
    for f in sorted(Path(__file__).parent.glob("*.py")):
        if f.name not in ("view.py", "export.py", "check.py", "cli_model.py"):
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _folder() -> Path:
    from patina.mesh.client import cache_root

    return cache_root() / "v1" / "model"


_FIELDS = ("P", "N", "UV", "T", "C", "W")


def _keep(file: Path, pieces: list[Piece]) -> None:
    data = {"head": np.array(json.dumps([[p.look, p.name, p.tell] for p in pieces]))}
    for i, p in enumerate(pieces):
        data |= {f"{i}{k}": getattr(p, k) for k in _FIELDS if getattr(p, k) is not None}
    _store(file, data)


def _store(file: Path, data: dict, most: int = KEEP_BYTES) -> None:
    """Keeps it, and drops the oldest ones when there are too many."""
    tmp = file.with_name(f".{file.stem}.{os.getpid()}.npz")
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        np.savez(tmp, **data)
        os.replace(tmp, file)
        old = sorted(file.parent.glob("*.npz"), key=lambda f: f.stat().st_mtime, reverse=True)
        size = 0
        for f in old:
            size += f.stat().st_size
            if size > most and f != file:
                f.unlink(missing_ok=True)
    except OSError:                                      # a full or read-only disk only costs the time to build it again
        tmp.unlink(missing_ok=True)


def _kept(file: Path) -> list[Piece] | None:
    try:
        with np.load(file, allow_pickle=False) as z:
            head = json.loads(str(z["head"]))
            out = [Piece(look, *(z[f"{i}{k}"] if f"{i}{k}" in z else None for k in _FIELDS), name=name, tell=tell) for i, (look, name, tell) in enumerate(head)]
        os.utime(file)
        return out
    except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile, zlib.error):
        return None


def tidy(p: Piece) -> Piece:
    """float32, no triangle without area."""
    a, b, c = (p.P[p.T[:, i]] for i in range(3))
    ok = np.linalg.norm(np.cross(b - a, c - a), axis=1) > 1e-13
    f = lambda x: None if x is None else np.asarray(x, np.float32)  # noqa: E731
    return Piece(p.look, f(p.P), f(p.N), f(p.UV), np.asarray(p.T[ok], np.uint32), f(p.C), f(p.W), p.name, {k: v for k, v in p.tell.items()})


def make(op: str, args: dict, use_cache: bool = True) -> tuple[list[Piece], bool]:
    """(what the builder makes, was it kept from before)"""
    key = hashlib.sha256(json.dumps([_sources(), op, args], sort_keys=True).encode()).hexdigest()[:32]
    file = _folder() / f"{op}-{key}.npz"
    if use_cache and (got := _kept(file)) is not None:
        return got, True
    pieces = [tidy(p) for p in builders()[op].fn(**args)]
    if use_cache:
        _keep(file, pieces)
    return pieces, False


def build(record: dict, use_cache: bool = True) -> Model:
    t0, groups, cached = time.perf_counter(), {}, True
    for part in record["parts"]:
        pieces, kept = make(part["op"], part["args"], use_cache)
        cached &= kept
        for p in pieces:
            g = groups.setdefault((p.look, json.dumps(p.tell, sort_keys=True)), [])
            for M in part.get("places") or [np.eye(4)]:
                M = np.asarray(M, float)
                R = M[:3, :3]
                N = p.N @ np.linalg.inv(R)
                g.append((part.get("name") or part["op"], p.P @ R.T + M[:3, 3], N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12), p.UV,
                          p.T if np.linalg.det(R) > 0 else p.T[:, ::-1], np.ones((len(p.P), 3)) if p.C is None else p.C, np.zeros(len(p.P)) if p.W is None else p.W))
    out = []
    for (look, tell), g in groups.items():
        first = np.cumsum([0] + [len(x[1]) for x in g])
        ends = np.cumsum([0] + [len(x[4]) for x in g])
        cat = lambda i, g=g: np.concatenate([x[i] for x in g]).astype(np.float32)  # noqa: E731
        out.append(Mesh(look, json.loads(tell), cat(1), cat(2), cat(3), np.concatenate([x[4].astype(np.uint32) + np.uint32(o) for x, o in zip(g, first)]), cat(5), cat(6),
                        Path(record.get("looks", {}).get(look) or looks_.LOOKS[look].file), [(x[0], int(a), int(b)) for x, a, b in zip(g, ends, ends[1:])]))
    return Model(out, (time.perf_counter() - t0) * 1000, cached)


# ------------------------------------------------------------------ pictures


class LookError(RuntimeError):
    pass


def recipe(mesh: Mesh) -> dict:
    """The compiled recipe of a mesh's picture, with the values its builder gives it."""
    from patina.core.diagnostics import format_text
    from patina.lang import compile_recipe

    k = mesh.about
    if k.plain:                                          # also of a look that came with an original: its pictures are not a recipe, see brought()
        (r, g, b), rough, metal = k.plain
        return compile_recipe(plain_recipe((r, g, b), rough, metal, k.glow), mesh.look, require_material=True).ir
    text = mesh.file.read_text(encoding="utf-8")
    for k, v in mesh.tell.items():
        text, n = re.subn(rf"(?m)^{re.escape(k)}\s*=\s*[^\s#]+", f"{k} = {v}", text)
        if not n:
            raise LookError(f"{mesh.file}: a picture for {mesh.look} must set `{k}` at the start of a line, the model sets it to {v}")
    res = compile_recipe(text, str(mesh.file), require_material=True, base=mesh.file.parent)
    if not res.ok:
        raise LookError(f"{mesh.file} has mistakes:\n" + format_text(d for d in res.diagnostics if d.is_error))
    return res.ir


def plain_recipe(colour, rough: float, metal: float, glow: float = 0.0) -> str:
    """The .pat text of a material that is the same everywhere. colour: linear."""
    c = f"color({', '.join(f'{min(max(float(x), 0.0), 1.0):.5f}' for x in colour)})"          # color() takes linear numbers
    return f"material(albedo={c}, roughness={rough:.4f}, metallic={metal:.4f}" + (f", emissive={c}" if glow else "") + ")\n"


_PICTURES: dict = {}


def _where(device) -> str:
    """For a time that is printed: two of them only compare when they come from the same."""
    from patina.mesh.rays import Rays

    return "processor" if Rays.of(device).device.adapter.info.get("adapter_type") == "CPU" else "graphics card"


def picture_key(mesh: Mesh, size: int) -> tuple:
    """Changes with everything that changes the mesh's picture."""
    k = mesh.about
    if mesh.skin is not None:
        n = min(size, mesh.skin.pixels)
        return "skin", mesh.skin.key, n, mesh.skin.draft, mesh.skin.seen[0] if mesh.skin.seen and mesh.skin.fine(n) > mesh.skin.WINDOW else None        # fine: from where that size on, only what shows is measured
    if k.brought:
        return "brought", id(k.image), id(k.maps), k.plain, size
    if k.plain:
        return "plain", k.plain
    st = mesh.file.stat()
    return str(mesh.file), st.st_mtime_ns, st.st_size, json.dumps(mesh.tell, sort_keys=True), size, k.surface is not None


@lru_cache(2)
def _nodes(skin: bool = False) -> str:
    """Changes when a node or the evaluator changes; skin: or anything that measures a shape or says what of it shows."""
    h, top = hashlib.sha256(), Path(__file__).parents[1]
    more = [*(top / "mesh").rglob("*.*"), *(top / "shape").glob("*.*"), Path(__file__), Path(__file__).with_name("view.py")] if skin else []
    for f in sorted([*(top / "core").rglob("*.py"), *(top / "tex").rglob("*.*"), *(top / "lang").glob("*.py"), *more]):
        if f.suffix in (".py", ".wgsl"):
            h.update(f.read_bytes())
    return h.hexdigest()[:16]


def _picture_file(mesh: Mesh, size: int) -> Path | None:
    """Where the picture is kept on disk: that of a skin, and those of Patina's own looks. Another recipe may use files that change."""
    if mesh.skin is not None:
        what = [_nodes(True), *picture_key(mesh, size)]
        return _folder().with_name("skin-pictures") / f"{hashlib.sha256(json.dumps(what).encode()).hexdigest()[:32]}.npz"             # large: they have a folder of their own
    if size > 1024 or mesh.about.plain or mesh.about.brought or mesh.file.parent != looks_.FOLDER:
        return None
    key = hashlib.sha256(json.dumps([_nodes(), mesh.file.read_text(encoding="utf-8"), mesh.tell], sort_keys=True).encode()).hexdigest()[:24]
    return _folder() / "pictures" / f"{mesh.file.stem}-{size}-{key}.npz"


def measured(model: Model, sizes: list[int], device=None, pictures: bool = True) -> None:
    """Measures the shape for all its worn stuffs together, which is much quicker than one after the other. pictures=False: also for those whose picture is there."""
    todo = [(m, n) for m, n in zip(model.meshes, sizes) if m.skin is not None and not (pictures and ready(m, n))]
    if len(todo) > 1:
        from patina.shape.skin import measure_all

        if len(todo) > 4:
            print(f"{len(todo)} worn stuffs get their pictures; they are kept, only what changes is made again", file=sys.stderr, flush=True)
        measure_all([(m.skin, m.skin.fine(n)) for m, n in todo], device)


def ready(mesh: Mesh, size: int) -> bool:
    """Is its picture there without making it?"""
    f = None if picture_key(mesh, size) in _PICTURES else _picture_file(mesh, size)
    return f.exists() if f else picture_key(mesh, size) in _PICTURES


def pictures(mesh: Mesh, size: int, device=None) -> dict[str, np.ndarray]:
    """albedo (linear), normal (y down), roughness, metallic as half floats, for a worn one also coat, relief (millimetres, below 0 = beside the shape) and, where the recipe says them, the places of patina.model.surface, for one that came with an original and shines also emissive (linear); the last ones are remembered, those of skins and of Patina's own looks also on disk."""
    from patina.core.evaluator import get_evaluator

    if mesh.skin is None and (mesh.about.plain or mesh.about.brought):
        return {n: np.asarray(a, np.float16) for n, a in (brought(mesh.about, size) if mesh.about.brought else _simple(mesh.about)).items()}
    key, names = picture_key(mesh, size), ("albedo", "normal", "roughness", "metallic")
    if key not in _PICTURES:
        file, got = _picture_file(mesh, size), None
        if file is not None and file.exists():
            try:
                with np.load(file, allow_pickle=False) as z:
                    got = {k: z[k] for k in z.files}
                os.utime(file)
            except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile, zlib.error):
                got = None
        if got is None and mesh.skin is not None:
            t = time.perf_counter()
            F = mesh.skin.evaluate(size, device).fields
            if time.perf_counter() - t > 3:
                print(f"picture of {mesh.name}, {size} px: {time.perf_counter() - t:.0f} s on the {_where(device)}", file=sys.stderr, flush=True)
            got = {k: np.asarray(F[k][..., :3] if np.ndim(F[k]) == 3 else F[k], np.float16) for k in (*names, *(k for k in ("coat", *PLACES, "geometry_tangent") if k in F))}
            if mesh.skin.relief is not None:
                got["relief"], mesh.skin.relief = mesh.skin.relief, None
            del F
            _store(file, got)
        if got is None:
            ev, _ = get_evaluator(device)
            ir = recipe(mesh)
            names = (*names, *(places(ir["names"]) if mesh.about.surface is not None else []))
            F = ev.evaluate(ir, size=(size, size), outputs=[*ir["outputs"], *names[4:]] if names[4:] else None).fields
            got = {k: np.asarray(F[k], np.float16) for k in names}
            if file is not None:
                _store(file, got)
        weigh = lambda p: sum(a.nbytes for a in p.values())  # noqa: E731
        while _PICTURES and (len(_PICTURES) >= 24 or weigh(got) + sum(map(weigh, _PICTURES.values())) > REMEMBERED):
            _PICTURES.pop(next(iter(_PICTURES)))
        _PICTURES[key] = got
    return _PICTURES[key]


def _simple(k: looks_.Look) -> dict[str, np.ndarray]:
    """The pictures of a plain colour."""
    colour, rough, metal = k.plain
    full = lambda v, n=4: np.broadcast_to(np.asarray(v, np.float32), (n, n, *np.shape(v))).copy()  # noqa: E731
    return {"albedo": full([*colour, 1]), "normal": full([0, 0, 1, 0]), "roughness": full(rough), "metallic": full(metal)}


def _linear(a) -> np.ndarray:
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def brought(k: looks_.Look, size: int) -> dict[str, np.ndarray]:
    """The pictures that came with an original mesh, all square and equally large (no larger than size, nor than they are): albedo and emissive linear, normal with y down, roughness, metallic."""
    from PIL import Image

    m, (colour, rough, metal) = k.maps or {}, k.plain or ((1.0, 1.0, 1.0), 0.6, 0.0)
    big = max(max(np.shape(a)[:2]) for a in (k.image, *m.values()) if np.ndim(a) >= 2)
    n = max(16, min(size, 2 ** int(np.ceil(np.log2(big)))))

    def fit(a) -> np.ndarray:
        """0 to 1, (n, n, channels)"""
        a = np.asarray(a, np.uint8)
        a = a[..., None] if a.ndim == 2 else a[..., :3]
        if a.shape[:2] == (n, n):
            return a.astype(np.float32) / 255
        how = Image.Resampling.LANCZOS if min(a.shape[:2]) > 1 else Image.Resampling.NEAREST
        return np.clip(np.stack([np.asarray(Image.fromarray(a[..., i].astype(np.float32), "F").resize((n, n), how)) for i in range(a.shape[2])], 2) / 255, 0, 1)

    flat = np.ones((n, n, 1), np.float32)
    c = np.asarray(colour, np.float32) * (flat if k.image is None else _linear(fit(k.image)))
    out = {"albedo": np.concatenate([c, flat], 2), "roughness": (rough * fit(m["roughness"]) if "roughness" in m else rough * flat)[..., 0], "metallic": (metal * fit(m["metallic"]) if "metallic" in m else metal * flat)[..., 0],
           "normal": flat * np.array([0, 0, 1, 0], np.float32)}
    if "normal" in m:
        N = fit(m["normal"]) * 2 - 1
        N[np.abs(N) < 0.6 / 127.5] = 0                   # 8 bits have no middle: 127 and 128 both mean flat
        N = N * [m.get("bumps", 1.0), -m.get("bumps", 1.0), 1]
        N[..., 2] = np.maximum(N[..., 2], 1e-3)
        out["normal"][..., :3] = N / np.linalg.norm(N, axis=2, keepdims=True)
    if "emissive" in m:
        out["emissive"] = np.concatenate([_linear(fit(m["emissive"])) * np.asarray(m.get("shine", (1, 1, 1)), np.float32), flat], 2)
    return {i: a.astype(np.float32) for i, a in out.items()}


__all__ = ["LookError", "Mesh", "Model", "brought", "build", "make", "measured", "picture_key", "plain_recipe", "pictures", "ready", "recipe"]
