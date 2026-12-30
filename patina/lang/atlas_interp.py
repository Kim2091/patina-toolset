"""The texture half of an asset recipe: an atlas material compiled by the texture
interpreter (`patina.lang.interp`) with the asset's mesh values in scope.

`patina.lang.asset.AssetInterp` builds the mesh record and reports every mesh-side error; this pass
runs over the same source and compiles everything else into ordinary IR nodes:

- mesh constructs (`box(...)`, `.at(...)`, `mesh(...)`, `capture(...)`, `export(...)`) are opaque
  here: their arguments are evaluated (they can hold texture-side numbers) and nothing is emitted;
- `prop.position`, `prop.ao`, ... and `prop.part_mask("body")` / `prop.material_mask("steel")` become
  `mesh_map` records (`params.map`, `params.select`), which `patina.tex.atlas` turns into uploads;
- `triplanar(path, position, normal, scale=1, sharpness=4)` becomes one `triplanar_source` record
  (the tiling recipe, rendered by `patina.tex.atlas`) and one hidden `triplanar_sample` node per
  channel, wrapped in a surface;
- `material(...)` is always an atlas material: `wrap` defaults to False, `wrap=True` is E302 and
  `relief` is E301 (heights are metres);
- 2D generators (perlin, tiles, ...) get W310: they follow the UV islands and seam at every cut.

Diagnostics this pass shares with the mesh pass (an unknown name both see) are reported once by
`compile_asset`.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any

from patina.core.diagnostics import Diagnostic
from patina.lang.interp import _BAD, POISON, Const, Interp, Loc, Out, Val, _describe
from patina.lang.sig import ParamSig, Sig
from patina.lang.wear_calls import CALLS as WEAR
from patina.mesh import maps as MM

# what a mesh map is to the texture side (patina.tex.atlas.MAP_TYPES without the frame maps)
MAP_TYPES = {"position": "Vec3", "normal_ws": "Vec3", "part_id": "Id", "material_id": "Id",
             "island_id": "Id", "piece_id": "Id", "coverage": "Gray", "ao": "Gray", "edge_convex": "Gray",
             "edge_concave": "Gray", "part_mask": "Gray", "material_mask": "Gray", "angle": "Gray",
             "radius": "Gray", **MM.TYPES}
TRIPLANAR_CHANNELS = {"albedo": "Color", "roughness": "Gray", "metallic": "Gray", "height": "Gray"}
TRIPLANAR_SIGNATURE = "triplanar(path, position, normal, scale=1, sharpness=4)"
# generators drawn in the texel grid (W310); white noise has no structure to seam
W310_CATEGORIES = ("noise", "pattern", "shape")
W310_EXEMPT = ("white_noise", "const_gray", "const_color")

MESH_MAP_SIG = Sig("mesh_map", "mesh",
                   params=[ParamSig("map", "Enum", "position", choices=tuple(MAP_TYPES)),
                           ParamSig("select", "Str", None)],
                   outputs={"out": "Gray"}, doc="A raster map or bake of the asset's mesh.")
TRIPLANAR_SOURCE_SIG = Sig("triplanar_source", "mesh",
                           params=[ParamSig("path", "Str", None), ParamSig("scale", "Float", 1.0)],
                           outputs=dict(TRIPLANAR_CHANNELS), default_output="albedo",
                           doc="A tiling recipe rendered once for triplanar(...).")


def _plain(v):
    """A constant argument as a plain Python value (numbers, strings, tuples of them); None otherwise."""
    from patina.lang.interp import Seq as ISeq

    if isinstance(v, Const):
        return v.value
    if isinstance(v, ISeq):
        return tuple(_plain(x) for x in v.items)
    return None


_TILE_CHECKS: dict = {}   # (tile path, mtime, size) -> its compile errors


@dataclass(eq=False)
class Opaque(Val):
    """A mesh-side value (part, profile, atlas settings, ghost): carried, never lowered."""
    what: str
    loc: Loc


@dataclass(eq=False)
class MeshHandle(Val):
    """The asset's mesh(...) result: its maps are read as prop.<map>."""
    loc: Loc
    bake: tuple
    parts: tuple
    materials: tuple
    word: str = "prop"                       # what it is called in hints


