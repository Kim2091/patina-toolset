"""What the surface of a stuff is like beyond colour, roughness and metal: the OpenPBR Surface model, version 1.1 (Academy Software Foundation,
https://academysoftwarefoundation.github.io/OpenPBR/). Names, defaults, ranges and the order of the layers are those of the specification:

    fuzz over coat over (thin film over) metal or dielectric with a diffuse body

``INPUTS`` is the one list of it: the argument of ``m.stuff(...)``, the OpenPBR input it sets, its range, and what it means. The sheet, the GLB and the USD read a ``Surface``.
A skin can say three of them for every place, under their OpenPBR names (``PLACES``); each is multiplied with the value of the stuff. Its line ``lay``, a direction in space along the marks of a tool,
becomes "geometry_tangent": the angle for every place from u to where a highlight is drawn out.
"""

from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass

import numpy as np

COLOUR = "colour"
INPUTS = {                                               # argument: (OpenPBR input, default, lowest, highest, what it is)
    "diffuse_rough": ("base_diffuse_roughness", 0.0, 0.0, 1.0, "how rough the body below the shine is: 0 smooth, 1 like chalk, clay or dry rubber, which stays bright towards its rim"),
    "specular": ("specular_weight", 1.0, 0.0, 1.0, "how much of the reflection is there, metal's too; less than 1 for what is full of tiny pits"),
    "specular_colour": ("specular_color", (1.0, 1.0, 1.0), COLOUR, None, "tint of the reflection; on metal of its rim only (at 82 degrees), copper and gold turn redder there"),
    "ior": ("specular_ior", 1.5, 1.0, 3.0, "refraction, says how strongly something that is no metal reflects: water 1.33, plastic and rubber 1.5, glass 1.52, hard oxide 1.65 to 1.77"),
    "anisotropy": ("specular_roughness_anisotropy", 0.0, 0.0, 1.0, "brushed or turned metal: 0 the same in all directions, 0.5 to 0.8 a highlight drawn out along u of the picture"),
    "anisotropy_turn": ("geometry_tangent", 0.0, -180.0, 180.0, "degrees from u of the picture to where the highlight is drawn out, counter-clockwise; 90 = along v. It lies across the scratches"),
    "coat_rough": ("coat_roughness", 0.0, 0.0, 1.0, "roughness of the clear coat"),
    "coat_colour": ("coat_color", (1.0, 1.0, 1.0), COLOUR, None, "what the light keeps on its way through the coat and back: tinted varnish, oil"),
    "coat_ior": ("coat_ior", 1.6, 1.0, 3.0, "refraction of the coat: oil 1.47, lacquer 1.5, epoxy 1.55"),
    "coat_darkening": ("coat_darkening", 1.0, 0.0, 1.0, "how much the coat darkens and deepens what is under it, as water does; 1 = as in nature"),
    "fuzz": ("fuzz_weight", 0.0, 0.0, 1.0, "fine fibres on top: cloth, felt, dust"),
    "fuzz_colour": ("fuzz_color", (1.0, 1.0, 1.0), COLOUR, None, "colour of the fibres"),
    "fuzz_rough": ("fuzz_roughness", 0.5, 0.0, 1.0, "0.2 a thin bright rim, 0.8 a broad sheen"),
    "film": ("thin_film_weight", 0.0, 0.0, 1.0, "a film as thin as light waves, with changing colours: coated lenses, heat-blued steel, oil on water"),
    "film_thick": ("thin_film_thickness", 0.5, 0.0, 1.5, "its thickness in micrometres: lens coating 0.1, blued steel 0.06, soap 0.2 to 1"),
    "film_ior": ("thin_film_ior", 1.4, 1.0, 3.0, "its refraction: lens coating 1.38, oxide 2 to 2.6"),
}
PLACES = ("coat_weight", "specular_roughness_anisotropy", "specular_weight")          # what a skin can say for every place
FILM = 32                                                # steps of the table of a thin film


