"""Asset recipes (`*.asset`): the mesh half of the recipe language.

Same syntax and whitelist as texture recipes (`patina.lang.parser`), compiled by a small interpreter of
its own into an asset IR document whose `mesh` record the Blender worker builds (docs/mesh.md,
internals 5.6). Value types added here: `Profile2D`, `Part` (a shape) and `Mesh`.

The texture side of an asset (`fbm3d`, `triplanar`, mesh maps, `material(...)`) is carried through
this interpreter as opaque values and compiled by a second pass, `patina.lang.atlas_interp`, into the
document's `nodes`. Its errors do not stop `patina mesh` from building the geometry.
"""

from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from patina.core.diagnostics import Diagnostic, Related, Span, has_errors, sort_diagnostics
from patina.lang.ir import canonical, sha256_hex
from patina.lang.parser import Parsed, parse
from patina.lang.sig import suggest
from patina.model.looks import LOOKS
from patina.model.place import places
from patina.model.registry import builders

MAX_SOURCE_BYTES = 128 * 1024
MAX_EXPANSIONS = 10_000
MAX_DEPTH = 32
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
MATERIAL_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]{0,63}$")
ANCHORS = ("center", "bottom_center", "top_center", "min_corner")
ALWAYS_MAPS = ("position", "position_normalized", "world_normal", "id", "ambient_occlusion", "curvature", "convexity", "concavity", "thickness", "runs", "run_start",
               "normal_ws", "part_id", "material_id", "island_id", "piece_id", "coverage")
BAKE_MAPS = ("ao", "edge_convex", "edge_concave")
# export(...) (docs/asset-export.md): the defaults of `patina export FILE.asset`; flags override it.
EXPORT_SIG = [("format", "choice:usda,glb,usda+glb", "usda+glb"),
              ("profile", "choice:remix:fallout4,remix:metres", "remix:fallout4"), ("replaces", "meshhash", None),
              ("textures", "choice:dds", "dds"), ("double_sided", "bool", False),
              ("subsets", "choice:none,parts,materials", "none"), ("displacement", "bool", False)]
GHOST_EXTS = (".usd", ".usda", ".usdc")
GHOST_PROFILES = ("remix:fallout4", "metres", "stage")


# --------------------------------------------------------------------------- values


class Val:
    kind = "value"


@dataclass
class Num(Val):
    v: float | int
    kind = "number"


@dataclass
class Str(Val):
    v: str
    kind = "string"


@dataclass
class Seq(Val):
    items: list
    kind = "list"


@dataclass
class Bool(Val):
    v: bool
    kind = "bool"


@dataclass
class Profile(Val):
    points: list
    closed: bool
    fn: str
    kind = "Profile2D"


@dataclass
class Shape(Val):
    op: str
    args: dict
    material: str | None
    inputs: list
    span: Span
    name: str | None = None
    xf: dict = field(default_factory=dict)
    post: list = field(default_factory=list)
    kind = "Part"

    def record(self) -> dict:
        r: dict[str, Any] = {"op": self.op, "args": self.args}
        if self.material is not None:
            r["material"] = self.material
        if self.inputs:
            r["inputs"] = [s.record() for s in self.inputs]
        xf = {k: self.xf[k] for k in ("at", "rotate", "scale") if k in self.xf}
        if xf:
            r["xf"] = xf
        if self.post:
            r["post"] = list(self.post)
        return r

    def materials(self, out: list) -> list:
        if self.inputs:
            for s in self.inputs:
                s.materials(out)
        else:
            m = self.material or "default"
            if m not in out:
                out.append(m)
        return out


@dataclass
class Built(Shape):
    """What a builder of patina.model makes: a finished thing with its own textures. It is moved and copied like a part."""
    kind = "finished model"


@dataclass
class MeshVal(Val):
    parts: list           # [(name, Shape, span)]
    record: dict
    materials: list
    bake: list
    span: Span
    kind = "Mesh"


@dataclass
class Atlas(Val):
    params: dict
    kind = "atlas"


@dataclass
class Ghost(Val):
    """A capture ghost: the original game mesh from a USD file (docs/mesh-bake.md)."""
    path: str
    prim: str | None
    profile: str
    span: Span
    kind = "capture ghost"

    def record(self) -> dict:
        return {"path": self.path, "prim": self.prim, "profile": self.profile}


@dataclass
class Deferred(Val):
    """A value carried through but never compiled: texture-side items and the result of align_to."""
    what: str
    kind = "texture value"


@dataclass
class Macro(Val):
    node: ast.FunctionDef
    defaults: list
    kind = "def"


class Poison(Val):
    kind = "error"


POISON = Poison()


# --------------------------------------------------------------------------- signatures

# kinds: num, num+ (>0), num0 (>=0), int, vec2+, vec3, vec3+, anchor, str, bool, profile, cprofile, shape,
# points2, points3, axes, shapes, strs, atlas, angle
P = tuple  # (name, kind, default, lo, hi)
REQ = object()

SIGS: dict[str, list] = {
    "box": [P(("size", "vec3+", (1.0, 1.0, 1.0))), P(("anchor", "anchor", "center")),
            P(("bevel", "num0", 0.0)), P(("segments", "int", 2, 1, 16)), P(("material", "material", None)),
            P(("name", "name", None))],
    "cylinder": [P(("radius", "num+", 0.5)), P(("height", "num+", 1.0)), P(("segments", "int", 32, 3, 256)),
                 P(("anchor", "anchor", "bottom_center")), P(("bevel", "num0", 0.0)),
                 P(("bevel_segments", "int", 2, 1, 16)), P(("material", "material", None)), P(("name", "name", None))],
    "sphere": [P(("radius", "num+", 0.5)), P(("segments", "int", 32, 3, 256)), P(("rings", "int", 16, 2, 256)),
               P(("anchor", "anchor", "center")), P(("material", "material", None)), P(("name", "name", None))],
    "plane": [P(("size", "vec2+", (1.0, 1.0))), P(("anchor", "anchor", "center")),
              P(("material", "material", None)), P(("name", "name", None))],
    "lathe": [P(("profile", "profile", REQ)), P(("segments", "int", 32, 3, 256)),
              P(("angle", "num", 360.0, 0.0, 360.0)), P(("material", "material", None)), P(("name", "name", None))],
    "extrude": [P(("profile", "cprofile", REQ)), P(("depth", "num+", REQ)), P(("material", "material", None)),
                P(("name", "name", None))],
    "sweep": [P(("profile", "cprofile", REQ)), P(("path", "points3", REQ)), P(("fillet", "num0", 0.0)),
              P(("fillet_segments", "int", 4, 1, 32)), P(("material", "material", None)), P(("name", "name", None))],
    "bevel": [P(("shape", "shape", REQ)), P(("width", "num+", REQ)), P(("segments", "int", 2, 1, 16)),
              P(("angle", "num", 30.0, 1.0, 179.0)), P(("name", "name", None))],
    "subdivide": [P(("shape", "shape", REQ)), P(("levels", "int", 1, 1, 4)), P(("smooth", "bool", True)),
                  P(("name", "name", None))],
    "boolean": [P(("a", "shape", REQ)), P(("b", "shape", REQ)),
                P(("operation", "choice:difference,union,intersect", "difference")),
                P(("solver", "choice:manifold,exact,float", "manifold")), P(("name", "name", None))],
    # profiles
    "rect": [P(("size", "vec2+", REQ)), P(("center", "vec2", (0.0, 0.0)))],
    "rounded_rect": [P(("size", "vec2+", REQ)), P(("r", "num0", REQ)), P(("center", "vec2", (0.0, 0.0))),
                     P(("segments", "int", 4, 1, 32))],
    "circle": [P(("r", "num+", REQ)), P(("segments", "int", 32, 3, 256)), P(("center", "vec2", (0.0, 0.0)))],
    "polygon": [P(("points", "points2", REQ))],
    "polyline": [P(("points", "points2", REQ))],
    # paths (lists of 3D points for sweep)
    "spiral": [P(("r0", "num0", REQ)), P(("r1", "num0", REQ)), P(("turns", "num", REQ, 0.05, 50.0)),
               P(("center", "vec3", (0.0, 0.0, 0.0))), P(("plane", "choice:xz,xy,yz", "xz")),
               P(("start", "num", 0.0)), P(("rise", "num", 0.0)), P(("segments", "int", 24, 4, 256))],
    # the mesh and its settings
    "mesh": [P(("parts", "shapes", REQ)), P(("uv", "atlas", None)), P(("bake", "strs", ())),
             P(("edge_angle", "num", 20.0, 1.0, 179.0)), P(("ao_distance", "num+", 0.2, 0.0, 10.0)),
             P(("ao_samples", "int", 128, 1, 4096)), P(("edge_max", "num+", 0.05, 0.0, 1.0)),
             P(("hidden", "choice:keep,drop", "keep")), P(("lighter", "num", 0.0, 0.0, 0.1)), P(("keep", "strs", ()))],
    # capture ghost and alignment
    "capture": [P(("path", "path", REQ)), P(("prim", "prim", None)),
                P(("profile", "choice:" + ",".join(GHOST_PROFILES), "remix:fallout4"))],
    "align_to": [P(("ghost", "ghost", REQ)), P(("anchor", "anchor", "bottom_center")), P(("axes", "axes", "xyz"))],
    "export": [P(x) for x in EXPORT_SIG],
    "model": [P(("parts", "models", REQ)), P(("looks", "looks", ()))],
    "atlas": [P(("resolution", "int", 2048, 64, 16384)), P(("texel_density", "num+", None)),
              P(("padding", "int", 8, 0, 64))],
}
PRIMITIVES = ("box", "cylinder", "sphere", "plane", "lathe", "extrude", "sweep")
COMBINERS = ("bevel", "subdivide", "boolean")
PROFILES = ("rect", "rounded_rect", "circle", "polygon", "polyline")
PATHS = ("spiral",)
SHAPE_METHODS = ("at", "rotate", "scale", "array", "radial", "mirror")
MESH_METHODS = ("part_mask", "material_mask", "angle", "radius", "edge_wear", "dirt", "dust", "streaks")
AXIS_METHODS = ("angle", "radius")
BUILDERS = tuple(builders())           # chain_link(...), ...: patina/model
for _b in builders().values():
    SIGS[_b.name] = [P((k, x.lang_kind, x.default, x.lo, x.hi)) for k, x in _b.settings.items()] + [P(("name", "name", None))]
