"""The asset language's operations as a listing (``list_ops`` in the MCP server, ``patina ops``,
``docs/asset-ops.md``).

Signatures, defaults and ranges come from the compiler's own tables (``patina.lang.asset.SIGS``,
``SHAPE_METHODS``, ``MESH_METHODS``, the map names, ``patina.lang.atlas_interp``) and from the node
registry for the texture-side nodes (``fbm3d``, ``worley3d``). This module only adds what the compiler
does not hold: a one-line description per operation and the unit of each parameter. Tests check that
every operation the compiler knows has a description here and that nothing here is unknown to the
compiler, so the listing cannot drift from the language.

    python -m patina.lang.asset_ops > docs/asset-ops.md
"""

from __future__ import annotations

import json
import sys

from patina.lang import asset as A
from patina.lang.atlas_interp import MAP_TYPES, TRIPLANAR_SIGNATURE
from patina.lang.wear_calls import CALLS as WEAR
from patina.lang.wear_calls import signature
from patina.model.registry import builders

# --------------------------------------------------------------------------- descriptions

DESCRIPTIONS: dict[str, str] = {
    # parts (primitives)
    "box": "Box; `bevel` rounds every edge, `segments` per bevel.",
    "cylinder": "Cylinder along Z; `bevel` rounds both rims.",
    "sphere": "UV sphere, poles on Z.",
    "plane": "One quad facing +Z (open, so W411).",
    "lathe": "Revolves a profile of (radius, height) points around Z; points at radius 0 close it on the axis. "
             "A closed profile off the axis makes a ring: lathe(circle(0.02, center=(0.1, 0))) is a torus of "
             "radius 0.1 m and tube radius 0.02 m centred at the origin. The part's origin is on the axis at "
             "height 0 (no anchor). angle below 360 leaves the two cut ends open (no caps, W411): for closed "
             "segments (staves, sectors) intersect a full lathe with an extruded sector, see describe.",
    "extrude": "Extrudes a closed XY profile from z = 0 to z = depth. No anchor: the part's origin is the "
               "profile's (0, 0) at z = 0, so .rotate turns it about that point. A side profile drawn in (x, z) "
               "and stood up: extrude(p, depth=d).rotate(90, 0, 0) puts profile y on +Z and the depth on -Y "
               "(y from -d to 0).",
    "sweep": "Sweeps a closed profile along a 3D polyline, mitred at corners; `fillet` rounds the corners. "
             "Profile x lies along the world axis least aligned with the first path segment (ties: X, then Y, "
             "then Z), profile y = first direction x that axis; the frame then follows the path without "
             "twist. Join paths with +: spiral(...) + [(x, y, z), ...].",
    # combiners
    "bevel": "Bevels every edge of a shape sharper than `angle`.",
    "subdivide": "Catmull-Clark subdivision (`smooth=False`: plain split).",
    "boolean": "Difference, union or intersect of two closed shapes (Blender's Manifold solver by default). "
               "a and b keep their own .at/.rotate; the result has no anchor (its origin is the world origin), "
               "so a transform on the boolean moves the whole result about (0, 0, 0). Cut faces from b take "
               "b's material; a cutter without material= takes a's when a has one material slot (W416 "
               "otherwise).",
    # profiles
    "rect": "Closed rectangle profile.",
    "rounded_rect": "Closed rectangle with rounded corners, `segments` per quarter circle.",
    "circle": "Closed circle profile.",
    "polygon": "Closed profile through the points (any winding, concave is fine).",
    "polyline": "Open profile through the points; for lathe only.",
    # paths
    "spiral": "A path for sweep: a flat spiral from radius r0 to r1 over `turns` around center in `plane` "
              "(angle `start` 0 on the plane's first axis, 90 on its second); `rise` adds a helix climb "
              "along the third axis. Scroll: spiral(0.06, 0.015, 1.25, plane=\"xz\").",
    # the mesh and its settings
    "mesh": "The asset: its parts, UV atlas, bakes and bake settings. One per asset, at the top level.",
    "atlas": "UV atlas settings for mesh(uv=...): without texel_density the largest density that fits.",
    "capture": "Loads the captured game mesh this asset replaces (the ghost in sheets and readouts).",
    "align_to": "Moves the mesh so its anchor point matches the ghost's on the given axes.",
    "export": "Defaults for exporting this asset (format, profile, the mesh hash it replaces, ...).",
    # finished things, each with its own textures; their descriptions are where they are built (patina/model)
    "model": "The model: a list of finished things from the builders below, placed with .at/.rotate/.scale/.array/.radial/.mirror. One per recipe, instead of "
             "mesh(...) and material(...). looks=[(\"fence_wire\", \"mine.pat\")] puts another texture in place of a builder's own.",
    **{b.name: b.doc for b in builders().values()},
    # part methods
    "at": "Moves the part so its anchor lands at (x, y, z). .scale, .rotate and .at form one transform "
          "applied in the fixed order scale, then rotate, then move, whatever order they are written in; "
          ".array/.radial/.mirror come after it.",
    "rotate": "Rotates the part about its anchor: first about world X, then world Y, then world Z (extrinsic "
              "XYZ, Blender's XYZ Euler), counter-clockwise looking down the axis (right-hand rule). "
              "rotate(90, 0, 0) turns +Z to -Y, rotate(0, 90, 0) turns +Z to +X, rotate(0, 0, 90) turns "
              "+X to +Y.",
    "scale": "Scales the part about its anchor, along the part's own axes before it is rotated; one number "
             "scales uniformly.",
    "array": "Keeps the part and adds count - 1 copies, each moved by step (world axes) from the last. "
             "Applied after the part's .at/.rotate/.scale, then the next copy method in call order.",
    "radial": "Polar array: keeps the part and adds count - 1 copies turned by step degrees each about a line "
              "along axis through center (world coordinates, after .at/.rotate/.scale). Bolts around a "
              "flange: bolt.at(0.2, 0, 0.05).radial(8).",
    "mirror": "Keeps the part and adds a mirrored copy per axis letter, about the plane through center "
              "(default the world origin), after .at/.rotate/.scale: \"x\" makes 2 copies in all, \"xy\" makes "
              "4 (the original, mirrored in x, both mirrored in y: the 4th is the point mirror through center "
              "in x and y), \"xyz\" makes 8.",
    # mesh methods
    "part_mask": "Texture side: 1 on the named part, 0 elsewhere (Gray).",
    "material_mask": "Texture side: 1 on the named material slot, 0 elsewhere (Gray).",
    "angle": "Texture side: degrees around an axis through center, 0 to 360 counter-clockwise looking down "
             "the axis (0 on +x for \"z\"); a stave, sector or clock position of a lathe or .radial part "
             "(Gray): prop.angle().smoothstep(80, 100) is a 20 degree band.",
    "radius": "Texture side: metres from an axis through center (Gray); rings on a lathe part: "
              "prop.radius().smoothstep(0.12, 0.13).",
    **{k: w.doc[0].upper() + w.doc[1:] + "." for k, w in WEAR.items()},
}

