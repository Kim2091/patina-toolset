# Dust on anything, with use("shared/dust.pat"). It falls evenly from above and lies where nothing takes it away again; clouds of it there are none. Then, in this order: more of it stays at the foot of
# walls and round bolts; hands, sleeves and a cloth take it off what sticks out and leave swipes with a clear border; drops of rain wash a round spot clean and leave what was in it as a ring.
# It needs, set before the use line:
#   dust_at     the place, metres: thing.position
#   dust_dir    thing.normal_ws
#   dust_sky    thing.sky
#   dust_foot   metres to the next inward corner: thing.edge_concave
#   dust_touch  0 nobody comes here, 1 touched all the time: edges and what sticks out
#   dust_much   0 none, 1 as much as years in a shed
#   dust_big    how large the whole thing is, metres
#   dust_seed   a number
# It gives: dust_lies, how much of the colour below it covers, 0 to 1, and dust_colour.
def dust_cloud(size, k, octaves=4, gain=0.5): return fbm3d(dust_at, scale=0.6 / size, octaves=octaves, gain=gain, seed=dust_seed + k).levels(0.28, 0.72)
dust_xyz   = split_vec3(dust_at)
dust_nrm   = split_vec3(dust_dir)
dust_grit  = fbm3d(dust_at, scale=2400, octaves=3, gain=0.9, seed=dust_seed + 300).levels(0.25, 0.75)      # single grains and lint, 0.1 to 0.4 mm
dust_up    = dust_nrm.z.smoothstep(0.15, 0.85) * dust_sky.smoothstep(0.10, 0.60)
dust_heap  = 1 - (dust_foot / (0.003 + 0.012 * dust_cloud(0.03, 301, 5, 0.6))).smoothstep(0.1, 1)          # a narrow drift where the floor meets a wall, wider here than there
# swipes: an arm turns, so they are bows, each with a clear border and fine lines along it; most of them go one way
def dust_wipe(c, d, bow, k):
    a = dust_xyz.x * c + dust_xyz.y * d
    b = dust_xyz.y * c - dust_xyz.x * d + bow * a * a + 0.05 * (dust_cloud(0.25, k + 1, 2) - 0.5)
    where = fbm3d(vec3(a * 0.30, b, k), scale=11, octaves=2, gain=0.4, seed=dust_seed + k).levels(0.28, 0.72)
    lines = fbm3d(vec3(a * 0.03, b, k), scale=420, octaves=3, gain=0.7, seed=dust_seed + k + 2).levels(0.28, 0.72)
    return (where + 0.16 * (lines - 0.5) - 0.64).smoothstep(0, 0.10) * (0.45 + 0.55 * lines)
dust_hand  = max(dust_wipe(0.91, 0.41, 1.1, 310), 0.8 * dust_wipe(0.995, -0.10, -0.8, 320)) * (1 - 0.85 * dust_heap)
# drops: a shower leaves many small spots and a few large ones, more here than there; none is quite round, and the dust that was in it dries as a thin ring
def dust_rain(size, k, share):
    w = worley3d(dust_at, scale=1 / size, seed=dust_seed + k)
    ball = 0.10 + 0.24 * fract(w.id * 7.3) * fract(w.id * 7.3)
    d = (w.f1 + 0.10 * (dust_cloud(size * 0.35, k + 1, 4, 0.6) - 0.5)) / ball
    here = (w.id - 1 + share * (0.3 + 1.4 * dust_cloud(dust_big * 0.3, 331, 3))).smoothstep(0, 0.04) * (0.35 + 0.65 * fract(w.id * 31.7))
    return vec2((1 - d.smoothstep(0.55, 0.95)) * here, d.smoothstep(0.60, 0.92) * (1 - d.smoothstep(0.98, 1.25)) * here)
dust_few   = split_vec2(dust_rain(0.020, 330, 0.45))
dust_many  = split_vec2(dust_rain(0.008, 340, 0.55))
dust_clean = max(dust_few.x, 0.8 * dust_many.x)
dust_ring  = max(dust_few.y, 0.8 * dust_many.y)
dust_deep  = dust_up * (0.80 + 0.30 * dust_cloud(dust_big * 0.5, 333, 2) + 0.9 * dust_heap) * (1 - 0.80 * dust_hand) * (1 - 0.85 * dust_touch) * (1 - 0.50 * dust_clean + 0.50 * dust_ring)
dust_thick = dust_deep * (1.25 * dust_much) * (0.72 + 0.56 * dust_grit)
dust_lies  = clamp(dust_thick / (0.45 + dust_thick), 0, 0.9) * dust_much.smoothstep(0, 0.05)                # a first breath of it shows at once, twice as much is not twice as pale
dust_colour = mix("#857c6d", "#aaa294", dust_grit)
