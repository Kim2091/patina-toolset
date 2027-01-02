"""The `patina` command line.

    patina guide
    patina check FILE [--json]                     (FILE may be an .asset recipe)
    patina mesh FILE.asset [--json] [-o out.npz] [--no-cache] [--allow-blender-version]
    patina compile FILE [--canonical]
    patina render FILE [--size N] [--output NAME | --all] [-o out.png|DIR] [--device cpu|gpu|NAME] [--profile]
    patina render FILE.asset [--size N] [-o DIR] [--json] [--no-cache]   (every atlas material channel)
    patina inspect FILE NAME... [--size N] [-o DIR] [--device ...] [--json]
    patina stats FILE [NAME...] [--size N] [--above 0.1,0.5] [--device ...] [--json]   (numbers, no image)
    patina sheet FILE [--size N] [--width W | --one-to-one] [-o out.png] [--against FILE2] [--map CH=NAME]... [--profile] [--json]
    patina sheet FILE.asset [--mode M] [--texture T] [--figure] [--size N] [--width W] [-o out.png] [--json]
    patina bake FILE.asset [--size N] [--maps ao,edge_convex,edge_concave] [-o DIR] [--json] [--no-cache]
    patina nodes [--category C] [--json]
    patina describe NAME... [--json]
    patina export FILE -o DIR [--size N] [--profile png|remix|remix-png] [--key HEX16] [--normal dx|gl|octa]
                  [--clamp-displace] [--normal-16] [--device ...] [--json]

FILE is a recipe (`.pat`) or a compiled IR document (`.json`, as printed by `patina compile`).
Exit codes: 0 success, 1 recipe errors (diagnostics are printed, never a traceback), 2 internal error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path

import numpy as np

from patina.core.diagnostics import (Diagnostic, dumps_json, format_text, has_errors, missing_file_hint, summary,
                                     write_error_hint)

EXIT_OK, EXIT_RECIPE, EXIT_INTERNAL = 0, 1, 2


class RecipeErrors(Exception):
    def __init__(self, diagnostics: list[Diagnostic], ir_hash: str | None = None):
        self.diagnostics = diagnostics
        self.ir_hash = ir_hash


# --------------------------------------------------------------------------- loading


def _registry():
    from patina.core.registry import get_registry

    return get_registry()


IMAGE_MAGIC = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"II*\x00", b"MM\x00*", b"DDS ", b"#?RADIANCE",
               b"v/1\x01")


def _is_image(p: Path) -> bool:
    try:
        with p.open("rb") as f:
            head = f.read(12)
    except OSError:
        return False
    return any(head.startswith(m) for m in IMAGE_MAGIC) or p.suffix.lower() in (".png", ".jpg", ".jpeg", ".exr",
                                                                                ".tif", ".tiff", ".dds", ".webp")


def load(path: str, *, require_material: bool = False, role: str = "patina"):
    """Recipe or IR file -> (ir doc, ir hash, warnings). Raises RecipeErrors. ``role`` names the
    argument in the hint when the file is an image (``--against``)."""
    from patina.lang import compile_file
    from patina.lang import ir as irmod

    p = Path(path)
    if not p.is_file():
        raise RecipeErrors([Diagnostic("E601", f"no such file: {path}", missing_file_hint(p), path)])
    if _is_image(p):
        raise RecipeErrors([Diagnostic(
            "E100", f"{path} is an image, not a recipe",
            (f"{role} takes the earlier recipe (.pat) or IR (.json) file, not its rendered image; keep a copy of "
             "the recipe before each edit (cp recipe.pat r1.pat) and pass that" if role != "patina"
             else "patina reads recipes (.pat), asset recipes (.asset) and IR documents (.json), not images"),
            path)])
    if p.suffix == ".json":
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            raise RecipeErrors([Diagnostic("E100", f"not valid JSON: {e}", None, path)]) from None
        problems = irmod.validate_structure(doc)
        if problems:
            raise RecipeErrors([Diagnostic("E100", f"not a valid IR document: {m}", None, path) for m in problems])
        return doc, irmod.ir_hash(doc), []
    res = compile_file(p, registry=_registry(), require_material=require_material, display_name=path)
    if not res.ok:
        raise RecipeErrors(res.diagnostics)
    return res.ir, res.ir_hash, res.diagnostics


def resolve(doc: dict, name: str) -> str:
    """A name from the command line -> an output reference of the IR document."""
    outputs, names = doc.get("outputs", {}), doc.get("names", {})
    if name in outputs:
        return outputs[name]
    if outputs and (name.startswith("layer:") or name.startswith("base.")):
        return name  # stack names, resolved by the evaluator (internals 10.3)
    if name in names:
        ref = names[name]
        if "." not in ref:  # a multi-output node: its default output
            return ref
        return ref
    if "@" in name:
        b, _, rest = name.partition("@")
        lname, dot, out_ = rest.partition(".")
        if f"{b}@{lname}" in names and dot:
            return f"{names[f'{b}@{lname}'].partition('.')[0]}.{out_}"
    base, _, out = name.partition(".")
    if out and base in names:
        target = names[base].partition(".")[0]
        return f"{target}.{out}"
    ctx = context_names(doc, name)
    if len(ctx) == 1:
        return resolve(doc, ctx[0])
    from patina.lang.sig import suggest

    if ctx:
        raise RecipeErrors([Diagnostic(
            "E201", f"'{name}' reads below, so it has one value per layer that uses it: "
                    + ", ".join(ctx), "name one of them, e.g. " + ctx[0] + " (stats and inspect take the plain "
                    "name and show every layer's value)", data={"name": name, "suggestions": ctx})])
    known = sorted(set(outputs) | set(names))
    sug = suggest(name, known)
    hint = (f"did you mean '{sug[0]}'? " if sug else "") + \
        ("names in this recipe: " + ", ".join(known) if known else "the recipe assigns no names")
    raise RecipeErrors([Diagnostic("E201", f"unknown name '{name}' in this recipe", hint,
                                   data={"name": name, "suggestions": sug})])


def context_names(doc: dict, name: str) -> list[str]:
    """``low`` -> ``["low@verdigris", ...]``: a recipe name whose value reads ``below`` (or an
    earlier layer) is computed once per layer that uses it (names ``NAME@LAYER``, in layer order).
    ``low.f1`` -> ``["low@verdigris.f1", ...]``."""
    names = doc.get("names") or {}
    base, dot, out = name.partition(".")
    if "@" in base:
        return []
    found = [k for k in names if k.partition("@")[0] == base and "@" in k]
    return [f"{k}{dot}{out}" for k in found]


def expand_context_names(doc: dict, names: list[str]) -> list[str]:
    """For stats and inspect: a plain name that exists only per layer becomes every ``NAME@LAYER``."""
    out = []
    known = set(doc.get("outputs") or {}) | set(doc.get("names") or {})
    for n in names:
        base = n.partition(".")[0]
        ctx = [] if (n in known or base in known) else context_names(doc, n)
        out += ctx or [n]
    return list(dict.fromkeys(out))


def _set_device(spec: str | None) -> None:
    if spec:
        os.environ["PATINA_DEVICE"] = spec


def _evaluate(doc: dict, refs: list[str], size: int, profile: bool, supersample: int = 1):
    """Evaluate ``refs``. Also measures, in the same evaluation, the mask and mix weights whose static
    range leaves 0..1 (W271 from the real values; ``res.w271_measured`` lists the ones looked at)."""
    from patina.core.evaluator import EvaluationError, evaluate
    from patina.lang.checks import mask_range_warnings, range_candidates

    from patina.core import explain as X

    try:
        cands = list(range_candidates(doc, _registry()))
    except Exception:  # noqa: BLE001 - the measurement is a nicety
        cands = []
    # W251/W233/W232 read a few values in the same evaluation, only with the material's statistics
    plan, adv = ({}, [])
    outs = doc.get("outputs") or {}
    if outs and any(r in outs or r in outs.values() for r in refs):
        try:
            plan, adv = X.advice_refs(doc)
        except Exception:  # noqa: BLE001
            plan, adv = {}, []
    req = list(dict.fromkeys(list(refs) + cands + adv))
    # values a second look may need (explain_w210, W214, the readout notes), read in the same evaluation
    # up to SECOND_LOOK_MAX_SIZE; with any trouble (an E501 in one of them) the evaluation is run again
    # without them, exactly as before, and the second looks evaluate what they need themselves
    spec = []
    if adv and size <= SECOND_LOOK_MAX_SIZE:
        spec = [r for r in X.second_look_refs(doc, list(refs)) if r not in req]
    try:
        try:
            res = evaluate(doc, size=(size, size), outputs=req + spec, profile=profile, supersample=supersample)
        except EvaluationError:
            if not spec:
                raise
            spec = []
            res = evaluate(doc, size=(size, size), outputs=req, profile=profile, supersample=supersample)
    except EvaluationError as e:
        raise RecipeErrors([_diag_from_dict(d) for d in e.diagnostics]) from None
    # every value read beside the asked ones, for the second looks (_fields(..., have=))
    res.looks = {r: res.fields[r] for r in req + spec if r not in refs and r in res.fields}
    for r in spec:
        res.fields.pop(r, None)
        (res.types or {}).pop(r, None)
    looks = res.looks
    res.w271_measured = set()
    if cands:
        measured = {r: res.fields[r] for r in cands if r in res.fields}
        res.w271_measured = set(measured)
        file = (doc.get("source") or {}).get("path")
        text = _source_text(doc)
        res.warnings = list(res.warnings) + [d.to_json() for d in
                                             mask_range_warnings(doc, _registry(), file, measured, text)]
        for r in cands:
            if r not in refs:
                res.fields.pop(r, None)
                (res.types or {}).pop(r, None)
    if adv:
        vals = {r: res.fields[r] for r in adv if r in res.fields}
        res.warnings = list(res.warnings) + X.advice_warnings(doc, plan, vals, _source_text(doc))
        for r in adv:
            if r not in refs:
                res.fields.pop(r, None)
                (res.types or {}).pop(r, None)
    if res.material:
        res.warnings = list(res.warnings) + X.small_layer_strokes(doc, res.material, size)
        res.warnings = list(res.warnings) + X.complement_holes(doc, res.material, _source_text(doc))
        res.warnings = list(res.warnings) + X.hidden_by_partner(doc, res.warnings, res.material,
                                                                lambda rs: _fields(doc, rs, size, looks),
                                                                _source_text(doc))
        res.warnings = list(res.warnings) + X.explain_faint(doc, res.warnings, res.material,
                                                            lambda rs: _fields(doc, rs, size, looks))
    res.warnings = list(res.warnings) + X.blocky_white_noise(doc, size, _source_text(doc))
    res.warnings = list(res.warnings) + X.thin_worley_lines(doc, size, _source_text(doc))
    if any(w.get("code") == "W210" for w in res.warnings or []):
        from patina.core.explain import explain_w210

        explain_w210(doc, res.warnings, size, lambda rs: _fields(doc, rs, size, looks), _source_text(doc))
        res.warnings = X.drop_w275_under_w210(doc, res.warnings)
    return res


SECOND_LOOK_MAX_SIZE = 1024     # read the second looks' values in the main evaluation up to this size


def _fields(doc: dict, refs: list[str], size: int, have: dict | None = None) -> dict:
    """Plain values for a second look (no statistics, no warnings). ``have``: values the main evaluation
    already read (``res.looks``); only the others are evaluated (the same values: evaluation is
    deterministic, whatever else is asked with it)."""
    from patina.core.evaluator import evaluate

    have = have or {}
    missing = [r for r in refs if r not in have]
    got = evaluate(doc, size=(size, size), outputs=missing).fields if missing else {}
    return {r: (have[r] if r in have else got[r]) for r in refs if r in have or r in got}


def _layer_tops(doc: dict, pm, size: int, have: dict | None = None) -> None:
    """Per-texel top layer on ``pm`` (for W240's and W250's 'which layer'), only when one would fire."""
    from patina.core.explain import layer_tops
    from patina.preview import stats as S

    if pm.kind != "material" or not pm.layers:
        return
    if not any(w["code"] in ("W240", "W250") for w in S.material_warnings(pm)):
        return
    names = [L.name for L in pm.layers]
    try:
        f = _fields(doc, [f"layer:{n}.alpha" for n in names], size, have)
    except Exception:  # noqa: BLE001 - the attribution is a nicety; the warning stands without it
        return
    pm.tops = layer_tops([f[f"layer:{n}.alpha"] for n in names])
    pm.top_names = names


def _dark_note(doc: dict, pm, size: int, have: dict | None = None) -> None:
    """The readout notes: dark non-metal albedo (``explain.dark_note``), with one extra evaluation only
    when enough of the albedo is under the floor, and colonies(cover=) asked/got (one more only when the
    recipe has such a node)."""
    from patina.core import explain as X

    if pm.kind != "material":
        return
    pm.notes += X.thin_stamp_notes(doc, size)
    crefs = X.colonies_cover_refs(doc)
    if crefs:
        try:
            pm.notes += X.colonies_cover_notes(doc, _fields(doc, crefs, size, have))
        except Exception:  # noqa: BLE001 - a readout nicety
            pass
    if not pm.layers:
        return
    alb = np.asarray(pm.channels["albedo"], np.float64)
    met = np.asarray(pm.channels["metallic"], np.float64).reshape(alb.shape[:2])
    lum = alb[..., :3] @ X.LUMA_W
    diel = met <= 0.1
    if not diel.any() or float(np.mean(lum[diel] < X.DARK_FLOOR)) < X.DARK_SHARE:
        return
    names = [L.name for L in pm.layers]
    try:
        vals = _fields(doc, X.dark_refs(doc, names), size, have)
    except Exception:  # noqa: BLE001 - a readout nicety
        return
    note = X.dark_note(doc, names, alb, met, vals)
    if note:
        pm.notes.append(note["text"])


def _source_text(doc: dict) -> str | None:
    """The recipe text behind a compiled document, if its file is still there and unchanged."""
    import hashlib

    src = doc.get("source") or {}
    try:
        data = Path(src["path"]).read_bytes()
    except (KeyError, OSError, TypeError):
        return None
    if src.get("sha256") and hashlib.sha256(data).hexdigest() != src["sha256"]:
        return None
    return data.decode("utf-8", "replace")


def _merged(warnings: list[Diagnostic], res) -> list[Diagnostic]:
    """Compile warnings + evaluation warnings; a W271 estimate gives way to its measurement."""
    seen = getattr(res, "w271_measured", set())
    keep = [w for w in warnings if not (w.code == "W271" and (w.data or {}).get("ref") in seen)]
    return keep + [_diag_from_dict(w) for w in res.warnings]


def _diag_from_dict(d: dict) -> Diagnostic:
    return Diagnostic(d["code"], d.get("message", ""), d.get("hint"), d.get("file"),
                      tuple(d["span"]) if d.get("span") else None, d.get("node"), data=d.get("data"))


# --------------------------------------------------------------------------- images


def _linear_to_srgb(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def to_image(arr: np.ndarray, ftype: str | None = None):
    """A field array -> 8-bit PIL image. Gray: clamped 0..1 as is. Color: linear -> sRGB.
    Vec2/Vec3: -1..1 mapped to 0..255. Id: a stable colour per id, 0 black."""
    from PIL import Image

    if arr.dtype.kind == "u":
        ids = arr.astype(np.uint64)
        h = (ids * np.uint64(2654435761)) & np.uint64(0xFFFFFF)
        rgb = np.stack([(h >> np.uint64(s)) & np.uint64(255) for s in (16, 8, 0)], axis=-1).astype(np.uint8)
        rgb[ids == 0] = 0
        return Image.fromarray(rgb, "RGB")
    if arr.ndim == 2 or (arr.ndim == 3 and arr.shape[2] == 1):
        a = arr.reshape(arr.shape[0], arr.shape[1])
        return Image.fromarray(np.round(np.clip(a, 0.0, 1.0) * 255.0).astype(np.uint8), "L")
    if ftype in ("Vec2", "Vec3") or arr.shape[2] == 2:
        c = arr[..., :3] if arr.shape[2] >= 3 else np.concatenate([arr, np.zeros_like(arr[..., :1])], axis=-1)
        return Image.fromarray(np.round(np.clip(c * 0.5 + 0.5, 0, 1) * 255.0).astype(np.uint8), "RGB")
    return Image.fromarray(np.round(_linear_to_srgb(arr[..., :3]) * 255.0).astype(np.uint8), "RGB")


def _save(img, path: Path) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(path, format="PNG")
    except OSError as e:
        raise RecipeErrors([Diagnostic("E601", f"cannot write {path}: {e.strerror or e}",
                                       write_error_hint(path, e))]) from None


def _field_type(doc: dict, ref: str) -> str | None:
    if ref.startswith("layer:") or ref.startswith("base."):
        part = ref.rpartition(".")[2]
        return {"albedo": "Color", "emissive": "Color", "normal": "Vec3"}.get(part, "Gray")
    nid, _, out = ref.partition(".")
    for n in doc["nodes"]:
        if n["id"] == nid:
            from patina.lang.sig import merged_sig

            s = merged_sig(n["type"], _registry())
            if s is None:
                return None
            return s.outputs.get(out or s.default_output)
    return None


def stats_line(name: str, arr: np.ndarray) -> str:
    a = arr.astype(np.float64)
    if a.ndim == 3:
        chans = [a[..., i] for i in range(min(a.shape[2], 3))]
        labels = "rgb"
    else:
        chans, labels = [a], [""]
    parts = []
    for lab, c in zip(labels, chans):
        p1, p50, p99 = np.percentile(c, [1, 50, 99])
        out = float(np.mean((c < 0) | (c > 1)) * 100) if arr.dtype.kind == "f" else 0.0
        pre = f"{lab}: " if lab else ""
        parts.append(f"{pre}min {c.min():.4g}  max {c.max():.4g}  mean {c.mean():.4g}  "
                     f"p1 {p1:.4g}  p50 {p50:.4g}  p99 {p99:.4g}" + (f"  outside 0..1 {out:.1f}%" if out else ""))
    return f"{name}:\n  " + "\n  ".join(parts)


# --------------------------------------------------------------------------- commands


GUIDE_TOPICS = {"layers": "the language, materials, layers, height modes, masks, scans",
                "materials": "what works for which material: walls, wood, metal, cloth, concrete, asphalt, plants",
                "checks": "the commands, reading the sheet, scans, every warning and its fix",
                "mesh": "props: asset recipes, their textures, the sheet, errors",
                "shape": "detailed meshes from scratch, written as Python: the method, the tools, what goes wrong",
                "motion": "a shape that moves: links, limits, collisions, walking, a film"}


def guide_text(topic: str | None = None) -> str:
    """What an LLM reads first (patina/guide.md), or one of the longer pages (GUIDE_TOPICS); also the MCP `guide` tool."""
    if topic and topic not in GUIDE_TOPICS:
        raise RecipeErrors([Diagnostic("E100", f"no guide page called '{topic}'", "there are: " + ", ".join(GUIDE_TOPICS) + "; without a name: the first page")])
    return (Path(__file__).resolve().parent / (f"guide_{topic}.md" if topic else "guide.md")).read_text(encoding="utf-8")


def cmd_guide(a) -> int:
    sys.stdout.write(guide_text(a.topic))
    return EXIT_OK


def check_recipe(path: str):
    """`patina check` without printing: (ok, diagnostics, ir hash or None, node count or None).
    Shared with the MCP server's `check` tool."""
    try:
        doc, h, warnings = load(path)
    except RecipeErrors as e:
        return False, e.diagnostics, None, None
    return True, warnings, h, len(doc["nodes"])


