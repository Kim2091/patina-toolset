"""Compile-time checks that need the whole recipe:

- W271: a layer mask, a `mix` weight `t` or a `blend` mask whose range can leave 0..1. The range comes
  from a static interval analysis of the IR: the numbers in the recipe, each node's declared output
  range (a promise for inputs in 0..1), and exact rules for arithmetic, clamps, tone maps and filters
  that keep their input's range. Anything the analysis cannot bound is left alone, so the warning
  only fires when the recipe's own numbers push the value out. A mask is clamped to 0..1 by the
  stack, so a threshold or levels on the part above 1 changes nothing; a `mix` weight outside 0..1
  extrapolates past both colours.
- W272: a top-level name that is assigned (or a `def` that is defined) and never used.
- W277: `worley(scale, stretch)` whose rounded cell count along the stretch changes the stretch or
  leaves only one or two rows.

Neither changes the IR.
"""

from __future__ import annotations

import ast
import math
from typing import Any

from patina.core.diagnostics import Diagnostic, Related

TOL = 1e-3
CHECK_MARGIN = 0.25     # `check` (nothing rendered) reports only bounds this far outside 0..1
MEASURED_SHARE = 0.01   # a render reports a measured excess on at least this share of the tile
Interval = tuple[float, float] | None

# output stays within the hull of input "x"
HULL_X = {"blur", "directional_blur", "offset", "rotate90", "mirror", "repeat", "warp", "dilate", "erode",
          "slope_blur"}
# output in 0..1 (or a parameter range) whatever the input
BOUNDED_01 = {"threshold", "smoothstep", "auto_levels", "histogram_scan", "posterize", "tile_random"}


def _hull(*ivs: Interval) -> Interval:
    if any(i is None for i in ivs) or not ivs:
        return None
    return (min(i[0] for i in ivs), max(i[1] for i in ivs))


def _ok(iv: Interval) -> bool:
    return iv is not None and all(math.isfinite(v) for v in iv)


