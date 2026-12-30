
# ------------------------------------------------------------ leather
# A skin with a pebbled grain that has been bent and rubbed: wrinkles run across each piece, for that is how a strap or a cover bends; colour goes first from the tops of the pebbles and from the edges, and pale fibres show;
# hands leave it dark and shiny, the valleys keep their colour. Above this line is what it shares with everything that is the same all through: knocks, scratches, dirt, dust.
pebble = 0.0011                                                     # how large the grain is, metres
fold   = 0.6                                                        # how much it has been bent
G      = split_vec3(thing.grain)                                    # z along each loose piece, across it x and y
warp   = vec3(P.x + (cloud(pebble * 3, 301, 4) - 0.5) * pebble * 1.4, P.y + (cloud(pebble * 3, 302, 4) - 0.5) * pebble * 1.4, P.z + (cloud(pebble * 3, 303, 4) - 0.5) * pebble * 1.4)
g0     = worley3d(warp, scale=1.0 / pebble, seed=s + 304)
g1     = worley3d(warp, scale=2.2 / pebble, seed=s + 305)
ditch  = 1 - (g0.f2 - g0.f1).smoothstep(0.02, 0.26)                 # the net of fine valleys between the pebbles
ditch  = max(ditch, 0.55 * (1 - (g1.f2 - g1.f1).smoothstep(0.02, 0.24)))
dome   = (1 - g0.f1.smoothstep(0.05, 0.75)) * (0.6 + 0.4 * g0.id)
sway   = G.z + (cloud(0.012, 306, 3) - 0.5) * 0.010 + (cloud(0.003, 307, 3) - 0.5) * 0.0016
ply    = fbm3d(vec3(G.x * 0.10, G.y * 0.10, sway), scale=230, octaves=4, gain=0.6, seed=s + 308).levels(0.28, 0.72)
bent   = cloud(big * 0.14, 309, 3).smoothstep(0.30, 0.75) * fold * (0.35 + 0.65 * worn)      # where it bends, not everywhere
crease = (1 - (abs(ply - 0.5) / 0.09).smoothstep(0.1, 1.0)) * bent.smoothstep(0.05, 0.4)
swell  = (ply - 0.5) * bent
rub_   = (0.80 * out * (0.10 + 1.25 * runs) + 0.30 * cloud(big * 0.10, 310, 6, 0.7) + (0.24 * (dome - 0.4) - 0.35 * ditch) * (1 - 0.4 * out) + 0.50 * (cloud(pebble * 0.6, 316, 4, 0.7) - 0.5) + 0.30 * crease * (cloud(0.004, 311, 4) - 0.35) + 0.22 * torn - (0.86 - 0.45 * worn)).smoothstep(0, 0.30) * worn.smoothstep(0, 0.15)
cracked = (crease * (0.4 + 0.9 * worn) + (cloud(0.0018, 312, 4) - 0.5) * 0.5 - 0.80).smoothstep(0, 0.12) * worn.smoothstep(0.35, 0.8)     # old and dry, it splits in its deepest folds
fibre_ = fbm3d(p, scale=3800, octaves=2, gain=0.9, seed=s + 313).levels(0.25, 0.75)
flat_  = 1 - 0.8 * rub_                                             # rubbed through, the grain is gone with its top
handled = clamp((out * 0.8 + 0.5 * cloud(big * 0.12, 314, 4) - 0.35), 0, 1) * worn * (1 - rub_)

pale_  = mix(mix(base.albedo, "#8c7f6e", 0.62), "#7a7063", 0.35 * dirt) * (0.70 + 0.55 * fibre_)                 # the raw leather below the colour
hide   = seen_ * (0.86 + 0.20 * dome + 0.10 * cloud(big * 0.2, 315, 5, 0.65)) * mix(1.0, 0.55, clamp(ditch * 0.55 * flat_ + crease * 0.65, 0, 1)) * (1 - 0.18 * handled)
sheen  = clamp(gloss + 0.10 * ditch + 0.10 * crease - 0.16 * handled + 0.05 * (fibre_ - 0.5), 0.08, 1)
coat   = clamp((1 - rub_) * (1 - scuff) * (1 - nick) * (1 - cut) * (1 - crease * 0.6) * (1 - thick) * (1 - settle), 0, 1)

material(base=surface(albedo=hide, roughness=sheen, metallic=0, height=0.0004 + (0.00005 * dome - 0.00006 * ditch) * flat_ + 0.00026 * swell - 0.00016 * crease), layers=[
    layer("rubbed", surface(albedo=pale_, roughness=0.86), mask=rub_ * 0.85, height=keep()),
    layer("cracks", surface(albedo=mix("#5d4632", "#2a1d13", clamp(0.4 + dirt * 0.6 + (fine - 0.5), 0, 1)), roughness=0.95), mask=cracked * 0.9, height=subtract(depth=0.00022)),
    layer("cuts", surface(albedo=pale_, roughness=0.88), mask=cut.smoothstep(0.35, 0.6) * 0.9, height=subtract(depth=0.00012)),
    layer("grime", surface(albedo=mix("#1f1a14", "#3b3227", fine), roughness=0.88, metallic=0), mask=clamp(cake + 0.25 * dirt * ditch * (1 - out), 0, 1), height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * (0.10 + 0.22 * ditch * flat_ + 0.2 * crease), height=keep()),
])
