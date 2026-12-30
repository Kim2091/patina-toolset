"""fbm3d: fractal 3D noise of a position field (atlas materials)."""

from patina.core.registry import Enum, Float, Int, Seed, TestSpec, Vec3, Gray, node


_RES = ("the harness's smooth test fields are no positions (they swing 0.9 units over 1/32 of the tile); "
        "tests/test_atlas.py checks 512 vs 2048 on a planar position map")


@node(
    "fbm3d", category="noise", version=1,
    inputs={"position": Vec3},
    outputs={"out": Gray}, default_output="out",
    params={
        "scale": Float(0.01, 40000.0, default=4.0,
                       doc="cycles per metre of the largest octave: 2-4 for blotches the size of a "
                           "crate side, 20-50 for grain, 5000-20000 for that of blasted metal and moulded plastic (0.2 to 0.05 mm)"),
        "octaves": Int(1, 10, default=5,
                       doc="number of layers, each with twice the frequency of the last; octaves "
                           "finer than the atlas texels fade out"),
        "gain": Float(0.0, 1.0, default=0.5,
                      doc="amplitude of each octave relative to the previous: 0.3-0.4 smooth, "
                          "0.5 natural, 0.6-0.8 rough"),
        "mode": Enum("fbm", "ridged", "billow", "turbulence", default="fbm",
                     doc="fbm: soft clouds around 0.5; ridged: bright crests (veins, cracks); "
                         "billow: lumps with dark creases (2 |n|); turbulence: |n|, mostly dark"),
        "seed": Seed(doc="pattern variant; give each use its own seed (1, 2, 3...)"),
    },
    tileable=True, res_stable=True,
    wgsl="noise/fbm3d.wgsl", entry="main",
    reference="patina.tex.reference.noise3d:fbm3d",
    ranges={"out": (0.0, 1.0)},
    tests=TestSpec(skip=("resolution",), skip_reason=_RES, reference_tol=2e-5,
                   fuzz_overrides={"scale": lambda rng: float(rng.uniform(0.5, 64.0))}),
    doc="3D fractal noise of a position (prop.position, metres): continuous across UV cuts, so it "
        "is the noise for atlas materials. scale is cycles per metre; result in [0, 1] (fbm mode "
        "mostly 0.3-0.7: follow it with levels).",
)
def fbm3d(ctx, position, scale, octaves, gain, mode, seed): ...
