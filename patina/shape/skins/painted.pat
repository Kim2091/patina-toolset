# Paint on metal: chipped where this shape gets knocked, flaking and lifted where the steel below rusts, scratched, dirty
# where nobody wipes, dusty where dust can lie. The maps of the shape (edges, hollows, ambient occlusion, sky) say where; noise only breaks up the outline. Built from below: metal, rust, primer, paint, each with a thickness.
# The lines up to "how it is made" are filled in by m.stuff(..., worn=, dirt=, dust=, rust=). Lengths in metres.
base  = surface(albedo="#7c1f1a", roughness=0.36, metallic=0, height=0)     # the paint when it was new
under = surface(albedo="#77767a", roughness=0.42, metallic=1)       # what a deep chip shows
worn  = 0.5
dirt  = 0.4
dust  = 0.3
rust  = 0.0
chip  = 0.004                                                       # how wide a typical chip is
big   = 0.5                                                         # how large the whole thing is
s     = 0                                                           # another number: the same wear in other places
# five more to turn by hand
flake = 1.0                                                         # how large the pieces are that the paint breaks into: 0.5 small scales, 2 large plates
curl  = 1.0                                                         # how far they stand up: 0 flat, 2 rolled up
craze = 0.5                                                         # hairline cracks in paint that still holds, as in old enamel: 0 none, 1 all over
scratch = 1.0                                                       # how many scratches, fine and deep: 0 none, 3 a tool box that is thrown about
uneven = 1.0                                                        # how much tone and gloss vary where nothing has happened yet: 0 not at all, as straight from the factory

# ------------------------------------------------------------ how it is made
p = thing.position
n = thing.normal_ws
P = split_vec3(p)
wall = 1 - abs(n.z).smoothstep(0.5, 0.85)

def cloud(size, k, octaves=5, gain=0.5):                            # patches about as large as size, 0 to 1
    return fbm3d(p, scale=0.6 / size, octaves=octaves, gain=gain, seed=s + k).levels(0.28, 0.72)

# where it gets knocked: edges and what sticks out, in runs, with clean stretches between them
rim    = 1 - (thing.edge_convex + (cloud(0.003, 61, 5, 0.7) - 0.5) * 0.0022).smoothstep(0.0003, 0.0022)     # the edge itself, about 1 mm wide and ragged
out    = max(max(rim, 0.55 * thing.edges), 0.6 * thing.corners.smoothstep(0.15, 0.95))
runs   = 0.65 * cloud(chip * 11, 1, 4, 0.55) + 0.45 * cloud(big * 0.22, 17, 2)
knock  = out * (runs.smoothstep(0.25, 0.85) * 1.15 + 0.12)

# chips are bites with a torn outline: cells of different sizes, bent by a fine noise
torn   = cloud(chip * 0.7, 2, 6, 0.62) - 0.5
bent   = vec3(P.x + (cloud(chip * 1.1, 3, 5, 0.6) - 0.5) * chip * 1.5, P.y + (cloud(chip * 1.1, 4, 5, 0.6) - 0.5) * chip * 1.5, P.z + (cloud(chip * 1.1, 5, 5, 0.6) - 0.5) * chip * 1.5)
c0     = worley3d(bent, scale=0.25 / chip, seed=s + 15)
c1     = worley3d(bent, scale=0.7 / chip, seed=s + 6)
c2     = worley3d(bent, scale=1.9 / chip, seed=s + 7)
bite   = (c0.id - 0.5) * 0.42 + (c1.id - 0.5) * 0.34 + (c2.id - 0.5) * 0.18 + torn * 0.40
stray  = c1.id.smoothstep(0.88, 0.92) * cloud(big * 0.18, 8, 3).smoothstep(0.45, 0.8)                                   # single nicks on open faces
field  = knock + bite * (0.22 + 0.55 * out) + stray * 0.42 * worn - (1.10 - 0.86 * worn)
deep   = field.smoothstep(-0.01, 0.03) * worn.smoothstep(0, 0.03)    # down to the metal
thin   = field.smoothstep(-0.09, -0.055) * worn.smoothstep(0, 0.03) # down to the primer: a border round every chip
rub    = (out * (0.35 + 0.75 * runs) + torn * 0.3 - (0.9 - 0.7 * worn)).smoothstep(0, 0.45)                             # paint worn thin and dull by hands

