"""weave: cloth of round threads, woven after a draft (plain, twill, herringbone, basket, satin)."""

from patina.core.registry import Enum, Float, Gray, Id, Int, Seed, TestSpec, kernel, node
from patina.tex.reference.weave import PATTERNS, across_width, counts, samples

WEAVE = kernel(
    "weave_k", "pattern/weave.wgsl",
    params=[("count", "i32"), ("rows", "i32"), ("pattern", "u32"), ("over", "i32"), ("width", "f32"), ("across_width", "f32"), ("rough", "f32"), ("twist", "f32"), ("plies", "i32"), ("fibres", "i32"), ("hairs", "f32"), ("shrunk", "f32"), ("seed", "u32"), ("samples", "i32")],
    outputs={"height": Gray, "id": Id, "across": Gray, "tone": Gray, "hairs": Gray, "fray": Gray})


def weave_passes(plan):
    p = plan.params
    c, r = counts(p)
    plan.dispatch(WEAVE, params={"count": c, "rows": r, "pattern": PATTERNS.index(p["pattern"]), "over": p["over"], "width": p["width"], "across_width": across_width(p),
                                 "rough": p["rough"], "twist": p["twist"], "plies": p["plies"], "fibres": p["fibres"], "hairs": p["hairs"], "shrunk": p["shrunk"], "seed": p["seed"], "samples": samples(p, *plan.ctx.size)},
                  outputs={n: plan.output(n) for n in WEAVE.outputs}, label="weave")


@node(
    "weave", category="pattern", version=4,
    outputs={"height": Gray, "id": Id, "across": Gray, "tone": Gray, "hairs": Gray, "fray": Gray}, default_output="height",
    params={
        "count": Int(2, 4096, default=8,
                     doc="threads per tile that run down (rounded up to whole repeats of the pattern). Real cloth is fine: 5 threads "
                         "per cm in sacking, 10-15 in canvas, 20-25 in denim, 40 in a shirt"),
        "rows": Int(0, 4096, default=0, doc="threads per tile that run across; 0 = as many as count. Denim has 3 across for 4 down"),
        "pattern": Enum(*PATTERNS, default="plain",
                        doc="plain: one over, one under (canvas, sacking, wire mesh); twill: each row one thread further, so diagonal lines "
                            "(denim, khaki, suits); herringbone: twill that turns back every few threads; basket: groups of threads as one; "
                            "satin: long floats, smooth and shiny"),
        "over": Int(2, 7, default=2, doc="twill, herringbone: threads a down thread passes over before it dips under one (2 or 3 = denim); "
                                         "basket: threads per group"),
        "width": Float(0.1, 2.0, default=0.8,
                       doc="thread width as a fraction of the thread spacing (1 = no holes, 0.5 = open mesh, 1.3 = crammed together, "
                           "covering the threads that cross them)"),
        "across_width": Float(0.0, 1.6, default=0.0, doc="the same for the threads that run across; 0 = like width. Denim: width 1.8, across 0.75"),
        "rough": Float(0.0, 1.0, default=0.5,
                       doc="how hand-made the cloth is: threads that wander, thicken and thin, no two alike, "
                           "each a bundle of loose fibres with fuzz along its sides. 0 = smooth equal cylinders on an "
                           "exact grid (wire mesh), 0.5 = canvas, burlap, 1 = homespun, worn sacking"),
        "twist": Float(0.0, 1.0, default=0.5, doc="how hard the fibres are twisted: 0 = they lie along the thread (roving, silk), 0.5 = spun yarn, 1 = cord"),
        "plies": Int(1, 4, default=1, doc="yarns twisted together to one thread: 1 = a single yarn (denim, sacking, shirts), 2-3 = twine, tweed, knitting wool"),
        "fibres": Int(4, 64, default=16, doc="fibres seen side by side across a thread: 8 = coarse (jute, straw), 16 = wool, linen, 40 = cotton"),
        "hairs": Float(0.0, 1.0, default=0.2, doc="stray fibres: the fuzz along the sides of the threads and hairs that curl over the cloth (output hairs): 0 = none, 0.2 = cotton, 1 = jute, wool"),
        "shrunk": Float(0.0, 1.0, default=0.0,
                        doc="cloth that was washed and drew together: every float of the threads running down bows up in its middle, dives at its "
                            "ends and leans along the diagonal, and the threads running across sink between them. 0 = flat off the loom, 0.8 = jeans"),
        "seed": Seed(),
    },
    tileable=True, res_stable=True,
    passes=weave_passes, kernels=(WEAVE,),
    reference="patina.tex.reference.weave:weave",
    ranges={"height": (0.0, 1.0), "across": (0.0, 1.0), "tone": (0.0, 1.0), "hairs": (0.0, 1.0), "fray": (0.0, 1.0)},
    tests=TestSpec(
        # heights agree to 1.4e-3 over 56 random cloths (cos() of the f32 thread phase, noise octaves under the steep side of a thread).
        # Where two threads are equally high, id and across are either's; where two fibres are, tone and fray are (0.0032 of the texels);
        # with thousands of threads on 128 texels the phase of a thread is only good to 1e-3, so a hair is hit or missed (0.0024)
        reference_tol=4.5e-3, reference_id_share=2e-3, reference_tie_share={"tone": 0.008, "fray": 0.003, "hairs": 0.006, "across": 0.002},
        # 64 threads leave 8 texels per thread at 512 px: too few for the sides of a thread. 32 passes (height 0.0053).
        res_limits={"count": 32, "rows": 32},
        # Fibres and hairs finer than a texel are there at 2048 px and fade to their mean at 512. Measured, the worst case of each: across
        # 0.0155 (black or white: its borders), tone 0.0285, hairs 0.0127, fray 0.0154; their means stay the same to 0.013
        res_tol_outputs={"across": 0.02, "tone": 0.036, "hairs": 0.016, "fray": 0.02},
        skip=("seam",),
        skip_reason="id counts the threads, so the last and the first meet at the border with numbers far apart; "
                    "tests/test_weave.py checks the border of height and across"),
    doc="Woven cloth, thread by thread, each a bundle of loose fibres: canvas, sacking, denim, tweed, satin, wire mesh (rough=0). height: "
        "round threads, 1 where a thread is on top at a crossing, 0 in the holes. id: one per thread (tile_random for its shade): 1 + row "
        "for threads running across, then those running down, 0 in holes. across: 1 where a thread running across the tile is on top (the "
        "share of it where threads are finer than a texel), to give the two directions their own colour (denim: mix(blue, white, "
        "w.across)). tone: light and dark of the single fibres and threads, about 0.4 on average: mix(dark, light, w.tone) is the colour "
        "of the yarn. hairs: 1 on loose fibres and stray hairs, also over the holes: the mask of a layer for them. fray: 0 where the yarn "
        "is tight and sleek, 1 where it is worn loose, for the roughness (0.6 + 0.3*w.fray).",
)
def weave(ctx, count, rows, pattern, over, width, across_width, rough, twist, plies, fibres, hairs, shrunk, seed): ...
