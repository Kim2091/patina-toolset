"""Tools for rare jobs, each in a file of its own that is imported by name: ``from patina.shape.extras.plates import *``. ``patina shape`` lists them, ``patina shape plates`` shows one with an example.

What belongs here: it is hard to get right by hand, but most models never need it. What nearly every model needs is in patina.shape itself; what only one model needs stays beside that model.
A new one is a file here whose text begins with one sentence on what it is for, then an example, and that names its tools in ``__all__``."""

from importlib import import_module
from pkgutil import iter_modules


def extras() -> dict:
    """{name: module} of all there are."""
    return {m.name: import_module(f"{__name__}.{m.name}") for m in iter_modules(__path__)}
