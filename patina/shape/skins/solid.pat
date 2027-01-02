# Something that is the same all through, such as plastic, rubber, wood or stone: scuffed and nicked where it gets knocked, dull where it was smooth, dirty, dusty.
# The lines up to "how it is made" are filled in by m.stuff(..., worn=, dirt=, dust=, rust=). Lengths in metres.
base  = surface(albedo="#3a3a3c", roughness=0.45, metallic=0, height=0)     # what it looked like when it was new
worn  = 0.5
dirt  = 0.4
dust  = 0.3
rust  = 0.0
chip  = 0.004                                                       # how wide a typical nick is
big   = 0.5                                                         # how large the whole thing is
light = 0.05                                                        # how light its colour is, 0 to 1: the sun yellows a light one
s     = 0                                                           # another number: the same wear in other places
uneven = 1.0                                                        # how much tone and gloss vary where nothing has happened yet: 0 not at all, as straight from the factory

# ------------------------------------------------------------ how it is made
p = thing.position
n = thing.normal_ws
P = split_vec3(p)
wall = 1 - abs(n.z).smoothstep(0.5, 0.85)

def cloud(size, k, octaves=5, gain=0.5):                            # patches about as large as size, 0 to 1
    return fbm3d(p, scale=0.6 / size, octaves=octaves, gain=gain, seed=s + k).levels(0.28, 0.72)

fine   = cloud(chip * 0.7, 12, 6, 0.68)
film   = cloud(big * 0.14, 11, 6, 0.6)

# 1. the sun: what lies open to it goes pale and dry, a light colour also yellow; what sits below an edge or a cover keeps its colour
sun    = (0.55 * thing.ao.smoothstep(0.45, 1) + 0.45 * thing.sky) * worn * (0.85 + 0.3 * cloud(big * 0.4, 14, 3))
pale   = clamp((light - 0.10) / 0.35, 0, 1)
aged   = base.albedo * mix(color(1, 1, 1), color(0.98, 0.86, 0.60), clamp(sun * pale, 0, 1) * 0.55)
tone   = mix(aged, "#a8a49b", clamp(sun * (1 - pale), 0, 1) * 0.16) * (1 + 0.10 * uneven * (cloud(big * 0.3, 15, 5, 0.6) - 0.5))

# 2. knocks: edges and what sticks out, in runs with clean stretches between them. Many small ones make a scuff, a hard one takes a bite out
out    = max(thing.edges, 0.68 * thing.corners.smoothstep(0.15, 0.95))
runs   = 0.65 * cloud(chip * 11, 1, 4, 0.55) + 0.45 * cloud(big * 0.22, 17, 2)
torn   = cloud(chip * 0.7, 2, 6, 0.62) - 0.5
scuff  = (out * (0.55 + 0.8 * runs) + (torn * 0.35 + (fine - 0.5) * 0.25) * (0.3 + 0.7 * out) - (0.88 - 0.7 * worn)).smoothstep(0, 0.45) * worn.smoothstep(0, 0.05)
cells  = worley3d(p, scale=0.8 / chip, seed=s + 6)
nick   = (out * (0.25 + 0.95 * runs) + (cells.id - 0.5) * 0.5 + torn * 0.5 - (1.32 - 0.74 * worn)).smoothstep(0, 0.05) * worn.smoothstep(0, 0.05)
open_  = (1 - thing.hollows.smoothstep(0.05, 0.4)) * thing.ao.smoothstep(0.25, 0.6)
hand   = min(big, 3)                                                # scratches are made by hands, tools and gravel: on a house they are as long as on a car
hair   = scratches3d(p, n, density=clamp(260 / (hand * hand), 60, 6000) * worn, length=(hand * 0.015, hand * 0.09), width=clamp(hand * 0.0008, 0.00015, 0.0006), spread=180, bundle_size=5, bundle_width=chip, seed=s + 9) * open_
cut    = scratches3d(p, n, density=clamp(50 / (hand * hand), 12, 1000) * worn * worn, length=(hand * 0.02, hand * 0.10), width=clamp(hand * 0.0012, 0.0003, 0.001), depth=(0.4, 1), spread=180, bundle_size=2, bundle_width=chip * 0.6, seed=s + 10) * open_