# signatures of the methods (the compiler checks them in AssetInterp.shape_method / mesh_method)
METHOD_SIGNATURES: dict[str, str] = {
    "at": ".at(x, y, z)",
    "rotate": ".rotate(x, y, z)",
    "scale": ".scale(s) or .scale(x, y, z)",
    "array": ".array(count, step=(x, y, z))",
    "radial": '.radial(count, axis="z", center=(0, 0, 0), step=360 / count)',
    "mirror": '.mirror("x" | "y" | "z" | "xy" | ..., center=(0, 0, 0))',
    "part_mask": 'prop.part_mask("name")',
    "material_mask": 'prop.material_mask("name")',
    "angle": 'prop.angle(axis="z", center=(0, 0, 0))',
    "radius": 'prop.radius(axis="z", center=(0, 0, 0))',
    **{k: f"prop.{signature(k)}" for k in WEAR},
}
METHOD_UNITS: dict[str, dict[str, str]] = {
    "at": {"x, y, z": "m"}, "rotate": {"x, y, z": "degrees"}, "scale": {"s, x, y, z": "factor"},
    "array": {"count": "copies, 1 to 256", "step": "m"},
    "radial": {"count": "copies, 1 to 256", "axis": "x, y or z", "center": "m", "step": "degrees"},
    "mirror": {"axes": "axes", "center": "m"},
    "part_mask": {}, "material_mask": {},
    "angle": {"axis": "x, y or z", "center": "m"}, "radius": {"axis": "x, y or z", "center": "m"},
    **{k: {"amount": "0 none, 1 all", "width": "m", "contrast": "1 = hard border"} | ({"length": "m"} if k == "streaks" else {}) for k in WEAR},
}

