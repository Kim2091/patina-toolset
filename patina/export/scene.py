"""What goes into a GLB: groups of triangles, one lot for each material. All of it is plain arrays in patina's frame."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Prim:
    """The triangles of one material."""

    material: int
    P: np.ndarray
    N: np.ndarray
    UV: np.ndarray                                       # in the direction that its writer wants
    T: np.ndarray
    G: np.ndarray | None = None                          # tangents (v, 4)
    C: np.ndarray | None = None
    W: np.ndarray | None = None
    plain: bool = False                                  # one colour: where the picture lies does not matter


@dataclass
class Group:
    name: str
    prims: list[Prim]


__all__ = ["Group", "Prim"]