def cmd_check(a) -> int:
    if a.file.endswith(".py"):                    # a shape: Python with a build() (patina.shape)
        from patina.shape.cli import cmd_check as run

        return run(a)
    if a.file.endswith(".asset"):
        from patina.mesh.cli_mesh import cmd_check_asset

        return cmd_check_asset(a)
    if a.file.endswith((".usda", ".usd", ".usdc")) or Path(a.file).is_dir():
        return _check_usd(a)
    ok, diags, h, n_nodes = check_recipe(a.file)
    if not ok:
        if a.json:
            print(dumps_json(diags))
        else:
            print(format_text(diags))
            print(f"{a.file}: {summary(diags)}")
        return EXIT_RECIPE
    if a.json:
        print(dumps_json(diags, h))
    else:
        if diags:
            print(format_text(diags))
        print(f"ok: {a.file} ({n_nodes} nodes, ir {h[:12]})")
    return EXIT_OK


def _check_usd(a) -> int:
    """a USD file or a folder of them, also one Patina did not write: material names that Remix takes for each other"""
    from patina.export.usd import material_prim, names_read_as_ids

    p = Path(a.file)
    if not p.exists():
        raise RecipeErrors([Diagnostic("E100", f"no such file: {p}", None)])
    files = sorted(q for q in p.rglob("*.usd*") if q.suffix in (".usda", ".usd", ".usdc")) if p.is_dir() else [p]
    diags, binary = [], []
    for f in files:
        raw = f.read_bytes()
        if raw.startswith(b"PXR-USDC"):
            binary.append(f)
            continue
        for line, name, number in names_read_as_ids(raw.decode("utf-8", "replace")):
            diags.append(Diagnostic("E620", f"{name}: Remix reads the letters after mat_ as the number {number} and shows the same material for every name that begins that way",
                                    f"call it {material_prim(name[4:])} and change it wherever it is used (material:binding, references)", str(f), (line, 1, line, 1)))
    for f in binary:
        print(f"not checked, it is a binary file: {f} (save it as .usda to have it checked)", file=sys.stderr)
    read = len(files) - len(binary)
    if a.json:
        print(dumps_json(diags))
    elif diags:
        print(format_text(diags))
        print(f"{p}: {summary(diags)}")
    elif read:
        print(f"ok: {p} ({read} USD file{'s' if read != 1 else ''}, no material name that Remix misreads)")
    if not diags and not read:
        raise RecipeErrors([Diagnostic("E100", f"{p}: no USD text to check", "give a .usda file or a folder with some")])
    return EXIT_RECIPE if diags else EXIT_OK


def cmd_compile(a) -> int:
    from patina.lang import ir as irmod

    doc, h, warnings = load(a.file)
    if warnings:
        print(format_text(warnings), file=sys.stderr)
    if a.canonical:
        sys.stdout.write(irmod.canonical(doc).decode("utf-8") + "\n")
    else:
        print(irmod.dumps_pretty(doc))
    return EXIT_OK


def _default_png(recipe: str, name: str) -> Path:
    p = Path(recipe)
    safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in name)
    return p.with_name(f"{p.stem}.{safe}.png")


def cmd_render_all(a, doc, warnings) -> int:
    """Every material channel to <stem>.<channel>.png (in -o DIR if given), with the stack summary."""
    if not doc.get("outputs"):
        raise RecipeErrors([Diagnostic("E209", "the recipe has no material(...) to render with --all",
                                       "add material(base=..., layers=[...]), or render one value with --output NAME",
                                       a.file)])
    _set_device(a.device)
    t0 = time.perf_counter()
    res = _evaluate(doc, list(doc["outputs"]), a.size, a.profile)
    t1 = time.perf_counter()
    outdir = Path(a.o) if a.o else None
    paths = []
    for ch, ref in doc["outputs"].items():
        path = (outdir / _default_png(a.file, ch).name) if outdir else _default_png(a.file, ch)
        _save(to_image(res.fields[ch], _field_type(doc, ref)), path)
        paths.append(path)
    t2 = time.perf_counter()
    diags = _merged(warnings, res)
    if diags:
        print(format_text(diags), file=sys.stderr)
    for p in paths:
        print(f"wrote {p}")
    m = res.material
    if m:
        lo, hi = m["height_range"]
        print(f"height range {lo:.4g} .. {hi:.4g} height units; relief {m['relief']:g}, "
              f"depth {m['depth']:.4g} of the tile width; normal: tangent space, DirectX (Y down)")
        if m.get("base_on_top") is not None and m["layers"]:
            print(f"  base{'':<15}{'':<12} on top {m['base_on_top']:6.2f}%")
        for L in m["layers"]:
            top = f"on top {L['on_top']:6.2f}%  " if L.get("on_top") is not None else ""
            print(f"  layer {L['name']:<12} {L['mode']:<12} covers {L['coverage']:6.2f}%  {top}"
                  f"visible {L['visible']:6.2f}%  writes {', '.join(L['channels']) or 'nothing'}"
                  + ("  (small)" if L.get("small") else ""))
    print(f"{a.size}x{a.size} on {res.adapter}")
    if a.profile:
        print(f"evaluate {1000 * (t1 - t0):.1f} ms, readback+png {1000 * (t2 - t1):.1f} ms")
        _print_node_timings(res, doc)
    return EXIT_OK


def cmd_render(a) -> int:
    if a.file.endswith(".asset"):
        from patina.tex.atlas_cli import cmd_render_asset

        return cmd_render_asset(a)
    if a.size is None:
        a.size = 512
    doc, h, warnings = load(a.file)
    note = None
    if getattr(a, "all", False):
        if a.output is not None:
            raise RecipeErrors([Diagnostic("E213", "--all and --output cannot be used together",
                                           "drop one of them")])
        return cmd_render_all(a, doc, warnings)
    if a.output is not None:
        name = a.output
    elif doc.get("outputs"):
        name = "albedo" if "albedo" in doc["outputs"] else next(iter(doc["outputs"]))
    elif doc.get("names"):
        # no material(...) yet: render the recipe's last value
        name = list(doc["names"])[-1]
        note = f"no material(...) in the recipe: rendering its last value '{name}' (choose with --output NAME)"
    else:
        raise RecipeErrors([Diagnostic("E209", "the recipe has no material(...) and no named value to render",
                                       "assign a value to a name (x = perlin()) or add material(...)", a.file)])
    ref = resolve(doc, name)
    _set_device(a.device)
    t0 = time.perf_counter()
    res = _evaluate(doc, [ref], a.size, a.profile)
    t1 = time.perf_counter()
    arr = res.fields[ref]
    out = Path(a.o) if a.o else _default_png(a.file, name)
    _save(to_image(arr, res.types.get(ref) or _field_type(doc, ref)), out)
    t2 = time.perf_counter()
    diags = _merged(warnings, res)
    if diags:
        print(format_text(diags), file=sys.stderr)
    if note:
        print(note)
    print(f"wrote {out} ({a.size}x{a.size}, {name} = {ref}) on {res.adapter}")
    if a.profile:
        print(f"evaluate {1000 * (t1 - t0):.1f} ms, readback+png {1000 * (t2 - t1):.1f} ms")
        _print_node_timings(res, doc)
    return EXIT_OK


def _labelled_timings(timings: dict | None, doc: dict) -> dict:
    """Per-node timings with the layer stack's expanded ids (``n63:ao``) named by their layer or
    material (``material:ao``, ``layer:rust:height_blend``)."""
    from patina.core.stack import timing_label

    return {(timing_label(k, doc) or k): v for k, v in (timings or {}).items()}


def _print_node_timings(res, doc: dict) -> None:
    types = {n["id"]: n["type"] for n in doc["nodes"]}
    for k, v in _labelled_timings(res.timings, doc).items():
        label = f"{k} {types[k]}" if k in types else k
        print(f"  {label}: {v:.3f} ms" if isinstance(v, float) else f"  {label}: {v}")


def _inspect_ref(doc: dict, name: str) -> str:
    """A name from the inspect command line -> what to ask the evaluator for."""
    from patina.preview.material import LayerRefError, check_stack_target, is_stack_target

    if is_stack_target(name):
        try:
            return check_stack_target(doc, name)
        except LayerRefError as e:
            raise RecipeErrors([e.diag]) from None
    return resolve(doc, name)


def inspect_values(a):
    """`patina inspect` without printing: evaluate a.names of a.file at a.size, write one PNG each
    (into a.o, else next to the recipe). Returns (items, diagnostics, ir hash, adapter, arrays by name).
    Shared with the MCP server's `inspect` and single-channel `render`."""
    from patina.preview.stats import field_stats, histogram

    doc, h, warnings = load(a.file)
    refs = {n: _inspect_ref(doc, n) for n in expand_context_names(doc, a.names)}
    _set_device(a.device)
    res = _evaluate(doc, list(dict.fromkeys(refs.values())), a.size, False)
    outdir = Path(a.o) if a.o else None
    diags = _merged(warnings, res)
    items, arrays = [], {}
    for n, ref in refs.items():
        arr = res.fields[ref]
        ftype = res.types.get(ref) or _field_type(doc, ref)
        path = (outdir / _default_png(a.file, n).name) if outdir else _default_png(a.file, n)
        _save(to_image(arr, ftype), path)
        raw_height = n.endswith(".height") and n != "height"  # stack heights are in raw units
        st = field_stats(arr, ftype, unit_range=False if raw_height else None)
        item = {"name": n, "ref": ref, "type": st["type"], "image": str(path), "stats": st}
        if arr.dtype.kind == "f" and arr.ndim == 2:
            item["histogram_0_1"] = histogram(arr)
        items.append(item)
        arrays[n] = arr
    return items, diags, h, res.adapter, arrays


def cmd_inspect(a) -> int:
    items, diags, h, adapter, arrays = inspect_values(a)
    if diags and not a.json:
        print(format_text(diags), file=sys.stderr)
    if not a.json:
        for item in items:
            print(stats_line(f"{item['name']} ({item['ref']})", arrays[item["name"]]))
            print(f"  type: {item['type']}")
            print(f"  image: {item['image']}")
    if a.json:
        print(json.dumps({"ok": True, "ir_hash": h, "size": a.size, "device": adapter,
                          "items": items, "diagnostics": [d.to_json() for d in diags]},
                         indent=2, ensure_ascii=False))
    else:
        print(f"{a.size}x{a.size} on {adapter}")
    return EXIT_OK


# --------------------------------------------------------------------------- stats (numbers only)

STATS_ABOVE = (0.05, 0.5, 0.95)
STATS_PCT = (1, 5, 50, 95, 99)


def _stat_component(c: np.ndarray, above) -> dict:
    c = np.asarray(c, np.float64).ravel()
    ps = np.percentile(c, STATS_PCT)
    d = {"min": float(c.min()), "max": float(c.max()), "mean": float(c.mean())}
    d.update({f"p{q}": float(v) for q, v in zip(STATS_PCT, ps)})
    d["above"] = {f"{t:g}": round(100.0 * float(np.mean(c > t)), 3) for t in above}
    d["outside_0_1_pct"] = round(100.0 * float(np.mean((c < 0) | (c > 1))), 3)
    return d


def field_numbers(arr: np.ndarray, ftype: str | None, above=STATS_ABOVE) -> dict:
    """Numbers of one field for `patina stats`: per component min/max/mean, percentiles 1/5/50/95/99,
    the share above each threshold (percent) and the share outside 0..1; ids: count and share of 0."""
    a = np.asarray(arr)
    if a.dtype.kind == "u":
        srt = np.sort(a, axis=None)
        n_ids = int(srt.size and 1 + np.count_nonzero(srt[1:] != srt[:-1]))
        return {"type": "Id", "distinct_ids": n_ids, "zero_pct": round(100 * float(np.mean(a == 0)), 3)}
    ftype = ftype or ("Gray" if a.ndim == 2 else "Color")
    a = np.where(np.isfinite(a), a, 0.0)
    if a.ndim == 2:
        comps = {"": _stat_component(a, above)}
    else:
        names = {"Color": "rgb", "Vec2": "xy", "Vec3": "xyz"}.get(ftype, "rgb")
        comps = {n: _stat_component(a[..., i], above) for i, n in enumerate(names) if i < a.shape[-1]}
    return {"type": ftype, "components": comps}


