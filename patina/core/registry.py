"""Node registry: declarations, generated WGSL prelude, uniform layout, bindings.

docs/internals.md section 2 is the specification; this module is its implementation.

Declaring a node (one module per node under ``patina/tex/nodes/``)::

    from patina.core.registry import node, Gray, Int, Seed

    @node(
        "perlin", category="noise", version=1,
        outputs={"out": Gray}, default_output="out",
        params={"freq": Int(1, 256, default=8, doc="cells per tile"), "seed": Seed()},
        tileable=True, res_stable=True,
        wgsl="noise/perlin.wgsl", entry="main",
        reference="patina.tex.reference.perlin:perlin",
        ranges={"out": (0.0, 1.0)},
        doc="Periodic gradient noise on an integer lattice.",
    )
    def perlin(ctx, freq, seed): ...

Public API used by the language side and the evaluator:

- ``get_registry() -> Registry`` (loads every module in ``patina.tex.nodes`` once)
- ``Registry.lookup(name) -> NodeDecl | None``, ``Registry.names() -> list[str]``
- ``NodeDecl`` with ``name, category, version, params`` (tuple of ``Param`` in
  declaration order, each with ``name, type, default, min, max, choices, doc``),
  ``inputs``, ``optional_inputs``, ``outputs`` (name -> ``FieldType``, a ``str``
  subclass equal to ``"Gray"``, ``"Color"``, ...), ``default_output``,
  ``tileable``, ``res_stable``, ``doc``.

Multi-pass nodes (separable blur, decimation, JFA) declare ``kernel(...)``
objects and a ``passes=`` function that records dispatches on a ``PassPlan``;
see ``patina/tex/nodes/blur.py`` and ``docs/CONTRIBUTING-NODES.md``.
"""

from __future__ import annotations

import hashlib
import importlib
import itertools
import math
import pkgutil
import re
import struct
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable

import numpy as np

from patina.core import uniforms

WGSL_DIR = Path(__file__).resolve().parent.parent / "tex" / "wgsl"
WORKGROUP = 8  # internals 2.2: 8 x 8 for every 2D node

CATEGORIES = (
    "noise", "pattern", "shape", "filter", "tone", "colour", "height", "distance",
    "id", "math", "stack", "mesh",
)

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")


class RegistryError(ValueError):
    """A node declaration breaks internals section 2."""


class AtlasUnsupported(RegistryError):
    """A node cannot run in an atlas material (``wrap=False``): E303 (internals 8.1)."""

    code = "E303"

    def __init__(self, message: str, hint: str | None = None):
        super().__init__(message)
        self.hint = hint


# --------------------------------------------------------------------------
# Field types (internals 1.3 / 3.1)


class FieldType(str):
    """A field type. Compares equal to its name (``Gray == "Gray"``)."""

    format: str
    sample_type: str     # bind group layout sample type for inputs
    wgsl_sampled: str    # WGSL type of an input binding
    channels: int        # channels in the numpy array (internals 3.4)
    bytes_per_texel: int
    numpy_dtype: str

    def __new__(cls, name, fmt, sample_type, wgsl_sampled, channels, bpt, dtype):
        obj = super().__new__(cls, name)
        obj.format = fmt
        obj.sample_type = sample_type
        obj.wgsl_sampled = wgsl_sampled
        obj.channels = channels
        obj.bytes_per_texel = bpt
        obj.numpy_dtype = dtype
        return obj

    @property
    def name(self) -> str:
        return str(self)


Gray = FieldType("Gray", "r32float", "unfilterable-float", "texture_2d<f32>", 1, 4, "float32")
Color = FieldType("Color", "rgba32float", "unfilterable-float", "texture_2d<f32>", 4, 16, "float32")
Vec2 = FieldType("Vec2", "rg32float", "unfilterable-float", "texture_2d<f32>", 2, 8, "float32")
Vec3 = FieldType("Vec3", "rgba32float", "unfilterable-float", "texture_2d<f32>", 4, 16, "float32")
Id = FieldType("Id", "r32uint", "uint", "texture_2d<u32>", 1, 4, "uint32")

FIELD_TYPES = {t.name: t for t in (Gray, Color, Vec2, Vec3, Id)}


def field_type(t) -> FieldType:
    if isinstance(t, FieldType):
        return t
    try:
        return FIELD_TYPES[str(t)]
    except KeyError:
        raise RegistryError(f"unknown field type {t!r}; use one of {list(FIELD_TYPES)}") from None


# --------------------------------------------------------------------------
# Polymorphic field types (internals 2.5)


class FieldUnion(str):
    """An input type that accepts several field types (``GrayOrColor``).

    The node is specialised per resolved input type (``NodeDecl.specialise``):
    every specialisation has concrete types, its own generated prelude and its
    own pipeline. Compares equal to its name, like ``FieldType``.
    """

    members: tuple[FieldType, ...]

    def __new__(cls, name, members):
        obj = super().__new__(cls, name)
        obj.members = tuple(field_type(m) for m in members)
        return obj

    @property
    def name(self) -> str:
        return str(self)

    def accepts(self, t) -> bool:
        return str(t) in {m.name for m in self.members}


GrayOrColor = FieldUnion("GrayOrColor", (Gray, Color))
Numeric = FieldUnion("Numeric", (Gray, Color, Vec2, Vec3))
# An id input that also takes the Gray ids of worley (u01 of a hash, 24-bit steps). The
# specialised prelude gives key_<input>(p) -> u32 for either member (Kernel.poly_helpers).
GrayOrId = FieldUnion("GrayOrId", (Gray, Id))
FIELD_UNIONS = {u.name: u for u in (GrayOrColor, Numeric, GrayOrId)}


class Like(str):
    """An output type: the type of the named input(s), resolved per node instance.

    With several inputs the widest wins: a Gray input broadcasts to any other
    type (``Like("a", "b")`` with Gray and Color is Color); two different
    non-Gray types (Color and Vec2) do not combine. Unbound optional inputs are
    ignored.
    """

    inputs: tuple[str, ...]

    def __new__(cls, *inputs: str):
        if not inputs:
            raise RegistryError("Like() needs at least one input name")
        obj = super().__new__(cls, f"Like({', '.join(inputs)})")
        obj.inputs = tuple(inputs)
        return obj

    def resolve(self, types: dict) -> FieldType:
        got = [field_type(types[n]) for n in self.inputs if n in types]
        if not got:
            raise RegistryError(f"{self}: none of {list(self.inputs)} is bound")
        return widest(got)


def widest(types) -> FieldType:
    """Gray broadcasts to any type; two different non-Gray types do not combine."""
    types = [field_type(t) for t in types]
    other = {t.name for t in types if t != "Gray"}
    if not other:
        return Gray
    if len(other) == 1:
        return FIELD_TYPES[other.pop()]
    raise RegistryError(f"cannot combine {' and '.join(sorted(other))} in one node")


def decl_type(t, *, output: bool = False):
    """A declared field type: FieldType, FieldUnion, or (outputs only) Like."""
    if isinstance(t, (FieldType, FieldUnion)) or (output and isinstance(t, Like)):
        if isinstance(t, FieldUnion) and output:
            raise RegistryError(f"output type {t} is a union; outputs use Like(\"input\")")
        return t
    if isinstance(t, Like):
        raise RegistryError(f"{t} is only an output type")
    if str(t) in FIELD_UNIONS and not output:
        return FIELD_UNIONS[str(t)]
    return field_type(t)


def is_generic(t) -> bool:
    return isinstance(t, (FieldUnion, Like))


def check_input_type(want, got) -> bool:
    """Does a field of type ``got`` fit an input declared as ``want``?"""
    got = field_type(got)
    if isinstance(want, FieldUnion):
        return want.accepts(got)
    return got.name == field_type(want).name


_BROADCAST = {
    # how fetch_<input>() widens a texel to vec4 (internals 2.5)
    "Gray": "vec4<f32>(v.r, v.r, v.r, 1.0)",
    "Color": "vec4<f32>(v.rgb, 1.0)",
    "Vec2": "vec4<f32>(v.rg, 0.0, 0.0)",
    "Vec3": "vec4<f32>(v.xyz, 0.0)",
}
_STORE = {
    # how store_<output>() normalises a vec4 before textureStore
    "Gray": "gray4(v.r)",
    "Color": "vec4<f32>(v.rgb, 1.0)",
    "Vec2": "vec4<f32>(v.rg, 0.0, 0.0)",
    "Vec3": "vec4<f32>(v.xyz, 0.0)",
}
# channels a node should treat as data, per type (W of Vec3 and A of Color are not data)
CHANNELS = {"Gray": 1, "Color": 3, "Vec2": 2, "Vec3": 3}


# --------------------------------------------------------------------------
# Parameter types (internals 2.1 / 2.3)


def srgb_to_linear(c: float) -> float:
    """Exact sRGB EOTF in float64 (internals 1.2 constants)."""
    c = float(c)
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    if len(h) != 6:
        raise RegistryError(f"colour {h!r}: expected #rrggbb")
    rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(float(struct.unpack("<f", struct.pack("<f", srgb_to_linear(c)))[0]) for c in rgb)


