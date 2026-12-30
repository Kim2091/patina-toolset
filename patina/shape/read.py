"""Originals: the old mesh that is made anew, read from a file, to measure it, to look at it, to build over it and to compare with it.

    old = m.original(read("old/barrel.glb"))             # in metres, z up, front to -y
    print(old, old.lo, old.hi)
    print(faults(old))                                   # holes and the like; read(.., mend=True) first cleans it
    lid = old.where(lambda p: p[:, 2] > 0.8)             # a part like any other
"""

from __future__ import annotations

import io
import json
from pathlib import Path
from urllib.parse import unquote

import numpy as np

from patina.model.looks import Look
from patina.shape.net import Net, Part, ShapeError, unit

BROUGHT: dict[str, Look] = {}                            # the stuffs that came with files


def _stuff(file: Path, name: str, colour, image, two_sided: bool = False, rough: float = 0.6, metal: float = 0.0, maps: dict | None = None, glow: float = 0.0) -> str:
    """maps: further pictures as the file has them, uint8: "roughness", "metallic" (h, w), "normal" (h, w, 3) with green up, "emissive" (h, w, 3) sRGB; and "bumps", "shine": what the last two are multiplied by."""
    key, n = f"{file.stem}:{name}", 2
    while key in BROUGHT and (BROUGHT[key].path != file or BROUGHT[key].layout != name):
        key, n = f"{file.stem}:{name}:{n}", n + 1
    BROUGHT[key] = Look(key, f"from {file.name}", (1.0, 1.0), name, None, two_sided, file, (tuple(np.clip(np.asarray(colour, float)[:3], 0, 1).tolist()), float(np.clip(rough, 0, 1)), float(np.clip(metal, 0, 1))),
                        image, glow=glow, maps=maps or None)
    return key


def _shaded(P, T, N, uv, name, tint=None) -> Part:
    C = None if tint is None or np.all(np.asarray(tint)[:, :3] > 0.999) else np.clip(np.asarray(tint, float)[:, :3], 0, 1)
    if N is None:
        return Part([Net(P, np.zeros_like(P) + [0, 0, 1.0], T, uv, name, C)]).smooth(45)
    return Part([Net(P, unit(N), T, uv, name, C)])


