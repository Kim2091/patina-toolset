
# ------------------------------------------------------------ painted plaster on bricks
# The wall works and gets wet: water comes in at edges, ledges and cracks, the plaster loses its hold on the bricks and falls off in shells (worked out on the shape itself, patina/mesh/pieces.py). The colour on it is only a wash:
# rain wears it down in upright streaks, first to the coat below, then to the grey plaster. Above this line is what it shares with everything that is the same all through.
shell  = 0.05                                                       # how wide a typical piece is that has fallen off, metres
brick  = 0.25                                                       # length of one brick with its joint, metres
layer_ = 0.012                                                      # how thick the plaster is, metres
U      = mix(P.x, P.y, abs(n.x).smoothstep(0.45, 0.75))             # along the wall
rim_   = thing.film_rim + cloud(0.022, 513, 5, 0.65).smoothstep(0.3, 0.8) * 0.014 * (1 - (abs(thing.film_rim) / 0.03).smoothstep(0.3, 1.0))      # it crumbles along the break
gone   = 1 - rim_.smoothstep(-0.0008, 0.0008)
grain  = fbm3d(p, scale=900, octaves=3, gain=0.8, seed=s + 501).levels(0.25, 0.75)
trowel = fbm3d(vec3(P.x, P.y, P.z * 1.6), scale=9, octaves=4, gain=0.5, seed=s + 502)

# the wash: three coats that wear through one after the other
rain   = fbm3d(vec3(P.x, P.y, P.z * 0.25), scale=85, octaves=6, gain=0.7, seed=s + 503).levels(0.28, 0.72)
bits   = fbm3d(vec3(P.x, P.y, P.z * 0.6), scale=260, octaves=5, gain=0.7, seed=s + 504).levels(0.28, 0.72)
area   = cloud(0.35, 505, 4, 0.6)
wear_  = 0.50 * rain + 0.30 * bits + 0.35 * area + 0.35 * out + 0.25 * thing.film_front.smoothstep(-0.05, 0.0)
first  = (wear_ - (1.02 - 0.55 * worn)).smoothstep(0, 0.035) * worn.smoothstep(0, 0.1)
second = (wear_ + 0.10 * (grain - 0.5) - (1.20 - 0.55 * worn)).smoothstep(0, 0.035) * worn.smoothstep(0, 0.1)
older  = clamp(base.albedo * mix(color(0.72, 0.80, 0.80), color(0.5, 0.7, 0.7), cloud(0.2, 506, 3)), 0, 1)
body   = mix("#8f887d", "#aaa294", grain) * (0.9 + 0.2 * cloud(0.06, 507, 4))
tint   = fbm3d(vec3(P.x, P.y, P.z * 0.45), scale=22, octaves=6, gain=0.65, seed=s + 515).levels(0.3, 0.7)          # one coat covers unevenly: here chalky, there it lets the one below through
wash   = mix(mix(tone, "#c9c6bb", 0.08 + 0.35 * worn * tint), older, 0.45 * (1 - tint).smoothstep(0.35, 1.0)) * (0.88 + 0.14 * area + 0.10 * (grain - 0.5))

# water: dark clouds with upright threads from the top and below ledges, damp and a green tint at the foot
runs0  = thing.runs(0.6) * (0.35 + 0.9 * rain)
foot   = (1 - P.z / 0.35).smoothstep(0, 1) * wall
grey   = clamp((0.55 * runs0 + 0.85 * cloud(0.45, 508, 5, 0.6) * (0.3 + 0.9 * rain) + 0.35 * hold - 0.36).smoothstep(0, 0.45) * (0.25 + 0.9 * dirt), 0, 1) * dirt.smoothstep(0, 0.1)
soiled = mix(color(1, 1, 1), color(0.40, 0.40, 0.36), clamp(grey * 0.75 + 0.35 * foot * dirt * (0.4 + rain), 0, 1))

gape   = thing.film_open * (1 - (thing.film_crack / (0.0003 + 0.0008 * thing.film_open)).smoothstep(0.5, 1.0)) * (1 - gone) * abs(thing.film_rim).smoothstep(0.001, 0.003)
fresh  = (1 - (rim_ / 0.008).smoothstep(0.1, 1.0)) * (1 - gone) * worn.smoothstep(0, 0.1)          # along the break one sees its own grey

# the bricks behind it
row    = P.z / (brick * 0.30)
line_  = row - fract(row)
along_ = U / brick + 0.5 * mod(line_, 2)
one_   = along_ - fract(along_)
jx     = min(fract(along_), 1 - fract(along_)) * brick
jz     = min(fract(row), 1 - fract(row)) * brick * 0.30
edge_  = min(jx, jz) + (cloud(0.012, 509, 4) - 0.5) * 0.004
joint  = 1 - edge_.smoothstep(0.004, 0.0075)
hue    = fbm3d(vec3(one_, line_, 0), scale=0.73, octaves=1, seed=s + 510).levels(0.25, 0.75)
clay   = mix(mix(mix("#62392c", "#8f5a45", hue), "#4f3832", 0.7 * cloud(0.03, 511, 5, 0.65)) * (0.75 + 0.45 * grain), "#a39a8c", 0.10 + 0.40 * cloud(0.12, 514, 6, 0.7).smoothstep(0.45, 0.9))
crumbs = cloud(0.045, 512, 6, 0.7).smoothstep(0.50, 0.66) * (1 - ((0 - rim_) / 0.03).smoothstep(0.1, 1.0) * 0.6)      # mortar still sticks to them, most near the break
inner  = mix(mix(clay, mix("#8d8475", "#a49b8b", grain), joint), body * 0.92, crumbs * 0.8)
coat   = 0

material(base=surface(albedo=inner * mix(color(1, 1, 1), color(0.55, 0.5, 0.45), 0.5 * dirt), roughness=0.93, metallic=0, height=gone * (0.004 - 0.004 * joint + 0.0012 * (grain - 0.5) + 0.003 * crumbs)), layers=[
    layer("plaster", surface(albedo=body * soiled, roughness=0.92, height=0.0010 * trowel + 0.0003 * (grain - 0.5) - 0.004 * gape), mask=1 - gone, height=add(thickness=layer_)),
    layer("older coat", surface(albedo=older * soiled, roughness=0.85), mask=(1 - gone) * (1 - second) * (1 - fresh), height=add(thickness=0.00015)),
    layer("wash", surface(albedo=wash * soiled, roughness=clamp(base.roughness, 0.6, 1)), mask=(1 - gone) * (1 - first) * (1 - second) * (1 - fresh), height=add(thickness=0.00015)),
    layer("cracks", surface(albedo="#3a352e", roughness=0.95), mask=gape, height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.5, height=keep()),
])