def _need_number(p: "Param", value, where: str) -> None:
    """IR numbers are JSON numbers: no strings, booleans or lists."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RegistryError(f"{p.name}: {where} {value!r} is not a number")


def _need_list(p: "Param", value, where: str, n: int) -> None:
    if not isinstance(value, (list, tuple)) or len(value) != n:
        raise RegistryError(f"{p.name}: {where} {value!r} is not a list of {n} numbers")
    for x in value:
        _need_number(p, x, where)


class Param:
    """Base of every parameter type. ``name`` is set when the node is declared."""

    type: str = ""        # "Float", "Int", ... (the class name, as in internals 2.1)
    wgsl: str = ""        # WGSL member type in the generated Params struct
    is_length = False

    def __init__(self, default=None, doc: str = ""):
        self.name: str = ""
        self.default = default
        self.doc = doc
        self.min = None
        self.max = None
        self.choices: tuple[str, ...] | None = None

    def bind(self, name: str) -> "Param":
        if self.name and self.name != name:
            raise RegistryError(f"parameter object reused for {self.name!r} and {name!r}")
        self.name = name
        self.check(self.default, where="default")
        return self

    # --- validation (the compiler does the user-facing checks; this guards the IR)
    def check(self, value, where="value"):
        return value

    def coerce(self, value):
        """IR value -> canonical Python value (also used for defaults)."""
        return value

    # --- host conversion
    def kernel_value(self, value, ctx: "Context"):
        """IR value -> the value the shader sees (and the numpy reference gets)."""
        return self.coerce(value)

    def pack_value(self, value, ctx: "Context"):
        """IR value -> the value handed to uniforms.pack (numbers or tuples)."""
        return self.kernel_value(value, ctx)

    def describe(self) -> dict:
        d = {"name": self.name, "type": self.type, "default": self.default, "doc": self.doc}
        if self.min is not None:
            d["min"] = self.min
        if self.max is not None:
            d["max"] = self.max
        if self.choices is not None:
            d["choices"] = list(self.choices)
        return d

    def sample(self, rng) -> Any:
        """A random in-range IR value for the range fuzz (numpy Generator)."""
        return self.default

    def __repr__(self):
        return f"{self.type}({self.name!r}, default={self.default!r})"


class Float(Param):
    type = "Float"
    wgsl = "f32"

    def __init__(self, lo: float, hi: float, default: float | None = None, doc: str = ""):
        super().__init__(float(lo if default is None else default), doc)
        self.min, self.max = float(lo), float(hi)
        if not self.min <= self.max:
            raise RegistryError(f"Float range [{lo}, {hi}] is empty")

    def check(self, value, where="value"):
        _need_number(self, value, where)
        v = float(value)
        if not math.isfinite(v) or not self.min <= v <= self.max:
            raise RegistryError(f"{self.name}: {where} {value!r} outside [{self.min}, {self.max}]")
        return v

    def coerce(self, value):
        return float(value)

    def sample(self, rng):
        return float(rng.uniform(self.min, self.max))


class Length(Float):
    """A Float in the wrap-mode length unit (internals 4.3); the shader sees texels."""

    type = "Length"
    is_length = True

    def kernel_value(self, value, ctx):
        return float(value) * ctx.length_scale


class Int(Param):
    type = "Int"
    wgsl = "i32"

    def __init__(self, lo: int, hi: int, default: int | None = None, doc: str = ""):
        super().__init__(int(lo if default is None else default), doc)
        self.min, self.max = int(lo), int(hi)
        if not self.min <= self.max:
            raise RegistryError(f"Int range [{lo}, {hi}] is empty")

    def check(self, value, where="value"):
        _need_number(self, value, where)
        if isinstance(value, float) and not math.isfinite(value) or int(value) != value:
            raise RegistryError(f"{self.name}: {where} {value!r} is not an integer")
        v = int(value)
        if not self.min <= v <= self.max:
            raise RegistryError(f"{self.name}: {where} {value!r} outside [{self.min}, {self.max}]")
        return v

    def coerce(self, value):
        return int(value)

    def sample(self, rng):
        return int(rng.integers(self.min, self.max + 1))


class Seed(Param):
    type = "Seed"
    wgsl = "u32"

    def __init__(self, default: int = 0, doc: str = "random stream of this node"):
        super().__init__(int(default), doc)
        self.min, self.max = 0, 2**32 - 1

    def check(self, value, where="value"):
        _need_number(self, value, where)
        if isinstance(value, float) and not math.isfinite(value):
            raise RegistryError(f"{self.name}: {where} {value!r} is not a u32 seed")
        v = int(value)
        if v != value or not 0 <= v <= 2**32 - 1:
            raise RegistryError(f"{self.name}: {where} {value!r} is not a u32 seed")
        return v

    def coerce(self, value):
        return int(value) & 0xFFFFFFFF

    def sample(self, rng):
        return int(rng.integers(0, 2**32))


class Bool(Param):
    type = "Bool"
    wgsl = "u32"

    def __init__(self, default: bool = False, doc: str = ""):
        super().__init__(bool(default), doc)

    def check(self, value, where="value"):
        if not isinstance(value, bool) and value not in (0, 1):
            raise RegistryError(f"{self.name}: {where} {value!r} is not a bool")
        return bool(value)

    def coerce(self, value):
        return bool(value)

    def pack_value(self, value, ctx):
        return 1 if value else 0

    def sample(self, rng):
        return bool(rng.integers(0, 2))


class Enum(Param):
    type = "Enum"
    wgsl = "u32"

    def __init__(self, *names: str, default: str | None = None, doc: str = ""):
        if not names:
            raise RegistryError("Enum needs at least one name")
        super().__init__(names[0] if default is None else default, doc)
        self.choices = tuple(names)

    def check(self, value, where="value"):
        if value not in self.choices:
            raise RegistryError(f"{self.name}: {where} {value!r} not one of {self.choices}")
        return value

    def coerce(self, value):
        if isinstance(value, int) and not isinstance(value, bool):
            return self.choices[value]
        return str(value)

    def pack_value(self, value, ctx):
        return self.choices.index(self.coerce(value))

    def sample(self, rng):
        return self.choices[int(rng.integers(0, len(self.choices)))]


class Vec2Param(Param):
    type = "Vec2Param"
    wgsl = "vec2<f32>"

    def __init__(self, lo: float, hi: float, default=None, doc: str = ""):
        lo, hi = float(lo), float(hi)
        super().__init__(tuple(float(x) for x in (default if default is not None else (lo, lo))), doc)
        self.min, self.max = lo, hi

    def check(self, value, where="value"):
        _need_list(self, value, where, 2)
        v = tuple(float(x) for x in value)
        if len(v) != 2 or not all(self.min <= x <= self.max and math.isfinite(x) for x in v):
            raise RegistryError(f"{self.name}: {where} {value!r} outside [{self.min}, {self.max}]^2")
        return v

    def coerce(self, value):
        return tuple(float(x) for x in value)

    def sample(self, rng):
        return tuple(float(x) for x in rng.uniform(self.min, self.max, 2))


class Vec3Param(Param):
    """A float triple (a direction or offset in metres). Travels as vec4<f32> (x, y, z, 0): Params
    has no vec3 member (internals 2.3)."""

    type = "Vec3Param"
    wgsl = "vec4<f32>"

    def __init__(self, lo: float, hi: float, default=None, doc: str = ""):
        lo, hi = float(lo), float(hi)
        super().__init__(tuple(float(x) for x in (default if default is not None else (lo, lo, lo))),
                         doc)
        self.min, self.max = lo, hi

    def check(self, value, where="value"):
        _need_list(self, value, where, 3)
        v = tuple(float(x) for x in value)
        if len(v) != 3 or not all(self.min <= x <= self.max and math.isfinite(x) for x in v):
            raise RegistryError(f"{self.name}: {where} {value!r} outside [{self.min}, {self.max}]^3")
        return v

    def coerce(self, value):
        return tuple(float(x) for x in value)

    def kernel_value(self, value, ctx):
        x, y, z = self.coerce(value)
        return (x, y, z, 0.0)

    def sample(self, rng):
        return tuple(float(x) for x in rng.uniform(self.min, self.max, 3))


class IntVec2Param(Param):
    type = "IntVec2Param"
    wgsl = "vec2<i32>"

    def __init__(self, lo: int, hi: int, default=None, doc: str = ""):
        lo, hi = int(lo), int(hi)
        super().__init__(tuple(int(x) for x in (default if default is not None else (lo, lo))), doc)
        self.min, self.max = lo, hi

    def check(self, value, where="value"):
        _need_list(self, value, where, 2)
        if not all(isinstance(x, int) or math.isfinite(x) for x in value):
            raise RegistryError(f"{self.name}: {where} {value!r} is not a pair of whole numbers")
        v = tuple(int(x) for x in value)
        if len(v) != 2 or tuple(value) != v or not all(self.min <= x <= self.max for x in v):
            raise RegistryError(f"{self.name}: {where} {value!r} outside [{self.min}, {self.max}]^2")
        return v

    def coerce(self, value):
        return tuple(int(x) for x in value)

    def sample(self, rng):
        return tuple(int(x) for x in rng.integers(self.min, self.max + 1, 2))


class ColorParam(Param):
    """Linear RGB in the IR; a hex default is sRGB and is converted here."""

    type = "ColorParam"
    wgsl = "vec4<f32>"

    def __init__(self, default="#808080", doc: str = ""):
        if isinstance(default, str):
            default = hex_to_linear(default)
        super().__init__(tuple(float(x) for x in default), doc)

    def check(self, value, where="value"):
        _need_list(self, value, where, 3)
        v = tuple(float(x) for x in value)
        if len(v) != 3 or not all(math.isfinite(x) for x in v):
            raise RegistryError(f"{self.name}: {where} {value!r} is not a linear [r, g, b]")
        return v

    def coerce(self, value):
        return tuple(float(x) for x in value)[:3]

    def kernel_value(self, value, ctx):
        r, g, b = self.coerce(value)
        return (r, g, b, 1.0)

    def sample(self, rng):
        return tuple(float(x) for x in rng.uniform(0.0, 1.0, 3))


class TableParam(Param):
    """A list-valued parameter. It never goes into the uniform struct (``wgsl`` is None):
    the node turns it into its ``table`` (internals 2.3, constant tables)."""

    wgsl = None

    def describe(self) -> dict:
        d = super().describe()
        d["default"] = [list(x) for x in self.default]
        d["min_len"], d["max_len"] = self.min_len, self.max_len
        return d


class Points(TableParam):
    """Control points ``[(x, y), ...]``; x strictly increasing. IR: ``[[x, y], ...]``."""

    type = "Points"

    def __init__(self, default=((0.0, 0.0), (1.0, 1.0)), *, lo: float = 0.0, hi: float = 1.0,
                 min_len: int = 2, max_len: int = 16, doc: str = ""):
        self.min_len, self.max_len = int(min_len), int(max_len)
        super().__init__(tuple((float(x), float(y)) for x, y in default), doc)
        self.min, self.max = float(lo), float(hi)

    def coerce(self, value):
        return tuple((float(p[0]), float(p[1])) for p in value)

    def check(self, value, where="value"):
        try:
            pts = self.coerce(value)
            if any(len(p) != 2 for p in value):
                raise ValueError
        except (TypeError, ValueError, IndexError):
            raise RegistryError(f"{self.name}: {where} {value!r} is not a list of (x, y) pairs") from None
        if not self.min_len <= len(pts) <= self.max_len:
            raise RegistryError(f"{self.name}: {where} has {len(pts)} points; "
                                f"{self.min_len} to {self.max_len} allowed")
        for x, y in pts:
            if not (math.isfinite(x) and math.isfinite(y) and self.min <= x <= self.max
                    and self.min <= y <= self.max):
                raise RegistryError(f"{self.name}: {where} point {(x, y)} outside [{self.min}, {self.max}]")
        if any(b[0] <= a[0] for a, b in zip(pts, pts[1:])):
            raise RegistryError(f"{self.name}: {where} x values must increase strictly")
        return pts

    def sample(self, rng):
        n = int(rng.integers(self.min_len, min(self.max_len, 6) + 1))
        xs = np.sort(rng.choice(np.linspace(self.min, self.max, 41), size=n, replace=False))
        return tuple((float(x), float(y)) for x, y in zip(xs, rng.uniform(self.min, self.max, n)))


class Positions(TableParam):
    """Spots in the tile ``[(x, y), ...]``, fractions of the tile (0..1 each), any order, repeats
    allowed. IR: ``[[x, y], ...]``. Like ``Points`` without the increasing-x rule."""

    type = "Positions"

    def __init__(self, default=((0.5, 0.5),), *, min_len: int = 1, max_len: int = 256, doc: str = ""):
        self.min_len, self.max_len = int(min_len), int(max_len)
        super().__init__(tuple((float(x), float(y)) for x, y in default), doc)
        self.min, self.max = 0.0, 1.0

    def coerce(self, value):
        return tuple((float(p[0]), float(p[1])) for p in value)

    def check(self, value, where="value"):
        try:
            if any(len(p) != 2 for p in value):
                raise ValueError
            pts = self.coerce(value)
        except (TypeError, ValueError, IndexError):
            raise RegistryError(f"{self.name}: {where} {value!r} is not a list of (x, y) pairs") from None
        if not self.min_len <= len(pts) <= self.max_len:
            raise RegistryError(f"{self.name}: {where} has {len(pts)} positions; "
                                f"{self.min_len} to {self.max_len} allowed")
        for x, y in pts:
            if not (math.isfinite(x) and math.isfinite(y) and 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise RegistryError(f"{self.name}: {where} position {(x, y)} outside [0, 1]")
        return pts

    def sample(self, rng):
        n = int(rng.integers(self.min_len, min(self.max_len, 12) + 1))
        return tuple((float(x), float(y)) for x, y in rng.uniform(0.0, 1.0, (n, 2)))


class Cells(TableParam):
    """Cells of a grid ``[(column, row), ...]``: whole numbers from 0, any order, repeats allowed.
    IR: ``[[column, row], ...]``. May be empty (``min_len=0``)."""

    type = "Cells"

    def __init__(self, default=(), *, hi: int = 63, min_len: int = 0, max_len: int = 256, doc: str = ""):
        self.min_len, self.max_len = int(min_len), int(max_len)
        super().__init__(tuple((int(c), int(r)) for c, r in default), doc)
        self.min, self.max = 0, int(hi)

    def coerce(self, value):
        return tuple((int(p[0]), int(p[1])) for p in value)

    def check(self, value, where="value"):
        try:
            if any(len(p) != 2 for p in value) or any(float(c) != int(c) for p in value for c in p):
                raise ValueError
            cells = self.coerce(value)
        except (TypeError, ValueError, IndexError):
            raise RegistryError(f"{self.name}: {where} {value!r} is not a list of (column, row) "
                                "whole-number pairs") from None
        if not self.min_len <= len(cells) <= self.max_len:
            raise RegistryError(f"{self.name}: {where} has {len(cells)} cells; "
                                f"{self.min_len} to {self.max_len} allowed")
        for c, r in cells:
            if not (0 <= c <= self.max and 0 <= r <= self.max):
                raise RegistryError(f"{self.name}: {where} cell {(c, r)} outside 0 to {self.max}")
        return cells

    def sample(self, rng):
        n = int(rng.integers(self.min_len, min(self.max_len, 6) + 1))
        return tuple((int(c), int(r)) for c, r in rng.integers(0, 8, (n, 2)))


class Parts(TableParam):
    """A layout as text, one part per line (``patina/tex/reference/layout.py`` reads it). IR: the text."""

    type = "Parts"

    def __init__(self, default: str, *, doc: str = ""):
        from patina.tex.reference.layout import MAX_PARTS
        self.min_len, self.max_len = 1, MAX_PARTS
        super().__init__(str(default), doc)

    def describe(self) -> dict:
        return {**Param.describe(self), "default": self.default, "min_len": self.min_len, "max_len": self.max_len}

    def coerce(self, value):
        return str(value)

    def check(self, value, where="value"):
        from patina.tex.reference.layout import LayoutError, read
        if not isinstance(value, str):
            raise RegistryError(f"{self.name}: {where} {value!r} is not text, one part per line")
        try:
            read(value)
        except LayoutError as e:
            raise RegistryError(f"{self.name}: {where}, {e}") from None
        return value

    def sample(self, rng):
        out = []
        for _ in range(int(rng.integers(2, 9))):
            x, y, w, h = (float(v) for v in rng.uniform((0, 0, 8, 8), (200, 200, 90, 90)))
            z = f"h={rng.uniform(0.1, 0.9):.2f}"
            out.append([f"box {x:.1f} {y:.1f} {x + w:.1f} {y + h:.1f} {z}", f"bar {x:.1f} {y:.1f} {x + w:.1f} {y + h:.1f} {y:.1f} {x:.1f} w={w / 6:.1f} {z}",
                        f"curve {x:.1f} {y:.1f} {x + w:.1f} {y + h:.1f} {x:.1f} {y + 2 * h:.1f} w={w / 8:.1f} w2={w / 5:.1f} p=round {z}",
                        f"poly {x:.1f} {y:.1f} {x + w:.1f} {y:.1f} {x + w / 2:.1f} {y + h:.1f} {z}", f"disc {x:.1f} {y:.1f} r={w / 4:.1f} p=dome {z}",
                        f"row {x:.1f} {y:.1f} {x + w:.1f} {y + h:.1f} n={int(w / 8) + 1} r=3 up=0.2"][int(rng.integers(0, 6))])
        return "\n".join(out)


class GridText(TableParam):
    """A coarse table of numbers or colours as text, one line per row (``patina/tex/reference/by_place.py`` reads it). IR: the text."""

    type = "GridText"

    def __init__(self, default: str, *, doc: str = ""):
        self.min_len, self.max_len = 1, 96 * 96
        super().__init__(str(default), doc)

    def describe(self) -> dict:
        return {**Param.describe(self), "default": self.default, "min_len": self.min_len, "max_len": self.max_len}

    def coerce(self, value):
        return str(value)

    def check(self, value, where="value"):
        from patina.tex.reference.by_place import GridError, read
        if not isinstance(value, str):
            raise RegistryError(f"{self.name}: {where} {value!r} is not text, one line per row")
        try:
            read(value)
        except GridError as e:
            raise RegistryError(f"{self.name}: {where}, {e}") from None
        return value

    def sample(self, rng):
        nx, ny = (int(v) for v in rng.integers(1, 9, 2))
        if rng.random() < 0.3:
            return "\n".join(" ".join("#%02x%02x%02x" % tuple(int(v) for v in rng.integers(0, 256, 3)) for _ in range(nx)) for _ in range(ny))
        return "\n".join("x" + "".join("%02x" % int(v) for v in rng.integers(0, 256, nx)) for _ in range(ny))


class Numbers(TableParam):
    """Plain numbers, one after the other: what a @pixel function reads from the recipe (``patina/lang/pixel.py``). IR: ``[0.5, 3, ...]``."""

    type = "Numbers"

    def __init__(self, default=(), *, max_len: int = 65536, doc: str = ""):
        self.min_len, self.max_len = 0, int(max_len)
        super().__init__(tuple(float(v) for v in default), doc)

    def describe(self) -> dict:
        return {**Param.describe(self), "default": list(self.default), "min_len": self.min_len, "max_len": self.max_len}

    def coerce(self, value):
        return tuple(float(v) for v in value)

    def check(self, value, where="value"):
        try:
            v = self.coerce(value)
        except (TypeError, ValueError):
            raise RegistryError(f"{self.name}: {where} is not a list of numbers") from None
        if len(v) > self.max_len or not all(math.isfinite(x) for x in v):
            raise RegistryError(f"{self.name}: {where} has {len(v)} numbers, at most {self.max_len}, all of them finite")
        return v

    def sample(self, rng):
        return tuple(float(v) for v in rng.uniform(0, 1, 4))


def _stop(s, i, n):
    """One colour stop as given in a declaration default -> (pos, r, g, b) linear."""
    if isinstance(s, str):
        return (i / max(n - 1, 1),) + hex_to_linear(s)
    s = tuple(s)
    if len(s) == 2 and isinstance(s[1], str):
        return (float(s[0]),) + hex_to_linear(s[1])
    return tuple(float(x) for x in s)


class ColorStops(TableParam):
    """Gradient stops. IR: ``[[pos, r, g, b], ...]``, linear RGB, pos non-decreasing in [0, 1].

    A declaration default may use ``"#rrggbb"`` (evenly spaced) or ``(pos, "#rrggbb")``;
    the recipe compiler converts the same forms (sRGB hex to linear)."""

    type = "ColorStops"

    def __init__(self, default=("#000000", "#ffffff"), *, min_len: int = 1, max_len: int = 16,
                 doc: str = ""):
        self.min_len, self.max_len = int(min_len), int(max_len)
        default = list(default)
        super().__init__(tuple(_stop(s, i, len(default)) for i, s in enumerate(default)), doc)
        self.min, self.max = 0.0, 1.0

    def coerce(self, value):
        return tuple(tuple(float(x) for x in s) for s in value)

    def check(self, value, where="value"):
        try:
            stops = self.coerce(value)
        except (TypeError, ValueError):
            raise RegistryError(f"{self.name}: {where} {value!r} is not a list of "
                                "[pos, r, g, b] stops") from None
        if not self.min_len <= len(stops) <= self.max_len:
            raise RegistryError(f"{self.name}: {where} has {len(stops)} stops; "
                                f"{self.min_len} to {self.max_len} allowed")
        for s in stops:
            if len(s) != 4 or not all(math.isfinite(x) for x in s) or not 0.0 <= s[0] <= 1.0:
                raise RegistryError(f"{self.name}: {where} stop {s} is not [pos in 0..1, r, g, b]")
        if any(b[0] < a[0] for a, b in zip(stops, stops[1:])):
            raise RegistryError(f"{self.name}: {where} stop positions must not decrease")
        return stops

    def sample(self, rng):
        n = int(rng.integers(max(self.min_len, 2), min(self.max_len, 5) + 1))
        pos = np.sort(rng.uniform(0.0, 1.0, n))
        cols = rng.uniform(0.0, 1.0, (n, 3))
        return tuple((float(p), *(float(c) for c in col)) for p, col in zip(pos, cols))


# --------------------------------------------------------------------------
# Context (internals 4.1)


@dataclass(frozen=True)
class Context:
    size: tuple[int, int]
    seed: int = 0
    wrap: bool = True
    texel_density: float = 0.0
    coverage: Any = None      # a Gray field, or None
    island_id: Any = None
    # Host side only (never packed): the atlas description of an atlas evaluation
    # (patina.tex.atlas.AtlasContext: island widths for W330 and the like); None when tiling.
    atlas: Any = None
    # Host side only (never packed): ((field name, type name), ...) of the node's inputs and
    # outputs, so references of polymorphic nodes know what they compute (internals 2.5).
    types: tuple = ()

    def type_of(self, name: str) -> str | None:
        return dict(self.types).get(name)

    @property
    def length_scale(self) -> float:
        """Multiplier from a Length param to texels (internals 4.3)."""
        return float(self.size[0]) if self.wrap else float(self.texel_density)

    def with_size(self, size) -> "Context":
        return replace(self, size=tuple(size))

    def pack(self) -> bytes:
        return uniforms.pack(uniforms.CTX_FIELDS, {
            "size": tuple(int(s) for s in self.size),
            "seed": int(self.seed) & 0xFFFFFFFF,
            "wrap": 1 if self.wrap else 0,
            "texel_density": float(self.texel_density),
            "has_coverage": 0 if self.coverage is None else 1,
            "has_island_id": 0 if self.island_id is None else 1,
        })


# --------------------------------------------------------------------------
# Kernels: one compute shader with a generated prelude and explicit layouts


TABLE_TYPES = {"f32": "array<f32>", "vec4<f32>": "array<vec4<f32>>"}


@dataclass(eq=False)
class Kernel:
    """One compute shader. Single-pass nodes get one implicitly from @node."""

    name: str
    wgsl: str                                   # path under patina/tex/wgsl/
    entry: str = "main"
    params: list[tuple[str, str]] = field(default_factory=list)   # (name, wgsl type), uniform order
    inputs: dict[str, FieldType] = field(default_factory=dict)    # group 1, in order
    outputs: dict[str, FieldType] = field(default_factory=dict)   # group 2, in order
    table: str | None = None                    # "f32" or "vec4<f32>": group 0 binding 2
    neighbourhood: bool = False
    version: int = 1
    # Test hook only: replaces the WGSL file text (never used by real nodes).
    source_override: str | None = None
    # Set on specialisations of a polymorphic kernel: the prelude then also gets
    # fetch_<input>() / store_<output>() helpers (internals 2.5).
    poly: bool = False
    # Declared union type of each input that had one, kept on specialisations: inputs
    # declared with a union containing Id also get key_<input>() (internals 2.5).
    unions: dict = field(default_factory=dict)
    # Strip materials (material(tile="x")): the y axis of common.wgsl's neighbourhood helpers clamps
    # instead of wrapping (common_clamp_y.wgsl replaces the y-axis block). Made by clamp_y_variant().
    clamp_y: bool = False
    clamp_x: bool = False       # an atlas (material(tile="none")): the x axis clamps as well

    def __post_init__(self):
        self.inputs = {k: decl_type(v) for k, v in self.inputs.items()}
        self.outputs = {k: decl_type(v, output=True) for k, v in self.outputs.items()}
        self.unions = {**{k: v for k, v in self.inputs.items() if isinstance(v, FieldUnion)},
                       **{k: decl_type(v) for k, v in self.unions.items()}}
        for k, v in self.outputs.items():
            if isinstance(v, Like):
                missing = [n for n in v.inputs if n not in self.inputs]
                if missing:
                    raise RegistryError(f"kernel {self.name}: output {k} is {v}, but {missing} "
                                        "are not inputs")
        if self.table is not None and self.table not in TABLE_TYPES:
            raise RegistryError(f"kernel {self.name}: table type {self.table!r} not in {list(TABLE_TYPES)}")
        uniforms.layout(self.params)  # raises on a disallowed member type
        if not self.outputs:
            raise RegistryError(f"kernel {self.name}: no outputs")
        self._source: str | None = None
        self._variants: dict[tuple, "Kernel"] = {}

    # --- polymorphism (internals 2.5)
    @property
    def generic(self) -> bool:
        """True while some input is a union or some output is Like(...): call specialise()."""
        return any(is_generic(t) for t in list(self.inputs.values()) + list(self.outputs.values()))

    def specialise(self, types: dict) -> "Kernel":
        """The kernel with every input and output made concrete for these input types."""
        if not self.generic:
            return self
        ins = {}
        for n, want in self.inputs.items():
            if n not in types:
                raise RegistryError(f"kernel {self.name}: input {n} has no type to specialise on")
            got = field_type(types[n])
            if not check_input_type(want, got):
                raise RegistryError(f"kernel {self.name}: input {n} takes {want}, got {got}")
            ins[n] = got
        key = tuple(t.name for t in ins.values())
        k = self._variants.get(key)
        if k is None:
            outs = {n: (t.resolve(ins) if isinstance(t, Like) else t) for n, t in self.outputs.items()}
            k = Kernel(name=f"{self.name}@{','.join(key)}", wgsl=self.wgsl, entry=self.entry,
                       params=list(self.params), inputs=ins, outputs=outs, table=self.table,
                       neighbourhood=self.neighbourhood, version=self.version,
                       source_override=self.source_override, poly=True, unions=dict(self.unions),
                       clamp_y=self.clamp_y, clamp_x=self.clamp_x)
            k._source = self._source
            self._variants[key] = k
        return k

    def clamp_y_variant(self) -> "Kernel":
        """This kernel for a strip material (tile="x"): neighbourhood reads clamp at the top and bottom
        edge instead of wrapping (common_clamp_y.wgsl). Cached; the name and source differ, so the
        pipeline cache keeps both."""
        if self.clamp_y:
            return self
        k = self._variants.get("clamp_y")
        if k is None:
            k = Kernel(name=f"{self.name}+clamp_y", wgsl=self.wgsl, entry=self.entry,
                       params=list(self.params), inputs=dict(self.inputs), outputs=dict(self.outputs),
                       table=self.table, neighbourhood=self.neighbourhood, version=self.version,
                       source_override=self.source_override, poly=self.poly, unions=dict(self.unions),
                       clamp_y=True)
            k._source = self._source
            self._variants["clamp_y"] = k
        return k

    def clamp_xy_variant(self) -> "Kernel":
        """This kernel for an atlas (tile="none"): neighbourhood reads clamp at all four edges. Cached."""
        if self.clamp_x:
            return self
        k = self._variants.get("clamp_xy")
        if k is None:
            k = replace(self, name=f"{self.name}+clamp_xy", clamp_y=True, clamp_x=True)
            self._variants["clamp_xy"] = k
        return k

    def resolutions(self) -> list["Kernel"]:
        """Every valid specialisation (one kernel per combination of union members)."""
        if not self.generic:
            return [self]
        names = list(self.inputs)
        options = [t.members if isinstance(t, FieldUnion) else (t,) for t in self.inputs.values()]
        out = []
        for combo in itertools.product(*options):
            try:
                out.append(self.specialise(dict(zip(names, combo))))
            except RegistryError:
                continue
        return out

    def _require_concrete(self):
        if self.generic:
            raise RegistryError(f"kernel {self.name} is polymorphic; specialise() it first")

    # --- bindings, in internals 2.4 order
    def group1(self) -> list[tuple[str, FieldType]]:
        b = list(self.inputs.items())
        if self.neighbourhood:
            b += [("coverage", Gray), ("island_id", Id)]
        return b

    def node_source(self) -> str:
        if self.source_override is not None:
            return self.source_override
        if self._source is None:
            p = WGSL_DIR / self.wgsl
            if not p.is_file():
                raise RegistryError(f"kernel {self.name}: WGSL file {p} not found")
            self._source = p.read_text()
        return self._source

    def poly_helpers(self) -> list[str]:
        """fetch_/store_ helpers and channel counts of a specialised polymorphic kernel."""
        out = ["// polymorphic kernel, specialised for: " + ", ".join(
            f"{n}={t}" for n, t in list(self.inputs.items()) + list(self.outputs.items()))]
        for n, t in self.inputs.items():
            u = self.unions.get(n)
            if u is not None and any(m == "Id" for m in u.members):
                # an integer key per texel, whichever member is bound (never interpolated)
                if t == "Id":
                    body = f"textureLoad({n}, p, 0).r"
                else:   # a Gray id in [0, 1): u01() steps of 2^-24, back to the integer
                    body = f"u32(clamp(textureLoad({n}, p, 0).r, 0.0, 1.0) * 16777216.0)"
                out.append(f"fn key_{n}(p: vec2<i32>) -> u32 {{\n    return {body};\n}}")
            if t == "Id":
                continue
            out.append(f"const {n}_channels: u32 = {CHANNELS[t.name]}u;")
            out.append(f"fn fetch_{n}(p: vec2<i32>) -> vec4<f32> {{\n"
                       f"    let v = load_wrapped({n}, p, vec2<i32>(textureDimensions({n})));\n"
                       f"    return {_BROADCAST[t.name]};\n}}")
        for n, t in self.outputs.items():
            if t == "Id":
                continue
            out.append(f"const out_{n}_channels: u32 = {CHANNELS[t.name]}u;")
            out.append(f"fn store_{n}(p: vec2<i32>, v: vec4<f32>) {{\n"
                       f"    textureStore(out_{n}, p, {_STORE[t.name]});\n}}")
        return out

    def prelude(self) -> str:
        """Everything the generator writes in front of the node file (internals 2.2)."""
        self._require_concrete()
        parts = [
            "// ---- generated by patina.core.registry; do not edit ----",
            _read_wgsl("rng.wgsl"),
            common_wgsl(self.clamp_y, self.clamp_x),
            *(_read_wgsl(lib) for lib in wgsl_includes(self.node_source(), self.name)),
            uniforms.wgsl_struct("Ctx", uniforms.CTX_FIELDS),
            uniforms.wgsl_struct("Params", self.params),
            "@group(0) @binding(0) var<uniform> ctx: Ctx;",
            "@group(0) @binding(1) var<uniform> params: Params;",
        ]
        if self.table is not None:
            parts.append(f"@group(0) @binding(2) var<storage, read> table: {TABLE_TYPES[self.table]};")
        for i, (n, t) in enumerate(self.group1()):
            parts.append(f"@group(1) @binding({i}) var {n}: {t.wgsl_sampled};")
        for j, (n, t) in enumerate(self.outputs.items()):
            parts.append(f"@group(2) @binding({j}) var out_{n}: texture_storage_2d<{t.format}, write>;")
        if self.poly:
            parts += self.poly_helpers()
        parts.append("// ---- node source ----")
        return "\n".join(parts) + "\n"

    def source(self) -> str:
        # memoised: the evaluator asks for the source and its hash at every dispatch; both
        # depend only on fields fixed at construction and the WGSL files, which are read once
        full = self.__dict__.get("_full_source")
        if full is None:
            full = self._full_source = self.prelude() + self.node_source()
        return full

    def source_hash(self) -> str:
        src = self.source()
        if self.__dict__.get("_full_hash") is None:
            self._full_hash = hashlib.sha256(src.encode()).hexdigest()
        return self._full_hash

    def pack_params(self, values: dict) -> bytes:
        return uniforms.pack(self.params, values)

    # --- layout descriptors (explicit, never "auto")
    def layout_entries(self):
        import wgpu

        self._require_concrete()
        S = wgpu.ShaderStage.COMPUTE
        g0 = [
            {"binding": 0, "visibility": S, "buffer": {"type": "uniform"}},
            {"binding": 1, "visibility": S, "buffer": {"type": "uniform"}},
        ]
        if self.table is not None:
            g0.append({"binding": 2, "visibility": S, "buffer": {"type": "read-only-storage"}})
        g1 = [
            {"binding": i, "visibility": S,
             "texture": {"sample_type": t.sample_type, "view_dimension": "2d"}}
            for i, (_, t) in enumerate(self.group1())
        ]
        g2 = [
            {"binding": j, "visibility": S,
             "storage_texture": {"access": "write-only", "format": t.format, "view_dimension": "2d"}}
            for j, t in enumerate(self.outputs.values())
        ]
        return [g0, g1, g2]


_WGSL_CACHE: dict[str, str] = {}

# A node file pulls in a shared helper file under patina/tex/wgsl/lib/ with a comment line
# ``// #include "lib/noise.wgsl"``. The generator puts each named file once, in order, after
# common.wgsl (so, like common.wgsl, a library cannot reference ctx, params or a binding).
# Library files may include others the same way. The line is a WGSL comment, so the node file
# stays valid WGSL by itself.
_INCLUDE_RE = re.compile(r'^\s*//\s*#include\s+"([^"]+)"\s*$', re.MULTILINE)


def wgsl_includes(text: str, owner: str = "") -> list[str]:
    """The library files a WGSL text includes, dependencies first, each once."""
    out: list[str] = []

    def visit(src, stack):
        for rel in _INCLUDE_RE.findall(src):
            if not rel.startswith("lib/") or ".." in rel:
                raise RegistryError(f"{owner}: #include {rel!r}: only files under lib/ can be included")
            if rel in out:
                continue
            if rel in stack:
                raise RegistryError(f"{owner}: #include cycle through {rel!r}")
            p = WGSL_DIR / rel
            if not p.is_file():
                raise RegistryError(f"{owner}: #include {rel!r}: {p} not found")
            visit(_read_wgsl(rel), stack + (rel,))
            out.append(rel)

    visit(text, ())
    return out


_Y_BLOCK = re.compile(r"// ---- y axis \(begin\) ----\n.*?// ---- y axis \(end\) ----\n", re.S)


# the x axis of the same helpers, for an atlas; written out here so that common.wgsl, and with it every other material, stays as it is
_X_AXIS = (("vec2<i32>(wrap_coord(p.x, n.x), wrap_coord_y(p.y, n.y))", "vec2<i32>(clamp(p.x, 0, n.x - 1), wrap_coord_y(p.y, n.y))"),
           ("vec2<i32>(p.x & (n.x - 1), wrap_coord_y_p2(p.y, n.y))", "vec2<i32>(clamp(p.x, 0, n.x - 1), wrap_coord_y_p2(p.y, n.y))"),
           ("let dx = wrap_delta(p.x - c.x, n.x);", "let dx = p.x - c.x;"),
           ("fn stamp_home_x(x: f32, moved: f32, n: f32) -> f32 {\n    return x;",
            "fn stamp_home_x(x: f32, moved: f32, n: f32) -> f32 {\n    return select(x, select(0.5, n - 0.5, moved > 0.0), moved != 0.0);"))


def common_wgsl(clamp_y: bool = False, clamp_x: bool = False) -> str:
    """common.wgsl; with clamp_y its y-axis block replaced by common_clamp_y.wgsl (strip materials), with clamp_x the x axis as well (an atlas)."""
    if clamp_x:
        if "common.wgsl+clamp_xy" not in _WGSL_CACHE:
            src = common_wgsl(True)
            for a, b in _X_AXIS:
                if src.count(a) != 1:
                    raise RegistryError(f"common.wgsl: the x axis helper {a!r} is missing or repeated")
                src = src.replace(a, b)
            _WGSL_CACHE["common.wgsl+clamp_xy"] = src
        return _WGSL_CACHE["common.wgsl+clamp_xy"]
    src = _read_wgsl("common.wgsl")
    if not clamp_y:
        return src
    key = "common.wgsl+clamp_y"
    if key not in _WGSL_CACHE:
        blk = _read_wgsl("common_clamp_y.wgsl")
        out, n = _Y_BLOCK.subn(lambda m: blk, src)
        if n != 1:
            raise RegistryError("common.wgsl: the y-axis block markers are missing or repeated")
        _WGSL_CACHE[key] = out
    return _WGSL_CACHE[key]


def _read_wgsl(rel: str) -> str:
    if rel not in _WGSL_CACHE:
        _WGSL_CACHE[rel] = (WGSL_DIR / rel).read_text()
    return _WGSL_CACHE[rel]


def kernel(name, wgsl, entry="main", *, params=(), inputs=None, outputs=None, table=None,
           neighbourhood=False, version=1) -> Kernel:
    """Declare a helper kernel for a multi-pass node (see PassPlan.dispatch)."""
    return Kernel(name=name, wgsl=wgsl, entry=entry, params=list(params),
                  inputs=dict(inputs or {}), outputs=dict(outputs or {}), table=table,
                  neighbourhood=neighbourhood, version=version)


# --------------------------------------------------------------------------
# Multi-pass planning


@dataclass(eq=False)
class FieldHandle:
    """A texture slot inside one node's passes: a node input/output or a temporary."""

    kind: str               # "input", "output", "temp", "dummy"
    name: str
    type: FieldType
    size: tuple[int, int]

    def __repr__(self):
        return f"<{self.kind} {self.name} {self.type} {self.size[0]}x{self.size[1]}>"


