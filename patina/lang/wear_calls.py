"""thing.edge_wear(...), thing.dirt(...), thing.dust(...), thing.streaks(...): wear that has a cause, in one call.

Each is a few lines of the recipe language, written out here: a measured map of the mesh says where (patina.mesh.maps), noise frays the outline (the node wear_mask).
The noise multiplies the map and at most doubles it, so a flat, open face far from every edge and hollow stays clean, whatever the noise is. The side of a
round bar bends a little everywhere without being an edge: BEND is taken off the curvature first, so that a bar with a radius of more than five widths of wear stays clean too.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from patina.lang.sig import ParamSig
from patina.mesh.maps import EDGE, edge_level, hollow_level

SHARP = 1 / 3 / EDGE                                     # convexity right on a sharp right-angled edge
BEND = 0.1                                               # convexity that is no edge yet: a bar with a radius of r has width / (2 r) all over


@dataclass(frozen=True)
class Wear:
    doc: str
    params: tuple[ParamSig, ...]
    text: object                                         # values -> the recipe text of it


def _rare(level: float, amount: float) -> float:
    """The level for an amount: the last few percent only where the noise is strongest, nothing at 0."""
    return min(10.0, max(0.002, level * (1 + 4 * (1 - amount) ** 8)))


def _cloud(size: float, seed: int, more: str = "", of: str = "thing.position", low: float = 0.32, high: float = 0.68) -> str:
    return f"levels(fbm3d({of}, scale={min(1000.0, max(0.01, 1 / size)):.6g}, seed={seed}{more}), {low}, {high})"


def _patchy(fine: str, size: float, seed: int, least: float, low: float = 0.32, high: float = 0.68) -> str:
    """fine noise, stronger in some places and weaker in others: worn stretches and clean ones."""
    return f"min({fine} * ({least:.6g} + {2 * (1 - least):.6g} * {_cloud(size, seed, ', octaves=3', low=low, high=high)}), 1)"


def _mask(cause: str, noise: str, level: float, v: dict) -> str:
    if v["amount"] <= 0:
        return f"wear_mask({cause}, level=10, contrast=1)"                   # none at all, at a corner or in a crack either
    return f"wear_mask({cause}, noise={noise}, level={_rare(level, v['amount']):.6g}, contrast={v['contrast']:.6g})"


def _edge_wear(v: dict) -> str:
    w, s = v["width"], v["seed"]
    chips = f"(0.7 * {_cloud(2 * w, s + 1, ', octaves=8, gain=0.68')} + 0.3 * levels(worley3d(thing.position, scale={min(1000.0, 1 / (1.5 * w)):.6g}, seed={s + 2}).f1, 0.1, 0.75))"
    noise = v["noise"] or _patchy(chips, 12 * w, s + 3, max(0.0, v["amount"] - 0.5), 0.42, 0.62)           # a worn edge is a broken line: whole stretches keep their paint
    a = min(v["amount"], 0.5)                            # up to here the band gets wider, from here on what is left of the paint in it goes too
    level = (SHARP * edge_level(a) - BEND) * (2 * (1 - max(v["amount"], 0.5))) ** 2
    return _mask(f"max(thing.convexity({2 * w:.6g}) - {BEND}, 0)", noise, level, v)


def _dirt(v: dict) -> str:
    w, s = v["width"], v["seed"]
    noise = v["noise"] or _patchy(_cloud(1.5 * w, s + 1, ", octaves=7, gain=0.62"), 14 * w, s + 2, 0.5)
    return _mask(f"1 - thing.ambient_occlusion({min(4 * w, 5):.6g})", noise, 0.5 * hollow_level(v["amount"] / 2), v)


def _dust(v: dict) -> str:
    w, s = v["width"], v["seed"]
    noise = v["noise"] or f"(0.3 + 0.4 * {_patchy(_cloud(0.8 * w, s + 1, ', octaves=8, gain=0.65'), 8 * w, s + 2, 0.5)})"        # it lies everywhere, only not evenly
    level = 0.75 * (2 * (1 - v["amount"])) ** 1.5 + 0.02
    lies = f"levels(thing.world_normal.z, 0.5, 0.95) * (0.75 + min(1 - thing.ambient_occlusion({min(4 * w, 5):.6g}), 0.5))"
    return _mask(lies, noise, level, v)


def _streaks(v: dict) -> str:
    w, n, s = v["width"], min(2 * v["length"], 5.0), v["seed"]
    from_ = f"thing.run_start({n:.6g})"
    noise = v["noise"] or _patchy(_cloud(1.8 * w, s + 1, ", octaves=5, gain=0.6", f"vec3({from_}.x, {from_}.y, {from_}.z * 0.05)", 0.40, 0.72), 14 * w, s + 2, 0.4)
    return _mask(f"thing.runs({n:.6g})", noise, max(0.01, 1 - v["amount"]), v)


def _p(name: str, lo: float, hi: float, default: float) -> ParamSig:
    return ParamSig(name, "Float", default, lo=lo, hi=hi)


SEED = ParamSig("seed", "Seed", 0)
CALLS: dict[str, Wear] = {
    "edge_wear": Wear("chips and rubbed-off paint along the edges (curvature), a broken line up to amount 0.5, more and more of it closed above. width: metres from a sharp edge to where the bare band ends at amount 0.5; the noise frays it",
                      (_p("amount", 0, 1, 0.5), _p("width", 0.0001, 0.5, 0.003), _p("contrast", 0, 1, 0.9), SEED), _edge_wear),
    "dirt": Wear("dirt in corners, grooves and round bolts (ambient occlusion). width: metres it reaches out from the foot of a wall at amount 0.5",
                 (_p("amount", 0, 1, 0.5), _p("width", 0.0001, 1.0, 0.008), _p("contrast", 0, 1, 0.35), SEED), _dirt),
    "dust": Wear("dust on whatever faces up (world normal), thicker in its corners; none on walls and undersides. width: metres of its drifts",
                 (_p("amount", 0, 1, 0.5), _p("width", 0.0001, 1.0, 0.02), _p("contrast", 0, 1, 0.2), SEED), _dust),
    "streaks": Wear("what has run down a wall from ledges, seams and top edges. length: metres they reach at amount 0.5; width: metres of one run",
                  (_p("amount", 0, 1, 0.5), _p("width", 0.0001, 0.5, 0.004), _p("contrast", 0, 1, 0.4), _p("length", 0.001, 2.5, 0.12), SEED), _streaks),
}


def signature(name: str) -> str:
    return f"{name}(" + ", ".join(f"{p.name}={p.default:g}" for p in CALLS[name].params) + ", noise=None)"


def parsed(text: str, like: ast.AST) -> ast.expr:
    """The text as an expression that says it stands where `like` does."""
    e = ast.parse(text, mode="eval").body
    for n in ast.walk(e):
        ast.copy_location(n, like)
    return e


__all__ = ["CALLS", "parsed", "signature"]
