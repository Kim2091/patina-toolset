# ------------------------------------------------------------ painted plaster on bricks
# The wall works and gets wet: water comes in at edges, ledges and cracks, the plaster loses its hold on the bricks and falls off in shells (worked out on the shape itself, patina/mesh/pieces.py). It went on in two coats:
# the coarse one below holds better and stays as a ledge round the hole. The colour is only a wash: rain wears it down in upright streaks, first to the coat below, then to the plaster.
# Above this line is what it shares with everything that is the same all through.
shell  = 0.05                                                       # how wide a typical piece is that has fallen off, metres
brick  = 0.25                                                       # length of one brick with its joint, metres
layer_ = 0.014                                                      # how thick the plaster is, metres
U      = mix(P.x, P.y, abs(n.x).smoothstep(0.45, 0.75))             # along the wall
grain  = fbm3d(p, scale=900, octaves=3, gain=0.8, seed=s + 501).levels(0.25, 0.75)
sand   = worley3d(p, scale=420, seed=s + 520)                       # single grains, and the pits where one fell out
pit    = (0.30 - sand.f1).smoothstep(0, 0.14) * sand.id.smoothstep(0.55, 1.0)
rough1 = fbm3d(p, scale=130, octaves=5, gain=0.65, seed=s + 521).levels(0.27, 0.73)
trowel = fbm3d(vec3(P.x, P.y, P.z * 1.6), scale=7, octaves=4, gain=0.5, seed=s + 502)

# where it broke: large bites and small crumbs along the line, behind it a ledge of the coarse coat
bite   = (cloud(0.030, 513, 6, 0.62) - 0.5) * 0.022 + (rough1 - 0.5) * 0.006
real   = 1 - thing.film_rim.blur(0.012).smoothstep(0.0045, 0.0090)      # beside a hole, not along a mere crack
rim_   = thing.film_rim + (bite - 0.0015) * real * (1 - (abs(thing.film_rim) / 0.03).smoothstep(0.2, 1.0)) + 0.03 * (1 - real)
gone   = 1 - rim_.smoothstep(-0.0004, 0.0004)
ledge  = 0.034 * cloud(0.09, 522, 4, 0.6).smoothstep(0.25, 0.85) + (cloud(0.016, 523, 5, 0.65) - 0.5) * 0.016
under_ = (rim_ + ledge + 0.004 * (rough1 - 0.5) + 0.002 * (grain - 0.5)).smoothstep(-0.0022, 0.0022) * gone          # the coarse coat still holds here
stuck  = (cloud(0.07, 512, 7, 0.68) + 0.15 * (grain - 0.5)).smoothstep(0.62, 0.74) * gone * (1 - under_)                       # and in thin scraps on the bricks
slope  = rim_.smoothstep(0, 0.0045)                                 # the break is a rough face, not a cut
loose  = (1 - (rim_ / 0.035).smoothstep(0, 1)) * (1 - gone) * cloud(0.12, 524, 3)                     # beside it the plaster has come off the wall and stands out a little

# hairlines: the borders of plates, ragged, thin, dying out where the wall is sound; a finer net beside them
sway   = vec3(cloud(0.09, 530, 5, 0.45) - 0.5, cloud(0.09, 531, 5, 0.45) - 0.5, cloud(0.09, 532, 5, 0.45) - 0.5) * 0.085
def net(size, k):
    c0 = worley3d(p + sway, scale=1 / size, seed=s + k)
    cx = worley3d(p + sway + vec3(size * 0.02, 0, 0), scale=1 / size, seed=s + k)
    cy = worley3d(p + sway + vec3(0, size * 0.02, 0), scale=1 / size, seed=s + k)
    cz = worley3d(p + sway + vec3(0, 0, size * 0.02), scale=1 / size, seed=s + k)
    gx = (cx.f2 - cx.f1 - c0.f2 + c0.f1) / 0.02
    gy = (cy.f2 - cy.f1 - c0.f2 + c0.f1) / 0.02
    gz = (cz.f2 - cz.f1 - c0.f2 + c0.f1) / 0.02
    gn = gx * n.x + gy * n.y + gz * n.z
    return (c0.f2 - c0.f1) * size / pow(max(gx * gx + gy * gy + gz * gz - gn * gn, 0.04), 0.5)