@dataclass(eq=False)
class Dispatch:
    kernel: Kernel
    params: dict
    inputs: dict[str, FieldHandle]
    outputs: dict[str, FieldHandle]
    size: tuple[int, int]
    table: Any = None
    label: str = ""


class PassPlan:
    """What a ``passes=`` function receives: records the node's dispatches.

    - ``plan.ctx``: the Context (``size``, ``seed``, ``wrap``, ``length_scale``).
    - ``plan.params``: kernel values of the node's params (Length in texels,
      Enum as its name, Bool as bool, ColorParam as (r, g, b, 1)).
    - ``plan.input(name)`` / ``plan.output(name)``: handles for the node's fields.
      ``plan.input(name)`` is None for an unbound optional input.
    - ``plan.temp(type, size)``: a pool texture that lives until the node ends.
    - ``plan.dispatch(kernel, params=..., inputs=..., outputs=..., size=..., table=...)``.
    - ``plan.warn(code, message, hint=None, data=None)``: a render-time warning (W2xx) for
      this node; the evaluator returns it in ``EvalResult.warnings`` with the node id.
    """

    def __init__(self, decl: "NodeDecl", ctx: Context, params: dict, bound_optional: set[str]):
        self.decl = decl
        self.ctx = ctx
        self.params = params
        self.dispatches: list[Dispatch] = []
        self.temps: list[FieldHandle] = []
        self.warnings: list[dict] = []
        self._inputs = {n: FieldHandle("input", n, t, ctx.size) for n, t in decl.inputs.items()}
        for n, t in decl.optional_inputs.items():
            if n in bound_optional:
                self._inputs[n] = FieldHandle("input", n, t, ctx.size)
        sizes = {n: s(ctx.size, params) if callable(s) else s for n, s in (decl.output_sizes or {}).items()}
        self._outputs = {n: FieldHandle("output", n, t, tuple(sizes.get(n, ctx.size)))
                         for n, t in decl.outputs.items()}

    def input(self, name: str) -> FieldHandle | None:
        if name not in self.decl.inputs and name not in self.decl.optional_inputs:
            raise RegistryError(f"{self.decl.name}: no input {name!r}")
        return self._inputs.get(name)

    def output(self, name: str) -> FieldHandle:
        return self._outputs[name]

    def warn(self, code: str, message: str, hint: str | None = None, data: dict | None = None):
        """Report a render-time warning for this node (code from patina.core.diagnostics.CODES)."""
        if not code.startswith(("W", "I")):
            raise RegistryError(f"{self.decl.name}: plan.warn needs a W or I code, got {code!r}")
        w = {"code": code, "message": message}
        if hint:
            w["hint"] = hint
        if data:
            w["data"] = data
        self.warnings.append(w)

    def temp(self, ftype, size=None) -> FieldHandle:
        """A pool texture. ``ftype`` is a field type, or ``Like("x")`` for the type of input x."""
        size = tuple(size or self.ctx.size)
        if isinstance(ftype, Like):
            ftype = ftype.resolve({n: h.type for n, h in self._inputs.items()})
        h = FieldHandle("temp", f"t{len(self.temps)}", field_type(ftype), (int(size[0]), int(size[1])))
        self.temps.append(h)
        return h

    def dispatch(self, k: Kernel, *, params=None, inputs=None, outputs=None, size=None,
                 table=None, label=""):
        params = dict(params or {})
        inputs = dict(inputs or {})
        outputs = dict(outputs or {})
        if k.generic:  # specialise on the bound handles' types (internals 2.5)
            if set(inputs) != set(k.inputs):
                raise RegistryError(f"kernel {k.name}: bind inputs {list(k.inputs)}, got {list(inputs)}")
            k = k.specialise({n: h.type for n, h in inputs.items()})
        missing = [n for n, _ in k.params if n not in params]
        if missing:
            raise RegistryError(f"kernel {k.name}: params {missing} not given")
        if set(inputs) != set(k.inputs) or set(outputs) != set(k.outputs):
            raise RegistryError(
                f"kernel {k.name}: bind inputs {list(k.inputs)} and outputs {list(k.outputs)}, "
                f"got {list(inputs)} / {list(outputs)}")
        for n, h in list(inputs.items()) + list(outputs.items()):
            want = k.inputs.get(n) or k.outputs.get(n)
            if h.type.format != want.format:
                raise RegistryError(f"kernel {k.name}: {n} is {want}, got {h.type}")
        for n, h in outputs.items():
            if any(h is i for i in inputs.values()):
                raise RegistryError(f"kernel {k.name}: {n} is bound as input and output (no in-place)")
        if (k.table is None) != (table is None):
            raise RegistryError(f"kernel {k.name}: table {'required' if k.table else 'not declared'}")
        size = tuple(size or next(iter(outputs.values())).size)
        self.dispatches.append(Dispatch(k, params, inputs, outputs, size, table,
                                        label or k.name))


