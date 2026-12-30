"""docs/cookbook.md: every material of presets/ has a section and a picture, and renders without a warning."""

from __future__ import annotations

import numpy as np
import pytest

from patina import cookbook_gen

NAMES = [p.stem for p in cookbook_gen.recipe_files()]


def test_there_are_twenty():
    assert len(NAMES) == 24


def test_the_page_shows_them_all():
    assert cookbook_gen.check_markdown() == [] and cookbook_gen.main(["--check"]) == 0


def test_pictures_exist():
    missing = [n for n in NAMES if not (cookbook_gen.IMG_DIR / f"{n}.png").is_file()]
    assert not missing, f"run PATINA_DEVICE=cpu python -m patina.cookbook_gen {' '.join(missing)}"


@pytest.mark.parametrize("name", NAMES)
def test_recipe_renders_without_warnings(name):
    pm, diags, _ = cookbook_gen.preview(cookbook_gen.RECIPE_DIR / f"{name}.pat", 256)
    assert pm.kind == "material"
    assert diags == [], [f"{d.get('code')} {d.get('message')}" for d in diags]
    for f in (pm.albedo, pm.roughness, pm.height, pm.normal) if hasattr(pm, "roughness") else ():
        assert np.isfinite(f).all()
