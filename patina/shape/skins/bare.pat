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
uneven = 1.0                                                        # how much tone and gloss vary where nothing has happened yet: 0 not at all, as straight from the factory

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
hand   = min(big, 3)                                                # scratches are made by hands, tools and gravel: on a house they are as long as on a car
hair   = scratches3d(p, n, density=clamp(220 / (hand * hand), 60, 6000) * worn, length=(hand * 0.015, hand * 0.10), width=clamp(hand * 0.0008, 0.0002, 0.0006), spread=180, bundle_size=5, bundle_width=chip, seed=s + 9) * open_
cut    = scratches3d(p, n, density=clamp(40 / (hand * hand), 10, 1000) * worn * worn, length=(hand * 0.02, hand * 0.12), width=clamp(hand * 0.0014, 0.0004, 0.001), depth=(0.4, 1), spread=180, bundle_size=2, bundle_width=chip * 0.6, seed=s + 10) * open_

# dirt has a cause: hollows, dark corners and the runs below them. An open face has next to none
film   = cloud(big * 0.14, 11, 6, 0.6)
fine   = cloud(chip * 0.7, 12, 6, 0.68)
streak = fbm3d(vec3(P.x, P.y, P.z * 0.03), scale=1.6 / chip, octaves=5, gain=0.65, seed=s + 13).levels(0.32, 0.68) * wall
lane   = fbm3d(vec3(P.x, P.y, P.z * 0.012), scale=0.32 / chip, octaves=2, gain=0.5, seed=s + 80).levels(0.30, 0.70) * 0.8 + 0.2 * fbm3d(vec3(P.x, P.y, P.z * 0.02), scale=1.3 / chip, octaves=3, gain=0.6, seed=s + 81).levels(0.3, 0.7)
runs_  = (thing.drips - 0.95 + 1.15 * lane.smoothstep(0.35, 0.95)).smoothstep(0.0, 0.75) * (0.55 + 0.45 * streak) * wall * (1 - thing.hollows.smoothstep(0.05, 0.4)) * thing.drips.smoothstep(0, 0.1)
seat   = (max(thing.hollows, (1 - thing.ao) * 0.75) + (cloud(chip * 3, 26, 5, 0.6) - 0.5) * 0.7 + (fine - 0.5) * 0.3).smoothstep(0.35, 1.05)
place  = clamp(seat + runs_, 0, 1)
grime  = (seat * (0.55 + 0.6 * film) + runs_ * 0.55 + ((film - 0.5) * 0.5 + (streak - 0.35) * 0.35 * film + (fine - 0.5) * 0.5 + (cloud(chip * 4, 25, 5, 0.6) - 0.5) * 0.5) * (0.15 + 0.85 * place) + dirt * 0.9 - 0.70).smoothstep(0.0, 0.55) * dirt.smoothstep(0, 0.15) * (0.45 + 0.4 * seat) * (0.2 + 0.8 * place)
haze   = clamp(film * 0.35 + seat * 0.5 + runs_ * 0.6 + thing.drips * 0.15, 0, 1) * dirt * 0.45                         # thin and brown, the colour below still shows
settle = (thing.sky * (0.75 + 0.5 * film) + thing.hollows * thing.sky * 0.6 + (fine - 0.5) * 0.18 - (0.95 - 0.75 * dust)).smoothstep(0, 0.6) * dust.smoothstep(0, 0.1)

