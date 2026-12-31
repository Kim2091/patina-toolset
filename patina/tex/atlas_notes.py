"""Sub-texel checks of an atlas material: marks and noise too fine for the atlas's texels.

The atlas has a texel density (texels per metre at the render size), so a stroke width or a noise cycle
in metres says how many texels it covers:

- ``scratches3d`` strokes under one texel render as faint lines (dimmed to keep their average), so a
  threshold above that removes them. A layer whose mask holds such strokes and covers almost nothing
  (W210) gets the cause in its hint, with the atlas size from which the strokes are a full texel wide; a
  ``small=True`` layer gets the W210 it would otherwise not get.
- ``fbm3d`` / ``worley3d`` whose largest feature (one cycle, one cell) is under about 2 texels (4 for the
  thin crests of ``ridged`` / ``turbulence``) average to a flat grey: W311 with the size where they show.
  Octaves finer than 2 texels are listed as notes (``notes``) for ``stats``: they cost time and add
  nothing at this size.

Nothing here changes a rendered value; it only adds warnings, rewrites W210 hints and returns notes.
"""

from __future__ import annotations

from patina.core.explain import upstream

RIDGED = ("ridged", "turbulence")
MAX_SIZE = 8192


def _fmt_m(m: float) -> str:
    return f"{m * 1000:.3g} mm"


def _shows_from(need_texels: float, metres: float, density: float, size: int) -> int | None:
    """The smallest power-of-two atlas size (up to 8192) at which ``metres`` covers ``need_texels``."""
    per_px = density / max(size, 1)             # texels per metre per pixel of atlas size
    n = 64
    while n <= MAX_SIZE:
        if metres * per_px * n >= need_texels:
            return n
        n *= 2
    return None


def thin_scratches(doc: dict, ref: str, density: float, size: int, resolution: int) -> list[str]:
    """scratches3d nodes upstream of ``ref`` whose width is under one texel at this size."""
    out = []
    for n in upstream(doc, ref):
        if n.get("type") != "scratches3d":
            continue
        w = float((n.get("params") or {}).get("width", 0.0008))
        tex = w * density
        if tex >= 1.0:
            continue
        at = _shows_from(1.0, w, density, size)
        where = (f"a full texel from atlas size {at} px" if at else f"under a texel even at {MAX_SIZE} px")
        if at and size < at <= resolution:
            where += f" (the atlas resolution {resolution} px is enough: only this preview size is too small)"
        out.append(f"scratches3d(width={w:g} m) is {tex:.2f} texels wide at {density:.0f} texels per metre "
                   f"({size} px), so it renders as a faint line and a threshold above that faint value removes "
                   f"it: {where}; or width {1.0 / density:.5f} m or more, or a lower threshold")
    return out