@dataclass(frozen=True)
class Surface:
    """The inputs of OpenPBR that a stuff has beside base_color, base_metalness, specular_roughness and coat_weight, which are in its Look."""

    base_diffuse_roughness: float = 0.0
    specular_weight: float = 1.0
    specular_color: tuple = (1.0, 1.0, 1.0)
    specular_ior: float = 1.5
    specular_roughness_anisotropy: float = 0.0
    geometry_tangent: float = 0.0                        # degrees; the specification has a direction in space
    coat_roughness: float = 0.0
    coat_color: tuple = (1.0, 1.0, 1.0)
    coat_ior: float = 1.6
    coat_darkening: float = 1.0
    fuzz_weight: float = 0.0
    fuzz_color: tuple = (1.0, 1.0, 1.0)
    fuzz_roughness: float = 0.5
    thin_film_weight: float = 0.0
    thin_film_thickness: float = 0.5
    thin_film_ior: float = 1.4

    def changed(self) -> dict:
        """What differs from the defaults of the specification."""
        return {k: v for k, v in asdict(self).items() if v != getattr(Surface, k)}


def surface(name: str, error=ValueError, **said) -> Surface | None:
    """A Surface from the arguments of m.stuff(...) that were given (those of INPUTS; None = not given), or None without any."""
    said = {k: v for k, v in said.items() if v is not None}
    for k, v in said.items():
        _, _, lo, hi, _ = INPUTS[k]
        if lo is not COLOUR and not lo <= v <= hi:
            raise error(f"stuff {name}: {k}={v}, from {lo:g} to {hi:g}")
    return Surface(**{INPUTS[k][0]: v if INPUTS[k][2] is COLOUR else float(v) for k, v in said.items()}) if said else None


def places(names) -> list[str]:
    """Which of PLACES a recipe says; names: of its values."""
    return [k for k in PLACES if k in names]


def says_places(text: str) -> bool:
    """Has the recipe a value with the name of one of PLACES?"""
    if number := re.search(rf"(?m)^({'|'.join(PLACES)})[ \t]*=[ \t]*[\d.]+[ \t]*(?:#.*)?$", text):
        arg = {"coat_weight": "coat", **{v[0]: k for k, v in INPUTS.items()}}[number[1]]
        raise ValueError(f"the recipe's {number[1]} is the same everywhere: say it with m.stuff(..., {arg}=...) and leave the line out")
    return bool(re.search(rf"(?m)^({'|'.join(PLACES)})[ \t]*=", text))


def table(looks) -> tuple[np.ndarray, np.ndarray]:
    """What the sheet's shader reads for each Look (view_surface.wgsl): (n, 20) numbers, (n, FILM, 4) reflectance of its film."""
    out, films = np.zeros((len(looks), 20), np.float32), np.zeros((len(looks), FILM, 4), np.float32)
    for i, k in enumerate(looks):
        s = k.surface
        s = s or Surface(coat_roughness=0.03, coat_ior=1.5, coat_darkening=0.0)                      # what a coat was before there was more to say
        out[i] = [*s.specular_color, float(k.surface is not None), *s.coat_color, k.coat, *s.fuzz_color, s.fuzz_weight, s.base_diffuse_roughness, s.specular_weight, s.specular_ior, s.specular_roughness_anisotropy,
                  s.coat_roughness, s.coat_ior, s.coat_darkening, s.fuzz_roughness]
        f = film_of(k) if k.surface is not None else None
        if f is not None:
            films[i, :, :3], films[i, :, 3] = f, s.thin_film_weight
    return out, films


def aniso_split(a):
    """(along, across): what OpenPBR multiplies roughness^2 with in the two directions."""
    a = np.asarray(a, float)
    t = np.sqrt(2 / (1 + (1 - a) ** 2))
    return t, (1 - a) * t


# ------------------------------------------------------------------ the thin film


