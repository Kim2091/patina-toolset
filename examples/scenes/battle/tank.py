"""The tank of the battle, in service and burnt out. parts(state) -> {link: part in its own frame}, rest(state) -> {link: matrix in the frame of the tank}, add(m, state, place) -> {part name: link}."""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from tank_lib import *
import tank_gear as G
import tank_hull as H
import tank_turret as V
import tank_mats as K
import tank_wreck as W

SIDES = {"l": 1, "r": -1}
flip = lambda p, s: p if s > 0 else p.mirror("x")  # noqa: E731


def named(state):
    return {"live": "tank"}.get(state, state)


def pieces(state="tank", ground=W.FLAT):
    """{link: {piece: how it is made}}"""
    if named(state) == "wreck": return wreck_pieces(ground)
    o = {"hull": {"body": H.body, "ring": H.ring, "glacis": H.glacis, "lamps": H.lamps, "hooks": H.hooks, "spares": H.spare_links, "guards": H.mudguards, "driver": H.driver, "deck": H.engine_deck, "tools": H.tools,
                  "cables": lambda: H.cable(1) + H.cable(-1), "rails": lambda: H.rail(1) + H.rail(-1), "hinges": lambda: join([H.skirt_hinges(i, s, rich=s > 0) for i in range(6) for s in (1, -1)]),
                  "skirts_l": lambda: H.skirts(1, gone=(4,), bent={5: H.curl(1, 0.20), 3: H.curl(-1, 0.03, 2)}), "skirts_r": lambda: H.skirts(-1, bent={4: H.curl(1, 0.05)}), "side_l": lambda: H.side_things(1), "side_r": lambda: H.side_things(-1), "rear": H.rear_things, "marks": H.marks,
                  "arms_l": G.arms, "arms_r": lambda: G.arms(rich=False).mirror("x")}}
    for side, s in SIDES.items():
        for i in range(7): o[f"wheel_{side}{i}"] = {"": lambda s=s, i=i: flip(G.road_wheel(rich=s > 0).turn(23 * i, "x"), s)}
        for i in range(3): o[f"roller_{side}{i}"] = {"": lambda s=s: flip(G.roller(), s)}
        o[f"idler_{side}"] = {"": lambda s=s: flip(G.idler(), s)}; o[f"sprocket_{side}"] = {"": lambda s=s: flip(G.sprocket(), s)}
        o[f"track_{side}"] = {"": lambda s=s: copies(G.link_(rich=s > 0), G.link_frames(G.track_line(), x=s * G.TX))}
    o["turret"] = {"body": V.body, "modules": lambda: V.modules(1) + V.modules(-1), "bins": lambda: V.bin_(1)[0] + V.bin_(-1)[0], "smoke": lambda: V.smoke(1) + V.smoke(-1), "cupola": lambda: V.cupola(V.CMD) + V.cupola(V.LDR, scopes=0), "ringgun": V.gun_ring, "sights": V.sights,
                   "roof": V.roof_things, "basket": V.basket, "stowage": V.stowage, "marks": V.marks}
    o["gun"] = {"": V.mantlet}; o["barrel"] = {"": V.barrel}
    return o


def rest(state="tank", yaw=0.0, pitch=0.0, recoil=0.0, travel=0.0, ground=W.FLAT):
    """{link: matrix} in the frame of the tank. yaw, pitch (up), recoil (metres), travel: metres driven. ground: see parts()."""
    if state == "wreck": return wreck_rest(ground)
    M = {"hull": np.eye(4)}
    for side, s in SIDES.items():
        t = lambda y, z, r: T_(s * G.TX, y, z) @ R_(math.degrees(travel / r))  # noqa: E731,B023
        for i, (y, z) in enumerate(G.WHEELS): M[f"wheel_{side}{i}"] = t(y, z, G.WR)
        for i, (y, z) in enumerate(G.ROLLERS): M[f"roller_{side}{i}"] = t(y, z, G.RR)
        M[f"idler_{side}"] = t(*G.IDLER, G.IR); M[f"sprocket_{side}"] = t(*G.SPROCKET, G.TEETH * G.PITCH / 2 / np.pi) @ R_(sprocket_phase()); M[f"track_{side}"] = np.eye(4)
    M["turret"] = T_(*RINGAT) @ R_(yaw, "z"); M["gun"] = M["turret"] @ T_(*TRUNNION) @ R_(-pitch); M["barrel"] = M["gun"] @ T_(0, recoil, 0)
    return M


