# Raw meat, 25 cm across: round muscle bundles in all directions pressed against each other, wet fibres, a thin skin torn into strands where they part
webs   = 0.50    # how much of the skin is left between the bundles
rows   = 5       # bundles on each side of the picture
fibre  = warp(aniso_noise(scale=(6, 190), octaves=4, gain=0.64, seed=6), amount=0.012, freq=6, octaves=2, seed=16)
lock   = warp(aniso_noise(scale=(3, 40), octaves=3, gain=0.55, seed=7), amount=0.02, freq=4, octaves=2, seed=17)
# Every place belongs to the bundle whose long round shape reaches it first, so two bundles share one border and none looks cut out.
@pixel(units=250, out="id fibre lock border far")                                 # millimetres
def bundles(x, y):
    u, v = x + 9 * fbm(x, y, 70, 70, 1, 4, 0.45), y + 9 * fbm(x, y, 70, 70, 2, 4, 0.45)
    cell = 250 / rows
    near, all, me, run, side = 99, 0, 0, 0, 0
    for k in range(49):
        i, j   = floor(u / cell) + (k % 7) - 3, floor(v / cell) + floor(k / 7) - 3
        a, b   = i - rows * floor(i / rows), j - rows * floor(j / rows)
        px, py = u - (i + 0.5 + 0.8 * (rnd(a, b, 3) - 0.5)) * cell, v - (j + 0.5 + 0.8 * (rnd(a, b, 4) - 0.5)) * cell
        way    = 3.1416 * (0.25 + 0.5 * ((a + b) % 2)) + 1.5 * (rnd(a, b, 5) - 0.5)       # neighbours run across each other
        l, q   = px * cos(way) + py * sin(way), py * cos(way) - px * sin(way)
        q      = q + 0.1 * cell * sin(1.9 * l / cell + 6.28 * rnd(a, b, 11))                                # no bundle is straight
        e      = hypot(l / (cell * (0.88 + 0.28 * rnd(a, b, 6))), q / (cell * (0.38 + 0.14 * rnd(a, b, 7))))
        all    = all + exp(-9 * e)
        if e < near:
            near, me = e, 1 + a + rows * b
            run, side = l + 250 * rnd(a, b, 9), q * (1 + 0.5 * (l / cell) ** 2) + 250 * rnd(a, b, 10)
    others = -log(max(all - exp(-9 * near), 0.0000001)) / 9                       # how near the neighbours are, all together, so the round tops have no creases
    return me, fibre(run, side), lock(run, side), others - near, near
m      = bundles()
swell  = m.border.smoothstep(-0.25, 0.85).blur(0.003)                                # round on top, a soft valley where two meet
valley = 1 - m.border.smoothstep(-0.08, 0.14)
own    = tile_random(m.id, seed=5).value
node   = (m.far.smoothstep(0.86, 1.30) * (1 - m.border.smoothstep(0.0, 0.36))).blur(0.004)   # the corners between three bundles, running out along the borders
# The skin: a film over those corners, torn into strands.
def torn(freq, at):
    return warp(fbm(freq=freq, octaves=4, gain=0.55, mode="ridged", seed=at), amount=0.025, freq=6, octaves=3, seed=at + 1)
strand = max(torn(6, 40), 0.9 * torn(14, 50))
film   = (node + 0.55 * (strand - 0.60) + 0.22 * (m.fibre - 0.5) - 0.64 + 0.6 * webs).smoothstep(0.0, 0.60)
blood  = fbm(freq=4, octaves=5, gain=0.55, seed=8)
d      = fine_detail(size=0.012, specks=0.15, pits=0.15, cracks=0.0, bumps=0.15, seed=10)
h      = 0.80 * swell + 0.10 * m.lock * swell + 0.055 * m.fibre + 0.02 * d.height - 0.10 * valley
h      = h + film * (0.16 + 0.14 * strand) * (1 - 0.6 * swell)                        # the skin hangs in the corners and lies thin on the flanks
meat   = ramp((0.12 + 0.30 * swell + 0.44 * (blood - 0.5) + 0.24 * (own - 0.5) + 0.56 * (m.fibre - 0.5) + 0.36 * (m.lock - 0.5)).clamp(0, 1),
              [(0, "#3f1210"), (0.3, "#6d211d"), (0.6, "#96352d"), (0.85, "#b25043"), (1, "#c76f5e")])
meat   = meat * (0.72 + 0.56 * d.tone) * (1 - 0.42 * valley)
pale   = ramp((0.02 + 0.56 * strand + 0.26 * film + 0.30 * (m.fibre - 0.5) + 0.30 * (d.tone - 0.5)).clamp(0, 1), [(0, "#7a2f27"), (0.45, "#ab6051"), (0.75, "#cf9583"), (1, "#e6c0ae")])
wet    = 0.40 - 0.06 * swell + 0.16 * (m.fibre - 0.5) + 0.08 * d.tint
material(relief=0.016, tile_size=0.25, base=surface(albedo=mix(meat, pale, 0.86 * film), metallic=0, roughness=mix(wet, 0.28, film), height=h))