def stats_values(a):
    """`patina stats` without printing: numbers of a.names (none: the material channels) and, for a
    material, the layer coverage. No image is written. Returns a JSON-ready dict."""
    doc, h, warnings = load(a.file)
    names = list(a.names or [])
    is_mat = bool(doc.get("outputs"))
    if not names:
        if not is_mat:
            raise RecipeErrors([Diagnostic("E209", "the recipe has no material(...): name the values to measure",
                                           "patina stats FILE NAME... (recipe variables, name.output)", a.file)])
        names = [c for c in ("albedo", "roughness", "metallic", "height") if c in doc["outputs"]]
    refs = {n: _inspect_ref(doc, n) for n in expand_context_names(doc, names)}
    req = list(dict.fromkeys(refs.values()))
    if is_mat and not any(r in doc["outputs"] for r in refs):
        req.append("roughness" if "roughness" in doc["outputs"] else next(iter(doc["outputs"])))
    _set_device(a.device)
    t0 = time.perf_counter()
    res = _evaluate(doc, req, a.size, False)
    ms = (time.perf_counter() - t0) * 1e3
    above = tuple(a.above) if getattr(a, "above", None) else STATS_ABOVE
    items = []
    shown: list[str] = []          # thin-stroke notes, each shown once (under the first value it affects)
    for n, ref in refs.items():
        arr = res.fields[ref]
        ftype = res.types.get(ref) or _field_type(doc, ref)
        rec = {"name": n, "ref": ref, **field_numbers(arr, ftype, above)}
        if not ref.startswith(("layer:", "base.")) and ref.partition(".")[0] in {x["id"] for x in doc["nodes"]}:
            from patina.core.explain import fracture_lines, thin_strokes

            notes = [x for x in thin_strokes(doc, ref, a.size) + fracture_lines(doc, ref) if x not in shown]
            if notes:
                rec["notes"] = notes
                shown += notes
        if "@" in n.partition(".")[0]:
            var, _, lname = n.partition(".")[0].partition("@")
            rec["context"] = (f"'{var}' as computed inside layer '{lname}' (it reads below or an earlier layer, "
                              f"so each layer that uses it has its own value)")
        if n.endswith(".height") and n != "height":
            rec["unit"] = "raw height units"
        items.append(rec)
    m = res.material or {}
    layers = []
    if m.get("layers"):
        if m.get("base_on_top") is not None:
            layers.append({"name": "base", "on_top": m["base_on_top"]})
        layers += [{k: L[k] for k in ("name", "mode", "coverage", "over_half", "on_top", "visible", "mask_mean",
                                      "small") if L.get(k) is not None} for L in m["layers"]]
    _spots_of_small_layers(doc, layers, a.size)
    notes = _layer_colours_and_dark(doc, layers, a.size) if (is_mat and not a.names and m.get("layers")) else []
    diags = _point_to_notes(_merged(warnings, res), shown)
    out = {"ok": True, "ir_hash": h, "size": a.size, "device": res.adapter, "items": items, "layers": layers,
           "evaluate_ms": round(ms, 1), "diagnostics": [d.to_json() for d in diags]}
    if notes:
        out["notes"] = notes
    if m:
        out["height_range"] = m.get("height_range")
        if m.get("tile_size"):
            from patina.core.explain import tile_dims

            w, hgt = tile_dims(m["tile_size"])
            out["tile_size"] = m["tile_size"]
            out["texel_mm"] = round(1000 * w / a.size, 4)
            if hgt != w:
                out["texel_mm_down"] = round(1000 * hgt / a.size, 4)
            out["depth_mm"] = round(1000 * w * m.get("depth", 0.0), 4)
    return out, diags


def _layer_colours_and_dark(doc: dict, layers: list[dict], size: int) -> list[str]:
    """Per layer the mean albedo where it is on top (``colour`` on each layer record):
    "too orange" could only be judged from the image), and the dark-albedo note. One extra evaluation;
    never raises."""
    from patina.core import explain as X

    names = [L["name"] for L in layers if L.get("name") != "base"]
    if not names or "albedo" not in (doc.get("outputs") or {}):
        return []
    try:
        refs = ["albedo"] + (["metallic"] if "metallic" in doc["outputs"] else []) + X.dark_refs(doc, names)
        vals = _fields(doc, list(dict.fromkeys(refs + X.colonies_cover_refs(doc))), size)
    except Exception:  # noqa: BLE001 - a nicety; stats stands without it
        return []
    notes = X.thin_stamp_notes(doc, size) + X.colonies_cover_notes(doc, vals)
    cols = X.layer_colours(names, vals["albedo"], vals)
    for L in layers:
        if L.get("name") in cols:
            hexc, share = cols[L["name"]]
            L["colour"] = hexc
            L["colour_share"] = share
    met = vals.get("metallic")
    if met is None:
        met = np.zeros(np.asarray(vals["albedo"]).shape[:2])
    note = X.dark_note(doc, names, vals["albedo"], met, vals)
    return notes + ([note["text"]] if note else [])


def _spots_of_small_layers(doc: dict, layers: list[dict], size: int) -> None:
    """Where small layers landed (five cones were never in the crop): for layers
    visible on at most SPOT_LAYER_MAX % of the tile, the patches of their alpha above half its peak,
    largest first, and a 1:1 crop around the largest. One extra evaluation; never raises."""
    from patina.core import explain as X

    small = [L for L in layers if L.get("name") != "base" and 0 < float(L.get("coverage") or 0)
             and float(L.get("on_top", L.get("coverage")) or 0) <= X.SPOT_LAYER_MAX][:X.SPOT_LAYERS]
    if not small:
        return
    try:
        refs = [f"layer:{L['name']}.alpha" for L in small]
        vals = _fields(doc, refs, size)
        for L, r in zip(small, refs):
            if r not in vals:
                continue
            n, spots = X.layer_spots(vals[r])
            if n > 0:
                L["spots"] = {"count": n, "largest": spots, "crop": list(X.crop_for(spots[0], size))}
    except Exception:  # noqa: BLE001 - a nicety; stats stands without it
        pass


def _note_head(note: str) -> str:
    """'fractures(width=0.0025) (5 mm on a 2 m tile) is 1.28 texels wide ...' -> the part before ' is '."""
    import re

    m = re.match(r"(.*?)(?: stamps)? (?:is|are) [0-9.]+ texels", note)
    return m.group(1) if m else note.split(" is ", 1)[0]


def _pointer(note: str) -> str:
    """The short form of a thin-stroke note, for a hint shown below the note itself."""
    import re

    m = re.search(r"\(([^()]*from \d+ px up)\)$", note)
    return f"{_note_head(note)} is too thin at this size" + (f", {m.group(1)}" if m else "") + " (see its note above)"


def _point_to_notes(diags: list[Diagnostic], shown: list[str]) -> list[Diagnostic]:
    """A warning hint that repeats a thin-stroke note already shown under a value points to it instead."""
    if not shown:
        return diags
    for d in diags:
        if d.hint:
            for note in shown:
                if note in d.hint:
                    d.hint = d.hint.replace(note, _pointer(note))
            if d.data and isinstance(d.data.get("causes"), list):
                d.data["causes"] = [_pointer(c) if c in shown else c for c in d.data["causes"]]
    return diags


def stats_text(rep: dict, diags) -> str:
    lines = []
    for it in rep["items"]:
        head = f"{it['name']} ({it['ref']}, {it['type']}{', ' + it['unit'] if it.get('unit') else ''})"
        if it["type"] == "Id":
            lines.append(f"{head}: {it['distinct_ids']} distinct ids, id 0 on {it['zero_pct']:.2f}%")
            continue
        lines.append(head + ":")
        if it.get("context"):
            lines.append(f"  {it['context']}")
        for note in it.get("notes") or []:
            lines.append(f"  note: {note}")
        for k, c in it["components"].items():
            pre = f"{k}: " if k else ""
            above = "  ".join(f">{t} {v:.2f}%" for t, v in c["above"].items())
            lines.append(f"  {pre}min {c['min']:.4g}  max {c['max']:.4g}  mean {c['mean']:.4g}  "
                         f"p1 {c['p1']:.4g}  p5 {c['p5']:.4g}  p50 {c['p50']:.4g}  p95 {c['p95']:.4g}  "
                         f"p99 {c['p99']:.4g}")
            lines.append(f"  {' ' * len(pre)}share above: {above}"
                         + (f"  outside 0..1: {c['outside_0_1_pct']:.2f}%" if c["outside_0_1_pct"] else ""))
    if rep.get("height_range"):
        lo, hi = rep["height_range"]
        lines.append(f"material height: raw {lo:.4g}..{hi:.4g} height units")
    if rep.get("tile_size"):
        from patina.preview.sheet import tile_line

        lines.append(tile_line(rep["tile_size"], rep["size"], rep["depth_mm"] / 1000 / (rep["texel_mm"] / 1000 * rep["size"])))
    if rep["layers"]:
        lines.append("layers (share of the tile; covers = mean strength, so a mask of 0.5 everywhere covers 50%; "
                     "over half = where it is above 0.5; on top = nothing later covers it; colour = mean albedo "
                     "where it is the top layer over half, sRGB):")
        for L in rep["layers"]:
            if L["name"] == "base" and "coverage" not in L:
                pad = " " * 20 if any("over_half" in x for x in rep["layers"]) else ""
                lines.append(f"  {'base':<14} {'':<12} {'':<16} {pad}on top {L['on_top']:7.3f}%"
                             + (f"  colour {L['colour']}" if L.get("colour") else ""))
                continue
            top = f"on top {L['on_top']:7.3f}%" if "on_top" in L else ""
            half = f"over half {L['over_half']:7.3f}%  " if "over_half" in L else ""
            lines.append(f"  {L['name']:<14} {L['mode']:<12} covers {L['coverage']:7.3f}%  {half}{top}"
                         + (f"  colour {L['colour']}" if L.get("colour") else "")
                         + ("  (small)" if L.get("small") else ""))
            if L.get("spots"):
                sp = L["spots"]
                where = ", ".join(f"({s['x']}, {s['y']})" for s in sp["largest"][:5])
                n2, cx, cy, cw = sp["crop"]
                lines.append(f"  {'':<14} {sp['count']} spot{'s' if sp['count'] != 1 else ''} (alpha above half "
                             f"its peak), largest centred at {where} (texels of {rep['size']}); 1:1 look at the "
                             f"largest: sheet --size {n2} --crop {cx},{cy},{cw}")
    for note in rep.get("notes") or []:
        lines.append(f"note: {note}")
    if diags:
        lines.append(format_text(diags))
    lines.append(f"{rep['size']}x{rep['size']} on {rep['device']}, evaluate {rep['evaluate_ms']:.0f} ms, no image written")
    return "\n".join(lines)


def cmd_stats(a) -> int:
    if str(a.file).endswith(".asset"):            # an asset's atlas material (patina.tex.atlas_cli)
        from patina.tex.atlas_cli import cmd_stats_asset

        return cmd_stats_asset(a)
    if getattr(a, "parts", None) or getattr(a, "materials", None):
        raise RecipeErrors([Diagnostic("E213", "--parts and --materials are for an .asset",
                                       "a tiling material has no parts or material slots", a.file)])
    rep, diags = stats_values(a)
    if a.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        print(stats_text(rep, diags))
    return EXIT_OK