weak   = clamp(0.9 * worn * cloud(0.5, 533, 3) + 0.55 * worn * (1 - (rim_ / 0.16).smoothstep(0, 1)) + 0.3 * thing.film_open - 0.18, 0, 1)
along  = cloud(0.05, 534, 5, 0.6)
wide1  = 0.0013 * (weak * 1.5 + 1.0 * (along - 0.5) - 0.30).smoothstep(0, 0.8)
wide2  = 0.0007 * (weak * 1.5 + 1.4 * (along - 0.5) - 0.72).smoothstep(0, 0.7)
net1   = net(0.21, 535)
crack1 = (1 - (net1 / (wide1 + 0.0008)).smoothstep(0.3, 1.0)) * (wide1 / 0.0004).smoothstep(0, 1)
crack2 = (1 - (net(0.065, 536) / (wide2 + 0.0007)).smoothstep(0.3, 1.0)) * (wide2 / 0.0004).smoothstep(0, 1) * 0.6
split  = max(crack1, crack2) * (1 - gone)

# the wash: coats that wear through one after the other, in scraps that the rain draws out
rain   = fbm3d(vec3(P.x, P.y, P.z * 0.30), scale=60, octaves=7, gain=0.72, seed=s + 503).levels(0.30, 0.70)
bits   = fbm3d(vec3(P.x, P.y, P.z * 0.65), scale=190, octaves=6, gain=0.75, seed=s + 504).levels(0.30, 0.70)
area   = cloud(0.30, 505, 6, 0.62)
wear_  = 0.40 * rain + 0.34 * bits + 0.42 * area + 0.35 * out + 0.10 * split + 0.12 * (1 - (rim_ / 0.05).smoothstep(0, 1))
first  = (wear_ - (1.06 - 0.62 * worn)).smoothstep(0, 0.09) * worn.smoothstep(0, 0.1)
second = (wear_ + 0.14 * (grain - 0.5) + 0.10 * (rough1 - 0.5) - (1.19 - 0.62 * worn)).smoothstep(0, 0.07) * worn.smoothstep(0, 0.1)
veil   = fbm3d(vec3(P.x, P.y, P.z * 0.40), scale=26, octaves=7, gain=0.70, seed=s + 515).levels(0.3, 0.7)          # a wash covers unevenly
body   = mix("#8c8478", "#b3aa9b", 0.55 * grain + 0.45 * cloud(0.10, 507, 6, 0.65)) * (0.86 + 0.24 * rough1) * (1 - 0.45 * pit)
older  = clamp(base.albedo * mix(color(0.62, 0.86, 0.84), color(0.80, 0.93, 0.92), veil), 0, 1) * (0.80 + 0.20 * grain + 0.14 * rough1)
wash   = mix(mix(tone, "#b5ad9f", clamp(0.16 + 0.70 * worn * veil + 0.25 * (area - 0.5), 0, 0.7)), older, 0.30 * (1 - veil).smoothstep(0.4, 1.0)) * (0.78 + 0.26 * rough1 + 0.22 * (grain - 0.5) + 0.12 * (area - 0.5)) * (1 - 0.30 * pit)

# water: dark clouds with upright threads from the top and below ledges, damp at the foot, dirt in the cracks and pits
runs0  = thing.runs(0.6) * (0.35 + 0.9 * rain)
foot   = (1 - P.z / 0.35).smoothstep(0, 1) * wall
grey   = clamp((0.55 * runs0 + 0.85 * cloud(0.45, 508, 7, 0.65) * (0.35 + 0.8 * rain) + 0.35 * hold + 0.25 * cloud(0.12, 529, 7, 0.7) - 0.30).smoothstep(0, 0.45) * (0.25 + 0.9 * dirt), 0, 1) * dirt.smoothstep(0, 0.1)
soiled = mix(color(1, 1, 1), color(0.36, 0.34, 0.31), clamp(0.55 * dirt * cloud(0.05, 528, 7, 0.75).smoothstep(0.40, 0.85) + 0.35 * dirt * (1 - (net1 / 0.006).smoothstep(0, 1)) * weak + grey * (0.55 + 0.5 * rough1) + 0.35 * foot * dirt * (0.4 + rain), 0, 1))
damp_  = mix(color(1, 1, 1), color(0.62, 0.55, 0.47), clamp(dirt * (0.35 + 0.6 * cloud(0.2, 525, 6, 0.65)), 0, 1))

