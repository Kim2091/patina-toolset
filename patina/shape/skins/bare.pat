# Bare metal: rubbed bright where it is touched, dull and dark where it is not, scratched, spotted, rusty when it is iron and asked for.
# The lines up to "how it is made" are filled in by m.stuff(..., worn=, dirt=, dust=, rust=). Lengths in metres.
base  = surface(albedo="#8a8a8c", roughness=0.35, metallic=1, height=0)     # the metal when it was new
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

# hands and other things rub the edges bright; everything else gets a dull skin with spots in it
out    = max(thing.edges, 0.68 * thing.corners.smoothstep(0.15, 0.95))
runs   = 0.65 * cloud(chip * 11, 1, 4, 0.55) + 0.45 * cloud(big * 0.22, 17, 2)
torn   = cloud(chip * 0.7, 2, 6, 0.62) - 0.5
bright = (out * (0.45 + 0.7 * runs) + torn * 0.25 - (0.85 - 0.6 * worn)).smoothstep(0, 0.35) * worn.smoothstep(0, 0.05)
skin   = clamp((cloud(big * 0.12, 18, 6, 0.6) * 0.6 + cloud(chip * 1.5, 19, 5, 0.6) * 0.5 + thing.hollows * 0.4 - 0.2) * (1 - bright), 0, 1).smoothstep(0, 1) * worn
spots  = worley3d(p, scale=0.6 / chip, seed=s + 20)
drops  = (0.22 + 0.25 * spots.id - spots.f1).smoothstep(0, 0.12) * spots.id.smoothstep(0.7, 0.8) * cloud(big * 0.2, 24, 3).smoothstep(0.4, 0.7) * worn                # where water has dried

# scratches: hairlines everywhere that is open, a few deep ones
open_  = (1 - thing.hollows.smoothstep(0.05, 0.4)) * thing.ao.smoothstep(0.25, 0.6)
hair   = scratches3d(p, n, density=clamp(220 / (big * big), 60, 6000) * worn, length=(big * 0.015, big * 0.10), width=clamp(big * 0.0008, 0.0002, 0.0006), spread=180, bundle_size=5, bundle_width=chip, seed=s + 9) * open_
cut    = scratches3d(p, n, density=clamp(40 / (big * big), 10, 1000) * worn * worn, length=(big * 0.02, big * 0.12), width=clamp(big * 0.0014, 0.0004, 0.001), depth=(0.4, 1), spread=180, bundle_size=2, bundle_width=chip * 0.6, seed=s + 10) * open_

# dirt: a greasy film in patches, a crust in hollows and dark corners, runs below them down the walls
film   = cloud(big * 0.14, 11, 6, 0.6)
fine   = cloud(chip * 0.7, 12, 6, 0.68)
streak = fbm3d(vec3(P.x, P.y, P.z * 0.03), scale=1.6 / chip, octaves=5, gain=0.65, seed=s + 13).levels(0.32, 0.68) * wall
runs_  = thing.drips * streak.smoothstep(0.25, 0.85)                # below something that holds water
seat   = max(thing.hollows.smoothstep(0.3, 1), (1 - thing.ao).smoothstep(0.4, 0.95) * 0.7)
grime  = (seat * (0.55 + 0.6 * film) + runs_ * 0.55 + (film - 0.5) * 0.5 + (streak - 0.35) * 0.35 * film + (fine - 0.5) * 0.5 + (cloud(chip * 4, 25, 5, 0.6) - 0.5) * 0.5 + dirt * 0.9 - 0.70).smoothstep(0.0, 0.55) * dirt.smoothstep(0, 0.15) * (0.45 + 0.4 * seat)
haze   = clamp(film * 0.5 + seat * 0.5 + runs_ * 0.6 + thing.drips * 0.15, 0, 1) * dirt * 0.45                          # thin and brown, the colour below still shows
settle = (thing.sky * (0.75 + 0.5 * film) + thing.hollows * thing.sky * 0.6 + (fine - 0.5) * 0.18 - (0.95 - 0.75 * dust)).smoothstep(0, 0.6) * dust.smoothstep(0, 0.1)

# rust: starts in hollows, along edges and in spots, spreads into patches, runs down the walls
seat   = max(thing.hollows * 0.8, (1 - thing.ao) * 0.5) + 0.25 * cloud(big * 0.10, 21, 6, 0.62) + 0.35 * cloud(chip * 2, 22, 6, 0.65) + runs_ * 0.35
red    = (seat - (1.02 - 0.95 * rust)).smoothstep(0, 0.12) * rust.smoothstep(0, 0.08)
halo   = (seat - (0.90 - 0.95 * rust)).smoothstep(0, 0.2) * rust.smoothstep(0, 0.08)
scale_ = cloud(chip * 0.5, 23, 6, 0.65)

tone   = base.albedo * (1 - 0.35 * skin) * (1 + 0.25 * bright) * (0.95 + 0.10 * cloud(big * 0.3, 14, 5, 0.6))
gloss  = clamp(base.roughness + 0.15 * skin - 0.10 * bright + 0.18 * hair + 0.10 * (film - 0.5) + 0.05 * drops, 0.08, 1)
coat   = clamp((1 - bright * worn) * (1 - cut) * (1 - hair * 0.5) * (1 - grime) * (1 - haze * 0.6) * (1 - settle) * (1 - halo), 0, 1)

material(base=surface(albedo=tone * (1 + 0.2 * hair - 0.08 * drops), roughness=gloss, metallic=base.metallic, height=base.height), layers=[
    layer("cuts", surface(albedo=clamp(base.albedo * 1.2, 0, 0.95), roughness=clamp(base.roughness - 0.05, 0.1, 1), metallic=base.metallic), mask=cut.smoothstep(0.35, 0.6), height=subtract(depth=0.00006)),
    layer("stain", surface(albedo=mix("#33241a", "#4f3522", fine), roughness=0.8, metallic=0), mask=halo * 0.85, height=keep()),
    layer("rust", surface(albedo=mix(mix("#3d1f12", "#7a3d1a", scale_), "#a9612a", scale_.smoothstep(0.6, 0.95) * 0.6), roughness=0.93, metallic=0), mask=red, height=add(thickness=0.0002)),
    layer("haze", surface(albedo=mix("#2a2118", "#4a3c2b", fine), roughness=0.7, metallic=0), mask=haze, height=keep()),
    layer("grime", surface(albedo=mix("#1d1812", "#3a3126", fine), roughness=0.86, metallic=0), mask=grime, height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.6, height=keep()),
])
