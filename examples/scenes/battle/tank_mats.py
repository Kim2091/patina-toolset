"""What the tank is made of. The skins are Patina's own; for what burnt (and round exhaust and muzzle) two of them get one more layer, soot, which lies where the smoke went: soot(). Rust and dust stay as they are."""
import hashlib
import re
from pathlib import Path
import numpy as np
import patina.shape.skin as _skin

OWN = Path(__file__).with_name("made") / "skins"                # made here on the first run


def soot_skin(kind, places, heat=False):
    """skins/armour.pat (or casting) with soot. places: [(x, y, z, reach, how black)] in the world. heat: near them the paint burnt off, so the skin's own rust under lifted paint (melt) grows there."""
    if not places: return kind
    t = (Path(_skin.__file__).parent / f"skins/{kind}.pat").read_text()
    L = ["", "# ---- soot: black round the openings where the smoke came out, drawn out upwards, thinner further off", "so_w = fbm3d(p, scale=1.7, octaves=6, gain=0.6, seed=77).levels(0.28, 0.72)", "so_f = fbm3d(p, scale=14, octaves=4, gain=0.65, seed=78).levels(0.28, 0.72)"]
    for i, (x, y, z, r, k) in enumerate(places):
        L += [f"so_v{i} = split_vec3(p - vec3({x:.3f}, {y:.3f}, {z:.3f}))", f"so_h{i} = max(so_v{i}.z, 0) * 0.45 + max(0 - so_v{i}.z, 0) * 1.9",
              f"so_{i} = {k:.2f} * (1 - (sqrt(so_v{i}.x * so_v{i}.x + so_v{i}.y * so_v{i}.y + so_h{i} * so_h{i}) / {r:.3f} + 0.55 * (so_w - 0.5) + 0.30 * (so_f - 0.5)).smoothstep(0.62, 1.12))"]
    s = "so_0"
    for i in range(1, len(places)): s = f"max({s}, so_{i})"
    L += [f"soot_ = {s}", "so_hot = clamp(1.35 * soot_ + 1.1 * (so_w - 0.42), 0, 1)", ""]
    mark = "# ------------------------------------------------------------ how it is made"
    head, body = t.split(mark)
    a = body.index("\nP = split_vec3(p)") + len("\nP = split_vec3(p)")
    body = body[:a] + "\n".join(L) + body[a:]
    if heat and kind == "armour":                                 # melt: a number before, now a map: most where it was hottest
        i = body.index("so_hot = "); j = body.index("\n", i)
        body = body[:j] + "\nmelt_ = melt * (0.25 + 0.85 * so_hot)" + re.sub(r"\bmelt\b", "melt_", body[j:])
    lay = 'layer("soot", surface(albedo=mix("#0e0c0b", "#2a2521", so_f), roughness=0.97, metallic=0), mask=clamp(1.1 * soot_, 0, 0.96), height=keep())'
    i = body.rindex("material(")
    body = body[:i].replace("coat_weight = ", "coat_weight = (1 - clamp(soot_, 0, 1)) * ").replace("specular_weight = ", "specular_weight = (1 - 0.8 * clamp(soot_, 0, 1)) * ") + body[i:]
    body = body.rstrip()
    body = body[:-2] + "    " + lay + ",\n])\n" if body.endswith("])") else body[:-1] + ", layers=[\n    " + lay + ",\n])\n"
    t = head + mark + body
    OWN.mkdir(parents=True, exist_ok=True)
    for f in (Path(_skin.__file__).parent / "skins/shared").glob("*.pat"):
        g = OWN / "shared" / f.name; g.parent.mkdir(exist_ok=True)
        if not g.exists() or g.read_bytes() != f.read_bytes(): g.write_bytes(f.read_bytes())
    f = OWN / f"{kind}_{hashlib.sha256(t.encode()).hexdigest()[:8]}.pat"
    if not f.exists(): f.write_text(t)
    return str(f)


ARMOUR = dict(coat=0.25, coat_rough=0.5, diffuse_rough=0.6, coat_darkening=0.0)
CAST = dict(coat=1.0, coat_rough=0.28, coat_ior=1.47, diffuse_rough=0.6)