# scratches: many hairlines in the gloss, few that go through; none in the hollows
open_  = (1 - thing.hollows.smoothstep(0.05, 0.4)) * thing.ao.smoothstep(0.25, 0.6)
hand   = min(big, 3)                                                # scratches are made by hands, tools and gravel: on a house they are as long as on a car
hair   = scratches3d(p, n, density=clamp(100 / (hand * hand), 28, 2800) * worn * scratch, length=(hand * 0.015, hand * 0.10), width=clamp(hand * 0.0009, 0.0002, 0.0007), spread=180, bundle_size=4, bundle_width=chip, seed=s + 9) * open_
cut    = scratches3d(p, n, density=clamp(40 / (hand * hand), 10, 1000) * worn * worn * scratch, length=(hand * 0.02, hand * 0.12), width=clamp(hand * 0.0016, 0.0004, 0.0012), depth=(0.4, 1), spread=180, bundle_size=2, bundle_width=chip * 0.6, seed=s + 10) * open_

# dirt: a greasy film in patches, a crust in hollows and dark corners, runs below them down the walls
film   = cloud(big * 0.14, 11, 6, 0.6)
fine   = cloud(chip * 0.7, 12, 6, 0.68)
streak = fbm3d(vec3(P.x, P.y, P.z * 0.03), scale=1.6 / chip, octaves=5, gain=0.65, seed=s + 13).levels(0.32, 0.68) * wall
lane   = fbm3d(vec3(P.x, P.y, P.z * 0.012), scale=0.32 / chip, octaves=2, gain=0.5, seed=s + 80).levels(0.30, 0.70) * 0.8 + 0.2 * fbm3d(vec3(P.x, P.y, P.z * 0.02), scale=1.3 / chip, octaves=3, gain=0.6, seed=s + 81).levels(0.3, 0.7)
runs_  = (thing.drips - 0.95 + 1.15 * lane.smoothstep(0.35, 0.95)).smoothstep(0.0, 0.75) * (0.55 + 0.45 * streak) * wall * (1 - thing.hollows.smoothstep(0.05, 0.4)) * thing.drips.smoothstep(0, 0.1)     # below something that holds water: few, each of another strength, ending at another height
seat   = (max(thing.hollows, (1 - thing.ao) * 0.75) + (cloud(chip * 3, 26, 5, 0.6) - 0.5) * 0.7 + (fine - 0.5) * 0.3).smoothstep(0.35, 1.05)      # with a ragged border, thick here and thin there
place  = clamp(seat + runs_, 0, 1)                                    # hollows, dark corners and the runs below them: dirt has a cause, an open face has next to none
grime  = (seat * (0.55 + 0.6 * film) + runs_ * 0.55 + ((film - 0.5) * 0.5 + (streak - 0.35) * 0.35 * film + (fine - 0.5) * 0.5 + (cloud(chip * 4, 25, 5, 0.6) - 0.5) * 0.5) * (0.15 + 0.85 * place) + dirt * 0.9 - 0.70).smoothstep(0.0, 0.55) * dirt.smoothstep(0, 0.15) * (0.45 + 0.4 * seat) * (0.2 + 0.8 * place)
haze   = clamp(film * 0.5 + seat * 0.5 + runs_ * 0.6 + thing.drips * 0.15, 0, 1) * dirt * 0.45                          # thin and brown, the colour below still shows
settle = (thing.sky * (0.75 + 0.5 * film) + thing.hollows * thing.sky * 0.6 + (fine - 0.5) * 0.18 - (0.95 - 0.75 * dust)).smoothstep(0, 0.6) * dust.smoothstep(0, 0.1)

