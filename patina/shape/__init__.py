"""Detailed meshes written as Python: ``from patina.shape import *`` in a file with a ``build()`` that gives back a :class:`Model`. Guide: ``patina guide shape``."""

import math

import numpy as np

from patina.shape.fuse import carve, fuse, weld
from patina.shape.hit import hit
from patina.shape.ground import Ground, Surface, along, around, ground, land, nearest
from patina.shape import kit as _kit, plates as _plates
from patina.shape.kit import *  # noqa: F403
from patina.shape.lighter import lighter
from patina.shape.lines import (arc, area2, circle, curve, detail, ellipse, evenly, fill, finer, grown, hanging, helix, inside, length, mirrored, ngon, outline, rect, ring, rounded, slot)
from patina.shape.mend import faults, mend
from patina.shape.model import Model
from patina.shape.net import Net, Part, Place, ShapeError, Soup, join, place, unit
from patina.shape.plates import *  # noqa: F403
from patina.shape.press import Rim, bead, crest, cut, groove, move, over, press, punch, rims, seam, step, thick, wrapped
from patina.shape.read import read
from patina.shape.remesh import remesh
from patina.shape.sheet import Cage, Sheet, sheet
from patina.shape.solids import ball, bellows, block, box, chain, loft, plate, rings, rope, spring, sweep, tube, turned

mm, cm = 0.001, 0.01

__all__ = ["Cage", "Ground", "Model", "Net", "Part", "Place", "Rim", "ShapeError", "Sheet", "Soup", "Surface", "along", "arc", "around", "area2", "ball", "bead", "bellows", "block", "box", "carve", "chain", "circle", "cm",
           "crest", "curve", "cut", "detail", "ellipse", "evenly", "faults", "fill", "finer", "fuse", "groove", "ground", "grown", "hanging", "helix", "hit", "inside", "join", "land", "length", "lighter", "loft",
           "math", "mend", "mirrored", "mm", "move", "nearest", "ngon", "np", "outline", "over", "place", "plate", "press", "punch", "read", "rect", "remesh", "rims", "ring", "rings", "rope", "rounded", "seam", "sheet", "slot", "spring", "step",
           "sweep", "thick", "tube", "turned", "unit", "weld", "wrapped", *_kit.__all__, *_plates.__all__]
