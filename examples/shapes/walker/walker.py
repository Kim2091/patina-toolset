"""A heavy two-legged walker, about 9 m high, one person: an own design.

    patina sheet walker.py                 the standing pose
    patina sheet walker_step.py            the same machine in mid-step
Bones and angles: rig.py. Blocks: lib.py. Pieces: legs.py, body.py.
"""
import os

import cabin
import joints
from details import *
from schemes import paints, repaint, SCHEME, weather


def build(pose=None):
    from rig import STAND
    P = pose or STAND
    detail(0.0015)
    m = Model()
    stuffs(m)

    def cast(name, make):                                        # large rounded castings: coarser curves, they are 1 to 2 m long
        detail(0.004)
        m.add(name, lambda: lighter(make(), tol=0.003, turn=9))
        detail(0.0015)

    def plain(name, make, tol=0.003):                            # round things that are not looked at from near
        detail(tol)
        m.add(name, make)
        detail(0.0015)

    PV, TO = P.pelvis, P.torso

    cast("pelvis_cast", lambda: pelvis().put(PV))
    m.add("pelvis_apron", lambda: pelvis_apron().put(PV))
    m.add("pelvis_slewing", lambda: slewing().put(PV))
    for side, k in (("l", 1), ("r", -1)):
        L = P.leg[side]
        flip = (lambda p: p) if k > 0 else (lambda p: p.mirror("x"))
        put = lambda p, M, flip=flip: flip(p.put(M)).put(PV)  # noqa: E731
        cast(f"hip_yoke_{side}", lambda: put(yoke(), L.yoke))
        cast(f"hip_carrier_{side}", lambda: put(carrier(-k), L.carrier))
        cast(f"hip_arm_{side}", lambda: put(hip_arm(), L.hub))
        cast(f"thigh_cast_{side}", lambda: put(thigh(), L.thigh))
        m.add(f"thigh_armour_{side}", lambda: put(thigh_armour(k > 0), L.thigh))
        cast(f"shin_cast_{side}", lambda: put(shin(), L.knee))
        m.add(f"shin_armour_{side}", lambda: put(shin_armour(k > 0), L.knee))
        m.add(f"knee_guard_{side}", lambda: put(knee_guard(k > 0) + knee_marks(), L.knee))
        cast(f"ankle_cross_{side}", lambda: put(cross(), L.cross))
        cast(f"foot_cast_{side}", lambda: put(foot(), L.foot))
        m.add(f"foot_armour_{side}", lambda: put(foot_armour(), L.foot))
        m.add(f"foot_heel_{side}", lambda: put(heel_pad(), L.foot))
        m.add(f"foot_toes_{side}", lambda: put(toe(1) + toe(-1), L.toe))
        specs = leg_specs(L, -k); blocks = leg_hose_blocks()
        for c, v in specs.items():
            for i, what in enumerate(("barrel", "rod")):
                plain(f"cyl_{c}_{what}_{side}", lambda: flip(pair(v)[i]).put(PV))
        for b, M in (("pelvis", np.eye(4)), ("thigh", L.thigh), ("shin", L.knee)):
            m.add(f"block_{b}_{side}", lambda: put(blocks[b], M))
    t = lambda name, make: m.add(name, lambda: make().put(TO))  # noqa: E731
    t("hull_body", cabin.hull)
    for k, x in PINIONS.items():
        t(f"hull_pinion_{k}", lambda: pinion().put(pinion_frame(x, P.yaw)))
    t("hull_armour", cabin.hull_armour)
    t("hull_vents", hull_vents)
    t("hull_door", engine_door)
    t("hull_deck", deck)
    t("hull_fan", deck_fan)
    t("hull_stacks", stacks)
    t("hull_brow", brow)
    t("hull_mast", mast)
    t("hull_antennas", antennas)
    t("hull_eyes", lifting)
    t("hull_smoke", smoke)
    t("hull_ladder", ladder)
    t("hull_marks", torso_marks)
    t("cockpit_body", cabin.cockpit)
    t("cockpit_cabin", cabin.room)
    t("hatch_lid", cabin.lid)
    for side, k in (("l", 1), ("r", -1)):
        sh, el = arm_frames(P.arm[side])
        put = lambda p, M, k=k: (p.put(M) if k > 0 else p.put(M).mirror("x")).put(TO)  # noqa: E731
        cast(f"arm_seat_{side}", lambda: put(shoulder_seat(), np.eye(4)))
        cast(f"arm_upper_{side}", lambda: put(upper_arm(), sh))
        m.add(f"arm_armour_{side}", lambda: put(arm_armour() + arm_marks(k), sh))
        for c, v in arm_specs(P.arm[side]).items():
            for i, what in enumerate(("barrel", "rod")):
                plain(f"cyl_{c}_{what}_{side}", lambda: put(pair(v)[i], np.eye(4)))
        m.add(f"block_arm_{side}", lambda: put(arm_hose_blocks(), np.eye(4)))
        plain("launcher_pod" if k > 0 else "cannon_gun", lambda: put(launcher() if k > 0 else cannon(), el), 0.0025)
    now = joints.JOINTS.frames(joints.pose(P))
    for h, r in joints.HOSES.items():
        for side in "lr":
            M, q = now[f"hose_{h}_{side}"]
            m.add(f"hose_{h}_{side}", lambda: hose(q, r, smooth=False).put(M))
    m.see_through("hip_yoke_l", "hip_yoke_r")                    # 6 mm of play between the yoke and the pelvis, it turns there
    m.see_through("cannon_gun", "hull_armour")                   # play beside the ears of the weapon; the armour stands off the hull
    repaint(m, TO)
    if "snow" in SCHEME:
        m.snow(**SCHEME["snow"])
    return m