MAP_DESCRIPTIONS: dict[str, str] = {
    "position": "world position of each texel, metres; the input of fbm3d, worley3d and triplanar",
    "position_normalized": "the same as 0 to 1 over the box round the whole object: for a gradient from bottom to top (.z)",
    "world_normal": "which way the surface looks in the world, +z up (the same as normal_ws)",
    "id": "part index per texel (the same as part_id); prop.id(\"lid\") is 1 on that part",
    "ambient_occlusion": "1 open, 0 shut in; what hides it counts less the farther off it is, nothing beyond 0.2 m; prop.ambient_occlusion(0.05) for another reach. No bake= needed",
    "curvature": "0.5 flat, above it an edge (0.83 along a sharp right angle, 1 at the corner of a box), below it a hollow, within 2 mm; prop.curvature(0.008) or "
                 "(\"fine\" 0.5 mm, \"small\" 2 mm, \"medium\" 8 mm, \"large\" 30 mm) for another radius",
    "convexity": "only the edges of curvature: 0 flat, 0.67 along a sharp right angle, 1 at a corner; takes a radius too",
    "concavity": "only the hollows of curvature, in the same way",
    "thickness": "metres of material behind the surface, at most 0.1; prop.thickness(0.02) for another limit",
    "runs": "1 right below a ledge, a seam or a top edge, fading to 0 0.15 m further down the wall; takes a length",
    "run_start": "where that run comes from, metres: feed it to fbm3d for streaks; takes the same length as runs",
    "cut_side": "on the narrow side of a plate at most 0.09 m thick, where it was cut: x metres along the cut, y metres from one face to the other, z 1 there and 0 elsewhere; takes the thickness",
    "normal_ws": "world-space surface normal; the normal input of triplanar",
    "part_id": "part index per texel",
    "material_id": "material slot index per texel",
    "island_id": "UV island per texel; tile_random(prop.island_id).value gives one random value per island",
    "piece_id": "connected piece of geometry per texel (within a part): each .array / .radial / .mirror copy "
                "that touches no other is its own piece; tile_random(prop.piece_id).value gives one random "
                "value per copy (a tone per slat or stave)",
    "coverage": "1 inside a UV island, 0 in the gutter",
    "ao": "ambient occlusion from Cycles, 0 dark to 1 open; needs bake=[\"ao\"]",
    "edge_convex": "distance to the nearest convex sharp edge, metres, capped at edge_max; "
                   "needs bake=[\"edge_convex\"]",
    "edge_concave": "distance to the nearest concave sharp edge, metres, capped at edge_max; "
                    "needs bake=[\"edge_concave\"]",
}

# --------------------------------------------------------------------------- units

# unit of a parameter by its name; kinds below decide the rest
PARAM_UNITS: dict[str, str] = {
    "size": "m", "radius": "m", "height": "m", "bevel": "m", "depth": "m", "fillet": "m", "width": "m",
    "r": "m", "center": "m", "points": "m", "path": "m", "ao_distance": "m", "edge_max": "m", "lighter": "m",
    "angle": "degrees", "edge_angle": "degrees",
    "resolution": "px", "padding": "px", "texel_density": "px per metre",
    "segments": "count", "r0": "m", "r1": "m", "rise": "m", "turns": "turns", "start": "degrees", "bevel_segments": "count", "fillet_segments": "count", "rings": "count",
    "levels": "count", "ao_samples": "count",
}
KIND_UNITS = {"bool": "", "anchor": "", "material": "", "name": "", "str": "", "strs": "", "profile": "",
              "cprofile": "", "shape": "", "shapes": "", "atlas": "", "ghost": "", "axes": "", "prim": "",
              "meshhash": ""}
NUMERIC_KINDS = ("num", "num+", "num0", "int", "vec2", "vec2+", "vec3", "vec3+", "points2", "points3")
LANGUAGE_PATH_PARAMS = {("capture", "path")}   # a file path, not a 3D path


def param_unit(op: str, name: str, kind: str) -> str:
    if (op, name) in LANGUAGE_PATH_PARAMS:
        return "file"
    if op in A.BUILDERS:
        s = builders()[op].settings.get(name)
        return s.unit if s else ""
    if name in PARAM_UNITS:
        return PARAM_UNITS[name]
    if kind.startswith("choice:"):
        return ""
    return KIND_UNITS.get(kind, "")