MESH_NAMES = frozenset(SIGS) | {"mesh"}


def signature(name: str) -> str:
    parts = []
    for p in SIGS[name]:
        pname, _, default = p[:3]
        if default is REQ:
            parts.append(pname)
        elif default is None:
            continue
        else:
            d = default
            if isinstance(d, tuple):
                d = "(" + ", ".join(_fmt(x) for x in d) + ")"
            elif isinstance(d, str):
                d = f'"{d}"'
            elif isinstance(d, bool):
                d = str(d)
            else:
                d = _fmt(d)
            parts.append(f"{pname}={d}")
    if any(p[0] == "material" for p in SIGS[name]):
        parts.append('material="default"')
    if any(p[0] == "name" for p in SIGS[name]):
        parts.append("name=None")
    return f"{name}({', '.join(parts)})"


def _fmt(x) -> str:
    if isinstance(x, float) and x == int(x):
        return str(int(x))
    return str(x)


# --------------------------------------------------------------------------- results


@dataclass
class AssetResult:
    ir: dict | None
    diagnostics: list[Diagnostic]
    file: str
    part_spans: dict = field(default_factory=dict)       # part name -> span of its list item
    mesh_ok: bool = False                                # the mesh record has no errors of its own
    texture_diagnostics: list = field(default_factory=list)  # from the texture half (atlas material)

    def texture_side(self, d: Diagnostic) -> bool:
        """The diagnostic belongs to the texture half: it does not stop the mesh from building."""
        return any(d is t for t in self.texture_diagnostics)

    @property
    def ok(self) -> bool:
        return not has_errors(self.diagnostics)

    @property
    def mesh(self) -> dict | None:
        return self.ir.get("mesh") if self.ir else None

    @property
    def model(self) -> dict | None:
        """The record of model([...]) (patina.model.build), when the recipe has that instead of a mesh."""
        return self.ir.get("model") if self.ir else None

    def build_record(self) -> dict | None:
        m = self.mesh
        if m is None:
            return None
        return {"edge_angle": m["edge_angle"], "parts": m["parts"], **({"clean": m["clean"]} if "clean" in m else {})}

    @property
    def mesh_hash(self) -> str | None:
        r = self.build_record()
        return sha256_hex(canonical(r)) if r is not None else None


class _Abort(Exception):
    pass


class _Frame:
    def __init__(self, name: str, span: Span):
        self.name, self.span = name, span


# --------------------------------------------------------------------------- interpreter


