"""`patina check` for asset recipes, `patina mesh` (build the geometry in the Blender worker), `patina bake`
(UV-space maps, AO, edge distance) and the 3D contact sheet (`patina sheet FILE.asset`).

    patina check  crate.asset [--json]
    patina mesh   crate.asset [--json] [-o crate.npz] [--no-cache] [--allow-blender-version]
    patina bake   crate.asset [--size N] [--maps ao,edge_convex,edge_concave] [-o DIR] [--json] [--no-cache]
    patina sheet  crate.asset [--mode clay|wire|normals|uv_checker|parts|textured|uv_layout|ghost|all]
                  [--texture ao|edge_convex|edge_concave|IMAGE.png] [--figure] [--size N] [-o out.png] [--json]
                  [--focus PART | --focus x0,y0,z0,x1,y1,z1]   (close-up of one part or a box in metres)

`patina mesh` also takes an asset IR document (`.json` with `"kind": "asset"`).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from patina.core.diagnostics import (Diagnostic, dumps_json, format_text, has_errors, missing_file_hint, summary,
                                     to_json)

EXIT_OK, EXIT_RECIPE, EXIT_INTERNAL = 0, 1, 2
MESH_SIDE_LATER = ("E212", "E302")   # texture-side items reported by an asset compile


# real file -> the name it compiles under, so relative paths in it (triplanar tiles, capture files) resolve
# from another folder. The MCP server saves recipe text in its own folder and registers the folder the agent
# named (base_dir) here.
SOURCE_NAMES: dict[str, str] = {}


def compile_any(path: str):
    """AssetResult for a .asset file or an asset IR .json document."""
    from patina.lang.asset import AssetResult, compile_asset_file

    p = Path(path)
    alias = SOURCE_NAMES.get(str(p.resolve())) if SOURCE_NAMES else None
    if alias is not None and p.is_file():
        return compile_asset_file(path, display_name=alias)
    if not p.is_file():
        return AssetResult(None, [Diagnostic("E601", f"no such file: {path}", missing_file_hint(path), path)], path)
    if p.suffix == ".json":
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            return AssetResult(None, [Diagnostic("E100", f"not valid JSON: {e}", None, path)], path)
        if not isinstance(doc, dict) or doc.get("kind") != "asset" or not isinstance(doc.get("mesh") or doc.get("model"), dict):
            return AssetResult(None, [Diagnostic("E216", "this IR document is not an asset (no \"kind\": \"asset\" "
                                                         "with a \"mesh\" or \"model\" record)", None, path)], path)
        return AssetResult(doc, [], path, mesh_ok=True)
    return compile_asset_file(path)


def check_asset(path: str):
    """(ok, diagnostics, ir hash or None, part count or None, AssetResult) like cli.check_recipe."""
    from patina.lang.asset import asset_hash

    r = compile_any(path)
    h = asset_hash(r.ir) if r.ir else None
    n = len((r.mesh or r.model)["parts"]) if r.ir else None
    return r.ok, r.diagnostics, h, n, r


def cmd_check_asset(a) -> int:
    ok, diags, h, n, r = check_asset(a.file)
    if ok and r.model:
        from patina.model import cli_model

        return cli_model.cmd_check(a, r)
    if a.json:
        print(dumps_json(diags, h))
        return EXIT_OK if ok else EXIT_RECIPE
    if diags:
        print(format_text(diags))
    if not ok:
        mesh_only_later = h is not None and r.mesh_ok and \
            all(d.code in MESH_SIDE_LATER or r.texture_side(d) for d in diags if d.is_error)
        print(f"{a.file}: {summary(diags)}")
        if mesh_only_later:
            print(f"     the mesh itself is fine ({n} parts); `patina mesh {a.file}` builds it")
        return EXIT_RECIPE
    print(f"ok: {a.file} (asset, {n} parts, ir {h[:12]})")
    return EXIT_OK


# --------------------------------------------------------------------------- worker errors -> diagnostics


def worker_diagnostic(e, r, file: str) -> Diagnostic:
    """Map a WorkerError to a user diagnostic (internals 5.3 table)."""
    span = r.part_spans.get(e.where) if e.where and r is not None else None
    msg = e.message
    if e.code == "E_GEOMETRY":
        code = "E402" if "boolean" in msg else "E411"
        return Diagnostic(code, msg, "check the sizes and positions of the shapes" if code == "E411" else
                          "make sure both shapes are closed and overlap", file, span)
    if e.code == "E_ARG":
        return Diagnostic("E411", msg, "the Blender worker refused this shape", file, span)
    if e.code == "E_BLENDER_VERSION":
        return Diagnostic("E412", msg, "use the pinned Blender (scripts/fetch_toolchain.sh blender), or pass "
                                       "--allow-blender-version", file)
    if e.code in ("E_NO_BLENDER", "E_NO_RUNTIME_DIR"):
        return Diagnostic("E413", msg, None, file)
    if e.code == "E_OP_FAILED":
        return Diagnostic("E506", "the Blender worker hit a bug: " + msg, "this is a patina bug; please report it",
                          file, span, data={"traceback": e.traceback} if e.traceback else None)
    return Diagnostic("E504", msg, "the next call starts a fresh worker; if it repeats, see the worker log",
                      file, data={"worker_code": e.code})


FACET_MAX_DEG = 40.0       # sharper turns between faces are real edges (hex nuts: 60), not facets
FACET_SHARE = 0.5          # W417 when facet strips make at least this share of a part's area
FACET_WIDTH = 0.05         # a strip narrower than this (metres, the default edge_max) is all edge wear


def _smooth_patches(T, nv: int):
    """Triangle -> patch label: triangles joined through shared vertex indices. The frozen mesh splits
    vertices at sharp edges, so a patch is a smooth surface bounded by sharp edges (or open edges)."""
    import numpy as np

    lab = np.arange(nv)
    for _ in range(4096):
        m = lab[T].min(1)
        new = lab.copy()
        np.minimum.at(new, T.ravel(), np.repeat(m, 3))
        new = new[new]
        if np.array_equal(new, lab):
            break
        lab = new
    return lab[T[:, 0]]


def facet_warnings(b, file: str) -> list[Diagnostic]:
    """W417: parts whose curved surface is made of narrow facets turning more than edge_angle, so every facet
    edge is a sharp convex edge and edge wear (prop.edge_convex) covers the whole part. A facet strip: a smooth patch narrower than FACET_WIDTH whose
    border is mostly convex sharp edges under FACET_MAX_DEG."""
    import math

    import numpy as np

    a = b.arrays
    seg, cvx, spart, nrm = a["sharp_segments"], a["sharp_convex"], a["sharp_part"], a["sharp_normals"]
    if not len(seg):
        return []
    edge_angle = float(b.header.get("edge_angle_deg", 20.0))
    cosang = np.clip(np.einsum("ij,ij->i", nrm[:, :3].astype(np.float64), nrm[:, 3:].astype(np.float64)), -1, 1)
    ang = np.degrees(np.arccos(cosang))
    facet = (cvx == 1) & (ang <= FACET_MAX_DEG)
    if facet.sum() < 6:
        return []
    P = a["position"].astype(np.float64)
    T = a["triangles"].astype(np.int64)
    tp = a["tri_part"]
    q = 1e-5

    def keys(p0, p1):
        """Order-free byte keys of edges (n x 3 endpoints each), rounded to 10 micrometres."""
        k0 = np.round(p0 / q).astype(np.int64)
        k1 = np.round(p1 / q).astype(np.int64)
        first = ((k0[:, 0] < k1[:, 0]) | ((k0[:, 0] == k1[:, 0]) & ((k0[:, 1] < k1[:, 1]) |
                 ((k0[:, 1] == k1[:, 1]) & (k0[:, 2] <= k1[:, 2])))))[:, None]
        lo, hi = np.where(first, k0, k1), np.where(first, k1, k0)
        return np.ascontiguousarray(np.concatenate([lo, hi], 1)).view(np.dtype((np.void, 48))).ravel()

    fk = set(keys(seg[facet, :3].astype(np.float64), seg[facet, 3:].astype(np.float64)).tolist())
    patch = _smooth_patches(T, len(P))
    v = P[T]
    area = 0.5 * np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1)
    # border edges of the patches: index edges used by one triangle
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    et = np.tile(np.arange(len(T)), 3)
    es = np.sort(e, 1)
    _, inv, cnt = np.unique(es, axis=0, return_inverse=True, return_counts=True)
    border = cnt[inv.ravel()] == 1
    be, bt = e[border], et[border]
    blen = np.linalg.norm(P[be[:, 1]] - P[be[:, 0]], axis=1)
    bfac = np.fromiter((k in fk for k in keys(P[be[:, 0]], P[be[:, 1]]).tolist()), bool, len(be))
    npatch = int(patch.max()) + 1
    p_area = np.bincount(patch, area, npatch)
    p_per = np.bincount(patch[bt], blen, npatch)
    p_fac = np.bincount(patch[bt], blen * bfac, npatch)
    width = 2.0 * p_area / np.maximum(p_per, 1e-12)
    strip = (p_fac >= 0.8 * p_per) & (p_per > 0) & (width < FACET_WIDTH)
    # a facet of a curve sits between facets like it: at least two neighbours across its facet edges have a
    # width within a factor of 2 (a flat rib face between thin bevel strips is not a facet)
    bk = keys(P[be[:, 0]], P[be[:, 1]]).tolist()
    by_key: dict = {}
    for k, f, pt in zip(bk, bfac.tolist(), patch[bt].tolist()):
        if f:
            by_key.setdefault(k, set()).add(pt)
    alike = np.zeros(npatch, np.int64)
    for ps in by_key.values():
        if len(ps) != 2:
            continue
        x, y = ps
        if strip[x] and strip[y] and 0.5 <= width[x] / max(width[y], 1e-12) <= 2.0:
            alike[x] += 1
            alike[y] += 1
    strip &= alike >= 2
    tri_strip = strip[patch]
    out = []
    for pi, name in enumerate(b.header["parts"]):
        on = tp == pi
        total = float(area[on].sum())
        if total <= 0:
            continue
        share = float(area[on & tri_strip].sum() / total)
        sel = facet & (spart == pi)
        if share < FACET_SHARE or sel.sum() < 6:
            continue
        fa = float(np.median(ang[sel]))
        segs = int(math.ceil(360.0 / (edge_angle * 0.8) / 4.0) * 4)
        out.append(Diagnostic(
            "W417", f"part '{name}': {share:.0%} of its surface is narrow facets whose edges turn about {fa:.0f} "
                    f"degrees, more than edge_angle {edge_angle:g}, so every facet edge is a sharp convex edge: "
                    "normals split there (it looks faceted) and edge wear (prop.edge_convex) covers the whole part",
            f"use more segments on its curves (about {segs} or more for a full circle, so each facet turns less "
            f"than {edge_angle:g} degrees), or raise mesh(edge_angle={int(math.ceil(fa / 5.0 + 1) * 5)})",
            file, data={"part": name, "share": round(share, 3), "facet_angle": round(fa, 1),
                        "edges": int(sel.sum()), "segments": segs}))
    return out


def mesh_warnings(s: dict, file: str, b=None, kind: str = "prop") -> list[Diagnostic]:
    from patina.mesh.report import BUDGET, MEANT

    out = []
    if s["triangles"] > BUDGET[kind]:
        out.append(Diagnostic("W410", f"the mesh has {s['triangles']} triangles, over the budget of "
                                      f"{BUDGET[kind]} for {MEANT[kind]}", "lower segment counts or subdivision levels", file,
                              data={"triangles": s["triangles"], "budget": BUDGET[kind]}))
    if not s["manifold"]:
        out.append(Diagnostic("W411", f"the mesh is not closed: {s['boundary_edges']} open edges, "
                                      f"{s['nonmanifold_edges']} edges shared by more than two triangles",
                              "fine for a plane or an open lathe; AO and booleans expect closed parts. A lathe "
                              "with angle below 360 is open at both cut ends: for closed segments intersect a full "
                              "lathe with extruded wedges (describe_node lathe)", file,
                              data={"boundary_edges": s["boundary_edges"],
                                    "nonmanifold_edges": s["nonmanifold_edges"]}))
    if s["degenerate_triangles"]:
        out.append(Diagnostic("W412", f"{s['degenerate_triangles']} triangles have no area",
                              "check for zero-size shapes or profile points that coincide", file,
                              data={"count": s["degenerate_triangles"]}))
    if b is not None:
        out += facet_warnings(b, file)
    return out


def summary_text(file: str, b, s: dict) -> str:
    def v3(x):
        return "(" + ", ".join(f"{c:.4f}" for c in x) + ")"

    sz = s["bounds"]["size"]
    se = s["sharp_edges"]
    lines = [
        f"built {file} in {b.ms:.0f} ms ({'from the disk cache' if b.cached else 'Blender ' + s['blender']})",
        f"triangles  {s['triangles']}  (vertices {s['vertices']})",
        "parts      " + ", ".join(f"{k} {v}" for k, v in s["parts"].items()),
        "materials  " + ", ".join(f"{k} {v}" for k, v in s["materials"].items()),
        f"bounds     min {v3(s['bounds']['min'])}  max {v3(s['bounds']['max'])}",
        f"size       {sz[0]:.4f} x {sz[1]:.4f} x {sz[2]:.4f} m",
        f"sharp      {se['total']} edges ({se['convex']} convex, {se['concave']} concave) in {se['groups']} groups, "
        f"edge angle {s['edge_angle_deg']:g} degrees",
        "manifold   " + ("yes (every edge has two triangles)" if s["manifold"] else
                         f"no ({s['boundary_edges']} open edges, {s['nonmanifold_edges']} non-manifold)"),
    ]
    return "\n".join(lines)


def cmd_mesh(a) -> int:
    if a.file.endswith(".py"):
        from patina.shape.cli import cmd_mesh as run

        return run(a)
    from patina.mesh.build import build_record
    from patina.mesh.client import WorkerError

    r = compile_any(a.file)
    if r.model:
        from patina.model import cli_model

        return cli_model.cmd_mesh(a, r)
    later = [d for d in r.diagnostics if d.code in MESH_SIDE_LATER or r.texture_side(d)]
    blocking = [d for d in r.diagnostics if d not in later]
    if r.ir is None or not r.mesh_ok or has_errors(blocking):
        diags = blocking or r.diagnostics
        if a.json:
            print(dumps_json(diags))
        else:
            print(format_text(diags), file=sys.stderr)
            print(f"{a.file}: {summary(diags)}", file=sys.stderr)
        return EXIT_RECIPE
    try:
        b = build_record(r.build_record(), use_cache=not a.no_cache,
                         allow_blender_version=a.allow_blender_version)
    except WorkerError as e:
        d = worker_diagnostic(e, r, a.file)
        if a.json:
            print(dumps_json(blocking + [d]))
        else:
            print(format_text(blocking + [d]), file=sys.stderr)
        return EXIT_INTERNAL if d.code in ("E504", "E506", "E413") else EXIT_RECIPE
    s = b.summary()
    from patina.mesh import report
    from patina.mesh.build import topology

    net, kind = topology(b), a.budget or "prop"
    warns = (blocking + mesh_warnings(s, a.file, b, kind) + [Diagnostic(c, m, None, a.file) for c, m in b.warnings]
             + [Diagnostic(c, what, hint, a.file) for c, what, hint in report.findings(net, kind)])
    out_path = None
    if a.o:
        out_path = b.save_npz(a.o)
    if a.json:
        doc = to_json(warns)
        doc.update({"file": a.file, "mesh_hash": r.mesh_hash, "cached": b.cached, "ms": round(b.ms, 1),
                    "summary": s, "topology": net, "npz": str(out_path) if out_path else None,
                    "not_yet": [d.to_json() for d in later]})
        print(json.dumps(doc, indent=2))
        return EXIT_OK
    print(summary_text(a.file, b, s))
    print("\n".join(report.lines(net, kind)))
    if warns:
        print(format_text(warns))
    if later:
        print(f"note: {len(later)} problems in the texture half (`patina check` lists them)")
    if out_path:
        print(f"wrote {out_path}")
    return EXIT_OK


# --------------------------------------------------------------------------- bake and 3D sheet

# the 3D sheet bakes and rasterises at the atlas resolution unless --size is given


def _fail(diags, a, internal=False) -> int:
    if a.json:
        print(dumps_json(diags))
    else:
        print(format_text(diags), file=sys.stderr)
        print(f"{a.file}: {summary(diags)}", file=sys.stderr)
    return EXIT_INTERNAL if internal else EXIT_RECIPE


def map_image(name: str, arr, max_distance: float = 0.05):
    """8-bit preview of a bake map: AO as is, edge distance over 0..max_distance (black at the edge)."""
    import numpy as np
    from PIL import Image

    if name in ("edge_convex", "edge_concave"):
        a = np.clip(arr / max_distance, 0, 1)
    else:
        a = np.clip(arr, 0, 1)
    return Image.fromarray(np.round(a * 255).astype(np.uint8), "L")


def cmd_bake(a) -> int:
    """The standard maps of a shape, an .asset or a mesh from elsewhere, as pictures (patina.mesh.baked)."""
    import time

    from patina.mesh import baked as BD
    from patina.mesh import pipeline as PL
    from patina.shape.run import ShapeFailed, is_shape

    t0, p = time.perf_counter(), Path(a.file)
    asset = p.suffix.lower() in (".asset", ".json")
    old, wanted = [], []
    for m in [m.strip() for m in (a.maps or ",".join(BD.SEVEN)).split(",") if m.strip()]:
        if m in PL.BAKE_MAPS and (asset or m != "ao"):
            if not asset:
                return _fail([Diagnostic("E410", f"{m} is a map of an .asset; in a shape's recipe it is thing.{m}", "maps: " + ", ".join(BD.SEVEN + BD.MORE), a.file)], a)
            old.append(m)
            continue
        try:
            wanted.append(BD.asked({"ao": "ambient_occlusion"}.get(m, m)))
        except ValueError as e:
            return _fail([Diagnostic("E410", str(e), "a radius goes behind a colon, metres or a size: curvature:0.008, curvature:large" + (". Also: " + ", ".join(PL.BAKE_MAPS) if asset else ""), a.file)], a)
    out, warned, more, files, names = Path(a.o) if a.o else p.with_name(f"{p.stem}.bake"), [], {}, [], []
    if asset:
        try:
            st = PL.prepare_file(a.file, size=a.size, bakes=old, use_cache=not a.no_cache, allow_blender_version=a.allow_blender_version)
        except PL.PipelineError as e:
            return _fail(e.diagnostics, a, e.internal)
        sheets, size, names, warned, more = [BD.of_asset(st)[0]], st.size, list(st.mesh.parts), st.warnings, {"report": st.report()}
        sheets[0].maps = dict(st.maps.maps)
        files = _old_bakes(st, old, out)
    else:
        from patina.core.diagnostics import missing_file_hint
        from patina.shape.model import Model
        from patina.shape.net import ShapeError

        if not p.is_file():
            return _fail([Diagnostic("E601", f"no such file: {a.file}", missing_file_hint(a.file), a.file)], a)
        try:
            if is_shape(a.file):
                from patina.shape.cli import _built, _load

                m = _load(a)
                M = _built(m, a)
            else:
                from patina.shape.read import read

                m = Model()
                m.add(p.stem, read(p.resolve(), scale=a.scale, up=a.up))
                M = m.build(0)
            sheets = BD.of_model(M)
        except ShapeFailed as e:
            return _fail(e.diagnostics, a)
        except ShapeError as e:
            return _fail([Diagnostic("E441", str(e), None, a.file)], a)
        size = a.size or BD.OWN
        names = list(dict.fromkeys(n for x in M.meshes for n, _, _ in x.parts))
    made, legend = BD.write(sheets, out, wanted, size, raw=a.raw, look=not a.flat, names=names)
    files += [str(f) for f in made]
    took = time.perf_counter() - t0
    if a.json:
        doc = to_json(warned)
        doc.update({"file": a.file, "out": str(out), "files": files, "size": size, "ids": legend, "seconds": round(took, 1), "mm_per_pixel": {s.name or p.stem: round(1000 / s.density(size), 3) for s in sheets}, **more})
        print(json.dumps(doc, indent=2))
        return EXIT_OK
    if asset:
        adapter = ""
        if st.edges is not None:
            from patina.core.device import default_device

            adapter = default_device()[0].device
        for line, _ in readout_lines(st, adapter=adapter):
            print(line)
    for s in sheets:
        print(f"{s.name or p.stem}: {size} x {size} pixels, one covers {1000 / s.density(size):.3g} mm")
    if legend and any(n == "id" for n, _ in wanted):
        print("id: " + ", ".join(f"{k} {v}" for k, v in list(legend.items())[:24]) + (f" and {len(legend) - 24} more in id.json" if len(legend) > 24 else ""))
    print(f"wrote {len(files)} files to {out} in {took:.0f} s" + ("" if a.flat else "; on_object/ shows each map as it lies on the thing"))
    return EXIT_OK


def _old_bakes(st, names, out: Path) -> list[str]:
    """What an .asset asks Blender for: ao and the distances to sharp edges, as numbers and as pictures, and its raster maps."""
    if not names:
        return []
    import numpy as np

    from patina.mesh import raster as R

    out.mkdir(parents=True, exist_ok=True)
    files = []
    for name in names:
        arr = st.field(name)
        np.save(out / f"{name}.npy", arr, allow_pickle=False)
        map_image(name, arr, st.edges.settings.max_distance if st.edges else 0.05).save(out / f"{name}.png")
        files += [str(out / f"{name}.npy"), str(out / f"{name}.png")]
    return files + [str(x) for x in R.save_previews(st.maps, out, st.mesh)]


def readout_lines(st, extra_ms: dict | None = None, adapter: str = "") -> list[tuple[str, tuple]]:
    """The 3D sheet's readout (and `patina bake`'s text output)."""
    import numpy as np

    from patina.mesh.build import TRIANGLE_BUDGET
    from patina.preview.sheet import DIM, FG, diag_lines

    m = st.mesh
    lo = m.position.astype(np.float64).min(0)
    hi = m.position.astype(np.float64).max(0)
    sz = hi - lo
    tp = np.bincount(m.tri_part, minlength=len(m.parts))
    out = [(f"{st.file}: {m.n_triangles} triangles (budget {TRIANGLE_BUDGET}), {m.n_vertices} vertices, "
            f"{m.n_sharp} sharp edges; parts " + ", ".join(f"{n} {int(c)}" for n, c in zip(m.parts, tp)) +
            "; materials " + ", ".join(m.materials), FG),
           (f"size {sz[0]:.4f} x {sz[1]:.4f} x {sz[2]:.4f} m; bounds min ({lo[0]:+.4f}, {lo[1]:+.4f}, {lo[2]:+.4f}) "
            f"max ({hi[0]:+.4f}, {hi[1]:+.4f}, {hi[2]:+.4f})", FG)]
    lay = st.layout
    ratios = [i.ratio for i in lay.islands if i.uv_area_texels >= 64]
    worst = max(ratios, key=lambda r: abs(r - 1)) if ratios else 1.0
    ov = getattr(st, "overlap_at_pack", None)
    ov_txt = f"; overlap {ov} texels at {lay.resolution}" if ov is not None else ""
    out.append((f"UV atlas {lay.resolution} px, padding {lay.settings.padding}, {len(lay.islands)} islands, "
                f"density {lay.texel_density:.1f} px/m (at {lay.resolution}), utilisation "
                f"{lay.utilization:.2f}, worst island density x{worst:.2f}{ov_txt}", FG))
    if st.ao is not None:
        r = st.ao.report()
        out.append((f"AO (Cycles, CPU) {r['size']} px, {r['samples']} samples, seed {r['seed']}, ray length "
                    f"{r['distance_m']} m, {r['filled_texels']} border texels filled"
                    f"{', from the cache' if r['cached'] else ''}; mean "
                    f"{float(st.ao.ao[st.maps['coverage'] > 0].mean()):.3f}", FG))
    if st.edges is not None:
        e = st.edges
        cov = st.maps["coverage"] > 0
        near = lambda x: float(np.mean(x[cov] < e.settings.max_distance))  # noqa: E731
        out.append((f"edges: {e.segments} sharp segments, capped at {e.settings.max_distance} m; texels within "
                    f"reach: convex {near(e.convex):.0%}, concave {near(e.concave):.0%}", FG))
    g = st.ghost_report
    if g is not None:
        gs, ms = g["ghost_bounds"]["size"], g["mesh_bounds"]["size"]
        out.append((f"ghost {g['file']} {g['prim']} ({g['profile']}): size {gs[0]:.4f} x {gs[1]:.4f} x "
                    f"{gs[2]:.4f} m; ours {ms[0]:.4f} x {ms[1]:.4f} x {ms[2]:.4f} m; difference "
                    + ", ".join(f"{'xyz'[i]} {g['size_difference'][i]:+.4f} m ({g['size_difference_pct'][i]:+.1f}%)"
                                for i in range(3)), FG))
        gb, mb = g["ghost_bottom_centre_from_pivot"], g["mesh_bottom_centre_from_pivot"]
        al = g["align_to"]
        out.append((f"pivot: ghost bottom centre at ({gb[0]:+.4f}, {gb[1]:+.4f}, {gb[2]:+.4f}) m from the pivot, ours "
                    f"at ({mb[0]:+.4f}, {mb[1]:+.4f}, {mb[2]:+.4f}); "
                    + (f"align_to({al['anchor']}, {al['axes']}) moved the mesh by "
                       f"({al['offset'][0]:+.4f}, {al['offset'][1]:+.4f}, {al['offset'][2]:+.4f}) m"
                       if al else "no align_to") +
                    f"; boxes differ by up to {g['max_abs_box_difference']:.4f} m", FG))
    out += diag_lines([d.to_json() for d in st.warnings])
    times = dict(st.timings, **(extra_ms or {}))
    out.append(("device " + (adapter or "?") + "; time " +
                " | ".join(f"{k} {v:.0f} ms" for k, v in times.items()), DIM))
    return out


def preview_dilate(arr, covered, rings: int = 4):
    """Copy covered texels into the empty gutter around them, for display only.

    Bilinear sampling in the 3D preview otherwise mixes the zero gutter into thin
    islands (bevel strips), which shows as dark lines that are not in the bake.
    The baked maps on disk keep their gutter as is."""
    import numpy as np

    out = np.array(arr, np.float32, copy=True)
    have = np.array(covered, bool, copy=True)
    for _ in range(rings):
        acc = np.zeros_like(out)
        cnt = np.zeros(out.shape, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                v = np.roll(np.roll(out, dy, 0), dx, 1)
                h = np.roll(np.roll(have, dy, 0), dx, 1)
                acc += np.where(h, v, 0)
                cnt += h
        new = (~have) & (cnt > 0)
        if not new.any():
            break
        out[new] = acc[new] / cnt[new]
        have |= new
    return out


def scene_of(st, mode: str, texture: str | None, figure: bool):
    """The Scene3D of an AssetState for one sheet."""
    import numpy as np

    from patina.preview import mesh3d as M3

    sc = M3.Scene3D(mesh=M3.Mesh3D.from_frozen(st.mesh), figure=figure, atlas_size=st.layout.resolution,
                    overlap=getattr(st, "overlap_map", None))
    if st.ghost is not None:
        sc.ghost = M3.Mesh3D(st.ghost.points, st.ghost.triangles)
    if mode in ("textured", "all"):
        name = texture or "ao"
        if name in ("ao", "edge_convex", "edge_concave"):
            arr = st.field(name)
            if name != "ao":
                arr = np.clip(arr / st.edges.settings.max_distance, 0, 1)
            sc.texture = preview_dilate(arr, st.maps.maps["coverage"] > 0)
            sc.texture_lit = False
            sc.texture_name = name
        else:
            from PIL import Image

            img = np.asarray(Image.open(name).convert("RGB"), np.float32) / 255.0
            sc.texture = img
            sc.texture_lit = True
            sc.texture_name = Path(name).name
    return sc


NEAR = 0.03                                              # metres from a place to the sides of the box round it


def parse_focus(v):
    """--focus / focus=: a part name, a box as six numbers x0, y0, z0, x1, y1, z1 (metres), or a place as three: what one sees there from 10 cm away."""
    from patina.mesh import pipeline as PL

    if v is None or v == "":
        return None
    if isinstance(v, str):
        parts = [x for x in v.replace(";", ",").split(",") if x.strip()]
        if len(parts) in (3, 6):
            try:
                v = [float(x) for x in parts]
            except ValueError:
                return v.strip()
        else:
            return v.strip()
    try:
        box = [float(x) for x in v]
    except (TypeError, ValueError):
        box = []
    if len(box) == 3:
        box = [*(x - NEAR for x in box), *(x + NEAR for x in box)]
    if len(box) != 6 or not all(np.isfinite(box)) or any(box[i] >= box[i + 3] for i in range(3)):
        raise PL.PipelineError([Diagnostic("E205", f"focus {v!r} is not a part name, a place (x, y, z) or a box (x0, y0, z0, x1, "
                                                   "y1, z1) in metres with x0 < x1, y0 < y1, z0 < z1",
                                           'focus="lid" or focus=[-0.1, -0.2, 0.3, 0.1, 0.0, 0.5]')])
    return box


def apply_focus(sc, st, focus, file: str, width: int) -> str:
    """Restrict a sheet's scene to a part or a box (a close-up) and say so in one readout line."""
    import numpy as np

    from patina.lang.sig import suggest
    from patina.mesh import pipeline as PL
    from patina.preview import mesh3d as M3

    f = parse_focus(focus)
    names = list(st.mesh.parts)
    if isinstance(f, str):
        if f not in names:
            sug = suggest(f, names)
            raise PL.PipelineError([Diagnostic("E401", f"focus: unknown part name '{f}'",
                                               (f"did you mean '{sug[0]}'? " if sug else "") + "parts: "
                                               + ", ".join(names), file, data={"name": f, "valid": names})])
        sub, lo, hi = M3.focus_mesh(sc.mesh, part=names.index(f))
        what = f"part '{f}'"
    else:
        sub, lo, hi = M3.focus_mesh(sc.mesh, box=(f[:3], f[3:]))
        what = "box (" + ", ".join(f"{x:g}" for x in f[:3]) + ") to (" + ", ".join(f"{x:g}" for x in f[3:]) + ") m"
        if len(sub.triangles) == 0:
            raise PL.PipelineError([Diagnostic("E205", f"focus: no triangle of the mesh lies in the {what}",
                                               "the readout of a full sheet gives the mesh's bounds", file)])
    sc.mesh = sub
    lo, hi = np.asarray(lo, np.float64), np.asarray(hi, np.float64)
    if not isinstance(f, str) and len(sub.triangles):
        # frame what is really inside the box: a box drawn generously around a leg still zooms on the leg
        used = np.asarray(sub.position, np.float64)[np.unique(np.asarray(sub.triangles, np.int64))]
        lo, hi = np.maximum(lo, used.min(0)), np.minimum(hi, used.max(0))
        hi = np.maximum(hi, lo + 1e-4)
        sc.caps = True                       # the cut faces show the inside: draw it as a neutral cap
    sc.focus = (lo, hi)
    sc.figure = False
    panel = (width // 3)
    scales = M3.view_scales(sc, panel)
    left = "the rest of the mesh is left out" if isinstance(f, str) else \
        "the mesh is cut open at the box's sides (cut faces in flat grey); what lies outside is left out"
    return (f"close-up of the {what}: {len(sub.triangles)} triangles shown ({left}), framed on "
            f"{hi[0] - lo[0]:.3f} x {hi[1] - lo[1]:.3f} x {hi[2] - lo[2]:.3f} m; px per mm: "
            + ", ".join(f"{v} {s:.2f}" for v, s in scales.items())
            + " (each flat view fits its own two axes; a larger width= or a smaller box zooms further)")


def make_asset_sheet(a):
    """Render the 3D sheet of a.file; returns (Rendered, out path, JSON report, AssetState, readout lines).
    With ``a.against`` (an earlier recipe) the sheet is an A/B comparison (make_asset_ab_sheet)."""
    if getattr(a, "against", None):
        return make_asset_ab_sheet(a)
    import time

    from patina.preview import mesh3d as M3

    sc, st, lines, rec, mode = asset_scene(a, a.file)
    t0 = time.perf_counter()
    res = M3.render_views(sc, mode=mode, width=a.width if a.width is not None else 1536, title=f"{a.file}: {mode}", lines=lines)
    st.timings["sheet"] = (time.perf_counter() - t0) * 1000
    p = Path(a.file)
    out = Path(a.o) if a.o else p.with_name(f"{p.stem}.{mode}.sheet.png")
    rep = st.report()
    rep["mode"] = mode
    rep["overlap_texels_at_pack"] = st.overlap_at_pack
    rep["device"] = rec.device
    return res, out, rep, st, lines


AB_MODES_REFUSED = ("all", "uv_layout")


def make_asset_ab_sheet(a):
    """The A/B sheet of an asset: a.against (A, the earlier recipe) and a.file (B) in the same mode, size and
    focus, one row per view (3/4 front, front, right, 3/4 back): A, B and what changed. The readout is B's,
    then how much each view changed and A's warnings."""
    import time

    from patina.mesh import pipeline as PL
    from patina.preview import mesh3d as M3
    from patina.preview.sheet import DIM, FG

    mode = a.mode or "clay"
    if mode in AB_MODES_REFUSED:
        raise PL.PipelineError([Diagnostic("E213", f"against= does not work with mode {mode!r}",
                                           "compare one 3D mode: clay, wire, parts, textured, material, ...",
                                           a.file)])
    if not Path(a.against).is_file():
        raise PL.PipelineError([Diagnostic("E601", f"against: no such file {a.against}",
                                           "pass the earlier recipe (text or a .asset path), not its PNG", a.file)])
    if not str(a.against).endswith((".asset", ".json")):
        raise PL.PipelineError([Diagnostic("E213", f"against: {a.against} is not an asset recipe",
                                           "pass the earlier .asset recipe (copy it before each edit), not an image",
                                           a.file)])
    sc_b, st_b, lines_b, rec, _ = asset_scene(a, a.file)
    sc_a, st_a, lines_a, _, _ = asset_scene(a, a.against)
    width = a.width if a.width is not None else 1536
    t0 = time.perf_counter()
    res, stats = M3.render_ab_views(sc_a, sc_b, mode=mode, width=width,
                                    title=f"A/B {mode}: A = {a.against}, B = {a.file}", lines=None)
    changed = ", ".join(f"{M3.VIEW_TITLES[v]} {x['changed']:.1%}" for v, x in stats.items())
    codes_a = sorted({d.code for d in st_a.warnings})
    codes_b = sorted({d.code for d in st_b.warnings})
    head = [(f"A/B: columns A (against: {a.against}), B (this recipe), changed (B in grey, the change in red, "
             f"4x); both sides share one frame", FG),
            (f"changed pixels per view: {changed}", FG),
            ("warnings: A " + (", ".join(codes_a) or "none") + "; B " + (", ".join(codes_b) or "none"), FG)]
    a_extra = [x for x in lines_a if x[0].lstrip().startswith(("layer ", "memory"))][:12]
    lines = head + [("B (this recipe):", DIM)] + lines_b + ([("A (against):", DIM)] + a_extra if a_extra else [])
    res = _with_lines(res, lines)
    st_b.timings["sheet"] = (time.perf_counter() - t0) * 1000
    p = Path(a.file)
    out = Path(a.o) if a.o else p.with_name(f"{p.stem}.{mode}.ab.sheet.png")
    rep = st_b.report()
    rep.update(mode=mode, overlap_texels_at_pack=st_b.overlap_at_pack, device=rec.device, against=str(a.against),
               ab_views=stats, warnings_a=codes_a)
    st_b.warnings = list(st_b.warnings)
    return res, out, rep, st_b, lines


def _with_lines(res, lines):
    """A rendered sheet with readout lines added under it (as render_views does)."""
    from PIL import Image, ImageDraw

    from patina.preview.mesh3d import Rendered, _font
    from patina.preview.sheet import _wrap

    sheet = res.image
    f = _font(14)
    wrapped = _wrap(lines, f, sheet.width - 16)
    lh = 18
    out = Image.new("RGB", (sheet.width, sheet.height + 12 + lh * len(wrapped) + 8), (24, 25, 28))
    out.paste(sheet, (0, 0))
    d2 = ImageDraw.Draw(out)
    y = sheet.height + 10
    for text, colour in wrapped:
        d2.text((8, y), text, fill=colour, font=f)
        y += lh
    return Rendered(out, res.ms)


def asset_scene(a, file: str):
    """The Scene3D, AssetState, readout lines, device record and mode of one asset sheet of ``file`` with the
    settings in ``a`` (mode, texture, size, figure, focus, width, no_cache, worker)."""
    import time

    from patina.mesh import pipeline as PL
    from patina.mesh import raster as R
    from patina.preview import mesh3d as M3

    mode = a.mode or "clay"
    if mode not in M3.MODES + M3.MATERIAL_MODES + ("all",):
        raise PL.PipelineError([Diagnostic("E205", f"unknown sheet mode {mode!r}",
                                           "modes: " + ", ".join(M3.MODES + M3.MATERIAL_MODES + ("all",)), file)])
    tex = a.texture
    bakes = []
    if mode in ("textured", "all"):
        name = tex or "ao"
        if name in PL.BAKE_MAPS:
            bakes.append(name)
        elif not Path(name).is_file():
            raise PL.PipelineError([Diagnostic("E601", f"--texture {name}: not a bake map and no such image file",
                                               "bake maps: " + ", ".join(PL.BAKE_MAPS), file)])
    material = None
    if mode in M3.MATERIAL_MODES:
        from patina.tex.atlas_cli import asset_material_state, material_lines, seam_summary

        st, mres, mwarns = asset_material_state(file, a.size, use_cache=not a.no_cache,
                                                worker=getattr(a, "worker", None))
        st.warnings = list(st.warnings) + [w for w in mwarns if w not in st.warnings]
        material = mres.fields
    else:
        st = PL.prepare_file(file, size=a.size, bakes=bakes, use_cache=not a.no_cache, uv_fallback=True,
                             worker=getattr(a, "worker", None))
    t0 = time.perf_counter()
    lay = st.layout
    if st.size == lay.resolution:
        ov = st.maps.overlap
    else:
        ov = R.rasterize(st.mesh, min(lay.resolution, R.MAX_SIZE)).overlap
    st.overlap_map = ov
    st.overlap_at_pack = int((ov > 1).sum())
    if st.overlap_at_pack:
        st.warnings.append(Diagnostic("W420", f"UV overlap: {st.overlap_at_pack} texel centres are covered by more "
                                              f"than one triangle at the pack resolution {lay.resolution}",
                                      "this is a patina bug at the pack resolution", file))
    st.timings["overlap"] = (time.perf_counter() - t0) * 1000
    from patina.core.device import default_device

    rec, _, _ = default_device()
    sc = scene_of(st, mode, tex, a.figure)
    sc.material = material
    lines = readout_lines(st, adapter=rec.device)
    focus = getattr(a, "focus", None)
    if focus is not None:
        lines.insert(0, (apply_focus(sc, st, focus, file, a.width if a.width is not None else 1536), (255, 214, 120)))
    if material is not None:
        lines += [(x, (200, 205, 215)) for x in material_lines(st, mres, seam_summary(st, mres))]
    return sc, st, lines, rec, mode


def _no_supersample(file: str) -> Diagnostic:
    return Diagnostic("E213", "--supersample is for tiling materials (.pat)", "leave it out, or raise the atlas resolution", file)


def cmd_sheet_asset(a) -> int:
    from patina.mesh import pipeline as PL

    if (a.supersample or 1) > 1:
        return _fail([_no_supersample(a.file)], a)
    r = compile_any(a.file)
    if r.model:
        from patina.model import cli_model

        return cli_model.cmd_sheet(a, r)
    try:
        res, out, rep, st, lines = make_asset_sheet(a)
    except PL.PipelineError as e:
        return _fail(e.diagnostics, a, e.internal)
    out.parent.mkdir(parents=True, exist_ok=True)
    res.image.save(out, format="PNG")
    if a.json:
        doc = to_json(st.warnings)
        doc.update({"ok": True, "image": str(out), "report": rep})
        print(json.dumps(doc, indent=2))
    else:
        for line, _ in lines:
            print(line)
        print(f"wrote {out} ({res.image.width} x {res.image.height})")
    return EXIT_OK


def cmd_export_asset(a) -> int:
    """``patina export FILE.asset``: the Remix mod and GLB of an asset (docs/asset-export.md)."""
    import os

    from patina.core.evaluator import EvaluationError
    from patina.export import ExportError
    from patina.export.asset import export_asset, lod_lines
    from patina.mesh import pipeline as PL

    if (a.supersample or 1) > 1:
        return _fail([_no_supersample(a.file)], a)
    if a.device:
        os.environ["PATINA_DEVICE"] = a.device
    if a.profile in ("png", "remix", "remix-png"):
        return _fail([Diagnostic("E603", f"profile {a.profile} is for tiling materials",
                                 "asset profiles: remix:fallout4, remix:metres", a.file)], a)
    for flag in ("key", "normal"):
        if getattr(a, flag, None):
            return _fail([Diagnostic("E603", f"--{flag} is for tiling materials, not assets",
                                     "an asset replaces a mesh: --replaces mesh_<16 hex digits>", a.file)], a)
    r = compile_any(a.file)
    if r.model:
        from patina.model import cli_model

        return cli_model.cmd_export(a, r)
    try:
        r = export_asset(a.file, a.o, size=a.size, format=a.format, profile=a.profile, replaces=a.replaces,
                         double_sided=a.double_sided, subsets=a.subsets, use_cache=not a.no_cache,
                         fallback_preset=a.interim_preset, allow_blender_version=a.allow_blender_version, lods=a.lods)
    except PL.PipelineError as e:
        return _fail(e.diagnostics, a, e.internal)
    except ExportError as e:
        return _fail([e.diagnostic], a)
    except EvaluationError as e:
        return _fail([Diagnostic(d["code"], d["message"], d.get("hint"), a.file) for d in e.diagnostics], a,
                     any(d["code"] in ("E502", "E506") for d in e.diagnostics))
    diags = [Diagnostic(w["code"], w["message"], w.get("hint"), a.file) for w in r.warnings]
    if a.json:
        print(json.dumps({"ok": True, "files": [{"path": str(f.path), "bytes": f.bytes, "kind": f.kind,
                                                 "channel": f.channel} for f in r.files],
                          "settings": r.settings, "timings": r.timings, "diagnostics": [d.to_json() for d in diags]},
                         indent=2, default=str))
        return EXIT_OK
    if diags:
        print(format_text(diags), file=sys.stderr)
    out = Path(a.o).resolve()
    s = r.settings
    print(f"wrote {len(r.files)} files to {out} ({sum(f.bytes for f in r.files) / 1e6:.2f} MB): {s['name']}, "
          f"{s['triangles']} triangles, {s['size']} px atlas, {s['profile']} ({s['units_per_metre']:g} units/m, "
          f"{s['up_axis']} up), replaces mesh_{s['mesh_hash']}{' (placeholder)' if s['placeholder_hash'] else ''}")
    for f in r.files:
        print(f"  {str(f.path.relative_to(out)):<40} {f.bytes:>12,d} bytes")
    for line in lod_lines(s):
        print(line)
    t = r.timings
    print("time " + " | ".join(f"{k[:-3]} {v:.0f} ms" for k, v in t.items()))
    return EXIT_OK


def cmd_ops(a) -> int:
    """``patina ops``: the asset language's operations (patina.lang.asset_ops; the MCP tool list_ops)."""
    from patina.lang import asset_ops as O

    if a.group and a.group not in O.GROUPS:
        print(format_text([Diagnostic("E205", f"unknown group {a.group!r}", "groups: " + ", ".join(O.GROUPS))]),
              file=sys.stderr)
        return EXIT_RECIPE
    if a.json:
        print(json.dumps(O.listing(a.group), indent=2))
    else:
        sys.stdout.write(O.listing_text(a.group))
    return EXIT_OK


def add_parsers(sub) -> None:
    c = sub.add_parser("ops", help="list the asset language: parts, profiles, methods, mesh maps, 3D noise")
    c.add_argument("--group", help="only one group: part, combiner, profile, part method, mesh, model, mesh method, "
                                   "map, texture")
    c.add_argument("--json", action="store_true", help="signatures, units and descriptions as JSON")
    c.set_defaults(fn=cmd_ops)

    c = sub.add_parser("mesh", help="build an asset recipe's mesh in the Blender worker and print a summary")
    c.add_argument("file", help="an .asset recipe or an asset IR .json")
    c.add_argument("--json", action="store_true", help="summary and diagnostics as JSON")
    c.add_argument("-o", metavar="PATH", help="write the frozen mesh (internals 6) to this .npz")
    c.add_argument("--no-cache", action="store_true", help="always rebuild; do not read or write the disk cache")
    c.add_argument("--allow-blender-version", action="store_true",
                   help="use a Blender other than the pinned 5.2 LTS")
    c.add_argument("--only", metavar="PART,PART", help="for a shape (.py): builds only these parts")
    c.add_argument("--budget", choices=("background", "prop", "hero", "vehicle", "wide"), help="what it is, for the number of triangles it may have: background 10,000, "
                   "prop 50,000, hero 100,000 (seen from near), wide 400,000 (wire, leaves); default: hero for a shape, prop for an .asset, wide for a model")
    c.set_defaults(fn=cmd_mesh)

    c = sub.add_parser("bake", help="the standard maps of a mesh as pictures: normal, world space normal, ID, ambient occlusion, curvature, position, thickness")
    c.add_argument("file", help="a shape (.py), an .asset recipe or its IR .json, or a mesh (.glb .gltf .obj .usd .npz)")
    c.add_argument("--size", type=int, default=None, help="pixels of each picture (default: 1024; for an .asset its atlas resolution)")
    c.add_argument("--maps", help="which ones, with commas between (default: normal,world_normal,id,ambient_occlusion,curvature,position,thickness). A radius or reach in metres, or a size, "
                                  "goes behind a colon: curvature:0.0005,curvature:medium,curvature:large,ambient_occlusion:0.05. Also: convexity, concavity, runs, piece_id, island_id, coverage; "
                                  "for an .asset the bakes of its recipe: ao, edge_convex, edge_concave")
    c.add_argument("-o", metavar="DIR", help="output folder (default: <name>.bake next to the file)")
    c.add_argument("--flat", action="store_true", help="only the flat pictures, without those of the maps on the object")
    c.add_argument("--raw", action="store_true", help="also each map as numbers (.npy), in metres where it is a length")
    c.add_argument("--scale", type=float, default=1.0, help="for a mesh from elsewhere: metres in one unit of the file (Fallout 4: 0.0142857, centimetres: 0.01)")
    c.add_argument("--up", choices=("y", "z"), help="for a mesh from elsewhere: which axis points up in the file")
    c.add_argument("--only", metavar="PART,PART", help="for a shape: only these parts")
    c.add_argument("--json", action="store_true", help="report and file list as JSON")
    c.add_argument("--no-cache", action="store_true", help="always rebuild and rebake")
    c.add_argument("--allow-blender-version", action="store_true",
                   help="use a Blender other than the pinned 5.2 LTS")
    c.set_defaults(fn=cmd_bake)
