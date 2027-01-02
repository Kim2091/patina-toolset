"""A shape file's result: named parts and what they are made of.

    from patina.shape import *

    def build():
        m = Model()
        m.stuff("paint", colour="#7c1f1a", rough=0.35, coat=1)
        m.add("lid", plate(rect(0.4, 0.3, 0.03), 0.012).of("paint"))
        return m
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from patina.model import build as B
from patina.shape import lines as L
from patina.shape.net import area_of, boxed, Net, Part, ShapeError
from patina.shape.read import BROUGHT
from patina.shape.skin import Skin, Wear, pictures, spread_all
from patina.shape.stuff import READY, skin_text, stuff

stuff_doc = " ".join(stuff.__doc__.split())

FOLDER: list[Path] = []                                  # where the shape file lies that is being built: its pictures and originals are found from there


def here() -> Path:
    return FOLDER[-1] if FOLDER else Path.cwd()


@dataclass
class Named:
    name: str
    part: Part
    seconds: float = 0.0
    detail: float = 0.0                                  # detail() when it was added
    made: int = 0                                        # triangles before tidy()
    thing: str = ""                                      # thing(): which object of a scene it belongs to


@dataclass
class Model:
    """Collects the parts. Triangles, checks, pictures and files are made from it by ``patina check | mesh | sheet | export FILE.py``."""

    name: str = ""
    parts: list[Named] = field(default_factory=list)
    stuffs: dict = field(default_factory=dict)
    originals: list = field(default_factory=list)
    asked: list[str] = field(default_factory=list)       # every name that was added, also when only some are built
    seconds: float = 0.0
    open: list[str] = field(default_factory=list)        # see_through(): parts whose gaps are meant
    into: list[str] = field(default_factory=list)        # goes_into(): parts that end inside others on purpose
    whole_: list[str] = field(default_factory=list)      # keep(): parts whose triangles stay as they were made
    sizes: dict = field(default_factory=dict)            # measures(): {part: ((wide, deep, high), where that comes from)}
    aged: Wear | None = None                             # wear(): for every stuff that says nothing about it itself
    now: str = ""                                        # thing(): what add() belongs to from here on

    def stuff(self, name: str, colour=None, rough: float = 0.5, metal: float = 0.0, coat: float = 0.0, clear: float = 0.0, glow: float = 0.0, picture=None, size=1.0, two_sided: bool = False,
              worn: float | None = None, dirt: float | None = None, dust: float | None = None, rust: float | None = None, under: str | None = None, skin=None, pixel: float | None = None, seed: int = 0, wood: bool = False, tune: dict | None = None,
              diffuse_rough: float | None = None, specular: float | None = None, specular_colour=None, ior: float | None = None,
              anisotropy: float | None = None, anisotropy_turn: float | None = None, coat_rough: float | None = None, coat_colour=None, coat_ior: float | None = None, coat_darkening: float | None = None,
              fuzz: float | None = None, fuzz_colour=None, fuzz_rough: float | None = None, film: float | None = None, film_thick: float | None = None, film_ior: float | None = None) -> str:
        k = stuff(name, colour, rough, metal, coat, clear, glow, picture, size, two_sided, worn, dirt, dust, rust, under, skin, pixel, seed, wood, tune, diffuse_rough, specular, specular_colour, ior, anisotropy, anisotropy_turn, coat_rough,
                  coat_colour, coat_ior, coat_darkening, fuzz, fuzz_colour, fuzz_rough, film, film_thick, film_ior, base=here())
        if name in self.stuffs and repr(self.stuffs[name]) != repr(k):
            raise ShapeError(f'stuff("{name}") is there already and looks different; the first would be lost without a word. Give one of them another name')
        self.stuffs[name] = k
        return name

    def wear(self, worn: float = 0.4, dirt: float | None = None, dust: float | None = None, rust: float = 0.0, seed: int = 0, pixel: float | None = None) -> None:
        """Ages the whole thing, each stuff in its own way, from 0 (new) to 1 (a wreck): 0.2 looked after, 0.4 used every day, 0.7 left outside. dirt and dust: as much as
        worn, a little less, when nothing is said. A stuff with a worn, dirt, dust or rust of its own keeps that; glass, lights and dark rooms stay as they are. Without this
        line, and when most of the surface is worn, the stuffs that say nothing age like the most worn one; worn=0 keeps a stuff new."""
        self.aged = Wear(worn, 0.8 * worn if dirt is None else dirt, 0.6 * worn if dust is None else dust, rust, None, seed, None, pixel)
        for k in ("worn", "dirt", "dust", "rust"):
            if not 0 <= getattr(self.aged, k) <= 1:
                raise ShapeError(f"wear: {k}={getattr(self.aged, k)}, from 0 to 1")

    def thing(self, name: str) -> None:
        """Every part that is added from here on belongs to this object of a scene; what came before stays with the one before. An object ages by its own size and its own shape: without this line a vehicle on
        a battlefield of 300 m got the stains of something 300 m large, and its edges were too small to be found, so it looked new. Objects do not darken, dirty or cut each other. One line for each: `m.thing("tank")`."""
        self.now = name

    def see_through(self, *names: str) -> None:
        """Says that one may look through the narrow gaps at these parts (vents, slats, a loose lid), so that `patina check` does not name them (W446). A name also stands for
        all that begin with it: `lamp` for `lamp_rim`. After the parts were added."""
        for n in names:
            if not any(x == n or x.startswith(n + "_") for x in self.asked):
                raise ShapeError(f'see_through("{n}"): no part is called that; parts so far: ' + ", ".join(self.asked))
        self.open += names

    def goes_into(self, *names: str) -> None:
        """Says that these parts go on inside others on purpose: what moves there (a piston in its cylinder) or what a collar, a cushion or a rim hides (a tyre on its wheel). They are not cut off at the surface
        when the model is loaded, as every other part is, and `patina check` does not name them (W447).
        Not for rings, ribs and words on a body: those become one skin with fuse(). A name that no part has exactly stands for all that begin with it. After the parts were added."""
        for n in names:
            if not any(x == n or x.startswith(n + "_") for x in self.asked):
                raise ShapeError(f'goes_into("{n}"): no part is called that; parts so far: ' + ", ".join(self.asked))
        self.into += names

    def measures(self, sizes: dict, source: str = "") -> None:
        """The real measures in metres (wide, deep, high), written down before the first line is drawn: m.measures({"whole": (0.54, 0.42, 1.75), "nozzle": (None, None, 0.21)}, source="data sheet").
        None: not known. `patina check` says what was built differently (W448): the whole by more than 5 %, a part by more than 10 %. source: where they come from."""
        for n, v in sizes.items():
            if len(v) != 3 or not any(v) or any(x is not None and not x > 0 for x in v):
                raise ShapeError(f'measures: "{n}" is {v!r}; three numbers in metres (wide, deep, high), None for what is not known')
        self.sizes.update({n: (tuple(v), source) for n, v in sizes.items()})

    def keep(self, *names: str) -> None:
        """Says that the triangles of these parts stay exactly as they were made; without names: of all. Every other part is made lighter at the end, nearly everywhere by less than half of detail(). A name
        also stands for all that begin with it: `door` for `door_handle`. After the parts were added."""
        for n in names:
            if not any(x == n or x.startswith(n + "_") for x in self.asked):
                raise ShapeError(f'keep("{n}"): no part is called that; parts so far: ' + ", ".join(self.asked))
        self.whole_ += names or [""]

    def tidy(self) -> None:
        """What was added under one name becomes one part, its closed pieces that run into each other one skin; a part that stands in another one ends at its surface; every part gets the triangles that it needs, and large flat faces are shaded flat; load() does it at the end."""
        from patina.mesh import lean
        from patina.shape.fuse import cut_back
        from patina.shape.tidy import finished, level

        same: dict[str, Named] = {}
        for x in self.parts:
            y = same.setdefault(x.name, x)
            if y is not x:
                y.part, y.seconds, y.detail = y.part + x.part, y.seconds + x.seconds, min(y.detail, x.detail)
        self.parts[:] = same.values()
        go = lean.ready() and "" not in self.whole_
        named = lambda x, by: any(n in ("", x.name) or x.name.startswith(n + "_") for n in by)  # noqa: E731
        clear = sorted({n.stuff for x in self.parts for n in x.part.nets if self.look(n.stuff or "grey").clear})
        for x in self.parts:
            x.made = x.made or x.part.triangles
        those = [x for x in self.parts if not named(x, self.whole_)]
        for x, part in zip(those, finished([(x.part, [c for c in clear if any(n.stuff == c for n in x.part.nets)], x.detail if go else None) for x in those])):
            x.part = part
        for thing in dict.fromkeys(x.thing for x in self.parts):        # objects of a scene leave each other alone, so a change to one costs nothing for the rest
            those = [x for x in self.parts if x.thing == thing]
            ends = cut_back([x.part for x in those], clear, [i for i, x in enumerate(those) if named(x, [*self.whole_, *self.into])])
            for x, part in zip(those, ends):
                x.part = part if named(x, self.whole_) else level(part)

    stuff.__doc__ = "Adds a material to this model; one of the ready materials with the same name is replaced. " + stuff_doc.split(". ", 1)[1]

    def look(self, name: str):
        k = self.stuffs.get(name) or READY.get(name) or BROUGHT.get(name)
        if k is None:
            raise ShapeError(f'there is no stuff "{name}"; add it with m.stuff("{name}", colour="#rrggbb"), or use one of ' + ", ".join(sorted({*READY, *self.stuffs})))
        return k

    def wants(self, name: str) -> bool:
        """Is this part to be built? No, when `--only` asks for others: a way round slow steps."""
        return Model.wanted is None or any(name == o or name.startswith(o + "_") for o in Model.wanted)

    def add(self, name: str, part, stuff: str | None = None) -> Part:  # noqa: A002
        """Adds a part under a name. part: a Part, a list of them, or a function that makes one (it is only called when the part is wanted, and its time is measured).
        stuff: for everything in it that has none yet. Gives the part back."""
        t = time.perf_counter()
        self.asked += [name] * (name not in self.asked)
        if callable(part) and not isinstance(part, Part):
            if not self.wants(name):
                return Part()
            part = part()
        if not isinstance(part, Part):
            try:
                part = sum(part, Part())
            except TypeError:
                raise ShapeError(f'add("{name}", ...): that is a {type(part).__name__}, not a part') from None
        if stuff:
            part = part.of(stuff)
        for n in part.nets:
            self.look(n.stuff or "grey")
            if not (np.isfinite(n.P).all() and np.isfinite(n.N).all()):
                raise ShapeError(f'part "{name}" ({n.stuff or "grey"}) has places that are not numbers')
        if self.wants(name):
            self.parts.append(Named(name, part, time.perf_counter() - t, L.tolerance(), thing=self.now))
        return part

    def snow(self, deep: float = 0.06, melt: float = 0.3, steep: float = 50.0, wind: float = 0.3, fine: float | None = None, seed: int = 0, warm: tuple = (), stuff: str = "snow") -> None:
        """Lets it snow on everything that was added so far, and thaw again: a layer with a thickness of its own, one part for each part it lies on (`snow_lid` on `lid`), so it can move with it.
        It falls straight down in several goes, slides where it stands too steep, and then melts from its borders inwards; nothing lies under an overhang, and below a high one its edge is soft, for flakes drift. deep: metres that fall on a level
        place; melt: how much of that is gone again, 0 fresh, 0.3 open at the edges, 0.8 a few remains; steep: degrees at which nothing holds on the thing any more; wind: 0 even, 1 in drifts; fine: metres of one
        triangle, a fifth of deep when nothing is said. warm: names of parts on which it melts at once (an exhaust). stuff: what it is made of. Paint below it that has stood in the water: skin="armour", tune={"melt": 1}."""
        from patina.shape.snow import settle

        if not 0.005 <= deep <= 1:
            raise ShapeError(f"snow: deep={deep}, from 0.005 to 1 metre")
        if not 0 <= melt <= 1:
            raise ShapeError(f"snow: melt={melt}, from 0 to 1")
        t = time.perf_counter()
        of = {x.name: x.thing for x in self.parts}
        for name, part in settle([(x.name, x.part) for x in self.parts], deep, melt, steep, wind, fine, seed, tuple(warm)).items():
            self.asked.append(f"snow_{name}")
            if self.wants(f"snow_{name}"):
                self.look(stuff)
                self.parts.append(Named(f"snow_{name}", part.of(stuff), time.perf_counter() - t, L.tolerance(), thing=of.get(name, "")))
                self.keep(f"snow_{name}")
                self.into.append(f"snow_{name}")                # it lies on the thing, and round what stands on it
        self.open.append("snow")

    def original(self, part: Part) -> Part:
        """The old mesh that this one replaces: it is not part of the model, but ``--against original`` shows and measures both."""
        self.originals.append(part)
        return part

    def whole(self) -> Part:
        return sum((x.part for x in self.parts), Part())

    @property
    def triangles(self) -> int:
        return sum(x.part.triangles for x in self.parts)

    def build(self, ms: float = 0.0, skins: bool = True) -> B.Model:
        """skins=False: without the pictures of worn stuffs, only their recipes are read; for looking at the form."""
        return as_model([(x.name, x.part) for x in self.parts], self.look, ms, self.aged, skins, [x.thing for x in self.parts])


Model.wanted = None


def aged(k, all_: Wear | None):
    """The look with the wear it has in this model: its own, or that of the whole model."""
    if k.clear or k.glow or k.brought or k.name in ("dark", "mirror", "snow"):
        return replace(k, wear=None)
    if k.wear is None or not k.wear.given:
        kind = k.wear.kind if k.wear is not None else None
        return replace(k, wear=(k.wear if kind in ("wood", "leather") else None) if all_ is None else replace(all_, under=k.wear.under if k.wear else None, kind=kind, tune=k.wear.tune if k.wear else ()))
    return k


def beside(looks: list, area: list[float]) -> Wear | None:
    """The wear of stuffs that say nothing when the model says nothing either: that of the most worn one, if most of the surface (area: of each) is worn. New screws in a rusty panel
    look like plastic; a rubbed knob on a new device says nothing about the rest."""
    own = [k.wear for k in looks if k.wear is not None and k.wear.given and k.wear.worn + k.wear.rust > 0]
    if not own or sum(a for k, a in zip(looks, area) if k.wear in own) < 0.5 * sum(area):
        return None
    w = max(own, key=lambda w: w.worn + w.rust)
    return Wear(w.worn, w.dirt, w.dust, w.rust, None, w.seed)


def as_model(parts: list[tuple[str, Part]], look, ms: float = 0.0, wear: Wear | None = None, skins: bool = True, things: list[str] | None = None) -> B.Model:
    """Parts as Patina's own kind of model: one mesh for each stuff, the picture laid on in repeats, or made for the shape when the stuff has aged.
    things: the object of a scene that each part belongs to (Model.thing); each is worked out as if it stood alone."""
    if things and len(set(things)) > 1:
        out, taken = [], set()
        for k in dict.fromkeys(things):
            for q in as_model([p for p, t in zip(parts, things, strict=True) if t == k], look, ms, wear, skins).meshes:
                name = q.name if q.name not in taken else next(x for x in (f"{q.name}_{k or 'rest'}" + "_" * j for j in range(99)) if x not in taken)
                taken.add(name)
                out.append(replace(q, look=name))
        return B.Model(out, ms)
    groups: dict[str, list[tuple[str, Net]]] = {}
    for name, p in parts:
        for n in p.nets:
            groups.setdefault(n.stuff or "grey", []).append((name, boxed(n)))
    if not groups:
        raise ShapeError("the model has no parts")
    out = []
    P = np.concatenate([n.P for l in groups.values() for _, n in l])  # noqa: E741
    big = float(np.linalg.norm(np.ptp(P, axis=0)))
    solid = [n for s, l in groups.items() if not look(s).clear for _, n in l]  # noqa: E741
    whole, shaded = [(n.P, n.T) for n in solid], [n.N for n in solid]
    wear = wear or beside([look(s) for s in groups], [sum(float(area_of(n.P, n.T).sum()) for _, n in l) for l in groups.values()])  # noqa: E741
    worn: list[tuple[int, Skin, np.ndarray, object]] = []    # where in `out`, the stuff, its colours, its look: their pictures are laid out together at the end
    for s, l in groups.items():  # noqa: E741
        k = aged(look(s), wear)
        first, ends = np.cumsum([0] + [len(n.P) for _, n in l]), np.cumsum([0] + [len(n.T) for _, n in l])
        cat = lambda f, l=l: np.concatenate([f(n) for _, n in l]).astype(np.float32)  # noqa: E731, E741
        named: list[tuple[str, int, int]] = []
        for (name, _), a, b in zip(l, ends, ends[1:]):
            if named and named[-1][0] == name:
                named[-1] = (name, named[-1][1], int(b))
            else:
                named.append((name, int(a), int(b)))
        P = cat(lambda n: n.P)
        C = cat(lambda n: np.ones((len(n.P), 3)) if n.C is None else n.C)
        if k.wear is not None:
            N, T = cat(lambda n: n.N), np.concatenate([n.T + o for (_, n), o in zip(l, first)])
            edge = float(np.clip(0.011 * big, 0.002, 0.014))
            text, file = skin_text(k, look, edge * 0.8, big)
            pixel, names = k.wear.pixel or float(np.clip(0.0003 * big, 0.0001, 0.001)), list(dict.fromkeys(n for n, _, _ in named))
            Skin(s, text, file, P, N, T, named, whole, shaded, edge, pixel).ir                  # says what is wrong with the recipe
            if skins:
                lots, divided = pictures(P, T, pixel)
                for i, t in enumerate(lots):
                    own = s if not i else next(x for x in (f"{s}_{i + 1}" + "_" * j for j in range(99)) if x not in groups)
                    at = np.searchsorted(t, [x for _, a, b in named for x in (a, b)]).reshape(-1, 2)
                    has = [(n, int(a), int(b)) for (n, _, _), (a, b) in zip(named, at) if b > a]
                    v, F = np.unique(T[t], return_inverse=True)
                    skin = Skin(own, text, file, P[v], N[v], F.reshape(-1, 3), has, whole, shaded, edge, pixel, names=names, every=(P, T) if divided else None)
                    worn.append((len(out), skin, C[v], k))
                    out.append(None)
                continue
        out.append(B.Mesh(s, {}, P, cat(lambda n: n.N), cat(lambda n: n.UV) / np.asarray(k.size, np.float32), np.concatenate([n.T + o for (_, n), o in zip(l, first)]).astype(np.uint32),
                          C, np.zeros(len(P), np.float32), k.file, named, k))
    spread_all([x[1] for x in worn])
    for i, skin, C, k in worn:
        lay = skin.layout
        uv = np.stack([lay.mesh.uv[:, 0], 1 - lay.mesh.uv[:, 1]], 1)
        out[i] = B.Mesh(skin.name, {}, lay.mesh.position, lay.mesh.normal, uv.astype(np.float32), lay.mesh.triangles.astype(np.uint32), C[lay.corner], np.zeros(len(uv), np.float32), k.file, skin.parts, k, skin)
    return B.Model(out, ms)


__all__ = ["Model", "as_model", "here"]