# rust: single points take hold first, where water stays: in joints, along edges, below runs. Each grows outward, so its middle is old, dark and thick and its rim young and orange;
# beyond the rim lie the first pin pricks. What hands rub stays clean. (thing.film_front: how far it has come, patina/mesh/pieces.py)
age    = thing.film_front / chip + 0.9 * (place - 0.3) * rust - 1.6 * bright * (1 - 0.7 * rust) + (cloud(chip * 2.2, 21, 7, 0.8) - 0.5) * 2.2 + (fine - 0.5) * 0.9       # in chips, behind its rim
red    = age.smoothstep(-0.05, 0.25) * rust.smoothstep(0, 0.05)
old    = age.smoothstep(0.1, 1.1)
near   = age.smoothstep(-3.2, 0.2) * 0.75 + 0.12 * cloud(big * 0.2, 29, 3)                   # the closer to its rim the more single specks, a few everywhere
prick  = worley3d(p, scale=1.8 / chip, seed=s + 27)
speck  = worley3d(p, scale=4.5 / chip, seed=s + 30)
pins   = max((1 - (prick.f1 + (fine - 0.5) * 0.15).smoothstep(0.08, 0.22)) * (near - prick.id).smoothstep(0, 0.12), (1 - speck.f1.smoothstep(0.12, 0.30)) * (near * 1.25 - speck.id).smoothstep(0, 0.12)) * rust.smoothstep(0, 0.1)
blush  = age.smoothstep(-2.6, 0.1) * rust.smoothstep(0, 0.1) * (0.35 + 0.65 * fine)          # the metal round it goes brown and dull
# old rust is a crust in thin plates; where a plate has broken off lies a fresh, lower place
plate  = worley3d(vec3(P.x + (cloud(chip * 1.1, 3, 5, 0.6) - 0.5) * chip * 1.5, P.y + (cloud(chip * 1.1, 4, 5, 0.6) - 0.5) * chip * 1.5, P.z + (cloud(chip * 1.1, 5, 5, 0.6) - 0.5) * chip * 1.5), scale=0.95 / chip, seed=s + 28)
crust  = old * (0.25 + 0.75 * rust)
off    = (plate.id - 1.0 + 0.24 * crust + 0.25 * (cloud(chip * 0.8, 31, 5, 0.65) - 0.5)).smoothstep(0, 0.05) * crust.smoothstep(0.1, 0.4)
lumps  = worley3d(vec3(P.x + (cloud(chip * 0.7, 32, 4) - 0.5) * chip * 0.6, P.y + (cloud(chip * 0.7, 33, 4) - 0.5) * chip * 0.6, P.z + (cloud(chip * 0.7, 34, 4) - 0.5) * chip * 0.6), scale=1.3 / chip, seed=s + 35)
heap   = (1 - lumps.f1.smoothstep(0.08, 0.60)) * (0.35 + 0.65 * lumps.id) * (0.4 + 0.6 * cloud(chip * 2.5, 36, 4, 0.6))      # rust takes up more room than steel: the crust swells into lumps
lip    = plate.edge.smoothstep(0.0, 0.10)
grit   = fbm3d(p, scale=3200, octaves=2, gain=0.9, seed=s + 60).levels(0.25, 0.75)           # single grains, 0.1 to 0.3 mm
grain  = clamp(0.5 + 0.9 * (cloud(0.0011, 42, 4, 0.95) - 0.5) + 0.7 * (grit - 0.5), 0, 1)
mottle = clamp(0.5 + 1.2 * (cloud(chip * 0.9, 41, 7, 0.88) - 0.5) + 0.35 * (grain - 0.5), 0, 1)       # straw to dark brown, at every size from 3 mm down
pit    = (1 - worley3d(p, scale=2.6 / chip, seed=s + 44).f1.smoothstep(0.05, 0.28)) * cloud(chip * 4, 45, 5, 0.7).smoothstep(0.40, 0.75)
young  = mix("#6e381c", "#b4743c", mottle)
aged   = mix(mix("#3a2925", "#78594c", mottle), "#8a7b76", (cloud(chip * 3, 46, 6, 0.75) - 0.45).smoothstep(0, 0.4) * 0.55)      # a grey brown crust; orange only at its rim and where a plate has broken off
ferric = mix(mix(young, aged, clamp(old * (1 - 0.8 * off) + 0.25 * (mottle - 0.5), 0, 1)), "#24140f", pit * 0.75) * (0.75 + 0.5 * grain) * mix(color(1, 1, 1), color(0.72, 0.50, 0.42), off * old) * (0.82 + 0.30 * heap)
rise   = 0.00004 + crust * (0.00016 * (1 - off) + 0.00004 * lip + 0.00034 * heap * (1 - 0.6 * off)) + 0.00005 * mottle - 0.00010 * pit

tone   = base.albedo * (1 - 0.35 * skin) * (1 + 0.25 * bright) * (1 + 0.10 * uneven * (cloud(big * 0.3, 14, 5, 0.6) - 0.5))
gloss  = clamp(base.roughness + 0.15 * skin - 0.10 * bright + 0.18 * hair + 0.10 * uneven * (film - 0.5) + 0.05 * drops + 0.30 * blush, 0.08, 1)
coat   = clamp((1 - bright * worn) * (1 - cut) * (1 - hair * 0.5) * (1 - grime) * (1 - haze * 0.6) * (1 - settle) * (1 - blush), 0, 1)

material(base=surface(albedo=mix(tone * (1 + 0.2 * hair - 0.08 * drops), tone * color(0.50, 0.33, 0.22), blush * 0.8), roughness=gloss, metallic=base.metallic, height=base.height), layers=[
    layer("cuts", surface(albedo=clamp(base.albedo * 1.2, 0, 0.95), roughness=clamp(base.roughness - 0.05, 0.1, 1), metallic=base.metallic), mask=cut.smoothstep(0.35, 0.6), height=subtract(depth=0.00006)),
    layer("pins", surface(albedo=mix("#4a2415", "#a8622f", mottle), roughness=0.9, metallic=0), mask=pins, height=add(thickness=0.00003)),
    layer("rust", surface(albedo=ferric, roughness=clamp(0.90 + 0.14 * (grain - 0.5) - 0.08 * crust * (1 - off), 0.05, 1), metallic=0), mask=red, height=add(thickness=rise)),
    layer("haze", surface(albedo=mix("#2a2118", "#4a3c2b", fine), roughness=0.7, metallic=0), mask=haze * (1 - 0.6 * red), height=keep()),
    layer("grime", surface(albedo=mix("#1d1812", "#3a3126", fine), roughness=0.86, metallic=0), mask=grime * (1 - 0.5 * red), height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.6, height=keep()),
])
