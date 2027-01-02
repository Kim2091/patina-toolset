# The clay of broken bricks: fired grain, smeared mortar, dust. 50 cm across
d    = fine_detail(size=0.10, specks=0.5, pits=0.4, cracks=0.2, bumps=0.4, seed=4)
tone = fbm(freq=4, octaves=6, gain=0.6, seed=2)
lime = fbm(freq=5, octaves=7, gain=0.64, seed=6).smoothstep(0.54, 0.62)
dust = fbm(freq=3, octaves=7, gain=0.62, seed=9).smoothstep(0.38, 0.7)
clay = mix(mix(mix("#6f4335", "#92604c", tone), "#a09383", 0.8 * lime), "#8d7a66", 0.55 * dust) * (0.5 + d.tone)
material(relief=0.006, tile_size=0.5, layers=[], base=surface(albedo=clay, roughness=0.94, height=0.5 * d.height + 0.4 * lime))
