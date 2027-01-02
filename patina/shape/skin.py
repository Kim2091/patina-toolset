"""A texture made for this very shape: one picture for all parts of a stuff, unwrapped, whose recipe can ask what the shape is like at each place.

    thing.position   thing.normal_ws        metres, and which way the surface looks (+z up): for fbm3d, worley3d, scratches3d, triplanar
    thing.edges      0 on a face, about 0.7 along an edge, 1 at a corner; round edges count as well as sharp ones
    thing.edge_touch    metres to where another loose piece touches this one (a bolt, a washer), at most 0.05
    thing.edge_convex   thing.edge_concave  metres to the next outward edge (0 all over a tight rounding) and to the next inward corner, at most 0.05: for wear of a real width
    thing.hollows    1 at the foot of a wall, round a bolt, in a groove
    thing.corners    like edges, but in the large (6 % of the whole thing, 18 cm at most): what sticks out and is knocked first
    thing.drips      1 right below something that holds water or dirt, fading further down the wall
    thing.ao         1 = open, 0 = in the dark        thing.sky   1 = an open top, 0 = nothing falls on it from above
    thing.part_mask("lid")   thing.piece_id           one part; a number for each loose piece
    thing.pixel      metres that one pixel of the picture covers: a line that is thinner has to be drawn that wide and fainter, else it breaks up into dots
    thing.lay        thing.turned                    which way the tool went that made this face, a direction; metres from the axis, metres along it, 1 where it was turned on a lathe
    thing.grain      thing.grain_end                 where in the log each piece was sawn from (x, y from the pith, z along the grain); 1 where the fibres are cut across

The recipe is written like that of an ``.asset`` (``patina guide mesh``), only without a mesh of its own. A value called ``coat`` in it says where the clear coat still is.
"""

from __future__ import annotations

import hashlib
import json
import math
import operator
import re
from dataclasses import dataclass, field, replace
from functools import cached_property, partial
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from patina.core.diagnostics import Diagnostic, format_text
from patina.core.lots import lots
from patina.mesh import maps as MM
from patina.shape.net import ShapeError, unit, welded

FOLDER = Path(__file__).with_name("skins")
MAPS = {"position": "Vec3", "normal_ws": "Vec3", "part_id": "Id", "island_id": "Id", "piece_id": "Id", "coverage": "Gray", "ao": "Gray",
        "edges": "Gray", "hollows": "Gray", "corners": "Gray", "sky": "Gray", "drips": "Gray",
        "edge_convex": "Gray", "edge_concave": "Gray", "edge_touch": "Gray", "grain": "Vec3", "grain_end": "Gray", "lay": "Vec3", "turned": "Vec3", "pixel": "Gray", **{f"film_{k}": "Gray" for k in ("front", "crack", "open", "bare", "primer", "lift", "rim")}, **MM.TYPES}
CHANNELS = ("albedo", "normal", "roughness", "metallic", "height")
WINDOW, EDGE = 1024, 32                                    # a picture is made in windows of so many pixels; so many at their rims are made twice
LARGEST, SMALLEST, MEASURED = 4096, 256, 2048            # pixels of a picture; it is measured at most this fine, the rest comes in between
NOTHING = -60000.0                                       # in a relief: here is no surface. So low that a pixel with only a trace of it is not taken for a deep hole
FILLED = 0.6                                             # share of a picture that the pieces fill, about
PICTURES, NEAR = 6, 1.4                                  # so many at most for one stuff, enough that a pixel is at most about so many times larger than asked for
SPARE = 1024                                             # no W322 for a picture up to this size: what is empty in it costs next to nothing
COARSE = 1.8                                             # W323 when a pixel is so many times larger than asked for
LACKS, CUT = 0.8, 1.2                                    # a close-up with fewer pixels of the picture per pixel seen than the first gets the second, more than its largest size has
THIN = 0.12                                              # less of a square round a piece of the picture is seen: only strips of it
GRID, FINER, PAD = 1024, 2048, 2                         # the pieces are laid out on this many squares, on more when they fill little of them, with so many between them



@dataclass(frozen=True)
class Recipe:
    """A ready recipe, skins/NAME.pat. This table is the only place where a new one is entered; tests/test_shape_wear.py looks whether the guide names it."""

    says: str
    on: str | None = None                                # it goes on where that one ends, and has all its lines
    named: bool = True                                   # m.stuff(skin="NAME") asks for it; the others are chosen by what a stuff is made of
    steel: bool = False                                  # steel under a coat of its own: the recipe says what lies below. It may be metal=, and under= only fills in its line `under`
    surface: dict = field(default_factory=dict)          # what stuff() takes for coat, coat_rough, diffuse_rough .. when it is told nothing else


RECIPES = {
    "painted": Recipe("paint on metal", named=False),
    "bare": Recipe("bare metal", named=False),
    "solid": Recipe("plastic, stone and other things that are the same all through", named=False),
    "wood": Recipe("solid wood, sawn from a log"),
    "painted_wood": Recipe("paint on wood", on="wood", named=False),
    "leather": Recipe("leather with its grain and folds", on="solid"),
    "rubber": Recipe("rubber that blooms and cracks", on="solid"),
    "plaster": Recipe("painted plaster on bricks", on="solid"),
    "asphalt": Recipe("asphalt, stones in tar", on="solid"),
    "armour": Recipe("matt paint on thick rolled plate", steel=True, surface={"coat": 0.25, "coat_rough": 0.5, "diffuse_rough": 0.6, "coat_darkening": 0.0}),      # a dull body full of pigment, and over it the thin skin of its binder
    "casting": Recipe("a steel casting out of a sand mould, under a thin coat", steel=True, surface={"coat": 1.0, "coat_rough": 0.28, "coat_ior": 1.47, "diffuse_rough": 0.6}),      # the coat is oil, the recipe says where
    "machined": Recipe("bare steel that was turned, milled or ground", steel=True, surface={"anisotropy": 1.0}),      # how much, and which way, the recipe says for every place
}
NAMED = [k for k, r in RECIPES.items() if r.named]

CORNER = 0.18                                            # metres round a place that thing.corners looks at, at most


@dataclass(frozen=True)
class Wear:
    """How a stuff has aged. All from 0 (new) to 1 (a wreck)."""

    worn: float = 0.0
    dirt: float = 0.0
    dust: float = 0.0
    rust: float = 0.0
    under: str | None = None                             # what shows where the surface has come off: "#rrggbb", or the name of a stuff
    seed: int = 0
    skin: Path | None = None                             # a recipe of one's own instead
    pixel: float | None = None                           # metres that one pixel covers
    given: bool = True                                   # False: only `under` is known, the model may still age it with wear()
    said: tuple[str, ...] = ()                           # what stuff() was told; only that goes into a recipe of one's own
    kind: str | None = None                              # one of NAMED: it has a grain also when it is new
    tune: tuple[tuple[str, float], ...] = ()             # other values for lines of the recipe, see settings()


# ------------------------------------------------------------------ the recipe


class SkinError(ShapeError):
    """Mistakes in a recipe, each with its line."""

    def __init__(self, diagnostics, before: str = ""):
        super().__init__(f"{before}the recipe has mistakes:\n" + format_text(diagnostics))
        self.diagnostics = list(diagnostics)


