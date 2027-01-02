# Old furrowed bark, 2 m round the trunk and 2 m up it: long ridges that fork and join, older red-brown layers open on the sides of the furrows, grey lichen
furrows = 0.30   # how wide the furrows are
splits  = 0.75   # how many cracks cut the ridges into plates, and how far they open
lichen  = 0.22   # how much grey lichen sits on the ridges
across, along = 24, 5                                                             # ridges round the trunk, and lengths of ridge up it
# The trunk grows and its bark splits lengthwise; the layers of bark under the oldest one stay as ledges on the sides; the ridges crack across.
@pixel(units=2000, out="height id plate layer crack grain")                  # millimetres
def bark(x, y):
    w, t = 2000 / across, 2000 / along
    u = x + 46 * noise(x, y, 400, 660, 1) + 24 * noise(x, y, 110, 220, 2) + 9 * fbm(x, y, 45, 80, 3, 4, 0.6)      # broad ridges here, narrow ones there, none straight
    v = y + 60 * noise(x, y, 250, 400, 4)
    ci, cj = floor(u / w), floor(v / t)
    near, me, mx, my, px, py = 99, 0, 0, 0, 0, 0
    for k in range(25):                                                           # the ridge this place belongs to
        i, j = ci + (k % 5) - 2, cj + floor(k / 5) - 2
        a, b = i - across * floor(i / across), j - along * floor(j / along)
        qx, qy = (i + 0.5 + 0.9 * (rnd(a, b, 5) - 0.5)) * w, (j + 0.5 + 0.9 * (rnd(a, b, 6) - 0.5)) * t
        d = ((u - qx) / w) ** 2 + ((v - qy) / t) ** 2
        if d < near:
            near, me, mx, my, px, py = d, 1 + a + across * b, qx, qy, u - qx, v - qy
    edge, side = 99, 999                                                          # how far the nearest furrow is, in units of its own half width and in mm
    tear = fbm(x, y, 16, 46, 8, 4, 0.5) + 0.7 * (scoop(x, y, 26, 60, 25) - 0.5)             # the sides of a furrow break out in lumps
    close = 0.45 * fbm(x, y, 130, 210, 24, 3)                                     # a furrow closes here and there, and the ridges beside it hold together
    for k in range(25):
        i, j = ci + (k % 5) - 2, cj + floor(k / 5) - 2
        a, b = i - across * floor(i / across), j - along * floor(j / along)
        you = 1 + a + across * b
        if you != me:
            qx, qy = (i + 0.5 + 0.9 * (rnd(a, b, 5) - 0.5)) * w, (j + 0.5 + 0.9 * (rnd(a, b, 6) - 0.5)) * t
            far = (((u - qx) / w) ** 2 + ((v - qy) / t) ** 2 - near) / (2 * hypot((qx - mx) / w / w, (qy - my) / t / t)) + 8 * tear
            pair = clamp(rnd(min(me, you), max(me, you), 7) + close, 0, 1.1)                           # some furrows are wide, some are only begun: there two ridges are one
            wide = (4 + 54 * furrows) * (0.35 + 1.1 * pair) * (0.45 + 0.65 * smoothstep(abs(qx - mx) / (abs(qy - my) + 1), 0.05, 0.5))      # bark splits lengthwise, seldom across
            shut = 1 - smoothstep(pair, 0.06, 0.34)
            edge, side = min(edge, far / wide + 0.9 * shut), min(side, far + 14 * shut)
    layer = 0
    for k in range(4):                                                            # four layers of bark, each torn off along a line of its own
        layer += smoothstep(edge + 0.15 * tear + 0.40 * fbm(x, y, 22, 80, 20 + k, 4, 0.5) - 0.05 - 0.30 * k, 0, 0.22)
    # Cracks across, at other heights on every ridge; a crack begins at a furrow and not every one gets to the other side.
    size  = 70 + 110 * rnd(me, 1, 9)
    lean  = 0.9 * (rnd(me, 2, 9) - 0.5)
    run   = py + lean * px + 26 * noise(x, y, 60, 60, 10) + 9 * fbm(x, y, 18, 18, 11, 4, 0.6)
    gap, plate, strong = 999, 0, 0
    for k in range(4):
        n = floor(run / size) + k - 1
        at = (n + 0.7 * (rnd(me, n + 50, 12) - 0.5)) * size
        if run > at:
            plate = n + 50
        if abs(run - at) < gap:
            gap, strong = abs(run - at), rnd(me, n + 50, 13)
    strong = smoothstep(strong, 1 - splits, 1.15 - 0.5 * splits) * smoothstep(1.5 - edge + 1.6 * strong + 0.8 * noise(x, y, 40, 40, 14), 0, 0.5)
    crack = strong * (1 - smoothstep(gap, 0.6 + 2.6 * strong, 2.2 + 5 * strong)) * smoothstep(layer, 1, 3)
    # The corky grain runs with its ridge and starts anew on every plate.
    g, s  = px + 0.10 * lean * py + 7 * noise(x, y, 50, 130, 15) + 311 * rnd(me, plate, 16), py + 733 * rnd(me, plate, 17)
    grain = 0.5 + 0.5 * fbm(g, s, 7, 44, 18, 5, 0.65)
    cork  = scoop(g, s, 17, 30, 19) + 0.7 * scoop(g, s, 6.5, 10, 30) + 0.45 * scoop(g, s, 2.6, 4, 31)
    top   = smoothstep(layer, 2.5, 4) * smoothstep(side, 0, 9)
    young = abs(px + 14 * noise(x, y, 60, 110, 26) + 5 * fbm(x, y, 14, 30, 27, 4, 0.6) + 50 * (rnd(me, 3, 9) - 0.5))      # a broad ridge has begun to split again
    young = (1 - smoothstep(young, 1, 9)) * smoothstep(side, 12, 26) * smoothstep(noise(x, y, 70, 170, 28), 0.05, 0.35)
    crown = 1 - exp(-side / 20)
    lie   = 5 * (rnd(me, plate, 21) - 0.5) + 0.05 * (rnd(me, plate, 22) - 0.5) * px * 2
    h     = 3.6 * layer + 13 * crown + top * lie + (1.5 + 2.6 * top) * cork + 2.2 * grain - 7 * crack - 9 * young + 5 * fbm(x, y, 60, 90, 23, 3)
    return h, me, me * 128 + plate, layer / 4 - 0.45 * young, crack, grain