def _thresholds(v: str) -> list[float]:
    try:
        out = [float(x) for x in v.split(",") if x.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError("thresholds are numbers separated by commas, e.g. 0.1,0.5") from None
    if not out or len(out) > 8:
        raise argparse.ArgumentTypeError("give 1 to 8 thresholds")
    return out


# --------------------------------------------------------------------------- units

UNITS = {"mm": 0.001, "cm": 0.01, "m": 1.0}


def parse_length(text: str) -> float:
    """'5mm', '2.5 cm', '0.3m' -> metres."""
    import re

    m = re.fullmatch(r"\s*([0-9]*\.?[0-9]+(?:e-?[0-9]+)?)\s*(mm|cm|m)\s*", text or "")
    if not m:
        raise ValueError(f"'{text}' is not a length like 5mm, 2cm or 0.3m")
    return float(m.group(1)) * UNITS[m.group(2)]


def _tile_arg(s: str):
    """--tile 2 or --tile 2,2.5 (also 2x2.5)."""
    parts = [x for x in s.replace("x", ",").split(",") if x.strip()]
    if len(parts) not in (1, 2):
        raise argparse.ArgumentTypeError("give metres across, or ACROSS,DOWN like 2,2.5")
    try:
        v = [float(x) for x in parts]
    except ValueError:
        raise argparse.ArgumentTypeError("give metres across, or ACROSS,DOWN like 2,2.5") from None
    if any(not 0.001 <= x <= 1000 for x in v):
        raise argparse.ArgumentTypeError("tile sizes are 0.001 to 1000 metres")
    return v[0] if len(v) == 1 or v[0] == v[1] else (v[0], v[1])


def units_table(tile, lengths: list[float], size: int = 512) -> list[dict]:
    """Real sizes on a tile ``tile`` metres across (or (across, down)) -> the recipe's numbers. Lengths
    across are fractions of the tile width; with a non-square tile the ``*_down`` fields give the same
    length measured down (a fraction of the height)."""
    from patina.core.explain import tile_dims

    w, h = tile_dims(tile)
    rows = []
    for L in lengths:
        frac = L / w
        r = {"metres": L, "fraction": frac, "texels": frac * size, "texels_2048": frac * 2048,
             "scatter_size": frac / 2, "repeats": max(1, round(w / L)), "size": size}
        if h != w:
            r.update({"fraction_down": L / h, "texels_down": L / h * size, "repeats_down": max(1, round(h / L))})
        rows.append(r)
    return rows


def units_text(tile, rows: list[dict]) -> str:
    from patina.core.explain import tile_dims
    from patina.preview.sheet import mm

    w, h = tile_dims(tile)
    if h == w:
        lines = [f"tile {mm(w)} across; lengths are fractions of the tile width"]
    else:
        lines = [f"tile {mm(w)} across x {mm(h)} down; lengths across are fractions of the width, lengths "
                 f"down (run lengths, heights of bands, gradients) fractions of the height"]
    for r in rows:
        rep = r["repeats"]
        caps = [n for n, c in (("fbm", 64), ("tiles/waves", 64), ("perlin", 256), ("value_noise", 512),
                               ("worley scale", 1024)) if rep > c]
        lines.append(
            f"{mm(r['metres'])}: width/gap/sigma/radius {r['fraction']:.5g} "
            f"({r['texels']:.3g} texels at {r['size']} px, {r['texels_2048']:.3g} at 2048); "
            f"scatter size (a radius) {r['scatter_size']:.5g} for stamps {mm(r['metres'])} across; "
            f"something every {mm(r['metres'])}: freq/count/scale {rep}"
            + (f" (over the cap of {', '.join(caps)})" if caps else ""))
        if "fraction_down" in r:
            lines.append(f"  down: {r['fraction_down']:.5g} of the height ({r['texels_down']:.3g} texels at "
                         f"{r['size']} px); something every {mm(r['metres'])} down: count {r['repeats_down']}")
        if r["texels"] < 1:
            lines.append(f"  under one texel at {r['size']} px: it renders faint (W210 names it)")
    return "\n".join(lines)


def cmd_units(a) -> int:
    vals = list(a.values)
    tile = a.tile
    if vals and not vals[0][:1].isdigit() and not vals[0].startswith("."):
        doc, _, _ = load(vals.pop(0))
        from patina.core.explain import tile_dims_of

        tile = tile or tile_dims_of(doc)
        if isinstance(tile, tuple) and tile[0] == tile[1]:
            tile = tile[0]
        if not tile:
            raise RecipeErrors([Diagnostic("E203", "the recipe sets no tile_size",
                                           "add material(..., tile_size=2.0) (metres), or pass --tile 2.0")])
    if not tile:
        raise RecipeErrors([Diagnostic("E203", "how large is the tile?",
                                       "pass --tile METRES (e.g. --tile 2.0), or a recipe with material(tile_size=...)")])
    if not vals:
        raise RecipeErrors([Diagnostic("E203", "no lengths given", "for example: patina units --tile 2 5mm 3cm 0.2m")])
    try:
        lengths = [parse_length(v) for v in vals]
    except ValueError as e:
        raise RecipeErrors([Diagnostic("E205", str(e), "write a number and mm, cm or m, e.g. 5mm")]) from None
    rows = units_table(tile, lengths, a.size)
    if a.json:
        print(json.dumps({"tile_size": tile, "rows": rows}, indent=2))
    else:
        print(units_text(tile, rows))
    return EXIT_OK


# --------------------------------------------------------------------------- sheet


def _preview_of(path: str, a, role: str = "patina"):
    """Recipe -> (PreviewMaterial, diagnostics as dicts, eval result, doc, evaluate ms)."""
    from patina.preview import material as M

    doc, h, warnings = load(path, role=role)
    chans = M.material_outputs(doc)
    mapping = {}
    for m in a.map or []:
        ch, eq, name = m.partition("=")
        if not eq or ch not in M.CHANNELS + ("opacity",):
            raise RecipeErrors([Diagnostic("E211", f"--map {m!r}: expected CHANNEL=NAME",
                                           "channels: " + ", ".join(M.CHANNELS), path)])
        mapping[ch] = resolve(doc, name)
    if mapping:
        refs = list(dict.fromkeys(mapping.values()))
    elif chans:
        refs = chans
    else:
        if a.output is not None:
            name = a.output
        elif doc.get("names"):
            name = list(doc["names"])[-1]
        else:
            raise RecipeErrors([Diagnostic("E209", "the recipe has no material(...) and no named value",
                                           "assign a value to a name or add material(...)", path)])
        refs = [resolve(doc, name)]
    if a.output is not None and (mapping or chans):
        raise RecipeErrors([Diagnostic("E213", "--output picks one value; this sheet shows a material",
                                       "leave out --output, or use `patina inspect`", path)])
    t0 = time.perf_counter()
    res = _evaluate(doc, refs, a.size, a.profile, int(getattr(a, "supersample", None) or 1))
    ms = (time.perf_counter() - t0) * 1e3
    if mapping:
        pm = M.from_channels({ch: res.fields[r] for ch, r in mapping.items()},
                             types={ch: res.types.get(r, "") for ch, r in mapping.items()},
                             relief=a.relief, name=Path(path).name)
    elif chans:
        pm = M.from_eval(doc, res, name=Path(path).name)
        looks = getattr(res, "looks", None)
        _layer_tops(doc, pm, a.size, looks)
        _dark_note(doc, pm, a.size, looks)
    else:
        pm = M.from_field(name, res.fields[refs[0]], res.types.get(refs[0]) or _field_type(doc, refs[0]))
        pm.strip, pm.atlas = doc.get("tile") == "x", doc.get("tile") == "none"
    diags = [d.to_json() for d in _merged(warnings, res)]
    return pm, diags, res, doc, ms


ONE_TO_ONE_SIZES = (128, 1024)


def sheet_width(a) -> int:
    """The sheet width: --width, or with --one-to-one the width whose panels are --size pixels."""
    from patina.preview import sheet as SH

    one = bool(getattr(a, "one_to_one", False))
    if not one:
        return a.width if a.width is not None else 1536
    if getattr(a, "width", None) is not None and a.width != SH.one_to_one_width(a.size):
        raise RecipeErrors([Diagnostic("E213", "--one-to-one sets the width itself; leave out --width",
                                       f"at --size {a.size} the 1:1 sheet is {SH.one_to_one_width(a.size)} px wide")])
    lo, hi = ONE_TO_ONE_SIZES
    if not lo <= a.size <= hi:
        raise RecipeErrors([Diagnostic("E213", f"--one-to-one works for --size {lo} to {hi}, not {a.size}",
                                       f"for a 1:1 look at {a.size} px use `patina inspect FILE albedo --size "
                                       f"{a.size}` (its PNG is one texel per pixel)")])
    return SH.one_to_one_width(a.size)


STRIP_SIZES = (128, 2048)


def _panel_args(a):
    """--panels / --crop -> (panel keys or None, crop (x, y, w, h) or None). Either one switches the sheet to
    a strip of 1:1 panels (--crop alone: rake_ul, albedo, roughness, height)."""
    from patina.preview import sheet as SH

    panels = getattr(a, "panels", None)
    crop = getattr(a, "crop", None)
    if panels is None and crop is None:
        return None, None
    if isinstance(panels, str):
        panels = [k.strip() for k in panels.split(",") if k.strip()]
    keys = list(panels) if panels else list(SH.CROP_PANELS)
    bad = [k for k in keys if k not in SH.PANEL_KEYS]
    if bad:
        from patina.lang.sig import suggest

        sug = suggest(bad[0], list(SH.PANEL_KEYS))
        raise RecipeErrors([Diagnostic("E213", f"unknown panel '{bad[0]}'",
                                       (f"did you mean '{sug[0]}'? " if sug else "") + "panels: "
                                       + ", ".join(SH.PANEL_KEYS))])
    if getattr(a, "width", None) is not None:
        raise RecipeErrors([Diagnostic("E213", "--panels and --crop set the width themselves; leave out --width",
                                       "each panel is --size pixels (1:1)")])
    lo, hi = STRIP_SIZES
    if not lo <= a.size <= hi:
        raise RecipeErrors([Diagnostic("E213", f"--panels and --crop work for --size {lo} to {hi}, not {a.size}",
                                       f"use `patina inspect FILE albedo --size {a.size}` for a 1:1 PNG of one value")])
    if crop is not None:
        if isinstance(crop, str):
            try:
                crop = [int(v) for v in crop.split(",")]
            except ValueError:
                crop = []
        crop = list(crop)
        if len(crop) == 3:
            crop.append(crop[2])
        if len(crop) != 4:
            raise RecipeErrors([Diagnostic("E213", "--crop takes X,Y,W or X,Y,W,H in texels",
                                           "for example --crop 256,256,256 (a 256 x 256 corner from texel 256, 256)")])
        crop = tuple(int(v) for v in crop)
    return keys, crop


def make_sheet(a, out: Path | None = None):
    """`patina sheet` without printing: render and write the sheet (or A/B sheet) of a.file.
    Returns (SheetResult, output path, JSON report). Shared with the MCP server's `render`."""
    from patina.preview import sheet as SH

    keys, crop = _panel_args(a)
    width = sheet_width(a) if keys is None else 0
    one = bool(getattr(a, "one_to_one", False)) or keys is not None
    _set_device(a.device)
    pm, diags, res, doc, ev_ms = _preview_of(a.file, a)
    ss = int(getattr(a, "supersample", None) or 1)
    title = a.file + (f" (supersampled x{ss})" if ss > 1 else "")
    if keys is not None and pm.kind != "material":
        raise RecipeErrors([Diagnostic("E213", "--panels and --crop work on a material sheet",
                                       "for one value at 1:1 use `patina inspect FILE NAME` (one texel per pixel)",
                                       a.file)])
    types = {n["id"]: n["type"] for n in doc["nodes"]}
    hdri = getattr(a, "hdri", None)
    if keys is not None:
        if a.against:
            raise RecipeErrors([Diagnostic("E213", "--panels and --crop do not work with --against",
                                           "crop each recipe on its own, or use the A/B sheet")])
        try:
            sr = SH.render_sheet(pm, title=title, adapter=res.adapter, diags=diags, timings={"evaluate": ev_ms},
                                 panels=keys, crop=crop, hdri=hdri)
        except ValueError as e:
            raise RecipeErrors([Diagnostic("E213", str(e), "panels: " + ", ".join(SH.PANEL_KEYS)
                                           + "; --crop X,Y,W[,H] in texels")]) from None
    elif a.against:
        pb, diags_b, _, _, ev_b = _preview_of(a.against, a, role="--against (MCP against=)")
        sr = SH.render_ab(pm, pb, width=width, title_a=title, title_b=a.against, adapter=res.adapter,
                          diags_a=diags, diags_b=diags_b,
                          timings={"evaluate A": ev_ms, "evaluate B": ev_b}, profile=a.profile,
                          one_to_one=one, hdri=hdri)
    else:
        sr = SH.render_sheet(pm, width=width, title=title, adapter=res.adapter, diags=diags,
                             timings={"evaluate": ev_ms}, node_timings=_labelled_timings(res.timings, doc),
                             node_types=types,
                             profile=a.profile, one_to_one=one, hdri=hdri)
    p = Path(a.file)
    if out is None:
        suffix = "ab" if a.against else ("crop" if crop is not None else ("panels" if keys is not None else "sheet"))
        out = Path(a.o) if a.o else p.with_name(f"{p.stem}.{suffix}.png")
    t0 = time.perf_counter()
    _save(sr.image, out)
    png_ms = (time.perf_counter() - t0) * 1e3
    rep = dict(sr.report)
    rep["timings_ms"]["png"] = round(png_ms, 3)
    if getattr(a, "video", False):
        if pm.kind != "material":
            raise RecipeErrors([Diagnostic("E213", "--video works on a material(...) recipe",
                                           "add material(...) or pass --map CHANNEL=NAME", a.file)])
        from patina.preview.video import VideoError, render_videos

        try:
            vres = render_videos(
                pm, out.parent, mode="both",
                px=int(getattr(a, "video_px", 512) or 512),
                frames=int(getattr(a, "frames", 240) or 240),
                fps=int(getattr(a, "fps", 30) or 30),
                stem=p.stem, hdri=hdri,
            )
        except (ValueError, VideoError) as e:
            raise RecipeErrors([Diagnostic("E502", str(e), "check ffmpeg and video options", a.file)]) from None
        rep["videos"] = vres.files
        rep["timings_ms"]["video"] = round(vres.render_ms, 3)
    return sr, out, rep


def cmd_shape(a) -> int:
    from patina.shape.cli import cmd_shape as run

    return run(a)


def cmd_sheet(a) -> int:
    if a.file.endswith(".py"):                    # a shape: Python with a build() (patina.shape)
        from patina.shape.cli import cmd_sheet as run

        return run(a)
    if a.file.endswith(".asset"):
        from patina.mesh.cli_mesh import cmd_sheet_asset

        return cmd_sheet_asset(a)
    if a.size is None:
        a.size = 1024 if a.mode == "relief" else 512
    if a.mode == "relief":
        return _relief(a)
    sr, out, rep = make_sheet(a)
    png_ms = rep["timings_ms"]["png"]
    if a.json:
        print(json.dumps({"ok": True, "image": str(out), **rep}, indent=2, ensure_ascii=False))
    else:
        print(sr.text)
        print(f"wrote {out} ({sr.image.width} x {sr.image.height}); png {png_ms:.1f} ms")
        for m, vpath in (rep.get("videos") or {}).items():
            print(f"wrote {vpath} ({m} video)")
    return EXIT_OK


def _relief(a) -> int:
    from patina.preview.relief import picture

    _set_device(a.device)
    pm, diags, _, _, _ = _preview_of(a.file, a)
    if pm.kind != "material":
        raise RecipeErrors([Diagnostic("E213", "--mode relief shows a material", "end the recipe with material(...), or pass --map CHANNEL=NAME", a.file)])
    if a.against or a.panels or a.video or a.one_to_one:
        raise RecipeErrors([Diagnostic("E213", "--mode relief does not work with --against, --panels, --one-to-one or --video", "it takes --size and --crop X,Y,W", a.file)])
    crop = None
    if a.crop:
        v = _numbers(a.crop, "--crop")
        if len(v) not in (3, 4) or any(x != int(x) for x in v) or not (0 <= v[0] < pm.size and 0 <= v[1] < pm.size and 16 <= v[2] <= pm.size) or len(set(v[2:])) > 1:
            raise RecipeErrors([Diagnostic("E213", f"--crop {a.crop} with --mode relief: a square X,Y,W in texels of the {pm.size} px texture, at least 16 wide", "e.g. --crop 256,256,256", a.file)])
        crop = tuple(int(x) for x in v[:3])
    im, text, numbers = picture(pm, crop)
    p = Path(a.file)
    out = Path(a.o) if a.o else p.with_name(f"{p.stem}.relief.png")
    _save(im, out)
    if a.json:
        print(json.dumps({"ok": True, "image": str(out), **numbers, "diagnostics": [d.to_json() for d in diags]}, indent=2, ensure_ascii=False))
    else:
        if diags:
            print(format_text(diags))
        print("\n".join(text))
        print(f"wrote {out} ({im.width} x {im.height})")
    return EXIT_OK


def cmd_analyze(a) -> int:
    from patina.preview import analyze as AN
    from patina.tex.scan import scan_root as _scan_root

    p = Path(a.file)
    if not p.is_file():
        raise RecipeErrors([Diagnostic("E100", f"{p}: file not found", "pass a reference image path", str(p))])
    sroot = None if a.no_scans else _scan_root()
    report, viz = AN.analyze_image(p, scan_root=sroot, k_colors=a.colors)
    out = Path(a.o) if a.o else p.with_name(f"{p.stem}.deconstruct.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet = AN.build_deconstruct_sheet(report, viz, panel_px=a.px)
    sheet.save(out)
    report["sheet"] = str(out)
    if a.json:
        print(json.dumps({"ok": True, **report}, indent=2, ensure_ascii=False))
    else:
        print(AN.format_report(report))
        print(f"wrote {out} ({sheet.width} x {sheet.height})")
    return EXIT_OK


def cmd_realism(a) -> int:
    from patina.preview import realism as RL
    from patina.preview.surface import UnknownKind

    doc, _, _ = load(a.file, require_material=True)
    try:
        rep, viz = RL.check_document(doc, a.reference, like=a.like, size=a.size, kind=a.kind, supersample=a.supersample)
    except FileNotFoundError as e:
        raise RecipeErrors([Diagnostic("E100", str(e), "pass a reference image or a scan folder", a.reference)]) from None
    except UnknownKind as e:
        raise RecipeErrors([Diagnostic("E205", str(e))]) from None
    out = Path(a.o) if a.o else Path(f"{a.file}.realism.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    RL.build_sheet(rep, viz).save(out)
    rep["sheet"] = str(out)
    print(json.dumps(rep, indent=2, ensure_ascii=False) if a.json else f"{RL.text(rep)}\nwrote {out}")
    return EXIT_OK if rep["ok"] else EXIT_RECIPE


def part_names(text: str | None) -> dict | None:
    """'brick,mortar' -> what the higher and the lower part are called."""
    if not text:
        return None
    w = [x.strip() for x in text.split(",")]
    if len(w) != 2 or not all(w):
        raise RecipeErrors([Diagnostic("E205", f"names {text!r}: two names are needed", "the part that stands higher first, for example brick,mortar")])
    return {"high": w[0], "low": w[1]}


def cmd_study(a) -> int:
    from patina.preview import study_report as SR
    from patina.tex.scan import ScanError

    names, subject = part_names(a.names), Path(a.subject)
    for p in (subject, *([Path(a.reference)] if a.reference else [])):
        if not p.exists():
            raise RecipeErrors([Diagnostic("E100", f"{p}: not found", "pass a recipe (.pat) or a scan folder", str(p))])
    if a.reference and not Path(a.reference).is_dir():
        raise RecipeErrors([Diagnostic("E205", f"{a.reference}: a study needs height and roughness as well as colour",
                                       "pass a scan folder with its maps; for a single picture there is `patina realism` and `patina analyze`")])
    try:
        rep, viz = SR.run(subject, a.reference, size=a.size, names=names, load=lambda p: load(str(p), require_material=True)[0])
    except ScanError as e:
        raise RecipeErrors([Diagnostic(e.code, str(e), getattr(e, "hint", None))]) from None
    out = Path(a.o) if a.o else Path(f"{subject.resolve().name}.study.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    SR.build_sheet(rep, viz, top=a.top).save(out)
    rep["sheet"] = str(out)
    print(json.dumps(rep, indent=2, ensure_ascii=False) if a.json else f"{SR.text(rep, a.top)}\nwrote {out}")
    return EXIT_OK


def cmd_measure(a) -> int:
    _measure(a)
    return EXIT_OK


def _measure(a):
    """Measures, writes the file and its picture, prints the report; returns what was found."""
    from patina.preview import measure as M

    shares, pair = {}, lambda v, what: _numbers(v, what)
    for one in a.share or []:
        name, _, hexes = one.partition("=")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", name) or not re.fullmatch(r"#[0-9a-fA-F]{6}(,#[0-9a-fA-F]{6})*", hexes):
            raise RecipeErrors([Diagnostic("E205", f"--share {one}: write NAME=#rrggbb", "e.g. --share paint=#e0a020 or --share rust=#6b3a20,#8a4a28")])
        shares[name] = hexes
    for v in (a.pieces, re.sub(r"^bricks(,|$)", "", a.rows or "")):
        if v and v not in ("light", "dark") and not re.fullmatch(r"#[0-9a-fA-F]{6}(,#[0-9a-fA-F]{6})*", v):
            raise RecipeErrors([Diagnostic("E205", f"joints '{v}': write light, dark or the colour of the joints", "e.g. --pieces light, --rows \"#b0a890\"; for walls --rows bricks finds them by itself")])
    seeds = [tuple(pair(p, "--seeds")) for p in (a.seeds or "").split()]
    if any(len(p) != 2 for p in seeds):
        raise RecipeErrors([Diagnostic("E205", "--seeds takes x,y pairs with blanks between them", 'e.g. --seeds "12,20 60,18 100,25"')])
    src = Path(a.file)
    if not src.is_file():
        raise RecipeErrors([Diagnostic("E100", f"no such file: {src}", None)])
    out = Path(a.o) if a.o else src.with_name(src.stem + ".measured.pat")
    if out.suffix != ".pat":
        out = out.with_name(out.name + ".pat")
    area = pair(a.area, "--area") if a.area else None
    if area is not None and (len(area) != 4 or area[2] <= area[0] or area[3] <= area[1]):
        raise RecipeErrors([Diagnostic("E205", f"--area {a.area}: write x0,y0,x1,y1, the top-left and the bottom-right corner", "e.g. --area 0,8,128,128")])
    without = [pair(p, "--without") for p in (a.without or "").split()]
    if any(len(p) != 4 or p[2] <= p[0] or p[3] <= p[1] for p in without):
        raise RecipeErrors([Diagnostic("E205", f"--without {a.without}: write x0,y0,x1,y1 for each thing, with blanks between them", 'e.g. --without "30,6,84,22 92,6,146,22"')])
    m = M.measure(src, area=area, without=without, uncut=a.uncut, upright=a.upright, wrap=a.wrap, cells=a.cells, shares=shares, pieces=a.pieces, rows=a.rows, joint=a.joint, seeds=seeds, spots=a.spots,
                  radius=tuple(pair(a.radius, "--radius")) if a.radius else None, lines=a.lines, line_width=a.line_width, colours=a.colours, marks=a.marks, level=a.level)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(M.recipe_text(m, _measure_words(a)), encoding="utf-8")
    look = out.with_suffix(".png")
    M.picture(m).save(look, compress_level=1)
    if a.json:
        print(json.dumps({"ok": True, "file": str(out), "picture": str(look), "cells": m.cells, "colours": m.colours, "pieces": len(m.pieces),
                          "guessed": sum(p.guess for p in m.pieces), "spots": len(m.spots), "lines": len(m.lines), "notes": m.notes}, indent=2))
    else:
        print(M.report(m, str(out)))
        print(f"LOOK at {look}: everything that was found is drawn on the original. Wrong? Run it again with other settings; the file is written anew.")
    return m


def _measure_words(a) -> str:
    """The options of a measurement as they are typed."""
    import shlex

    out = []
    plain = vars(build_parser().parse_args(["measure", "x"]))
    for k in ("wrap", "cells", "pieces", "rows", "uncut", "upright", "joint", "seeds", "without", "area", "spots", "radius", "lines", "line_width", "marks", "level", "share", "colours"):
        v = getattr(a, k)
        if v != plain[k]:
            for one in v if isinstance(v, list) else [v]:
                out.append(f"--{k.replace('_', '-')}" + ("" if one is True else " " + shlex.quote(str(one))))
    return " ".join(out)


def cmd_start(a) -> int:
    from patina.start import match_level, own_things, starts

    known = starts()
    if not a.name:
        for s in known.values():
            print(f"{s.name:18s} {s.about}")
        print("patina start NAME ORIGINAL.png -o FOLDER writes a recipe with the places, colours and wear of the original, and the first picture")
        return EXIT_OK
    if a.name not in known:
        raise RecipeErrors([Diagnostic("E100", f"no start called '{a.name}'", "there are: " + ", ".join(known))])
    s, out = known[a.name], Path(a.o)
    if not a.original:
        raise RecipeErrors([Diagnostic("E100", f"'{a.name}' needs a picture of the original to measure", f"patina start {a.name} ORIGINAL.png -o FOLDER; without a picture: patina describe, or for a worn shape patina shape painted --new FILE.pat")])
    if (way := next((q for q in (out, *out.parents) if q.exists()), out)).is_file():
        raise RecipeErrors([Diagnostic("E100", f"{way} is a file, not a folder", "give another folder with -o")])
    recipe = out / "recipe.pat"
    if recipe.exists() and not a.force:
        raise RecipeErrors([Diagnostic("E100", f"{recipe} exists already", "give another folder with -o, or --force to write it anew (the old recipe is lost)")])
    src = Path(a.original)
    if not src.is_file():
        raise RecipeErrors([Diagnostic("E100", f"no such file: {src}", None)])
    out.mkdir(parents=True, exist_ok=True)
    parse = lambda options: build_parser().parse_args(["measure", str(src), "-o", str(out / "original.measured.pat"), *options])
    args, plain = parse(s.measure.split()), vars(parse([]))
    for k, v in vars(a).items():                                                  # what the user gives counts more than the start's own settings
        if k in plain and k not in ("file", "o", "fn", "json", "cmd", "command") and v != plain[k]:
            setattr(args, k, f"bricks,{v}" if k == "rows" and args.rows == "bricks" and not v.startswith("bricks") else v)
    if args.rows and not args.rows.startswith("bricks") and not args.upright and "m_turns" in s.recipe(""):
        from patina.preview.measure import upright_boards

        args.upright = upright_boards(src, args.rows, args.joint, args.wrap)
    _remember_original(recipe, src)
    found = _measure(args)
    recipe.with_suffix(".compare.png").unlink(missing_ok=True)                    # it remembers what was advised about the old recipe
    from patina.preview.measure import doubtful, repeats

    recipe.write_text(s.recipe("original.measured.pat", repeats(src) if args.wrap == "auto" else args.wrap), encoding="utf-8")
    without = [_numbers(p, "--without") for p in (args.without or "").split()]
    match_level(recipe, src, without=without, area=_numbers(args.area, "--area") if args.area else None)
    print(f"\nwrote {recipe}. Turn these first:")
    for c in s.change:
        print("  " + c)
    if without:
        from PIL import Image

        with Image.open(src) as im:
            print(own_things(without, im.width))
    print(f"To measure again with other options: patina measure {src} -o {out / 'original.measured.pat'} {_measure_words(args)}\n")
    done = cmd_compare(build_parser().parse_args(["compare", str(recipe), str(src), "--size", str(a.size)]))
    if found.pieces and args.rows and (doubt := doubtful(found.pieces, args.rows)):          # last, so that it is not lost: the numbers above can fit all the same
        print(f"BEFORE THAT: {doubt}")
    return done


def _remember_original(recipe: Path, original: Path) -> None:
    """For the page of ``patina gui``: it can then show the two beside each other without being asked."""
    from patina.gui.history import History

    if original.suffix.lower() != ".pat":
        History(recipe.absolute()).remember(original=str(original.absolute()))


def cmd_compare(a) -> int:
    from patina.lang import compile_file
    from patina.preview.beside import compare

    p = Path(a.file)
    src = Path(a.original)
    if not src.is_file():
        raise RecipeErrors([Diagnostic("E100", f"no such file: {src}", "patina compare RECIPE.pat ORIGINAL.png")])
    _remember_original(p, src)
    at = _numbers(a.at, "--at")
    if len(at) != 2:
        raise RecipeErrors([Diagnostic("E205", f"--at {a.at}: write x,y as fractions of the picture", "e.g. --at 0.3,0.7")])
    t0 = time.perf_counter()
    res = compile_file(p, require_material=True)
    if not res.ok:
        raise RecipeErrors(res.diagnostics)
    out = Path(a.o) if a.o else p.with_suffix(".compare.png")
    said, warnings = compare(res.ir, src, out, size=a.size, at=at, smooth=a.final, border={"x": "x", "none": "none"}.get(res.ir.get("tile"), "both"),
                             recipe=p.read_text(encoding="utf-8"))
    if res.diagnostics:
        print(format_text(res.diagnostics))
    for w in warnings:
        print(w.get("code"), w.get("message", "")[:300], "|", (w.get("hint") or "")[:200])
    print("\n".join(said))
    print(f"LOOK at {out}: the original, yours in low light, yours as plain colour; below, a cut at full size (--at x,y moves it). "
          f"The maps lie beside it. {time.perf_counter() - t0:.1f} s")
    return EXIT_OK


def _numbers(text: str, what: str) -> list[float]:
    try:
        return [float(v) for v in str(text).split(",")]
    except ValueError:
        raise RecipeErrors([Diagnostic("E205", f"{what} {text}: numbers with commas between them", None)]) from None


def cmd_probe(a) -> int:
    from patina.preview import probe as PR

    p = Path(a.file)
    if not p.is_file():
        raise RecipeErrors([Diagnostic("E100", f"{p}: file not found", "pass a reference image path", str(p))])
    spots = None
    if a.at:
        spots = []
        for s in a.at:
            parts = [float(v.strip()) for v in s.split(",")]
            if len(parts) != 2:
                raise RecipeErrors([Diagnostic("E205", f"bad --at coordinate '{s}'", "use X,Y (0..1 fraction or pixels)")])
            spots.append((parts[0], parts[1]))
    line = None
    if a.line:
        parts = [float(v.strip()) for v in a.line.split(",")]
        if len(parts) != 4:
            raise RecipeErrors([Diagnostic("E205", f"bad --line '{a.line}'", "use X0,Y0,X1,Y1 (0..1 fraction or pixels)")])
        line = (parts[0], parts[1], parts[2], parts[3])
    report, viz = PR.probe_image(p, spots=spots, line=line, crop_px=a.crop_px)
    out = Path(a.o) if a.o else p.with_name(f"{p.stem}.probe.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet = PR.build_probe_sheet(report, viz, panel_px=a.px)
    sheet.save(out)
    report["sheet"] = str(out)
    if a.json:
        print(json.dumps({"ok": True, **report}, indent=2, ensure_ascii=False))
    else:
        print(PR.format_probe_report(report))
        print(f"wrote {out} ({sheet.width} x {sheet.height})")
    return EXIT_OK


def cmd_style(a) -> int:
    from patina import style as ST

    act = a.style_cmd
    if act == "list":
        info = ST.list_styles_info()
        if a.json:
            print(json.dumps({"ok": True, **info}, indent=2, ensure_ascii=False))
            return EXIT_OK
        if info["active_local"]:
            print(f"Active local style: {info['active_local']}")
        elif info["env_default"]:
            print(f"Active $PATINA_STYLE: {info['env_default']}")
        else:
            print(f"Active local style: none (run `patina style init fallout4_rtx` to create {ST.LOCAL_STYLE_NAME})")
        print("Built-in styles:")
        for item in info["builtin"]:
            print(f"  - {item['id']:<22} {item['name']}")
        return EXIT_OK

    if act == "show":
        try:
            data, path = ST.load_style(a.name)
        except FileNotFoundError as e:
            raise RecipeErrors([Diagnostic("E100", str(e), "run `patina style list` to see available styles")])
        if a.json:
            print(json.dumps({"ok": True, "path": str(path), "style": data}, indent=2, ensure_ascii=False))
        else:
            print(ST.format_style(data, path))
        return EXIT_OK

    if act == "init":
        try:
            data, src = ST.load_style(a.name)
        except FileNotFoundError as e:
            raise RecipeErrors([Diagnostic("E100", str(e), "run `patina style list` to see available styles")])
        dst = Path(a.o) if a.o else Path.cwd() / ST.LOCAL_STYLE_NAME
        if dst.exists() and not a.force:
            raise RecipeErrors([Diagnostic("E601", f"{dst} already exists", "pass --force to overwrite it")])
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        if a.json:
            print(json.dumps({"ok": True, "path": str(dst.resolve()), "style_id": data.get("id")}, indent=2))
        else:
            print(f"wrote {dst} (from {data.get('name', src.stem)})")
        return EXIT_OK

    if act == "check":
        _set_device(a.device)
        p = Path(a.file)
        if not p.is_file():
            raise RecipeErrors([Diagnostic("E100", f"{p}: file not found", "pass a .pat recipe path", str(p))])
        try:
            st_data, st_path = ST.load_style(a.style, start_dir=p.parent)
        except FileNotFoundError as e:
            raise RecipeErrors([Diagnostic("E100", str(e), "pass --style NAME or run `patina style init <name>`")])
        doc, _, warnings = load(str(p))
        if not doc.get("outputs"):
            raise RecipeErrors([Diagnostic("E209", "the recipe has no material(...) to style-check",
                                           "add material(base=..., layers=[...])", str(p))])
        chans = [c for c in ("albedo", "roughness", "metallic", "normal") if c in doc["outputs"]]
        res = _evaluate(doc, chans, a.size, False)
        H = a.size
        maps = {
            "albedo": res.fields["albedo"] if "albedo" in res.fields else np.full((H, H, 3), 0.214, np.float32),
            "roughness": res.fields["roughness"] if "roughness" in res.fields else np.full((H, H), 0.5, np.float32),
            "metallic": res.fields["metallic"] if "metallic" in res.fields else np.zeros((H, H), np.float32),
            "normal": res.fields["normal"] if "normal" in res.fields else np.tile(np.array([0, 0, 1], np.float32), (H, H, 1)),
        }
        chk = ST.check_maps_against_style(maps, st_data, albedo_is_srgb=False)
        chk["style_path"] = str(st_path)
        chk["recipe"] = str(p)
        if a.json:
            print(json.dumps(chk, indent=2, ensure_ascii=False))
        else:
            print(ST.format_style_check(chk, p.name))
        return EXIT_OK

    raise RecipeErrors([Diagnostic("E205", f"unknown style action '{act}'", "use list, show, init, or check")])


def cmd_video(a) -> int:
    from patina.preview.video import VideoError, render_videos

    _set_device(a.device)
    a.output = None
    a.profile = False
    pm, diags, res, _doc, ev_ms = _preview_of(a.file, a)
    if pm.kind != "material":
        raise RecipeErrors([Diagnostic("E209", "patina video requires a material(...) recipe",
                                       "add material(...) or pass --map CHANNEL=NAME", a.file)])
    p = Path(a.file)
    out = Path(a.o) if a.o else p.parent
    try:
        vres = render_videos(pm, out, mode=a.mode, px=a.px, frames=a.frames, fps=a.fps,
                             ss=a.ss, elev_deg=a.elev, stem=p.stem, hdri=a.hdri)
    except (ValueError, VideoError) as e:
        raise RecipeErrors([Diagnostic("E502", str(e), "check ffmpeg and video options", a.file)]) from None
    rep = {
        "ok": True, "device": res.adapter, "size": a.size, "px": vres.px,
        "frames": vres.frames, "fps": vres.fps, "videos": vres.files,
        "diagnostics": diags,
        "timings_ms": {"evaluate": round(ev_ms, 3), "video": round(vres.render_ms, 3)},
    }
    if a.json:
        print(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        for m, vpath in vres.files.items():
            print(f"wrote {vpath} ({m}, {vres.px}x{vres.px}, {vres.frames} frames @ {vres.fps} fps)")
        print(f"evaluate {ev_ms:.0f} ms, video {vres.render_ms:.0f} ms on {res.adapter}")
    return EXIT_OK


def cmd_export(a) -> int:
    from patina.core.evaluator import EvaluationError
    from patina.export import ExportError, export_material_full

    if a.file.endswith(".py"):                    # a shape: Python with a build() (patina.shape)
        from patina.shape.cli import cmd_export as run

        return run(a)
    if a.file.endswith(".asset"):
        from patina.mesh.cli_mesh import cmd_export_asset

        return cmd_export_asset(a)
    if a.lods:
        raise RecipeErrors([Diagnostic("E603", "--lods is for meshes: an .asset or a shape (.py)", "a tiling material has no triangles", a.file)])
    _set_device(a.device)
    a.profile = a.profile or "png"
    a.size = a.size or 2048
    if a.profile not in ("png", "remix", "remix-png", "sbs", "package"):
        raise RecipeErrors([Diagnostic("E603", f"profile {a.profile} is for asset recipes (.asset)",
                                       "material profiles: png, remix, remix-png", a.file)])
    try:
        r = export_material_full(a.file, a.o, a.size, a.profile, a.key, a.normal,
                                 clamp_displace=a.clamp_displace, normal16=a.normal_16, supersample=a.supersample)
    except EvaluationError as e:
        raise RecipeErrors([_diag_from_dict(d) for d in e.diagnostics]) from None
    except ExportError as e:
        raise RecipeErrors([e.diagnostic]) from None
    diags = [_diag_from_dict(w) for w in r.warnings]
    if a.json:
        print(json.dumps({"ok": True, "ir_hash": r.settings.get("ir_hash"),
                          "files": [{"path": str(f.path), "bytes": f.bytes, "kind": f.kind,
                                     "channel": f.channel} for f in r.files],
                          "settings": r.settings, "timings": r.timings,
                          "diagnostics": [d.to_json() for d in diags]}, indent=2, default=str))
        return EXIT_OK
    if diags:
        print(format_text(diags), file=sys.stderr)
    out = Path(a.o).resolve()
    total = sum(f.bytes for f in r.files)
    print(f"wrote {len(r.files)} files to {out} ({total / 1e6:.2f} MB, {a.profile}, {a.size}x{a.size}, "
          + (f"supersampled x{r.settings['supersample']}, " if r.settings["supersample"] > 1 else "not supersampled, ")
          + f"normal {r.settings['normal']}) on {r.settings['adapter']}")
    for f in r.files:
        print(f"  {str(f.path.relative_to(out)):<36} {f.bytes:>12,d} bytes")
    if r.settings.get("displace_in") is not None and a.profile != "png":
        print(f"displace_in {r.settings['displace_in']:.6g}, displace_out 0")
    t = r.timings
    print(f"evaluate {t['evaluate_ms']:.0f} ms + mips {t['mips_ms']:.0f} ms = {t['evaluate_and_mips_ms']:.0f} ms; "
          f"files {t['files_ms']:.0f} ms; total {t['total_ms']:.0f} ms")
    return EXIT_OK


def cmd_gui(a) -> int:
    from patina.gui.server import run

    _set_device(a.device)
    return run(a.target, a.original, a.port, a.size, not a.no_browser, not a.stay)


def cmd_look(a) -> int:
    """What the page of `patina gui` shows of a recipe, for an agent: one picture, and what the person changed and wrote."""
    from patina.gui import look as LK

    _set_device(a.device)
    try:
        model = LK.of_model(a.file)
        only = LK.check_only([v.strip() for v in a.only.split(",") if v.strip()], model) if a.only else None
        at = _numbers(a.at, "--at") if a.at else None
        if at is not None and model and len(at) != 3:
            raise LK.CannotLook(f"--at {a.at}: for a model three numbers in metres, e.g. --at 0.5,0,1.2")
        if at is not None and not model and (len(at) != 2 or not all(-0.001 <= v <= 1.001 for v in at)):
            raise LK.CannotLook(f"--at {a.at}: two fractions of the tile from 0 to 1, e.g. --at 0.3,0.7")
        got = LK.look(a.file, a.size, about=a.about, only=only, at=at, zoom=a.zoom, light=LK.read_light(a.light), before=a.before, show=a.show, wait=a.wait)
    except LK.CannotLook as e:
        raise RecipeErrors([Diagnostic("E100", str(e), None)]) from None
    out = LK.save(got, a.o)
    if a.json:
        print(json.dumps({"ok": out is not None, "page": got.page, "picture": str(out) if out else None, "remarks": got.remarks, **got.said}, indent=2, ensure_ascii=False))
    else:
        text = LK.words(got, out)
        enc = sys.stdout.encoding or "utf-8"                    # a console of Windows cannot write every letter a person can
        print(text.encode(enc, "replace").decode(enc))
    return EXIT_OK if out is not None else EXIT_RECIPE


def _sigs():
    from patina.lang.sig import PENDING, merged_sig

    reg = _registry()
    out = [merged_sig(n, reg) for n in reg.names()]
    pending = [merged_sig(n, reg) for n in PENDING if reg.lookup(n) is None]
    return out, pending


def _first_line(doc: str) -> str:
    return (doc or "").strip().split("\n")[0]


def node_sigs(category: str | None = None):
    """(available, pending) signatures, optionally of one category."""
    avail, pending = _sigs()
    if category:
        avail = [s for s in avail if s.category == category]
        pending = [s for s in pending if s.category == category]
    return avail, pending


def nodes_text(category: str | None = None) -> str:
    """The `patina nodes` table (also the MCP `list_nodes` tool)."""
    avail, pending = node_sigs(category)
    width = max([len(s.name) for s in avail + pending] + [4])
    lines = []
    for s in avail:
        lines.append(f"{s.name:<{width}}  {s.category:<8}  {s.signature()}")
        if s.doc:
            lines.append(f"{'':<{width}}  {'':<8}  {_first_line(s.doc)}")
    if pending:
        lines.append("")
        lines.append("Known to the language, not available in this version yet:")
        for s in pending:
            lines.append(f"{s.name:<{width}}  {s.category:<8}  arrives in {s.phase}")
    return "\n".join(lines)


def cmd_nodes(a) -> int:
    if a.json:
        avail, pending = node_sigs(a.category)
        print(json.dumps({"nodes": [_sig_json(s) for s in avail], "not_available_yet": [_sig_json(s) for s in pending]},
                         indent=2))
        return EXIT_OK
    print(nodes_text(a.category))
    return EXIT_OK


def _sig_json(s) -> dict:
    return {
        "name": s.name, "category": s.category, "version": s.version, "available": s.available,
        "signature": s.signature(), "doc": s.doc,
        "inputs": dict(s.inputs), "optional_inputs": dict(s.optional_inputs),
        "outputs": dict(s.outputs), "default_output": s.default_output,
        "params": [{k: v for k, v in {"name": p.name, "type": p.kind, "default": p.default, "min": p.lo,
                                      "max": p.hi, "choices": list(p.choices) if p.choices else None,
                                      "doc": p.doc}.items() if v is not None} for p in s.params],
        "tileable": s.tileable, "res_stable": s.res_stable,
        **({"phase": s.phase} if not s.available else {}),
    }


def _range_text(p) -> str:
    from patina.lang.sig import fmt_default

    if p.choices:
        return "one of " + ", ".join(f'"{c}"' for c in p.choices)
    if p.lo is not None and p.hi is not None:
        return f"{fmt_default(p.lo)} to {fmt_default(p.hi)}"
    return ""


def describe_sigs(names: list[str]):
    """Signatures of the named nodes and an E201 diagnostic for each unknown name. Stack words
    that are not nodes (height modes, mask_of, alpha_of) are not errors: describe_entries shows them."""
    from patina.lang.keywords import KEYWORDS
    from patina.lang.sig import merged_sig, suggest

    reg = _registry()
    errors = []
    found = []
    for name in names:
        s = merged_sig(name, reg)
        if s is None and name in KEYWORDS:
            continue
        if s is None and _asset_op(name):
            continue      # an asset-language operation (box, .rotate, triplanar): describe_entries shows it
        if s is None:
            avail, pending = _sigs()
            sug = suggest(name, [x.name for x in avail + pending] + list(KEYWORDS))
            errors.append(Diagnostic("E201", f"unknown node '{name}'",
                                     f"did you mean '{sug[0]}'?" if sug else "list the nodes with `patina nodes`",
                                     data={"name": name, "suggestions": sug}))
        else:
            found.append(s)
    return found, errors


def describe_text(s) -> str:
    """One node's `patina describe` text (also the MCP `describe_node` tool and docs/nodes.md)."""
    from patina.lang.sig import fmt_default, pretty_type

    out: list[str] = []
    status = "" if s.available else f"  [not available yet, arrives in {s.phase}]"
    out.append(f"{s.name}  ({s.category}, version {s.version}){status}")
    if s.doc:
        out.append(f"  {s.doc}")
    out.append(f"  signature: {s.signature()}")
    if s.all_inputs:
        out.append("  inputs:   " + ", ".join(
            f"{n}: {pretty_type(t)}" + (" (optional)" if (n, t) in s.optional_inputs else "")
            for n, t in s.all_inputs))
    out.append("  outputs:  " + ", ".join(
        f"{n}: {pretty_type(t)}" + (" (default)" if n == s.default_output and len(s.outputs) > 1 else "")
        for n, t in s.outputs.items()))
    if s.params:
        out.append("  params:")
        w = max(len(p.name) for p in s.params)
        for p in s.params:
            rng = _range_text(p)
            line = f"    {p.name:<{w}}  {p.kind}"
            if rng:
                line += f" {rng}"
            line += f", default {fmt_default(p.default)}"
            if p.doc:
                line += f"  ({p.doc})"
            out.append(line)
    if s.tileable is not None:
        out.append(f"  tileable: {'yes' if s.tileable else 'no'}   "
                   f"same look at every size: {'yes' if s.res_stable else 'no'}")
    return "\n".join(out)


def describe_entries(names: list[str]):
    """`patina describe` for nodes and stack words, in the order asked: (texts, JSON records,
    errors). A name that is both a node and a height mode (``add``) gives both entries."""
    from patina.lang.keywords import KEYWORDS, keyword_json, keyword_text

    found, errors = describe_sigs(names)
    by_name = {s.name: s for s in found}
    texts, recs = [], []
    for name in dict.fromkeys(names):
        s = by_name.get(name)
        if s is not None:
            t = describe_text(s)
            if name in KEYWORDS:
                t += "\n  (also a height mode: see the next entry)"
            rec = {**_sig_json(s), "kind": "node"}
            if name == "scan":   # the sets this machine has (not in docs/nodes.md: machine-specific)
                st, sj = scan_sets()
                t += "\n" + st
                rec.update(sj)
            texts.append(t)
            recs.append(rec)
        if name in KEYWORDS:
            texts.append(keyword_text(name))
            recs.append(keyword_json(name))
        if _asset_op(name):
            from patina.lang import asset_ops

            if texts and s is not None:
                texts[-1] += "\n  (also an asset-language operation: see the next entry)"
            texts.append(asset_ops.describe_text(name))
            recs.append(asset_ops.describe_json(name))
    return texts, recs, errors


def scan_sets() -> tuple[str, dict]:
    """The scan root and its sets (name, metres, height, pixels) for `patina describe scan`."""
    from patina.tex import scan as scanmod

    root = scanmod.scan_root()
    lines = [f"  scan root: {root}" + ("" if root.is_dir() else "  (missing)")]
    sets = []
    for name in scanmod.list_sets(root):
        try:
            info = scanmod.resolve(name, root)
        except scanmod.ScanError as e:
            lines.append(f"    {name:<28} unusable: {e.code} {e.message}")
            sets.append({"name": name, "error": e.code})
            continue
        d = info.describe()
        rep = scanmod.default_repeat(info.size_m)
        stated = " (as stated, not measured)" if info.height_from == scanmod.META_FILE else ""
        lines.append(f"    {name:<28} {info.size_m[0]:g} x {info.size_m[1]:g} m, {1000 * info.height_m:.3g} mm deep{stated}, "
                     f"{info.pixels[0]} x {info.pixels[1]} px ({d['texel_mm']:g} mm per texel)"
                     + (f", default repeat {rep}" if rep != (1, 1) else ""))
        sets.append(d)
    if not sets:
        lines.append("    (no sets; import some with scripts/import_megascans.py)")
    return "\n".join(lines), {"scan_root": str(root), "sets": sets}


def _asset_op(name: str) -> bool:
    from patina.lang import asset_ops

    try:
        return asset_ops.find_op(name) is not None
    except Exception:   # pragma: no cover - the listing needs the registry; never hide a node because of it
        return False


def cmd_describe(a) -> int:
    texts, recs, errors = describe_entries(a.names)
    if a.json:
        print(json.dumps(recs, indent=2))
    else:
        for t in texts:
            print(t)
            print()
    if errors:
        print(format_text(errors), file=sys.stderr if a.json else sys.stdout)
        return EXIT_RECIPE
    return EXIT_OK


# --------------------------------------------------------------------------- main


def _size(v: str) -> int:
    n = int(v)
    if n < 16 or n > 8192 or n & (n - 1):
        raise argparse.ArgumentTypeError("size must be a power of two from 16 to 8192")
    return n


def _sheet_width(v: str) -> int:
    n = int(v)
    if n < 512 or n > 4096:
        raise argparse.ArgumentTypeError("sheet width must be from 512 to 4096 pixels")
    return n


SCAN_ROOT_HELP = "folder of scan sets for scan(...) (sets PATINA_SCAN_ROOT; default reference/quixel)"


class PatinaParser(argparse.ArgumentParser):
    """No prefix matching of long options (`--out` must not quietly become `--output`); subcommand
    parsers get the same class."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("allow_abbrev", False)
        super().__init__(*args, **kwargs)


# options agents reach for that do not exist, and the one they meant
OUTPUT_PATH_GUESSES = ("--out", "--outfile", "--out-file", "--output-file", "--output-path", "--path", "--png",
                       "--file", "--dest")


def unknown_option_hints(parser: argparse.ArgumentParser, extras: list[str], commands: dict | None = None) -> list[str]:
    """For each unknown option in ``extras``: what to write instead (``-o`` for an output path, the command
    of ``commands`` that has it, or the closest real option of ``parser``)."""
    import difflib

    opts = [o for act in parser._actions for o in act.option_strings]
    out = []
    for x in extras:
        if not x.startswith("-") or x == "-":
            continue
        name = x.split("=", 1)[0]
        if name in OUTPUT_PATH_GUESSES and "-o" in opts:
            extra = " (--output NAME picks which value to show, not a file)" if "--output" in opts else ""
            out.append(f"{name} is not an option: the output file is -o PATH{extra}")
            continue
        has = [k for k, c in (commands or {}).items() if name in c._option_string_actions]
        if 0 < len(has) <= 3:
            out.append(f"{name} is an option of {' and '.join('patina ' + k for k in has)}, not of this command")
            continue
        close = [o for o in opts if o.startswith(name) and o != name] + \
            difflib.get_close_matches(name, [o for o in opts if o.startswith("--")], n=2, cutoff=0.6)
        close = list(dict.fromkeys(close))[:3]
        out.append(f"{name} is not an option" + (f": did you mean {' or '.join(close)}?" if close else
                                                 f"; options: {', '.join(o for o in opts if o.startswith('--'))}"))
    return out


def _add_supersample(c, default, why: str):
    c.add_argument("--supersample", type=int, choices=(1, 2, 4, 8), default=default, metavar="K",
                   help=f"render at K times the size (1, 2, 4 or 8) and shrink the maps: {why}"
                        + (f" (default {default})" if default else ""))


def measure_options(c) -> None:
    """The settings of patina measure, which patina start takes as well."""
    c.add_argument("--wrap", choices=("auto", "none", "x", "y", "both"), default="auto", help="which way the original repeats: x = sideways only (default: its own borders tell)")
    c.add_argument("--cells", type=int, help="cells per side of the tables (default: one per 4 pixels, at most 48)")
    c.add_argument("--share", action="append", metavar="NAME=#HEX", help="one more table m_NAME: how much of each area has this colour (several: #a,#b). Bare "
                                                                          "wood, rust, paint, moss (repeatable)")
    c.add_argument("--pieces", metavar="JOINTS", help="outlines of stones, plates, panels: the joints between them are light, dark, or have the colour #rrggbb "
                                                      "-> m_pieces, m_piece_color, m_joint_color")
    c.add_argument("--rows", metavar="JOINTS", help="the same for bricks, planks, shingles in straight courses; joints that cannot be seen are put in at the usual length. "
                                                    "bricks = a wall: finds the joints by itself, light or dark, and measures the colours for bricks(); bricks,light or bricks,#rrggbb if it goes wrong")
    c.add_argument("--uncut", action="store_true", help="--rows: long boards that run through, no joints across")
    c.add_argument("--upright", action="store_true", help="--rows: the boards stand (joints from top to bottom): measured lying down, m_turns = 1 for rotate90; "
                                                          "patina start sees it by itself")
    c.add_argument("--without", metavar='"X0,Y0,X1,Y1 .."', help="leave out things that are not the material (windows, signs, bolts): the tables take what is round "
                                                                 "them; draw the things themselves with layout")
    c.add_argument("--area", metavar="X0,Y0,X1,Y1", help="look for pieces, spots and lines only in this part, in pixels of the original")
    c.add_argument("--joint", type=float, metavar="PX", help="widest joint, in pixels of the original (default 1/40 of the width)")
    c.add_argument("--seeds", metavar='"X,Y X,Y .."', help="--pieces: one point inside each piece, in pixels of the original, when the automatic split is wrong")
    c.add_argument("--spots", choices=("light", "dark"), help="round spots: bolts, holes, rivets -> m_spots")
    c.add_argument("--radius", metavar="LO,HI", help="--spots: smallest and largest radius in pixels of the original")
    c.add_argument("--lines", choices=("light", "dark"), help="cracks, seams, scratches -> m_lines")
    c.add_argument("--line-width", type=float, metavar="PX", help="--lines: widest line in pixels of the original (default 1/60 of the width)")
    c.add_argument("--level", action="store_true", help="thin dark joints that run level across the whole picture, also very faint ones -> m_level_at, a list of heights")
    c.add_argument("--marks", action="store_true", help="painted lines and letters on a road, floor or wall, apart from the ground -> m_mark, m_mark_color; the "
                                                        "other tables then describe the ground alone")
    c.add_argument("--colours", type=int, default=5, help="how many main colours (default 5)")


def build_parser() -> argparse.ArgumentParser:
    p = PatinaParser(prog="patina", description="PBR textures and props from short text recipes.")
    p.add_argument("--scan-root", dest="scan_root", help=SCAN_ROOT_HELP)
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("guide", help="how to make a texture with patina, on one page; read it first. Longer pages: " + ", ".join(GUIDE_TOPICS))
    c.add_argument("topic", nargs="?", help="; ".join(f"{k}: {v}" for k, v in GUIDE_TOPICS.items()))
    c.set_defaults(fn=cmd_guide)

    c = sub.add_parser("check", help="validate a recipe and print diagnostics; a .usda file or a folder of them: material names that RTX Remix would mix up")
    c.add_argument("file")
    c.add_argument("--json", action="store_true", help="structured output (internals 8.2)")
    c.add_argument("--budget", choices=("background", "prop", "hero", "vehicle", "wide"), help="for a shape (.py): what it is, for the number of triangles it may have (default: hero, 100,000; vehicle, 250,000, above 2.5 m)")
    c.set_defaults(fn=cmd_check)

    c = sub.add_parser("shape", help="detailed meshes written as Python: the list of tools, one tool in full, or a starter file (the page: patina guide shape)")
    c.add_argument("name", nargs="?", help="a tool: what it does and what its settings mean")
    c.add_argument("--new", metavar="FILE", help="FILE.py: writes a small shape to start from; painted|bare|solid --new FILE.pat: the recipe of a worn stuff, to change")
    c.set_defaults(fn=cmd_shape)
    from patina.mesh.cli_mesh import add_parsers as _add_mesh_parsers

    _add_mesh_parsers(sub)
    from patina.shape.motion_cli import add_parser as _add_motion

    _add_motion(sub)

    c = sub.add_parser("compile", help="print the JSON IR of a recipe")
    c.add_argument("file")
    c.add_argument("--canonical", action="store_true", help="print the canonical (hashed) byte form")
    c.set_defaults(fn=cmd_compile)

    c = sub.add_parser("render", help="render one field of a recipe to a PNG, or every channel of an "
                                      ".asset's atlas material")
    c.add_argument("file")
    c.add_argument("--size", type=_size, default=None,
                   help="texture size (default 512; for an .asset the atlas resolution)")
    c.add_argument("--output", help="variable, variable.output, material channel, "
                                    "layer:<name>.<part> or base.<channel> to render")
    c.add_argument("--all", action="store_true",
                   help="render every material channel, one PNG each, and print the layer summary")
    c.add_argument("-o", metavar="PATH", help="output PNG path, or with --all (and for an .asset) a folder (default: next to "
                              "the recipe)")
    c.add_argument("--device", help="cpu, gpu or an adapter name (sets PATINA_DEVICE)")
    c.add_argument("--profile", action="store_true", help="print per-node timings")
    c.add_argument("--json", action="store_true", help="for an .asset: files, material and seam check as JSON")
    c.add_argument("--no-cache", action="store_true", help="for an .asset: rebuild and rebake")
    c.set_defaults(fn=cmd_render)

    c = sub.add_parser("inspect", help="render named values with statistics")
    c.add_argument("file")
    c.add_argument("names", nargs="+")
    c.add_argument("--size", type=_size, default=512)
    c.add_argument("-o", metavar="DIR", help="output folder for the PNGs (default: next to the recipe)")
    c.add_argument("--device", help="cpu, gpu or an adapter name (sets PATINA_DEVICE)")
    c.add_argument("--json", action="store_true", help="statistics and image paths as JSON")
    c.set_defaults(fn=cmd_inspect)

    c = sub.add_parser("stats", help="numbers only, no image: min/max/mean, percentiles, share above "
                                     "thresholds, and each layer's coverage")
    c.add_argument("file")
    c.add_argument("names", nargs="*", help="values to measure (as for inspect); none: the material channels")
    c.add_argument("--size", type=_size, default=512)
    c.add_argument("--above", type=_thresholds, help="thresholds for 'share above', comma-separated "
                                                     "(default 0.05,0.5,0.95)")
    c.add_argument("--device", help="cpu, gpu or an adapter name (sets PATINA_DEVICE)")
    c.add_argument("--json", action="store_true", help="the numbers as JSON")
    c.add_argument("--parts", help="for an .asset: only the texels of these parts, comma-separated")
    c.add_argument("--materials", help="for an .asset: only the texels of these material slots, comma-separated")
    c.set_defaults(fn=cmd_stats)

    c = sub.add_parser("sheet", help="render the texture sheet (lit views, channels, statistics, warnings), or "
                                     "for an .asset the 3D contact sheet")
    c.add_argument("file")
    c.add_argument("--size", type=_size, default=None,
                   help="texture size to evaluate (default 512); for an .asset the bake size (default: the "
                        "atlas resolution)")
    _add_supersample(c, 1, "as an export does; the default sheet is rendered directly, which is quicker")
    c.add_argument("--width", type=_sheet_width, default=None, help="sheet width in pixels (default 1536)")
    c.add_argument("--height", type=_sheet_width, default=None, help="for a shape (.py): height of each picture (default three quarters of its width); one view: --width 2560 --height 1440")
    c.add_argument("--one-to-one", action="store_true",
                   help="lay the sheet out so every flat panel shows one texel per pixel (width = 4 x size + 40; "
                        "--size 128 to 1024)")
    c.add_argument("--panels", help="only these panels, side by side at 1:1 (each --size pixels; --size 128 to "
                                    "2048), comma-separated: rake_ul, rake_lr, sphere, tiled, albedo, normal, "
                                    "roughness, metallic, height, ao, emissive, opacity")
    c.add_argument("--crop", help="X,Y,W[,H] in texels: cut every panel to this region (1:1; without --panels: "
                                  "rake_ul, albedo, roughness, height)")
    c.add_argument("--video", action="store_true",
                   help="also write spinning-sphere and moving-light-plane MP4 preview videos next to the sheet")
    c.add_argument("--video-px", type=int, default=512,
                   help="with --video: video resolution in pixels (even, 64 to 2048, default 512)")
    c.add_argument("--frames", type=int, default=240, help="with --video: frames per video (default 240 = 8 s at 30 fps)")
    c.add_argument("--fps", type=int, default=30, help="with --video: video frame rate (default 30)")
    c.add_argument("--hdri", metavar="FILE.hdr", help="optional Radiance .hdr equirectangular HDRI for studio IBL")
    c.add_argument("-o", metavar="PATH", help="output PNG path (default: <recipe>.sheet.png next to the recipe)")
    c.add_argument("--against", help="a second recipe or IR file (not an image): A/B sheet with differences; "
                                     "for an .asset the earlier .asset (A, B and what changed per view); for a shape the old mesh "
                                     "(.glb, .obj, .usd, another shape, or the word original)")
    c.add_argument("--output", help="without material(...): the value to show (default: the last one)")
    c.add_argument("--map", action="append", metavar="CHANNEL=NAME",
                   help="without material(...): use a named value as a material channel "
                        "(albedo, normal, roughness, metallic, height, ao, emissive); repeatable")
    c.add_argument("--relief", type=float, default=0.02,
                   help="with --map: how tall one height unit is, as a fraction of the tile width")
    c.add_argument("--device", help="cpu, gpu or an adapter name (sets PATINA_DEVICE)")
    c.add_argument("--profile", action="store_true", help="add per-node and per-panel GPU timings")
    c.add_argument("--json", action="store_true", help="statistics, warnings and timings as JSON")
    c.add_argument("--mode", help="for an .asset: clay (default), wire, normals, uv_checker, parts, textured, "
                                  "uv_layout, ghost, all (one view per mode), material (the atlas material, "
                                  "lit) or material_normals (its normal map in world space); for a shape: material (default), clay, stripes, wire, all; for a .pat recipe: relief (deep relief from a low angle, with its steep places marked)")
    c.add_argument("--texture", help="for an .asset in textured mode: ao (default), edge_convex, edge_concave, or "
                                     "an image file laid on the atlas")
    c.add_argument("--figure", action="store_true", help="for an .asset: stand a 1.8 m figure beside it")
    c.add_argument("--focus", help="for an .asset: a close-up of one part (its name), of a place (x,y,z in metres, as seen from 10 cm away) or of a box "
                                   "(x0,y0,z0,x1,y1,z1); only those triangles are drawn")
    c.add_argument("--no-cache", action="store_true", help="for an .asset: rebuild and rebake")
    c.add_argument("--view", help="for a shape (.py): seen from front, back, left, right, top, below, corner, far_corner, or degrees round it and above: 40,20")
    c.add_argument("--picture", metavar="WIDTHxHEIGHT", help="for a shape: pixels of each picture, in any proportion, up to 3840 a side: 2560x1080 (default: 4 to 3, as wide as --width allows)")
    c.add_argument("--eye", metavar="X,Y,Z", help="for a shape: seen from this place, metres; with --to instead of --view and --focus")
    c.add_argument("--to", metavar="X,Y,Z", help="for a shape, with --eye: the place that is looked at (default: the middle of the thing)")
    c.add_argument("--sun", metavar="ROUND,ABOVE", help="for a shape: where the sun stands, degrees round from the front and above the ground (default -52,42); with --studio: where its largest light is")
    c.add_argument("--studio", action="store_true", help="for a shape: a dark room with large soft lights in place of sun and sky; shows how dull metal, lacquer and rubber are")
    c.add_argument("--rays", type=int, default=0, metavar="N", help="for a shape: pictures by rays, with real shade, and metal and lacquer that mirror what stands round them; 16 rounds are finished, 4 a look (default: none)")
    c.add_argument("--only", metavar="PART,PART", help="for a shape: builds and shows only these parts")
    c.add_argument("--cut", metavar="x=0.1", help="for a shape: cut open there (x, y or z alone: in the middle); shows how thick walls are, what is buried and what runs into each other")
    c.add_argument("--quick", action="store_true", help="for a shape: a draft, several times as fast on worn stuffs; the same damage and colours, edges a little rougher")
    c.add_argument("--each", action="store_true", help="for a shape: also every picture on its own, in a folder beside the sheet")
    c.set_defaults(fn=cmd_sheet)

    c = sub.add_parser("analyze", help="deconstruct a reference texture image into a visual breakdown sheet "
                                       "(2x zoomed detail crops, edges, palette) and exact recipe blueprint")
    c.add_argument("file", help="reference image (.png, .jpg, .webp, ...)")
    c.add_argument("-o", metavar="PATH", help="output PNG path (default: <image>.deconstruct.png)")
    c.add_argument("--colors", type=int, default=6, help="number of dominant palette colours (default 6)")
    c.add_argument("--px", type=int, default=384, help="panel size in pixels (default 384)")
    c.add_argument("--no-scans", action="store_true", help="skip matching against local base scans")
    c.add_argument("--json", action="store_true", help="output blueprint as JSON")
    c.set_defaults(fn=cmd_analyze)

    c = sub.add_parser("realism", help="does the recipe look like the real thing or like a clean drawing of it? "
                                       "Fails (exit 1) with the reasons in plain words")
    c.add_argument("file", help="recipe (.pat)")
    c.add_argument("reference", nargs="?", help="the original image (.png, .jpg, .tga, .dds), or a photo or scan folder of the same "
                                                "kind of material with --like. Left out: compare with the natural range of scanned surfaces")
    c.add_argument("--like", action="store_true", help="the reference is another sample of the same kind of material: "
                                                       "compare its character, not its layout and colour")
    c.add_argument("--kind", help="kind of material: asphalt, bark, forest floor, masonry, painted metal, rocky ground, sand, snow or water. "
                                  "Used when there are enough scans of it; the output says so when there are not")
    c.add_argument("--size", type=int, default=1024, help="render size (default 1024; smaller sizes cannot judge blur, relief and gloss)")
    _add_supersample(c, 1, "as an export does")
    c.add_argument("-o", metavar="PATH", help="output PNG path (default: FILE.realism.png)")
    c.add_argument("--json", action="store_true", help="output the report as JSON")
    c.set_defaults(fn=cmd_realism)

    c = sub.add_parser("study", help="read a scan's maps the way a texture artist does: its parts, the cross-section over their border, what the relief "
                                     "does to colour and gloss. RECIPE SCAN: what the recipe lacks, the most visible first, and which setting deals with it")
    c.add_argument("subject", help="a scan folder (or a recipe) to describe, or the recipe (.pat) to compare")
    c.add_argument("reference", nargs="?", help="scan folder of the same kind of material")
    c.add_argument("--names", metavar="HIGH,LOW", help="what to call the two parts, the one that stands higher first: brick,mortar")
    c.add_argument("--top", type=int, default=12, help="how many differences to print (default 12)")
    c.add_argument("--size", type=int, default=2048, help="size the maps are measured at (default 2048)")
    c.add_argument("-o", metavar="PATH", help="output PNG path (default: NAME.study.png)")
    c.add_argument("--json", action="store_true", help="every number that was measured, as JSON")
    c.set_defaults(fn=cmd_study)

    c = sub.add_parser("measure", help="read an original picture and write what stands where as values for a recipe: colour, brightness and fine contrast by "
                                       "area, where each main colour is, and on request pieces, courses, spots and lines at their places. The recipe takes them "
                                       "over with use(\"NAME.measured.pat\")")
    c.add_argument("file", help="the original (.png, .jpg, .tga or .dds)")
    c.add_argument("-o", metavar="PATH", help="the file to write, beside the recipe (default: NAME.measured.pat); a picture of the same name shows what was found")
    measure_options(c)
    c.add_argument("--json", action="store_true", help="what was found, as JSON")
    c.set_defaults(fn=cmd_measure)

    c = sub.add_parser("start", help="the fastest way to remake a picture: a finished material that takes places, colours and wear from the original. Without "
                                     "a name: the list")
    c.add_argument("name", nargs="?", help="which one (patina start lists them)")
    c.add_argument("original", nargs="?", default="", help="the picture to remake")
    c.add_argument("-o", default="start", metavar="FOLDER", help="folder for recipe.pat, the measured values and the pictures (default: start)")
    c.add_argument("--force", action="store_true", help="write recipe.pat anew when there is one")
    c.add_argument("--size", type=int, default=2048, help="texels of the first picture (default 2048)")
    measure_options(c.add_argument_group("how to measure the original (each start brings its own settings; what you give here comes on top)"))
    c.set_defaults(fn=cmd_start)

    c = sub.add_parser("compare", help="render a recipe and put it beside its original: one picture to look at, and in numbers what differs (brightness by "
                                       "area, contrast, the border, the relief)")
    c.add_argument("file", help="the recipe")
    c.add_argument("original", help="the picture it remakes")
    c.add_argument("-o", metavar="FILE", help="the picture (default: RECIPE.compare.png); the maps are written beside it")
    c.add_argument("--at", default="0.5,0.5", metavar="X,Y", help="middle of the cut at full size, as fractions")
    c.add_argument("--size", type=int, default=2048, help="texels (default 2048)")
    c.add_argument("--final", action="store_true", help="smoother edges: rendered at twice the size and brought down")
    c.set_defaults(fn=cmd_compare)

    c = sub.add_parser("probe", help="microscope + high-pass + 1D cross-section probe of specific spots or "
                                     "lines (weld seams, rivets, cracks, stains) in a reference image or .dds")
    c.add_argument("file", help="reference image (.png, .jpg, .tga, or DX10/BCn .dds)")
    c.add_argument("--at", action="append", metavar="X,Y",
                   help="spot center to probe (0..1 tile fraction or pixels; repeatable up to 4; default: auto 4 archetypes)")
    c.add_argument("--line", metavar="X0,Y0,X1,Y1",
                   help="cross-section line endpoints (0..1 tile fraction or pixels)")
    c.add_argument("--crop-px", type=int, default=96, help="source window size in pixels (default 96)")
    c.add_argument("--px", type=int, default=320, help="panel size in pixels (default 320)")
    c.add_argument("-o", metavar="PATH", help="output PNG path (default: <image>.probe.png)")
    c.add_argument("--json", action="store_true", help="output probe measurements as JSON")
    c.set_defaults(fn=cmd_probe)

    c = sub.add_parser("style", help="manage and check project-wide art style profiles (patina.style.json)")
    st_sub = c.add_subparsers(dest="style_cmd", required=True)

    s_list = st_sub.add_parser("list", help="list built-in styles and active local patina.style.json")
    s_list.add_argument("--json", action="store_true")
    s_list.set_defaults(fn=cmd_style)

    s_show = st_sub.add_parser("show", help="print the active project style or a named built-in style")
    s_show.add_argument("name", nargs="?", help="style name or path (default: active patina.style.json)")
    s_show.add_argument("--json", action="store_true")
    s_show.set_defaults(fn=cmd_style)

    s_init = st_sub.add_parser("init", help="copy a starter style into patina.style.json for this project")
    s_init.add_argument("name", nargs="?", default="fallout4_rtx", help="built-in style name (default: fallout4_rtx)")
    s_init.add_argument("-o", metavar="PATH", help="output file path (default: ./patina.style.json)")
    s_init.add_argument("--force", action="store_true", help="overwrite existing file")
    s_init.add_argument("--json", action="store_true")
    s_init.set_defaults(fn=cmd_style)

    s_chk = st_sub.add_parser("check", help="check a recipe's rendered PBR maps against the project art style")
    s_chk.add_argument("file", help="recipe .pat file")
    s_chk.add_argument("--style", help="style name or path (default: auto-detect patina.style.json)")
    s_chk.add_argument("--size", type=_size, default=512, help="evaluation size (default 512)")
    s_chk.add_argument("--device", help="cpu, gpu or adapter name")
    s_chk.add_argument("--json", action="store_true")
    s_chk.set_defaults(fn=cmd_style)

    c = sub.add_parser("video", help="render spinning-sphere and moving-light-plane MP4 preview videos using all PBR maps")
    c.add_argument("file")
    c.add_argument("--mode", choices=("both", "sphere", "plane"), default="both",
                   help="both (default): <stem>.sphere.mp4 and <stem>.plane.mp4; or sphere / plane only")
    c.add_argument("--size", type=_size, default=512, help="texture size to evaluate (default 512)")
    c.add_argument("--px", type=int, default=512, help="video resolution in pixels (even, 64 to 2048, default 512)")
    c.add_argument("--frames", type=int, default=240, help="frames per video (default 240 = 8 s at 30 fps)")
    c.add_argument("--fps", type=int, default=30, help="frames per second (default 30)")
    c.add_argument("--ss", type=int, choices=(1, 2), default=2, help="supersampling per axis (1 or 2, default 2)")
    c.add_argument("--elev", type=float, default=22.0, help="plane light elevation in degrees (default 22)")
    c.add_argument("--hdri", metavar="FILE.hdr", help="optional Radiance .hdr equirectangular HDRI for studio IBL")
    c.add_argument("-o", metavar="PATH", help="output directory (or .mp4 path for a single mode)")
    c.add_argument("--map", action="append", metavar="CHANNEL=NAME",
                   help="without material(...): use a named value as a material channel; repeatable")
    c.add_argument("--relief", type=float, default=0.02, help="with --map: height units to tile width")
    c.add_argument("--device", help="cpu, gpu or an adapter name (sets PATINA_DEVICE)")
    c.add_argument("--json", action="store_true", help="output paths and timings as JSON")
    c.set_defaults(fn=cmd_video)

    c = sub.add_parser("export", help="write a material's maps: PNG, Remix DDS + USD, or PNG for the Remix Toolkit; "
                                      "for an .asset a Remix mod that replaces a game mesh, and a GLB")
    c.add_argument("file")
    c.add_argument("-o", metavar="DIR", required=True, help="output folder (created if missing)")
    c.add_argument("--size", type=_size, default=None,
                   help="texture size (default 2048; for an .asset the atlas resolution)")
    _add_supersample(c, None, "finer and cleaner maps, about four times the render time; default 2, and 1 at 8192, where twice "
                              "the size does not fit a graphics card")
    c.add_argument("--profile", choices=("png", "remix", "remix-png", "sbs", "package", "remix:fallout4", "remix:metres"),
                   default=None,
                   help="png (default): separate PNG maps; remix: DDS with mips, material.usda and mod.usda; "
                        "remix-png: PNG maps laid out for the RTX Remix Toolkit's ingest; sbs: Substance "
                        "Designer .sbs package (and .sbsar if sbscooker is installed) + PNG maps; package: "
                        "all-in-one Quixel-style PBR maps, preview.png, .sbs, and zero-ingest Remix DDS + USD. "
                        "For an .asset or a shape: remix:fallout4 (default, 70 units per metre, Z up) or remix:metres")
    c.add_argument("--replaces", help="for an .asset: the captured mesh to replace, mesh_<16 hex digits>")
    c.add_argument("--format", choices=("usda", "glb", "usda+glb"),
                   help="for an .asset: the Remix mod (usda), a GLB, or both (default: the recipe's export(...), "
                        "else both)")
    c.add_argument("--lods", type=int, default=0, metavar="N",
                   help="for an .asset or a shape: 1 to 4 levels of detail beside the GLB, NAME_lod1.glb and so on, with about a half, a quarter, an "
                        "eighth of the triangles; they use the same UVs and the pictures in png/")
    c.add_argument("--subsets", choices=("none", "parts", "materials"),
                   help="for an .asset: one GeomSubset per part or per material slot (default none)")
    c.add_argument("--double-sided", action="store_true", default=None,
                   help="for an .asset: author doubleSided = 1 (default 0, the closed mesh's back faces are culled)")
    c.add_argument("--interim-preset", metavar="PAT",
                   help="for an .asset: lay this tiling preset on the atlas instead of the asset's material "
                        "(checks the mesh and the mod layout; W615)")
    c.add_argument("--no-cache", action="store_true", help="for an .asset: rebuild and rebake")
    c.add_argument("--allow-blender-version", action="store_true",
                   help="for an .asset: accept a Blender other than the pinned LTS")
    c.add_argument("--key", help="remix: 16 hex digits of the game material to replace (mat_<KEY>)")
    c.add_argument("--normal", choices=("dx", "gl", "octa"),
                   help="normal map convention (default: gl for png, octa for the remix profiles)")
    c.add_argument("--clamp-displace", action="store_true",
                   help="clamp the Remix displace_in to 0.2 instead of only warning")
    c.add_argument("--normal-16", action="store_true", help="write normal PNGs with 16 bits per channel")
    c.add_argument("--device", help="cpu, gpu or an adapter name (sets PATINA_DEVICE)")
    c.add_argument("--json", action="store_true", help="files, settings, timings and warnings as JSON")
    c.set_defaults(fn=cmd_export)

    c = sub.add_parser("gui", help="a page in the browser that shows the material while the recipe is being written, with sliders and colours for its values, "
                                   "every version, and the original beside it")
    c.add_argument("target", nargs="?", metavar="FILE|FOLDER", help="a recipe, or a folder: then the recipe changed last (default: this folder)")
    c.add_argument("--original", metavar="PICTURE", help="the picture the recipe remakes, for comparing")
    c.add_argument("--size", type=_size, default=1024, choices=(512, 1024, 2048, 4096), help="pixels of the finished picture (default 1024)")
    c.add_argument("--port", type=int, default=7870, help="default 7870, or the next free one")
    c.add_argument("--no-browser", action="store_true", help="only print the address")
    c.add_argument("--stay", action="store_true", help="do not jump to another recipe when that one is changed")
    c.add_argument("--device", help="cpu, gpu or an adapter name (sets PATINA_DEVICE)")
    c.set_defaults(fn=cmd_gui)

    c = sub.add_parser("look", help="for an agent: one picture of the recipe as it is saved now, in the light and at the place the person has on the page of "
                                    "patina gui, and what the person changed and wrote there. Works without a page too")
    c.add_argument("file", nargs="?", help="the recipe (default: the one the open page shows)")
    c.add_argument("--about", metavar="WORDS", help='what this version is, in a few words, for the strip of versions on the page: "crisper notches"')
    c.add_argument("--only", metavar="PICTURE,..", help="fewer and larger pictures: tile, cut, ball, floor, repeat, page (exactly what the person sees), original, "
                                                        "colour, roughness, metal, height, normal, shading, glow, opacity; for a model: page, front, back, close, clay")
    c.add_argument("--at", metavar="X,Y", help="a place, as fractions of the tile: it is cut out at full size, in the maps too; for a model X,Y,Z in metres")
    c.add_argument("--zoom", type=float, help="how large the cut-out is: 1 = one pixel for each of the texture (default), 2 = twice as large")
    c.add_argument("--light", metavar="WHERE", help="front, low, left, right, top, bottom, or X,Y from -1 to 1 (default: as on the page)")
    c.add_argument("--before", nargs="?", const=True, default=None, metavar="VERSION", help="before and after in one picture: against the version before, or that one")
    c.add_argument("--show", metavar="WORDS", help="say this to the person on the page, and turn the page to what --at, --only, --light ask for")
    c.add_argument("--wait", nargs="?", type=float, const=100, default=None, metavar="SECONDS", help="first wait until the person has written or changed something (default 100)")
    c.add_argument("--size", type=_size, default=1024, choices=(512, 1024, 2048, 4096), help="without a page: pixels of the texture (default 1024)")
    c.add_argument("-o", metavar="FILE", help="where to write the picture (default: in .patina/ beside the recipe)")
    c.add_argument("--device", help="without a page: cpu, gpu or an adapter name")
    c.add_argument("--json", action="store_true", help="the answer as JSON")
    c.set_defaults(fn=cmd_look)

    c = sub.add_parser("units", help="turn real sizes (5mm, 3cm, 0.2m) into the recipe's numbers for a tile "
                                     "of a given size: widths, scatter sizes, frequencies, texels")
    c.add_argument("values", nargs="+", metavar="[FILE] LENGTH",
                   help="lengths like 5mm, 2cm, 0.3m; optionally a recipe first (its material(tile_size=...))")
    c.add_argument("--tile", type=_tile_arg,
                   help="tile width in metres, or ACROSS,DOWN (2,2.5) for a texture mapped to a non-square "
                        "area (default: the recipe's tile_size)")
    c.add_argument("--size", type=_size, default=512, help="texture size for the texel counts (default 512)")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_units)

    c = sub.add_parser("nodes", help="list the nodes")
    c.add_argument("--category")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_nodes)

    c = sub.add_parser("describe", help="show nodes' signatures and parameters")
    c.add_argument("names", nargs="+")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_describe)
    for c in sub.choices.values():   # also accepted after the command: patina render --scan-root DIR ...
        c.add_argument("--scan-root", dest="scan_root_cmd", help=SCAN_ROOT_HELP)
    return p


def _signed(argv: list[str]) -> list[str]:
    """``--focus -0.2,0,1``, ``--view -30,8``, ``--eye``, ``--to``, ``--sun``: a number with a minus after one of these is their value, not another option."""
    out: list[str] = []
    for x in argv:
        if out and out[-1] in ("--focus", "--view", "--eye", "--to", "--sun") and re.match(r"-[\d.]", x):
            out[-1] += "=" + x
        else:
            out.append(x)
    return out


def _same_order(argv: list[str]) -> int | None:
    """Python shuffles sets of names anew at each start. A shape file that goes through one would get other triangles each time, and nothing that is kept on disk would
    ever be found again. So a command with a shape file starts itself once more with a fixed order (0.02 s). None: nothing to do."""
    if not sys.flags.hash_randomization or not any(a.endswith(".py") for a in argv):
        return None
    env, again = {**os.environ, "PYTHONHASHSEED": "0"}, [sys.executable, *sys.orig_argv[1:]]
    if os.name == "nt":                                  # exec would give the prompt back before the work is done
        import subprocess

        return subprocess.run(again, env=env).returncode
    sys.stdout.flush()
    sys.stderr.flush()
    os.execve(sys.executable, again, env)


def main(argv: list[str] | None = None) -> int:
    if argv is None and (code := _same_order(sys.argv[1:])) is not None:
        return code
    argv = _signed(sys.argv[1:] if argv is None else list(argv))
    parser = build_parser()
    args, extras = parser.parse_known_args(argv)
    if extras:
        sub = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
        cp = sub.choices.get(args.cmd) if sub is not None else None
        hints = unknown_option_hints(cp or parser, extras, sub.choices if sub is not None else None)
        (cp or parser).error("unrecognized arguments: " + " ".join(extras) + ("; " + "; ".join(hints) if hints else ""))
    root = getattr(args, "scan_root_cmd", None) or getattr(args, "scan_root", None)
    if root:
        from patina.tex.scan import ROOT_ENV

        os.environ[ROOT_ENV] = str(Path(root).expanduser().resolve())
    try:
        return args.fn(args)
    except RecipeErrors as e:
        code = EXIT_INTERNAL if any(d.code == "E502" for d in e.diagnostics) else EXIT_RECIPE
        if getattr(args, "json", False):
            print(dumps_json(e.diagnostics, e.ir_hash))
        else:
            print(format_text(e.diagnostics), file=sys.stderr)
            if has_errors(e.diagnostics):
                print(f"{getattr(args, 'file', 'patina')}: {summary(e.diagnostics)}", file=sys.stderr)
        return code
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return EXIT_OK
    except OSError as e:
        from patina.core.diagnostics import fs_error_diagnostic

        d = fs_error_diagnostic(e)
        if d is None:
            print("patina: internal error (a bug in patina, not in the recipe):", file=sys.stderr)
            traceback.print_exc()
            return EXIT_INTERNAL
        if getattr(args, "json", False):
            print(dumps_json([d], None))
        else:
            print(format_text([d]), file=sys.stderr)
        return EXIT_RECIPE
    except Exception:
        print("patina: internal error (a bug in patina, not in the recipe):", file=sys.stderr)
        traceback.print_exc()
        return EXIT_INTERNAL


if __name__ == "__main__":
    from patina.cli import main as run     # this file runs as __main__: the errors raised elsewhere are those of patina.cli

    sys.exit(run())