# --------------------------------------------------------------------------
# Node declaration


FP32_EPS = 2.0 ** -23   # one ulp of fp32 relative to the value (the spacing at 1.0 is 2^-23)


# the checks of the property harness, in the order they run (patina/testing/properties.py has one check_<name> for each)
CHECKS = ("lint", "param_echo", "reference", "seam", "roll", "determinism", "fresh_process", "ranges", "resolution")


@dataclass(eq=False)
class TestSpec:
    """Per-node knobs for the property harness (patina/testing/properties.py).

    - ``reference_tol``: absolute part of the WGSL vs numpy reference tolerance (default 1e-5).
    - ``reference_rtol``: relative part (default 0): a texel passes when
      ``|gpu - ref| <= reference_tol + reference_rtol * |ref|``. Only for nodes whose output can be
      large and comes from a division (or other op with no exact rounding rule on GPUs); use
      ``4 * FP32_EPS`` (4 ulp of fp32), see docs/CONTRIBUTING-NODES.md 7.3.
    - ``reference_id_share``: largest share of texels of an Id output that may differ from the
      reference (default 0: exact). Only for ids chosen by comparing two float distances (the
      nearer crack, the nearer cell), where texels on a near-tie can flip between devices; the
      node's own tests must show the flips are near-ties (tests/test_fractures.py). Float
      outputs keep their tolerance.
    - ``reference_tie_share``: output name -> largest share of texels of a float output that may miss
      the tolerance. Only for outputs that jump where a near-tie decides which of two shapes is on
      top (the shade of the topmost fibre); the output that is compared to decide (the height) must
      keep the tolerance everywhere, which shows that the misses are ties.
    - ``roll_tol``: float, or ``fn(params: dict, size: int, shift: (dy, dx)) -> float``
      (default 1e-5). Kernel-value params are passed (Length in texels).
    - ``res_tol``: mean abs difference, 2048 box-downsampled vs 512 (default 0.01).
    - ``res_rel_tol``: the same difference relative to what the node does at 512 (``|f(x) - x|``
      for filters, the output's spread for generators); default 0.1.
    - ``res_limits``: param name -> largest value the resolution check uses (default: the declared
      max), for values that cannot be resolved at 512 px (a lattice finer than a few texels).
    - ``res_tol_outputs``: output name -> absolute mean difference that replaces both limits above
      for that output, for outputs that jump by design where one shape meets the next (scatter's
      stamp-local uv, like an id but continuous inside each stamp); say why in a comment.
    - ``size``: edge of the property-test renders (default 128).
    - ``skip``: names of checks to skip (from ``CHECKS``; any other name is an error), with a reason in ``skip_reason``.
    - ``fuzz_overrides``: param name -> fn(rng) -> IR value, to keep fuzzing
      inside a meaningful sub-range.
    """

    reference_tol: float = 1e-5
    reference_rtol: float = 0.0
    reference_id_share: float = 0.0
    reference_tie_share: dict = field(default_factory=dict)
    roll_tol: Any = 1e-5
    res_tol: float = 0.01
    res_rel_tol: float = 0.1
    res_limits: dict = field(default_factory=dict)
    res_tol_outputs: dict = field(default_factory=dict)
    size: int = 128
    skip: tuple[str, ...] = ()
    skip_reason: str = ""
    fuzz_overrides: dict = field(default_factory=dict)

    def __post_init__(self):
        unknown = [s for s in ((self.skip,) if isinstance(self.skip, str) else self.skip) if s not in CHECKS]
        if unknown or isinstance(self.skip, str):
            raise RegistryError(f"TestSpec: skip={self.skip!r} must be a tuple of check names; the checks are {', '.join(CHECKS)}")


