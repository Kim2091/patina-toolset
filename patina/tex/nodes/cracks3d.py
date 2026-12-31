"""cracks3d: a net of cracks on a mesh, with the true distance along the surface (atlas materials)."""

from patina.core.registry import Float, Gray, Seed, TestSpec, Vec3, node


@node(
    "cracks3d", category="noise", version=1,
    inputs={"position": Vec3, "normal": Vec3},
    outputs={"far": Gray, "id": Gray}, default_output="far",
    params={
        "scale": Float(0.01, 20000.0, default=10.0, doc="pieces per metre: 250 for old enamel, 20 for dry mud"),
        "jitter": Float(0.0, 1.0, default=1.0, doc="0 = square pieces, 1 = fully random"),
        "seed": Seed(doc="pattern variant; the pieces are the cells of worley3d with the same seed"),
    },
    tileable=True, res_stable=True,
    wgsl="noise/cracks3d.wgsl", entry="main",
    reference="patina.tex.reference.noise3d:cracks3d",
    ranges={"far": (0.0, 2.0), "id": (0.0, 1.0)},
    tests=TestSpec(skip=("resolution",), skip_reason="the harness's smooth test fields are no positions or normals; tests/test_atlas.py checks 512 vs 2048 on a plane",
                   reference_tol=1e-3, fuzz_overrides={"scale": lambda rng: float(rng.uniform(0.5, 32.0))}),
    doc="A net of cracks on a surface: position (prop.position, metres) and normal (prop.normal_ws) in, continuous across UV cuts. far = distance to the nearest crack along "
        "the surface, in cell widths (divide by scale for metres), so a line `far / scale < 0.0001` is equally wide everywhere; worley3d's edge swells where cells meet. "
        "id: one random gray per piece. Bend the position with fbm3d first, else the cracks are straight.",
)
def cracks3d(ctx, position, normal, scale, jitter, seed): ...
