"""Remix material USD text (docs/internals.md, section 9).

- ``material.usda``: ``/Looks/mat_<name>``, an ``AperturePBR_Opacity`` material that an asset
  references into its own ``Looks`` scope (a new asset's material lives inside the asset).
- ``mod.usda``: the game-material replacement slot ``/RootNode/Looks/mat_<KEY>`` with the same
  shader inputs written inline, as in the FO4-Remix modding docs; drop the folder into
  ``rtx-remix/mods/<mod>/``.

Both are written as text (no pxr dependency); a golden test pins the exact bytes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

ENCODING = {"octa": 0, "gl": 1, "dx": 2}        # AperturePBR_Normal::normalmap_encoding
MDL_DISPLACE_MAX = 0.2                          # the MDL's annotated hard range for displace_in
STAGE_METADATA = ('    upAxis = "Z"\n'
                  "    metersPerUnit = 0.0142857142857\n")   # internals 9 stage_metadata


@dataclass
class RemixMaterial:
    """What the USD needs: texture paths relative to the .usda file, and scalar inputs."""

    name: str                                   # recipe name (prim suffix in material.usda)
    textures: dict[str, str]                    # channel -> "./textures/<file>.dds"
    encoding: int = 0
    displace_in: float | None = None            # None: no height inputs written
    emissive_intensity: float | None = None     # None: emission off
    comment: str = ""
    through: tuple[float, float, float] | None = None       # leaves: share of the light that comes through, per colour
    glass: tuple | None = None                  # ((r, g, b) of the light that comes through, refraction, metres of glass, single sheet): AperturePBR_Translucent instead
    surface: dict | None = None                 # further inputs of AperturePBR_Opacity by name: a number, a colour, or the channel of a texture; not None = bsdf_model 1


def prim_name(name: str) -> str:
    """A USD identifier from a recipe name: letters, digits and underscores, not starting with a digit."""
    s = re.sub(r"[^A-Za-z0-9_]", "_", name) or "material"
    return s if not s[0].isdigit() else "_" + s


def material_prim(name: str) -> str:
    """The prim name of a new asset's own material: ``mat_<name>``, or ``mat_patina_<name>`` when ``<name>``
    starts with a hex digit. The runtime reads the text after ``mat_`` with ``strtoull(..., 16)`` and, when that
    gives a non-zero number, uses it as the material's key instead of its path hash (``getNamedHash`` /
    ``getMaterialHash`` in ``rtx_mod_usd.cpp``): ``mat_ammo_crate`` would become key 0xA and share one cached
    material with every other ``mat_a...``. ``mat_<16 hex>`` is only for replacing a game material."""
    s = prim_name(name)
    return f"mat_patina_{s}" if s[0] in "0123456789abcdefABCDEF" else f"mat_{s}"


def names_read_as_ids(text: str) -> list[tuple[int, str, str]]:
    """Materials of a USD text that Remix takes for another one: (line, name, the ID it reads). The hex digits right after ``mat_`` are the ID, so ``mat_dyno_floor`` and
    ``mat_dyno_siding`` are both D and look the same in the game. Only 16 digits are meant that way: a material of the game that is replaced."""
    out = []
    for m in re.finditer(r'^[ \t]*(?:def|over|class)[ \t]+(?:Material[ \t]+)?"mat_((?:0[xX])?([0-9A-Fa-f]*)[^"]*)"', text, re.M):
        digits = m[2].lstrip("0")
        if digits and not re.fullmatch(r"[0-9A-Fa-f]{16}", m[1]):
            out.append((text.count("\n", 0, m.start(1)) + 1, f"mat_{m[1]}", digits.upper()))
    return out


def fnv1a64_key(text: str) -> str:
    """The FO4-Remix asset-key hash (FNV-1a 64 of the normalised name), 16 upper-case hex digits."""
    h = 0xCBF29CE484222325
    for b in re.sub("/+", "/", text.replace("\\", "/")).lower().encode():
        h = ((h ^ b) * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return "%016X" % (h or 1)


def _f(v: float) -> str:
    """Floats as USD text: 6 significant digits, always with a decimal point or exponent."""
    r = f"{float(v):.6g}"
    return r if any(c in r for c in ".einf") else r + ".0"


def _glass_body(m: RemixMaterial, indent: str) -> str:
    colour, ior, distance, thin = m.glass
    lines = ['def Shader "Shader"', "{", '    uniform token info:implementationSource = "sourceAsset"', "    uniform asset info:mdl:sourceAsset = @AperturePBR_Translucent.mdl@",
             '    uniform token info:mdl:sourceAsset:subIdentifier = "AperturePBR_Translucent"', f"    float inputs:ior_constant = {_f(ior)}",
             "    color3f inputs:transmittance_color = (" + ", ".join(_f(x) for x in colour) + ")"]
    lines += ["    bool inputs:thin_walled = 1", f"    float inputs:thin_wall_thickness = {_f(max(distance, 0.001))}"] if thin else [f"    float inputs:transmittance_measurement_distance = {_f(max(distance, 0.001))}"]
    if "normal" in m.textures:
        lines += [f"    asset inputs:normalmap_texture = @{m.textures['normal']}@ (", '        colorSpace = "auto"', "    )", f"    int inputs:encoding = {int(m.encoding)}"]
    return "".join(f"{indent}{ln}\n" for ln in [*lines, "    token outputs:out", "}"])


def shader_body(m: RemixMaterial, indent: str) -> str:
    """The ``def Shader "Shader"`` block, every line prefixed with ``indent``."""
    if m.glass is not None:
        return _glass_body(m, indent)
    lines = [
        'def Shader "Shader"',
        "{",
        '    uniform token info:implementationSource = "sourceAsset"',
        "    uniform asset info:mdl:sourceAsset = @AperturePBR_Opacity.mdl@",
        '    uniform token info:mdl:sourceAsset:subIdentifier = "AperturePBR_Opacity"',
    ]

    def tex(inp: str, chan: str):
        lines.append(f"    asset inputs:{inp} = @{m.textures[chan]}@ (")
        lines.append('        colorSpace = "auto"')
        lines.append("    )")

    if "albedo" in m.textures:
        tex("diffuse_texture", "albedo")
    if "roughness" in m.textures:
        tex("reflectionroughness_texture", "roughness")
    if "metallic" in m.textures:
        tex("metallic_texture", "metallic")
    if "normal" in m.textures:
        tex("normalmap_texture", "normal")
        lines.append(f"    int inputs:encoding = {int(m.encoding)}")
    if m.displace_in is not None and "height" in m.textures:
        tex("height_texture", "height")
        lines.append(f"    float inputs:displace_in = {_f(m.displace_in)}")
        lines.append("    float inputs:displace_out = 0.0")
    if m.emissive_intensity is not None and "emissive" in m.textures:
        lines.append("    bool inputs:enable_emission = 1")
        tex("emissive_mask_texture", "emissive")
        lines.append(f"    float inputs:emissive_intensity = {_f(m.emissive_intensity)}")
    if m.through is not None:                   # a thin sheet (a leaf): this share of the light that it does not absorb goes through it
        lines.append("    int inputs:bsdf_model = 1")
        lines.append("    float inputs:subsurface_measurement_distance = 0.01")
        lines.append("    color3f inputs:subsurface_single_scattering_albedo = (" + ", ".join(_f(x) for x in m.through) + ")")
        if "albedo" in m.textures:
            tex("subsurface_single_scattering_texture", "albedo")
    if m.surface is not None:                   # Remix Plus: its energy-conserving BSDF, which follows OpenPBR; older ones do not know the inputs and leave them out
        if m.through is None:
            lines.append("    int inputs:bsdf_model = 1")
        for k, v in m.surface.items():
            if isinstance(v, str):
                tex(k, v)
            elif isinstance(v, bool):
                lines.append(f"    bool inputs:{k} = {int(v)}")
            elif isinstance(v, int):
                lines.append(f"    int inputs:{k} = {v}")
            elif isinstance(v, tuple):
                lines.append(f"    color3f inputs:{k} = (" + ", ".join(_f(x) for x in v) + ")")
            else:
                lines.append(f"    float inputs:{k} = {_f(v)}")
    lines += ["    token outputs:out", "}"]
    return "".join(f"{indent}{ln}\n" if ln else "\n" for ln in lines)


def _material_block(m: RemixMaterial, prim: str, path: str, indent: str) -> str:
    out = [f'{indent}def Material "{prim}"\n', f"{indent}{{\n"]
    for o in ("displacement", "surface", "volume"):
        out.append(f"{indent}    token outputs:mdl:{o}.connect = <{path}/Shader.outputs:out>\n")
    out.append("\n")
    out.append(shader_body(m, indent + "    "))
    out.append(f"{indent}}}\n")
    return "".join(out)


def material_usda(*ms: RemixMaterial) -> str:
    """One file with the materials of an asset."""
    doc = f'    doc = "{ms[0].comment}"\n' if ms[0].comment else ""
    return ('#usda 1.0\n(\n    defaultPrim = "Looks"\n' + doc + ")\n\n"
            'def Scope "Looks"\n{\n'
            + "\n".join(_material_block(m, material_prim(m.name), f"/Looks/{material_prim(m.name)}", "    ") for m in ms)
            + "}\n")


def mod_usda(m: RemixMaterial, key: str) -> str:
    prim = f"mat_{key.upper()}"
    doc = f'    doc = "{m.comment}"\n' if m.comment else ""
    return ('#usda 1.0\n(\n' + STAGE_METADATA + doc + ")\n\n"
            'over "RootNode"\n{\n'
            '    over "Looks"\n    {\n'
            "        # Replaces the game material with this key on every object that uses it.\n"
            + _material_block(m, prim, f"/RootNode/Looks/{prim}", "        ")
            + "    }\n}\n")