@dataclass(eq=False)
class NodeDecl:
    name: str
    category: str
    version: int
    params: tuple[Param, ...]
    inputs: dict[str, FieldType]
    optional_inputs: dict[str, FieldType]
    outputs: dict[str, FieldType]
    default_output: str
    tileable: bool
    res_stable: bool
    neighbourhood: bool
    wgsl: str | None
    entry: str
    reference: str | None
    doc: str
    ranges: Any = None            # {output: (lo, hi)} or fn(ir_params) -> that; None = unbounded;
                                  # a promise for inputs in [0, 1]
    passes: Callable | None = None
    table: Callable | None = None   # single-pass: fn(ctx, params) -> np.ndarray
    table_type: str | None = None
    hook: Callable | None = None
    tests: TestSpec = field(default_factory=TestSpec)
    module: str = ""
    extra_kernels: tuple = ()     # multi-pass: every Kernel passes() may dispatch
    output_sizes: dict | None = None   # {output: (w, h)} for fixed-size outputs (1 x 1 reductions), or
                                       # fn(render size, params) -> (w, h) for smaller ones (shrink);
                                       # others have the render size (internal stack nodes)
    generic_decl: "NodeDecl | None" = None   # set on specialisations: the polymorphic declaration
    variant: str = ""             # e.g. "Color" or "Gray,Color" on specialisations
    hidden: bool = False          # internal node (the layer stack's field nodes): not listed, not
                                  # callable from recipes; IR documents and the harness reach it
    replaced_by: str = ""         # what to use instead: the node goes with a later version (W208 says so in every recipe that uses it)
    # Atlas mode (internals 4.4): ``atlas(plan)`` records the node's dispatches when
    # ctx.wrap is False (island-aware kernels in ``atlas_kernels``). A neighbourhood node without
    # one is refused in atlas materials (E303, ``atlas_note`` says why); point nodes run unchanged.
    atlas: Callable | None = None
    atlas_kernels: tuple = ()
    atlas_note: str = ""

    def __post_init__(self):
        self.param_map = {p.name: p for p in self.params}
        self._kernel: Kernel | None = None
        self._variants: dict[tuple, NodeDecl] = {}

    # --- polymorphism (internals 2.5)
    @property
    def label(self) -> str:
        """Name plus the resolved input types of a specialisation: ``levels[Color]``."""
        return f"{self.name}[{self.variant}]" if self.variant else self.name

    @property
    def polymorphic(self) -> bool:
        return any(is_generic(t) for t in (list(self.inputs.values()) + list(self.optional_inputs.values())
                                           + list(self.outputs.values())))

    def poly_inputs(self) -> list[str]:
        """Inputs whose declared type is a union, in binding order."""
        return [n for n, t in self.all_inputs().items() if isinstance(t, FieldUnion)]

    def resolve_outputs(self, types: dict) -> dict[str, FieldType]:
        """Output types for these (bound) input types; raises RegistryError on a mismatch."""
        for n, got in types.items():
            want = self.all_inputs().get(n)
            if want is None:
                raise RegistryError(f"{self.name}: unknown input {n!r}")
            if not check_input_type(want, got):
                raise RegistryError(f"{self.name}: input {n!r} takes {_type_text(want)}, got {got}")
        return {n: (t.resolve(types) if isinstance(t, Like) else t) for n, t in self.outputs.items()}

    def specialise(self, types: dict) -> "NodeDecl":
        """The declaration with concrete types for these input types (bound inputs only).

        Unbound optional union inputs bind a dummy of the union's first member. Cached;
        the result has the same name and version (the IR does not record types)."""
        if not self.polymorphic:
            return self
        types = {n: field_type(t) for n, t in types.items()}
        outs = self.resolve_outputs(types)
        ins = {n: types.get(n, t) for n, t in self.inputs.items()}
        missing = [n for n, t in ins.items() if is_generic(t)]
        if missing:
            raise RegistryError(f"{self.name}: no type for input(s) {missing}")
        opt = {n: types.get(n, t.members[0] if isinstance(t, FieldUnion) else t)
               for n, t in self.optional_inputs.items()}
        key = tuple((n, t.name) for n, t in {**ins, **opt}.items()) + tuple(sorted(types))
        d = self._variants.get(key)
        if d is None:
            variant = ",".join(types[n].name for n in self.poly_inputs() if n in types)
            d = replace(self, inputs=ins, optional_inputs=opt, outputs=outs,
                        extra_kernels=self.extra_kernels, generic_decl=self, variant=variant)
            self._variants[key] = d
        return d

    def resolutions(self) -> list[dict[str, FieldType]]:
        """Every valid combination of member types for the required union inputs."""
        names = [n for n in self.poly_inputs() if n in self.inputs]
        if not names:
            return [{}]
        out = []
        for combo in itertools.product(*[self.inputs[n].members for n in names]):
            types = {n: self.inputs[n] for n in self.inputs if n not in names}
            types.update(zip(names, combo))
            try:
                self.resolve_outputs(types)
            except RegistryError:
                continue
            out.append(dict(zip(names, combo)))
        return out

    def test_resolutions(self) -> list[dict[str, FieldType]]:
        """The resolutions the property harness runs: every input of one member type, for each
        member; plus, per non-Gray member T, the first union input Gray and the rest T (the
        Gray broadcast). Required union inputs only."""
        all_ = self.resolutions()
        names = [n for n in self.poly_inputs() if n in self.inputs]
        if not names:
            return all_
        keep = []
        members = list(dict.fromkeys(m for n in names for m in self.inputs[n].members))
        for m in members:
            uniform = {n: m for n in names}
            if uniform in all_:
                keep.append(uniform)
        if len(names) > 1:
            for m in members:
                if m == "Gray":
                    continue
                mixed = {n: (Gray if i == 0 else m) for i, n in enumerate(names)}
                if mixed in all_ and mixed not in keep:
                    keep.append(mixed)
        return keep

    # --- helpers
    def param(self, name: str) -> Param:
        return self.param_map[name]

    def defaults(self) -> dict:
        return {p.name: p.default for p in self.params}

    def all_inputs(self) -> dict[str, FieldType]:
        return {**self.inputs, **self.optional_inputs}

    @property
    def is_generator(self) -> bool:
        return not self.inputs and not self.optional_inputs

    def has_seed(self) -> bool:
        return any(isinstance(p, Seed) for p in self.params)

    def uniform_fields(self) -> list[tuple[str, str]]:
        f = [(p.name, p.wgsl) for p in self.params if p.wgsl]
        f += [(f"has_{n}", "u32") for n in self.optional_inputs]
        return f

    def kernel(self) -> Kernel:
        """The implicit kernel of a single-pass node (generic for a polymorphic declaration;
        ``specialise(types).kernel()`` gives the concrete one)."""
        if self.passes is not None:
            raise RegistryError(f"{self.name} is multi-pass; it has no single kernel")
        if self._kernel is None:
            self._kernel = Kernel(
                name=self.label.replace("[", "@").replace("]", ""), wgsl=self.wgsl, entry=self.entry,
                params=self.uniform_fields(), inputs=self.all_inputs(),
                outputs=dict(self.outputs), table=self.table_type,
                neighbourhood=self.neighbourhood, version=self.version,
                poly=self.generic_decl is not None,
                unions={n: t for n, t in (self.generic_decl or self).all_inputs().items()
                        if isinstance(t, FieldUnion)})
        return self._kernel

    def kernels(self) -> list[Kernel]:
        """Every kernel this node can dispatch (for lint and compile checks)."""
        if self.passes is None:
            return [self.kernel()] + list(self.atlas_kernels)
        return list(self.extra_kernels) + list(self.atlas_kernels)

    def concrete_kernels(self) -> list[Kernel]:
        """Every kernel this node can dispatch, specialised for every valid input type
        combination (compile checks; a non-polymorphic node gives ``kernels()``)."""
        out = []
        for k in self.atlas_kernels:
            out += k.resolutions()
        if self.passes is None:
            if not self.polymorphic:
                return [self.kernel()] + out
            return [self.specialise(t).kernel() for t in self.resolutions()] + out
        for k in self.extra_kernels:
            out += k.resolutions()
        return out

    def full_params(self, params: dict | None) -> dict:
        """IR params -> complete, coerced IR params (defaults filled, unknown names refused)."""
        params = dict(params or {})
        unknown = set(params) - set(self.param_map)
        if unknown:
            raise RegistryError(f"{self.name}: unknown parameter(s) {sorted(unknown)}")
        out = {}
        for p in self.params:
            if p.name in params:
                raw = params[p.name]
                try:
                    p.check(raw)  # the IR value as given, before any conversion
                    v = p.coerce(raw)
                except (TypeError, ValueError, OverflowError) as e:
                    raise RegistryError(f"{self.name}: {p.name}: value {raw!r} is not valid ({e})") from None
            else:
                v = p.default
            out[p.name] = p.check(v)
        return out

    def kernel_values(self, params: dict, ctx: Context) -> dict:
        return {p.name: p.kernel_value(params[p.name], ctx) for p in self.params}

    def pack_values(self, params: dict, ctx: Context, bound_optional=()) -> dict:
        v = {p.name: p.pack_value(params[p.name], ctx) for p in self.params if p.wgsl}
        for n in self.optional_inputs:
            v[f"has_{n}"] = 1 if n in bound_optional else 0
        return v

    def plan(self, ctx: Context, params: dict, bound_optional: set[str]) -> PassPlan:
        """Dispatches for one evaluation of this node (params: full IR params)."""
        if self.polymorphic:
            raise RegistryError(f"{self.name} is polymorphic; plan a specialise(types) of it")
        plan = PassPlan(self, ctx, self.kernel_values(params, ctx), bound_optional)
        if not ctx.wrap and (self.atlas is not None or self.neighbourhood):
            if self.atlas is None:
                raise AtlasUnsupported(
                    f"{self.name} does not work in an atlas material (wrap=False)"
                    + (f": {self.atlas_note}" if self.atlas_note else ""),
                    hint=self.atlas_note or None)
            self.atlas(plan)
            if not plan.dispatches:
                raise RegistryError(f"{self.name}: atlas() recorded no dispatch")
            return plan
        if self.passes is not None:
            self.passes(plan)
            if not plan.dispatches:
                raise RegistryError(f"{self.name}: passes() recorded no dispatch")
        else:
            k = self.kernel()
            ins = {n: plan.input(n) for n in self.all_inputs()}
            ins = {n: (h if h is not None else FieldHandle("dummy", n, self.optional_inputs[n], (1, 1)))
                   for n, h in ins.items()}
            table = self.table(ctx, plan.params) if self.table is not None else None
            plan.dispatch(k, params=self.pack_values(params, ctx, bound_optional),
                          inputs=ins, outputs={n: plan.output(n) for n in self.outputs},
                          table=table, label=self.name)
        return plan

    def output_ranges(self, params: dict) -> dict | None:
        r = self.ranges
        if callable(r):
            r = r(params)
        return r

    def reference_fn(self) -> Callable | None:
        if not self.reference:
            return None
        mod, _, fn = self.reference.partition(":")
        return getattr(importlib.import_module(mod), fn)

    def signature(self) -> str:
        args = list(self.inputs) + [f"{n}=None" for n in self.optional_inputs]
        args += [f"{p.name}={p.default!r}" for p in self.params]
        return f"{self.name}({', '.join(args)})"

    def describe(self) -> dict:
        return {
            "name": self.name, "category": self.category, "version": self.version,
            "params": [p.describe() for p in self.params],
            "inputs": {k: str(v) for k, v in self.inputs.items()},
            "optional_inputs": {k: str(v) for k, v in self.optional_inputs.items()},
            "outputs": {k: str(v) for k, v in self.outputs.items()},
            "default_output": self.default_output, "tileable": self.tileable,
            "res_stable": self.res_stable, "doc": self.doc,
        }


