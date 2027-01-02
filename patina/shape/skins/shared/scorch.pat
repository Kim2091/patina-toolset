# What a blast or a fire leaves on paint, with use("shared/scorch.pat"). Seen from its middle outwards: the coats are blown off down to the steel, which the heat has coloured; the paint beside it
# has charred and come up in blisters; over all of it lies soot, a film that the hot gas carried along: in rays away from the middle, further up than down, without a border. At the middle itself the blast has scoured the steel nearly clean again.
# It needs, set before the use line:
#   scorch_at     the place, metres: thing.position
#   scorch_from   where the middle of it was, metres
#   scorch_size   how far the paint is gone, metres; 0: nothing has burnt
#   scorch_edge   0 to 1: edges and what sticks out, where soot is wiped off first
#   scorch_seed   a number
# It gives: scorch_gone, above 0 where the paint is off, rising by 1 in a tenth of scorch_size; scorch_char, 0 to 1: how far the paint has charred; scorch_rise, its blisters in metres;
# scorch_soot, how much of the colour below the soot covers; scorch_tint, what the heat does to the colour of bare steel (times it).
def scorch_cloud(size, k, octaves=5, gain=0.55): return fbm3d(scorch_at, scale=0.6 / size, octaves=octaves, gain=gain, seed=scorch_seed + k).levels(0.28, 0.72)
scorch_on    = scorch_size.smoothstep(0, 0.005)
scorch_unit  = max(scorch_size, 0.005)
scorch_way   = scorch_at - scorch_from
scorch_xyz   = split_vec3(scorch_way)
scorch_far   = pow(max(scorch_xyz.x * scorch_xyz.x + scorch_xyz.y * scorch_xyz.y + scorch_xyz.z * scorch_xyz.z, 0.00000001), 0.5)
scorch_r     = scorch_far / scorch_unit
scorch_twist = 1 / scorch_far + 0.04 / scorch_unit                   # almost the way out alone: a ray changes only slowly along its length
def scorch_rays(many, k, octaves=4): return fbm3d(vec3(scorch_xyz.x * scorch_twist, scorch_xyz.y * scorch_twist, scorch_xyz.z * scorch_twist), scale=many, octaves=octaves, gain=0.55, seed=scorch_seed + k).levels(0.28, 0.72)
scorch_lobes = scorch_rays(1.5, 400, 3)
scorch_fine  = scorch_rays(11, 401, 5)
scorch_grain = scorch_cloud(0.004, 402, 4, 0.7)
scorch_flake = worley3d(scorch_at + vec3(scorch_grain - 0.5, scorch_cloud(0.01, 403, 3) - 0.5, scorch_grain - 0.5) * 0.006, scale=70, seed=scorch_seed + 404)
# the coats break off in flakes, along a crooked line
scorch_gone  = mix(-9.0, 10 * (1.0 + 0.45 * (scorch_lobes - 0.5) + 0.30 * (scorch_fine - 0.5) + 0.35 * (scorch_cloud(0.30 * scorch_unit, 405, 5, 0.6) - 0.5) + 0.06 * (scorch_flake.id - 0.5) - scorch_r), scorch_on)
# charred paint: brown first, then black; it boiled, so it stands in blisters, many of them open
scorch_char  = scorch_on * (1 - ((scorch_r - 0.55 * (scorch_lobes - 0.5) - 0.35 * (scorch_cloud(0.25 * scorch_unit, 406, 6, 0.62) - 0.5)) / 1.0 - 1.0).smoothstep(0.05, 0.85))
scorch_bub   = worley3d(scorch_at, scale=150, seed=scorch_seed + 407)
scorch_open  = (scorch_bub.id - 0.55).smoothstep(0, 0.05)
scorch_rise  = scorch_char * (0.00035 * (1 - (scorch_bub.f1 / 0.55).smoothstep(0.1, 1)) * (1 - 1.5 * scorch_open * (1 - (scorch_bub.f1 / 0.25).smoothstep(0.5, 1))) + 0.00012 * (scorch_grain - 0.5))
# soot
scorch_up    = scorch_r / (1 + 0.35 * (scorch_xyz.z / scorch_far) * (scorch_r - 0.8).smoothstep(0, 1.2))
scorch_reach = 2.1 + 1.9 * scorch_lobes + 1.1 * (scorch_fine - 0.5)
scorch_thin  = clamp(1 - (scorch_up - 0.9) / scorch_reach, 0, 1)
scorch_blown = (scorch_r + 0.5 * (scorch_fine - 0.5) + 0.3 * (scorch_grain - 0.5)).smoothstep(0.65, 1.35)       # scoured in rays too
scorch_soot  = scorch_on * clamp(1.05 * pow(max(scorch_thin, 0.0001), 1.9) * mix(0.30, 1.0, scorch_blown) * (0.66 + 0.35 * scorch_cloud(0.35 * scorch_unit, 408, 6, 0.6) + 0.16 * (scorch_grain - 0.5)) * (1 - 0.35 * scorch_edge), 0, 0.94)
scorch_tint  = mix(color(1, 1, 1), mix(color(0.92, 0.77, 0.62), color(0.78, 0.82, 0.92), (scorch_cloud(0.2 * scorch_unit, 409, 4) + 0.5 * (1 - scorch_r)).smoothstep(0.3, 0.9)), scorch_char)