def _picture(data: bytes):
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.mode.startswith("I"):                  # 16 bits, grey
                return np.repeat((np.clip(np.asarray(im, np.int64), 0, 65535) // 257).astype(np.uint8)[..., None], 4, 2)
            return np.asarray(im.convert("RGBA"))
    except OSError:                                      # a kind that cannot be read: the shape is what counts
        return None


def _gltf(file: Path) -> Part:
    raw = file.read_bytes()
    blob = None
    if raw[:4] == b"glTF":
        at = 12
        while at < len(raw):
            n, kind = np.frombuffer(raw, "<u4", 2, at)
            body = raw[at + 8:at + 8 + int(n)]
            if kind == 0x4E4F534A:
                doc = json.loads(body)
            elif blob is None:
                blob = body
            at += 8 + int(n)
    else:
        doc = json.loads(raw)
    if "KHR_draco_mesh_compression" in doc.get("extensionsRequired", []) or "EXT_meshopt_compression" in doc.get("extensionsRequired", []):
        raise ShapeError(f"{file.name} is compressed; save it without mesh compression")

    def data(uri):
        import base64

        if uri.startswith("data:"):
            return base64.b64decode(uri.split(",", 1)[1])
        f = next((f for f in (file.parent / unquote(uri), file.parent / uri) if f.is_file()), None)
        if f is None:
            raise ShapeError(f"{file.name} needs the file {unquote(uri)}, which does not lie beside it")
        return f.read_bytes()

    buffers = [data(b["uri"]) if "uri" in b else blob for b in doc.get("buffers", [])]
    kinds, wide = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}, {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

    def numbers(i):
        a = doc["accessors"][i]
        k, d = wide[a["type"]], np.dtype(kinds[a["componentType"]])
        if "bufferView" not in a:
            return np.zeros((a["count"], k))
        v = doc["bufferViews"][a["bufferView"]]
        at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or d.itemsize * k
        b = np.frombuffer(buffers[v["buffer"]], np.uint8, (a["count"] - 1) * step + d.itemsize * k, at)
        i = np.arange(a["count"])[:, None] * step + np.arange(d.itemsize * k)
        out = np.ascontiguousarray(b[i]).view(d).reshape(-1, k).astype(np.float64 if d.kind == "f" or a.get("normalized") else np.int64)
        return out / np.iinfo(d).max if a.get("normalized") and d.kind != "f" else out

    def picture(t):
        im = doc["images"][doc["textures"][t["index"]].get("source", 0)]
        if "uri" in im:
            return _picture(data(im["uri"]))
        v = doc["bufferViews"][im["bufferView"]]
        return _picture(buffers[v["buffer"]][v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]])

    names: dict = {}

    def stuff(i):
        if i not in names:
            m = doc["materials"][i] if i is not None else {}
            pbr, maps, get = m.get("pbrMetallicRoughness", {}), {}, lambda d, k: picture(d[k]) if k in d else None
            image = get(pbr, "baseColorTexture")
            if (a := get(pbr, "metallicRoughnessTexture")) is not None:
                maps |= {"roughness": a[..., 1], "metallic": a[..., 2]}
            if (a := get(m, "normalTexture")) is not None:
                maps |= {"normal": a[..., :3], "bumps": float(m["normalTexture"].get("scale", 1.0))}
            shine, glow = np.array(m.get("emissiveFactor", (0, 0, 0)), float), 0.0
            if shine.max() > 0:
                a, glow = get(m, "emissiveTexture"), float(m.get("extensions", {}).get("KHR_materials_emissive_strength", {}).get("emissiveStrength", 1.0))
                maps |= {"emissive": np.full((1, 1, 3), 255, np.uint8) if a is None else a[..., :3], "shine": shine.tolist()}
            names[i] = _stuff(file, m.get("name") or f"material{i if i is not None else ''}", pbr.get("baseColorFactor", (0.8, 0.8, 0.8) if image is None else (1, 1, 1)), image, m.get("doubleSided", False),
                              pbr.get("roughnessFactor", 1.0) if m else 0.6, pbr.get("metallicFactor", 1.0) if m else 0.0, maps, glow)
        return names[i]

    out = Part()

    def node(i, M):
        nonlocal out
        n = doc["nodes"][i]
        if "matrix" in n:
            M = M @ np.array(n["matrix"], float).reshape(4, 4).T
        else:
            x, y, z, w = n.get("rotation", (0, 0, 0, 1))
            R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
            L = np.eye(4)
            L[:3, :3], L[:3, 3] = R * np.array(n.get("scale", (1, 1, 1)), float), n.get("translation", (0, 0, 0))
            M = M @ L
        if "mesh" in n:
            for p in doc["meshes"][n["mesh"]]["primitives"]:
                a = p["attributes"]
                way = p.get("mode", 4)
                if way not in (4, 5, 6) or "POSITION" not in a:                   # points and lines
                    continue
                P = numbers(a["POSITION"])
                T = numbers(p["indices"]).ravel().astype(int) if "indices" in p else np.arange(len(P))
                if way == 4:
                    T = T.reshape(-1, 3)
                elif way == 5:                                                    # a strip: every other triangle runs the other way round
                    T = np.stack([T[:-2], T[1:-1], T[2:]], 1)
                    T[1::2] = T[1::2, [1, 0, 2]]
                else:                                                             # a fan
                    T = np.stack([T[1:-1], T[2:], np.full(len(T) - 2, T[0])], 1)
                T = T[(T != np.roll(T, 1, 1)).all(1)]
                m = doc["materials"][p["material"]] if "material" in p else {}
                layout = f"TEXCOORD_{(m.get('pbrMetallicRoughness', {}).get('baseColorTexture') or m.get('normalTexture') or {}).get('texCoord', 0)}"
                out = out + _shaded(P, T, numbers(a["NORMAL"]) if "NORMAL" in a else None, numbers(a[layout]) if layout in a else np.zeros((len(P), 2)), stuff(p.get("material")),
                                    numbers(a["COLOR_0"]) if "COLOR_0" in a else None).put(M)
        for c in n.get("children", []):
            node(c, M)

    s = doc.get("scenes")
    for i in s[doc.get("scene", 0)].get("nodes", []) if s else range(len(doc.get("nodes", []))):
        node(i, np.eye(4))
    return out


def _mtl(file: Path, name: str, m: dict) -> str:
    """The stuff of a material of an .mtl file. m: its lines, the first word in small letters: the rest."""
    def picture(*keys):
        for k in keys:
            w = list(m.get(k, []))
            while w and w[0].startswith("-"):            # -bm 0.5, -s 1 1 1, -clamp on
                w.pop(0)
                while len(w) > 1 and (w[0] in ("on", "off", "r", "g", "b", "m", "l", "z") or w[0].lstrip("+-").replace(".", "", 1).isdigit()):
                    w.pop(0)
            for p in (" ".join(w), w[-1] if w else ""):
                f = file.parent / p.replace("\\", "/")
                if p and f.is_file():
                    return _picture(f.read_bytes())
        return None

    number = lambda k, d: float(m[k][0]) if m.get(k) else d  # noqa: E731
    rough, metal, image, maps = picture("map_pr"), picture("map_pm"), picture("map_kd"), {}
    if rough is not None:
        maps["roughness"] = rough[..., 0]
    if metal is not None:
        maps["metallic"] = metal[..., 0]
    bumps = picture("norm", "map_kn")
    if bumps is None and (b := picture("map_bump", "bump")) is not None and b[..., 2].mean() > 170 and np.abs(b[..., :2].mean((0, 1)) - 128).max() < 25:       # not a grey height map
        bumps = b
    if bumps is not None:
        maps |= {"normal": bumps[..., :3], "bumps": 1.0}
    shine, glows = np.array([float(x) for x in m.get("ke", [])[:3]] or [0.0]), picture("map_ke")
    if glows is not None or shine.max() > 0:
        maps |= {"emissive": np.full((1, 1, 3), 255, np.uint8) if glows is None else glows[..., :3], "shine": np.broadcast_to(shine if shine.max() > 0 else [1.0], 3).tolist()}
    kd = [float(x) for x in m.get("kd", (0.7, 0.7, 0.7))]
    shiny = 1 - min(number("ns", 160.0), 1000.0) ** 0.5 / 1000**0.5                                 # as Blender writes it; without: 0.6
    return _stuff(file, name or "material", kd if image is None else (1, 1, 1), image, False, 1.0 if rough is not None else number("pr", shiny), 1.0 if metal is not None else number("pm", 0.0),
                  maps, float("emissive" in maps))


def _obj(file: Path) -> Part:
    v, vt, vn, groups, now, mats = [], [], [], {}, "", {}
    for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
        w = line.split()
        if not w:
            continue
        if w[0] == "v":
            v.append([float(x) for x in w[1:4]])
        elif w[0] == "vt":
            vt.append([float(x) for x in w[1:3]])
        elif w[0] == "vn":
            vn.append([float(x) for x in w[1:4]])
        elif w[0] == "usemtl":
            now = " ".join(w[1:])
        elif w[0] == "mtllib":
            f = file.parent / " ".join(w[1:])
            if f.is_file():
                k = None
                for m in f.read_text(encoding="utf-8", errors="replace").splitlines():
                    q = m.split()
                    if q and q[0] == "newmtl":
                        k = mats.setdefault(" ".join(q[1:]), {})
                    elif q and k is not None:
                        k[q[0].lower()] = q[1:]
        elif w[0] == "f":
            c = []
            for x in w[1:]:
                i = (x.split("/") + ["", ""])[:3]
                c.append([(int(j) - 1 if int(j) > 0 else int(j) + len(k)) if j else None for j, k in zip(i, (v, vt, vn))])
            groups.setdefault(now, []).extend([c[0], c[i], c[i + 1]] for i in range(1, len(c) - 1))
    if not groups:
        raise ShapeError(f"{file.name} has no faces")
    P, U, N, out = np.array(v), np.array(vt), np.array(vn), Part()
    for name, tris in groups.items():
        c = [x for t in tris for x in t]
        p = P[[x[0] for x in c]]
        uv = U[[x[1] for x in c]] * [1, -1] + [0, 1] if len(U) and all(x[1] is not None for x in c) else np.zeros((len(c), 2))
        n = N[[x[2] for x in c]] if len(N) and all(x[2] is not None for x in c) else None
        out = out + _shaded(p, np.arange(len(p)).reshape(-1, 3), n, uv, _mtl(file, name, mats.get(name, {})))
    return out


def _npz(file: Path) -> Part:
    """What `patina mesh -o` writes, or any arrays P (n, 3), T (t, 3) and perhaps N, UV."""
    with np.load(file, allow_pickle=False) as z:
        looks = [str(x) for x in z["looks"]] if "looks" in z else [""]
        out = Part()
        for i, name in enumerate(looks):
            k = str(i) if "looks" in z else ""
            if "P" + k not in z or "T" + k not in z:
                raise ShapeError(f"{file.name}: arrays P (places) and T (triangles) are needed; it has {', '.join(z.files)}")
            P = np.asarray(z["P" + k], float)
            out = out + _shaded(P, np.asarray(z["T" + k], int).reshape(-1, 3), np.asarray(z["N" + k], float) if "N" + k in z else None,
                                np.asarray(z["UV" + k], float) if "UV" + k in z else np.zeros((len(P), 2)), _stuff(file, name or "material", (0.6, 0.6, 0.6), None))
        return out


def _usd(file: Path, prim: str | None) -> Part:
    from patina.mesh.client import Worker, WorkerError
    from patina.mesh.ghost import GhostError, load_ghost

    try:
        g = [load_ghost(file, prim, "stage", space="world")]
        if prim is None and (n := g[0].info["mesh_prim_count"]) > 1:
            if n > len(all_ := g[0].info["mesh_prims"]):
                raise ShapeError(f"{file.name} has {n} meshes; read one of them: prim=\"{all_[0]}\"")
            with Worker() as w:
                g += [load_ghost(file, x, "stage", space="world", worker=w) for x in all_ if x != g[0].prim]
    except GhostError as e:
        raise ShapeError(f"{e.diagnostic.message}" + (f" ({e.diagnostic.hint})" if e.diagnostic.hint else "")) from None
    except WorkerError as e:
        raise ShapeError(f"{file.name}: {e.message}") from None
    look, out = _stuff(file, "material", (0.6, 0.6, 0.6), None), Part()
    for x in g:
        out = out + _shaded(np.asarray(x.points, float), np.asarray(x.triangles, int), None, np.zeros((len(x.points), 2)), look)
    return out


def read(file, scale: float = 1.0, up: str | None = None, turn: float = 0.0, prim: str | None = None, mend: bool = False) -> Part:
    """A mesh from a .glb, .gltf, .obj, .npz, .usd, .usda or .usdc, in metres with z up. scale: metres in one unit of the file (Fallout 4: 1 / 70, centimetres: 0.01). up: which axis
    points up in the file, "y" or "z" (None: y for glTF and OBJ, what the file says for USD, z for npz). turn: degrees round z, until its front looks to -y.
    prim: one mesh of a USD file (None: all of them, each where it stands). Its textures come along where the file has them (glTF, OBJ): colour, roughness, metal, bumps, light, and the tint of the corners;
    a colour picture's see-through places do not. mend: cleans it, as mend() does. faults() says what is wrong with it."""
    from patina.shape.mend import mend as clean
    from patina.shape.model import here

    f = Path(file)
    f = (f if f.is_absolute() else here() / f).resolve()
    if not f.is_file():
        raise ShapeError(f"there is no file {f}")
    e = f.suffix.lower()
    if e in (".glb", ".gltf"):
        p, axis = _gltf(f), up or "y"
    elif e == ".obj":
        p, axis = _obj(f), up or "y"
    elif e == ".npz":
        p, axis = _npz(f), up or "z"
    elif e in (".usd", ".usda", ".usdc"):
        p, axis = _usd(f, prim), up or "z"
    else:
        raise ShapeError(f"{f.name}: cannot read this kind of file; save the mesh as .glb, .obj or .usd (Blender does)")
    if not p.nets:
        raise ShapeError(f"{f.name} has no triangles")
    if axis not in ("y", "z"):
        raise ShapeError('read: up is "y" or "z"')
    M = np.eye(4)
    if axis == "y":
        M[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
    M[:3] *= scale
    p = p.put(M)
    p = clean(p) if mend else p
    return p.turn(turn) if turn else p


__all__ = ["BROUGHT", "read"]