# ---- rust: it starts at edges, seams and round bolts, spreads under the paint and lifts it off in flakes
patch  = cloud(big * 0.30, 31, 4)
joint  = 1 - (thing.edge_concave + (cloud(0.004, 62, 5, 0.7) - 0.5) * 0.004).smoothstep(0.0002, 0.0035)      # where water sits: round bolts, along seams
reach  = chip * (0.6 + 5 * rust) * (0.15 + 1.7 * cloud(chip * 9, 72, 4))                                       # how far it has crept in from there
creep  = max(1 - clamp((thing.edge_convex + (cloud(chip * 2.5, 70, 5, 0.6) - 0.5) * chip * 3) / reach, 0, 1), (thing.edges + (cloud(chip * 2.5, 70, 5, 0.6) - 0.5) * 0.5).smoothstep(0.15, 0.75) * (0.5 + 0.7 * cloud(chip * 11, 73, 4)))     # the second for wide roundings
seep   = 1 - clamp((thing.edge_concave + (cloud(chip * 2.5, 71, 5, 0.6) - 0.5) * chip * 2) / (reach * 0.7), 0, 1)
wound  = max(cut.smoothstep(0.35, 0.6) * 0.8, stray * worn * 0.75)          # on an open face it needs a deep scratch or a nick
nest   = max(max(max(rim, 0.85 * creep), thing.corners * 0.45), max(max(joint, 0.85 * seep), wound))
rot    = nest * (0.22 + 0.62 * cloud(chip * 14, 33, 4) + 0.35 * cloud(chip * 6, 34, 5, 0.6) + 0.15 * patch) * 1.05
# what happens to the film is worked out on the shape itself, in its order (patina/mesh/pieces.py): rust creeps below it from edges, joints and points, it cracks into pieces, pieces without hold fall off, the rest curls up
snap   = vec3(P.x + (cloud(chip * 1.6, 47, 4, 0.55) - 0.5) * chip * 0.9, P.y + (cloud(chip * 1.6, 48, 4, 0.55) - 0.5) * chip * 0.9, P.z + (cloud(chip * 1.6, 49, 4, 0.55) - 0.5) * chip * 0.9)
f2     = worley3d(snap, scale=1.7 / chip, seed=s + 37)
behind = thing.film_front / chip                                     # how far the rust has got below the paint, in chips: below 0 it is still sound
lift   = clamp(behind * 0.07, -1, 1)
loose  = behind.smoothstep(-0.65, 0.45) * rust.smoothstep(0, 0.05)   # nothing holds the film here any more
hold   = 1 - (behind + 0.30 * (cloud(chip * 1.1, 121, 5, 0.65) - 0.5)).smoothstep(-0.12, -0.06)      # where the rust has not come yet, a piece that breaks off leaves its primer
gone_  = thing.film_bare * (1 - hold) * rust.smoothstep(0, 0.05)
prime_ = max(thing.film_primer, thing.film_bare * hold) * rust.smoothstep(0, 0.05)                # here only the top coat came off
rim_   = thing.film_rim                                              # metres to where the film is gone, below 0 inside a hole
inside = -rim_ / chip
dots   = worley3d(bent, scale=0.075 / chip, seed=s + 63)
pin    = (dots.f1 + (cloud(chip * 0.5, 64, 5, 0.7) - 0.5) * 0.05 - 0.035 * f2.id).smoothstep(0.012, 0.020)
pin_   = (1 - pin) * (dots.id + 0.5 * patch - 0.75).smoothstep(0, 0.05) * rust.smoothstep(0.1, 0.6)
flaked = clamp(gone_ + prime_, 0, 1)                                 # the paint is off
eaten  = gone_                                                       # the primer too
red    = max(gone_, deep * (rust * 1.3 + torn * 0.9 - 0.45).smoothstep(0, 0.3))   # bare metal that has rusted
wide   = clamp(thing.film_open * (0.35 + 1.0 * cloud(chip * 0.9, 69, 4, 0.6)), 0, 1.2)                    # a crack gapes here and is closed there
split  = (1 - clamp((thing.film_crack - 0.00002 - 0.00005 * wide) / (0.00004 + 0.00006 * wide), 0, 1)) * wide.smoothstep(0.10, 0.45) * rust.smoothstep(0, 0.05)      # cracks, 0.1 to 0.3 mm
halo   = (1 - (rim_ / chip + (cloud(chip * 1.2, 82, 6, 0.7) - 0.5) * 0.5).smoothstep(0.02, 0.42)) * rust.smoothstep(0, 0.3) * (0.25 + 0.75 * cloud(chip * 3, 83, 4))     # rust that has got into the paint beside it, more here and less there
blist  = worley3d(p, scale=0.55 / chip, seed=s + 84)
swell  = (1 - blist.f1.smoothstep(0.05, 0.05 + 0.32)) * (blist.id - 0.45).smoothstep(0, 0.3) * lift.smoothstep(-0.20, -0.06) * rust.smoothstep(0, 0.3)       # blisters round it, 1 to 3 mm
# rusty water: it starts at a ledge, a bolt, a seam or an edge that has rusted, and runs down from there. The rust at its source is known: the same noise, asked at the place where the run starts
long_  = clamp(chip * 30, 0.03, 0.4)                                 # metres
q      = thing.run_start(long_)
Q      = split_vec3(q)
weeps  = (0.22 + 0.62 * fbm3d(q, scale=0.6 / (chip * 14), octaves=4, seed=s + 33).levels(0.28, 0.72) + 0.35 * fbm3d(q, scale=0.6 / (chip * 6), octaves=4, gain=0.6, seed=s + 34).levels(0.28, 0.72) + 0.55 * thing.drips.smoothstep(0.05, 0.5) - (0.98 - 0.60 * rust)).smoothstep(-0.02, 0.30)      # water stands round every bolt and on every ledge: below those it runs for certain
thread = fbm3d(vec3(Q.x, Q.y, P.z * 0.02), scale=0.5 / chip, octaves=4, gain=0.6, seed=s + 90).levels(0.34, 0.70)      # its lanes, 2 to 6 mm wide, each of another strength
down   = thing.runs(long_)
weep   = (down * 1.25 - 0.75 + 0.85 * thread).smoothstep(0, 0.8) * weeps * rust.smoothstep(0, 0.4) * (0.75 + 0.25 * cloud(chip * 1.5, 91, 5, 0.6))      # strong at its source, thinning out, each lane ending at another height
old    = max(max(lift.smoothstep(0.03, 0.12), (field + 0.30 * (cloud(chip * 2.2, 120, 6, 0.7) - 0.5)).smoothstep(-0.02, 0.16) * deep * rust.smoothstep(0.2, 0.6)), (inside + 0.35 * (cloud(chip * 2.2, 120, 6, 0.7) - 0.5)).smoothstep(0.04, 0.34))      # young and orange beside the paint, old and dark further in