class Ranges:
    """Interval of every node output of an IR document (None = not bounded by the analysis)."""

    def __init__(self, doc: dict, registry: Any):
        self.nodes = {n["id"]: n for n in doc.get("nodes", [])}
        self.reg = registry
        self.memo: dict[str, Interval] = {}
        self.anc: dict[str, frozenset] = {}

    @staticmethod
    def split(ref: str) -> tuple[str, str]:
        nid, _, out = str(ref).partition(".")
        return nid, out

    def ancestors(self, nid: str) -> frozenset:
        if nid in self.anc:
            return self.anc[nid]
        n = self.nodes.get(nid)
        out: set = set()
        if n is not None and n["type"] not in ("const_gray", "const_color"):
            out.add(nid)
            for r in (n.get("inputs") or {}).values():
                out |= self.ancestors(self.split(r)[0])
        self.anc[nid] = frozenset(out)
        return self.anc[nid]

    def of(self, ref: str) -> Interval:
        if ref in self.memo:
            return self.memo[ref]
        self.memo[ref] = None           # cycles (none in valid IR) stay unknown
        try:
            iv = self._of(ref)
        except Exception:  # noqa: BLE001 - an analysis gap must never break check
            iv = None
        self.memo[ref] = iv if _ok(iv) else None
        return self.memo[ref]

    def _decl_out(self, n: dict, out: str) -> Interval:
        decl = self.reg.lookup(n["type"]) if self.reg is not None else None
        if decl is None:
            return None
        r = decl.output_ranges(n.get("params") or {})
        if not r:
            return None
        key = out or getattr(decl, "default_output", "out")
        v = r.get(key)
        return (float(v[0]), float(v[1])) if v is not None else None

    def _of(self, ref: str) -> Interval:
        nid, out = self.split(ref)
        n = self.nodes.get(nid)
        if n is None:
            return None
        t, p = n["type"], n.get("params") or {}
        ins = n.get("inputs") or {}
        iv = {k: self.of(r) for k, r in ins.items()}
        if t == "const_gray":
            return (float(p["value"]), float(p["value"]))
        if t == "const_color":
            return (min(p["value"]), max(p["value"]))
        if t == "layer":
            return (0.0, 1.0) if out in ("mask", "alpha") else None
        if t in ("add", "sub", "mul", "div", "min", "max"):
            a, b = iv.get("a"), iv.get("b")
            if a is None or b is None:
                return None
            if t in ("sub", "div") and self.ancestors(self.split(ins["a"])[0]) & self.ancestors(self.split(ins["b"])[0]):
                return None             # x - f(x): interval maths would be far too wide
            if t == "add":
                return (a[0] + b[0], a[1] + b[1])
            if t == "sub":
                return (a[0] - b[1], a[1] - b[0])
            if t == "mul":
                c = [a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1]]
                return (min(c), max(c))
            if t == "div":
                if b[0] <= 0 <= b[1]:
                    return None
                c = [a[0] / b[0], a[0] / b[1], a[1] / b[0], a[1] / b[1]]
                return (min(c), max(c))
            if t == "min":
                return (min(a[0], b[0]), min(a[1], b[1]))
            return (max(a[0], b[0]), max(a[1], b[1]))
        if t == "neg":
            a = iv.get("a")
            return None if a is None else (-a[1], -a[0])
        x = iv.get("x")
        if t == "abs":
            if x is None:
                return None
            lo, hi = x
            return (0.0 if lo <= 0 <= hi else min(abs(lo), abs(hi)), max(abs(lo), abs(hi)))
        if t == "pow":
            e = float(p.get("exponent", 2))
            if x is None or e <= 0:
                return None
            return (max(x[0], 0.0) ** e, max(x[1], 0.0) ** e)
        if t == "clamp":
            lo, hi = float(p.get("lo", 0)), float(p.get("hi", 1))
            if lo > hi:
                return (hi, hi)
            if x is None:
                return (lo, hi)
            return (min(max(x[0], lo), hi), min(max(x[1], lo), hi))
        if t == "invert":
            return None if x is None else (1.0 - x[1], 1.0 - x[0])
        if t == "levels":
            a, b = float(p.get("out_lo", 0)), float(p.get("out_hi", 1))
            return (min(a, b), max(a, b))
        if t == "remap":
            a, b = float(p.get("to_lo", 0)), float(p.get("to_hi", 1))
            if p.get("clamp"):
                return (min(a, b), max(a, b))
            f0, f1 = float(p.get("from_lo", 0)), float(p.get("from_hi", 1))
            if x is None or f1 == f0:
                return None
            ends = [a + (b - a) * (v - f0) / (f1 - f0) for v in x]
            return (min(ends), max(ends))
        if t in BOUNDED_01:
            return (0.0, 1.0)
        if t in HULL_X:
            return x
        if t == "smear":
            return None if x is None else (min(x[0], 0.0), max(x[1], 0.0))
        if t == "mix":
            tv = iv.get("t")
            if tv is None or tv[0] < -TOL or tv[1] > 1 + TOL:
                return None
            return _hull(iv.get("a"), iv.get("b"))
        if t in ("grayscale", "combine"):
            return _hull(*iv.values()) if iv else None
        if t == "scatter" and p.get("combine") == "add":
            return None                 # piles up only where stamps overlap: data-dependent
        # generic: a declared range is a promise for inputs in 0..1
        if all(v is not None and v[0] >= -TOL and v[1] <= 1 + TOL for v in iv.values()):
            return self._decl_out(n, out)
        return None

    def culprit(self, ref: str) -> str:
        """Walk up from ``ref`` (out of 0..1) to the deepest non-constant node that is out of 0..1."""
        cur = ref
        for _ in range(64):
            n = self.nodes.get(self.split(cur)[0])
            if n is None:
                return cur
            nxt = None
            for r in (n.get("inputs") or {}).values():
                rn = self.nodes.get(self.split(r)[0])
                if rn is None or rn["type"] in ("const_gray", "const_color"):
                    continue
                v = self.of(r)
                if v is not None and (v[0] < -TOL or v[1] > 1 + TOL):
                    nxt = r
                    break
            if nxt is None:
                return cur
            cur = nxt
        return cur