def stuffs(m, state="tank", places=(), pixel=0.004, pre=""):
    """Every stuff under the name pre + its name. pixel: metres for one pixel on the armour; small things get finer ones."""
    burnt = state == "wreck"
    arm, cas = soot_skin("armour", places, burnt), soot_skin("casting", places, burnt)
    def c(name, colour, rough, metal=0, **k):
        px = k.pop("pixel", pixel); m.stuff(pre + name, colour=colour, rough=rough, metal=metal, pixel=px, **{a: (pre + b if a == "under" and not b.startswith("#") and b not in ("steel", "wood") else b) for a, b in k.items()})
    if not burnt:
        age = dict(worn=0.33, dirt=0.55, dust=0.5, rust=0.05); tune = {"mud": 1.25}
        ca = dict(worn=0.35, dirt=0.5, dust=0.45, rust=0.25)
    else:
        age = dict(worn=0.75, dirt=0.45, dust=0.5, rust=1.0); tune = {"mud": 0.15, "melt": 1.85, "patches": 0.3}
        ca = dict(worn=0.9, dirt=0.3, dust=0.55, rust=1.0)
    fine = min(pixel, 0.003)
    c("paint_a", "#9a9078", 0.6, skin=arm, seed=1, tune=tune, **ARMOUR, **age)
    c("paint_b", "#45544a", 0.6, skin=arm, seed=2, tune=tune, **ARMOUR, **age)
    for n_, c_ in (("sleeve", "#9a9078"), ("sleeve_b", "#45544a")): c(n_, c_, 0.6, skin=arm, seed=14, tune={**tune, "mud": 0}, **ARMOUR, **(age if burnt else {**age, "worn": 0.14, "rust": 0.0}))          # the gun: thin sheet that nobody steps on
    c("bolt_paint_a", "#9a9078", 0.6, skin=arm, seed=8, pixel=fine, tune=tune, **ARMOUR, **{**age, "worn": min(1, age["worn"] + 0.15)})
    c("bolt_paint_b", "#45544a", 0.6, skin=arm, seed=9, pixel=fine, tune=tune, **ARMOUR, **{**age, "worn": min(1, age["worn"] + 0.15)})
    c("frame", "#2f3234", 0.6, skin=arm, seed=3, pixel=fine, tune=tune, **ARMOUR, **{**age, "rust": 0.25 if not burnt else 1.0})
    c("exhaust", "#5a5048", 0.7, skin=arm, seed=4, tune={**tune, "melt": 1.5}, **ARMOUR, **{**age, "rust": 0.9})
    c("mantlet", "#938a72", 0.62, skin=arm, seed=6, tune={**tune, "rough_": 2.0, "mill": 0.0, "peel": 1.6, "mud": 0}, **ARMOUR, **age)          # cast too, but skin="casting" turns every sand colour blue-grey on a large piece
    if not burnt: c("wheel", "#857b63" if not burnt else "#5f4a3b", 0.65, skin=cas, tune={"mud": 0.13 if not burnt else 0.02, "parting": 0.2, "sand": 0.7}, **CAST, **{**ca, "dirt": 0.7 if not burnt else 0.35})
    if not burnt: c("cast", "#3b3e40", 0.6, skin=cas, tune={"mud": 0.13 if not burnt else 0.02, "parting": 0.4}, **CAST, **ca)
    if not burnt: c("track", "#4a423b", 0.62, skin="casting", tune={"mud": 0.10 if not burnt else 0.03, "sand": 0.8, "parting": 0}, worn=0.7, dirt=0.75, dust=0.45, rust=0.45 if not burnt else 1.0)
    if not burnt: c("track_bright", "#8d8a86", 0.34, 1, skin="machined", worn=0.6, dirt=0.55, dust=0.3, rust=0.15, tune={"drag": 0.8, "tool": 0.4})
    c("tyre", "#1d1d1c", 0.75, skin="rubber", worn=0.5, dirt=0.6, dust=0.6, diffuse_rough=1.0, fuzz=0.10)
    c("pad", "#232322", 0.8, skin="rubber", worn=0.7, dirt=0.7, dust=0.6, diffuse_rough=1.0)
    c("rubber", "#1c1c1b", 0.7, skin="rubber", worn=0.4, dirt=0.5, dust=0.5, diffuse_rough=1.0)
    if not burnt: c("steel_worn", "#8a8a88", 0.4, 1, skin="machined", worn=0.5, dirt=0.4, dust=0.3, rust=0.15 if not burnt else 1.0)
    c("rungs", "#2f3234", 0.5, under="steel_worn", worn=0.45, dirt=0.35, dust=0.3, rust=0.15)
    if not burnt: c("bolts", "#55575a", 0.45, 1, skin="machined", worn=0.35, dirt=0.5, dust=0.4, rust=0.2 if not burnt else 1.0, tune={"film": 1}, pixel=fine)
    if not burnt: c("gunsteel", "#33353a", 0.38, 1, skin="machined", worn=0.35, dirt=0.35, dust=0.3, rust=0 if not burnt else 1.0, tune={"film": 1})
    if burnt: c("gunsteel", "#33353a", 0.5, skin=arm, seed=5, tune=tune, **ARMOUR, **age); c("lining", "#171412", 0.95, worn=0.1, dirt=0.2, dust=0.1); c("bolts", "#4a4039", 0.7, skin=arm, seed=11, pixel=fine, tune=tune, **ARMOUR, **age); pass
    if burnt:                                                     # thin steel and castings from which the fire took everything: scale and rust all over, steel where things rubbed afterwards
        bare = dict(worn=0.9, dirt=0.35, dust=0.3, rust=1.0)
        for i, (name, colour, melt) in enumerate((("wheel", "#6b5f4c", 2.0), ("cast", "#3b3e40", 1.8), ("track", "#4a4540", 1.3), ("track_bright", "#5b5753", 1.0), ("steel_worn", "#55504b", 1.8))):
            c(name, colour, 0.6, skin=arm, seed=20 + i, tune={"mud": 0.0, "melt": melt, "patches": 0.0, "mill": 0.7}, **ARMOUR, **bare)
    c("cable", "#5a5854", 0.5, 1, worn=0.4, dirt=0.6, dust=0.4, rust=0.1 if not burnt else 1.0)
    c("inside", "#8b9188" if not burnt else "#2a2420", 0.7, worn=0.1, dirt=0.3, dust=0.3)
    if not burnt: c("lining", "#23262a", 0.85, worn=0.2, dirt=0.3, dust=0.4)
    c("mark_w", "#d8d4c6", 0.65, under="#9a9078", worn=0.5, dirt=0.45, dust=0.45)
    c("mark_o", "#c4571f", 0.65, under="#9a9078", worn=0.5, dirt=0.45, dust=0.45)
    c("tarp", "#67664b", 0.9, worn=0.35, dirt=0.5, dust=0.5, diffuse_rough=1.0, fuzz=0.35, fuzz_colour="#a59c80", specular=0.4)
    c("tarp_b", "#8a7d60", 0.9, worn=0.35, dirt=0.5, dust=0.5, diffuse_rough=1.0, fuzz=0.35, fuzz_colour="#b5aa8c", specular=0.4)
    c("pack", "#5b5742", 0.9, worn=0.4, dirt=0.5, dust=0.5, diffuse_rough=1.0, fuzz=0.45, fuzz_colour="#a59c80", specular=0.4)
    c("strap", "#45442f", 0.9, worn=0.3, dirt=0.4, dust=0.4, diffuse_rough=1.0, fuzz=0.5, fuzz_colour="#8d8c70", specular=0.5)
    c("brass_", "#b08d4a", 0.32, 1, worn=0.3, dirt=0.2)
    m.stuff(pre + "welds", colour="#8c836c" if not burnt else "#5c4031", rough=0.65, worn=0.3, dirt=0.5, dust=0.4, pixel=fine, **({"under": "steel", "rust": 0.3} if not burnt else {}))
    m.stuff(pre + "ash", colour="#9a7448", wood=True, worn=0.5, dirt=0.4)
    m.stuff(pre + "aerial", colour="#1c1c1b", rough=0.6)
    if burnt: c("torn", "#55504b", 0.6, skin=arm, seed=31, tune={"mud": 0.0, "melt": 1.6, "patches": 0.0}, **ARMOUR, worn=0.9, dirt=0.3, dust=0.2, rust=1.0)
    else: m.stuff(pre + "torn", colour="#77767a", rough=0.6, skin="casting", worn=0.9, dirt=0.2, dust=0.3, rust=0.3)
    m.stuff(pre + "cinder", colour="#2b2826", rough=0.95, diffuse_rough=1.0, worn=0.2, dirt=0.2, dust=0.25)


PLAIN = dict(paint_a="#9a9078", paint_b="#45544a", frame="#2f3234", cast="#3b3e40", wheel="#8c836c", tyre="#1d1d1c", pad="#232322", track="#4a4642", track_bright="#8a8a88", rubber="#1c1c1b", mark_w="#d8d4c6", mark_o="#c4571f", steel_worn="#8a8a88", bolts="#55575a", gunsteel="#33353a", welds="#8c836c",
             exhaust="#5a5048", inside="#8b9188", lining="#23262a", tarp="#6b6a4e", tarp_b="#8a7d60", pack="#5d5a45", strap="#4b4a38", cable="#4c4b49", ash="#9a7448", aerial="#1c1c1b", rungs="#2f3234", mantlet="#857c67", brass_="#b08d4a", bolt_paint_a="#9a9078", bolt_paint_b="#45544a", sleeve="#9a9078", sleeve_b="#45544a", torn="#77767a", cinder="#3a3633")
NAMES = set(PLAIN)
