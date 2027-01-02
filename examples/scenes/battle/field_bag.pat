# Sacking that has lain in the field: coarse threads, faded grey brown, dust and stains. 50 cm across
w    = weave(count=170, rough=0.7, width=0.95, hairs=0.5, fibres=8, seed=3)
d    = fine_detail(size=0.20, specks=0.4, pits=0.15, bumps=0.3, seed=5)
mud  = fbm(freq=3, octaves=7, gain=0.64, seed=7).smoothstep(0.44, 0.66)
pale = fbm(freq=4, octaves=6, gain=0.6, seed=8).smoothstep(0.45, 0.7)
jute = mix("#665d4f", "#857a68", pale) * (0.6 + 0.8 * w.tone) * (0.6 + 0.8 * d.tone)
fold = fbm(freq=6, octaves=5, gain=0.55, seed=9)
material(relief=0.012, tile_size=0.5, layers=[], base=surface(albedo=mix(jute, "#5a4d3f" * (0.5 + d.tone), 0.7 * mud), roughness=0.97, height=0.10 * w.height + 0.1 * mud + 0.6 * fold))