def _span(n: dict | None):
    s = (n or {}).get("src")
    return tuple(s) if s else None


def _targets(doc: dict):
    """(node, input ref, what, effect) of every layer mask, mix weight and blend mask."""
    for n in doc.get("nodes", []):
        ins = n.get("inputs") or {}
        if n["type"] == "layer" and "mask" in ins:
            ref, what = ins["mask"], f"layer '{(n.get('params') or {}).get('name')}': the mask"
            effect = ("the stack clamps a mask to 0..1, so the part {side} is flat at {edge} and a threshold, "
                      "smoothstep or levels there changes nothing")
        elif n["type"] == "mix" and "t" in ins:
            ref, what = ins["t"], "mix(): the weight t"
            effect = "outside 0..1 mix extrapolates past both a and b (the part {side})"
        elif n["type"] == "blend" and "mask" in ins:
            ref, what = ins["mask"], "blend(): the mask"
            effect = "outside 0..1 the blend overshoots (the part {side})"
        else:
            continue
        yield n, ref, what, effect


def range_candidates(doc: dict, registry: Any) -> dict[str, Interval]:
    """Weights whose static range leaves 0..1 at all: {ref: interval}. A render measures them."""
    R = Ranges(doc, registry)
    out = {}
    for _n, ref, _w, _e in _targets(doc):
        iv = R.of(ref)
        if iv is not None and (iv[0] < -TOL or iv[1] > 1 + TOL):
            out[ref] = iv
    return out


def mask_range_warnings(doc: dict, registry: Any, file: str, measured: dict | None = None,
                        text: str | None = None) -> list[Diagnostic]:
    """W271 for layer masks, mix weights and blend masks that leave 0..1.

    Without ``measured`` (``check``): from the static range, only when it is more than CHECK_MARGIN
    outside. With ``measured`` ({ref: array} of a render): from the values, when more than
    MEASURED_SHARE of the tile is outside."""
    import numpy as np

    from patina.core.explain import label

    R = Ranges(doc, registry)
    out = []
    for n, ref, what, effect in _targets(doc):
        iv = R.of(ref)
        if iv is None or (iv[0] >= -TOL and iv[1] <= 1 + TOL):
            continue
        share = None
        if measured is not None:
            if ref not in measured:
                continue
            a = np.asarray(measured[ref], np.float64)
            share = float(np.mean((a < -TOL) | (a > 1 + TOL)))
            if share < MEASURED_SHARE:
                continue
            iv = (float(a.min()), float(a.max()))
        elif iv[0] >= -CHECK_MARGIN and iv[1] <= 1 + CHECK_MARGIN:
            continue
        side, edge = ("above 1", "1") if iv[1] > 1 + TOL else ("below 0", "0")
        src = R.nodes.get(R.split(ref)[0])
        cul = R.culprit(ref)
        cn = R.nodes.get(R.split(cul)[0])
        civ = R.of(cul)
        hint = (effect.format(side=side, edge=edge) + f". It leaves 0..1 at {label(doc, cul, text)}"
                + (f" (range {civ[0]:.3g}..{civ[1]:.3g})" if civ else "")
                + ": scale it back (a product with a smaller factor, levels, clamp or smoothstep after the sum), "
                  "or ignore this if the excess is intended")
        rel = [Related("the value that leaves 0..1", file, _span(cn))] if cn is not src and _span(cn) else []
        if n["type"] == "layer" and _span(n):
            rel.append(Related("the layer", file, _span(n)))
        msg = (f"{what} is {iv[0]:.3g}..{iv[1]:.3g} in this render, outside 0..1 on "
               f"{100 * share:.1f}% of the tile" if share is not None else
               f"{what} can reach {iv[0]:.3g}..{iv[1]:.3g} (estimated from the recipe's numbers), outside 0..1")
        data = {"range": [round(iv[0], 6), round(iv[1], 6)], "culprit": cul, "ref": ref,
                "measured": share is not None}
        if share is not None:
            data["outside_pct"] = round(100 * share, 3)
        out.append(Diagnostic("W271", msg, hint, file, _span(src) or _span(n), related=rel, data=data))
    return out