class AtlasInterp(Interp):
    def __init__(self, parsed, registry: Any, *, mesh_names: set[str], mesh=None):
        super().__init__(parsed, registry)
        self.mesh_names = set(mesh_names)
        self.mesh = mesh                       # patina.lang.asset.MeshVal (None if mesh(...) failed)
        self._pre: dict[int, Val] = {}         # expression id -> value already evaluated
        self._maps: dict[tuple, Out] = {}

    # ------------------------------------------------------------------ evaluation hooks

    def eval(self, e: ast.expr, scope, allow_material: bool = False, height_ctx: bool = False) -> Val:
        hit = self._pre.pop(id(e), None)
        if hit is not None:
            return hit
        return super().eval(e, scope, allow_material, height_ctx)

    def attribute(self, e: ast.Attribute, scope) -> Val:
        base = self.eval(e.value, scope)
        if isinstance(base, MeshHandle):
            return self.mesh_map(base, e.attr, None, self.span(e))
        if isinstance(base, Opaque):
            return Opaque(base.what + "." + e.attr, base.loc)
        self._pre[id(e.value)] = base
        return super().attribute(e, scope)

    def arith(self, op: str, operands: list[Val], span, spans) -> Val:
        if any(isinstance(v, (Opaque, MeshHandle)) for v in operands):
            return POISON   # the mesh pass reports arithmetic on mesh values
        return super().arith(op, operands, span, spans)

    def call(self, c: ast.Call, scope, allow_material: bool, height_ctx: bool) -> Val:
        span = self.span(c)
        if isinstance(c.func, ast.Attribute):
            recv = self.eval(c.func.value, scope)
            if isinstance(recv, Opaque):
                self._eval_args(c, scope)
                return Opaque(f"{recv.what}.{c.func.attr}()", recv.loc)
            if isinstance(recv, MeshHandle):
                pos, kws = self._eval_args(c, scope)
                meth = c.func.attr
                if meth in ("part_mask", "material_mask") and len(pos) == 1 and not kws \
                        and isinstance(pos[0][0], Const) and isinstance(pos[0][0].value, str):
                    return self.mesh_map(recv, meth, pos[0][0].value, span)
                if meth in ("angle", "radius"):
                    from patina.lang.asset import axis_select

                    sel = axis_select(meth, [_plain(v) for v, _ in pos], {k: _plain(v) for k, v, _, _ in kws})
                    if sel.startswith("!"):
                        return POISON      # the mesh pass reports it
                    return self.mesh_map(recv, meth, sel, span)
                if meth in WEAR:
                    return self.wear_call(recv, meth, pos, kws, c, scope)
                if meth == "id" and len(pos) == 1 and not kws and isinstance(_plain(pos[0][0]), str):
                    return self.mesh_map(recv, "part_mask", _plain(pos[0][0]), span)
                if meth in MM.TYPES:
                    sel = MM.asked(meth, [_plain(v) for v, _ in pos], {k: _plain(v) for k, v, _, _ in kws})
                    if sel.startswith("!"):
                        self.err("E204", span, f"{recv.word}.{sel[1:]}")
                        return POISON
                    return self.mesh_map(recv, meth, sel or None, span)
                return self.no_method(recv, meth, span)
            self._pre[id(c.func.value)] = recv
            return super().call(c, scope, allow_material, height_ctx)
        fname = c.func.id
        callee = scope.get(fname, self.globals.get(fname))
        if callee is None and fname == "mesh":
            self._eval_args(c, scope)
            m = self.mesh
            if m is None:
                return POISON
            return MeshHandle(self.loc(span), tuple(m.bake), tuple(n for n, _, _ in m.parts), tuple(m.materials))
        if callee is None and fname in self.mesh_names:
            self._eval_args(c, scope)
            return Opaque(fname + "()", self.loc(span))
        if callee is None and fname == "triplanar":
            pos, kws = self._eval_args(c, scope)
            return self.triplanar(pos, kws, span, self.span(c.func))
        return super().call(c, scope, allow_material, height_ctx)

    def to_field(self, v: Val, expected: str, where: str, span, is_mask: bool = False) -> Val:
        if isinstance(v, (Opaque, MeshHandle)):
            what = "the mesh" if isinstance(v, MeshHandle) else "a mesh value"
            self.err("E204", span, f"{where} takes a field, got {what}",
                     "read a map of the mesh: prop.position, prop.normal_ws, prop.ao, prop.part_mask(\"body\")")
            return POISON
        return super().to_field(v, expected, where, span, is_mask)

    # ------------------------------------------------------------------ mesh maps

    def no_method(self, m: MeshHandle, name: str, span) -> Val:
        return POISON                          # the mesh pass reports the bad call

    def wear_call(self, m: MeshHandle, name: str, pos, kws, c: ast.Call, scope) -> Val:
        """prop.edge_wear(...) and the like: written out as a few lines of the recipe language (patina.lang.wear_calls)."""
        from patina.lang import wear_calls as W

        call, span = W.CALLS[name], self.span(c)
        bound, ok = self.bind(name, [p.name for p in call.params] + ["noise"], pos, kws, span, f"{m.word}.{W.signature(name)}", self.span(c.func))
        values, here = {"noise": None}, {"thing": m}
        for p in call.params:
            values[p.name] = p.default if p.name not in bound else self.coerce_param(name, p, *bound[p.name])
            ok = ok and values[p.name] is not _BAD
        if "noise" in bound and not (isinstance(bound["noise"][0], Const) and bound["noise"][0].value is None):
            here["noise"], values["noise"] = self.to_field(bound["noise"][0], "Gray", f"{name}(): noise", bound["noise"][1]), "noise"
            ok = ok and here["noise"] is not POISON
        return self.eval(W.parsed(call.text(values), c), here) if ok else POISON

    def mesh_map(self, m: MeshHandle, name: str, select: str | None, span) -> Val:
        name = MM.SAME.get(name, name)
        if name in MM.MEASURED and select is None:
            select = MM.asked(name) or None
        if name not in MAP_TYPES or name in ("part_mask", "material_mask") and select is None:
            return POISON          # the mesh pass reports unknown maps (E410)
        if name in ("ao", "edge_convex", "edge_concave") and name not in m.bake:
            return POISON          # E410 from the mesh pass: not baked
        if select is not None and name in ("part_mask", "material_mask") and \
                select not in (m.parts if name == "part_mask" else m.materials):
            return POISON          # E401 / E403 from the mesh pass
        key = (name, select)
        if key not in self._maps:
            params = {"map": name}
            if select is not None:
                params["select"] = select
            n = self.make_node(MESH_MAP_SIG, {}, params, span, out_types={"out": MAP_TYPES[name]})
            self._maps[key] = Out(n, "out")
        return self._maps[key]

    # ------------------------------------------------------------------ triplanar

    def triplanar(self, pos, kws, span, fspan) -> Val:
        bound, ok = self.bind("triplanar", ["path", "position", "normal", "scale", "sharpness"], pos, kws,
                              span, TRIPLANAR_SIGNATURE, fspan)
        for need in ("path", "position", "normal"):
            if need not in bound:
                self.err("E203", fspan, f"triplanar(): missing argument '{need}'",
                         f"signature: {TRIPLANAR_SIGNATURE}")
                ok = False
        path = None
        if "path" in bound:
            v, s = bound["path"]
            if isinstance(v, Const) and isinstance(v.value, str) and v.value.strip():
                path = v.value
                if not path.endswith(".pat"):
                    self.err("E205", s, f"triplanar(): path {path!r} is not a tiling recipe (.pat)",
                             'give the tiling recipe file: triplanar("tiles/olive_paint.pat", ...)')
                    ok = False
            elif v is not POISON:
                self.err("E204", s, f"triplanar(): path takes a file name, got {_describe(v)}",
                         'write triplanar("tiles/olive_paint.pat", prop.position, prop.normal_ws, scale=0.5)')
                ok = False
            else:
                ok = False
        fields = {}
        for nm in ("position", "normal"):
            if nm in bound:
                f = self.to_field(bound[nm][0], "Vec3", f"triplanar(): {nm}", bound[nm][1])
                if f is POISON:
                    ok = False
                fields[nm] = f
        tp = self._triplanar_sig()
        params = {}
        for p in tp.params:   # scale, sharpness: checked like node params
            if p.name in bound:
                r = self.coerce_param("triplanar", p, *bound[p.name])
                if r is _BAD:
                    ok = False
                params[p.name] = r
            else:
                params[p.name] = p.default
        if ok and path is not None and not self._tile_ok(path, bound["path"][1]):
            ok = False
        if not ok:
            return POISON
        src = self.make_node(TRIPLANAR_SOURCE_SIG, {}, {"path": path, "scale": params["scale"]}, span)
        chans = {}
        for ch, t in TRIPLANAR_CHANNELS.items():
            n = self.make_node(tp, {"tile": Out(src, ch), **fields}, dict(params), span, out_types={"out": t})
            chans[ch] = Out(n, "out")
        surf = self.sig("surface")
        return self.make_node(surf, chans, {}, span)

    def _recipe_dir(self):
        """The folder relative tile paths start from, or None when the recipe is text with no folder
        (compile_asset(text) in tests): then tiles are checked when the material is rendered."""
        from pathlib import Path

        f = str(self.file or "")
        if not f or f.startswith("<"):
            return None
        p = Path(f)
        if p.is_file():
            return p.parent
        try:
            from patina.mesh.cli_mesh import SOURCE_NAMES     # MCP recipe text saved with a base_dir
        except Exception:  # pragma: no cover
            return None
        return p.parent if f in SOURCE_NAMES.values() and p.parent.is_dir() else None

    def _tile_ok(self, path: str, span) -> bool:
        """Compile the triplanar tile now, so check_asset reports a broken tile (E304) instead of the
        first render."""
        from pathlib import Path

        p = Path(path)
        base = self._recipe_dir()
        if not p.is_absolute():
            if base is None:
                return True
            p = base / p
        if not p.is_file():
            self.err("E304", span, f"triplanar(): tile {path!r} not found ({p})",
                     "paths are relative to the asset recipe's folder (MCP: base_dir), or absolute")
            return False
        try:
            key = (str(p.resolve()), p.stat().st_mtime_ns, p.stat().st_size)
        except OSError:
            key = None
        bad = _TILE_CHECKS.get(key) if key else None
        if bad is None:
            from patina.lang.interp import compile_file

            try:
                res = compile_file(p, require_material=True)
                bad = [f"{d.code} {Path(d.file or p).name}:{d.span[0] if d.span else '?'}: {d.message}"
                       for d in res.diagnostics if d.is_error]
            except Exception as e:  # pragma: no cover - unreadable file
                bad = [f"cannot read it ({e})"]
            if key:
                _TILE_CHECKS[key] = bad
        if bad:
            self.err("E304", span, f"triplanar(): tile {path!r} does not compile: " + "; ".join(bad[:3])
                     + (f" (and {len(bad) - 3} more)" if len(bad) > 3 else ""),
                     f"fix the tiling recipe: patina check {p} (or the MCP check tool)",
                     {"path": str(p), "errors": bad})
            return False
        return True

    def _triplanar_sig(self) -> Sig:
        if "triplanar_sample" not in self._sig_cache:   # hidden: recipes cannot call it by name
            from patina.lang.sig import sig_from_decl

            self._sig_cache["triplanar_sample"] = sig_from_decl(self.registry.lookup_internal("triplanar_sample"))
        return self._sig_cache["triplanar_sample"]

    # ------------------------------------------------------------------ W310 and material()

    def node_call(self, sig: Sig, pos, kws, span, fspan) -> Val:
        v = super().node_call(sig, pos, kws, span, fspan)
        if v is not POISON and not sig.inputs and sig.category in W310_CATEGORIES \
                and sig.name not in W310_EXEMPT:
            self.err("W310", fspan, f"{sig.name}() is drawn in the atlas's texel grid, so it follows the UV "
                                    "islands: seams at every UV cut and a scale that changes between islands",
                     "for patterns that run over the mesh use fbm3d(prop.position, ...), "
                     "worley3d(prop.position, ...) or triplanar(...); for scratches "
                     "scratches3d(prop.position, prop.normal_ws, ...)", {"node": sig.name})
        return v

    def material_call(self, pos, kws, span, fspan, sig: Sig, allowed: bool) -> Val:
        kws = list(kws)
        if len(pos) >= 3:
            self.err("E301", pos[2][1], "material(): relief does not apply to an asset's atlas material",
                     "leave relief out: heights are metres on the mesh (subtract(depth=0.0003))")
            return POISON
        out = []
        has_wrap = False
        for k in kws:
            name, v, vspan, kspan = k
            if name == "relief":
                self.err("E301", kspan, "material(): relief does not apply to an asset's atlas material",
                         "leave relief out: heights are metres on the mesh (subtract(depth=0.0003))")
                return POISON
            if name == "wrap":
                has_wrap = True
                if isinstance(v, Const) and v.value is True:
                    self.err("E302", vspan, "material(): an asset's material is an atlas material; "
                                            "wrap=True is for tiling recipes (.pat)",
                             "leave wrap out (or wrap=False); for a tiling material write a .pat recipe "
                             "and use it with triplanar(...)")
                    return POISON
            out.append(k)
        if not has_wrap:
            out.append(("wrap", Const(False, self.loc(fspan)), fspan, fspan))
        return super().material_call(pos, out, span, fspan, sig, allowed)


def dedupe(mesh_diags: list[Diagnostic], tex_diags: list[Diagnostic]) -> list[Diagnostic]:
    """The texture pass's diagnostics without those the mesh pass already gave at the same place."""
    seen = {(d.code, tuple(d.span) if d.span else None) for d in mesh_diags}
    return [d for d in tex_diags if (d.code, tuple(d.span) if d.span else None) not in seen]


__all__ = ["AtlasInterp", "MeshHandle", "Opaque", "MAP_TYPES", "dedupe"]
