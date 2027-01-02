"""brick_faces: fired bricks, one by one, for bricks that any other node laid out. Reference and full description:
patina/tex/reference/brick_faces.py."""

from patina.core.registry import Color, Float, Gray, Id, Length, Seed, TestSpec, Vec2, kernel, node
from patina.tex.nodes._spatial import BLUR_KERNELS, JFA_KERNELS, emit_blur, emit_jfa
from patina.tex.nodes.fill_joints import PICK
from patina.tex.nodes.masonry import BOX
from patina.tex.nodes.stone_faces import CRUMB, MARK, emit_near
from patina.tex.reference.brick_faces import SLIVER

SHAPE = ("size", "proud", "uneven", "chips", "spalled", "cracks", "rough", "worn", "joint", "seed")
FACE = kernel("brick_faces", "pattern/brick_faces.wgsl", params=[(n, "u32" if n == "seed" else "f32") for n in SHAPE],
              inputs={"pieces": Id, "near": Vec2, "reach": Color}, outputs={"dst": Color, "more": Color, "number": Id})
OUT = kernel("brick_faces_out", "pattern/brick_faces_out.wgsl", inputs={"src": Color, "more": Color, "number": Id, "tight": Gray, "wide": Gray},
             outputs={"height": Gray, "id": Id, "tone": Gray, "holes": Gray, "edge": Gray, "piece": Id, "chip": Gray})


def brick_passes(plan):
    p, pieces = plan.params, plan.input("id")
    near, reach = emit_near(plan, pieces)
    # slivers and stray texels go to the nearest real brick or to the joint
    keep, tidy = plan.temp(Gray), plan.temp(Id)
    crumb = {"smallest": SLIVER * p["size"], "narrowest": SLIVER * p["size"]}
    plan.dispatch(CRUMB, params=crumb, inputs={"pieces": pieces, "reach": reach, "near": near}, outputs={"dst": keep, "tidy": plan.temp(Id)}, label="brick_crumbs")
    plan.dispatch(CRUMB, params=crumb, inputs={"pieces": pieces, "reach": reach, "near": emit_jfa(plan, keep, seed_off=False, label="brick_real")},
                  outputs={"dst": plan.temp(Gray), "tidy": tidy}, label="brick_tidy")
    near, reach = emit_near(plan, tidy)
    raw, more, number, flat, tight, wide = plan.temp(Color), plan.temp(Color), plan.temp(Id), plan.temp(Gray), plan.temp(Gray), plan.temp(Gray)
    plan.dispatch(FACE, params={n: p[n] for n in SHAPE}, inputs={"pieces": tidy, "near": near, "reach": reach},
                  outputs={"dst": raw, "more": more, "number": number}, label="brick_faces")
    plan.dispatch(PICK, inputs={"src": more}, outputs={"dst": flat}, label="brick_plane")
    emit_blur(plan, flat, tight, p["size"] / 40.0, "brick_tight")
    emit_blur(plan, flat, wide, p["size"] / 9.6, "brick_wide")
    plan.dispatch(OUT, inputs={"src": raw, "more": more, "number": number, "tight": tight, "wide": wide}, outputs={n: plan.output(n) for n in OUT.outputs}, label="brick_out")


@node(
    "brick_faces", category="pattern", version=1,
    replaced_by="take bricks(id=...): the same id, size = the height of a course, joint = the same; it lays its own mortar, so fill_joints() falls away. "
                "A wall from a photo: patina start bricks PHOTO -o FOLDER",
    inputs={"id": Id},
    outputs=dict(OUT.outputs), default_output="height",
    params={
        "size": Length(0.005, 0.5, default=0.1, doc="Goes in a later version: take bricks. height of a brick (the shorter side of its face), fraction of the tile width. Chips, folds and grain follow from it; relief = size is true to scale"),
        "proud": Float(0.0, 1.0, default=0.5, doc="how far the bricks stand out of the joints: 0 = flush, 0.5 = 1 cm on a common brick, 1 = far out"),
        "uneven": Float(0.0, 1.0, default=0.5, doc="how much one stands out more than another, leans and lies askew: 0 = laid by a machine, 0.5 = by hand"),
        "chips": Float(0.0, 1.0, default=0.5, doc="nicks along the edges and knocked-off corners: 0 = none, 0.5 = most bricks a little and a few badly, 1 = salvaged bricks"),
        "spalled": Float(0.0, 1.0, default=0.25, doc="share of the bricks that have lost a part of their fired skin (frost): 0 = none"),
        "cracks": Float(0.0, 1.0, default=0.5, doc="folds and firing cracks in the clay: 0 = none, 0.5 = on about half of the face, 1 = all over"),
        "rough": Float(0.0, 1.0, default=0.5, doc="drag marks, dents, pits and grain: 0 = pressed smooth (clinker), 0.5 = common brick, 1 = moulded by hand"),
        "worn": Float(0.0, 1.0, default=0.0, doc="0 = sharp edges, 0.4 = weathered for a century, 1 = rounded off"),
        "joint": Length(0.0, 0.1, default=0.0, doc="width taken off between bricks that touch (tiles, layout: ids without gaps), fraction of the tile width"),
        "seed": Seed(),
    },
    tileable=True, res_stable=True,
    passes=brick_passes, kernels=BLUR_KERNELS + JFA_KERNELS + (MARK, BOX, CRUMB, PICK, FACE, OUT),
    reference="patina.tex.reference.brick_faces:brick_faces",
    ranges={n: (0.0, 1.0) for n in ("tone", "holes", "edge", "chip")},
    tests=TestSpec(
        reference_tol=1e-3, reference_id_share=2e-3, roll_tol=1e-3,
        # grain, folds and pits a texel wide at 512 against the mean of 16 texels. Measured, worst case of each: height 0.0034, tone 0.0349,
        # holes 0.0273, chip 0.0152; the means stay the same to 0.001, chip 0.004, correlation 0.84 to 1
        res_tol_outputs={"height": 0.004, "tone": 0.039, "holes": 0.031, "chip": 0.017}),
    doc="Turns flat pieces into fired bricks that stand out of their joints: common brick, clinker, old salvaged brick, blocks, brick floors. Give it the id of any "
        "layout: the bricks patina measure --rows found, masonry(...).id, tiles, hex. Every brick gets a face of its own: tilt and gentle dips, drag marks of the clay "
        "lengthwise, folds, pits, a sharp crumbled arris; some are nearly whole, others have lost a corner, a piece of an edge or their fired skin. Follow it with "
        "fill_joints(b.height, id=b.id, size=the same, sag=0.5) for the mortar. height: 0 = plane of the joints, relief = size is true to scale. id: 0 outside of the "
        "crumbled outline; piece: the same without the 0 (tile_random, palette(id=): each brick its own colour). tone: colour * (0.5 + b.tone), firing clouds, grain, dark "
        "hollows. chip: broken places, which show paler clay: mix(skin, fresh, 0.5 * b.chip). holes: pits and folds (dirt). edge: 1 on the outline. A piece "
        "narrower than a third of size is left to the mortar. For large blocks give the size of a common brick beside them, or the damage grows with them; for broken stone take stone_faces.",
)
def brick_faces(ctx, id, size, proud, uneven, chips, spalled, cracks, rough, worn, joint, seed): ...
