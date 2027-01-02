# Broken concrete: grey sand and gravel in lime, dust of the fall on all of it. 1.2 m across
r    = rocks(size=0.016, smallest=0.002, large=0.15, amount=0.8, patchy=0.4, chunky=0.3, rough=0.4, rounding=0.5, seed=2)
d    = fine_detail(size=0.10, specks=0.6, pits=0.5, cracks=0.3, bumps=0.3, seed=4)
own  = tile_random(r.id, seed=3).value
face = fbm(freq=3, octaves=6, gain=0.6, seed=6).smoothstep(0.38, 0.52)                                    # here the smooth skin is still on, there the gravel shows
grav = mix(mix("#6f6860", "#a39888", own), "#8d8274", r.ground)
skin = mix("#9a9284", "#857c6f", fbm(freq=5, octaves=6, gain=0.6, seed=8).smoothstep(0.3, 0.7))
dust = fbm(freq=4, octaves=7, gain=0.62, seed=12).smoothstep(0.45, 0.7)
all_ = mix(mix(grav, skin, face), "#9b8a72", 0.5 * dust) * (0.5 + d.tone)
material(relief=0.020, tile_size=1.2, layers=[], base=surface(albedo=all_, roughness=0.93, height=mix(r.height, 0.75, 0.85 * face) + 0.06 * d.height))
