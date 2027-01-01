"""Runs a shape file (Python with a ``build()``) and says what went wrong in it, with the line."""

from __future__ import annotations

import linecache
import sys
import time
import traceback
from pathlib import Path

from patina.core.diagnostics import Diagnostic, missing_file_hint
from patina.shape import lines as L
from patina.shape.model import FOLDER, Model
from patina.shape.net import Part, ShapeError


class ShapeFailed(RuntimeError):
    def __init__(self, *diagnostics: Diagnostic):
        super().__init__(diagnostics[0].message)
        self.diagnostics = list(diagnostics)


def is_shape(path) -> bool:
    return str(path).endswith(".py")


def _line(e: BaseException, folder: Path) -> tuple[str | None, int | None]:
    """The deepest line of the person's own files that led to the error."""
    out = None, None
    for f in traceback.extract_tb(e.__traceback__):
        p = Path(f.filename)
        if p.is_absolute() and folder in p.resolve().parents and "site-packages" not in p.parts and Path(__file__).parent not in p.parents:
            out = str(p), f.lineno
    return out


def load(path, only: tuple[str, ...] | None = None) -> Model:
    """The model that build() gives back. only: just the parts with these names (or that start with NAME_)."""
    file = Path(path).resolve()
    if not file.is_file():
        raise ShapeFailed(Diagnostic("E601", f"no such file: {path}", missing_file_hint(str(path)), str(path)))
    try:
        text = file.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as e:
        raise ShapeFailed(Diagnostic("E100", f"the file is not UTF-8 text (byte {e.start})", "save it as UTF-8", str(path))) from None
    try:
        code = compile(text, str(file), "exec", dont_inherit=True)
    except SyntaxError as e:
        raise ShapeFailed(Diagnostic("E100", f"line {e.lineno}: {e.msg}" + (f": {e.text.strip()}" if e.text else ""), None, str(path))) from None
    linecache.checkcache()
    before, t = set(sys.modules), time.perf_counter()
    FOLDER.append(file.parent)
    sys.path.insert(0, str(file.parent))
    L.detail()
    try:
        space = {"__name__": "__shape__", "__file__": str(file), "__builtins__": __builtins__}
        exec(code, space)                                # noqa: S102 — a shape is a program of the person who runs it (patina guide shape)
        fn = space.get("build")
        if not callable(fn):
            raise ShapeFailed(Diagnostic("E440", "the file has no build()", "from patina.shape import *; def build(): m = Model(); m.add(\"name\", part); return m", str(path)))
        Model.wanted = only
        m = fn()
        if isinstance(m, Part):
            part, m = m, Model()
            m.add(file.stem, part)
        if not isinstance(m, Model):
            raise ShapeFailed(Diagnostic("E440", f"build() gave back {'nothing' if m is None else 'a ' + type(m).__name__}, not a Model", "end build() with: return m", str(path)))
        if not any(x.part.triangles for x in m.parts):
            if only:
                raise ShapeFailed(Diagnostic("E401", f"no part is called {', '.join(only)}", "parts: " + ", ".join(m.asked), str(path)))
            raise ShapeFailed(Diagnostic("E440", "the model has no parts", 'm.add("name", part)', str(path)))
        m.tidy()
        m.name = m.name or file.stem
        m.seconds = time.perf_counter() - t
        m.space = space                                  # the other names of the file: joints and poses, for patina motion
        return m
    except ShapeFailed:
        raise
    except Exception as e:
        f, n = _line(e, file.parent)
        where = f"{Path(f).name + ', ' if f and Path(f) != file else ''}line {n}: " if n else ""
        src = linecache.getline(f, n).strip() if n else ""
        if isinstance(e, ShapeError):
            raise ShapeFailed(Diagnostic("E441", where + str(e), src or None, str(path))) from None
        raise ShapeFailed(Diagnostic("E442", f"{where}{type(e).__name__}: {e}", src or None, str(path), data={"traceback": "".join(traceback.format_exception(e)[-6:])})) from None
    finally:
        Model.wanted = None
        sys.path.remove(str(file.parent))
        FOLDER.pop()
        L.detail()
        for k in set(sys.modules) - before:              # helper files beside it are read anew next time
            if (f := getattr(sys.modules[k], "__file__", None)) and file.parent in Path(f).parents and "site-packages" not in f:
                del sys.modules[k]


__all__ = ["ShapeFailed", "is_shape", "load"]