def unused_name_warnings(tree: ast.Module, src: Any, file: str, has_material: bool) -> list[Diagnostic]:
    """W272: top-level names assigned (or defs defined) and never read anywhere in a material recipe.
    A recipe without material(...) is a set of values to look at (inspect, --map, --output): no W272."""
    if not has_material:
        return []
    assigned: dict[str, ast.AST] = {}
    order: list[str] = []
    for stmt in tree.body:
        targets = []
        if isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                targets += [e for e in (t.elts if isinstance(t, (ast.Tuple, ast.List)) else [t])
                            if isinstance(e, ast.Name)]
            for t in targets:
                if t.id != "seed":
                    assigned.setdefault(t.id, t)
                    order.append(t.id)
        elif isinstance(stmt, ast.FunctionDef):
            assigned.setdefault(stmt.name, stmt)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    out = []
    for name, node in assigned.items():
        if name in used or name.startswith("_") or name in getattr(tree, "used_names", ()):
            continue
        is_def = isinstance(node, ast.FunctionDef)
        span = src.span(node) if not is_def else (node.lineno, src.col(node.lineno, node.col_offset),
                                                  node.lineno, src.col(node.lineno, node.col_offset) + 3)
        out.append(Diagnostic(
            "W272", f"def '{name}' is never called" if is_def else f"'{name}' is assigned but never used",
            "remove it, or use it; if you keep it only to look at it with inspect or stats, ignore this "
            "(names starting with _ are not reported)", file, span, data={"name": name}))
    return out


STRETCH_OFF = 0.2       # W277: the real stretch differs from the asked one by more than this share
STRETCH_FEW_ROWS = 2    # ... or leaves this many cells or fewer along the stretch


