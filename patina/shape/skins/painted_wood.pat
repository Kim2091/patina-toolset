
# ------------------------------------------------------------ the paint on it
# Wood swells and shrinks across its grain, old paint cannot: it tears along the fibres, short cracks across join these in steps, water gets in at edges, joints and ends, and strips come off.
# What happens to the film is worked out on the shape itself (patina/mesh/pieces.py). Above this line is the wood, which has greyed only where the paint has gone.
paint  = surface(albedo="#2f6b8a", roughness=0.45, metallic=0, height=0)     # the paint when it was new
flake  = 1.0                                                         # how large the strips are that it breaks into: 0.5 small, 2 large
curl   = 1.0                                                         # how far they stand up: 0 flat, 2 rolled up
behind = thing.film_front / chip                                     # how far the damage has got, in chips: below 0 it is still sound
loose  = behind.smoothstep(-0.65, 0.45)
streaky = ((ridge - 0.62) * 1.1 + (hair - 0.5) * 0.5 + behind * 0.22 + 0.5 * (band - 0.5) - 0.28).smoothstep(0, 0.12) * behind.smoothstep(-0.6, 0.3) * worn.smoothstep(0, 0.2)      # thin paint wears off the tops of the fibres
struck = clamp(splint + dent * 0.5 + (rub * 1.5 + (rough_ - 0.5) * 0.8 - 0.75).smoothstep(0, 0.15), 0, 1)
off    = clamp(max(max(thing.film_bare, streaky), struck), 0, 1)     # down to the wood
prime_ = thing.film_primer * (1 - off)                               # only the top coat came off
rim_   = thing.film_rim
bend_x = G.x + (along(0.0025, 0.020, 236, 3) - 0.5) * 0.0010
bend_y = G.y + (along(0.0025, 0.020, 237, 3) - 0.5) * 0.0010
bared  = (0.25 + 0.9 * (0 - rim_ / chip).smoothstep(0.02, 0.45) + 0.5 * (ridge - 0.5) + 0.3 * (band - 0.5)) * (0.4 + 0.6 * open_) * worn.smoothstep(0.1, 0.6)      # the longer it has lain bare, the greyer
nerve  = worley3d(vec3(bend_x, bend_y, G.z * 0.055), scale=900, seed=s + 233)      # short dark cracks between the fibres, 0.1 to 0.2 mm wide and 5 to 20 mm long
nerves = (1 - (nerve.f2 - nerve.f1).smoothstep(0.03, 0.16)) * (along(0.0030, 0.030, 234, 4, 0.65) - 0.42).smoothstep(0, 0.22) * (1 - 0.8 * end)
dry    = fbm3d(p, scale=2600, octaves=2, gain=0.8, seed=s + 235).levels(0.25, 0.75)                   # single fibres that stand up, dust in them
wood_  = mix(tone, silver * (0.72 + 0.35 * hair + 0.22 * dry), clamp(bared, 0, 0.85)) * (1 - 0.62 * nerves * worn)
checks = along(0.0022, 0.10, 231, 4, 0.6)                            # hairlines in paint that still holds, along the fibres
fineck = (1 - (abs(checks - 0.5) / 0.012).smoothstep(0.4, 1.2)) * (along(0.012, 0.10, 232, 3) + 0.5 * behind.smoothstep(-2.5, 0) - 0.55).smoothstep(0, 0.3) * worn.smoothstep(0.1, 0.5)
wide   = clamp(thing.film_open * (0.35 + 1.0 * cloud(chip * 0.9, 69, 4, 0.6)), 0, 1.2)
split_ = (1 - clamp((thing.film_crack - 0.00003 - 0.00010 * wide) / (0.00005 + 0.00008 * wide), 0, 1)) * wide.smoothstep(0.05, 0.35)
torn_  = (1 - rim_.smoothstep(0.00005, 0.00030)) * cloud(chip * 0.6, 92, 3).smoothstep(0.30, 0.65)      # the pale broken edge of the film