class AssetInterp:
    def __init__(self, parsed: Parsed, registry: Any = None):
        self.src = parsed.source
        self.file = parsed.source.file
        self.tree = parsed.tree
        self.diags: list[Diagnostic] = []
        self.globals: dict[str, Val] = {}
        self.mesh: MeshVal | None = None
        self.model: list | None = None     # [(name, Built, span)]
        self.looks: dict[str, str] = {}
        self.texture_side: Span | None = None      # the first material(...)
        self.mesh_errors = 0
        self.texture_names = self._texture_names(registry)
        self.frames: list[_Frame] = []
        self.expansions = 0
        self.seed = 0
        self.part_spans: dict[str, Span] = {}
        self._in_mesh = True     # errors count against the mesh until a texture-side construct is entered
        self.capture: Ghost | None = None
        self.align: dict | None = None
        self.export: dict | None = None

    @staticmethod
    def _texture_names(registry) -> set[str]:
        from patina.lang.sig import LANGUAGE_NAMES, PENDING

        names = set(PENDING) | set(LANGUAGE_NAMES) | {"add", "subtract", "keep", "replace", "height_max",
                                                       "height_min", "height_blend", "mix", "triplanar"}
        if registry is None:
            try:
                from patina.core.registry import get_registry

                registry = get_registry()
            except Exception:  # pragma: no cover - registry import problems surface elsewhere
                registry = None
        if registry is not None:
            try:
                names |= set(registry.names())
            except Exception:  # pragma: no cover
                pass
        return names

    # diagnostics ---------------------------------------------------------

    def span(self, node: ast.AST) -> Span:
        return self.src.span(node)

    def err(self, code: str, span: Span | None, message: str, hint: str | None = None, data: dict | None = None,
            mesh: bool = True) -> Poison:
        related = []
        if self.frames:
            related = [Related(f"called from def '{f.name}'", self.file, f.span) for f in reversed(self.frames)]
        self.diags.append(Diagnostic(code, message, hint, self.file, span, related=related, data=data))
        if mesh and code.startswith("E") and self._in_mesh:
            self.mesh_errors += 1
        return POISON

    # statements ------------------------------------------------------------

    def run(self) -> None:
        for s in self.tree.body:
            try:
                self.stmt(s, self.globals, top=True)
            except _Abort:
                return

    def stmt(self, s: ast.stmt, scope: dict, top: bool) -> None:
        if isinstance(s, ast.Assign):
            t = s.targets[0]
            if isinstance(t, ast.Name):
                v = self.eval(s.value, scope, assigned_to=t.id)
                self.assign(t, v, scope)
            elif isinstance(t, (ast.Tuple, ast.List)):
                if not isinstance(s.value, (ast.Tuple, ast.List)) or len(s.value.elts) != len(t.elts):
                    self.err("E106", self.span(s), f"cannot unpack into {len(t.elts)} names",
                             f"write {len(t.elts)} values on the right: a, b = 1, 2")
                    for e in t.elts:
                        if isinstance(e, ast.Name):
                            scope[e.id] = POISON
                    return
                vals = [self.eval(e, scope) for e in s.value.elts]
                for name, v in zip(t.elts, vals):
                    self.assign(name, v, scope)
        elif isinstance(s, ast.Expr):
            v = s.value
            if isinstance(v, ast.Constant):
                return
            self.eval(v, scope, statement=True)
        elif isinstance(s, ast.FunctionDef):
            defaults = [self.eval(d, scope) for d in s.args.defaults]
            scope[s.name] = Macro(s, defaults)

    def assign(self, t: ast.Name, v: Val, scope: dict) -> None:
        name = t.id
        if name in MESH_NAMES or name in ("material", "layer", "surface"):
            self.err("E105", self.span(t), f"'{name}' hides the {name}() function", "pick another name")
            return
        if name == "seed":
            if isinstance(v, Num) and float(v.v) == int(v.v) and 0 <= v.v < 2**32:
                self.seed = int(v.v)
            else:
                self.err("E105", self.span(t), "seed must be a whole number from 0 to 4294967295")
            return
        scope[name] = v

    # expressions -----------------------------------------------------------

    def eval(self, e: ast.expr, scope: dict, assigned_to: str | None = None, statement: bool = False) -> Val:
        if isinstance(e, ast.Constant):
            v = e.value
            if isinstance(v, bool):
                return Bool(v)
            if isinstance(v, (int, float)):
                if isinstance(v, float) and not math.isfinite(v):
                    return self.err("E210", self.span(e), "the number is NaN or infinite")
                if isinstance(v, int) and abs(v) > 2**53:
                    return self.err("E205", self.span(e), "whole number too large")
                return Num(v)
            if isinstance(v, str):
                return Str(v)
            return self.err("E204", self.span(e), "this literal is not a value in asset recipes")
        if isinstance(e, ast.Name):
            return self.name(e, scope)
        if isinstance(e, (ast.Tuple, ast.List)):
            return Seq([self.eval(x, scope) for x in e.elts])
        if isinstance(e, ast.UnaryOp):
            v = self.eval(e.operand, scope)
            if isinstance(e.op, ast.UAdd):
                return v
            return self.arith("-", [Num(0), v], self.span(e))
        if isinstance(e, ast.BinOp):
            a = self.eval(e.left, scope)
            b = self.eval(e.right, scope)
            op = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}[type(e.op)]
            return self.arith(op, [a, b], self.span(e))
        if isinstance(e, ast.Attribute):
            return self.attribute(e, scope)
        if isinstance(e, ast.Call):
            return self.call(e, scope, statement=statement)
        return self.err("E101", self.span(e), "not allowed here")  # pragma: no cover - whitelist stops it

    def name(self, e: ast.Name, scope: dict) -> Val:
        n = e.id
        if n in scope:
            return scope[n]
        if n in self.globals:
            return self.globals[n]
        if n in SIGS or n in self.texture_names:
            return self.err("E204", self.span(e), f"{n} is a function; call it: {n}(...)")
        cands = list(scope) + list(self.globals) + list(SIGS)
        sug = suggest(n, cands)
        return self.err("E201", self.span(e), f"unknown name '{n}'",
                        f"did you mean {', '.join(repr(s) for s in sug)}?" if sug else
                        "assign it first, or check the spelling", data={"suggestions": sug} if sug else None)

    def arith(self, op: str, vals: list[Val], span: Span) -> Val:
        if any(isinstance(v, Poison) for v in vals):
            return POISON
        if op == "+" and all(isinstance(v, Seq) for v in vals):
            return Seq(vals[0].items + vals[1].items)        # joins point lists (sweep paths)
        if all(isinstance(v, Num) for v in vals):
            a, b = vals[0].v, vals[1].v
            if op == "/" and b == 0:
                return self.err("E210", span, "division by zero")
            r = {"+": a + b, "-": a - b, "*": a * b, "/": a / b if op == "/" else 0}[op]
            if isinstance(r, float) and not math.isfinite(r):
                return self.err("E210", span, "the result is NaN or infinite")
            return Num(r)
        if any(isinstance(v, Deferred) for v in vals) and all(isinstance(v, (Num, Deferred)) for v in vals):
            return Deferred("arithmetic")
        kinds = " and ".join(v.kind for v in vals)
        return self.err("E204", span, f"cannot use '{op}' on {kinds}",
                        "arithmetic works on numbers (and on texture fields)")

    def attribute(self, e: ast.Attribute, scope: dict) -> Val:
        base = self.eval(e.value, scope)
        if isinstance(base, Poison):
            return POISON
        if isinstance(base, MeshVal):
            return self.mesh_map(base, e.attr, self.span(e))
        if isinstance(base, Deferred):
            return Deferred(base.what + "." + e.attr)
        if isinstance(base, Shape):
            return self.err("E102", self.span(e), f"a part has no attribute '{e.attr}'",
                            "parts have the methods " + ", ".join(f".{m}(...)" for m in SHAPE_METHODS))
        return self.err("E102", self.span(e), f"attribute access on a {base.kind} is not allowed")

    def mesh_map(self, m: MeshVal, attr: str, span: Span) -> Val:
        if attr in ALWAYS_MAPS:
            return Deferred(f"prop.{attr}")
        if attr in BAKE_MAPS:
            if attr not in m.bake:
                return self.err("E410", span, f"'{attr}' is not baked for this mesh",
                                f'add "{attr}" to mesh(bake=[...]) to use it', data={"map": attr}, mesh=False)
            return Deferred(f"prop.{attr}")
        sug = suggest(attr, list(ALWAYS_MAPS + BAKE_MAPS + MESH_METHODS))
        return self.err("E410", span, f"a mesh has no map '{attr}'",
                        "maps: " + ", ".join(ALWAYS_MAPS + BAKE_MAPS) +
                        (f"; did you mean '{sug[0]}'?" if sug else ""), mesh=False)

    # calls -------------------------------------------------------------------

    def call(self, c: ast.Call, scope: dict, statement: bool = False) -> Val:
        span = self.span(c)
        f = c.func
        if isinstance(f, ast.Attribute):
            recv = self.eval(f.value, scope)
            pos = [self.eval(a, scope) for a in c.args]
            kws = {k.arg: (self.eval(k.value, scope), self.span(k)) for k in c.keywords}
            if isinstance(recv, Poison):
                return POISON
            if isinstance(recv, Shape):
                return self.shape_method(recv, f.attr, pos, kws, c, span)
            if isinstance(recv, MeshVal):
                return self.mesh_method(recv, f.attr, pos, kws, c, span)
            if isinstance(recv, Deferred):
                return Deferred(f.attr)
            return self.err("E102", self.span(f), f"a {recv.kind} has no method '{f.attr}'")
        name = f.id
        target = scope.get(name, self.globals.get(name))
        if isinstance(target, Macro):
            return self.call_macro(name, target, c, scope, span)
        if target is not None and not isinstance(target, Macro):
            return self.err("E204", self.span(f), f"'{name}' is a {target.kind}, not a function")
        if name == "material":
            self.texture_side = self.texture_side or span
            self._in_mesh = False
            try:
                for a in c.args:
                    self.eval(a, scope)
                for k in c.keywords:
                    self.eval(k.value, scope)
            finally:
                self._in_mesh = True
            return Deferred("material")   # compiled by patina.lang.atlas_interp
        if name in SIGS:
            if name == "export":          # export settings never make the mesh fail
                self._in_mesh = False
                try:
                    return self.mesh_call(name, c, scope, span)
                finally:
                    self._in_mesh = True
            return self.mesh_call(name, c, scope, span)
        if name in self.texture_names:
            self._in_mesh = False
            try:
                for a in c.args:
                    self.eval(a, scope)
                for k in c.keywords:
                    self.eval(k.value, scope)
            finally:
                self._in_mesh = True
            return Deferred(name)
        sug = suggest(name, list(SIGS) + [n for n in scope if isinstance(scope[n], Macro)])
        return self.err("E201", self.span(f), f"unknown function '{name}'",
                        f"did you mean {', '.join(repr(s) for s in sug)}?" if sug else
                        "mesh functions: " + ", ".join(PRIMITIVES + COMBINERS + PROFILES + PATHS + ("mesh", "atlas")) + "; models: " + ", ".join(BUILDERS + ("model",)),
                        data={"suggestions": sug} if sug else None)

    def call_macro(self, name: str, m: Macro, c: ast.Call, scope: dict, span: Span) -> Val:
        if any(fr.name == name for fr in self.frames):
            chain = " -> ".join([fr.name for fr in self.frames] + [name])
            return self.err("E215", span, f"def '{name}' calls itself ({chain})", "a def cannot call itself")
        self.expansions += 1
        if self.expansions > MAX_EXPANSIONS or len(self.frames) >= MAX_DEPTH:
            self.err("E217", span, "too many def calls", "save shared results in a name")
            raise _Abort()
        params = [a.arg for a in m.node.args.args]
        pos = [self.eval(a, scope) for a in c.args]
        if len(pos) > len(params):
            return self.err("E213", span, f"def '{name}' takes {len(params)} arguments, {len(pos)} given")
        local: dict[str, Val] = dict(zip(params, pos))
        for k in c.keywords:
            if k.arg not in params:
                return self.err("E202", self.span(k), f"def '{name}' has no parameter '{k.arg}'",
                                f"parameters: {', '.join(params)}")
            if k.arg in local:
                return self.err("E213", self.span(k), f"'{k.arg}' given twice")
            local[k.arg] = self.eval(k.value, scope)
        nd = len(m.defaults)
        for i, p in enumerate(params):
            if p not in local:
                j = i - (len(params) - nd)
                if j >= 0:
                    local[p] = m.defaults[j]
                else:
                    return self.err("E203", span, f"def '{name}' needs '{p}'")
        self.frames.append(_Frame(name, span))
        try:
            ret = POISON
            for s in m.node.body:
                if isinstance(s, ast.Return):
                    ret = self.eval(s.value, local)
                else:
                    self.stmt(s, local, top=False)
            return ret
        finally:
            self.frames.pop()

    def bind(self, name: str, c: ast.Call, scope: dict, span: Span):
        """Evaluate and bind the arguments of a mesh function: {param: (value, span)} or None on error."""
        sig = SIGS[name]
        order = [p[0] for p in sig]
        out: dict[str, tuple[Val, Span]] = {}
        for i, a in enumerate(c.args):
            v = self.eval(a, scope)
            if i >= len(order):
                self.err("E213", self.span(a), f"{name}() takes at most {len(order)} positional arguments",
                         signature(name))
                return None
            out[order[i]] = (v, self.span(a))
        for k in c.keywords:
            v = self.eval(k.value, scope)
            if k.arg not in order:
                sug = suggest(k.arg, order)
                self.err("E202", self.span(k), f"{name}(): unknown parameter '{k.arg}'",
                         (f"did you mean '{sug[0]}'? " if sug else "") + "signature: " + signature(name),
                         data={"param": k.arg, "suggestions": sug})
                return None
            if k.arg in out:
                self.err("E213", self.span(k), f"{name}(): '{k.arg}' given twice", signature(name))
                return None
            out[k.arg] = (v, self.span(k))
        return out

    def mesh_call(self, name: str, c: ast.Call, scope: dict, span: Span) -> Val:
        bound = self.bind(name, c, scope, span)
        if bound is None:
            return POISON
        vals: dict[str, Any] = {}
        ok = True
        for p in SIGS[name]:
            pname, kind, default = p[0], p[1], p[2]
            lo = p[3] if len(p) > 3 else None
            hi = p[4] if len(p) > 4 else None
            if pname not in bound:
                if default is REQ:
                    self.err("E203", span, f"{name}() needs '{pname}'", "signature: " + signature(name))
                    ok = False
                    continue
                vals[pname] = list(default) if isinstance(default, tuple) else default
                continue
            v, vspan = bound[pname]
            r = self.coerce(name, pname, kind, v, vspan, lo, hi)
            if r is _BAD:
                ok = False
            else:
                vals[pname] = r
        if not ok:
            return POISON
        if name in BUILDERS:
            return Built(name, {k: v for k, v in vals.items() if k != "name"}, None, [], span, name=vals["name"])
        return getattr(self, "make_" + ("shape" if name in PRIMITIVES or name in COMBINERS else name))(
            name, vals, c, span)

    def coerce(self, fname: str, pname: str, kind: str, v: Val, span: Span, lo=None, hi=None):
        where = f"{fname}(): '{pname}'"
        if isinstance(v, Poison):
            return _BAD
        if isinstance(v, Deferred):
            self.err("E204", span, f"{where} takes a mesh value, not a texture value")
            return _BAD

        def number(x: Val, positive=False, nonneg=False):
            if not isinstance(x, Num):
                self.err("E204", span, f"{where} must be a number, not a {x.kind}")
                return _BAD
            f = float(x.v)
            if positive and f <= 0:
                self.err("E205", span, f"{where} must be above 0 (metres), got {_fmt(f)}")
                return _BAD
            if nonneg and f < 0:
                self.err("E205", span, f"{where} cannot be negative, got {_fmt(f)}")
                return _BAD
            if (lo is not None and f < lo) or (hi is not None and f > hi):
                self.err("E205", span, f"{where} = {_fmt(f)} is outside {_fmt(lo)} to {_fmt(hi)}")
                return _BAD
            return f

        def vec(x: Val, n: int, positive=False):
            if not isinstance(x, Seq) or len(x.items) != n:
                self.err("E204", span, f"{where} must be {n} numbers in parentheses, like "
                                       f"({', '.join(['0.1'] * n)})")
                return _BAD
            out = []
            for it in x.items:
                if not isinstance(it, Num):
                    self.err("E204", span, f"{where} must hold numbers, not a {it.kind}")
                    return _BAD
                f = float(it.v)
                if positive and f <= 0:
                    self.err("E205", span, f"{where} must be positive sizes in metres, got {_fmt(f)}")
                    return _BAD
                out.append(f)
            return out

        if kind == "num":
            return number(v)
        if kind == "num+":
            return number(v, positive=True)
        if kind == "num0":
            return number(v, nonneg=True)
        if kind == "int":
            if not isinstance(v, Num) or float(v.v) != int(v.v):
                self.err("E206", span, f"{where} must be a whole number")
                return _BAD
            i = int(v.v)
            if not lo <= i <= hi:
                self.err("E205", span, f"{where} = {i} is outside {lo} to {hi}")
                return _BAD
            return i
        if kind == "bool":
            if not isinstance(v, Bool):
                self.err("E204", span, f"{where} must be True or False")
                return _BAD
            return v.v
        if kind in ("vec2", "vec2+"):
            return vec(v, 2, kind.endswith("+"))
        if kind in ("vec3", "vec3+"):
            return vec(v, 3, kind.endswith("+"))
        if kind == "anchor" or kind.startswith("choice:"):
            choices = ANCHORS if kind == "anchor" else tuple(kind[7:].split(","))
            if not isinstance(v, Str) or v.v not in choices:
                got = f"'{v.v}'" if isinstance(v, Str) else f"a {v.kind}"
                self.err("E205", span, f"{where} must be one of {', '.join(repr(c) for c in choices)}; got {got}")
                return _BAD
            return v.v
        if kind in ("name", "material"):
            rx = NAME_RE if kind == "name" else MATERIAL_RE
            if not isinstance(v, Str) or not rx.match(v.v):
                self.err("E406", span, f"{where} must be a name made of letters, digits and '_' "
                                       f"(at most 64, not starting with a digit)")
                return _BAD
            return v.v
        if kind in ("profile", "cprofile"):
            if not isinstance(v, Profile):
                self.err("E204", span, f"{where} must be a 2D profile: " + ", ".join(f"{p}(...)" for p in PROFILES))
                return _BAD
            if kind == "cprofile" and not v.closed:
                self.err("E407", span, f"{where} must be a closed profile; polyline() is open",
                         "use polygon(points=[...]) or rect/rounded_rect/circle")
                return _BAD
            return v
        if kind == "shape":
            if isinstance(v, Built):
                self.err("E417", span, f"{where} is {v.op}(...), a finished model: it cannot be cut, bevelled or joined",
                         "models are only moved and copied: .at, .rotate, .scale, .array, .radial, .mirror")
                return _BAD
            if not isinstance(v, Shape):
                self.err("E204", span, f"{where} must be a part (box(...), lathe(...), ...), not a {v.kind}")
                return _BAD
            return v
        if kind in ("points2", "points3"):
            n = int(kind[-1])
            if not isinstance(v, Seq) or len(v.items) < 2 or len(v.items) > 4096:
                self.err("E204", span, f"{where} must be a list of 2 to 4096 points")
                return _BAD
            out = []
            for it in v.items:
                r = vec(it, n) if isinstance(it, Seq) else _bad_point(self, span, where, n)
                if r is _BAD:
                    return _BAD
                out.append(r)
            return out
        if kind == "shapes":
            if not isinstance(v, Seq):
                self.err("E409", span, f"{where} must be a list of parts: parts=[body, lid]")
                return _BAD
            return v
        if kind == "models":
            return v if isinstance(v, Seq) else Seq([v])
        if kind == "looks":
            out = {}
            for x in v.items if isinstance(v, Seq) else [v]:
                if not isinstance(x, Seq) or len(x.items) != 2 or not all(isinstance(y, Str) for y in x.items) or not x.items[1].v.endswith(".pat"):
                    self.err("E204", span, f"{where} must be pairs of a texture's name and your own recipe for it",
                             'like looks=[("fence_wire", "my_wire.pat")]')
                    return _BAD
                k, f = (y.v for y in x.items)
                if k not in LOOKS:
                    sug = suggest(k, list(LOOKS))
                    self.err("E205", span, f"{where}: no texture is called '{k}'", (f"did you mean '{sug[0]}'? " if sug else "") + "they are: " + ", ".join(LOOKS))
                    return _BAD
                out[k] = f
            return out
        if kind == "strs":
            if not isinstance(v, Seq) or not all(isinstance(x, Str) for x in v.items):
                self.err("E204", span, f"{where} must be a list of names, like [\"ao\", \"edge_convex\"]")
                return _BAD
            return [x.v for x in v.items]
        if kind == "path":
            if not isinstance(v, Str) or not v.v.lower().endswith(GHOST_EXTS):
                self.err("E414", span, f"{where} must be the path of a USD file ({', '.join(GHOST_EXTS)})",
                         "a capture's mesh file, for example \"captures/meshes/mesh_683E86E4F49FBCCE.usda\"",
                         mesh=False)
                return _BAD
            return v.v
        if kind == "prim":
            if not isinstance(v, Str) or not v.v.startswith("/") or any(ch.isspace() for ch in v.v):
                self.err("E414", span, f"{where} must be an absolute prim path, like \"/RootNode/meshes/mesh_X/mesh\"",
                         mesh=False)
                return _BAD
            return v.v
        if kind == "ghost":
            if not isinstance(v, Ghost):
                self.err("E204", span, f"{where} must be a capture ghost: capture(\"...usda\")", mesh=False)
                return _BAD
            return v
        if kind == "axes":
            if not isinstance(v, Str) or not v.v or any(ch not in "xyz" for ch in v.v) or len(set(v.v)) != len(v.v):
                self.err("E205", span, f"{where} must be axis letters from 'xyz', like \"xy\"", mesh=False)
                return _BAD
            return "".join(ch for ch in "xyz" if ch in v.v)
        if kind == "meshhash":
            if not isinstance(v, Str) or not re.fullmatch(r"(?:mesh_)?[0-9A-Fa-f]{16}", v.v):
                self.err("E205", span, f"{where} must be a captured mesh's hash: \"mesh_\" and 16 hex digits",
                         "for example \"mesh_683E86E4F49FBCCE\"", mesh=False)
                return _BAD
            return "mesh_" + v.v[-16:].upper()
        if kind == "atlas":
            if not isinstance(v, Atlas):
                self.err("E204", span, f"{where} must be atlas(...)")
                return _BAD
            return v
        raise AssertionError(kind)  # pragma: no cover

    # constructors --------------------------------------------------------

    def make_shape(self, name: str, vals: dict, c: ast.Call, span: Span) -> Val:
        if name in PRIMITIVES:
            args = {}
            for p in SIGS[name]:
                k = p[0]
                if k in ("material", "name"):
                    continue
                v = vals[k]
                if isinstance(v, Profile):
                    v = {"points": v.points, "closed": v.closed}
                if k == "path":            # a joined path repeats the join point: keep one
                    v = [q for i, q in enumerate(v) if i == 0 or
                         max(abs(q[j] - v[i - 1][j]) for j in range(3)) > 1e-9]
                    if len(v) < 2:
                        return self.err("E205", span, f"{name}(): the path needs 2 distinct points")
                args[k] = v
            chk = self.check_prim(name, args, span)
            if chk is not None:
                return chk
            return Shape(name, args, vals.get("material"), [], span, name=vals.get("name"))
        inputs = [vals["a"], vals["b"]] if name == "boolean" else [vals["shape"]]
        args = {p[0]: vals[p[0]] for p in SIGS[name] if p[0] not in ("shape", "a", "b", "name")}
        if name == "boolean" and args["operation"] in ("difference", "intersect"):
            inputs[1] = self.cutter_material(inputs[0], inputs[1], args["operation"], span)
        return Shape(name, args, None, inputs, span, name=vals.get("name"))

    def cutter_material(self, a: Shape, b: Shape, op: str, span: Span) -> Shape:
        """The faces a cutter leaves (the walls of a hole) take the target's material when the
        cutter has none of its own and the target has one slot; with several slots, W416."""
        if not _no_material(b):
            return b
        mats = a.materials([])
        if mats == ["default"]:
            return b
        if len(mats) == 1:
            return _with_material(b, mats[0])
        self.err("W416", span, f"boolean(..., operation=\"{op}\"): the cutter has no material, and the shape it "
                               f"cuts has {len(mats)} ({', '.join(mats)}), so the faces it cuts get the slot "
                               "'default'",
                 f"give the cutter the material its cut faces should have: material=\"{mats[0]}\"",
                 data={"materials": mats})
        return b

    def check_prim(self, name: str, a: dict, span: Span) -> Val | None:
        if name == "box" and a["bevel"] >= min(a["size"]) / 2:
            return self.err("E205", span, f"box(): bevel {_fmt(a['bevel'])} must be less than half the smallest "
                                          f"side ({_fmt(min(a['size']) / 2)})")
        if name == "cylinder" and a["bevel"] > 0 and a["bevel"] >= min(a["radius"], a["height"] / 2):
            return self.err("E205", span, "cylinder(): bevel must be less than the radius and half the height")
        if name == "lathe":
            pts = a["profile"]["points"]
            if any(p[0] < 0 for p in pts):
                return self.err("E407", span, "lathe(): profile points are (radius, height); radius cannot be "
                                              "negative", "keep every x >= 0; x = 0 is on the axis")
            closed = a["profile"]["closed"]
            loop = pts if closed else pts + [[0.0, pts[-1][1]], [0.0, pts[0][1]]]
            if abs(_area(loop)) < 1e-12:
                return self.err("E407", span, "lathe(): the profile encloses no area")
        if name == "extrude" and abs(_area(a["profile"]["points"])) < 1e-12:
            return self.err("E407", span, "extrude(): the profile encloses no area")
        return None

    def make_rect(self, name, vals, c, span):
        return self._rr(vals["size"], 0.0, vals["center"], 1, "rect", span)

    def make_rounded_rect(self, name, vals, c, span):
        if vals["r"] > min(vals["size"]) / 2 + 1e-12:
            return self.err("E205", span, f"rounded_rect(): r {_fmt(vals['r'])} is more than half the smaller side")
        return self._rr(vals["size"], vals["r"], vals["center"], vals["segments"], "rounded_rect", span)

    def _rr(self, size, r, center, segs, fn, span):
        hx, hy = size[0] / 2, size[1] / 2
        cx, cy = center
        pts: list[list[float]] = []
        if r <= 0:
            pts = [[cx - hx, cy - hy], [cx + hx, cy - hy], [cx + hx, cy + hy], [cx - hx, cy + hy]]
        else:
            corners = [(hx - r, -hy + r, -90.0), (hx - r, hy - r, 0.0), (-hx + r, hy - r, 90.0),
                       (-hx + r, -hy + r, 180.0)]
            for ox, oy, a0 in corners:
                for k in range(segs + 1):
                    co, si = _cos_sin(a0 + 90.0 * k / segs)
                    pts.append([cx + ox + r * co, cy + oy + r * si])
        return Profile(_clean(pts, True), True, fn)

    def make_circle(self, name, vals, c, span):
        r, n, (cx, cy) = vals["r"], vals["segments"], vals["center"]
        pts = []
        for k in range(n):
            co, si = _cos_sin(360.0 * k / n)
            pts.append([cx + r * co, cy + r * si])
        return Profile(_clean(pts, True), True, "circle")

    def make_polygon(self, name, vals, c, span):
        pts = _clean([list(p) for p in vals["points"]], True)
        if len(pts) < 3 or abs(_area(pts)) < 1e-12:
            return self.err("E407", span, "polygon(): needs at least 3 distinct points that enclose an area")
        return Profile(pts, True, "polygon")

    def make_polyline(self, name, vals, c, span):
        pts = _clean([list(p) for p in vals["points"]], False)
        if len(pts) < 2:
            return self.err("E407", span, "polyline(): needs at least 2 distinct points")
        return Profile(pts, False, "polyline")

    def make_spiral(self, name, vals, c, span):
        """A planar spiral (r0 to r1 over `turns`), a helix with `rise`; angle 0 on the plane's first axis,
        90 on its second; `rise` moves along the third axis (y for "xz")."""
        u, v, w = {"xz": (0, 2, 1), "xy": (0, 1, 2), "yz": (1, 2, 0)}[vals["plane"]]
        n = max(2, math.ceil(vals["segments"] * vals["turns"]))
        if n + 1 > 4096:
            return self.err("E205", span, f"spiral(): {n + 1} points is more than 4096", "fewer turns or segments")
        pts: list[Val] = []
        prev = None
        for k in range(n + 1):
            t = k / n
            co, si = _cos_sin(vals["start"] + 360.0 * vals["turns"] * t)
            r = vals["r0"] + (vals["r1"] - vals["r0"]) * t
            q = list(vals["center"])
            q[u] += r * co
            q[v] += r * si
            q[w] += vals["rise"] * t
            q = [round(x, 9) + 0.0 for x in q]
            if q != prev:
                pts.append(Seq([Num(x) for x in q]))
            prev = q
        return Seq(pts)

    def make_atlas(self, name, vals, c, span):
        return Atlas(dict(vals))

    def make_capture(self, name, vals, c, span):
        if self.capture is not None:
            return self.err("E415", span, "a recipe has one capture(...); this is the second",
                            "keep the capture of the mesh this asset replaces", mesh=False)
        base = Path(self.file).parent
        path = Path(vals["path"])
        full = path if path.is_absolute() else base / path
        if not full.is_file():
            return self.err("E414", span, f"capture(): no such file: {vals['path']}",
                            f"paths are relative to the recipe's folder ({base})", data={"path": vals["path"]},
                            mesh=False)
        g = Ghost(vals["path"], vals["prim"], vals["profile"], span)
        self.capture = g
        return g

    def make_export(self, name, vals, c, span):
        if self.export is not None:
            return self.err("E214", span, "a recipe has at most one export(...); this is the second", mesh=False)
        self.export = dict(vals)
        return Deferred("export")

    def make_align_to(self, name, vals, c, span):
        if self.align is not None:
            return self.err("E415", span, "a recipe has at most one align_to(...); this is the second",
                            "one alignment moves the whole mesh", mesh=False)
        if self.frames:
            return self.err("E415", span, "align_to(...) cannot be used inside a def", mesh=False)
        self.align = {"anchor": vals["anchor"], "axes": vals["axes"]}
        return Deferred("align_to")

    def make_model(self, name, vals, c, span):
        if self.model is not None or self.mesh is not None:
            return self.err("E409", span, "a recipe has one model(...) or one mesh(...); this is the second", "put everything into one model([...])")
        if self.frames:
            return self.err("E409", span, "model(...) cannot be made inside a def", "make parts in defs; call model(...) at the top level")
        node = next((k.value for k in c.keywords if k.arg == "parts"), c.args[0] if c.args else None)
        items = vals["parts"].items
        elts = node.elts if isinstance(node, (ast.List, ast.Tuple)) else [node] * len(items) if len(items) == 1 else [None] * len(items)
        if not items:
            return self.err("E409", span, "model(): the list is empty", "list what it is made of: model([fence, grass])")
        parts, ok = [], True
        for i, (it, n) in enumerate(zip(items, elts)):
            ispan = self.span(n) if n is not None else span
            if isinstance(it, Built):
                while isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):      # post.at(1, 0, 0) is still the post
                    n = n.func.value
                parts.append((it.name or (n.id if isinstance(n, ast.Name) else f"{it.op}_{i + 1}"), it, ispan))
                continue
            ok = False
            if isinstance(it, Shape):
                self.err("E417", ispan, f"model(): {it.op}(...) is a part for mesh(...), a model takes finished things: " + ", ".join(f"{b}(...)" for b in BUILDERS),
                         "a recipe has either model([...]) or mesh([...])")
            elif not isinstance(it, Poison):
                self.err("E204", ispan, f"model(): the list holds a {it.kind}; every item must be a finished model like {BUILDERS[0]}(...)")
        if not ok:
            return POISON
        self.model, self.looks = parts, vals["looks"] or {}
        self.part_spans = {n: sp for n, _, sp in parts}
        return Deferred("model")

    def model_record(self) -> dict:
        """What patina.model.build takes. The recipe's own seed changes all of its parts."""
        out = [{"name": n, "op": b.op, "args": {**b.args, "seed": (b.args["seed"] + self.seed) % 2**31}, "places": places(b.xf, b.post)} for n, b, _ in self.model]
        return {"parts": out, **({"looks": dict(self.looks)} if self.looks else {})}

    def make_mesh(self, name, vals, c, span):
        if self.model is not None:
            return self.err("E409", span, "a recipe has either mesh(...) or model(...), not both", "make two recipes")
        if self.mesh is not None:
            return self.err("E409", span, "a recipe has one mesh(...); this is the second",
                            "put every part into one mesh(parts=[...])")
        if self.frames:
            return self.err("E409", span, "mesh(...) cannot be made inside a def",
                            "make parts in defs; call mesh(...) at the top level")
        parts_node = next((k.value for k in c.keywords if k.arg == "parts"), c.args[0] if c.args else None)
        items = vals["parts"].items
        elts = parts_node.elts if isinstance(parts_node, (ast.List, ast.Tuple)) else [None] * len(items)
        if not items:
            return self.err("E409", span, "mesh(): parts is empty", "list the parts: parts=[body, lid]")
        parts = []
        names: dict[str, Span] = {}
        ok = True
        for it, node in zip(items, elts):
            ispan = self.span(node) if node is not None else span
            if isinstance(it, Poison):
                ok = False
                continue
            if isinstance(it, Built):
                self.err("E417", ispan, f"mesh(): {it.op}(...) is a finished model with its own textures, not a part for a mesh", f"write model([{pname_of(node, it)}]) instead of mesh(...)")
                ok = False
                continue
            if not isinstance(it, Shape):
                self.err("E204", ispan, f"mesh(): parts holds a {it.kind}; every item must be a part")
                ok = False
                continue
            pname = it.name or (node.id if isinstance(node, ast.Name) else None)
            if pname is None:
                self.err("E404", ispan, "this part has no name",
                         "give it name=\"...\" or assign it to a variable and list the variable")
                ok = False
                continue
            if pname in names:
                self.err("E405", ispan, f"two parts are named '{pname}'", "part names must be unique",
                         data={"name": pname})
                ok = False
                continue
            names[pname] = ispan
            parts.append((pname, it, ispan))
        for b in vals["bake"]:
            if b not in BAKE_MAPS:
                extra = " (it always exists)" if b in ALWAYS_MAPS else ""
                sug = suggest(b, list(BAKE_MAPS))
                self.err("E410", span, f"mesh(): unknown bake '{b}'{extra}",
                         "bakes: " + ", ".join(BAKE_MAPS) + (f"; did you mean '{sug[0]}'?" if sug and not extra else ""))
                ok = False
        if not ok:
            return POISON
        mats: list[str] = []
        for _, s, _ in parts:
            s.materials(mats)
        record = {"edge_angle": vals["edge_angle"],
                  "parts": [{"name": n, "shape": s.record()} for n, s, _ in parts]}
        if vals["hidden"] == "drop" or vals["lighter"]:
            for k in vals["keep"]:
                if k not in names:
                    return self.err("E401", span, f"mesh(keep=...): no part is named '{k}'", "parts: " + ", ".join(names))
            record["clean"] = {"hidden": vals["hidden"] == "drop", "lighter": vals["lighter"], "keep": sorted(vals["keep"])}
        uv = vals["uv"].params if vals["uv"] is not None else None
        m = MeshVal(parts, record, mats, list(vals["bake"]), span)
        m.record["uv"] = uv
        m.record["bake"] = list(vals["bake"])
        m.record["bake_settings"] = {"ao_distance": vals["ao_distance"], "ao_samples": vals["ao_samples"],
                                     "edge_max": vals["edge_max"]}
        self.part_spans = names
        self.mesh = m
        return m

    # methods -----------------------------------------------------------------

    def shape_method(self, s: Shape, m: str, pos, kws, c: ast.Call, span: Span) -> Val:
        if any(isinstance(v, Poison) for v in pos) or any(isinstance(v[0], Poison) for v in kws.values()):
            return POISON
        if m not in SHAPE_METHODS:
            sug = suggest(m, list(SHAPE_METHODS))
            return self.err("E102", self.span(c.func), f"a part has no method '{m}'",
                            (f"did you mean .{sug[0]}(...)? " if sug else "") +
                            "methods: " + ", ".join(f".{x}(...)" for x in SHAPE_METHODS))
        if m in ("at", "rotate", "scale"):
            if m in s.xf:
                return self.err("E408", span, f".{m}() is already set for this part",
                                f"give one .{m}(...) per part; .at, .rotate and .scale make one transform "
                                "about the anchor, in any order")
            if kws:
                return self.err("E202", span, f".{m}() takes positional numbers only: .{m}(x, y, z)")
            nums = pos
            if len(pos) == 1 and isinstance(pos[0], Seq):
                nums = pos[0].items
            if m == "scale" and len(nums) == 1:
                nums = nums * 3
            if len(nums) != 3 or not all(isinstance(v, Num) for v in nums):
                return self.err("E204", span, f".{m}() takes three numbers: .{m}(x, y, z)" +
                                (" or one number for a uniform scale" if m == "scale" else ""))
            vec = [float(v.v) for v in nums]
            if m == "scale" and any(v == 0 for v in vec):
                return self.err("E205", span, ".scale() cannot be 0")
            return replace(s, xf=dict(s.xf, **{m: vec}), post=list(s.post))
        if m == "array":
            order = ["count", "step"]
            args = dict(zip(order, pos))
            for k, (v, _) in kws.items():
                if k not in order:
                    return self.err("E202", span, f".array(): unknown parameter '{k}'", "signature: .array(count, step=(x, y, z))")
                args[k] = v
            count = args.get("count")
            if not isinstance(count, Num) or float(count.v) != int(count.v) or not 1 <= int(count.v) <= 256:
                return self.err("E205", span, ".array(): count must be a whole number from 1 to 256")
            step = args.get("step")
            if not isinstance(step, Seq) or len(step.items) != 3 or not all(isinstance(v, Num) for v in step.items):
                return self.err("E204", span, ".array(): step must be three numbers, like step=(0.2, 0, 0)")
            post = list(s.post) + [{"op": "array", "count": int(count.v),
                                    "step": [float(v.v) for v in step.items]}]
            return replace(s, post=post, xf=dict(s.xf))
        if m == "radial":
            return self.radial(s, pos, kws, span)
        # mirror
        args = dict(zip(["axes", "center"], pos))
        for k, (v, _) in kws.items():
            if k not in ("axes", "center") or k in args:
                return self.err("E202", span, f".mirror(): unknown or repeated parameter '{k}'",
                                'signature: .mirror(axes, center=(0, 0, 0))')
            args[k] = v
        ax = args.get("axes")
        if len(pos) > 2 or not isinstance(ax, Str) or not ax.v or \
                any(ch not in "xyz" for ch in ax.v) or len(set(ax.v)) != len(ax.v):
            return self.err("E205", span, '.mirror() takes the axes as a string: .mirror("x"), .mirror("xy"), '
                                          'and optionally center=(x, y, z)')
        rec = {"op": "mirror", "axes": ax.v}
        if "center" in args:
            c = _vec3_arg(args["center"])
            if c is None:
                return self.err("E204", span, ".mirror(): center must be three numbers in metres, like "
                                              "center=(0.2, 0, 0)")
            if any(c):
                rec["center"] = c
        return replace(s, post=list(s.post) + [rec], xf=dict(s.xf))

    def radial(self, s: Shape, pos, kws, span: Span) -> Val:
        sig = ".radial(count, axis=\"z\", center=(0, 0, 0), step=360 / count)"
        order = ["count", "axis", "center", "step"]
        if len(pos) > len(order):
            return self.err("E213", span, f".radial() takes at most {len(order)} arguments", sig)
        args = dict(zip(order, pos))
        for k, (v, _) in kws.items():
            if k not in order or k in args:
                return self.err("E202", span, f".radial(): unknown or repeated parameter '{k}'", "signature: " + sig)
            args[k] = v
        count = args.get("count")
        if not isinstance(count, Num) or float(count.v) != int(count.v) or not 1 <= int(count.v) <= 256:
            return self.err("E205", span, ".radial(): count must be a whole number from 1 to 256 (copies in all, "
                                          "the original included)", sig)
        n = int(count.v)
        axis = args.get("axis", Str("z"))
        if not isinstance(axis, Str) or axis.v not in ("x", "y", "z"):
            return self.err("E205", span, '.radial(): axis must be "x", "y" or "z"', sig)
        c = _vec3_arg(args.get("center", Seq([Num(0), Num(0), Num(0)])))
        if c is None:
            return self.err("E204", span, ".radial(): center must be three numbers in metres, like center=(0, 0, 0.1)",
                            sig)
        step = args.get("step")
        if step is not None and (not isinstance(step, Num) or not -360 <= float(step.v) <= 360):
            return self.err("E205", span, ".radial(): step must be degrees from -360 to 360", sig)
        rec = {"op": "radial", "count": n, "axis": axis.v, "center": c,
               "step": float(step.v) if step is not None else 360.0 / n}
        return replace(s, post=list(s.post) + [rec], xf=dict(s.xf))

    def mesh_method(self, m: MeshVal, meth: str, pos, kws, c: ast.Call, span: Span) -> Val:
        from patina.lang.wear_calls import CALLS
        from patina.mesh import maps as MM

        if meth in CALLS:
            return Deferred(f"{meth}(...)")          # its arguments are looked at by the texture pass
        if meth == "id" and pos and isinstance(pos[0], Str):
            meth = "part_mask"
        elif meth in MM.TYPES:
            return Deferred(f"{meth}(...)")
        if meth not in MESH_METHODS:
            sug = suggest(meth, list(MESH_METHODS))
            return self.err("E102", self.span(c.func), f"a mesh has no method '{meth}'",
                            (f"did you mean .{sug[0]}(...)? " if sug else "") + "methods: .part_mask(name), "
                            ".material_mask(name), .angle(axis=\"z\", center=(0, 0, 0)), .radius(axis, center), .curvature(0.004), .edge_wear(...), .dirt(...), .dust(...), .streaks(...)")
        if meth in AXIS_METHODS:
            sel = axis_select(meth, pos, {k: v[0] for k, v in kws.items()})
            if isinstance(sel, str) and sel.startswith("!"):
                return self.err("E205" if "axis" in sel else "E204", span, sel[1:],
                                f'prop.{meth}(axis="z", center=(0, 0, 0)): axis "x", "y" or "z", center in metres')
            return Deferred(f"{meth}({sel})")
        arg = pos[0] if len(pos) == 1 and not kws else None
        if not isinstance(arg, Str):
            return self.err("E204", span, f".{meth}() takes one name: .{meth}(\"body\")")
        valid = [n for n, _, _ in m.parts] if meth == "part_mask" else list(m.materials)
        if arg.v not in valid:
            code = "E401" if meth == "part_mask" else "E403"
            what = "part" if meth == "part_mask" else "material"
            sug = suggest(arg.v, valid)
            return self.err(code, self.span(c.args[0]), f"unknown {what} name '{arg.v}'",
                            (f"did you mean '{sug[0]}'? " if sug else "") + f"{what}s: " + ", ".join(valid),
                            data={"name": arg.v, "valid": valid}, mesh=False)
        return Deferred(f"{meth}({arg.v})")