def worley_stretch_warnings(doc: dict, file: str, text: str | None = None) -> list[Diagnostic]:
    """W277: `worley(scale, stretch)` rounds `scale / stretch` to a whole cell count along the stretch,
    so the cells come out longer or shorter than asked, or only one or two rows tile."""
    from patina.core.explain import label
    from patina.tex.reference.worley import stretch_counts

    out = []
    for n in doc.get("nodes", []):
        if n["type"] != "worley":
            continue
        p = n.get("params") or {}
        try:
            scale, stretch = int(p.get("scale", 8)), int(p.get("stretch", 1))
        except (TypeError, ValueError):
            continue
        if stretch <= 1:
            continue
        along = p.get("along", "y")
        nx, ny = stretch_counts(scale, stretch, along)
        rows = ny if along == "y" else nx
        real = scale / rows
        off = abs(real / stretch - 1.0)
        if off <= STRETCH_OFF and rows > STRETCH_FEW_ROWS:
            continue
        good = [s for s in range(max(2, stretch - 3), stretch + 4) if scale % s == 0 and scale // s > STRETCH_FEW_ROWS]
        alt = [k * stretch for k in range(max(1, scale // stretch - 2), scale // stretch + 3)
               if k > STRETCH_FEW_ROWS]
        sugg = []
        if good:
            sugg.append(f"stretch={min(good, key=lambda s: abs(s - stretch))}")
        if alt:
            sugg.append(f"scale={min(alt, key=lambda s: abs(s - scale))} (a multiple of the stretch)")
        what = label(doc, f"{n['id']}.f1", text)
        msg = (f"{what}: worley(scale={scale}, stretch={stretch}) gives {rows} cell{'s' if rows != 1 else ''} along "
               f"{along} (scale / stretch = {scale / stretch:.3g}, rounded), so the cells are {real:.3g} times longer, "
               f"not {stretch}")
        if rows <= STRETCH_FEW_ROWS:
            msg += f"; with only {rows} row{'s' if rows != 1 else ''} the repeat shows as a lattice when tiled"
        hint = ("pick a scale that the stretch divides, with at least 3 cells along: " + " or ".join(sugg)
                if sugg else "pick a scale that the stretch divides, with at least 3 cells along")
        out.append(Diagnostic("W277", msg, hint, file, _span(n), node=n["id"],
                              data={"scale": scale, "stretch": stretch, "rows": rows, "real_stretch": round(real, 4)}))
    return out


def retired_warnings(doc: dict, registry: Any, file: str) -> list[Diagnostic]:
    """W208, once per tool: it has a successor and goes with a later version"""
    out: dict[str, Diagnostic] = {}
    for n in doc.get("nodes", []):
        d = registry.lookup(n["type"]) if n["type"] not in out else None
        if d is not None and getattr(d, "replaced_by", ""):
            out[n["type"]] = Diagnostic("W208", f"{n['type']}() still works, but goes in a later version", d.replaced_by, file, _span(n), node=n["id"])
    return list(out.values())


def parity_warnings(doc: dict, file: str, text: str | None = None) -> list[Diagnostic]:
    """W278: `tiles(...).parity` read with an odd count along an axis that
    repeats: (column + row) mod 2 then gives the last and the first column (or row) the same value, so
    the alternation breaks where the texture repeats (a doubled column every repeat). A strip
    (tile="x") does not repeat down, so an odd row count is fine there."""
    from patina.core.explain import label

    if doc.get("kind") == "asset":
        return []
    used = set()
    for n in doc.get("nodes", []):
        for r in (n.get("inputs") or {}).values():
            if isinstance(r, str) and r.endswith(".parity"):
                used.add(r.partition(".")[0])
    for v in (doc.get("outputs") or {}).values():
        if isinstance(v, str) and v.endswith(".parity"):
            used.add(v.partition(".")[0])
    if doc.get("tile") == "none":      # an atlas: nothing repeats
        return []
    strip = doc.get("tile") == "x"
    out = []
    for n in doc.get("nodes", []):
        if n["id"] not in used or n["type"] != "tiles":
            continue
        c = (n.get("params") or {}).get("count")
        try:
            cx, cy = int(c[0]), int(c[1])
        except (TypeError, ValueError, IndexError):
            continue
        odd = [(ax, k) for ax, k in (("across", cx), ("down", cy)) if k % 2 == 1 and not (strip and ax == "down")]
        if not odd:
            continue
        what = label(doc, f"{n['id']}.parity", text)
        axes = " and ".join(f"{k} {ax}" for ax, k in odd)
        msg = (f"{what}: {n['type']}(count=({cx}, {cy})).parity alternates (column + row) mod 2, and with an odd "
               f"count ({axes}) the last and the first {'column' if odd[0][0] == 'across' else 'row'} get the same "
               f"value, so the chessboard breaks where the texture repeats (a doubled "
               f"{'column' if odd[0][0] == 'across' else 'row'} every repeat)")
        from patina.core.explain import tile_dims_of

        dims = tile_dims_of(doc)
        ax, k = odd[0]
        span = (dims[0] if ax == "across" else dims[1]) if dims else None

        def size(m: int) -> str:
            return f" (tiles {100 * span / m:.3g} cm)" if span else ""

        evens = [m for m in (k - 1, k + 1) if m >= 2]
        fix = " or ".join(f"count {m} {ax}{size(m)}" for m in evens)
        same = (f"; the same {100 * span / k:.3g} cm tiles alternate on a texture twice as large: tile_size "
                f"{2 * span:g} m with count {2 * k} {ax}" if span else
                f"; the same tiles alternate on a texture twice as large (count {2 * k} {ax}, tile_size doubled)")
        var = next((k for k, v in (doc.get("names") or {}).items() if str(v).partition(".")[0] == n["id"]), "t")
        hint = (f"use an even count on that axis: {fix}{same}; or accept one doubled joint per repeat. A random "
                f"two-tone per tile (`tile_random({var}.id).value.threshold(0.5)`) has no break but does not alternate"
                + ("" if strip or ax == "down" else "; in a strip (material(tile=\"x\")) only the count across "
                                                    "must be even"))
        out.append(Diagnostic("W278", msg, hint, file, _span(n), node=n["id"],
                              data={"count": [cx, cy], "odd": [ax for ax, _ in odd]}))
    return out


# Noise nodes whose frequency is capped, with the cap (for the "finer noise" hint).
_NOISE_CAPS = {"fbm": 256, "perlin": 256, "value_noise": 512, "worley": 1024}
_FREQ_PARAMS = ("freq", "scale", "cells")


def _mm(metres: float) -> str:
    return f"{metres * 1000:.3g} mm" if metres < 1 else f"{metres:.3g} m"


def real_size_notes(diags: list, tile_size) -> None:
    """E205 for a length or a frequency: put the real size on the tile (material(tile_size=)) beside the
    number, and for a capped noise frequency say how to get finer noise. Changes the diagnostics in
    place; the code, span and data stay (data gains ``metres`` when a size is known)."""
    from patina.core.explain import tile_dims

    w = tile_dims(tile_size)[0] if tile_size else None
    for d in diags:
        data = d.data or {}
        if d.code not in ("E205", "W205") or "kind" not in data or not isinstance(data.get("value"), (int, float)):
            continue
        call = str(data.get("call", "")).removesuffix("()").split("(")[0]
        x, lo, hi, name = float(data["value"]), data.get("min"), data.get("max"), data.get("param")
        if lo is None or hi is None:
            continue
        if data["kind"] == "Length" and w:
            radius = name == "size" and call in ("scatter", "points")
            what = f"{_mm(x * w)} on the {_mm(w)} tile" + (f"; a radius, {_mm(2 * x * w)} across" if radius
                                                           else "")
            d.message = d.message.replace(" is outside", f" ({what}) is outside", 1)
            d.hint = (f"use a value from {lo:g} to {hi:g}: a share of the tile width, on this tile "
                      f"{_mm(lo * w)} to {_mm(hi * w)}"
                      + (f"; one texel at 512 px is {_mm(w / 512)} here: a smaller tile_size or a detail texture "
                         f"draws finer things" if x < lo else "")
                      + ("; `patina units` turns real sizes into these numbers" if x > 0 else ""))
            data["metres"] = round(x * w, 9)
        elif data["kind"] == "Int" and name in _FREQ_PARAMS and x > hi:
            cell = f" (cells of {_mm(w / x)} on the {_mm(w)} tile)" if w and x > 0 else ""
            d.message = d.message.replace(" is outside", f"{cell} is outside", 1)
            if w and x > 0:
                data["metres"] = round(w / x, 9)
            if call == "fbm":
                fine = f", {_mm(w / 512)} cells here" if w else ""
                d.hint = (f"use a value from {lo:g} to {hi:g}. fbm's freq is its largest octave and each "
                          f"octave doubles it: fbm(freq={max(1, int(x) // 4)}, octaves=5) already has detail at "
                          f"freq {max(1, int(x) // 4) * 16}; for one even fine noise use value_noise(freq=...) "
                          f"(up to 512{fine}), or add a second, finer noise with a small "
                          f"weight: 0.8 * fbm(freq=8) + 0.2 * value_noise(freq={int(x)})")
            elif call in _NOISE_CAPS:
                d.hint += "; for finer detail use value_noise (up to 512) or worley (scale up to 1024)" \
                    if call != "value_noise" else "; 512 cells per tile is the finest noise; a detail texture " \
                    "or a smaller tile_size goes finer"