crz    = cracks3d(p + (snap - p) * 0.45, n, scale=0.95 / chip, seed=s + 130)          # crazing: in patches, and round every hole, where the film is under strain
crazed = (1 - (crz.far + (cloud(chip * 0.4, 136, 3) - 0.5) * 0.02).smoothstep(0.002, 0.019)) * (max((cloud(chip * 9, 131, 4, 0.6) + 0.55 * craze - 0.80).smoothstep(0, 0.2), (1 - (rim_ / chip).smoothstep(0.3, 1.6)) * rust.smoothstep(0, 0.3)) * (0.15 + cloud(chip * 3.5, 135, 5, 0.65).smoothstep(0.25, 0.75))) * craze.smoothstep(0, 0.3) * worn.smoothstep(0, 0.3)

# what rust looks like: nearly flat and quite dry. Many browns that run into each other, about as strong at every size down to single grains;
# dark pin pricks, orange powder in specks, thin plates of scale only where it is old
crust  = cloud(chip * 4, 41, 7, 0.80)
grit   = fbm3d(p, scale=3200, octaves=2, gain=0.9, seed=s + 60).levels(0.25, 0.75)      # single grains, 0.1 to 0.3 mm
grain  = clamp(0.5 + 0.9 * (cloud(0.0011, 42, 4, 0.95) - 0.5) + 0.7 * (grit - 0.5), 0, 1)
dustr  = cloud(chip * 7, 43, 8, 0.78)
grey   = cloud(chip * 11, 47, 7, 0.75)
pit    = (1 - worley3d(bent, scale=3.4 / chip, seed=s + 44).f1.smoothstep(0.04, 0.30)) * cloud(chip * 4, 45, 5, 0.7).smoothstep(0.42, 0.75)
flecks = (cloud(chip * 0.8, 50, 5, 0.85) + (dustr - 0.5) * 0.9).smoothstep(0.58, 0.88)
scale_ = (crust + old * 0.3 + (grain - 0.5) * 0.35).smoothstep(0.62, 1.0)
pepper = 1 - (worley3d(p, scale=950, seed=s + 66).f1 + (grit - 0.5) * 0.25).smoothstep(0.14, 0.34)       # dark spots, about 0.5 mm, close together
pepper = max(pepper, (1 - (worley3d(p, scale=420, seed=s + 67).f1 + (grit - 0.5) * 0.2).smoothstep(0.12, 0.30)) * crust.smoothstep(0.3, 0.7))
mottle = clamp(0.5 + 1.2 * (cloud(chip * 0.9, 94, 7, 0.88) - 0.5) + 0.35 * (grain - 0.5), 0, 1)       # straw to dark brown, at every size from 3 mm down
ochre  = mix(mix("#8a5630", "#c98d4a", mottle), mix("#5f3420", "#a36a3c", mottle), clamp(crust * 0.9 + 0.35 * old, 0, 1))
deep_  = mix(mix("#3a2320", "#644036", grain), "#6d5a55", grey.smoothstep(0.5, 0.95) * 0.45)            # old rust in the middle of a hole
vein   = (1 - (thing.film_crack / chip + (cloud(chip * 0.8, 95, 4, 0.7) - 0.5) * 0.10).smoothstep(0.01, 0.09)) * cloud(chip * 6, 96, 3).smoothstep(0.62, 0.85) * 0.8      # where a crack let the water in it is still wet and orange
ferric = mix(mix(ochre, deep_, clamp(old * 1.0 + scale_ * 0.4 - flecks * 0.25 - 0.8 * vein, 0, 1)), "#2b1711", pepper * (0.15 + 0.75 * cloud(chip * 2.5, 93, 4, 0.6).smoothstep(0.35, 0.75))) * (0.65 + 0.70 * grain) * (1 - 0.5 * pit)
# old rust grows in thin plates; each has its own brown, and between them it is dark
plates = worley3d(bent, scale=1.1 / chip, seed=s + 110)
scaly  = cloud(chip * 3, 111, 5, 0.7).smoothstep(0.35, 0.7) * old
gap_   = 1 - (plates.f2 - plates.f1 + (grit - 0.5) * 0.12).smoothstep(0.02, 0.16)
ferric = mix(ferric, mix(mix("#332220", "#6b4438", plates.id), "#8f5a38", (cloud(chip * 1.3, 112, 6, 0.8) - 0.60).smoothstep(0, 0.3)) * (0.6 + 0.8 * grain), scaly * 0.55)
ferric = mix(ferric, "#1f100b", gap_ * scaly * 0.6)
bumps  = 0.00005 * crust + 0.000035 * grain + 0.00005 * scale_ - 0.00014 * pit + 0.00004 * pepper + scaly * (0.00016 * plates.id + 0.00009 * (1 - plates.f1) - 0.00014 * gap_)
lumps  = worley3d(bent, scale=0.5 / chip, seed=s + 132)              # rust takes up more room than steel: old rust swells into lumps
heap   = (1 - lumps.f1.smoothstep(0.1, 0.55)) * lumps.id * cloud(chip * 3, 133, 4, 0.6).smoothstep(0.35, 0.75) * old
ring   = (1 - (dots.f1 + (cloud(chip * 1.5, 65, 6, 0.75) - 0.5) * 0.07).smoothstep(0.015, 0.11)) * (dots.id + 0.5 * patch - 0.75).smoothstep(0, 0.05) * rust.smoothstep(0.1, 0.6)
bleed  = 0.8 * ring * (0.3 + 0.7 * grain) + (rot + 0.25 * (cloud(chip * 5, 46, 5, 0.6) - 0.5) - (0.84 - 0.60 * rust)).smoothstep(0, 0.35) * rust.smoothstep(0, 0.1) * (0.2 + 0.6 * dustr)   # brown shining through the paint