def _kind_text(kind: str, lo=None, hi=None) -> str:
    base = {"num+": "number > 0", "num0": "number >= 0", "num": "number", "int": "whole number",
            "vec2": "(x, y)", "vec2+": "(x, y), each > 0", "vec3": "(x, y, z)", "vec3+": "(x, y, z), each > 0",
            "points2": "[(x, y), ...]", "points3": "[(x, y, z), ...]", "anchor": "one of " + ", ".join(A.ANCHORS),
            "bool": "True or False", "material": "material slot name", "name": "part name",
            "profile": "profile (open or closed)", "cprofile": "closed profile", "shape": "part",
            "shapes": "[part, ...]", "strs": "[\"name\", ...]", "atlas": "atlas(...)", "ghost": "capture(...)",
            "models": "[chain_link(...), ...]", "looks": "[(\"texture\", \"file.pat\"), ...]", "axes": "\"x\", \"xy\", \"xyz\", ...", "path": "file path (relative to the recipe)",
            "prim": "USD prim path", "meshhash": "mesh_<16 hex digits>"}.get(kind)
    if base is None and kind.startswith("choice:"):
        base = "one of " + ", ".join(kind[7:].split(","))
    text = base or kind
    if lo is not None and hi is not None:
        text += f", {lo:g} to {hi:g}"
    return text


def _default(p) -> object:
    d = p[2]
    if d is A.REQ:
        return "required"
    if isinstance(d, tuple):
        return list(d)
    return d


def signature(name: str) -> str:
    """``name(param=default, ...)`` with every parameter of SIGS, optional ones as ``=None``."""
    parts = []
    for p in A.SIGS[name]:
        d = p[2]
        if d is A.REQ:
            parts.append(p[0])
            continue
        if p[0] == "material" and d is None:
            d = "default"           # the slot a part without material= gets
        if isinstance(d, tuple):
            d = "(" + ", ".join(A._fmt(x) for x in d) + ")"
        elif isinstance(d, str):
            d = f'"{d}"'
        elif isinstance(d, bool) or d is None:
            d = str(d)
        else:
            d = A._fmt(d)
        parts.append(f"{p[0]}={d}")
    return f"{name}({', '.join(parts)})"


GROUP_TITLES = {"part": "Parts", "combiner": "Combiners", "profile": "Profiles", "path": "Paths",
                "mesh": "Mesh, atlas, capture, export", "model": "Models: finished things with their own textures", "part method": "Part methods",
                "mesh method": "Mesh methods (texture side)", "texture": "Texture-side functions for assets"}


def _group(name: str) -> str:
    if name in A.PRIMITIVES:
        return "part"
    if name in A.COMBINERS:
        return "combiner"
    if name in A.PROFILES:
        return "profile"
    if name in A.PATHS:
        return "path"
    if name == "model" or name in A.BUILDERS:
        return "model"
    return "mesh"


def mesh_ops() -> list[dict]:
    """The mesh-side operations: functions (from SIGS) and methods, in the compiler's order."""
    out = []
    for name, params in A.SIGS.items():
        ps = []
        for p in params:
            pname, kind = p[0], p[1]
            lo, hi = (p[3], p[4]) if len(p) >= 5 else (None, None)
            if (name, pname) in LANGUAGE_PATH_PARAMS:
                kind_text = _kind_text("path")
            else:
                kind_text = _kind_text(kind, lo, hi)
            ps.append({"name": pname, "type": kind_text, "default": _default(p),
                       "unit": param_unit(name, pname, kind)})
            if name in A.BUILDERS and pname in builders()[name].settings:
                ps[-1]["description"] = builders()[name].settings[pname].doc
        out.append({"name": name, "group": _group(name), "signature": signature(name),
                    "description": DESCRIPTIONS[name], "params": ps})
    for m in A.SHAPE_METHODS:
        out.append({"name": m, "group": "part method", "signature": METHOD_SIGNATURES[m],
                    "description": DESCRIPTIONS[m],
                    "params": [{"name": k, "unit": v} for k, v in METHOD_UNITS[m].items()]})
    for m in A.MESH_METHODS:
        out.append({"name": m, "group": "mesh method", "signature": METHOD_SIGNATURES[m],
                    "description": DESCRIPTIONS[m], "params": []})
    return out