_BAD = object()


def _vec3_arg(v) -> list | None:
    if not isinstance(v, Seq) or len(v.items) != 3 or not all(isinstance(x, Num) for x in v.items):
        return None
    return [float(x.v) + 0.0 for x in v.items]


def axis_select(meth: str, pos, kws) -> str:
    """prop.angle(...) / prop.radius(...) arguments -> the select string "axis;cx,cy,cz" of the mesh map,
    or "!message" for a bad call. The texture pass (atlas_interp) calls this with plain values."""
    order = ("axis", "center")
    vals = {}
    if len(pos) > 2:
        return f"!.{meth}() takes at most 2 arguments"
    for k, v in zip(order, pos):
        vals[k] = v
    for k, v in kws.items():
        if k not in order or k in vals:
            return f"!.{meth}(): unknown or repeated parameter '{k}'"
        vals[k] = v
    axis = vals.get("axis", "z")
    axis = getattr(axis, "v", axis)
    if axis not in ("x", "y", "z"):
        return f'!.{meth}(): axis must be "x", "y" or "z"'
    c = vals.get("center", (0.0, 0.0, 0.0))
    if isinstance(c, Seq):
        c = _vec3_arg(c)
    elif isinstance(c, (list, tuple)) and len(c) == 3 and all(isinstance(x, (int, float)) for x in c):
        c = [float(x) for x in c]
    else:
        c = None
    if c is None:
        return f"!.{meth}(): center must be three numbers in metres, like center=(0, 0, 0.1)"
    return f"{axis};" + ",".join(f"{float(x) + 0.0:g}" for x in c)


