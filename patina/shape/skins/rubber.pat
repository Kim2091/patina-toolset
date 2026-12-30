
# ------------------------------------------------------------ rubber
# Rubber does not chip and has nothing below its colour. Wax and soot come out of it and lie on it as a grey brown film; where it is rubbed the film is gone and it is black again, and smooth;
# sun and air split it: short fine cracks across the way it is stretched, close together, most where it is bent and lies open. Above this line is what it shares with everything that is the same all through.
split  = 0.6                                                        # how far it has cracked
crack  = 0.003                                                      # how far one crack is from the next, metres
G      = split_vec3(thing.grain)                                    # z along each loose piece, x and y across it
old    = clamp(worn * (0.35 + 0.75 * thing.sky) + 0.35 * out * worn, 0, 1)                    # aged by light and air, and where it is bent
where_ = (old * split + 0.55 * (cloud(big * 0.10, 401, 5, 0.6) - 0.5) - 0.10).smoothstep(0, 0.55) * worn.smoothstep(0, 0.2)
drift  = G.z + (cloud(crack * 6, 402, 3) - 0.5) * crack * 3 + (cloud(crack * 1.2, 403, 3) - 0.5) * crack * 0.7
c0     = worley3d(vec3(G.x * 0.28, G.y * 0.28, drift), scale=0.8 / crack, seed=s + 404)                              # long cells: their borders are the cracks
c1     = worley3d(vec3(G.x * 0.40, G.y * 0.40, drift), scale=2.2 / crack, seed=s + 405)
wide0  = clamp(where_ * 1.2 + 0.7 * (cloud(crack * 2, 406, 4) - 0.5) - 0.25, 0, 1)                                 # how far each stretch of it gapes: a crack ends by getting narrower
split0 = (1 - ((c0.f2 - c0.f1) / (0.004 + 0.13 * wide0)).smoothstep(0.35, 1.0)) * wide0.smoothstep(0, 0.12)
wide1  = clamp(where_ * 1.1 + 0.7 * (cloud(crack * 3, 407, 4) - 0.5) - 0.25, 0, 1)
split1 = (1 - ((c1.f2 - c1.f1) / (0.004 + 0.15 * wide1)).smoothstep(0.35, 1.0)) * wide1.smoothstep(0, 0.12) * 0.7
gap    = max(split0, split1)
buffed = (0.8 * out * (0.4 + 0.8 * runs) + 0.35 * cloud(big * 0.12, 408, 6, 0.65) + 0.25 * torn - (0.75 - 0.35 * worn)).smoothstep(0, 0.35) * worn.smoothstep(0, 0.1)
bloom  = clamp((0.35 + 0.65 * old) * (0.35 + 0.9 * film) * (1 - 0.85 * buffed) * (0.8 + 0.4 * fine), 0, 1) * worn.smoothstep(0, 0.4)

skin_  = mix(base.albedo * (0.94 + 0.12 * fine), "#6a625a", bloom * 0.30) * mix(color(1, 1, 1), color(0.62, 0.55, 0.45), clamp(thick * 0.9 + stay * 0.4, 0, 1))
dull   = clamp(mix(base.roughness + 0.12 * bloom + 0.05 * (fine - 0.5), max(base.roughness - 0.18, 0.32), buffed) + 0.25 * thick + 0.08 * hair, 0.08, 1)
coat   = clamp((1 - gap) * (1 - bloom * 0.5) * (1 - cut) * (1 - thick) * (1 - settle), 0, 1)

material(base=surface(albedo=skin_, roughness=dull, metallic=0, height=0.0004 + 0.00002 * (fine - 0.5) + 0.00006 * where_ * (c0.id - 0.5)), layers=[
    layer("cracks", surface(albedo=base.albedo * 0.45, roughness=0.95), mask=gap, height=subtract(depth=0.0003)),
    layer("nicks", surface(albedo=base.albedo * (0.8 + 0.4 * fine), roughness=0.8), mask=nick * 0.7, height=subtract(depth=0.0003)),
    layer("cuts", surface(albedo=base.albedo * 0.7, roughness=0.8), mask=cut.smoothstep(0.35, 0.6) * 0.8, height=subtract(depth=0.00015)),
    layer("grime", surface(albedo=mix("#1f1a14", "#3b3227", fine), roughness=0.92, metallic=0), mask=clamp(cake + 0.3 * gap * dirt, 0, 1), height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.28, height=keep()),
])