def _type_text(t) -> str:
    if isinstance(t, FieldUnion):
        return " or ".join(m.name for m in t.members)
    return str(t)


@dataclass(eq=False)
class BundleDecl:
    """A node whose outputs are bundles of channel references, not fields (internals 1.2):
    ``surface``, ``layer``, ``below``, ``material``. The language owns their call shape
    (``patina.lang.sig.PENDING``); the evaluator expands them into field nodes before it
    dispatches anything (``patina.core.stack.expand``). They are listed by ``names()`` and
    found by ``lookup()``, but never iterated as field nodes (the harness skips them)."""

    name: str
    category: str = "stack"
    version: int = 1
    doc: str = ""
    module: str = ""
    bundle: bool = True

    def describe(self) -> dict:
        return {"name": self.name, "category": self.category, "version": self.version,
                "doc": self.doc, "bundle": True}


class Registry:
    """Field nodes and bundle nodes by name.

    Hidden nodes (``hidden=True``, the layer stack's internal field nodes) are invisible to
    ``lookup``, ``names``, iteration and ``in``, so recipes, ``patina nodes`` and ``describe`` never
    see them. The evaluator (IR documents may name them) uses ``lookup_internal``; the property
    harness iterates ``all_nodes()``.
    """

    def __init__(self, name: str = "patina"):
        self.label = name
        self._nodes: dict[str, NodeDecl] = {}
        self._bundles: dict[str, "BundleDecl"] = {}
        self.own: dict[str, NodeDecl] = {}      # @pixel functions of recipes (patina/lang/pixel.py): found by name, never listed

    def lookup(self, name: str) -> "NodeDecl | BundleDecl | None":
        """A public field node, or a bundle node (surface, layer, below, material; see BundleDecl)."""
        d = self._nodes.get(name)
        if d is not None and d.hidden:
            return None
        return d or self._bundles.get(name) or self.own.get(name)

    def lookup_internal(self, name: str) -> "NodeDecl | BundleDecl | None":
        """``lookup`` plus hidden nodes: for the evaluator and the test harness, never recipes."""
        return self._nodes.get(name) or self._bundles.get(name) or self.own.get(name)

    def all_nodes(self) -> list[NodeDecl]:
        """Every field node, hidden ones included, by name (what the property harness checks)."""
        return [self._nodes[n] for n in sorted(self._nodes)]

    def names(self) -> list[str]:
        """Every name a recipe can call: public field nodes and bundle nodes."""
        return sorted({n for n, d in self._nodes.items() if not d.hidden} | set(self._bundles))

    def add_bundle(self, decl: "BundleDecl") -> "BundleDecl":
        if decl.name in self._nodes or decl.name in self._bundles:
            raise RegistryError(f"node {decl.name!r} declared twice")
        self._bundles[decl.name] = decl
        return decl

    def __iter__(self):
        # public field nodes only (no bundles, no hidden nodes)
        return iter(d for d in self.all_nodes() if not d.hidden)

    def __contains__(self, name):
        return name in self._nodes and not self._nodes[name].hidden

    def __len__(self):
        return sum(1 for d in self._nodes.values() if not d.hidden)

    def __bool__(self):  # an empty registry is still a registry
        return True

    def add(self, decl: NodeDecl) -> NodeDecl:
        if decl.name in self._nodes:
            raise RegistryError(f"node {decl.name!r} declared twice "
                                f"({self._nodes[decl.name].module} and {decl.module})")
        self._nodes[decl.name] = decl
        return decl

    def node(self, name: str, *, category: str, version: int = 1, inputs=None,
             optional_inputs=None, outputs=None, default_output: str | None = None,
             params=None, tileable: bool = True, res_stable: bool = True,
             neighbourhood: bool = False, wgsl: str | None = None, entry: str = "main",
             reference: str | None = None, doc: str = "", ranges=None, passes=None,
             table=None, table_type: str | None = None, tests: TestSpec | None = None,
             kernels=(), output_sizes=None, hidden: bool = False, replaced_by: str = ""):
        """Decorator declaring a node; see the module docstring and internals 2.1."""

        def deco(fn):
            decl = make_decl(
                name, category=category, version=version, inputs=inputs,
                optional_inputs=optional_inputs, outputs=outputs,
                default_output=default_output, params=params, tileable=tileable,
                res_stable=res_stable, neighbourhood=neighbourhood, wgsl=wgsl, entry=entry,
                reference=reference, doc=doc or (fn.__doc__ or "").strip(), ranges=ranges,
                passes=passes, table=table, table_type=table_type, tests=tests, hook=fn,
                module=getattr(fn, "__module__", ""), kernels=kernels, output_sizes=output_sizes,
                hidden=hidden, replaced_by=replaced_by)
            self.add(decl)
            fn.decl = decl
            return fn

        return deco


