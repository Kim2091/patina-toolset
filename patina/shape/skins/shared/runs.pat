# Water that ran down a wall and dried there, with use("shared/runs.pat"). It leaves a bolt, a seam or a ledge in a few thin streams: each wanders a little, gets thinner, ends in a drop,
# and has dried from its middle outward, so its rim is the darkest. What it carried (rust, soot, lime) is the recipe's own colour.
# It needs, set before the use line:
#   run_at      the place, metres: thing.position
#   run_dir     thing.normal_ws
#   run_from    where the water comes from: thing.run_start(r)
#   run_near    thing.runs(r), with the same r
#   run_much    0 no stream starts there, 1 one beside the other; asked where the water comes from
#   run_long    how far the longest comes, metres, at most r
#   run_wide    how wide a stream is, metres: 0.004
#   run_seed    a number
# It gives: run_streams, 0 to 1, and run_veil, the thin film right below where it starts. What dried is a film that the paint shows through: multiply the paint with its colour, do not mix it in, or brown on white turns pink.
run_xyz  = split_vec3(run_at)
run_nrm  = split_vec3(run_dir)
run_top  = split_vec3(run_from)
run_on   = run_near.smoothstep(0, 0.02) * (1 - abs(run_nrm.z).smoothstep(0.5, 0.85))
run_u    = run_xyz.y * run_nrm.x - run_xyz.x * run_nrm.y               # sideways along the wall
run_d    = max(run_top.z - run_xyz.z, 0)                               # how far it has come
def run_any(i, k): return fract(sin(i * 12.9898 + k * 78.233 + run_seed * 0.37) * 4375.85)
def run_one(cell, beside, wide, long, k):
    x = run_u / cell
    i = x - fract(x) + beside
    far = run_d / (long * (0.15 + 0.85 * run_any(i, k) * run_any(i, k + 1)))
    sway = (fbm3d(vec3(run_d, i * 0.37, k * 1.7), scale=7, octaves=4, gain=0.45, seed=71).levels(0.28, 0.72) - 0.5) * run_d.smoothstep(0, 0.12) * 0.7
    off = abs(x - i - 0.5 - 0.7 * (run_any(i, k + 2) - 0.5) - sway) * cell
    half = wide * (0.25 + 0.5 * run_any(i, k + 3)) * (1 - 0.5 * clamp(far, 0, 1)) * (1 + 0.9 * far.smoothstep(0.88, 0.95)) * (1 - 0.85 * far.smoothstep(0.955, 1.0)) * (1 + 0.18 * sin(sway * 31))
    rim = (off / half).smoothstep(0.35, 0.95)
    return (1 - ((off - half) / max(0.0003, thing.pixel)).smoothstep(-0.7, 0.7)) * (0.55 + 0.45 * rim) * (1 - 0.55 * clamp(far, 0, 1) + 0.25 * far.smoothstep(0.90, 0.97)) * (1 - far.smoothstep(0.97, 1.0)) * (run_much - run_any(i, k + 4)).smoothstep(0, 0.05)
def run_row(cell, wide, long, k): return max(max(run_one(cell, -1, wide, long, k), run_one(cell, 0, wide, long, k)), run_one(cell, 1, wide, long, k))
run_streams = run_on * max(max(run_row(run_wide * 3.6, run_wide, run_long, 1), 0.75 * run_row(run_wide * 1.7, run_wide * 0.45, run_long * 0.55, 11)), 0.55 * run_row(run_wide * 9, run_wide * 2.2, run_long * 0.7, 21))
run_veil    = run_on * (1 - (run_d / 0.06).smoothstep(0, 1)) * run_much
