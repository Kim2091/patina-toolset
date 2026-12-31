"""worley3d: 3D cellular noise of a position field (atlas materials)."""

from patina.core.registry import Float, Gray, Seed, TestSpec, Vec3, node


_RES = ("the harness's smooth test fields are no positions (they swing 0.9 units over 1/32 of the tile); "
        "tests/test_atlas.py checks 512 vs 2048 on a planar position map")


@node(
    "worley3d", category="noise", version=1,
    inputs={"position": Vec3},
    outputs={"f1": Gray, "f2": Gray, "edge": Gray, "id": Gray}, default_output="f1",
    params={
        "scale": Float(0.01, 20000.0, default=10.0,
                       doc="cells per metre: 5-20 for stones or flakes on a prop, 100+ for pores"),
        "jitter": Float(0.0, 1.0, default=1.0,
                        doc="how far points stray from the cell centres: 0 = a regular grid, "
                            "1 = fully random"),
        "seed": Seed(doc="pattern variant; give each use its own seed (1, 2, 3...)"),
    },
    tileable=True, res_stable=True,
    wgsl="noise/worley3d.wgsl", entry="main",
    reference="patina.tex.reference.noise3d:worley3d",
    # bounds of a 27-cell search with points inside their cells: f1 <= sqrt(3)
    ranges={"f1": (0.0, 1.75), "f2": (0.0, 2.6), "edge": (0.0, 2.6), "id": (0.0, 1.0)},
    tests=TestSpec(skip=("resolution",), skip_reason=_RES, reference_tol=2e-5,
                   fuzz_overrides={"scale": lambda rng: float(rng.uniform(0.5, 32.0))}),
    doc="3D cellular (Voronoi) noise of a position (prop.position, metres), continuous across UV "
        "cuts. f1 / f2: distance to the nearest / second nearest cell point in cell widths (f1 mostly 0-0.9); edge = "
        "f2 - f1 (0 on cell borders; for lines of even width take cracks3d); id: one random gray per cell.",
)
def worley3d(ctx, position, scale, jitter, seed): ...
