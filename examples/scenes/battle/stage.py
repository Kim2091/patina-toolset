"""The walker at rest with real rockets in its tubes, and the field round it, without fire: what the film moves."""
from dataclasses import replace
import march
import numpy as np
import convoy
import walker
import far
import field
import tank_wreck
import wound
from field_ground import EYE, WRECK
from patina.shape import *
from schemes import SCHEME

MUDDY = {"paint_a": "#5f5140", "paint_b": "#40392c", "bolt_paint_a": "#54483a", "bolt_paint_b": "#40392c"}           # paint that damp earth has been rubbed into; dry earth lies on it in patches


def rocket():
    body = turned([(0, 0), (0.085, 0), (0.118, 0.10), (0.128, 0.14), (0.128, 1.10), (0.118, 1.18), (0.085, 1.28), (0.045, 1.335), (0, 1.35)], n=24).of("missile")
    return body + turned([(0.127, 0.92), (0.1312, 0.925), (0.1312, 0.955), (0.127, 0.96)], n=24).of("mark_o")


def fins():
    fin = plate([(0.0, 0.0), (0.16, -0.03), (0.16, 0.10), (0.0, 0.26)], 0.012, 0.003).turn(90, "x").move(0.122, 0.006, 0.03).of("steel_worn")
    return join([fin.turn(a + 45, "z") for a in (0, 90, 180, 270)])


def case_():
    return turned([(0, 0), (0.048, 0), (0.048, 0.010), (0.042, 0.014), (0.046, 0.022), (0.045, 0.184), (0.032, 0.216), (0.032, 0.264), (0.027, 0.264), (0.027, 0.016), (0, 0.016)], n=18).move(0, 0, -0.13).of("brass_")


def in_view(part):
    """Loose things that the camera never sees, or only as a pixel or two, are left out."""
    from patina.shape.cross import pieces_of
    out = []
    for n in part.nets:
        k = pieces_of(n.P, n.T); c = n.P[n.T].mean(1); size = np.bincount(k); mid = np.stack([np.bincount(k, c[:, i]) for i in range(3)], 1) / size[:, None]
        big = np.zeros(len(size)); np.maximum.at(big, k, np.linalg.norm(c - mid[k], axis=1))
        d = mid[:, :2] - EYE; away = np.hypot(*d.T); way = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 360
        ok = ((way > 84) & (way < 158) | (away < 4)) & (big > away * 0.0012) & ~((convoy.off(mid[:, 0], mid[:, 1]) < 2.1 + big) & (big > 0.06)); on = ok[k]          # nothing large lies where the tank drives
        if on.any(): v, i = np.unique(n.T[on], return_inverse=True); out.append(replace(n, P=n.P[v], N=n.N[v], T=i.reshape(-1, 3), **{a: getattr(n, a)[v] for a in ("UV", "C") if getattr(n, a, None) is not None}))
    return Part(out)


def build():
    march.NOW[0] = -1.0                                           # only the prints it stands in at the start
    m = walker.build()
    px = dict(skin="armour", worn=0.6, dirt=0.85, dust=0.25, rust=0.6, tune={"mud": 4.2}, pixel=0.004)
    hard = lambda v, k: min(1.0, v * k)                            # seen from 30 m through blown sand, so it needs more of everything than a model that one walks round
    for name, k in list(m.stuffs.items()):
        if px and k.wear is not None and k.wear.given and not k.clear and not name.startswith("mark_"):
            w = k.wear; tune = dict(w.tune)
            if name in MUDDY: tune["mud"] = 4.2
            m.stuffs[name] = replace(k, wear=replace(w, worn=hard(w.worn, 1.45), dirt=hard(w.dirt, 1.75), dust=hard(w.dust, 0.8), rust=hard(w.rust, 1.4), tune=tuple(tune.items())))
    for k, c in MUDDY.items():                                    # it has come a long way: earth on feet and ankles
        m.stuff(k + "_mud", colour=c, rough=0.7, metal=0, **px)
    for q in m.parts:
        if q.name.startswith(("foot", "ankle")):
            q.part.nets[:] = [replace(n, stuff=n.stuff + "_mud") if n.stuff in MUDDY else n for n in q.part.nets]
    m.stuff("brass_", "#b08d4a", 0.32, 1, worn=0.3, dirt=0.15)
    at_rest = march.frames(march.REST); m.thing("shots")                # each ages by its own size and shape, not by that of the whole battlefield
    for name, M in at_rest.items():
        what = {"rocket": rocket, "fins": fins, "case": case_}.get(name.split("_")[0])
        if what:
            m.add(name, lambda M=M, what=what: what().put(M))
    whole = next(q for q in m.parts if q.name == "arm_armour_l").part; A = at_rest["armour_whole"]
    m.stuff("steel_torn", "#4d4945", 0.5, 1, worn=0.35, dirt=0.2)
    torn = wound.torn(whole.put(np.linalg.inv(A))).put(at_rest["armour_torn"])
    # the hit plate has paint of its own: blown off, charred and sooty round the place where the shell went in
    burn = dict(zip(("burn_x", "burn_y", "burn_z"), map(float, (at_rest["armour_torn"] @ (*wound.AT, 1))[:3]))) | {"burn": 0.42, "mud": 0}
    for n in torn.nets:
        if n.stuff in MUDDY:
            k = m.look(n.stuff)
            if px: m.stuff(n.stuff + "_hit", colour=k.plain[0], rough=k.plain[1], metal=0, **{**px, "tune": burn, "pixel": 0.003})
            n.stuff += "_hit" if px else ""
    m.thing(""); m.add("torn_armour", torn)
    m.thing("scraps")
    for i, s in enumerate(wound.scraps()):
        m.add(f"scrap_{i}", s.put(at_rest[f"scrap_{i}"]))
    m.thing("field"); field.add_field(m)
    at = WRECK; earth = tank_wreck.ground_from(field.height, at)
    m.thing("wreck"); detail(0.002); convoy.TANK.add(m, "wreck", at, pixel=0.005, ground=earth)
    field.SMOKE[:] = [(tuple((at @ (*p, 1))[:3]), {"engine": "engine deck, open"}.get(k, k)) for k, (p, _) in convoy.TANK.places("wreck", ground=earth).items()]
    m.thing("tank"); detail(0.004); convoy.TANK.add(m, "tank", convoy.PARKED, pixel=0.008); detail()
    m.thing("far"); far.add(m)
    for q in m.parts:
        if q.name in ("field_clods", "field_rubble_brick", "field_rubble_concrete", "field_casings", "field_litter"):
            q.part = in_view(q.part() if callable(q.part) else q.part)
    return m
