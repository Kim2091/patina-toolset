# Something that is the same all through, such as plastic, rubber, wood or stone: scuffed and nicked where it gets knocked, dull where it was smooth, dirty, dusty.
# The lines up to "how it is made" are filled in by m.stuff(..., worn=, dirt=, dust=, rust=). Lengths in metres.
base  = surface(albedo="#3a3a3c", roughness=0.45, metallic=0, height=0)     # what it looked like when it was new
worn  = 0.5
dirt  = 0.4
dust  = 0.3
rust  = 0.0
chip  = 0.004                                                       # how wide a typical nick is
big   = 0.5                                                         # how large the whole thing is
s     = 0                                                           # another number: the same wear in other places

# ------------------------------------------------------------ how it is made
p = thing.position
n = thing.normal_ws
P = split_vec3(p)
wall = 1 - abs(n.z).smoothstep(0.5, 0.85)

def cloud(size, k, octaves=5, gain=0.5):                            # patches about as large as size, 0 to 1
    return fbm3d(p, scale=0.6 / size, octaves=octaves, gain=gain, seed=s + k).levels(0.28, 0.72)

# where it gets knocked: edges and what sticks out, in runs, with clean stretches between them
out    = max(thing.edges, 0.68 * thing.corners.smoothstep(0.15, 0.95))
runs   = 0.65 * cloud(chip * 11, 1, 4, 0.55) + 0.45 * cloud(big * 0.22, 17, 2)
torn   = cloud(chip * 0.7, 2, 6, 0.62) - 0.5
scuff  = (out * (0.35 + 0.8 * runs) + torn * 0.45 - (0.95 - 0.7 * worn)).smoothstep(0, 0.4) * worn.smoothstep(0, 0.05)
cells  = worley3d(p, scale=0.8 / chip, seed=s + 6)
nick   = (out * (0.2 + 0.95 * runs) + (cells.id - 0.5) * 0.5 + torn * 0.5 - (1.36 - 0.74 * worn)).smoothstep(0, 0.05) * worn.smoothstep(0, 0.05)       # small bites

# scratches: hairlines everywhere that is open, a few deep ones
open_  = (1 - thing.hollows.smoothstep(0.05, 0.4)) * thing.ao.smoothstep(0.25, 0.6)
hair   = scratches3d(p, n, density=clamp(150 / (big * big), 40, 4000) * worn, length=(big * 0.015, big * 0.08), width=clamp(big * 0.0009, 0.0002, 0.0007), spread=180, bundle_size=5, bundle_width=chip, seed=s + 9) * open_
cut    = scratches3d(p, n, density=clamp(40 / (big * big), 10, 1000) * worn * worn, length=(big * 0.02, big * 0.10), width=clamp(big * 0.0014, 0.0004, 0.001), depth=(0.4, 1), spread=180, bundle_size=2, bundle_width=chip * 0.6, seed=s + 10) * open_

# dirt: a greasy film in patches, a crust in hollows and dark corners, runs below them down the walls
film   = cloud(big * 0.14, 11, 6, 0.6)
fine   = cloud(chip * 0.7, 12, 6, 0.68)
streak = fbm3d(vec3(P.x, P.y, P.z * 0.03), scale=1.6 / chip, octaves=5, gain=0.65, seed=s + 13).levels(0.32, 0.68) * wall
runs_  = thing.drips * streak.smoothstep(0.25, 0.85)                # below something that holds water
seat   = max(thing.hollows.smoothstep(0.3, 1), (1 - thing.ao).smoothstep(0.4, 0.95) * 0.7)
grime  = (seat * (0.55 + 0.6 * film) + runs_ * 0.55 + (film - 0.5) * 0.5 + (streak - 0.35) * 0.35 * film + (fine - 0.5) * 0.5 + (cloud(chip * 4, 25, 5, 0.6) - 0.5) * 0.5 + dirt * 0.9 - 0.70).smoothstep(0.0, 0.55) * dirt.smoothstep(0, 0.15) * (0.45 + 0.4 * seat)
haze   = clamp(film * 0.5 + seat * 0.5 + runs_ * 0.6 + thing.drips * 0.15, 0, 1) * dirt * 0.45                          # thin and brown, the colour below still shows
settle = (thing.sky * (0.75 + 0.5 * film) + thing.hollows * thing.sky * 0.6 + (fine - 0.5) * 0.18 - (0.95 - 0.75 * dust)).smoothstep(0, 0.6) * dust.smoothstep(0, 0.1)

faded  = thing.sky * worn * 0.22                                     # bleached by the sun from above
chalk  = mix(base.albedo, "#b9b4a9", 0.22)                          # knocked plastic, dry rubber, bruised wood: paler than the rest
tone   = mix(base.albedo, "#a8a49b", faded) * (0.93 + 0.14 * cloud(big * 0.3, 14, 5, 0.6))
gloss  = clamp(base.roughness + 0.12 * (film - 0.5) + (0.85 - base.roughness) * (0.15 * worn + 0.45 * hair + 0.6 * scuff), 0.05, 1)
coat   = clamp((1 - scuff) * (1 - nick) * (1 - cut) * (1 - hair * 0.5) * (1 - grime) * (1 - haze * 0.6) * (1 - settle), 0, 1)

material(base=surface(albedo=mix(tone, chalk, clamp(scuff * 0.6 + hair * 0.35, 0, 1)), roughness=gloss, metallic=base.metallic, height=base.height), layers=[
    layer("nicks", surface(albedo=chalk * (0.8 + 0.4 * fine), roughness=0.85), mask=nick * 0.8, height=subtract(depth=0.0001)),
    layer("cuts", surface(albedo=chalk, roughness=0.8), mask=cut.smoothstep(0.35, 0.6), height=subtract(depth=0.00008)),
    layer("haze", surface(albedo=mix("#2a2118", "#4a3c2b", fine), roughness=0.7, metallic=0), mask=haze, height=keep()),
    layer("grime", surface(albedo=mix("#1d1812", "#3a3126", fine), roughness=0.86, metallic=0), mask=grime, height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.6, height=keep()),
])