def ir_materials(parts) -> list[str]:
    """The material slots the mesh record's parts use, in first-use order: the materials of the leaf
    shapes (a shape without one is "default"); combiners (boolean, ...) have no slot of their own."""
    out: list[str] = []

    def walk(shape):
        if not isinstance(shape, dict):
            return
        ins = shape.get("inputs") or []
        if not ins:
            m = shape.get("material") or "default"
            if m not in out:
                out.append(m)
        for x in ins:
            walk(x)

    for p in parts or []:
        walk(p.get("shape"))
    return out


def pname_of(node, it: Shape) -> str:
    return node.id if isinstance(node, ast.Name) else f"{it.op}(...)"


def _no_material(s: Shape) -> bool:
    if s.inputs:
        return all(_no_material(x) for x in s.inputs)
    return s.material is None


def _with_material(s: Shape, mat: str) -> Shape:
    if s.inputs:
        return replace(s, inputs=[_with_material(x, mat) for x in s.inputs], xf=dict(s.xf), post=list(s.post))
    return replace(s, material=mat, xf=dict(s.xf), post=list(s.post))


def _bad_point(it: AssetInterp, span, where, n):
    it.err("E204", span, f"{where} must be a list of points, each ({', '.join(['x', 'y', 'z'][:n])})")
    return _BAD