# the bricks behind it: no two alike, laid by hand
row    = P.z / (brick * 0.30) + (cloud(0.35, 540, 2) - 0.5) * 0.10
line_  = row - fract(row)
along_ = U / brick + 0.5 * mod(line_, 2) + 0.10 * (fbm3d(vec3(line_, 0, 0), scale=0.73, octaves=1, seed=s + 541) - 0.5)
one_   = along_ - fract(along_)
def of(k): return fbm3d(vec3(one_, line_, k), scale=0.73, octaves=1, seed=s + 510).levels(0.25, 0.75)
hue    = of(0)
gnaw   = (cloud(0.035, 509, 6, 0.62) - 0.5) * 0.011                 # its edge is broken and worn
bx     = max(abs(fract(along_) - 0.5) * brick - (brick * 0.5 - 0.020 - 0.005 * of(3)), 0)
bz     = max(abs(fract(row) - 0.5) * brick * 0.30 - (brick * 0.15 - 0.019 - 0.003 * of(5)), 0)
edge_  = 0.013 - pow(bx * bx + bz * bz + 0.0000001, 0.5) + gnaw     # metres into the brick, its corners round
joint  = 1 - edge_.smoothstep(-0.0010, 0.0010)
drop_  = (edge_ / 0.007).smoothstep(0, 1)                           # its face falls away towards the edge
empty  = joint * cloud(0.05, 542, 5, 0.6).smoothstep(0.55, 0.68) * (0 - edge_).smoothstep(0, 0.002)   # here the mortar fell out
bake   = cloud(0.05, 511, 7, 0.68)
hole   = (0.42 - worley3d(p, scale=110, seed=s + 543).f1).smoothstep(0, 0.20) * cloud(0.03, 544, 4).smoothstep(0.55, 0.75)
clay   = mix(mix("#6a4335", "#8f5f4c", hue), mix("#4d3a34", "#92705e", of(8)), 0.80 * bake) * (0.62 + 0.55 * grain) * (0.85 + 0.25 * rough1) * (1 - 0.5 * hole) * (1 - 0.30 * pit)
lime   = clamp((cloud(0.10, 514, 7, 0.72) + 0.35 * (grain - 0.5) + 0.25 * (of(11) - 0.5) + 0.20 * (rough1 - 0.5) - 0.42).smoothstep(0, 0.42), 0, 1) * 0.62                # a thin film of lime, worn to specks
face   = mix(clay, mix("#9b9284", "#b9b1a3", rough1), lime)
mortar = mix("#5b5144", "#8f8470", 0.6 * grain + 0.4 * rough1) * (1 - 0.45 * (0 - edge_ - 0.001).smoothstep(0, 0.005)) * (1 - 0.4 * pit)
inner  = mix(mix(face, mortar, joint), color(0.030, 0.024, 0.019), empty * 0.92)
gravel = worley3d(p, scale=170, seed=s + 527)                       # small stones in the coarse coat
pebble = (0.46 - gravel.f1).smoothstep(0, 0.22) * gravel.id.smoothstep(0.55, 0.75)
coarse = mix(mix("#6e6558", "#a0957f", 0.5 * grain + 0.5 * rough1), mix("#6c5f50", "#b5aa98", fract(gravel.id * 31)), 0.6 * pebble) * (1 - 0.55 * pit) * (0.72 + 0.40 * cloud(0.05, 526, 6, 0.65))
high0  = (1 - joint) * (0.0045 * drop_ + 0.0012 * (of(14) - 0.5) + 0.0016 * (bake - 0.5) - 0.0016 * hole) + joint * (0.0022 * rough1 - 0.0040 * (0 - edge_).smoothstep(0, 0.004)) - 0.009 * empty + 0.0005 * (grain - 0.5)
coat   = 0

material(base=surface(albedo=inner * damp_, roughness=0.93, metallic=0, height=high0), layers=[
    layer("scraps", surface(albedo=coarse * damp_, roughness=0.95, height=0.0012 * rough1), mask=stuck, height=add(thickness=0.0015)),
    layer("coarse coat", surface(albedo=coarse * damp_, roughness=0.96, height=0.0026 * (rough1 - 0.5) + 0.0012 * pebble + 0.0006 * (grain - 0.5) - 0.0008 * pit), mask=under_, height=replace(level=0.0065, scale=1)),
    layer("plaster", surface(albedo=mix(coarse * 1.12, body * soiled, slope), roughness=0.92, height=0.0030 * (trowel - 0.5) + 0.0012 * loose + 0.0011 * (rough1 - 0.5) + 0.0005 * (grain - 0.5) - 0.0004 * pit - 0.0012 * split - 0.0050 * (1 - slope) * (0.6 + 0.8 * rough1)), mask=1 - gone, height=replace(level=layer_, scale=1)),
    layer("older coat", surface(albedo=older * soiled, roughness=0.87), mask=(1 - gone) * (1 - second) * slope.smoothstep(0.75, 1.0), height=add(thickness=0.00018)),
    layer("wash", surface(albedo=wash * soiled, roughness=clamp(base.roughness, 0.6, 1)), mask=(1 - gone) * (1 - first) * (1 - second) * slope.smoothstep(0.80, 1.0) * (0.86 + 0.14 * veil), height=add(thickness=0.00018)),
    layer("cracks", surface(albedo=mix("#2c261f", "#5d5343", grain * dirt), roughness=0.95), mask=split * 0.85, height=keep()),
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.5, height=keep()),
])