def _responses() -> tuple[np.ndarray, np.ndarray]:
    """(wavelengths in micrometres, (n, 3) what each adds to linear red, green, blue; white light adds up to 1): the CIE 1931 curves as fitted by Wyman, Sloan and Shirley, 2013."""
    w = np.arange(380, 781, 4.0)
    g = lambda m, a, b: np.exp(-0.5 * ((w - m) * np.where(w < m, a, b)) ** 2)  # noqa: E731
    X = 0.362 * g(442.0, 0.0624, 0.0374) + 1.056 * g(599.8, 0.0264, 0.0323) - 0.065 * g(501.1, 0.0490, 0.0382)
    Y = 0.821 * g(568.8, 0.0213, 0.0247) + 0.286 * g(530.9, 0.0613, 0.0322)
    Z = 1.217 * g(437.0, 0.0845, 0.0278) + 0.681 * g(459.0, 0.0385, 0.0725)
    rgb = np.stack([X, Y, Z], 1) @ np.array([[3.2406, -1.5372, -0.4986], [-0.9689, 1.8758, 0.0415], [0.0557, -0.2040, 1.0570]]).T
    return w / 1000, rgb / rgb.sum(0)


def film_table(f0, thickness: float, ior: float, above: float = 1.0, mu=None) -> np.ndarray:
    """(FILM, 3): how much a base with a thin film on it reflects, as linear RGB, for the cosine of the angle from 0 to 1. f0: (3,) what the bare base reflects straight on, in air or
    under the coat; above: refraction of what lies over the film (a coat). The sum of all reflections inside the film (Airy), over the whole visible spectrum."""
    lam, rgb = _responses()
    c0 = np.maximum(np.linspace(0, 1, FILM) if mu is None else np.asarray(mu, float), 1e-4)
    r = np.sqrt(np.clip(np.asarray(f0, float), 0, 0.998))
    base = above * (1 + r) / (1 - r)                     # refraction with the same reflection straight on: also for metals, one for each colour
    c1 = np.sqrt(np.maximum(1 - (1 - c0**2) * (above / ior) ** 2, 0) + 0j)
    if ior < above:
        c1 = np.sqrt(1 - (1 - c0**2) * (above / ior) ** 2 + 0j)
    out = np.zeros((len(c0), 3))
    phase = np.exp(4j * math.pi * ior * thickness * c1[:, None] / lam)
    for k in range(3):
        c2 = np.sqrt(1 - (1 - c0**2) * (above / base[k]) ** 2 + 0j)
        total = 0.0
        for s in (True, False):
            a, b, c = (above * c0, ior * c1, base[k] * c2) if s else (c0 / above, c1 / ior, c2 / base[k])
            r1, r2 = ((a - b) / (a + b))[:, None], ((b - c) / (b + c))[:, None]
            total = total + np.abs((r1 + r2 * phase) / (1 + r1 * r2 * phase)) ** 2 / 2
        out[:, k] = total @ rgb[:, k]
    return np.clip(out, 0, 1)


def film_of(look) -> np.ndarray | None:
    """The table of a Look with a Surface; for metal from its own colour, else from its refraction. None without a film."""
    s = look.surface
    if s is None or not s.thin_film_weight:
        return None
    above = 1 + (s.coat_ior - 1) * look.coat
    colour, metal = (look.plain[0], look.plain[2]) if look.plain else ((0.8, 0.8, 0.8), 0.0)
    f0 = colour if metal > 0.5 else [min(s.specular_weight * ((s.specular_ior - above) / (s.specular_ior + above)) ** 2, 1.0)] * 3
    return film_table(f0, s.thin_film_thickness, s.thin_film_ior, above)


# ------------------------------------------------------------------ for other programs


def _brushed(s: Surface, places: dict):
    """The anisotropy of every place, and whether there is any."""
    a = s.specular_roughness_anisotropy * np.asarray(places.get("specular_roughness_anisotropy", 1.0), float)
    return a, bool(np.any(a > 0))