def _cos_sin(deg: float) -> tuple[float, float]:
    q = deg / 90.0
    if q == int(q):
        return [(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)][int(q) % 4]
    r = math.radians(deg)
    return math.cos(r), math.sin(r)


def _area(pts) -> float:
    s = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return s / 2


def _clean(pts: list, closed: bool) -> list:
    out: list[list[float]] = []
    for p in pts:
        q = [float(p[0]) + 0.0, float(p[1]) + 0.0]
        if out and abs(out[-1][0] - q[0]) < 1e-12 and abs(out[-1][1] - q[1]) < 1e-12:
            continue
        out.append(q)
    if closed and len(out) > 1 and abs(out[0][0] - out[-1][0]) < 1e-12 and abs(out[0][1] - out[-1][1]) < 1e-12:
        out.pop()
    return out


# --------------------------------------------------------------------------- entry points


def compile_asset(text: str, file: str = "<asset>", *, registry: Any = None, require_mesh: bool = True) -> AssetResult:
    nbytes = len(text.encode("utf-8", "surrogatepass"))
    if nbytes > MAX_SOURCE_BYTES:
        return AssetResult(None, [Diagnostic("E217", f"the recipe is {nbytes} bytes; the limit is "
                                                     f"{MAX_SOURCE_BYTES} bytes", None, file)], file)
    try:
        parsed = parse(text, file)
    except (RecursionError, MemoryError):
        return AssetResult(None, [Diagnostic("E217", "the recipe is nested too deeply to parse", None, file)], file)
    if parsed.tree is None or has_errors(parsed.diagnostics):
        return AssetResult(None, sort_diagnostics(parsed.diagnostics), file)
    it = AssetInterp(parsed, registry)
    try:
        it.run()
    except RecursionError:
        it.err("E217", (1, 1, 1, 1), "the recipe nests too deeply")
    diags = list(parsed.diagnostics) + it.diags
    if it.model is not None:
        for what, at in (("material(...)", it.texture_side), ("capture(...)", it.capture and it.capture.span)):
            if at:
                diags.append(Diagnostic("E417", f"{what} does nothing for a model(...): it brings its own textures" if what[0] == "m" else f"{what} works with mesh(...), not with model(...)",
                                        'another texture for one of its pieces: model([...], looks=[("fence_wire", "my_wire.pat")])' if what[0] == "m" else None, file, at))
        doc = {"patina_ir": 1, "kind": "asset", "seed": it.seed, "wrap": False, "nodes": [], "outputs": {}, "names": {}, "model": it.model_record(),
               "source": {"path": file, "sha256": sha256_hex(text.encode("utf-8", "surrogatepass"))}, **({"export": it.export} if it.export is not None else {})}
        return AssetResult(doc if not has_errors(diags) else None, sort_diagnostics(diags), file, part_spans=dict(it.part_spans), mesh_ok=not has_errors(diags))
    if it.mesh is None:
        if require_mesh and it.mesh_errors == 0:
            diags.append(Diagnostic("E409", "the asset has no mesh(...) and no model(...)",
                                    "add prop = mesh(parts=[...]) for shapes, or model([...]) for finished things: " + ", ".join(BUILDERS), file, (1, 1, 1, 1)))
        return AssetResult(None, sort_diagnostics(diags), file)
    if it.capture is not None:
        it.mesh.record["ghost"] = it.capture.record()
    if it.align is not None:
        if it.capture is None:  # pragma: no cover - align_to needs a Ghost argument, which needs capture()
            diags.append(Diagnostic("E415", "align_to(...) needs a capture(...)", None, file))
        it.mesh.record["align"] = dict(it.align)
    tex = _compile_texture(parsed, registry, it, diags, file)
    diags += tex["diagnostics"]
    doc = {"patina_ir": 1, "kind": "asset", "seed": it.seed, "wrap": False, "nodes": tex["nodes"],
           "outputs": tex["outputs"], "mesh": it.mesh.record, "names": tex["names"],
           "source": {"path": file, "sha256": sha256_hex(text.encode("utf-8", "surrogatepass"))}}
    if it.export is not None:
        doc["export"] = it.export
    return AssetResult(doc, sort_diagnostics(diags), file, part_spans=dict(it.part_spans),
                       mesh_ok=it.mesh_errors == 0, texture_diagnostics=list(tex["diagnostics"]))