faded  = (0.08 + 0.22 * thing.sky) * worn * (0.4 + 1.2 * cloud(big * 0.22, 101, 6, 0.65))                                     # bleached by the sun, most from above, and in patches
peel_  = cloud(clamp(chip * 0.5, 0.0012, 0.003), 51, 3)               # the orange peel of a sprayed coat
speck  = (1 - worley3d(p, scale=1.1 / chip, seed=s + 52).f1.smoothstep(0.03, 0.13)) * (cloud(chip * 8, 53, 4) - 0.35).smoothstep(0, 0.4) * clamp(worn + dirt, 0, 1)      # fly specks and pin holes
chalk  = (cloud(big * 0.16, 54, 9, 0.80) + 0.25 * (grain - 0.5)).smoothstep(0.30, 0.80) * worn * (0.25 + 0.75 * thing.sky)     # the sun makes it, from above
rubbed = (cloud(big * 0.10, 56, 9, 0.82) + 0.5 * rub + 0.6 * loose - 0.30).smoothstep(0.25, 0.62) * worn      # polished and worn thin: the ground coat shines through
fuzz   = scratches3d(p, n, density=clamp(260 / (hand * hand), 60, 6000) * worn * scratch, length=(chip * 1.0, chip * 9), width=clamp(chip * 0.05, 0.00012, 0.0004), spread=180, bundle_size=6, bundle_width=chip * 1.5, seed=s + 57) * open_
mott   = cloud(chip * 5, 58, 8, 0.85)       # gloss gone in patches
paint  = mix(base.albedo, "#a8a49b", faded) * (1 + 0.20 * uneven * (cloud(big * 0.3, 14, 5, 0.6) - 0.5)) * (1 + 0.15 * rub)
gloss  = base.roughness + uneven * (0.14 * (film - 0.5) + 0.22 * (mott - 0.5) + 0.10 * (grain - 0.5)) + 0.25 * hair + 0.2 * rub * worn + 0.08 * worn + 0.42 * chalk + 0.22 * rubbed + 0.25 * fuzz + 0.2 * speck
film_  = max(0.0001 + base.height + uneven * (0.000025 * peel_ + 0.000008 * grain) - 0.00004 * speck, 0)      # the film of paint itself, metres. Not as the height of its surface: add() multiplies the thickness by that
coat   = clamp((1 - thin) * (1 - loose * 0.8) * (1 - bleed) * (1 - rub * 0.6) * (1 - cut) * (1 - hair * 0.5) * (1 - grime) * (1 - haze * 0.6) * (1 - settle), 0, 1)

