# Churned, dry earth: crumbs and clods of all sizes in fine soil, a few real stones. 2.4 m across
r     = rocks(size=0.026, smallest=0.0016, large=0.16, amount=0.72, patchy=0.9, chunky=0.6, rough=0.75, rounding=0.3, seed=14)
d     = fine_detail(size=0.05, specks=0.35, pits=0.4, cracks=0.1, bumps=0.6, patchy=0.6, seed=5)
own   = tile_random(r.id, seed=3).value
soil  = palette(colors=["#7d6c5a", "#8b7b68", "#6b5c4d", "#978977"], size=0.12, speckle=0.6, seed=8)
lump  = mix(mix("#776654", "#948573", own), "#8a857c", (own - 0.95).smoothstep(0, 0.02))                     # one in twenty is stone
damp  = fbm(freq=3, octaves=7, gain=0.6, seed=9).smoothstep(0.40, 0.68)
low   = 1 - cavity(r.height, radius=0.004, strength=10)
all_  = mix(lump, soil, r.ground) * (0.5 + d.tone) * (1 - 0.25 * damp) * (1 - 0.08 * low.smoothstep(0.3, 0.95))
material(relief=0.042, tile_size=2.4, layers=[], base=surface(albedo=all_, roughness=0.95, height=r.height + 0.14 * d.height + 0.40 * fbm(freq=9, octaves=7, gain=0.6, seed=11)))
