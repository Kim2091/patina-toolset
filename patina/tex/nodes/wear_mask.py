"""wear_mask: a mask whose cause is a map of the shape; noise only breaks up its outline."""

from patina.core.registry import Float, Gray, TestSpec, node


@node(
    "wear_mask", category="tone", version=1,
    inputs={"cause": Gray}, optional_inputs={"noise": Gray},
    outputs={"out": Gray}, default_output="out",
    params={
        "level": Float(0.001, 10.0, default=0.5, doc="how much of the cause is needed, with noise of 0.5: lower lets the mask spread further from an edge or a hollow"),
        "contrast": Float(0.0, 1.0, default=0.7, doc="1 = hard edge, as of a chip; lower fades, as dirt does"),
    },
    tileable=True, res_stable=True,
    wgsl="tone/wear_mask.wgsl", entry="main",
    reference="patina.tex.reference.wear_mask:wear_mask",
    ranges={"out": (0.0, 1.0)},
    # contrast=1 is a hard step, as in threshold: at 2048 the box average of an edge is a grey texel, at 512 it is 0 or 1 (about 0.04 mean here). Not a texel-size bug.
    tests=TestSpec(res_tol=0.05, res_rel_tol=0.4),
    doc="A mask that lies where `cause` is strong: thing.convexity for chips, 1 - thing.ambient_occlusion for dirt, curvature(height, mode=\"convex\") on a flat texture. "
        "noise multiplies the cause: 0.5 leaves it as it is, 1 doubles it, 0 takes it away. So noise frays the outline, and where the cause is 0 the mask is 0, whatever the noise. "
        "For a mesh the ready calls thing.edge_wear, thing.dirt, thing.dust and thing.streaks do it in one line.",
)
def wear_mask(ctx, cause, noise, level, contrast): ...
