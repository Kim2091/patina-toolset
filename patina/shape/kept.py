"""Slow steps are remembered on disk: a step whose part, line and numbers are the same as before is not worked out again. So a file with fifty pressed lines opens in
seconds, and only what was changed, and what comes after it, takes time."""

from __future__ import annotations

import functools
import hashlib
import time
import zipfile
import zlib
from pathlib import Path

import numpy as np

from patina.shape import lines as L
from patina.shape.net import Net, Part, Place

ON, SLOW = [True], 0.03                                  # seconds: quicker steps are not worth a file
RUNS = {"kept": 0, "made": 0}
TELL, LONG = [None], 3.0                                 # told of each step that takes longer than this many seconds: (its name, seconds)


@functools.lru_cache(1)
def _sources() -> bytes:
    h = hashlib.sha256()
    for f in ("net", "lines", "ground", "press", "lighter", "sheet", "kept", "tidy", "fuse", "cross", "remesh", "mend", "solids", "hit", "../mesh/lean"):
        h.update((Path(__file__).parent / (f + ".py")).read_bytes())
    return h.digest()


class _Other(Exception):
    """Something that cannot be told apart from another one, such as a function."""


def _feed(h, x) -> None:
    if x is None or isinstance(x, (bool, int, float, str, np.generic)):
        h.update(f"{type(x).__name__}:{x!r};".encode())
    elif isinstance(x, np.ndarray):
        h.update(f"{x.dtype}{x.shape}".encode() + np.ascontiguousarray(x).tobytes())
    elif isinstance(x, Part):
        h.update(name(x))
    elif isinstance(x, (list, tuple)):
        h.update(f"[{len(x)}".encode())
        for y in x:
            _feed(h, y)
    elif isinstance(x, dict):
        for k in sorted(x):
            _feed(h, k)
            _feed(h, x[k])
    elif isinstance(x, Place):
        _feed(h, x.matrix)
    elif hasattr(x, "told"):                             # a ground, a cage: what they were made from
        _feed(h, x.told())
    else:
        raise _Other


def _fed(h, args, more) -> bool:
    try:
        _feed(h, args)
        _feed(h, more)
    except _Other:
        return False
    return True


def name(p: Part) -> bytes:
    """The same for parts with the same triangles."""
    k = getattr(p, "_name", None)
    if k is None:
        h = hashlib.sha256()
        for n in p.nets:
            _feed(h, [n.P, n.N, n.T, n.UV, n.stuff, n.C])
        k = p._name = h.digest()
    return k


def _data(p: Part, i: int) -> dict:
    d = {f"{i}s": np.array([n.stuff for n in p.nets], dtype=str)}
    for j, n in enumerate(p.nets):
        d |= {f"{i}_{j}{k}": getattr(n, k) for k in ("P", "N", "T", "UV", "C") if getattr(n, k) is not None}
    return d


def kept(fn):
    """For functions that give a part, or a tuple of parts, and nothing else."""
    def place(args, more) -> Path | None:                # where it is kept; None: it cannot be
        h = hashlib.sha256(_sources() + fn.__name__.encode() + repr(L.tolerance()).encode())
        if not ON[0] or not _fed(h, args, more):
            return None
        from patina.model import build as B

        return B._folder().with_name("shape") / f"{fn.__name__}-{h.hexdigest()[:32]}.npz"

    @functools.wraps(fn)
    def run(*args, **more):
        file = place(args, more)
        if file is None:
            return fn(*args, **more)
        try:
            with np.load(file, allow_pickle=False) as z:
                out = []
                for i in range(int(z["n"])):
                    p = Part([Net(*(z[f"{i}_{j}{k}"] for k in ("P", "N", "T")), z[f"{i}_{j}UV"] if f"{i}_{j}UV" in z else None, str(s), z[f"{i}_{j}C"] if f"{i}_{j}C" in z else None)
                              for j, s in enumerate(z[f"{i}s"])])
                    out.append(p)
                extra, many = {k[1:]: z[k] for k in z.files if k[0] == "+"}, "many" in z
            file.touch()
            RUNS["kept"] += 1
            return run.remade(out, extra) if extra else tuple(out) if many else out[0]
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile, zlib.error):
            pass
        t = time.perf_counter()
        r = fn(*args, **more)
        RUNS["made"] += 1
        took = time.perf_counter() - t
        if TELL[0] and took > LONG:
            TELL[0](fn.__name__, took)
        if took > SLOW:
            parts = r if isinstance(r, tuple) else (r,)
            d = {"n": np.array(len(parts))} | ({"many": np.array(1)} if isinstance(r, tuple) else {})
            for i, p in enumerate(parts):
                d |= _data(p, i)
            if hasattr(r, "extra"):
                d |= {"+" + k: v for k, v in r.extra().items()}
            from patina.model import build as B

            B._store(file, d)
        return r
    run.remade = None
    run.known = lambda *args, **more: (file := place(args, more)) is not None and file.exists()
    return run


__all__ = ["LONG", "ON", "RUNS", "TELL", "kept", "name"]
