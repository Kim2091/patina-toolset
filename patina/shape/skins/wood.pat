# Solid wood, drawn as what it is: a log with rings round its pith, fibres and knots, out of which each piece was sawn. So the faces show stripes and arches, the ends show rings, and no two boards are the same.
# The sun greys it, soft early wood wears deeper than late wood, it splits along the grain, hands polish what sticks out, water darkens the ends. The lines up to "how it is made" are filled in by
# m.stuff(..., wood=True, worn=, dirt=, dust=). Lengths in metres.
base  = surface(albedo="#8a5f3a", roughness=0.55, metallic=0, height=0)     # its colour when it was new
worn  = 0.5
dirt  = 0.4
dust  = 0.3
rust  = 0.0
chip  = 0.004                                                       # how wide a typical nick is
big   = 0.5                                                         # how large the whole thing is
s     = 0                                                           # another number: the same wear in other places
rings_ = 0.0028                                                     # how thick a year's growth is: 0.001 slow and tight, 0.005 fast pine
knots  = 0.5                                                        # 0 clear wood, 1 full of knots
pores  = 0.5                                                        # 0 pine, 1 open grained oak or walnut

# ------------------------------------------------------------ how it is made
p = thing.position
n = thing.normal_ws
P = split_vec3(p)
wall = 1 - abs(n.z).smoothstep(0.5, 0.85)
G = split_vec3(thing.grain)                                         # metres from the pith (x, y) and along the grain (z)
end = thing.grain_end.smoothstep(0.45, 0.85)                        # 1 where the fibres are cut across

def cloud(size, k, octaves=5, gain=0.5):                            # patches about as large as size, 0 to 1
    return fbm3d(p, scale=0.6 / size, octaves=octaves, gain=gain, seed=s + k).levels(0.28, 0.72)

def along(across, long, k, octaves=4, gain=0.55):                   # the same in the wood: so wide across the grain and so long along it
    return fbm3d(vec3(G.x, G.y, G.z * (across / long)), scale=0.6 / across, octaves=octaves, gain=gain, seed=s + k).levels(0.28, 0.72)

# 1. the tree: rings that are not quite round, narrow in dry years, pushed aside by branches
far    = pow(G.x * G.x + G.y * G.y, 0.5) + 0.00001
kn     = worley3d(vec3(G.x / far * 0.05, G.y / far * 0.05, G.z * 0.45), scale=9, seed=s + 200)        # branches grow out of the pith, so they are cones
has    = (kn.id - 1 + 0.55 * knots).smoothstep(0, 0.02)
push   = (1 - kn.f1.smoothstep(0.04, 0.42)) * has
radius = far + (along(0.05, 0.5, 201, 2) - 0.5) * 0.016 + (along(0.012, 0.16, 202, 2) - 0.5) * 0.0032 + push * push * 0.011
year   = radius / rings_ + 1.6 * (fbm3d(vec3(radius, 0.37, 0.11), scale=55, octaves=3, seed=s + 203).levels(0.28, 0.72) - 0.5)
t      = fract(year)
late   = t.smoothstep(0.25, 0.90) * (1 - t.smoothstep(0.93, 1.0))   # early wood is pale and soft, late wood dark and hard, and ends abruptly
strong = 0.55 + 0.9 * fbm3d(vec3(radius, 0.71, 0.53), scale=90, octaves=2, seed=s + 204).levels(0.28, 0.72)              # some years show more than others
ring   = clamp(late * strong, 0, 1)
fibre  = along(0.0007, 0.050, 205, 4, 0.7)
hair   = along(0.00025, 0.012, 206, 3, 0.7)
band   = along(0.010, 0.60, 207, 4)
pore_  = worley3d(vec3(G.x, G.y, G.z * 0.045), scale=1250, seed=s + 208)
pore   = (1 - pore_.f1.smoothstep(0.10, 0.30)) * (pore_.id - 1 + 0.75 * pores).smoothstep(0, 0.1) * (1 - 0.6 * late)
heart  = kn.f1 + (cloud(0.004, 209, 4) - 0.5) * 0.03
knot   = (1 - heart.smoothstep(0.085, 0.10)) * has
kring  = fract(kn.f1 * 70 + (cloud(0.003, 210, 4) - 0.5) * 0.8)
bark   = (1 - abs(heart - 0.095).smoothstep(0.004, 0.016)) * has   # the dark line round a dead branch