def compile_skin(text: str, file: str, parts: list[str]) -> dict:
    """The recipe as the evaluator wants it; raises SkinError with every mistake and its line."""
    from patina.core.registry import get_registry
    from patina.lang.atlas_interp import MESH_MAP_SIG, AtlasInterp, MeshHandle
    from patina.lang.interp import POISON, Lowerer, Out
    from patina.lang.ir import sha256_hex
    from patina.lang.parser import parse

    class Skin(AtlasInterp):
        def no_method(self, m, name, span):
            return self.err("E102", span, f"thing has no .{name}(...)", "it has .part_mask(name), .curvature(0.004), .convexity(0.004), .concavity(0.004), .ambient_occlusion(0.2), .thickness(0.1), .runs(0.15), .cut_side(0.09), "
                                                                       ".edge_wear(...), .dirt(...), .dust(...), .streaks(...)") or POISON

        def mesh_map(self, m, name, select, span):
            name = MM.SAME.get(name, name)
            if name in MM.MEASURED and select is None:
                select = MM.asked(name) or None
            if name == "part_mask":
                if select not in m.parts:
                    self.err("E401", span, f'no part "{select}" is made of this stuff', "parts: " + ", ".join(m.parts))
                    return POISON
            elif name not in ("angle", "radius") and name not in MAPS:
                self.err("E410", span, f"thing.{name}: there is no such map", "maps: " + ", ".join(f"thing.{x}" for x in MAPS) + ', thing.part_mask("name")')
                return POISON
            if (name, select) not in self._maps:
                n = self.make_node(MESH_MAP_SIG, {}, {"map": name, **({} if select is None else {"select": select})}, span, out_types={"out": MAPS.get(name, "Gray")})
                self._maps[name, select] = Out(n, "out")
            return self._maps[name, select]

    parsed = parse(text, file, base=Path(file).parent)
    bad = [d for d in parsed.diagnostics if d.is_error]
    if parsed.tree is None or bad:
        raise SkinError(bad)
    it = Skin(parsed, get_registry(), mesh_names=set())
    low = Lowerer(it)
    it.globals["thing"] = MeshHandle(it.loc((1, 1, 1, 1)), tuple(MAPS), tuple(parts), (), "thing")
    it.run()
    low.run()
    bad = [d for d in it.diags if d.is_error]
    if bad:
        raise SkinError(bad)
    if it.material is None:
        raise SkinError([Diagnostic("E304", "the recipe makes no material", "it needs a material(...) line", file)])
    return {"patina_ir": 1, "kind": "asset", "seed": it.seed, "wrap": False, "nodes": low.nodes, "outputs": low.outputs, "names": low.names,
            "source": {"path": file, "sha256": sha256_hex(text.encode())}}


def ready(kind: str) -> str:
    """The text of a ready recipe. Paint on wood lies on the recipe of the wood itself, and so on (Recipe.on)."""
    text = (FOLDER / f"{kind}.pat").read_text(encoding="utf-8")
    on = RECIPES[kind].on
    return ready(on).partition("\nmaterial(")[0] + text if on else text


def settings(text: str) -> dict[str, tuple[float, str]]:
    """What tune= can set in a recipe: its lines `name = number  # what it is`, but not those that stuff() fills in itself."""
    own = ("worn", "dirt", "dust", "rust", "big", "light", "s")
    return {n: (float(v), says) for n, v, says in re.findall(r"(?m)^(\w+)[ \t]*=[ \t]*(-?[\d.]+)[ \t]*#[ \t]*(.+)$", text) if n not in own}


def filled(text: str, all_of_them: bool = True, **values) -> str:
    """The recipe with other values in its lines `name = value`. all_of_them: each must have such a line."""
    for k, v in values.items():
        text, n = re.subn(rf'(?m)^({re.escape(k)}[ \t]*=[ \t]*)(?:"[^"\n]*"|[^"\n#])*?([ \t]*(?:#.*)?)$', lambda m, v=v: f"{m[1]}{v}{m[2]}", text, count=1)
        if not n and all_of_them:
            raise ShapeError(f"the recipe has no line `{k} = ...`")
    return text


# ------------------------------------------------------------------ the picture


