# Raw meat, 25 cm across: long flat muscles that lie along each other, each of bundles of fine straight strands, pale tissue and seams of fat between them, wet
webs   = 0.50    # how much of the skin is left between the muscles
fat    = 0.40    # how much fat has grown along the bundles
rows   = 5       # muscles on each side of the picture
# Every place belongs to the muscle whose long shape reaches it first, so two muscles share one border and none looks cut out.
@pixel(units=250, out="id run side border far lean")                             # millimetres
def muscles(x, y):
    u, v = x + 7 * noise(x, y, 125, 125, 1), y + 7 * noise(x, y, 125, 125, 2)     # a broad bend that all strands follow together
    torn = 0.8 * fbm(x, y, 4, 4, 30, 4, 0.6)                                      # only the borders are ragged
    cell = 250 / rows
    near, all, me, run, side, lean = 99, 0, 0, 0, 0, 0
    for k in range(49):
        i, j   = floor(u / cell) + (k % 7) - 3, floor(v / cell) + floor(k / 7) - 3
        a, b   = i - rows * floor(i / rows), j - rows * floor(j / rows)
        px, py = u - (i + 0.5 + 0.8 * (rnd(a, b, 3) - 0.5)) * cell, v - (j + 0.5 + 0.8 * (rnd(a, b, 4) - 0.5)) * cell
        way    = -0.42 + 0.34 * (rnd(a, b, 5) - 0.5)                                # neighbours run nearly the same way
        l, q   = px * cos(way) + py * sin(way), py * cos(way) - px * sin(way)
        q      = q + 0.10 * (rnd(a, b, 11) - 0.5) * l * l / cell                                            # and a whole muscle is bent a little
        e      = pow(pow(abs(l) / (cell * (1.5 + 0.5 * rnd(a, b, 6))), 1.3) + pow(abs(q + torn) / (cell * (0.28 + 0.16 * rnd(a, b, 7))), 1.6), 0.7)      # thin out to both ends
        all    = all + exp(-9 * e)
        if e < near:
            near, me = e, 1 + a + rows * b
            run, side, lean = l + 250 * rnd(a, b, 9), q + 250 * rnd(a, b, 10), q / cell * (1 if rnd(a, b, 12) < 0.75 else -1)
    others = -log(max(all - exp(-9 * near), 0.0000001)) / 9                       # how near the neighbours are, all together, so the tops have no creases
    return me, run, side, others - near, near, lean