def wreck_pieces(ground=W.FLAT):
    o = pieces("tank"); h = o["hull"]
    h.update(body=W.hull_body, glacis=lambda: H.glacis(missing=((1, 1), (0, 0), (2, 1)), gone=((3, 0),)), lamps=lambda: H.lamps(broken=True), guards=W.guards, driver=W.driver, deck=W.deck, cables=lambda: H.cable(1) + W.cable_r(), skirts_l=W.skirts_l, skirts_r=W.skirts_r,
             hinges=lambda: join([H.skirt_hinges(i, s, rich=s < 0) for i in range(6) for s in (1, -1)]), arms_l=lambda: G.arms(W.drops("l"), rich=False), arms_r=lambda: G.arms(W.drops("r")).mirror("x"))
    for k in ("tools", "marks", "spares"): h.pop(k)
    for side, s in SIDES.items():
        for i in range(7): o[f"wheel_{side}{i}"] = {"": lambda s=s, i=i: flip(G.road_wheel(rich=s < 0, rubber=False).turn(31 * i, "x"), s)}
        for i in range(3): o[f"roller_{side}{i}"] = {"": lambda s=s: flip(G.roller(rubber=False), s)}
    o.pop("wheel_%s%d" % W.LOST); o.pop("track_r")
    down = lambda p: tuple(at(W.HULL, (G.TX, *p))[1:])  # noqa: E731
    o["track_l"] = {"": lambda: copies(G.link_(pads=False, rich=False), G.link_frames(G.track_line(0.055, [tuple(W.wheel_at("l", i)[1:]) for i in range(7)], W.RIM, down(G.IDLER), down(G.SPROCKET), [down(r) for r in G.ROLLERS]), x=G.TX + 0.02))}
    t = o["turret"]
    t.update(body=W.turret_body, modules=W.modules, bins=lambda: V.bin_(1)[0] + W.bin_r(), cupola=W.cupolas, ringgun=lambda: V.gun_ring(False), sights=lambda: V.sights(False), roof=lambda: V.roof_things(False, False), basket=lambda: W.sag(V.basket()), stowage=W.leftovers)
    t.pop("marks"); h["rear"] = lambda: H.rear_things(False)
    o["track_thrown"] = {"": lambda: W.thrown(ground)}; o["ash"] = {"": lambda: W.ash(ground)}
    return o | {k: {"": lambda k=k: W.debris()[k]} for k in W.debris_rest()}


def wreck_rest(ground=W.FLAT):
    M = {"hull": W.HULL, "track_l": np.eye(4), "track_thrown": np.eye(4), "ash": np.eye(4), **W.debris_rest(ground)}; lean = R_(-1.9, "y")
    for side, s in SIDES.items():
        for i in range(7): M[f"wheel_{side}{i}"] = T_(*W.wheel_at(side, i)) @ lean
        for i, (y, z) in enumerate(G.ROLLERS): M[f"roller_{side}{i}"] = W.HULL @ T_(s * G.TX, y, z)
        M[f"idler_{side}"] = W.HULL @ T_(s * G.TX, *G.IDLER); M[f"sprocket_{side}"] = W.HULL @ T_(s * G.TX, *G.SPROCKET)
    M["turret"] = W.HULL @ W.turret_rest(); M["gun"] = M["turret"] @ T_(*TRUNNION) @ R_(8.5); M["barrel"] = M["gun"] @ T_(0, 0.24, 0); M.pop("wheel_%s%d" % W.LOST)
    return M


def sprocket_phase():
    """Degrees, so that its teeth stand between the connectors of the links."""
    F = G.link_frames(G.track_line()); c = F[:, 1:3, 3] - F[:, 1:3, 2] * 0.017 - np.array(G.SPROCKET); i = np.argmax(c[:, 0]); a = math.degrees(math.atan2(c[i, 1], c[i, 0]))
    return a % (360 / G.TEETH)


def openings(state, place_):
    """Where smoke came out: (x, y, z, reach, how black) in the world."""
    M, T = place_ @ rest(state)["hull"], place_ @ rest(state)["turret"]; g = H.side_at(2.62, 1.44).at
    o = [(*at(M, g), 0.55, 0.75), (*at(T, (TRUNNION[0], TRUNNION[1] - V.GUN, TRUNNION[2])), 0.45, 0.6)]
    if state == "wreck":
        R = place_
        o = [(*at(T, V.roof(*V.CMD).at), 1.20, 1.0), (*at(T, V.roof(*V.LDR).at), 1.20, 1.0), (*at(T, (0.0, 1.62, 0.70)), 1.30, 1.0), (*at(T, (-0.35, -0.75, 0.0)), 1.05, 1.0), (*at(T, (0.5, -1.15, 0.35)), 0.50, 0.9), (*at(M, (*H.DRIVER, H.D)), 0.75, 1.0), (*at(M, (-0.60, 2.5, H.D)), 1.50, 1.0),
             (*at(M, (0.60, 2.5, H.D)), 1.40, 1.0), (*at(M, H.side_at(-0.62, 1.37, -1).at), 0.42, 0.9), *[(*at(R, (s * 1.45, y, 0.55)), 0.62, 0.65) for s in (-1, 1) for y in (-1.9, 0.9, 2.5)]]
    return [tuple(float(v) for v in q) for q in o]