def mesh_maps() -> list[dict]:
    return [{"name": f"prop.{m}", "type": MAP_TYPES[m], "always": m in A.ALWAYS_MAPS,
             "description": MAP_DESCRIPTIONS[m]} for m in A.ALWAYS_MAPS + A.BAKE_MAPS]


TEXTURE_NODES = ("fbm3d", "worley3d", "cracks3d", "scratches3d")

# units of the texture nodes' parameters (by node, then name); anything else has none
TEXTURE_UNITS = {
    "scratches3d": {"density": "strokes per m2", "length": "m (lo, hi)", "width": "m",
                    "bundle_width": "m", "spread": "degrees", "fan": "degrees",
                    "direction": "world vector (+Z up)"},
}


def texture_ops() -> list[dict]:
    """The texture-side functions made for assets: 3D noise (from the node registry) and triplanar."""
    from patina import cli

    found, _ = cli.describe_sigs(list(TEXTURE_NODES))
    out = []
    for s in found:
        out.append({"name": s.name, "group": "texture", "signature": s.signature(),
                    "description": cli._first_line(s.doc or ""),
                    "params": [{"name": p.name, "unit": "cycles per metre" if p.name == "scale" else
                                TEXTURE_UNITS.get(s.name, {}).get(p.name, "")}
                               for p in s.params if p.name not in ("position", "normal")]})
    out.append({"name": "triplanar", "group": "texture", "signature": TRIPLANAR_SIGNATURE,
                "description": "A tiling .pat recipe projected along the three world axes and blended by the "
                               "normal; returns a surface (albedo, roughness, metallic, height in metres).",
                "params": [{"name": "path", "unit": "file (relative to the recipe)"},
                           {"name": "scale", "unit": "m per tile"}, {"name": "sharpness", "unit": ""}]})
    return out


GROUPS = ("part", "combiner", "profile", "part method", "mesh", "model", "mesh method", "map", "texture")


def listing(group: str | None = None) -> dict:
    """Everything as one JSON-ready dict; ``group`` keeps one group (see GROUPS)."""
    ops = mesh_ops() + texture_ops()
    maps = mesh_maps()
    if group:
        ops = [o for o in ops if o["group"] == group]
        maps = maps if group == "map" else []
    return {"units": "metres, degrees, right-handed, +Z up", "ops": ops, "maps": maps,
            "anchors": list(A.ANCHORS), "bakes": list(A.BAKE_MAPS),
            "more": "every other texture node (levels, mix, surface, layer, ...): list_nodes / patina nodes; "
                    "describe_node / patina describe NAME for parameters"}