torn_  = max(field.smoothstep(-0.13, -0.09) * worn.smoothstep(0, 0.03), (1 - rim_.smoothstep(0.00004, 0.00022)) * cloud(chip * 0.6, 92, 3).smoothstep(0.35, 0.7) * rust.smoothstep(0, 0.05))   # the pale broken edge of the film, here and there
bare   = mix(under.albedo * (0.6 + 0.4 * fine), mix("#3a2f27", "#6a5443", fine), (cloud(chip * 1.6, 16, 5, 0.6) - 0.35 * thing.edges + 0.1).smoothstep(0.35, 0.8) * 0.6)

material(base=surface(albedo=mix(bare, ferric, red), roughness=clamp(mix(under.roughness + 0.12 + 0.2 * (fine - 0.3), 0.90 + 0.16 * (grain - 0.5) - 0.12 * scale_ + 0.1 * flecks, red), 0.05, 1), metallic=under.metallic * (1 - red), height=(1.5 * bumps + 0.00030 * heap) * red), layers=[
    layer("primer", surface(albedo=mix(mix(mix("#4d4841", "#8b8579", crust), "#6b4128", (0.55 * rust + 0.6 * lift.smoothstep(0, 0.12) + (dustr - 0.5) * 1.3 - 0.20).smoothstep(0, 0.7) * rust.smoothstep(0, 0.2)), "#2a211a", pepper * 0.35 * crust + 0.35 * flecks * dirt) * (0.70 + 0.55 * grain), roughness=0.82 + 0.16 * (grain - 0.5), metallic=0), mask=(1 - deep) * (1 - eaten), height=add(thickness=0.00006 + 0.0001 * rust)),
    layer("paint", surface(albedo=mix(mix(mix(mix(paint, mix(base.albedo, "#8a8378", 0.55), rubbed * 0.45), "#b9bfb6", chalk * 0.14), "#3b2f24", speck * 0.55), "#cfc9bd", clamp(hair * 0.30 + fuzz * 0.24, 0, 1)) * (1 + uneven * (0.18 * mott + 0.14 * grain - 0.16)), roughness=clamp(gloss + 0.22 * loose + 0.06 * uneven * (grain - 0.5), 0.02, 1), metallic=base.metallic), mask=(1 - thin) * (1 - flaked), height=add(thickness=film_ + thing.film_lift * rust.smoothstep(0, 0.05) + chip * (0.012 * rust + 0.03 * loose * cloud(chip * 1.8, 68, 4, 0.55) + 0.06 * swell))),
    layer("torn", surface(albedo=mix(base.albedo, "#d6d2c6", 0.5), roughness=0.78), mask=torn_ * (1 - thin) * (1 - flaked) * 0.45, height=keep()),
    layer("cracks", surface(albedo=mix("#2a1810", "#5a3018", fine), roughness=0.9, metallic=0), mask=split * (1 - flaked) * (1 - thin) * 0.85, height=subtract(depth=0.00022)),
    layer("craze", surface(albedo=mix("#2c2a1c", "#4a3a22", fine), roughness=0.9, metallic=0), mask=crazed * (1 - flaked) * (1 - thin) * 0.70, height=subtract(depth=0.00006)),
    layer("halo", surface(albedo=mix(mix(base.albedo, "#8c7a4a", 0.62), "#8a5a30", (dustr - 0.3) * halo) * (0.85 + 0.3 * grain), roughness=0.72), mask=halo * (1 - flaked) * (1 - thin) * 0.70, height=keep()),
    layer("bleed", surface(albedo=mix("#6e4a22", "#a07a3c", dustr), roughness=0.75, metallic=0), mask=bleed * (1 - red) * 0.75, height=keep()),
    layer("cuts", surface(albedo=under.albedo * 0.8, roughness=0.5, metallic=under.metallic), mask=cut.smoothstep(0.35, 0.6) * (1 - red), height=subtract(depth=0.00006)),
    layer("haze", surface(albedo=mix("#2a2118", "#4a3c2b", fine), roughness=0.7, metallic=0), mask=haze * (1 - 0.6 * red), height=keep()),
    layer("weep", surface(albedo=mix("#6b4a28", "#96703f", dustr), roughness=0.78, metallic=0), mask=clamp(weep * 1.25, 0, 1) * (1 - flaked) * clamp(0.25 + 1.2 * (cloud(chip * 0.7, 137, 6, 0.8) - 0.25) + 0.5 * (grain - 0.5), 0, 1) * 0.85, height=keep()),
    layer("grime", surface(albedo=mix("#1d1812", "#3a3126", fine), roughness=0.86, metallic=0), mask=grime * (1 - 0.5 * red), height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.65, height=keep()),
])