b     = bark()
d     = fine_detail(size=0.015, specks=0.35, pits=0.35, cracks=0.3, seed=11)
f     = broken_plates(size=0.03, smallest=0.003, stretch=2.5, angle=270, stray=0.5, amount=0.5, small=0.8, ragged=0.8, seed=9)
outer = (b.layer + 0.5 * (fbm(freq=14, octaves=5, gain=0.6, seed=17) - 0.35)).smoothstep(0.35, 0.95)                                             # the oldest bark, out in the weather
h     = b.height + 2.5 * f.height * outer + 2.4 * d.height
own   = tile_random(b.id, seed=5).value
plate = tile_random(b.plate, seed=6).value
open_ = cavity(h / 40, radius=0.006, strength=8)
grey  = palette(colors=[(0, "#7c7267"), (0.35, "#685e55"), (0.6, "#8c8174"), (0.85, "#736355")], size=0.08, seed=12)
red   = palette(colors=[(0, "#644a3b"), (0.4, "#544135"), (0.75, "#725745")], size=0.03, seed=13)
wood  = mix(red, grey, outer) * (0.45 + 1.1 * d.tone) * (0.74 + 0.52 * b.grain) * (0.80 + 0.22 * own + 0.18 * plate)
wood  = mix(wood, "#33241c", max(0.75 * (1 - b.layer.smoothstep(0.0, 0.3)), 0.6 * b.crack))      # crumbs and dust at the bottom
light = fbm(freq=4, octaves=4, seed=14).smoothstep(0.42, 0.58) * outer * (0.3 + 0.7 * open_)
crust = colonies(density=light, cover=min(1, 1.5 * lichen), form="rosette", size=0.014, porosity=0.55, grain=0.002, seed=15)
base  = surface(albedo=wood, metallic=0, roughness=0.86 + 0.08 * d.tint, height=h)
material(relief=1 / 3000, tile_size=2.0, base=base, layers=[
    layer("lichen", surface(albedo=palette(colors=["#979c8a", "#7f8573", "#a6a897"], size=0.03, seed=16) * (0.55 + 0.9 * d.tone), roughness=0.95), mask=0.8 * crust.mask),
])