m = muscles()
# Inside a muscle: bundles a few millimetres thick that begin, end and push in between each other, and in them the strands, straight and side by side.
@pixel(units=250, out="bundle strand seam tissue loose veil rich")
def strands(x, y):
    me, s, r = m.id, m.side, m.run
    wide, long = 2.6 + 1.8 * rnd(me, 1, 12), 60 + 40 * rnd(me, 2, 12)
    ci, cj = floor(s / wide), floor(r / long)
    d1, ba, bb, ox, oy = 99, 0, 0, 0, 0
    for k in range(25):
        i, j = ci + (k % 5) - 2, cj + floor(k / 5) - 2
        px, py = s / wide - i - 0.5 - 0.95 * (rnd(i + 900, j + 900, 16) - 0.5), r / long - j - 0.5 - 0.95 * (rnd(i + 900, j + 900, 17) - 0.5)
        if px * px + py * py < d1:
            d1, ba, bb, ox, oy = px * px + py * py, i, j, px, py
    seam = 99
    for k in range(25):
        i, j = ci + (k % 5) - 2, cj + floor(k / 5) - 2
        if abs(i - ba) + abs(j - bb) > 0:
            px, py = s / wide - i - 0.5 - 0.95 * (rnd(i + 900, j + 900, 16) - 0.5), r / long - j - 0.5 - 0.95 * (rnd(i + 900, j + 900, 17) - 0.5)
            far = (px * px + py * py - d1) / (2 * hypot((px - ox) / wide, (py - oy) / long))
            seam = min(seam, far)
    tissue = 0.5 + 0.75 * noise(s, r, 6, 75, 18)                                  # some seams carry tissue, others hardly any, and it thins out along them
    # Strands of every thickness under a millimetre, dead straight; each ends somewhere, and the next one begins.
    n      = floor(s / 0.42)
    f      = 2 * (s / 0.42 - n) - 1
    thread = mix((0.3 + 0.7 * rnd(n + 3000, floor(r / 40 + 7 * rnd(n + 3000, 1, 21)) + 500, 22)) * (1 - 0.7 * f * f), 0.5, smoothstep(texel, 0.1, 0.35))
    strand = 0.62 * (0.5 + 0.9 * fbm(s, r, 2.2, 85, 23, 5, 0.75)) + 0.38 * thread
    # A few strands have split off and lie loose over the others, at a small angle.
    loose = 0
    for k in range(3):
        g    = s + (0.05 + 0.05 * k) * (1 if k != 1 else -1) * r
        n, c = floor(g / 5), floor(r / 40)
        at, mid, half = (n + 0.2 + 0.6 * rnd(n + 700, c + 700, 31 + k)) * 5, (c + 0.35 + 0.3 * rnd(n + 700, c + 700, 41 + k)) * 40, 5 + 8 * rnd(n + 700, c + 700, 51 + k)
        if rnd(n + 700, c + 700, 61 + k) < 0.07:
            w = 0.34 * sqrt(max(0, 1 - ((r - mid) / half) ** 2))
            loose = max(loose, 1 - smoothstep(abs(g - at), 0.3 * w, w + 0.02))
    veil = 0.5 + 0.5 * fbm(s, r, 8, 36, 24, 6, 0.62)
    rich = 0.5 + 0.5 * fbm(s, r, 11, 60, 25, 3)
    return (ba + 900 + 1801 * (bb + 900)) % 65521 + 1, strand, seam, tissue, loose, veil, rich
f      = strands()
own    = tile_random(m.id, seed=5).value
one    = tile_random(f.bundle, seed=6).value
swell  = m.border.smoothstep(-0.15, 0.70).blur(0.003)                                # flat on top, a soft fall where two meet
valley = 1 - m.border.smoothstep(-0.05, 0.22)
rough_ = fbm(freq=70, octaves=4, gain=0.6, seed=7)
# Fat grows along the seams that carry tissue, here and there.
grows  = (f.rich + 0.6 * (fat - 0.5)).smoothstep(0.44, 0.70) * f.tissue.smoothstep(0.75 - 0.4 * fat, 1.0 - 0.4 * fat)
fleck  = (1.25 * grows - f.seam + 1.5 * (rough_ - 0.5)).smoothstep(-0.15, 0.35) * grows.smoothstep(0.02, 0.25)
# A little fat lies down in the grooves between the muscles too: thin broken threads and small deposits, long stretches bare.
@pixel(units=250)
def groove(x, y):                                                                # how far the border is, in millimetres
    b = m.border
    rise = max(abs(m.border(x + 0.5, y) - b), abs(m.border(x - 0.5, y) - b), abs(m.border(x, y + 0.5) - b), abs(m.border(x, y - 0.5) - b)) / 0.5
    return b / max(rise, 0.01)
