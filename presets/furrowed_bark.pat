# Old furrowed bark, 2 m round the trunk and 2 m up it: long ridges split into plates, torn furrows, grey lichen
furrows = 0.30   # how wide the furrows are
splits  = 0.75   # how clearly short cracks cut the ridges into plates
lichen  = 0.22   # how much grey lichen sits on the ridges
r     = worley(scale=24, stretch=6, along="y", bend=0.7, seed=2)                         # one cell is one ridge
frayed = aniso_noise(scale=(150, 14), octaves=4, gain=0.6, seed=3)                        # furrows fray along the grain
rim   = r.border + 0.30 * (frayed - 0.5) + 0.22 * (fbm(freq=40, octaves=4, gain=0.6, seed=4) - 0.5)
face  = rim.smoothstep(0.02, 0.02 + furrows)
deep  = 1 - rim.smoothstep(-0.02, 0.17)
own   = tile_random(r.id, seed=5).value
# Short cracks across the ridges, at another height on every ridge.
c     = worley(scale=36, stretch=2, along="y", bend=0.8, seed=6)
cut   = (1 - (c.border + 0.18 * (fbm(freq=60, octaves=3, seed=7) - 0.5)).smoothstep(0.015, 0.085)) * face * fbm(freq=9, octaves=3, seed=8).smoothstep(0.40, 0.56)
f     = broken_plates(size=0.055, smallest=0.006, stretch=3.5, angle=270, stray=0.25, amount=0.6, small=0.6, ragged=0.8, seed=9)
fibre = aniso_noise(scale=(330, 18), octaves=4, gain=0.65, seed=10)
d     = fine_detail(size=0.02, specks=0.35, pits=0.3, cracks=0.25, seed=11)
h     = 0.62 * face + 0.16 * (own - 0.5) * face + 0.13 * f.height * face + 0.10 * fibre + 0.07 * d.height - 0.24 * splits * cut
tones = palette(colors=[(0, "#6f635b"), (0.35, "#5c504a"), (0.6, "#7d736b"), (0.85, "#54453d")], size=0.12, seed=12)
wood  = tones * (0.42 + 1.15 * d.tone) * (0.70 + 0.60 * fibre) * (0.72 + 0.56 * own)
wood  = mix(wood, "#1c1412", 0.86 * deep)
wood  = mix(wood, "#2a1f1b", 0.62 * splits * cut)
grey  = colonies(density=fbm(freq=5, octaves=4, seed=13).smoothstep(0.42, 0.62) * face, cover=lichen, form="rosette", size=0.02, porosity=0.35, seed=14)
base  = surface(albedo=wood, metallic=0, roughness=0.86 + 0.08 * d.tint, height=h)
material(relief=0.012, tile_size=2.0, base=base, layers=[
    layer("lichen", surface(albedo=palette(colors=["#8b8d80", "#777a6d", "#9a9a8c"], size=0.03, seed=15) * (0.6 + 0.8 * d.tone), roughness=0.95), mask=0.75 * grey.mask),
])