@dataclass
class Skin:
    """One stuff of one model. Triangles are those of the mesh, in the same order."""

    name: str
    text: str
    file: Path                                           # the recipe's own, or one in the folder where names of files start
    P: np.ndarray
    N: np.ndarray
    T: np.ndarray
    parts: list[tuple[str, int, int]]                    # (name, first triangle, end)
    whole: list                                          # [(P, T), ...]: everything of the model that hides light, with this stuff
    shaded: list = field(repr=False)                     # [N, ...]: the directions of the corners of the same
    edge: float
    pixel: float
    side: int = 0                                        # pixels of the whole picture; 0 = as many as the pixel size asks for
    maps: dict = field(default_factory=dict, repr=False)
    seen: tuple | None = field(default=None, repr=False)     # (name, what shows of given places and directions, is it a draft): only for looking at it, never for an export
    shade: np.ndarray | None = field(default=None, repr=False)   # how open the shape is there, 1 to 0, -1 beside it, for the texture made last
    relief: np.ndarray | None = field(default=None, repr=False)  # millimetres above the lowest place of the texture made last, NOTHING beside the shape; the pictures throw shadows with it
    _shown: list = field(default_factory=list, repr=False)   # what _shows found last, and for which view
    names: list[str] = field(default_factory=list)       # all parts of the stuff, also those on another of its pictures: a part keeps its number
    every: tuple | None = field(default=None, repr=False)    # (P, T) of the whole stuff, when one piece of it goes over several pictures: what breaks off is decided for all of them together
    cut: tuple[int, int, int, int] | None = None         # (left, top, side, S): only this square of the picture at S x S pixels, see closer()
    of: Skin | None = field(default=None, repr=False)        # the whole one that it was cut out of
    window: int = WINDOW                                 # a cut-out is made in smaller windows where that leaves less beside what is seen
    WINDOW = WINDOW

    @property
    def draft(self) -> bool:
        return bool(self.seen and self.seen[2])

    @cached_property
    def shape_key(self) -> str:
        if self.cut:
            return hashlib.sha256(json.dumps([self.of.shape_key, self.cut]).encode()).hexdigest()[:32]
        h = hashlib.sha256(json.dumps([self._first, self.pixel, self.edge, self.parts, self.names]).encode() + Path(__file__).read_bytes())
        for f in ("bake.py", "bake.wgsl"):
            h.update(Path(__file__).with_name(f).read_bytes())
        for f in ("uv.py", "charts.py", "lay.py"):       # the unwrap is kept too
            h.update((Path(__file__).parents[1] / "mesh" / f).read_bytes())
        for a in (self.P, self.N, self.T, *(x for w in self.whole for x in w), *self.shaded):
            h.update(np.ascontiguousarray(a).tobytes())
        return h.hexdigest()[:32]

    @cached_property
    def _flat_key(self) -> str:
        """Changes with what the layout depends on: this stuff's own surface. A change elsewhere on the thing leaves it as it is."""
        h = hashlib.sha256(json.dumps([self._first, self.pixel, self.side, self.parts, self.names]).encode() + Path(__file__).read_bytes())
        for f in ("uv.py", "charts.py"):
            h.update((Path(__file__).parents[1] / "mesh" / f).read_bytes())
        for a in (self.P, self.N, self.T):
            h.update(np.ascontiguousarray(a).tobytes())
        return h.hexdigest()[:32]

    @cached_property
    def key(self) -> str:
        """Changes with the shape, the recipe, the textures that it lays on, those that they lay on, and their scans."""
        h, todo, done = hashlib.sha256((self.shape_key + self.text).encode()), [(self.text, self.file.parent)], set()
        while todo:
            text, folder = todo.pop()
            for name in sorted(set(re.findall(r"""["']([^"'\n]+)["']""", text))):
                f = folder / name
                if name.endswith(".pat") and f not in done and f.is_file():
                    done.add(f)
                    more = f.read_text(encoding="utf-8", errors="replace")
                    h.update(f"{name}\n{more}".encode())
                    todo.append((more, f.parent))
                elif "scan(" in text:
                    from patina.tex.scan import resolve, ScanError

                    try:
                        h.update(repr(resolve(name).stamp).encode())
                    except ScanError:                    # another text in quotes
                        pass
        return h.hexdigest()[:32]

    @property
    def pixels(self) -> int:
        """Its largest size."""
        return self.side or self.layout.resolution

    @cached_property
    def _first(self) -> int:
        """The size that its area asks for; many small pieces need more, for the room between them."""
        if self.side:
            return self.side
        a = np.linalg.norm(np.cross(self.P[self.T[:, 1]] - self.P[self.T[:, 0]], self.P[self.T[:, 2]] - self.P[self.T[:, 0]]), axis=1).sum() / 2
        return int(min(LARGEST, max(SMALLEST, 2 ** math.ceil(math.log2(max(math.sqrt(a / FILLED) / self.pixel, 1)) - 0.25))))

    def _file(self, what: str) -> Path:
        from patina.model import build as B

        return B._folder().with_name("skin") / f"{what}-{self._flat_key if what == 'layout' else self.shape_key}.npz"         # a folder of its own: these are large, and would push the built parts out

    def _load(self, what: str) -> dict | None:
        try:
            with np.load(self._file(what), allow_pickle=False) as z:
                d = {k: z[k] for k in z.files}
            self._file(what).touch()
            return d
        except Exception:  # noqa: BLE001 - not there, or damaged: made again
            return None

    def _save(self, what: str, d: dict) -> None:
        from patina.model import build as B

        B._store(self._file(what), d, 2 * B.KEEP_BYTES)          # a large model has thirty of them

    @cached_property
    def layout(self):
        """The triangles spread out on the picture."""
        if self.cut:
            x, y, side, S = self.cut
            whole = self.of.layout
            uv = np.asarray(whole.mesh.uv, float)
            uv = np.stack([(uv[:, 0] * S - x) / side, 1 - ((1 - uv[:, 1]) * S - y) / side], 1).astype(np.float32)
            per = whole.density_at(S) / side
            return SimpleNamespace(mesh=replace(whole.mesh, uv=uv), texel_density=per * side, resolution=side, density_at=partial(operator.mul, per), corner=whole.corner)
        head, base, ids, tri, old = self._corners
        d = self._load("layout")
        if d is None:
            d = self.spread()
            self._save("layout", d)
        self.__dict__.pop("_corners", None)              # not needed again
        from patina.mesh.frozen import from_arrays

        m = from_arrays({"position": base["position"][d["xref"]], "normal": base["normal"][d["xref"]], **{k: d[k] for k in ("xref", "uv", "triangles", "tri_island")}, **ids}, head)
        per, R = float(d["density"]), int(d["size"])     # density: pictures per metre
        return SimpleNamespace(mesh=m, texel_density=per * R, resolution=R, density_at=partial(operator.mul, per), corner=old[d["xref"]], shared=(float(d["shared"]), d["sharing"]))

    @cached_property
    def _corners(self) -> tuple[dict, dict, dict, np.ndarray, np.ndarray]:
        """The triangles as the unwrapping wants them: names, corners, numbers of the parts, the corners of each triangle, and which corner of the shape each one is."""
        T = len(self.T)
        part = np.zeros(T, np.uint32)
        names = self.names or list(dict.fromkeys(n for n, _, _ in self.parts))
        for n, a, b in self.parts:
            part[a:b] = names.index(n)
        none = {"sharp_segments": np.zeros((0, 6), np.float32), "sharp_convex": np.zeros(0, np.uint32), "sharp_part": np.zeros(0, np.uint32), "sharp_normals": np.zeros((0, 6), np.float32)}
        head = {"parts": names, "materials": [self.name]}
        P, N, tri = self.P.astype(np.float32), unit(self.N), self.T.astype(np.int64)
        face = unit(np.cross(P[tri[:, 1]].astype(float) - P[tri[:, 0]], P[tri[:, 2]].astype(float) - P[tri[:, 0]]))
        odd = np.flatnonzero((np.einsum("tci,ti->tc", N[tri], face) < 0.05).any(1))                 # slivers whose smooth directions point away from their own: corners of their own
        P, N = np.concatenate([P, P[tri[odd]].reshape(-1, 3)]), np.concatenate([N, np.repeat(np.where(np.abs(face[odd]).sum(1, keepdims=True) > 0.5, face[odd], [0, 0, 1]), 3, 0)])
        old = np.concatenate([np.arange(len(self.P)), tri[odd].ravel()])
        tri[odd] = len(self.P) + np.arange(3 * len(odd)).reshape(-1, 3)
        base = {"position": P, "normal": N.astype(np.float32)}
        ids = {"tri_part": part, "tri_material": np.zeros(T, np.uint32), **none}
        return head, base, ids, tri, old

    def spread(self) -> dict:
        """Works the layout out, as it is kept on disk. What takes long of it is the same whatever else there is on the thing."""
        from patina.mesh import uv as UV
        from patina.mesh.frozen import from_arrays

        head, base, ids, tri, _ = self._corners
        P = base["position"]
        same = _same(P, base["normal"])[tri]
        tiny = (same == np.roll(same, 1, 1)).any(1)                            # so small that its corners lie at one place
        q = P[same].astype(float)                                              # or so thin that it turned over when its corners moved onto their neighbours
        tiny |= (np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * base["normal"][same].astype(float).sum(1)).sum(1) < 0
        same[tiny] = tri[tiny]
        lay, size = _unwrap(from_arrays({**base, "triangles": same.astype(np.uint32), **ids}, head), self._first, 0 if self.side else COARSE * self.pixel)
        m = lay.mesh
        at = tri.ravel() * len(m.uv) + m.triangles.ravel()                      # every corner keeps its own vertex of the model
        _, first, new = np.unique(at, return_index=True, return_inverse=True)
        m = replace(m, xref=tri.ravel()[first].astype(np.uint32), uv=m.uv[m.triangles.ravel()[first]], triangles=new.reshape(-1, 3).astype(np.uint32))
        full = reach(size)                           # all of it where whole windows reach: else a row more is made for a narrow strip
        uv = np.stack([m.uv[:, 0] * full, 1 - (1 - m.uv[:, 1]) * full], 1).astype(np.float32)
        d = {"xref": m.xref, "uv": uv, "triangles": m.triangles, "tri_island": m.tri_island, "density": np.array(full * lay.texel_density / lay.resolution), "size": np.array(size)}
        much, who = UV.shared(from_arrays({"position": P[d["xref"]], "normal": base["normal"][d["xref"]], **{k: d[k] for k in ("xref", "uv", "triangles", "tri_island")}, **ids}, head))
        d |= {"shared": np.array(much), "sharing": np.array(who, int)}
        return d

    def size_for(self, fine: float) -> int:
        """The smallest size at which one of its pixels is not much larger than one of `fine` pixels per metre. For looking: only a close-up needs the largest, and only of what it shows."""
        s = SMALLEST
        if self.seen and self.pixels > WINDOW and self._shows is None:
            return s
        while s < self.pixels and self.layout.density_at(s) < 0.6 * fine:
            s *= 2
        return s

    @property
    def _shows(self) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
        """The islands of which something is seen, and the part of the picture where each is: left, top, right, bottom, 0 to 1; and how much of a square round that is seen. None: nothing."""
        from patina.mesh import raster

        if self._shown[:1] != [self.seen[0]]:
            m = raster.rasterize(self.layout.mesh, WINDOW).maps
            at = np.nonzero(np.asarray(m["coverage"]) > 0)
            see = self.seen[1](*(np.asarray(m[k])[at][:, :3].astype(float) for k in ("position", "normal_ws")))
            y, x = (a[see] for a in at)
            who, i = np.unique(np.asarray(m["island_id"])[y, x], return_inverse=True)
            box = np.tile([WINDOW, WINDOW, 0, 0], (len(who), 1))
            for j, (v, least) in enumerate(((x, np.minimum), (y, np.minimum), (x + 1, np.maximum), (y + 1, np.maximum))):
                least.at(box[:, j], i, v)
            self._shown[:] = [self.seen[0], (who, box / WINDOW, np.bincount(i) / (box[:, 2:] - box[:, :2]).max(1) ** 2) if len(who) else None]
        return self._shown[1]

    def closer(self, fine: float) -> list[tuple[Skin, np.ndarray]]:
        """For a close-up: skins whose pictures are only those squares of this one that are seen, each with the triangles that it is for. Up to its largest size their pixels are those of the whole
        picture (size_for); beyond that they are as fine as the view needs. Empty: the whole picture is no larger, or most of it is seen."""
        S = self.size_for(fine)
        near = self.layout.density_at(S) >= LACKS * fine or S < self.pixels or self.draft
        if self.seen is None or near and S <= WINDOW or self._shows is None:
            return []
        who, box, full = self._shows
        out, island, wide = [], self.layout.mesh.tri_island, full > THIN
        S = max(S, 2 * WINDOW)
        for on in (np.flatnonzero(wide), np.flatnonzero(~wide)):                                   # the faces, and the strips along their edges: those stay about as coarse as the whole picture
            some = [on[g] for g in _together(box[on], 1000 / S)] if 0 < len(on) <= 60 else [on][: len(on)]
            for g in some:
                b = np.r_[box[g, :2].min(0), box[g, 2:].max(0)]
                share, s = max(b[2] - b[0], b[3] - b[1]), S
                if not near and wide[g[0]]:
                    s = max(S, int(min(CUT * fine / self.layout.density_at(1), (LARGEST - 8 * EDGE) / share) // 64 * 64))
                n = max(WINDOW // 2, math.ceil((share * s + 4 * EDGE) / 64) * 64)
                if n > min(s, LARGEST):
                    return []
                x, y = (max(0, min(int((b[i] + b[i + 2]) / 2 * s - n / 2) // 32 * 32, s - n)) for i in (0, 1))
                out.append((replace(self, cut=(x, y, n, s), of=self, maps={}, _shown=[]), np.isin(island, who[g])))
        if near and sum(k.cut[2] ** 2 for k, _ in out) > 0.6 * S * S:
            return []
        out[0] = out[0][0], out[0][1] | ~np.isin(island, who)                                      # what is not seen still throws its shadow
        return out

    def edge_distance(self, m: dict, on=None) -> dict:
        """edge_convex, edge_concave and, when the recipe asks for it, edge_touch (metres) for the exact maps of one size: a general measurement (patina.mesh.edge_lines)."""
        from patina.mesh.edge_lines import FARTHEST

        on, some = np.nonzero(np.asarray(m["coverage"]) > 0 if on is None else on), on is not None
        out = {}
        for what, names in (("edges", ("edge_convex", "edge_concave")), *([("touch", ("edge_touch",))] if "thing.edge_touch" in self.text else [])):
            what = f"{what}{len(m['coverage'])}"
            d = None if some else self._load(what)
            if d is None:
                lines = _lines(self.whole, self.shaded)
                at = m["position"][on][:, :3], m["normal_ws"][on][:, :3], lines.pieces(self.P[self.T[:, 0]])[np.asarray(m["triangle_id"])[on].astype(np.int64) - 1]
                d = {}
                for k, v in zip(names, lines.distance(*at) if len(names) == 2 else [lines.touched(*at)], strict=True):
                    d[k] = np.zeros(m["coverage"].shape, np.uint16)
                    d[k][on] = np.round(v / FARTHEST * 65535)
                if not some:
                    self._save(what, d)
            out |= {k: v.astype(np.float32) / 65535 * FARTHEST for k, v in d.items()}
        return out

    def measured(self, size: int, device=None, view: bool = False) -> dict:
        """All maps at size x size pixels; the distances to edges and the measured maps (patina.mesh.maps) only when the recipe asks for them. view: what takes long only where it shows."""
        from patina.mesh import raster

        view = view and self.seen is not None and (size > WINDOW or self.cut is not None)
        key = (size, self.seen[0]) if view else size
        if key in self.maps:
            return self.maps[key]
        m = dict(raster.rasterize(self.layout.mesh, size, device).maps)
        on = np.asarray(m["coverage"]) > 0
        if view:                                         # and a little round it, for what looks at its neighbours
            b = np.add.reduceat(np.add.reduceat(self._wanted(m, size), np.arange(0, size, EDGE), 0), np.arange(0, size, EDGE), 1) > 0
            b = np.pad(b, 2)
            near = np.logical_or.reduce([np.roll(b, (y, x), (0, 1)) for y in range(-2, 3) for x in range(-2, 3)])[2:-2, 2:-2]
            on &= np.repeat(np.repeat(near, EDGE, 0), EDGE, 1)[:size, :size]
        lines = any(k in self.text for k in ("thing.edge_con", "thing.edge_touch")) or "thing.film_" in self.text          # the film starts to fail along them
        if size <= MEASURED and not self.cut:
            m |= self._around(m, device, lines)
        else:
            whole = self.of or self
            small = raster.rasterize(whole.layout.mesh, MEASURED, device).maps
            sharp = self.cut is not None and self.cut[3] > LARGEST                    # finer than any whole picture: the lines are measured here
            small = {"island_id": small["island_id"], **whole._around(small, device, lines and not sharp)}
            m |= between(small, m["island_id"], on, [k for k in small if k != "island_id"], (self.cut[0] / self.cut[3], self.cut[1] / self.cut[3], self.cut[2] / self.cut[3]) if self.cut else (0, 0, 1))
            if lines and sharp:
                m |= self.edge_distance(m, on)
        m |= self.asked(m, MM.keys_of(self.ir) if "thing" in self.text else [], device)
        if "thing.grain" in self.text:
            m |= self.timber(m, on)
        if "thing.lay" in self.text or "thing.turned" in self.text:
            m |= self.tooled(m, on)
        if "thing.film_" in self.text:
            m |= self.film(m, on, view, device)
        while len(self.maps) >= 2:
            self.maps.pop(next(iter(self.maps)))
        self.maps[key] = m
        return m

    def _around(self, m: dict, device=None, lines: bool | None = None) -> dict:
        """What is measured of the shape for the exact maps of one size, kept on disk. lines: with the distances to edges too."""
        from patina.shape.bake import measure

        d = self._load(f"maps{len(m['coverage'])}")
        if d is None:
            at = np.nonzero(np.asarray(m["coverage"]) > 0)
            d = self._put(m, at, measure(m["position"][at][:, :3], m["normal_ws"][at][:, :3], self.whole, self.edge, far=CORNER, device=device))
        out = {k: v.astype(np.float32) / 65535 for k, v in d.items()}
        if lines or lines is None and (any(k in self.text for k in ("thing.edge_con", "thing.edge_touch")) or "thing.film_" in self.text):
            out |= self.edge_distance(m)
        return out

    def _put(self, m: dict, at: tuple, got: dict) -> dict:
        """What was measured at the places `at` of these exact maps, as pictures, and kept on disk."""
        from patina.shape.bake import drips

        size = len(m["coverage"])
        got["drips"] = drips(m["position"][at][:, :3], m["normal_ws"][at][:, :3], got["hollows"], 24 * self.edge, max(1.2 / self.layout.density_at(size), 0.06 * self.edge))
        d = {}
        for k, v in got.items():
            d[k] = np.zeros((size, size), np.uint16)
            d[k][at] = np.round(v * 65535)
        self._save(f"maps{size}", d)
        return d

    def fine(self, size: int | None = None) -> int:
        """The size at which evaluate(size) measures the shape."""
        if self.cut:
            return MEASURED
        size = min(size or self.pixels, self.pixels)
        return min(size * (2 if 2 * size <= LARGEST and not self.draft else 1), MEASURED)

    @cached_property
    def log(self) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """The number of each triangle's loose piece, and where in the log each piece was (patina.mesh.timber.frames)."""
        from patina.mesh import timber
        from patina.shape.cross import pieces_of

        piece = np.unique(pieces_of(self.P, self.T), return_inverse=True)[1].ravel()
        return piece, *timber.frames(self.P, self.T, piece)

    def _in_log(self, P: np.ndarray, N: np.ndarray, tri: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Places and directions on these triangles, as they were in the log."""
        piece, axes, add = self.log
        A = axes[piece[tri]]
        return np.einsum("ni,nij->nj", P, A) + add[piece[tri]], np.einsum("ni,nij->nj", N, A)

    def timber(self, m: dict, on: np.ndarray) -> dict:
        """Where in the log each place was (patina.mesh.timber)."""
        from patina.mesh import timber

        piece, axes, add = self.log
        at = np.nonzero(on)
        out = {"grain": np.zeros((*on.shape, 4), np.float32), "grain_end": np.zeros(on.shape, np.float32)}
        out["grain"][(*at, slice(0, 3))], out["grain_end"][at] = timber.places(*(np.asarray(m[k])[at][:, :3] for k in ("position", "normal_ws")), piece[np.asarray(m["triangle_id"])[at].astype(np.int64) - 1], axes, add)
        return out

    @cached_property
    def _tool(self):
        from patina.mesh import lay
        from patina.shape.cross import pieces_of

        if self.of:                                      # its triangles are the same
            return self.of._tool
        return lay.frames(self.P, self.T, np.unique(pieces_of(self.P, self.T), return_inverse=True)[1].ravel())

    def tooled(self, m: dict, on: np.ndarray) -> dict:
        """Which way the tool went at each place, and where on the lathe it was (patina.mesh.lay)."""
        from patina.mesh import lay

        at, out = np.nonzero(on), {k: np.zeros((*on.shape, 4), np.float32) for k in ("lay", "turned")}
        for k, v in zip(out, lay.places(*(np.asarray(m[k])[at][:, :3] for k in ("position", "normal_ws")), np.asarray(m["triangle_id"])[at].astype(np.int64) - 1, self._tool)):
            out[k][(*at, slice(0, 3))] = v
        return out

    def _turn(self, way: np.ndarray, tri: np.ndarray) -> np.ndarray:
        """A recipe's `lay`, a direction in space, as the angle that patina.model.surface wants; it goes on a little beside the shape, as the smaller sizes of the picture need it."""
        from patina.mesh import lay
        from patina.mesh.baked import carried_on

        mesh, at, out = self.layout.mesh, np.nonzero(tri), np.zeros(tri.shape, np.float32)
        out[at] = lay.angles(way[at][:, :3], tri[at].astype(np.int64) - 1, np.asarray(mesh.position, float), np.asarray(mesh.uv), np.asarray(mesh.triangles).astype(np.int64))
        return carried_on(out, tri > 0, 8)

    def film(self, m: dict, on: np.ndarray, view: bool = False, device=None) -> dict:
        """What has become of the film of paint (patina.mesh.pieces.Film), with the recipe's own chip, rust and s."""
        from patina.mesh import pieces

        said = {k: float(v) for k, v in re.findall(r"^(chip|rust|worn|s|flake|curl|shell) *= *([0-9.eE+-]+)", self.text, re.M)}
        if "thing.grain" in self.text:                   # paint on wood
            said["rust"] = said.get("worn", 0.0)
        if "shell" in said:                              # plaster on bricks: pieces as large as a hand, and few of them
            said |= {"rust": 0.6 * said.get("worn", 0.0) ** 2, "chip": said["shell"]}
        rust, chip, seed = said.get("rust", 0.0), said.get("chip", 0.004), int(said.get("s", 0))
        how = said.get("flake", 1.0), said.get("curl", 1.0)
        names, shape = [k for k in MAPS if k.startswith("film_")], m["coverage"].shape
        what = f"film{len(m['coverage'])}-" + hashlib.sha256(Path(pieces.__file__).read_bytes() + repr((rust, chip, seed, how, self.every is None)).encode()).hexdigest()[:12]
        d = None if view else self._load(what)
        if d is None:
            on, d = np.nonzero(on), {}
            film, at = self._decided(rust, chip, seed, *how), [np.asarray(m[k])[on][:, :3].astype(np.float64) for k in ("position", "normal_ws")] + [m[k][on] for k in ("edge_convex", "edge_concave")]
            if "thing.grain" in self.text:
                at[:2] = self._in_log(*at[:2], np.asarray(m["triangle_id"])[on].astype(np.int64) - 1)
            got = film.at(*at, beside=self._beyond(m, film, device) if self.cut else None)
            for k in names:
                d[k] = np.zeros(shape, np.float32)
                d[k][on] = got[k.removeprefix("film_")]
            d["film_crack"] = np.maximum(d["film_crack"] - 0.4 / self.layout.density_at(shape[0]), 0)                 # a crack is never thinner than a pixel: else it is a row of dots
            if (self.cut[3] if self.cut else shape[0]) >= LARGEST and not self.draft:   # no room for a picture twice as large: its outlines alone get four points per pixel
                self._smooth(m, film, on, at, d)
            if not view:
                self._save(what, d)
        return d

    def _beyond(self, m: dict, film, device=None) -> list | None:
        """Places round a cut-out, as film.at wants them: a hole that lies beyond it still has its edge so far away."""
        from patina.mesh import raster

        g, (x, y, side, S) = raster.rasterize(self.of.layout.mesh, MEASURED, device).maps, self.cut
        more = film.chip * self.layout.density_at(self.pixels) + 2 * S / MEASURED                    # pixels of the cut-out
        c = (np.arange(MEASURED) + 0.5) * S / MEASURED
        near, inside = (np.logical_and.outer((c > y - d) & (c < y + side + d), (c > x - d) & (c < x + side + d)) for d in (more, 0))
        at = np.nonzero(near & ~inside & (np.asarray(g["coverage"]) > 0))
        if not len(at[0]):
            return None
        P, N = (np.asarray(g[k])[at][:, :3].astype(np.float64) for k in ("position", "normal_ws"))
        tri = np.asarray(g["triangle_id"])[at].astype(np.int64) - 1
        lines = _lines(self.whole, self.shaded)
        return [*(self._in_log(P, N, tri) if "thing.grain" in self.text else (P, N)), *lines.distance(P, N, lines.pieces(self.P[self.T[:, 0]])[tri])]

    def _smooth(self, m: dict, film, on: tuple, at: list, d: dict) -> None:
        """Where the film ends within a pixel, that pixel gets the share of it that is bare."""
        island, two = np.asarray(m["island_id"]), ("film_bare", "film_primer")
        state = d["film_bare"] + 2 * d["film_primer"]
        edge = np.zeros(state.shape, bool)
        for a in (0, 1):
            x, y = (slice(None), slice(1, None)), (slice(None), slice(None, -1))
            x, y = (x[::-1], y[::-1]) if a == 0 else (x, y)
            differ = (state[x] != state[y]) & (island[x] == island[y])
            edge[x] |= differ
            edge[y] |= differ
        q = np.flatnonzero(edge[on])
        if not len(q):
            return
        y, x, P, n = on[0][q], on[1][q], np.asarray(m["position"]), state.shape[0]

        def slope(dy, dx):                               # metres from a pixel to the next one; 0 at the rim of an island
            y2, x2 = np.minimum(y + dy, n - 1), np.minimum(x + dx, n - 1)
            step = P[y2, x2, :3].astype(float) - P[y, x, :3]
            return step * (island[y2, x2] == island[y, x])[:, None]

        down, right = slope(1, 0), slope(0, 1)
        if "thing.grain" in self.text:
            tri = np.asarray(m["triangle_id"])[on][q].astype(np.int64) - 1
            down, right = (self._in_log(a, a, tri)[1] for a in (down, right))
        X = np.concatenate([at[0][q] + a * down + b * right for a in (-0.25, 0.25) for b in (-0.25, 0.25)])
        got = film.at(X, *(np.concatenate([a[q]] * 4) for a in at[1:]))
        for k in two:
            d[k][y, x] = got[k.removeprefix("film_")].reshape(4, -1).mean(0)

    def _decided(self, rust: float, chip: float, seed: int, flake: float = 1.0, curl: float = 1.0):
        """Where the paint comes off, worked out on points spread evenly over the shape itself: the same for every size of the picture and every layout of the UVs."""
        from patina.mesh import pieces

        P, T = self.every or (self.P, self.T)
        rng, X = np.random.default_rng([seed, 9]), P[T]
        n = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])
        area = np.linalg.norm(n, axis=1)
        t = np.sort(rng.choice(len(X), pieces.SAMPLE, p=area / area.sum()))
        u, v = np.sqrt(rng.random(len(t))), rng.random(len(t))
        P, N = np.einsum("nk,nkj->nj", np.c_[1 - u, u * (1 - v), u * v], X[t]), n[t] / area[t, None]
        lines = _lines(self.whole, self.shaded)
        edges, wood = lines.distance(P, N, lines.pieces(X[:, 0])[t]), "thing.grain" in self.text
        few = {"points": 25 * (0.004 / chip) ** 2, "thick": True} if chip > 0.02 else {}
        return pieces.Film(*(self._in_log(P, N, t) if wood else (P, N)), *edges, **few, rust=rust, chip=chip, seed=seed, long=4.0 if wood else 1.0, flake=flake, curl=curl)

    def asked(self, m: dict, keys: list[str], device=None) -> dict:
        """Curvature, openness, thickness and so on (patina.mesh.maps), measured for the exact maps of one size, however large: a fine radius needs its own pixels."""
        if not keys:
            return {}
        mesh = self.layout.mesh
        return MM.kept(self.shape_key, m, MM.facing(mesh.position, mesh.triangles), self.whole, keys, float(self.layout.density_at(len(m["coverage"]))), device)

    @cached_property
    def ir(self) -> dict:
        try:
            return compile_skin(self.text, str(self.file), self.names or list(dict.fromkeys(n for n, _, _ in self.parts)))
        except SkinError as e:
            raise SkinError(e.diagnostics, f"stuff {self.name}: ") from None

    def thin(self, size: int) -> list[dict]:
        """W322 when little of a large picture is used, W323 when a pixel is much larger than was asked for."""
        from patina.export import _warn
        from patina.mesh import uv as UV

        full, n = float(np.abs(UV.signed_uv_area(self.layout.mesh)).sum()), int(self.layout.mesh.tri_island.max())
        real, out = 1 / max(self.layout.density_at(self.pixels), 1e-9), []
        if full < UV.LEAST_FILLED and self.pixels > SPARE:
            out.append(_warn("W322", f"stuff {self.name}: its {n:,} UV islands cover only {full:.0%} of its picture",
                             "many tiny pieces (screws, letters) need more room between them than they fill: give them a stuff of their own", {"filled": round(full, 4), "islands": n}))
        if real > COARSE * self.pixel:
            out.append(_warn("W323", f"stuff {self.name}: a pixel covers {real * 1000:.2g} mm at {self.pixels} px, {self.pixel * 1000:.2g} mm were asked for; finer grain and scratches do not show"
                             + (f" ({1000 / self.layout.density_at(size):.2g} mm at the {size} px written now)" if size < self.pixels else ""),
                             "it has got as many pictures as one stuff can have, or it is one large piece: make it of several parts, or ask for a larger pixel=", {"mm": round(real * 1000, 4), "asked_mm": round(self.pixel * 1000, 4)}))
        twice, who = self.layout.shared
        if twice > UV.MOST_SHARED:
            of = sorted({self.layout.mesh.parts[int(k)] for k in np.asarray(self.layout.mesh.tri_part)[np.isin(self.layout.mesh.tri_island, who)]})
            out.append(_warn("W324", f"stuff {self.name}: {twice:.1%} of its picture belongs to two places of the surface, on " + ", ".join(of[:4]),
                             "a fault of the unwrapping, please report it with the file; until then give one of the parts a stuff of its own", {"shared": round(twice, 5), "parts": of}))
        return out

    def _wanted(self, maps: dict, size: int) -> np.ndarray:
        """Where the picture is needed: on the shape, and when it is only to be looked at, where it shows."""
        on = np.asarray(maps["coverage"]) > 0
        if self.seen is None or size <= WINDOW and not self.cut:
            return on
        at = np.nonzero(on[::4, ::4])
        see = np.zeros((size, size), bool)
        see[at[0] * 4, at[1] * 4] = self.seen[1](np.asarray(maps["position"])[::4, ::4][at][:, :3].astype(float), np.asarray(maps["normal_ws"])[::4, ::4][at][:, :3].astype(float))
        return see if see.any() else on

    def _piece(self, maps: dict, size: int, y: int, x: int, total: dict, weight: np.ndarray, more: list, device, first, end: tuple[int, int]):
        """Makes one window of the picture and adds it to `total`. A large picture in one go would need many gigabytes."""
        from patina.tex.atlas import evaluate_asset

        n, whole = min(size, self.window), size <= self.window
        cut = (slice(y, y + n), slice(x, x + n))
        part = {k: np.ascontiguousarray(np.asarray(a)[cut]) if np.ndim(a) >= 2 else a for k, a in maps.items()}
        lay = self.layout
        near = SimpleNamespace(mesh=lay.mesh, resolution=lay.resolution, texel_density=lay.texel_density, density_at=lambda s: lay.density_at(size))
        state = SimpleNamespace(ir=self.ir, file=str(self.file), layout=near, mesh=lay.mesh, size=n, maps=part, ao=SimpleNamespace(ao=part["ao"]), edges=part if "edge_convex" in part else None)
        got = evaluate_asset(state, n, device=device, outputs=[*CHANNELS, *more])
        # the rim of a window knows nothing of what lies beyond it: only its inner part counts, but where the shape ends
        a, b = (0 if y == 0 else EDGE, 0 if x == 0 else EDGE), (n if y + n >= end[0] else n - EDGE, n if x + n >= end[1] else n - EDGE)
        inner = (slice(a[0], b[0]), slice(a[1], b[1]))
        there = (slice(y + a[0], y + b[0]), slice(x + a[1], x + b[1]))
        w = np.where(part["coverage"][inner] > 0, 1, 1e-4).astype(np.float32)      # a point beside the shape counts only where all are beside it
        weight[there] += w
        for k, v in got.fields.items():
            v = np.asarray(v)[inner].astype(np.float32)
            if k == "height" and not whole:
                lo, hi = got.material["height_range"]
                v = lo + v * (hi - lo)
            if k not in total:
                total[k] = np.zeros((size, size, *v.shape[2:]), np.float32)
            total[k][there] += v * (w if v.ndim == 2 else w[..., None])
        if first is None:
            return got
        said = {(q.get("code"), q.get("message")) for q in first.warnings}
        first.warnings += [q for q in got.warnings if whole and (q.get("code"), q.get("message")) not in said]
        return first

    def evaluate(self, size: int | None = None, device=None):
        """An EvalResult as that of an .asset; its fields may have a "coat" (h, w), 1 = the clear coat is there, and those of patina.model.surface.PLACES."""
        from patina.model.surface import PLACES

        size = min(size or self.pixels, self.pixels)
        k = 2 if 2 * (self.cut[3] if self.cut else size) <= LARGEST and not self.draft else 1              # (see fine) a torn edge of paint is a yes or no at each point: from one point per pixel it would be a staircase
        m = self.measured(size * k, device, view=True)
        more = [n for n in ("coat", *PLACES) if n in self.ir["names"]]
        more += ["lay"] if "lay" in self.ir["names"] and "specular_roughness_anisotropy" in more else []
        total, weight, r = {}, np.zeros((size, size), np.float32), None
        for at in [(y, x) for y in range(k) for x in range(k)]:                    # k x k pictures, each a part of a pixel further, then their mean: needs no more room than one
            part = m if k == 1 else {n: np.asarray(a)[at[0]::k, at[1]::k] if np.ndim(a) >= 2 else a for n, a in m.items()}
            on = np.asarray(part["coverage"]) > 0
            end = tuple(int(np.flatnonzero(on.any(a)).max(initial=0)) + 1 for a in (1, 0))
            want = self._wanted(part, size)
            if self.cut:
                self.window = min((w for w in (WINDOW // 2, WINDOW) if w <= size), key=lambda w: len(windows(size, want, end, w)) * (w * w + 250_000))
            for y, x in windows(size, want, end, self.window):
                r = self._piece(part, size, y, x, total, weight, more, device, r, end)
        for n, v in total.items():
            v /= np.maximum(weight if v.ndim == 2 else weight[..., None], 1e-9)
            if (weight == 0).any():                      # where no window was made there is nothing of the shape: the mean colour, so that smaller sizes do not darken at the islands
                v[weight == 0] = v[weight > 0.5].mean(0)
            if n == "normal":
                v[..., :3] /= np.maximum(np.linalg.norm(v[..., :3], axis=-1, keepdims=True), 1e-6)
        if "lay" in total:
            r.fields.pop("lay")
            r.fields["geometry_tangent"] = self._turn(total.pop("lay"), np.asarray(m["triangle_id"])[::k, ::k])
        lo, hi = r.material["height_range"] if r.material and "height" in total else (0, 0)
        if "height" in total and size > self.window:           # each window came in its own range; now one for all
            on = np.asarray(m["coverage"])[::k, ::k] > 0
            h = total["height"]
            lo, hi = (float(h[on].min()), float(h[on].max())) if on.any() else (lo, hi)
            total["height"] = np.clip((h - lo) / max(hi - lo, 1e-9), 0, 1)
            r.material["height_range"], r.material["depth"] = [lo, hi], hi - lo
        self.shade = np.where(np.asarray(m["coverage"])[::k, ::k] > 0, np.asarray(m["ao"])[::k, ::k], -1)
        self.relief = None
        if "height" in total and hi > lo:
            self.relief = np.where(np.asarray(m["coverage"])[::k, ::k] > 0, total["height"] * (hi - lo) * 1000, NOTHING).astype(np.float16)
        r.fields.update({n: v.astype(np.asarray(r.fields[n]).dtype) for n, v in total.items()})
        if self.file.parent == FOLDER:                   # that a ready recipe finds no place for its rust or its cuts here is nothing to look into
            r.warnings = [w for w in r.warnings if w.get("code") != "W210"]
        r.warnings = [*r.warnings, *(self.of.thin(min(self.cut[3], self.of.pixels)) if self.cut else self.thin(size))]
        if size > 1024:
            self.maps.clear()                            # a gigabyte at the largest size, for each stuff
        return r


TOGETHER = 6_000_000                                     # places measured in one go


def measure_all(skins: list[tuple[Skin, int]], device=None) -> None:
    """Measures the shape for many stuffs of one model at once, each at its size (Skin.fine), and keeps that on disk: all of them look at the same whole thing, and to draw it
    from 160 sides again for every one takes most of the time."""
    from patina.mesh import raster
    from patina.shape.bake import measure

    todo = [(s, n) for s, n in ((s.of or s, n) for s, n in skins) if not s._file(f"maps{n}").exists()]
    if len(todo) < 2:
        return
    lot, count = [], 0

    def go():
        P, N = (np.concatenate([m[k][at][:, :3] for _, m, at in lot]) for k in ("position", "normal_ws"))
        got, first = measure(P, N, lot[0][0].whole, lot[0][0].edge, device=device), np.cumsum([0] + [len(at[0]) for *_, at in lot])
        for (s, m, at), a, b in zip(lot, first, first[1:]):
            s._put(m, at, {k: v[a:b] for k, v in got.items()})

    for s, n in todo:
        m = raster.rasterize(s.layout.mesh, n, device).maps
        m = {k: np.asarray(m[k]) for k in ("coverage", "position", "normal_ws")}
        at = np.nonzero(m["coverage"] > 0)
        if lot and (count + len(at[0]) > TOGETHER or s.whole is not lot[0][0].whole or s.edge != lot[0][0].edge):
            go()
            lot, count = [], 0
        lot.append((s, m, at))
        count += len(at[0])
    go()


_last: list = []


def _lines(whole: list, shaded: list):
    """The edges of a whole thing; its stuffs ask for them one after the other."""
    from patina.mesh.edge_lines import EdgeLines

    if not _last or _last[0] is not whole:
        _last[:] = [whole, EdgeLines.of([(P, N, T) for (P, T), N in zip(whole, shaded, strict=True)])]
    return _last[1]


def _together(box: np.ndarray, extra: float) -> list[np.ndarray]:
    """Which boxes (left, top, right, bottom) share a square cut-out: two of them, as long as that is less work than one for each. extra: what a cut-out costs besides, as the side of a square."""
    lots = [np.array([i]) for i in range(len(box))]
    work = lambda g: max(box[g, 2:].max(0) - box[g, :2].min(0)) ** 2 + extra**2  # noqa: E731
    while len(lots) > 1:
        gain, i, j = max((work(a) + work(b) - work(np.r_[a, b]), i, j) for j, b in enumerate(lots) for i, a in enumerate(lots[:j]))
        if gain <= 0:
            break
        lots[i] = np.r_[lots[i], lots.pop(j)]
    return lots


def reach(size: int) -> float:
    """The share of a picture of this size (along each side) that is covered when its windows are laid side by side and none is pushed back to fit."""
    step = WINDOW - 2 * EDGE
    return 1.0 if size <= WINDOW else ((size - WINDOW) // step * step + WINDOW) / size


def windows(size: int, on: np.ndarray, end: tuple[int, int] | None = None, window: int = WINDOW) -> list[tuple[int, int]]:
    """The upper left corners of the windows in which a picture is made; those with nothing in them are left out. end: beyond this row and this column there is nothing of the shape."""
    if size <= window:
        return [(0, 0)]
    step = window - 2 * EDGE
    rows, columns = ([min(i * step, size - window) for i in range(max(1, math.ceil((e - window) / step) + 1))] for e in end or (size, size))
    return [(y, x) for y in rows for x in columns if on[y:y + window, x:x + window].any()]


def pictures(P, T, pixel: float) -> tuple[list[np.ndarray], bool]:
    """(The triangles for each picture of a stuff, is a piece divided): one picture, or as many as it takes to get near the pixel size that was asked for, at most PICTURES. Loose pieces that lie near
    each other go together. One that is too large for a picture by itself (a wall) is divided by the six sides it has: a border between two pictures runs along its edges."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    a = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1) / 2
    room = 0.5 * (LARGEST * NEAR * pixel) ** 2           # square metres on one of them
    n = min(PICTURES, math.ceil(float(a.sum()) / room))
    if n < 2:
        return [np.arange(len(T))], False
    w = welded(P)[T]
    k = int(w.max()) + 1
    piece = connected_components(coo_matrix((np.ones(2 * len(w)), (np.concatenate([w[:, 0], w[:, 1]]), np.concatenate([w[:, 1], w[:, 2]]))), (k, k)), directed=False)[1][w[:, 0]]
    face = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    axis = np.abs(face).argmax(1)
    side = 1 + axis + 3 * (face[np.arange(len(T)), axis] > 0)
    large = np.bincount(piece, a)[piece] > min(room, a.sum() / n)
    _, piece = np.unique(7 * piece + side * large, return_inverse=True)
    size = np.maximum(np.bincount(piece, a), 1e-20)
    middle = np.stack([np.bincount(piece, a * P[T].mean(1)[:, i]) for i in range(3)], 1) / size[:, None]
    lots = [np.arange(len(size))]
    while len(lots) < n:
        i = max((j for j in range(len(lots)) if len(lots[j]) > 1), key=lambda j: size[lots[j]].sum(), default=None)
        if i is None:                                    # each is one single piece
            break
        lot = lots[i]
        lot = lot[np.argsort(middle[lot, np.ptp(middle[lot], axis=0).argmax()], kind="stable")]
        sums = np.cumsum(size[lot])
        cut = int(np.abs(sums[:-1] - sums[-1] / 2).argmin()) + 1
        lots[i:i + 1] = [lot[:cut], lot[cut:]]
    return [np.flatnonzero(np.isin(piece, lot)) for lot in lots], bool(large.any())


def _same(P: np.ndarray, N: np.ndarray) -> np.ndarray:
    """For each vertex the first one that lies at the same place and looks the same way (to 1 degree). A flat face out of several pieces has corners of its own for each of them;
    taken as they are, every border between them would be a cut in the picture."""
    _, g = np.unique(np.round(np.asarray(P, float), 5), axis=0, return_inverse=True)
    g, out = g.ravel(), np.full(len(P), -1)
    while (todo := np.flatnonzero(out < 0)).size:
        _, i, back = np.unique(g[todo], return_index=True, return_inverse=True)
        head = todo[i][back.ravel()]
        like = (np.einsum("ij,ij->i", N[todo], N[head]) > math.cos(math.radians(1))) | (head == todo)
        out[todo[like]] = head[like]
    return out


MANY = 20_000                                            # triangles from which helpers are worth their start


def spread_all(skins: list[Skin]) -> None:
    """Works out the missing layouts of many stuffs in several processes at once and keeps them on disk. What goes wrong here is left to Skin.layout, which then says it."""
    from patina.core.lots import WORKERS

    todo = sorted((s for s in skins if not s._file("layout").exists()), key=lambda s: -len(s.T))
    n = min(WORKERS, len(todo))
    if n < 2 or sum(len(s.T) for s in todo) < MANY:
        return
    import os
    import pickle
    import subprocess
    import sys
    from concurrent.futures import ThreadPoolExecutor

    env = os.environ | {"PYTHONPATH": os.pathsep.join(p for p in sys.path if p), "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
    left = iter(todo)                                    # the largest first, so that none is left over at the end

    def work(_):
        with subprocess.Popen([sys.executable, "-c", "from patina.shape.skin import _helper; _helper()"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env) as p:
            try:
                for s in left:
                    pickle.dump(replace(s, whole=[], shaded=[], every=None), p.stdin)
                    p.stdin.flush()
                    if (d := pickle.load(p.stdout)) is not None:
                        s._save("layout", d)
            except (OSError, EOFError, pickle.PickleError):
                pass
            finally:
                try:
                    p.stdin.close()
                except OSError:
                    pass

    with ThreadPoolExecutor(n) as pool:
        list(pool.map(work, range(n)))


def _helper() -> None:
    """One process of spread_all: a stuff comes in, its layout goes out."""
    import os
    import pickle
    import sys

    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)                                        # what a library prints must not get between
    while True:
        try:
            s = pickle.load(sys.stdin.buffer)
        except EOFError:
            return
        try:
            d = s.spread()
        except Exception:  # noqa: BLE001 - the one who asked tries it again himself and then says what is wrong
            d = None
        pickle.dump(d, out)
        out.flush()


def _unwrap(mesh, size: int, coarse: float = 0.0):
    """patina.mesh.uv.pack, quicker: the pieces are cut once and laid out on a coarse grid. (layout, size of the picture). What fills little of it, because it needs much room between
    its pieces, gets a finer grid, and then a larger picture until a pixel covers at most coarse metres (0: the size stays)."""
    from patina.mesh import uv as UV
    from patina.mesh.charts import rim

    ch = UV.compute_charts(mesh)
    a, b = np.asarray(ch.uv, float)[rim(ch.triangles.astype(np.int64))].transpose(1, 0, 2)
    needs = float(np.abs(UV._signed_area(ch.uv, ch.triangles)).sum()), float(np.linalg.norm(a - b, axis=1).sum()), int(ch.chart.max())
    grid = min(GRID, size)
    while True:
        best = _laid(ch, needs, grid)
        if best is None:                                 # so many pieces that the room between them alone is more than that
            if not coarse or grid >= LARGEST:
                raise ShapeError("its pieces cannot be laid out on one picture; make it of fewer or larger parts")
            grid *= 2
            size = max(size, grid)
            continue
        placed, d = best
        if coarse and needs[0] * (d / grid) ** 2 < UV.LEAST_FILLED and grid < min(FINER, size):
            grid *= 2
        elif coarse and grid / (d * size) > coarse and size < LARGEST:
            size *= 2
            grid = max(grid, min(GRID, size))
        else:
            return UV._assemble(mesh, UV.AtlasSettings(grid, None, PAD), placed, d, ch), size


def _laid(ch, needs, grid: int):
    """The pieces as large as they fit on so many squares: (their places, squares per metre); None when they do not fit. needs: their area, the length of their outlines, how many."""
    from patina.mesh import uv as UV

    area, long = max(needs[0], 1e-12), 0.75 * PAD * needs[1]
    free = 0.62 * grid * grid - 7 * needs[2]                      # with the room round them they take about 0.62 of the grid, measured on 60 pictures: 0.45 to 0.8
    if free <= 0:
        return None
    lo, hi, best, step = 0.0, math.sqrt(grid * grid * 0.85 / area), None, 0.07
    d = min((math.sqrt(long * long + 4 * area * free) - long) / (2 * area), hi * 0.95)
    for _ in range(24):
        a = UV._pack_charts(ch, grid, PAD, float(np.float32(d)))
        if UV._fits(a, grid, ch, d):
            lo, best = d, (a, float(np.float32(d)))
        else:
            hi = d
        if best and hi < lo * 1.03 or not best and area * (d / grid) ** 2 < 0.005:
            break
        d = min((lo + hi) / 2, lo * (1 + step)) if best else d * (1 - step)
        step = min(1.5 * step, 0.3)
    return best


def between(small: dict, island: np.ndarray, on: np.ndarray, names, part=(0, 0, 1)) -> dict:
    """Maps at a finer size where `on` says so, each pixel from the four around it that belong to the same piece. part: the finer ones are only this square (left, top, side; 0 to 1)."""
    n, s = island.shape[0], np.asarray(small["island_id"]).shape[0]
    old, at = np.asarray(small["island_id"]).ravel(), np.nonzero(on)
    x = [((np.arange(n) + 0.5) / n * part[2] + part[i]) * s - 0.5 for i in (1, 0)]                    # rows, columns
    a = [np.floor(v).astype(int) for v in x]
    f = [(v - w).astype(np.float32) for v, w in zip(x, a)]
    mine, src, full = island[at], {k: np.asarray(small[k]).ravel() for k in names}, {k: np.zeros(island.shape, np.float32) for k in names}

    def one(q):
        y, x_ = at[0][q], at[1][q]
        total, out = np.full(len(y), 1e-6, np.float32), {k: np.zeros(len(y), np.float32) for k in names}
        for dy in (0, 1):
            for dx in (0, 1):
                i = np.clip(a[0][y] + dy, 0, s - 1) * s + np.clip(a[1][x_] + dx, 0, s - 1)
                w = (np.abs(1 - dy - f[0][y]) * np.abs(1 - dx - f[1][x_]) + 1e-4) * (old[i] == mine[q])
                total += w
                for k in names:
                    out[k] += w * src[k][i]
        for k in names:
            full[k][y, x_] = out[k] / total

    lots(one, len(mine), 1 << 18)
    return full


__all__ = ["settings", "FOLDER", "MAPS", "NAMED", "RECIPES", "Skin", "Wear", "compile_skin", "filled", "ready", "replace"]