def leg_specs(L, sy):
    """The cylinders of a leg in the frame of the pelvis (left leg): {name: (eye, eye, pin, pin, bore, closed, stroke, turn)}."""
    out = {}
    for name in ("hip", "knee", "ankle_o", "ankle_i"):
        out[name] = *L.eyes[name], way(L.hub if name == "hip" else L.knee, X), way(L.foot if name.startswith("ankle") else L.knee, X), *CYL[name], 0
    out["steer"] = *L.eyes["steer"], np.array([0, 0, 1.0]), np.array([0, 0, 1.0]), *CYL["steer"], 0
    out["roll"] = *L.eyes["roll"], Y, way(L.carrier, Y), *CYL["roll"], 180 if sy > 0 else 0
    return out


def arm_specs(angles):
    sh, el = arm_frames(angles)
    return {"lift": (at(T_(*SHOULDER), (-0.45, *SH_A)), at(sh, (-0.45, *SH_B)), X, X, 0.060, 0.80, 0.40, 0),
            "bend": (at(sh, (0, EL_A[0], EL_A[1] - UPPER)), at(el, (0, *EL_B)), X, X, 0.060, 0.83, 0.42, 0)}


def pair(spec):
    *a, turn = spec
    return cylinder_pair(*a, turn=turn)


def stuffs(m):
    """Every part its own surface. WALKER=form: plain colours, to judge the form with; WALKER_PIXEL: metres per pixel of the textures (a draft of the whole: 0.004)."""
    form = os.environ.get("WALKER") == "form"
    px = {"pixel": float(os.environ["WALKER_PIXEL"])} if os.environ.get("WALKER_PIXEL") else {}

    def c(name, colour, rough, metal=0, **k):
        m.stuff(name, colour=colour, rough=rough, metal=metal, **({} if form else {**px, **k}))
    paints(c)                                                    # the colours: schemes.py
    c("frame", "#2f3234", 0.6, skin="armour", worn=0.35, dirt=0.45, dust=0.35, rust=0.2, seed=2, **weather())
    c("cast", "#3b3e40", 0.6, skin="casting", worn=0.35, dirt=0.4, dust=0.35, rust=0.25, tune={"seam_at": 0.22, "parting": 0.4})         # else the seam of the thigh falls on an edge; mostly ground off, or it looks like a crack
    c("steel_worn", "#8a8a88", 0.4, 1, skin="machined", worn=0.5, dirt=0.35, dust=0.25, rust=0.1)
    c("rungs", "#2f3234", 0.5, under="steel_worn", worn=0.4, dirt=0.35, dust=0.25, rust=0.1, seed=3)          # painted, and rubbed bare where boots and hands go
    c("bolts", "#55575a", 0.45, 1, skin="machined", worn=0.35, dirt=0.4, dust=0.3, rust=0.15, tune={"film": 1})
    c("gunsteel", "#33353a", 0.38, 1, skin="machined", worn=0.35, dirt=0.3, dust=0.2, rust=0, tune={"film": 1})
    c("chute", "#6a6c6e", 0.42, 1, skin="machined", worn=0.6, dirt=0.3, dust=0.25, rust=0, tune={"drag": 1})
    c("hose", "#1c1c1b", 0.7, skin="rubber", worn=0.35, dirt=0.4, dust=0.4)
    # drafts out of the general recipes, until they get one of their own
    c("cyl_paint", "#4b4f52", 0.45, under="steel", coat=0.4, worn=0.2, dirt=0.35, dust=0.3, rust=0.1)
    c("rod", "#d6d7d8", 0.12, 1, skin="machined", worn=0.1, dirt=0.2, dust=0.1, rust=0, tune={"tool": 0.12, "drag": 0.35, "tarnish": 0, "oil": 0.4})
    c("welds", "#6f6957", 0.6, under="steel", worn=0.3, dirt=0.45, dust=0.35, rust=0.25)
    c("exhaust", "#5a5048", 0.7, 1, worn=0.4, dirt=0.6, dust=0.3, rust=0.18)
    c("inside", "#8b9188", 0.65, skin="armour", worn=0.1, dirt=0.25, dust=0.3, rust=0.05, seed=4)
    c("lining", "#23262a", 0.85, worn=0.2, dirt=0.3, dust=0.4)
    c("missile", "#b8b6ac", 0.5, under="steel", worn=0.15, dirt=0.25, dust=0.25, rust=0)
    cabin.stuffs(m, c)
    m.stuff("glass_armour", colour="#0b1a18", rough=0.03, clear=0.62); m.stuff("screen_lit", colour="#6fd0b0", rough=0.3, glow=0.8)