def add(m, state="tank", place_=None, only=None, pixel=0.004, pre=None, ground=W.FLAT):
    """Puts the tank into a Model, its frame at place_ (4 x 4), with all its stuffs; each stuff's name begins with pre (the state, if you say nothing). Gives {part name: link}. Say m.thing(state) before."""
    state = named(state); pre = f"{state}_" if pre is None else pre
    place_ = np.eye(4) if place_ is None else place_; M = rest(state, ground=ground); link = {}
    if os.environ.get("TANK_PLAIN"): plain(m, pre)
    else: K.stuffs(m, state, openings(state, place_), pixel, pre)
    from dataclasses import replace
    ours = lambda p: Part([replace(n, stuff=pre + n.stuff) if pre + n.stuff in m.stuffs else n for n in burnt(p, state).nets])  # noqa: E731
    for l, q in pieces(state, ground).items():
        for k, make in q.items():
            n = f"{state}_{l}" + (f"_{k}" if k else "")
            if only and not any(x in n for x in only): continue
            m.add(n, lambda make=make, l=l: ours(make().put(place_ @ M[l]))); link[n] = l
    m.see_through(*[k for k in link if any(x in k for x in ("rails", "skirts", "side_", "ringgun", "hinges", "basket", "deck", "track", "guards", "ash"))])
    return link


def parts(state="tank", ground=W.FLAT):
    """{link: part}, each in its own frame (rest() says where that is), stuffs already under their final names."""
    state = named(state)
    return {l: sum((Part([type(n)(n.P, n.N, n.T, n.UV, f"{state}_{n.stuff}" if n.stuff in K.NAMES else n.stuff, n.C) for n in burnt(f(), state).nets]) for f in q.values()), Part()) for l, q in pieces(state, ground).items()}


def track_links(side="l", travel=0.0):
    """(n, 4, 4): where each link of a track is after so many metres forward, in the frame of the tank. The link itself: G.link_(). For a film in which the tracks run: one part for each link instead of track_l."""
    return G.link_frames(G.track_line(), travel, SIDES[side] * G.TX)


def places(state="tank", **how):
    """{name: (place, way)} in the frame of the tank: where fire, smoke and flashes come out. how: yaw, pitch .. as for rest()."""
    M = rest(state, **how); T, B_, U_ = M["turret"], M["barrel"], M["hull"]
    o = {"muzzle": (at(B_, (0, -V.GUN, 0)), way(B_, (0, -1, 0))), "coaxial": (at(M["gun"], (-0.285, -0.52, 0.055)), way(M["gun"], (0, -1, 0))), "exhaust": (at(U_, H.side_at(2.62, 1.40, 1, 0.04).at), way(U_, H.side_at(2.62, 1.40).z)),
         "hatch_commander": (at(T, V.roof(*V.CMD).at + (0, 0, 0.10)), way(T, UP)), "hatch_loader": (at(T, V.roof(*V.LDR).at + (0, 0, 0.10)), way(T, UP)), "hatch_driver": (at(U_, (*H.DRIVER, H.D + 0.03)), way(U_, UP)),
         "engine": (at(U_, (0, 2.4, H.D)), way(U_, UP)), "engine_right": (at(U_, (-0.60, 2.86, H.D)), way(U_, UP)), "engine_left": (at(U_, (0.60, 1.95, H.D)), way(U_, UP)), "ammunition": (at(T, (0, 1.58, 0.72)), way(T, UP)), "ring_gap": (at(T, (-0.45, -0.85, -0.05)), way(U_, unit(np.array((-0.45, -0.85, 0.3))))),
         "hole_hull": (at(U_, H.side_at(-0.62, 1.37, -1).at), way(U_, (-1, 0, 0)))}
    return o


def burnt(p, state):
    """Rubber, cloth and glass did not survive the fire."""
    return p.of({k: v for k, v in dict(rubber="cinder", tarp="cinder", glass_dark="dark", lens_amber="dark", lens_red="dark", lens_coated="dark").items() if any(n.stuff == k for n in p.nets)}) if state == "wreck" else p


def plain(m, pre):
    for k, c in K.PLAIN.items(): m.stuff(pre + k, colour=c, rough=0.55)


def build():
    detail(float(os.environ.get("TANK_DETAIL", 0.0015)))
    m = Model(); s = os.environ.get("TANK_STATE", "tank"); add(m, s, only=os.environ.get("TANK_ONLY", "").split(",") if os.environ.get("TANK_ONLY") else None, pixel=float(os.environ.get("TANK_PIXEL", 0.004)))
    return m
