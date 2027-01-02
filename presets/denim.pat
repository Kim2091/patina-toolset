# Washed denim, 15 cm across: 28 blue threads per cm crammed over 16.5 pale ones, 3/1 twill. Dyed yarn is white inside: where it stands highest it is rubbed pale
w     = weave(count=420, rows=248, pattern="twill", over=3, width=1.55, across_width=0.72, rough=0.55, fibres=18, twist=0.45, hairs=0.3, shrunk=0.9, seed=1)
slow  = fbm(freq=4, octaves=5, gain=0.6, seed=5)
yarn  = tile_random(w.id).value
worn  = (1.9 * w.height - 1.35 + 0.4 * yarn + 0.6 * (slow - 0.5) + 0.5 * (w.tone - 0.4)).smoothstep(0, 1)
blue  = mix(mix("#0a1224", "#2a4f82", w.tone), "#c3d0d8", worn)
white = mix("#5f5a50", "#ddd6c6", w.tone)
cloth = mix(blue, white, w.across) * (0.25 + 0.85 * w.height)
material(relief=0.0017, ao_radius=0.005, tile_size=0.15, base=surface(albedo=cloth, roughness=0.7 + 0.2 * w.fray, height=w.height))