def make_decl(name, *, category, version=1, inputs=None, optional_inputs=None, outputs=None,
              default_output=None, params=None, tileable=True, res_stable=True,
              neighbourhood=False, wgsl=None, entry="main", reference=None, doc="",
              ranges=None, passes=None, table=None, table_type=None, tests=None, hook=None,
              module="", kernels=(), output_sizes=None, hidden=False, replaced_by="") -> NodeDecl:
    if not _NAME_RE.match(name):
        raise RegistryError(f"node name {name!r} must be lower snake case")
    if category not in CATEGORIES:
        raise RegistryError(f"{name}: category {category!r} not in {CATEGORIES}")
    if not isinstance(version, int) or version < 1:
        raise RegistryError(f"{name}: version must be a positive int")
    inputs = {k: decl_type(v) for k, v in (inputs or {}).items()}
    optional_inputs = {k: decl_type(v) for k, v in (optional_inputs or {}).items()}
    outputs = {k: decl_type(v, output=True) for k, v in (outputs or {}).items()}
    if not outputs:
        raise RegistryError(f"{name}: at least one output")
    for o, t in outputs.items():
        if isinstance(t, Like):
            bad = [n for n in t.inputs if n not in inputs and n not in optional_inputs]
            if bad:
                raise RegistryError(f"{name}: output {o} is {t}, but {bad} are not inputs")
            if not any(n in inputs for n in t.inputs):
                raise RegistryError(f"{name}: output {o} is {t}; at least one of them must be a "
                                    "required input")
    default_output = default_output or next(iter(outputs))
    if default_output not in outputs:
        raise RegistryError(f"{name}: default_output {default_output!r} not in outputs")
    clash = set(inputs) & set(optional_inputs)
    if clash:
        raise RegistryError(f"{name}: {sorted(clash)} both required and optional")
    reserved = {"ctx", "params", "table", "coverage", "island_id"}
    for n in list(inputs) + list(optional_inputs) + list(outputs):
        if not _NAME_RE.match(n) or n in reserved:
            raise RegistryError(f"{name}: field name {n!r} is invalid or reserved")
    plist = []
    for pname, p in (params or {}).items():
        if not isinstance(p, Param):
            raise RegistryError(f"{name}.{pname}: not a Param ({p!r})")
        if not _NAME_RE.match(pname) or pname in reserved or pname.startswith("has_"):
            raise RegistryError(f"{name}: parameter name {pname!r} is invalid or reserved")
        if pname in inputs or pname in optional_inputs:
            raise RegistryError(f"{name}: {pname!r} is both a parameter and an input")
        plist.append(p.bind(pname))
    if passes is None and not wgsl:
        raise RegistryError(f"{name}: wgsl= is required for a single-pass node")
    if passes is not None and not kernels:
        raise RegistryError(f"{name}: a multi-pass node lists its kernels in kernels=")
    if (table is None) != (table_type is None):
        raise RegistryError(f"{name}: table= and table_type= go together")
    decl = NodeDecl(
        name=name, category=category, version=version, params=tuple(plist), inputs=inputs,
        optional_inputs=optional_inputs, outputs=outputs, default_output=default_output,
        tileable=bool(tileable), res_stable=bool(res_stable), neighbourhood=bool(neighbourhood),
        wgsl=wgsl, entry=entry, reference=reference, doc=doc, ranges=ranges, passes=passes,
        table=table, table_type=table_type, hook=hook, tests=tests or TestSpec(), module=module,
        extra_kernels=tuple(kernels), output_sizes=dict(output_sizes) if output_sizes else None,
        hidden=bool(hidden), replaced_by=replaced_by)
    if passes is None:
        decl.kernel()  # validates the uniform layout now
    return decl


# --------------------------------------------------------------------------
# The global registry


_GLOBAL = Registry()
_loaded = False


def node(name: str, **kw):
    """Declare a node in the global registry (internals 2.1)."""
    return _GLOBAL.node(name, **kw)


def get_registry() -> Registry:
    """The global registry with every module under ``patina.tex.nodes`` imported."""
    global _loaded
    if not _loaded:
        import patina.tex.nodes as pkg

        for m in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda m: m.name):
            if not m.name.startswith("_"):
                importlib.import_module(f"{pkg.__name__}.{m.name}")
        from patina.tex import atlas_modes  # the atlas forms of the filters

        atlas_modes.install(_GLOBAL)
        # only now: a failed import raises again on the next call instead of leaving a partial
        # registry behind
        _loaded = True
    return _GLOBAL