def _compile_texture(parsed: Parsed, registry: Any, it: AssetInterp, mesh_diags: list, file: str) -> dict:
    """The texture half (atlas material) of the asset: IR nodes, outputs, names and its own diagnostics
    (patina.lang.atlas_interp). Nodes stay empty when it has errors."""
    from patina.lang.atlas_interp import AtlasInterp, dedupe
    from patina.lang.interp import Lowerer, TooBig, _same_noise_warnings

    if registry is None:
        from patina.core.registry import get_registry

        registry = get_registry()
    ti = AtlasInterp(parsed, registry, mesh_names=set(SIGS) | {"capture", "align_to"},
                     mesh=it.mesh)
    low = Lowerer(ti)
    try:
        ti.run()
        low.run()
    except TooBig as e:
        ti.trace.clear()
        ti.err("E217", e.loc, f"the asset's material expands to more than {e.limit} {e.what}",
               "simplify the material or reuse values by name", {"limit": e.what, "max": e.limit})
    except (RecursionError, MemoryError) as e:
        ti.diags.append(Diagnostic("E217", f"the asset's material is too large to compile ({type(e).__name__})",
                                   "simplify the material", file, data={"limit": "nesting"}))
    diags = dedupe(mesh_diags, ti.diags)
    if has_errors(diags):
        return {"nodes": [], "outputs": {}, "names": {}, "diagnostics": diags}
    diags += _same_noise_warnings(ti, low.nodes, file)
    return {"nodes": low.nodes, "outputs": low.outputs, "names": low.names, "diagnostics": diags}


def compile_asset_file(path: str | Path, *, display_name: str | None = None, registry: Any = None) -> AssetResult:
    name = display_name if display_name is not None else str(path)
    try:
        text = Path(path).read_bytes().decode("utf-8")
    except UnicodeDecodeError as e:
        return AssetResult(None, [Diagnostic("E100", f"the recipe is not UTF-8 text ({e.reason})", None, name)], name)
    return compile_asset(text, name, registry=registry)


def asset_hash(doc: dict) -> str:
    """IR hash of an asset document: canonical form without `source` and `names` (internals 1.4)."""
    return sha256_hex(canonical({k: v for k, v in doc.items() if k not in ("source", "names")}))


def is_asset_path(path: str | Path) -> bool:
    return Path(path).suffix == ".asset"


__all__ = ["AssetResult", "compile_asset", "compile_asset_file", "asset_hash", "is_asset_path", "SIGS",
           "signature", "BUILDERS", "PRIMITIVES", "COMBINERS", "PROFILES", "PATHS"]