# longer help for `patina describe NAME` / describe_node, beyond the one-line description
DETAILS: dict[str, list[str]] = {
    "lathe": [
        "angle < 360 leaves both cut ends open (W411, open edges). Closed segments around an axis (barrel staves,",
        "  a pie slice, a ring of blocks): intersect a full-turn lathe ring with an extruded sector, one per copy:",
        "  ring   = lathe(polygon([(0.27, 0), (0.30, 0), (0.30, 0.8), (0.27, 0.8)]), segments=96)",
        "  sector = extrude(polygon([(0, 0), (0.4, -0.06), (0.4, 0.06)]), depth=0.9).at(0, 0, -0.05)",
        "  staves = boolean(ring, sector.radial(20), \"intersect\")   # 20 closed staves, ~4 mm gaps, ring's material",
        "  (gap at radius r: 2 pi r / count - 2 x half-width x r / sector length)",
    ],
    "sweep": [
        "orientation (measured in Blender): profile x goes along the world axis least aligned with the first",
        "  segment, made square to it (ties: X, then Y, then Z); profile y = first direction x profile x. Path",
        "  along +X: profile x -> +Y, y -> +Z. Along +Y: x -> +X, y -> -Z. Along +Z: x -> +X, y -> +Y.",
        "  A path drawn in the XZ plane (a bench leg, a scroll) puts profile x on +Y, across the plane, unless its",
        "  first segment is exactly along Z (then x -> +X, in the plane, and y -> +Y across it).",
        "  The frame is carried along the path without twist; corners are mitred (fillet rounds them).",
        "paths are lists of (x, y, z) points; join them with + (a repeated join point is dropped):",
        "  leg = sweep(rect((0.012, 0.04)), [(0, 0, 0.8), (0, 0, 0.2)] + spiral(0.06, 0.012, 1.25,",
        "              center=(0.06, 0, 0.2), start=180, plane=\"xz\"), material=\"iron\")",
        "  (first segment straight down: the 12 mm side lies in the XZ plane, the 40 mm side across it on Y;",
        "  start=180 puts the spiral's first point at the leg's foot, (0, 0, 0.2))",
    ],
    "spiral": [
        "points: segments x turns + 1 (at least 3); r runs linearly from r0 to r1, the angle from start to",
        "  start + 360 x turns, counter-clockwise from the plane's first axis to its second (xz: from +X to +Z).",
        "  Helix: spiral(0.05, 0.05, 4, plane=\"xy\", rise=0.3). An arc: turns=0.25.",
    ],
    "boolean": [
        "dents and gouges: subtract a sphere (or a flattened, rotated sphere) that just breaks the surface:",
        "  drum = boolean(drum, sphere(radius=0.13, segments=48, rings=24).at(0.39, 0, 0.5))  # ~1 cm deep",
        "  texture height under ~1 cm barely reads on a half-metre prop; real dents belong in the geometry.",
    ],
    "triplanar": [
        "Asset materials only (a mesh-side function, not a node: it does not appear in list_nodes).",
        "params:",
        "  path       the tiling recipe (.pat), relative to the asset recipe's folder (MCP: base_dir) "
        "or absolute; check_asset compiles it (E304 if it is missing or does not compile)",
        "  position   prop.position (Vec3, metres)",
        "  normal     prop.normal_ws (Vec3, world normal): picks and blends the three projections",
        "  scale      metres per tile, 0.001 to 100, default 1 (one tile repeat covers scale x scale m)",
        "  sharpness  blend exponent on |normal|, 1 to 64, default 4 (1 soft, 16+ hard face changes)",
        "projection (+Z up, right-handed): faces looking along X show the tile with its x along world +Y,",
        "  faces looking along Y with its x along world +X, faces looking along Z (tops, bottoms) with its x along",
        "  +X and its y (down the image) along -Y. On walls the image's down is world down (-Z), so streaks drawn",
        "  down the tile run down the wall. Opposite faces (+X and -X) use the same projection, so the image reads",
        "  mirrored from one of them; seams between projections fall where the normal turns (edges, curves).",
        "returns a surface with albedo, roughness, metallic and height; read them as .albedo, .roughness,",
        "  .metallic, .height (tp.height, not a node output). The tile's own normal, emissive and opacity are not",
        "  used: the asset's normal comes from its final height.",
        "height is metres: the tile's raw stack height H times its relief times scale (one raw unit = relief x",
        "  scale metres). Example: relief=0.01 and scale=0.5 give 5 mm per raw unit, so a tile whose height runs",
        "  0..1 gives 0..5 mm. Use it in a layer (subtract(depth=...), add(...)) or as a mask after levels in",
        "  metres: tp.height.levels(0.001, 0.004).",
        "the tile is rendered once at the next power of two at or above scale x texel density (64 to 2048 px),",
        "  so its detail per metre follows the asset's atlas density.",
        "example:",
        '  paint = triplanar("tiles/olive_paint.pat", prop.position, prop.normal_ws, scale=0.5)',
        "  material(base=paint, layers=[layer(\"dirt\", surface(albedo=\"#2b241c\"), mask=paint.height.levels(0, 0.002))])",
    ],
}


def find_op(name: str) -> dict | None:
    """The listing entry of an asset operation (``box``, ``at``, ``triplanar``, ...) or None."""
    name = name.strip()
    if name.startswith("."):
        name = name[1:]
    if name.startswith("prop."):
        name = name[5:]
    for o in mesh_ops():
        if o["name"] == name:
            return o
    if name == "triplanar":
        return next(o for o in texture_ops() if o["name"] == "triplanar")
    return None