# 2. weather: the sun greys what lies open to it, rain washes the soft early wood out, the drying wood splits along the grain, first at its ends
open_  = (1 - thing.hollows.smoothstep(0.05, 0.4)) * thing.ao.smoothstep(0.25, 0.6)
ridge  = 1 - 2 * abs(along(0.0011, 0.090, 215, 4, 0.62) - 0.5)       # weathered wood stands up in fine ridges, each a bundle of fibres
ridge  = mix((ridge * 0.7 + 0.3 * hair).smoothstep(0.25, 0.95), 0.40 + 0.40 * ring + 0.20 * (hair - 0.5), end)     # on an end the rings do
light_ = (0.55 * thing.ao.smoothstep(0.3, 1) + 0.55 * thing.sky) * (worn * 1.9 - 0.45) * (0.75 + 0.5 * band)
sun    = (light_ + (ridge - 0.5) * 0.45 + (0.5 - ring) * 0.25 - 0.12).smoothstep(0.0, 0.62) * light_.smoothstep(0, 0.15)      # it greys fibre by fibre
washed = clamp(worn * 0.45 + sun * 0.75, 0, 1)
bend   = vec3(G.x + (along(0.004, 0.05, 216, 3) - 0.5) * 0.0022, G.y + (along(0.004, 0.05, 217, 3) - 0.5) * 0.0022, G.z * 0.045)
plank  = worley3d(bend, scale=42, seed=s + 211)
side_  = (plank.f2 - plank.f1) * 0.012                               # metres to the nearest line along which it can split
where  = along(0.012, 0.16, 212, 3)
gape   = 0.0011 * (where + 0.60 * worn + 0.22 * end - 0.98).smoothstep(0, 0.45) * worn.smoothstep(0.1, 0.3) * (1 - 0.8 * knot)     # wide in its middle, closing towards its tips
crack  = (1 - (side_ / max(gape, 0.00002)).smoothstep(0.65, 1.1)) * gape.smoothstep(0.00005, 0.00022)

# 3. knocks and hands: corners are bruised and splinter along the grain, what sticks out is polished dark
out    = max(thing.edges, 0.68 * thing.corners.smoothstep(0.15, 0.95))
runs   = 0.65 * cloud(chip * 11, 1, 4, 0.55) + 0.45 * cloud(big * 0.22, 17, 2)
rough_ = along(0.0016, 0.022, 213, 4, 0.6)
splint = (out * (0.35 + 0.9 * runs) + (rough_ - 0.5) * 0.55 * (1 - 0.7 * end) - (1.18 - 0.72 * worn)).smoothstep(0, 0.10) * worn.smoothstep(0, 0.05)
rub    = clamp((out * (0.45 + 0.6 * runs) + (cloud(chip * 3, 18) - 0.5) * 0.3 - (0.85 - 0.6 * worn)).smoothstep(0, 0.5) * worn * (1 - splint), 0, 1)
dent_  = worley3d(p, scale=0.16 / chip, seed=s + 214)
dent   = (1 - (dent_.f1 / (0.05 + 0.10 * dent_.id)).smoothstep(0.35, 1.0)) * (dent_.id - 1.02 + 0.35 * worn).smoothstep(0, 0.02) * open_
hand   = min(big, 3)                                                # scratches are made by hands, tools and gravel: on a house they are as long as on a car
hairs  = scratches3d(p, n, density=clamp(260 / (hand * hand), 60, 6000) * worn, length=(hand * 0.015, hand * 0.09), width=clamp(hand * 0.0008, 0.00015, 0.0006), spread=180, bundle_size=5, bundle_width=chip, seed=s + 9) * open_

