"""The textures that the builders of models use: one ``.pat`` each, in this folder. The file of a builder names its own with ``look(...)``.

A builder lays its triangles onto the picture on purpose (the wire's hooks where the rust starts, the leaf on the leaf), so another texture must be laid
out in the same way: copy the file, change it, and name it in the recipe: ``model([fence], looks=[("fence_wire", "my_wire.pat")])``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

FOLDER = Path(__file__).parent


@dataclass(frozen=True)
class Look:
    name: str
    doc: str
    size: tuple[float, float]                            # metres that one picture covers: across, down
    layout: str                                          # what lies where on it
    through: tuple[float, float, float] | None = None    # thin leaves: the share of the light that comes through, in each colour
    two_sided: bool = False                              # one sheet of triangles seen from both sides (leaves, blades)
    # what follows is for shapes (patina.shape), which bring looks of their own
    path: Path | None = None                             # its picture, when that is not in this folder
    plain: tuple | None = None                           # no picture at all: ((r, g, b) linear, roughness, metal)
    image: object = None                                 # a colour picture as (h, w, 3 or 4) uint8, sRGB: an original's own texture; the colour in plain is multiplied with it
    coat: float = 0.0                                    # a clear, glossy layer on top: car paint, varnish, glazed tiles
    clear: float = 0.0                                   # glass: the share of the light that goes straight through
    glow: float = 0.0                                    # how brightly it shines by itself, 1 = like a sunlit wall
    wear: object = None                                  # patina.shape.skin.Wear: how it has aged, laid onto the shape it is on
    maps: dict | None = None                             # an original's other pictures (patina.shape.read); roughness and metal in plain are multiplied with theirs
    surface: object = None                               # patina.model.surface.Surface: the other inputs of OpenPBR; None = only what is above, drawn as it always was

    @property
    def brought(self) -> bool:
        """Did it come with an original mesh, with pictures?"""
        return self.image is not None or bool(self.maps)

    @property
    def file(self) -> Path:
        return self.path or FOLDER / f"{self.name}.pat"


LOOKS: dict[str, Look] = {}                              # filled when the builders are loaded (patina.model.registry.builders)


def look(name: str, doc: str, size: tuple[float, float], layout: str, through=None, two_sided: bool = False) -> str:
    LOOKS[name] = Look(name, doc, size, layout, through, two_sided)
    return name


__all__ = ["FOLDER", "LOOKS", "Look", "look"]