def to_remix(look, rough: np.ndarray, places: dict) -> tuple[np.ndarray, dict, dict, list[str]]:
    """(roughness for Remix, inputs of AperturePBR_Opacity, further maps, what cannot be said there) of a Look with a Surface. rough: (h, w); places: maps of PLACES and "coat", the older name of coat_weight.
    Names, ranges and meanings: Remix Plus, documentation/EnergyConservingBsdf.md and ClearCoatMaterial.md, and AperturePBR_Opacity.mdl. What is as Remix has it anyway is left out, except for the coat:
    its defaults there are not those of OpenPBR."""
    s, out, maps, lost = look.surface, {}, {}, []
    for k in ("base_diffuse_roughness", "specular_ior", "specular_color"):
        if getattr(s, k) != getattr(Surface, k):
            out[k] = getattr(s, k)
    metal = look.plain[2] if look.plain else 0.0
    if s.specular_weight != 1:
        out["specular_weight"] = s.specular_weight
        if metal > 0.5:
            lost.append(f"specular {s.specular_weight:g}: Remix does not make a metal darker with it")
    if "specular_weight" in places:                      # it multiplies what is reflected straight on, as specular_weight does
        maps["specular_occlusion"], out["specular_occlusion_texture"] = places["specular_weight"], "specular_occlusion"
    a, brushed = _brushed(s, places)
    if brushed and "geometry_tangent" in places:         # every place has a direction of its own: what of the lobe's width lies along u, and what along v
        t, b = aniso_split(a)
        turn = np.asarray(places["geometry_tangent"], float) + math.radians(s.geometry_tangent)
        c, d = np.cos(turn) ** 2, np.sin(turn) ** 2
        u, v = np.sqrt((t * t * c + b * b * d)), np.sqrt((t * t * d + b * b * c))
        rough = np.clip(rough * np.sqrt((u + v) / 2), 0, 1)
        maps["anisotropy"], out["anisotropy_texture"] = (u - v) / (u + v) / 2 + 0.5, "anisotropy"
        slanted = float(np.mean((np.abs(np.sin(2 * turn)) > 0.7)[a > 0.2])) if np.any(a > 0.2) else 0.0
        if slanted > 0.1:
            lost.append(f"the tool's marks lie slantwise in {slanted:.0%} of the picture: Remix stretches along u or v only, there the highlight is round")
    elif brushed:                                        # Remix stretches alpha to (1 + a, 1 - a), OpenPBR to sqrt(2 / (1 + (1 - a)^2)) x (1, 1 - a)
        t, _ = aniso_split(a)
        rough = np.clip(rough * np.sqrt(t * (2 - a) / 2), 0, 1)
        turn = s.geometry_tangent % 180
        along = turn < 45 or turn > 135
        if min(turn, abs(turn - 90), 180 - turn) > 1:
            lost.append(f"anisotropy_turn {s.geometry_tangent:g}: Remix stretches along u or v of the picture only, here along {'u' if along else 'v'}")
        a = a / (2 - a) * (1 if along else -1)
        if np.ndim(a):
            maps["anisotropy"], out["anisotropy_texture"] = a / 2 + 0.5, "anisotropy"
        else:
            out["anisotropy_constant"] = float(a)
    if look.coat:
        out |= {"clear_coat_weight": look.coat, "clear_coat_roughness": s.coat_roughness, "clear_coat_color": s.coat_color, "clear_coat_ior": s.coat_ior, "clear_coat_darkening": s.coat_darkening}
        if "coat" in places or "coat_weight" in places:
            maps["coat_weight"] = np.asarray(places.get("coat", 1.0)) * places.get("coat_weight", 1.0)
            out |= {"clear_coat_weight_texture": "coat_weight", "clear_coat_weight_texture_channel": 0}
    if s.fuzz_weight:
        out |= {"fuzz_weight": s.fuzz_weight, "fuzz_color": s.fuzz_color, "fuzz_roughness": s.fuzz_roughness}
    if s.thin_film_weight >= 0.5:                        # there or not
        out |= {"enable_thin_film": True, "thin_film_thickness_constant": max(s.thin_film_thickness * 1000, 0.001), "thin_film_ior": s.thin_film_ior}
    if 0 < s.thin_film_weight < 1:
        lost.append(f"film {s.thin_film_weight:g}: Remix has a film or none, here {'one' if s.thin_film_weight >= 0.5 else 'none'}")
    return rough, out, maps, lost