# 4. dirt sits in hollows, splits, pores and washed out early wood; the ends drink water and go dark
fine   = cloud(chip * 0.7, 12, 6, 0.68)
film   = cloud(big * 0.14, 11, 6, 0.6)
seat   = (max(thing.hollows, (1 - thing.ao) * 0.75) + (cloud(chip * 3, 26, 5, 0.6) - 0.5) * 0.7 + (fine - 0.5) * 0.3).smoothstep(0.35, 1.05)
damp   = (end * 0.8 + thing.drips * 0.35 * wall + (cloud(chip * 6, 27, 5) - 0.5) * 0.6 - 0.45).smoothstep(0, 0.5) * dirt
grime  = clamp((seat * (0.5 + 0.6 * film) + 0.30 * film * (1 - ring) * (0.4 + 0.6 * fibre)) * (0.2 + 1.2 * dirt), 0, 1) * dirt.smoothstep(0, 0.1) * (1 - 0.7 * rub)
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

# 5. colour and gloss, last
fresh  = base.albedo * mix(color(1.16, 1.15, 1.12), color(0.60, 0.47, 0.37), ring * 0.75) * (0.74 + 0.30 * fibre + 0.22 * hair) * (0.88 + 0.24 * band)
fresh  = fresh * mix(color(1, 1, 1), color(0.60, 0.50, 0.42), end * 0.55)
branch = base.albedo * mix(color(0.62, 0.45, 0.32), color(0.38, 0.25, 0.17), kring.smoothstep(0.3, 0.9))
timber = mix(mix(fresh, branch, knot), base.albedo * color(0.22, 0.16, 0.12), bark * 0.7)
silver = mix("#4f483e", "#a19a8c", clamp(ridge * 0.95 - 0.42 * ring * (1 + 0.8 * end) + 0.55 * (hair - 0.5) + 0.08, 0, 1)) * (0.85 + 0.30 * band)
brown  = mix(timber, timber * color(0.52, 0.62, 0.80), clamp(worn * 1.3 - 0.15, 0, 1))      # where no sun comes it only goes brown and dull
tone   = mix(brown, silver, sun * 0.92)
tone   = tone * mix(color(1, 1, 1), color(0.62, 0.52, 0.42), clamp(rub * 0.45 + damp * 0.75, 0, 1))
gloss  = clamp(base.roughness + 0.10 * (fibre - 0.5) - 0.06 * ring + 0.12 * end + (0.92 - base.roughness) * clamp(0.9 * sun + 0.5 * worn * (1 - rub) + 0.3 * hairs, 0, 1) - 0.16 * rub, 0.15, 1)
relief = 0.00006 + washed * (0.00022 * ring + 0.00026 * ridge) + 0.00002 * hair + 0.00015 * knot * washed
coat   = clamp((1 - worn * 0.8) * (1 - sun) * (1 - splint) * (1 - crack) * (1 - grime) * (1 - settle), 0, 1)

material(base=surface(albedo=tone, roughness=gloss, metallic=0, height=relief), layers=[
    layer("pores", surface(albedo=tone * color(0.45, 0.38, 0.32), roughness=0.85), mask=pore * (1 - 0.6 * end) * (1 - knot) * 0.75, height=subtract(depth=0.00005)),
    layer("splinters", surface(albedo=mix(base.albedo * color(1.15, 1.08, 0.98), silver, sun) * (0.65 + 0.6 * rough_) * (1 - 0.4 * dirt), roughness=0.92), mask=splint, height=subtract(depth=0.00035)),
    layer("dents", surface(albedo=tone * 0.72, roughness=gloss), mask=dent * 0.8, height=subtract(depth=0.0004)),
    layer("splits", surface(albedo=mix("#17110c", "#33281d", fine), roughness=0.95), mask=crack * 0.92, height=subtract(depth=0.0009)),
    layer("grime", surface(albedo=mix("#1f1710", "#3b2e20", fine), roughness=0.85), mask=grime * 0.75, height=keep()),
    layer("dust", surface(albedo=dust_colour, roughness=0.97), mask=settle * (0.75 - 0.55 * ridge), height=keep()),
])
