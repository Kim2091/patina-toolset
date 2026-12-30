
# ------------------------------------------------------------ asphalt
# Stones held together by tar. New, the tar covers them and all is black; wheels and weather take it off their tops, the tar goes grey in the sun and stones drop out of it. Where the ground below gives way
# it breaks into a net of pieces, and from the net single cracks run out. Oil drips on it. Above this line is what it shares with everything that is the same all through.
stone  = 0.008                                                      # how large the big stones are, metres
piece  = 0.14                                                       # how large the pieces are it breaks into, metres
failed = 0.5                                                        # how much of it has broken up

lump   = cloud(0.9, 601, 4, 0.55)                                   # some stretches are more worn than others
off    = clamp(worn * (0.55 + 0.9 * lump) + 0.15 * out * worn, 0, 1)
wob    = vec3(cloud(stone * 1.5, 602, 2) - 0.5, cloud(stone * 1.5, 603, 2) - 0.5, cloud(stone * 1.5, 604, 2) - 0.5)
q      = p + wob * stone * 0.55
a0     = worley3d(q, scale=1 / stone, seed=s + 605)                 # three sizes of stone, the small ones fill the gaps
a1     = worley3d(q, scale=1.9 / stone, seed=s + 606)
a2     = worley3d(q, scale=4.0 / stone, seed=s + 607)
top0   = ((0.20 + 0.30 * a0.id) - a0.f1).smoothstep(0, 0.10) * a0.id.smoothstep(0.35, 0.40)
top1   = ((0.22 + 0.28 * a1.id) - a1.f1).smoothstep(0, 0.12) * a1.id.smoothstep(0.30, 0.35)
top2   = ((0.25 + 0.25 * a2.id) - a2.f1).smoothstep(0, 0.20)
bare0  = top0 * (off * 1.5 + 0.8 * (fract(a0.id * 37) - 0.5) + 0.3 * (fine - 0.5) - 0.20).smoothstep(0, 0.30)
bare1  = top1 * (off * 1.4 + 0.8 * (fract(a1.id * 41) - 0.5) + 0.3 * (fine - 0.5) - 0.28).smoothstep(0, 0.30) * (1 - bare0)
bare2  = top2 * (off * 1.2 + 0.9 * (fract(a2.id * 43) - 0.5) - 0.35).smoothstep(0, 0.40) * (1 - bare0) * (1 - bare1)
lost   = top0 * fract(a0.id * 91).smoothstep(0.90, 0.94) * off.smoothstep(0.45, 0.7)                             # this one has dropped out
grit   = fbm3d(p, scale=1400, octaves=3, gain=0.8, seed=s + 608).levels(0.25, 0.75)

# the net of cracks: the borders between pieces, rough because they run round the stones
sway   = vec3(cloud(piece * 0.5, 609, 4, 0.42) - 0.5, cloud(piece * 0.5, 610, 4, 0.42) - 0.5, 0) * piece * 0.45 + wob * stone * 0.8
g0     = worley3d(p + sway, scale=1 / piece, seed=s + 611)
gx     = worley3d(p + sway + vec3(piece * 0.02, 0, 0), scale=1 / piece, seed=s + 611)
gy     = worley3d(p + sway + vec3(0, piece * 0.02, 0), scale=1 / piece, seed=s + 611)
gz     = worley3d(p + sway + vec3(0, 0, piece * 0.02), scale=1 / piece, seed=s + 611)
dx     = (gx.f2 - gx.f1 - g0.f2 + g0.f1) / 0.02
dy     = (gy.f2 - gy.f1 - g0.f2 + g0.f1) / 0.02
dz     = (gz.f2 - gz.f1 - g0.f2 + g0.f1) / 0.02
dn     = dx * n.x + dy * n.y + dz * n.z
steep  = pow(max(dx * dx + dy * dy + dz * dz - dn * dn, 0.04), 0.5)
far    = (g0.f2 - g0.f1) / steep                                    # to the nearest crack, along the surface: a border that lies nearly flat below it would else show as a wide dark patch
where_ = (failed * worn * 1.3 + 0.9 * (cloud(1.1, 612, 3, 0.5) - 0.5) + 0.25 * thing.edges - 0.36).smoothstep(0, 0.35) * worn.smoothstep(0, 0.2)
wide   = clamp(where_ * 1.1 + 0.6 * (cloud(piece * 0.8, 613, 4) - 0.5) - 0.12, 0, 1)
crack_ = (1 - (far / (0.004 + 0.026 * wide)).smoothstep(0.45, 1.0)) * wide.smoothstep(0, 0.10)
crumb  = (1 - (far / 0.10).smoothstep(0.1, 1.0)) * wide                                              # beside a crack it crumbles and holds dirt
sunk   = where_ * (g0.id - 0.5)

oil    = (cloud(0.10, 614, 3, 0.45) + 0.25 * cloud(0.7, 615, 2) - 0.98).smoothstep(0, 0.10) * dirt.smoothstep(0, 0.2)
tar    = mix(base.albedo, mix("#6b6a67", "#7b7974", lump), clamp(0.15 * off + 0.75 * worn * (0.5 + 0.5 * thing.sky), 0, 1) * 0.75) * (0.72 + 0.40 * grit) * (0.9 + 0.2 * cloud(0.25, 616, 5, 0.6))
kind0  = fract(a0.id * 17)
kind1  = fract(a1.id * 19)
rock0  = mix(mix("#77746e", "#b9b5ab", kind0), "#94806a", kind0.smoothstep(0.88, 0.92) * 0.5) * (0.85 + 0.25 * grit)
rock1  = mix(mix("#7b7872", "#b2aea5", kind1), "#8a7765", kind1.smoothstep(0.90, 0.93) * 0.5) * (0.85 + 0.25 * grit)
soil   = mix(color(1, 1, 1), color(0.55, 0.50, 0.43), clamp(0.6 * dirt * crumb + 0.35 * dirt * (cloud(0.5, 617, 5, 0.6) - 0.3) + 0.4 * thick, 0, 1)) * mix(color(1, 1, 1), color(0.30, 0.29, 0.28), oil * 0.8)
coat   = 0

material(base=surface(albedo=tar * soil, roughness=clamp(0.80 + 0.13 * off - 0.30 * oil, 0, 1), metallic=0, height=0.004 + 0.0009 * top0 + 0.0006 * top1 * (1 - top0) + 0.0003 * top2 + 0.00025 * (grit - 0.5) + 0.0012 * sunk - 0.0006 * crumb), layers=[
    layer("sand", surface(albedo=mix("#66635d", "#9b978e", fract(a2.id * 23)) * soil, roughness=0.85), mask=bare2 * 0.7, height=keep()),
    layer("small stones", surface(albedo=rock1 * soil, roughness=0.78), mask=bare1 * 0.95, height=keep()),
    layer("stones", surface(albedo=rock0 * soil, roughness=0.74), mask=bare0, height=keep()),
    layer("lost stones", surface(albedo=tar * 0.55, roughness=0.92), mask=lost, height=subtract(depth=0.0022)),
    layer("cracks", surface(albedo=mix("#17150f", "#40392c", 0.6 * dirt * grit), roughness=0.96), mask=crack_, height=subtract(depth=0.004)),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.35 * (1 - 0.6 * bare0), height=keep()),
])