def noise_findings(doc: dict, density: float, size: int) -> tuple[list[dict], dict]:
    """(W311 warnings, {node id: [notes]}) for fbm3d / worley3d too fine for the texels at this size."""
    warns, notes = [], {}
    for n in doc.get("nodes", []):
        t = n.get("type")
        if t not in ("fbm3d", "worley3d", "cracks3d"):
            continue
        p = n.get("params") or {}
        scale = float(p.get("scale", 4.0 if t == "fbm3d" else 10.0))
        if scale <= 0:
            continue
        cycle = 1.0 / scale                                     # metres of the largest feature
        mode = p.get("mode", "fbm") if t == "fbm3d" else "cells"
        need = 4.0 if mode in RIDGED else 2.0
        tex = cycle * density
        label = (f"fbm3d(scale={scale:g}{', mode=' + repr(mode) if mode != 'fbm' else ''})" if t == "fbm3d"
                 else f"{t}(scale={scale:g})")
        what = "crests" if mode in RIDGED else ("cycles" if t == "fbm3d" else "cells")
        if tex < need:
            at = _shows_from(need, cycle, density, size)
            warns.append({
                "code": "W311", "severity": "warning", "node": n["id"],
                "message": f"{label}: one {'cycle' if t == 'fbm3d' else 'cell'} is {_fmt_m(cycle)}, "
                           f"{tex:.1f} texels at {density:.0f} texels per metre ({size} px); its {what} are "
                           "finer than the texels and average to a flat value",
                "hint": (f"it shows from atlas size {at} px" if at else f"it does not show even at {MAX_SIZE} px")
                        + f"; or scale {density / need:.0f} or less for this size"
                        + (" (ridged crests are about a quarter cycle wide)" if mode in RIDGED else ""),
                "data": {"cycle_m": cycle, "texels": round(tex, 3), "need_texels": need, "shows_from": at}})
            continue
        if t == "fbm3d":
            octaves = int(p.get("octaves", 5))
            lost = [k + 1 for k in range(octaves) if cycle / (2 ** k) * density < 2.0]
            if lost:
                rng = f"{lost[0]}" if len(lost) == 1 else f"{lost[0]}-{lost[-1]}"
                notes.setdefault(n["id"], []).append(
                    f"{label}: octave{'s' if len(lost) > 1 else ''} {rng} of {octaves} "
                    f"{'are' if len(lost) > 1 else 'is'} finer than 2 texels at {size} px and average out "
                    f"(octaves={octaves - len(lost)} looks the same here)")
    return warns, notes


def item_notes(doc: dict, ref: str, density: float, size: int, resolution: int, notes: dict) -> list[str]:
    """Notes for one measured value: thin strokes and fine octaves upstream of it."""
    out = thin_scratches(doc, ref, density, size, resolution)
    for n in upstream(doc, ref):
        out += notes.get(n["id"], [])
    return out


def apply(doc: dict, material: dict | None, warnings: list, density: float, size: int, resolution: int) -> dict:
    """Add W311, rewrite W210 hints of layers with thin scratches3d strokes, add W210 for small layers that
    cover little because of them. ``warnings`` (dicts) is changed in place; returns the octave notes."""
    nodes = {n["id"]: n for n in doc.get("nodes", [])}
    w311, notes = noise_findings(doc, density, size)
    have = {(w.get("code"), w.get("node")) for w in warnings if isinstance(w, dict)}
    warnings += [w for w in w311 if ("W311", w["node"]) not in have]
    from patina.core.stack import NEARLY_EMPTY_ATLAS

    flagged = set()
    for w in warnings:
        if not isinstance(w, dict) or w.get("code") != "W210":
            continue
        layer = nodes.get(w.get("node"))
        mask = ((layer or {}).get("inputs") or {}).get("mask")
        if not mask:
            continue
        causes = thin_scratches(doc, mask, density, size, resolution)
        if causes:
            w["hint"] = "likely cause: " + "; ".join(causes)
            w["data"] = dict(w.get("data") or {}, causes=causes)
            flagged.add(w.get("node"))
    for L in (material or {}).get("layers") or []:
        if not L.get("small") or L.get("node") in flagged or L.get("coverage", 100.0) >= 100.0 * NEARLY_EMPTY_ATLAS:
            continue
        layer = nodes.get(L.get("node"))
        mask = ((layer or {}).get("inputs") or {}).get("mask")
        causes = thin_scratches(doc, mask, density, size, resolution) if mask else []
        if causes:
            warnings.append({"code": "W210", "severity": "warning", "node": L.get("node"),
                             "message": f"layer '{L['name']}' (small) covers {L['coverage']:.2f}% of the mesh and its "
                                        f"strokes are too thin to draw at full strength at {size} px",
                             "hint": "likely cause: " + "; ".join(causes),
                             "data": {"layer": L["name"], "coverage": L["coverage"], "small": True,
                                      "causes": causes}})
    return notes


__all__ = ["apply", "noise_findings", "thin_scratches", "item_notes"]