some   = fbm(freq=13, octaves=4, gain=0.55, seed=21).smoothstep(0.48, 0.68)
width  = some * (0.25 + 1.1 * fbm(freq=20, octaves=3, gain=0.5, seed=22).smoothstep(0.45, 0.75))
thread = (1 - ((groove() + 0.35 * (rough_ - 0.5)) / (width + 0.02)).smoothstep(0.35, 1.25)) * some.smoothstep(0.05, 0.3)
fleck  = max(fleck, thread)
sheath = (1 - (f.seam + 0.3 * (rough_ - 0.5)).smoothstep(0.0, 0.30)) * f.tissue.smoothstep(0.2, 0.9) * fbm(freq=12, octaves=3, seed=9).smoothstep(0.35, 0.6)
ripple = fbm(freq=150, octaves=4, gain=0.6, seed=19)
veil   = (f.veil + 0.25 * (rough_ - 0.5)).smoothstep(0.47, 0.76) * (0.35 + 0.9 * f.veil * rough_ + 0.25 * ripple).clamp(0, 1)                         # thin tissue that still lies on top, milky
# The skin: a film in the gaps between the muscles, torn into strands.
node   = (m.far.smoothstep(0.80, 1.25) * (1 - m.border.smoothstep(0.0, 0.30))).blur(0.004)
def torn(freq, at):
    return warp(fbm(freq=freq, octaves=4, gain=0.55, mode="ridged", seed=at), amount=0.025, freq=6, octaves=3, seed=at + 1)
web    = max(torn(6, 40), 0.9 * torn(14, 50))
film   = (node + 0.35 * valley * fbm(freq=9, octaves=3, seed=10) + 0.55 * (web - 0.60) - 0.70 + 0.6 * webs).smoothstep(0.0, 0.60)
d      = fine_detail(size=0.012, specks=0.15, pits=0.15, cracks=0.0, bumps=0.25, seed=11)
# Height in millimetres; juice stands in the hollows and levels the strands out.
body   = 2.0 * swell + 1.7 * m.lean * m.border.smoothstep(0.0, 0.40) + 0.8 * fbm(freq=12, octaves=2, seed=12) + film * (0.5 + 0.4 * web) * (1 - 0.6 * swell)
juice  = (fbm(freq=11, octaves=4, gain=0.55, seed=13) + 0.30 * (1 - swell) + 0.15 * (veil - 0.5)).smoothstep(0.40, 0.66)
round_ = f.seam.smoothstep(0.0, 1.3) * (0.10 + 0.34 * one)
fine   = round_ + 0.17 * (f.strand - 0.5) * (1 - 0.7 * max(fleck, 0.8 * veil)) + 0.14 * fleck + 0.16 * f.loose + 0.10 * d.height + 0.22 * (ripple - 0.5) * (0.35 + 0.65 * max(veil, fleck))
h      = body + fine * (1 - 0.4 * juice) + 0.08 * juice
air    = fbm(freq=3, octaves=4, gain=0.55, seed=14)                                 # where air reached it the red is bright
red    = ramp((0.55 + 1.3 * (air - 0.5) + 0.35 * (own - 0.5) + 0.25 * (one - 0.5)).clamp(0, 1), [(0, "#7c1519"), (0.35, "#9c1d1e"), (0.7, "#b32a26"), (1, "#c03c33")])
meat   = red * (0.68 + 0.20 * one + 0.46 * f.strand) * (0.60 + 0.8 * d.tone) * (1 - 0.80 * valley * fbm(freq=8, octaves=4, seed=20).smoothstep(0.35, 0.62))
meat   = mix(meat, "#c4705f", 0.48 * veil)
meat   = mix(meat, "#cc8a7c", max(0.60 * sheath, 0.32 * f.loose))
lard   = palette(colors=["#e2c0ae", "#ead3c4", "#d6a797"], size=0.02, seed=15) * (0.75 + 0.5 * d.tone)
skin   = ramp((0.10 + 0.56 * web + 0.26 * film + 0.30 * (d.tone - 0.5)).clamp(0, 1), [(0, "#9c453c"), (0.45, "#bf7d6e"), (0.75, "#d6a698"), (1, "#e6c8b8")])
gloss  = mix(0.40 - 0.10 * veil + 0.12 * d.tint, 0.16 + 0.06 * d.tint, juice)
material(relief=1 / 250, tile_size=0.25, base=surface(albedo=mix(mix(meat, lard, 0.85 * fleck), skin, 0.80 * film), metallic=0, roughness=mix(gloss, 0.26, 0.6 * film), height=h))