def to_gltf(look, rough: np.ndarray, places: dict) -> tuple[np.ndarray, dict, dict]:
    """(roughness for glTF, extensions, further pictures as (h, w, 3) from 0 to 1) of a Look with a Surface. In an extension a texture is the name of such a picture."""
    s, out, pics = look.surface, {}, {}
    grey = lambda x: np.repeat(np.asarray(x, float)[..., None], 3, -1)  # noqa: E731
    if s.specular_weight != 1 or s.specular_color != (1.0, 1.0, 1.0) or "specular_weight" in places:
        e = out["KHR_materials_specular"] = {"specularFactor": s.specular_weight, "specularColorFactor": [float(x) for x in s.specular_color]}
        if "specular_weight" in places:                  # this one is read from alpha
            w = np.asarray(places["specular_weight"], float)
            pics["specular"], e["specularTexture"] = np.stack([w, w, w, w], -1), "specular"
    if s.specular_ior != 1.5:
        out["KHR_materials_ior"] = {"ior": s.specular_ior}
    a, brushed = _brushed(s, places)
    if brushed:                                          # glTF keeps alpha across the highlight and stretches it along: mix(alpha, 1, strength^2)
        t, b = aniso_split(a)
        al, ab = np.clip(rough**2 * t, 0, 1), np.clip(rough**2 * b, 1e-6, 1)
        strength = np.sqrt(np.clip((al - ab) / np.maximum(1 - ab, 1e-6), 0, 1))
        e = out["KHR_materials_anisotropy"] = {"anisotropyStrength": float(strength.mean()), "anisotropyRotation": math.radians(s.geometry_tangent % 360)}
        if "geometry_tangent" in places:                 # red, green: the direction, from -1 to 1
            t = np.asarray(places["geometry_tangent"], float)
            pics["anisotropy"] = np.stack([np.cos(t) / 2 + 0.5, np.sin(t) / 2 + 0.5, strength * np.ones_like(t)], -1)
            e |= {"anisotropyStrength": 1.0, "anisotropyTexture": "anisotropy"}
        elif np.ptp(strength) > 0.01:
            pics["anisotropy"] = np.stack([np.ones_like(strength), np.full_like(strength, 0.5), strength], -1)           # red, green: the direction (1, 0)
            e |= {"anisotropyStrength": 1.0, "anisotropyTexture": "anisotropy"}
        rough = np.sqrt(ab) * np.ones_like(rough)
    if look.coat:
        e = out["KHR_materials_clearcoat"] = {"clearcoatFactor": look.coat, "clearcoatRoughnessFactor": s.coat_roughness}
        if "coat" in places or "coat_weight" in places:
            pics["coat"], e["clearcoatTexture"] = grey(np.asarray(places.get("coat", 1.0)) * places.get("coat_weight", 1.0)), "coat"
    if s.fuzz_weight:
        out["KHR_materials_sheen"] = {"sheenColorFactor": [float(s.fuzz_weight * x) for x in s.fuzz_color], "sheenRoughnessFactor": s.fuzz_roughness}
    if s.thin_film_weight:
        nm = s.thin_film_thickness * 1000
        out["KHR_materials_iridescence"] = {"iridescenceFactor": s.thin_film_weight, "iridescenceIor": s.thin_film_ior, "iridescenceThicknessMaximum": nm}
    return rough, out, pics


__all__ = ["FILM", "INPUTS", "PLACES", "Surface", "aniso_split", "film_of", "film_table", "places", "says_places", "surface", "table", "to_gltf", "to_remix"]