def describe_text(name: str) -> str | None:
    """`patina describe NAME` text of an asset operation, or None if NAME is not one."""
    o = find_op(name)
    if o is None:
        return None
    group = GROUP_TITLES[o["group"]].lower()
    out = [f"{o['name']}  (asset language: {group})", f"  {o['description']}", f"  signature: {o['signature']}"]
    if o["name"] in DETAILS:
        out += ["  " + line for line in DETAILS[o["name"]]]
    elif o["params"]:
        out.append("  params:")
        w = max(len(p["name"]) for p in o["params"])
        for p in o["params"]:
            bits = [p.get("type", "")]
            if "default" in p:
                d = p["default"]
                if d is None:
                    d = {"material": '"default"', "name": "the variable the part is assigned to"}.get(
                        p["name"], "none")
                elif isinstance(d, list):
                    d = "(" + ", ".join(A._fmt(x) for x in d) + ")"
                elif isinstance(d, float):
                    d = A._fmt(d)
                bits.append(f"default {d}")
            if p.get("unit"):
                bits.append(p["unit"])
            out.append(f"    {p['name']:<{w}}  " + ", ".join(b for b in bits if b) + (f": {p['description']}" if p.get("description") else ""))
    if o["name"] in A.BUILDERS:
        out += ["  example:", f"    model([{builders()[o['name']].example or o['name'] + '()'}])"]
    out.append("  more: list_ops() / patina ops (the whole asset language), " + ("docs/models.md" if o["group"] == "model" else "docs/mesh.md"))
    return "\n".join(out)


def describe_json(name: str) -> dict | None:
    o = find_op(name)
    if o is None:
        return None
    return {**o, "kind": "asset operation", "details": DETAILS.get(o["name"], [])}


def _unit_suffix(params: list[dict]) -> str:
    us = [f"{p['name']} {p['unit']}" for p in params if p.get("unit") and p["unit"] not in ("count", "share", "factor", "any")]
    return ("  units: " + ", ".join(us)) if us else ""


def listing_text(group: str | None = None) -> str:
    doc = listing(group)
    lines = [f"Asset language ({doc['units']})"]
    cur = None
    for o in doc["ops"]:
        if o["group"] != cur:
            cur = o["group"]
            lines += ["", f"## {GROUP_TITLES[cur]}"]
        lines.append(f"{o['signature']}")
        lines.append(f"    {o['description']}{_unit_suffix(o['params'])}")
    if doc["maps"]:
        lines += ["", "## mesh maps (texture side)"]
        for m in doc["maps"]:
            lines.append(f"{m['name']:<18} {m['type']:<5} {m['description']}")
    lines += ["", f"anchors: {', '.join(doc['anchors'])}; bakes: {', '.join(doc['bakes'])}", doc["more"]]
    return "\n".join(lines) + "\n"


def markdown() -> str:
    """docs/asset-ops.md."""
    doc = listing()
    out = ["# Asset language operations", "",
           "Generated by `python -m patina.lang.asset_ops > docs/asset-ops.md` from the compiler's own tables "
           "(the same listing as `patina ops` and the MCP tool `list_ops`). Do not edit by hand. The prose "
           "reference is [mesh.md](mesh.md); every setting of the models is explained in [models.md](models.md).", "",
           f"Units: {doc['units']}. Anchors: {', '.join('`' + a + '`' for a in doc['anchors'])}.", ""]
    cur = None
    for o in doc["ops"]:
        if o["group"] != cur:
            cur = o["group"]
            out += [f"## {GROUP_TITLES[cur]}", "", "| Operation | Description | Units |", "|---|---|---|"]
        units = ", ".join(f"`{p['name']}` {p['unit']}" for p in o["params"] if p.get("unit") and p["unit"] not in ("share", "any")) or ""
        out.append(f"| `{o['signature']}` | {o['description']} | {units} |")
        nxt = doc["ops"].index(o) + 1
        if nxt == len(doc["ops"]) or doc["ops"][nxt]["group"] != cur:
            out.append("")
    out += ["## Mesh maps (texture side)", "", "| Map | Type | Meaning |", "|---|---|---|"]
    for m in doc["maps"]:
        out.append(f"| `{m['name']}` | {m['type']} | {m['description'].replace('|', '/')} |")
    out += ["", doc["more"].replace("list_nodes / patina nodes", "`list_nodes` / `patina nodes`")
            .replace("describe_node / patina describe NAME", "`describe_node` / `patina describe NAME`") + ".", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "--json":
        print(json.dumps(listing(), indent=2))
    else:
        sys.stdout.write(markdown())
    return 0


__all__ = ["describe_text", "describe_json", "find_op", "listing", "listing_text", "markdown", "mesh_ops", "mesh_maps", "texture_ops", "GROUPS"]

if __name__ == "__main__":
    sys.exit(main())