brush  = along(0.0009, 0.06, 230, 3, 0.6)                            # the marks of the brush, along the board
sunny  = (0.25 + 0.75 * thing.sky.smoothstep(0, 1)) * worn
chalk  = (cloud(big * 0.16, 54, 8, 0.75) + 0.3 * (brush - 0.5) + 0.25 * loose).smoothstep(0.30, 0.85) * (0.35 + 0.65 * sunny) * worn.smoothstep(0, 0.3)       # sun turns its surface to powder
speck  = (1 - worley3d(p, scale=1.1 / chip, seed=s + 52).f1.smoothstep(0.03, 0.12)) * (cloud(chip * 8, 53, 4) - 0.35).smoothstep(0, 0.4) * clamp(worn + dirt, 0, 1)
tint   = mix(paint.albedo, mix(paint.albedo, "#b9b5aa", 0.42), chalk) * (0.76 + 0.14 * brush + 0.12 * cloud(big * 0.3, 14, 5, 0.6) + 0.14 * dry * clamp(chalk + 0.3, 0, 1) + 0.08 * hair) * (1 - 0.10 * loose)
tint   = mix(tint, tint * 0.55, clamp((1 - thing.film_crack / 0.0009) * wide.smoothstep(0.05, 0.4) * 0.6 * dirt + 0.45 * speck, 0, 1))                   # dirt creeps in along the cracks
first  = mix("#a39a86", "#6f6453", clamp(0.8 * fine + 0.6 * dirt * film, 0, 1)) * (0.70 + 0.25 * ridge + 0.2 * dry)
coat   = clamp((1 - off) * (1 - prime_) * (1 - chalk) * (1 - loose) * (1 - grime) * (1 - settle), 0, 1)

material(base=surface(albedo=wood_, roughness=gloss, metallic=0, height=max(relief * mix(0.40, 1.0, off) + 0.00002 * dry - 0.00012 * nerves * worn * off, 0)), layers=[
    layer("pores", surface(albedo=wood_ * color(0.45, 0.38, 0.32), roughness=0.85), mask=pore * (1 - 0.6 * end) * (1 - knot) * 0.75, height=subtract(depth=0.00004)),
    layer("splinters", surface(albedo=mix(base.albedo * color(1.15, 1.08, 0.98), silver, sun) * (0.65 + 0.6 * rough_) * (1 - 0.4 * dirt), roughness=0.92), mask=splint, height=subtract(depth=0.00035)),
    layer("dents", surface(albedo=tone * 0.72, roughness=gloss), mask=dent * 0.8, height=subtract(depth=0.0004)),
    layer("primer", surface(albedo=first, roughness=0.85), mask=(1 - off) * (1 - 0.8 * prime_ * (ridge - 0.45).smoothstep(0, 0.2)), height=add(thickness=0.00007)),
    layer("paint", surface(albedo=tint, roughness=clamp(paint.roughness + 0.42 * chalk + 0.12 * loose + 0.10 * (brush - 0.5) + 0.08 * worn, 0.03, 1)), mask=(1 - off) * (1 - prime_), height=add(thickness=0.00016 + 0.00002 * brush + 0.00001 * dry - 0.00003 * speck + thing.film_lift)),
    layer("torn", surface(albedo=mix(paint.albedo, "#d6d2c6", 0.55), roughness=0.8), mask=torn_ * (1 - off) * (1 - prime_) * 0.5, height=keep()),
    layer("cracks", surface(albedo=mix("#1c150f", "#3a2e22", fine), roughness=0.92), mask=max(split_, 0.7 * fineck) * (1 - off) * (1 - prime_) * 0.9, height=subtract(depth=0.00025)),
    layer("splits", surface(albedo=mix("#17110c", "#33281d", fine), roughness=0.95), mask=crack * (0.25 + 0.75 * max(off, loose)) * 0.92, height=subtract(depth=0.0009)),
    layer("grime", surface(albedo=mix("#1f1710", "#3b2e20", fine), roughness=0.85), mask=grime * mix(0.45, 0.75, off), height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97), mask=settle * (0.75 - 0.45 * ridge * off), height=keep()),
])
