"""The colours of the walker. WALKER_SCHEME=winter patina sheet walker.py ... ; every scheme is the same machine with other paint.

a: the large plates, b: the body below them and the smaller plates, w and o: what is painted on with a stencil. more: paints that only this scheme has.
where(part, paint, height): which paint a piece gets instead; height: metres in the frame of the torso."""
import os
from dataclasses import replace

import numpy as np

AGE = dict(worn=0.4, dirt=0.5, dust=0.4, rust=0.45)


def flag(part, paint, height):
    """Five stripes from the top down: blue, pink, white, pink, blue. They change where one plate ends and the next begins."""
    if not paint.startswith("paint_"):
        return paint
    if part.startswith("foot"):
        return "paint_blue"
    if part.startswith(("shin", "knee")):
        return "paint_pink"
    if part.startswith(("thigh", "pelvis", "hip")):
        return "paint_white"
    if part.startswith(("hull_deck", "hull_fan", "hull_brow", "hull_mast", "hull_door", "arm_armour")):
        return "paint_blue"
    return "paint_blue" if part.startswith("hull") and height > 2.0 else "paint_pink"


def knees(part, paint, height):
    """The marks are dark, and the guards of the knees too: there they take the other colour."""
    return "mark_o" if paint == "mark_w" and part.startswith("knee") else paint


SCHEMES = {
    "desert": dict(a="#9a9078", b="#45544a", w="#d8d4c6", o="#c4571f"),
    "winter": dict(a="#c6c7c2", b="#3d444a", w="#25282b", o="#c4571f", where=knees, seed=10,             # meltwater has stood on it all winter
                   age=dict(worn=0.5, dirt=0.45, dust=0.05, rust=0.8), tune={"mud": 0.3, "melt": 0.8}, snow=dict(deep=0.07, melt=0.45, wind=0.5, seed=3, warm=("hull_stacks", "hull_vents"))),
    "industrial": dict(a="#bd861c", b="#34373a", w="#1f2123", o="#d8d4c6", where=knees, seed=20,         # knocked about and dirty: it works for its living
                       age=dict(worn=0.6, dirt=0.45, dust=0.35, rust=0.4), tune={"mud": 1.5}),
    "navy": dict(a="#5d6e7d", b="#76302a", w="#d8d4c6", o="#d8a13a", seed=30,                                    # salt water: little mud and dust, rust that runs
                 age=dict(worn=0.35, dirt=0.35, dust=0.1, rust=0.9), tune={"mud": 0.0, "melt": 0.25}),
    "dark": dict(a="#43484b", b="#26292c", w="#d2601a", o="#d2601a", seed=40,                                    # dust shows most on black
                 age=dict(worn=0.4, dirt=0.3, dust=0.6, rust=0.2)),
    "trans_flag": dict(a="#f394ab", b="#f394ab", w="#f4f2ec", o="#4fc4f5", where=flag, more={"paint_blue": "#4fc4f5", "paint_pink": "#f394ab", "paint_white": "#efeee9"},
                       age=dict(worn=0.33, dirt=0.35, dust=0.25, rust=0.3), tune={"mud": 0.7}, seed=50),
}
NAME = os.environ.get("WALKER_SCHEME") or "desert"
if NAME not in SCHEMES:
    raise SystemExit(f"WALKER_SCHEME={NAME}: there is no such scheme; there are: " + ", ".join(SCHEMES))
SCHEME = SCHEMES[NAME]


def paints(c):
    """Every paint of the scheme as a stuff; c: see stuffs() in walker.py."""
    k, age, tune = SCHEME, SCHEME.get("age", AGE), {"tune": SCHEME["tune"]} if "tune" in SCHEME else {}
    for i, (name, colour) in enumerate({"paint_a": k["a"], "paint_b": k["b"], **k.get("more", {})}.items()):
        c(name, colour, 0.6, skin="armour", **({"seed": k.get("seed", 0) + i} if k.get("seed", 0) + i else {}), **age, **tune)
        c(f"bolt_{name}", colour, 0.6, skin="armour", seed=k.get("seed", 0) + i + 7, pixel=0.0012, **{**age, "worn": min(1, age["worn"] + 0.15)}, **tune)          # painted over with the plate; spanners have been on it
    for name in "wo":
        c(f"mark_{name}", k[name], 0.6, under=k["a"], worn=0.45, dirt=0.35, dust=0.35)


def weather():
    """The frame has stood in the same water as the plates."""
    t = {k: v for k, v in SCHEME.get("tune", {}).items() if k == "melt"}
    return {"tune": t} if t else {}


def repaint(m, torso):
    """The pieces of a finished model get the paint that the scheme wants there."""
    where = SCHEME.get("where")
    if where is None:
        return
    back = np.linalg.inv(torso)

    def new(part, n):
        bolt = "bolt_" if n.stuff.startswith("bolt_") else ""
        return bolt + where(part, n.stuff.removeprefix("bolt_"), float(((n.P.min(0) + n.P.max(0)) / 2) @ back[2, :3] + back[2, 3]))
    for q in m.parts:
        q.part.nets[:] = [replace(n, stuff=new(q.name, n)) if n.stuff.startswith(("paint_", "mark_", "bolt_paint_")) else n for n in q.part.nets]
