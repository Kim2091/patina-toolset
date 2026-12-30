"""thing.edge_wear(...), thing.dirt(...), thing.dust(...), thing.streaks(...): wear that has a cause, in one call.

Each is a few lines of the recipe language, written out here: a measured map of the mesh says where (patina.mesh.maps), noise frays the outline (the node wear_mask).
The noise multiplies the map, so a flat, open face far from every edge and hollow stays clean, whatever the noise is.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from patina.lang.sig import ParamSig
from patina.mesh.maps import EDGE, edge_level, hollow_level

SHARP = 1 / 3 / EDGE                                     # convexity right on a sharp right-angled edge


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


def _patchy(fine: str, size: float, seed: int, least: float) -> str:
    """fine noise, stronger in some places and weaker in others: worn stretches and clean ones."""
    return f"({fine} * ({least} + {2 * (1 - least):.6g} * {_cloud(size, seed, ', octaves=3')}))"


def _edge_wear(v: dict) -> str:
    w, s = v["width"], v["seed"]
    chips = f"(0.7 * {_cloud(2 * w, s + 1, ', octaves=8, gain=0.68')} + 0.3 * levels(worley3d(thing.position, scale={min(1000.0, 1 / (1.5 * w)):.6g}, seed={s + 2}).f1, 0.1, 0.75))"
    noise = v["noise"] or _patchy(chips, 16 * w, s + 3, 0.12)
    return f"wear_mask(thing.convexity({2 * w:.6g}), noise={noise}, level={_rare(SHARP * edge_level(v['amount']), v['amount']):.6g}, contrast={v['contrast']:.6g})"


def _dirt(v: dict) -> str:
    w, s = v["width"], v["seed"]
    noise = v["noise"] or _patchy(_cloud(1.5 * w, s + 1, ", octaves=7, gain=0.62"), 14 * w, s + 2, 0.5)
    return (f"wear_mask(1 - thing.ambient_occlusion({min(4 * w, 5):.6g}), noise={noise}, level={_rare(0.5 * hollow_level(v['amount'] / 2), v['amount']):.6g}, "
            f"contrast={v['contrast']:.6g})")


def _dust(v: dict) -> str:
    w, s = v["width"], v["seed"]
    noise = v["noise"] or _patchy(_cloud(0.8 * w, s + 1, ", octaves=8, gain=0.65"), 8 * w, s + 2, 0.5)
    level = 0.75 * (2 * (1 - v["amount"])) ** 1.5 + 0.02
    lies = f"levels(thing.world_normal.z, 0.5, 0.95) * (0.75 + min(1 - thing.ambient_occlusion({min(4 * w, 5):.6g}), 0.5))"
    return f"wear_mask({lies}, noise={noise}, level={_rare(level, v['amount']):.6g}, contrast={v['contrast']:.6g})"


def _streaks(v: dict) -> str:
    w, n, s = v["width"], min(2 * v["length"], 5.0), v["seed"]
    from_ = f"thing.run_start({n:.6g})"
    noise = v["noise"] or _patchy(_cloud(1.8 * w, s + 1, ", octaves=5, gain=0.6", f"vec3({from_}.x, {from_}.y, {from_}.z * 0.05)", 0.40, 0.72), 14 * w, s + 2, 0.4)
    return f"wear_mask(thing.runs({n:.6g}), noise={noise}, level={_rare(max(0.01, 1 - v['amount']), v['amount']):.6g}, contrast={v['contrast']:.6g})"


def _p(name: str, lo: float, hi: float, default: float) -> ParamSig:
    return ParamSig(name, "Float", default, lo=lo, hi=hi)


SEED = ParamSig("seed", "Seed", 0)
CALLS: dict[str, Wear] = {
    "edge_wear": Wear("chips and rubbed-off paint along the edges (curvature). width: metres from a sharp edge to where the bare band ends at amount 0.5; the noise frays it",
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
