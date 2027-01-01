"""What parts are made of. Some are ready to use by name; a model adds its own:

    m.stuff("paint", colour="#7c1f1a", rough=0.35, coat=1)               # a plain colour with a clear coat
    m.stuff("hull", picture="weathered_paint.pat", size=0.5)             # a texture recipe of yours; one picture covers half a metre
    m.stuff("door", colour="#c9d6cf", coat=1, worn=0.5, dirt=0.4)        # aged where this very shape is knocked, touched and never wiped
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

import numpy as np

from patina.model.looks import Look
from patina.model.surface import Surface, says_places, surface
from patina.shape.net import ShapeError
from patina.shape.skin import FOLDER, NAMED, RECIPES, Wear, filled, ready, settings


def linear(colour) -> tuple[float, float, float]:
    """"#rrggbb" (as on a screen) or three linear numbers from 0 to 1 -> linear."""
    if isinstance(colour, str):
        h = colour.lstrip("#")
        if len(h) != 6 or any(c not in "0123456789abcdefABCDEF" for c in h):
            raise ShapeError(f'colour {colour!r}: write it as "#rrggbb"')
        c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)
    c = tuple(float(x) for x in colour)
    if len(c) != 3 or min(c) < 0 or max(c) > 1:
        raise ShapeError(f"colour {colour!r}: three numbers from 0 to 1, or \"#rrggbb\"")
    return c


def stuff(name: str, colour=None, rough: float = 0.5, metal: float = 0.0, coat: float = 0.0, clear: float = 0.0, glow: float = 0.0, picture=None, size=1.0, two_sided: bool = False,
          worn: float | None = None, dirt: float | None = None, dust: float | None = None, rust: float | None = None, under: str | None = None, skin=None, pixel: float | None = None, seed: int = 0, wood: bool = False, tune: dict | None = None,
          diffuse_rough: float | None = None, specular: float | None = None, specular_colour=None, ior: float | None = None,
          anisotropy: float | None = None, anisotropy_turn: float | None = None, coat_rough: float | None = None, coat_colour=None, coat_ior: float | None = None, coat_darkening: float | None = None,
          fuzz: float | None = None, fuzz_colour=None, fuzz_rough: float | None = None, film: float | None = None, film_thick: float | None = None, film_ior: float | None = None,
          doc: str = "", base: Path | None = None) -> Look:
    """A material. colour: "#rrggbb" or linear (r, g, b); rough: 0 a mirror, 1 chalk; metal: 1 for bare metal; coat: 1 = a clear glossy layer on top (car paint, varnish);
    clear: glass, the share of the light that goes straight through; glow: it shines by itself, 1 = like a sunlit wall. picture: a .pat recipe instead of a plain
    colour; size: metres that one picture covers, one number or (across, down). two_sided: a single sheet that is seen from both sides.
    worn, dirt, dust, rust: how it has aged, each from 0 (new) to 1 (a wreck); it gets a picture of its own that follows this very shape: chips and scratches on edges
    and what sticks out, dirt in hollows and round bolts, dust on what lies open to the sky. under: what shows where the surface has come off, "#rrggbb" or another
    stuff; paint (a coat, or a colour with a rust= of its own) has steel under it, anything else shows more of itself; under="wood" is paint on boards, it cracks along the grain and comes off in strips. skin: a recipe of your own that knows the shape
    (`patina shape painted --new my.pat` writes one to start from), or the name of a ready one: "leather" (grain and folds), "rubber" (it blooms and cracks), "plaster" (a painted wall, bricks below), "asphalt" (a road), "armour" (matt paint on thick rolled plate; under= is its primer), "casting" (steel out of a sand mould, under a thin coat), "machined" (turned, milled or ground steel, with metal=1) (in a recipe of your own its lines worn, dirt, base .. get what is said here). pixel: metres that one pixel of that picture
    covers; seed: the same wear in other places. wood: solid wood of this colour, sawn from a log: the grain runs along the longest direction of each loose piece, rings show on the ends.
    tune: other values for the numbers of its recipe, {"flake": 2, "chip": 0.01}; `patina shape painted` (or bare, solid, wood, painted_wood, leather, rubber, plaster, asphalt, armour, casting, machined) lists them.
    All others are the inputs of the OpenPBR surface, for what paint, roughness and metal do not tell: how it reflects (specular, specular_colour, ior), how rough the body under the shine
    is (diffuse_rough), brushed metal (anisotropy, anisotropy_turn), what its coat is like (coat_rough, coat_colour, coat_ior, coat_darkening), fibres (fuzz ..), a thin film (film ..).
    "What a surface is like" in docs/shapes.md has a line for each. A stuff that is given one of them follows OpenPBR in all: the others have the values of its specification."""
    for k, v in {"rough": rough, "metal": metal, "coat": coat, "clear": clear, "worn": worn or 0, "dirt": dirt or 0, "dust": dust or 0, "rust": rust or 0}.items():
        if not 0 <= v <= 1:
            raise ShapeError(f"stuff {name}: {k}={v}, from 0 to 1")
    s = (float(size),) * 2 if np.isscalar(size) else tuple(float(x) for x in size)
    if min(s) <= 0:
        raise ShapeError(f"stuff {name}: size={size}; metres that one picture covers")
    path = None
    if picture is not None:
        path = Path(picture)
        path = path if path.is_absolute() else (base or Path.cwd()) / path
        if not path.is_file():
            raise ShapeError(f"stuff {name}: there is no file {path}")
        if colour is not None:
            raise ShapeError(f"stuff {name}: give it a picture or a colour, not both; tint the part instead: part.tint((r, g, b))")
        path = path.resolve()
    elif colour is None and (skin is None or skin in NAMED):
        raise ShapeError(f"stuff {name}: give it a colour or a picture")
    said = [k for k, v in (("base", colour if picture is None else picture), ("under", under), ("worn", worn), ("dirt", dirt), ("dust", dust), ("rust", rust)) if v is not None]
    grown = "wood" if wood else skin if skin in NAMED else None
    own = RECIPES[grown] if grown else None
    if grown:
        skin = None
        if metal and not own.steel or picture is not None:
            raise ShapeError(f"stuff {name}: {'wood=True' if wood else 'skin=' + repr(grown)} goes with a colour, not with metal= or a picture")
        if under is not None and not own.steel and grown != "wood":
            raise ShapeError(f"stuff {name}: skin={grown!r} knows itself what lies below, leave under= out; or leave skin= out for paint on {under}")
        coat = coat or own.surface.get("coat", 0.0)
        diffuse_rough, anisotropy, coat_rough, coat_ior, coat_darkening = (own.surface.get(k) if v is None else v for k, v in (("diffuse_rough", diffuse_rough), ("anisotropy", anisotropy), ("coat_rough", coat_rough), ("coat_ior", coat_ior), ("coat_darkening", coat_darkening)))
    if skin is not None:
        skin = Path(skin) if Path(skin).is_absolute() else (base or Path.cwd()) / skin
        if not skin.is_file():
            raise ShapeError(f"stuff {name}: there is no file {skin}")
    more = surface(name, ShapeError, diffuse_rough=diffuse_rough, specular=specular, specular_colour=None if specular_colour is None else linear(specular_colour), ior=ior, anisotropy=anisotropy,
                   anisotropy_turn=anisotropy_turn, coat_rough=coat_rough, coat_colour=None if coat_colour is None else linear(coat_colour), coat_ior=coat_ior, coat_darkening=coat_darkening,
                   fuzz=fuzz, fuzz_colour=None if fuzz_colour is None else linear(fuzz_colour), fuzz_rough=fuzz_rough, film=film, film_thick=film_thick, film_ior=film_ior)
    try:
        said_there = [says_places(f.read_text(encoding="utf-8")) for f in (path, skin, FOLDER / f"{grown}.pat" if grown else None) if f is not None]
    except ValueError as e:
        raise ShapeError(f"stuff {name}: {e}") from None
    if not coat and any(re.search(r"(?m)^coat_weight[ \t]*=", f.read_text(encoding="utf-8")) for f in (path, skin) if f is not None):
        raise ShapeError(f"stuff {name}: its recipe says where the coat is (coat_weight), but the stuff has none, so it would never show: give it coat=1")
    if more is None and any(said_there):
        more = Surface()
    aged = None if all(x is None for x in (worn, dirt, dust, rust, skin)) else Wear(worn or 0.0, dirt or 0.0, dust or 0.0, rust or 0.0, under, seed, skin, pixel, True, tuple(said))
    if grown:
        aged = replace(aged, kind=grown) if aged else Wear(under=under, given=False, kind=grown, pixel=pixel, seed=seed)
    elif aged is None and (under is not None or tune):
        aged = Wear(under=under, given=False)
    if tune:
        aged = replace(aged, tune=tuple((k, float(v)) for k, v in tune.items()))
    return Look(name, doc, s, "tiles", None, two_sided, path, None if path else (linear("#808080" if colour is None else colour), float(rough), float(metal)), None, float(coat), float(clear), float(glow), aged, None, more)


def skin_text(k: Look, look, chip: float, big: float) -> tuple[str, Path]:
    """The recipe of an aged stuff, and the file whose folder its names start from. look: finds other stuffs by name."""
    w = k.wear

    def one(x: Look) -> str:
        if x.plain is None:
            return f'triplanar("{x.file.as_posix()}", thing.position, thing.normal_ws, scale={x.size[0]:g})'
        (r, g, b), rough, metal = x.plain
        return f"surface(albedo=color({r:.5g}, {g:.5g}, {b:.5g}), roughness={rough:g}, metallic={metal:g}, height=0)"

    metal = k.plain is not None and k.plain[2] > 0.5
    rusts = k.plain is not None and "rust" in w.said and w.rust > 0       # it was told to rust itself, not with the whole model: a colour that rusts is paint on steel
    under = w.under or ("steel" if (k.coat or rusts) and not metal and not w.kind else None)      # varnished wood and leather that shines stay what they are
    kind = w.kind if w.kind and (not under or RECIPES[w.kind].steel) else "painted" if under else "bare" if metal else "solid"
    lines = {"base": one(k), "worn": f"{w.worn:g}", "dirt": f"{w.dirt:g}", "dust": f"{w.dust:g}", "rust": f"{w.rust:g}", "chip": f"{chip:.5f}", "big": f"{big:.3f}", "s": w.seed * 100}
    if w.skin is not None or re.search(r"(?m)^light[ \t]*=", ready(kind)):
        lines["light"] = "0.3" if k.plain is None else f"{float(np.dot(k.plain[0], (0.2126, 0.7152, 0.0722))):.3f}"
    if under is not None:
        below = stuff("under", under, 0.5) if under.startswith("#") else look(under)
        if below.wear is not None and below.wear.kind == "wood" and w.skin is None:
            kind, lines["paint"], lines["base"] = "painted_wood", lines["base"], one(below)
        else:
            lines["under"] = one(below)
    file = w.skin or FOLDER / f"{kind}.pat"
    if w.skin is not None:
        lines = {n: v for n, v in lines.items() if n in w.said or n in ("chip", "big", "s", "light")}
    text = file.read_text(encoding="utf-8") if w.skin else ready(kind)
    can = settings(text)
    if wrong := [n for n, _ in w.tune if n not in can]:
        raise ShapeError(f"stuff {k.name}: tune={{{wrong[0]!r}: ..}}, but {'its recipe' if w.skin else 'the recipe `' + kind + '`'} has: " + ", ".join(f"{n} ({v:g})" for n, (v, _) in can.items()))
    return filled(text, w.skin is None, **{**lines, **{n: f"{v:g}" for n, v in w.tune}}), file


SNOW = next((f for f in (Path(__file__).with_name("fresh_snow.pat"), Path(__file__).parents[2] / "presets/fresh_snow.pat") if f.is_file()), Path("fresh_snow.pat"))          # the first in an installed Patina (pyproject.toml puts it there)
READY: dict[str, Look] = {s.name: s for s in (
    stuff("grey", "#8c8c8a", 0.55, doc="plain grey, for what has no material yet"),
    stuff("paint", "#8f2219", 0.38, coat=1, doc="red paint under a clear coat"),
    stuff("paint_white", "#d9d8d2", 0.4, coat=1, doc="white paint under a clear coat"),
    stuff("paint_dark", "#23272b", 0.4, coat=0.8, doc="nearly black paint under a clear coat"),
    stuff("enamel", "#5f6b4e", 0.55, under="steel", doc="dull green machine paint"),
    stuff("steel", "#a5a6a8", 0.34, 1, doc="bare brushed steel"),
    stuff("cast", "#7d7e80", 0.6, 1, doc="rough cast iron or aluminium"),
    stuff("dark_steel", "#58595d", 0.4, 1, doc="blackened steel, screws"),
    stuff("chrome", "#d6d7d8", 0.06, 1, doc="polished chrome"),
    stuff("aluminium", "#c9cacb", 0.3, 1, doc="light metal, wheels, frames"),
    stuff("brass", "#c9a04e", 0.28, 1, doc="brass"),
    stuff("copper", "#b8704f", 0.3, 1, doc="copper"),
    stuff("gold", "#e2b23f", 0.2, 1, doc="gold"),
    stuff("plastic", "#1f2022", 0.5, doc="black plastic"),
    stuff("plastic_grey", "#6d6f72", 0.5, doc="grey plastic"),
    stuff("rubber", "#161616", 0.85, skin="rubber", doc="black rubber: tyres, seals, hoses"),
    stuff("leather", "#3b2a20", 0.6, skin="leather", doc="brown leather with its grain, wrinkled across each piece"),
    stuff("cloth", "#3d4046", 0.95, doc="dark cloth"),
    stuff("wood", "#7a5433", 0.6, wood=True, doc="solid wood with its grain, each piece from another board"),
    stuff("snow", picture=SNOW, size=0.5, doc="fresh snow, crystal by crystal; m.snow() lays it on a model"),
    stuff("glass", "#0c1112", 0.02, clear=0.85, doc="clear glass"),
    stuff("glass_dark", "#050607", 0.02, clear=0.45, doc="dark window glass"),
    stuff("lens_red", "#a80d08", 0.05, clear=0.35, doc="red lamp glass"),
    stuff("lens_amber", "#d2660a", 0.05, clear=0.35, doc="orange lamp glass"),
    stuff("lens_clear", "#cfd6da", 0.03, clear=0.8, doc="clear lamp glass"),
    stuff("mirror", "#e6e7e8", 0.02, 1, doc="a mirror; the bowl of a lamp"),
    stuff("lit", "#fff0d0", 0.5, glow=3, doc="a lamp that is on"),
    stuff("dark", "#060606", 0.95, doc="the inside of dark rooms behind openings"),
    # with the whole surface: how it reflects, not only its colour. Reflectance is that of the substance (refraction, or the colour of the metal); roughness and colour are chosen by eye
    stuff("anodised", (0.026, 0.027, 0.029), 0.44, ior=1.7, diffuse_rough=0.3, under="aluminium", doc="hard-anodised aluminium, black: dull, its oxide reflects more than plastic does"),
    stuff("phosphated", (0.037, 0.038, 0.036), 0.66, ior=1.6, specular=0.75, diffuse_rough=0.8, under="steel", doc="phosphated steel: dark grey, full of tiny crystals, hardly shines"),
    stuff("blued", (0.105, 0.115, 0.145), 0.24, 1, specular_colour=(0.93, 0.95, 1.0), under="steel", doc="blued steel: a thin dark oxide on polished steel"),
    stuff("polymer", (0.020, 0.0205, 0.021), 0.56, ior=1.53, diffuse_rough=0.5, doc="glass-filled polymer, black: grips, stocks, tool housings"),
    stuff("rubber_matte", (0.016, 0.016, 0.0155), 0.78, ior=1.52, diffuse_rough=1.0, fuzz=0.12, fuzz_colour=(0.5, 0.5, 0.48), fuzz_rough=0.6, doc="matte rubber with a breath of dust"),
    stuff("lens_coated", (0.002, 0.002, 0.003), 0.02, ior=1.7, film=1, film_thick=0.12, film_ior=1.38, doc="coated lens over a dark tube: a deep blue to purple reflection; not see-through"),
    stuff("painted_steel", (0.085, 0.098, 0.082), 0.42, coat=1, coat_rough=0.22, coat_ior=1.5, coat_darkening=0, under="steel", doc="steel under half-gloss lacquer; the colour is that of the finished paint"),
    stuff("cast_iron", (0.24, 0.232, 0.224), 0.62, 1, specular_colour=(0.95, 0.95, 0.97), doc="cast iron: dull dark grey, its pores swallow light"),
    stuff("brass_polished", (0.89, 0.72, 0.36), 0.16, 1, specular_colour=(1.0, 0.94, 0.80), doc="polished brass, cartridge cases"),
    stuff("chrome_plated", (0.55, 0.555, 0.565), 0.05, 1, doc="hard chrome plating, darker and truer than chrome", specular_colour=(0.97, 0.98, 1.0)),
    stuff("webbing", (0.135, 0.112, 0.062), 0.9, specular=0.5, diffuse_rough=1.0, fuzz=0.55, fuzz_colour=(0.55, 0.50, 0.38), fuzz_rough=0.5, doc="cotton webbing: slings, belts, straps"),
)}


__all__ = ["READY", "linear", "replace", "skin_text", "stuff"]