# 3. dirt is a layer with a thickness: it gathers in hollows and dark corners, water takes some of it down the walls in lanes, hands and cloths wipe it off what is open
lane   = fbm3d(vec3(P.x, P.y, P.z * 0.010), scale=0.32 / chip, octaves=3, gain=0.5, seed=s + 80).levels(0.30, 0.70)
thread = fbm3d(vec3(P.x, P.y, P.z * 0.012), scale=1.5 / chip, octaves=3, gain=0.6, seed=s + 81).levels(0.30, 0.70)
runs_  = thing.drips.smoothstep(0.0, 0.9) * lane.smoothstep(0.40, 0.95) * (0.45 + 0.55 * thread) * wall
hold   = max(thing.hollows, (1 - thing.ao).smoothstep(0.02, 0.75) * 0.85)                   # how well a place keeps it
smear  = cloud(chip * 14, 27, 6, 0.6) * (0.4 + 0.6 * fbm3d(vec3(P.x + P.z * 0.35, P.y, P.z * 0.25), scale=1.1 / chip, octaves=4, gain=0.6, seed=s + 82).levels(0.3, 0.7))      # what a cloth left behind
lies   = hold * hold * (0.55 + 0.75 * cloud(chip * 3.5, 26, 5, 0.62)) + runs_ * 0.45 + (0.22 * smear + 0.08 * film) * (1 - 0.7 * out)
thick  = clamp(lies * (0.75 + 0.5 * fine) * (0.3 + 1.3 * dirt) * (1 - 0.8 * scuff), 0, 1) * dirt.smoothstep(0, 0.1)
cake   = (thick + (fine - 0.5) * 0.18 - 0.70).smoothstep(0, 0.40) * 0.8 * hold.smoothstep(0.5, 0.9)              # so much of it that nothing shows through
# dust, last: it falls on all of it (shared/dust.pat)
dust_at    = p
dust_dir   = n
dust_sky   = thing.sky
dust_foot  = thing.edge_concave
dust_touch = clamp(thing.edges.smoothstep(0.25, 0.80) * (0.45 + 0.55 * runs) + 0.4 * worn * thing.corners.smoothstep(0.3, 1.0), 0, 1)
dust_much  = dust
dust_big   = big
dust_seed  = s
use("shared/dust.pat")
settle = dust_lies
stay   = dirt * (cut * 0.7 + nick * 0.4)                             # and in every scratch some is left

# 4. colour and gloss, last
chalk  = mix(mix(tone, "#c9c4b8", 0.20), "#55504a", pale * 0.25)    # knocked plastic, dry rubber, bruised wood: a dark one goes paler, a light one greyer
rubbed = clamp(scuff * 0.55 + hair * 0.35, 0, 1)
seen_  = mix(tone, chalk, rubbed) * mix(color(1, 1, 1), color(0.42, 0.34, 0.25), clamp(thick * 0.95 + stay * 0.5, 0, 1))
gloss  = clamp(base.roughness + 0.10 * uneven * (film - 0.5) + (0.88 - base.roughness) * clamp(0.12 * worn + 0.25 * sun + 0.40 * hair + 0.65 * scuff + 0.7 * thick, 0, 1), 0.05, 1)
coat   = clamp((1 - scuff) * (1 - nick) * (1 - cut) * (1 - hair * 0.5) * (1 - thick) * (1 - settle), 0, 1)

material(base=surface(albedo=seen_, roughness=gloss, metallic=base.metallic, height=base.height), layers=[
    layer("nicks", surface(albedo=chalk * (0.75 + 0.4 * fine) * (1 - 0.35 * dirt), roughness=0.85), mask=nick * 0.85, height=subtract(depth=0.00015)),
    layer("cuts", surface(albedo=chalk * (1 - 0.45 * dirt), roughness=0.8), mask=cut.smoothstep(0.35, 0.6), height=subtract(depth=0.00008)),
    layer("grime", surface(albedo=mix("#1f1a14", "#3b3227", fine), roughness=0.88, metallic=0), mask=cake, height=add(thickness=0.00006)),
    layer("dust", surface(albedo=dust_colour, roughness=0.97, metallic=0), mask=settle, height=keep()),
])
