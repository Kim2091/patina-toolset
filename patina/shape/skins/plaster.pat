# ------------------------------------------------------------ painted plaster on bricks
# Built like a wall: each thing is a body with a height of its own (metres above the face of the bricks), broken by its own fracture, and what stands highest is what one sees. So every contact is
# as ragged as the two that meet there. In order: bricks, whose fired skin has come off here and there; mortar pressed out between them; a coarse coat; a finer one with a thin lime skin; colour.
# Then it works and gets wet: the coat loses its hold and falls off in shells (worked out on the shape itself, patina/mesh/pieces.py), the coarse coat breaks further in and stays as a ledge.
# Above this line is what it shares with everything that is the same all through.
shell  = 0.05                                                       # how wide a typical piece is that has fallen off, metres
brick  = 0.25                                                       # length of one brick with its joint, metres
layer_ = 0.011                                                      # how thick the plaster is, metres
U      = mix(P.x, P.y, abs(n.x).smoothstep(0.68, 0.72))             # along the wall; round a corner another brick begins

# ---- what all mortar is made of: sand, each grain of another colour, some stand out, some have fallen out
grit   = fbm3d(p, scale=2600, octaves=2, gain=0.9, seed=s + 500).levels(0.25, 0.75)              # dust and the finest sand, 0.1 to 0.4 mm
odd    = p + vec3(grit - 0.5, fbm3d(p, scale=1300, octaves=2, seed=s + 498) - 0.5, fbm3d(p, scale=1300, octaves=2, seed=s + 499) - 0.5) * 0.0007            # no grain is round
fine_  = worley3d(odd, scale=1500, seed=s + 501)                    # grains of 0.6 mm
sand   = worley3d(odd, scale=760, seed=s + 502)                     # and of 1.3 mm
stone  = worley3d(odd, scale=230, seed=s + 503)                     # small stones, few
clear1 = 1 - (thing.pixel * 1500).smoothstep(0.4, 1.4)             # grains that the picture is too coarse for melt into their mean
clear2 = 1 - (thing.pixel * 760).smoothstep(0.2, 0.8)
hue1   = mix(0.5, fract(fine_.id * 17), clear1)
hue2   = fract(sand.id * 23)
dark_  = max(clear2 * 0.8 * (hue2 - 0.94).smoothstep(0, 0.02) * (0.62 - sand.f1).smoothstep(0, 0.2), (hue1 - 0.84).smoothstep(0, 0.03))
pale_  = max(clear2 * (0.08 - hue2).smoothstep(0, 0.02) * (0.62 * fract(hue1 * 7) - sand.f1).smoothstep(0, 0.2), (0.10 - hue1).smoothstep(0, 0.02) * 0.8)
rusty  = clear2 * (0.06 - abs(hue2 - 0.5)).smoothstep(0, 0.02) * (0.6 - sand.f1).smoothstep(0, 0.2)
bead   = (0.40 * mix(0.5, 1 - fine_.f1, clear1) + 0.60 * (1 - sand.f1) * sand.id + 0.25 * grit)   # their round backs, 0 to 1
lump   = (0.50 - stone.f1).smoothstep(0, 0.35) * stone.id.smoothstep(0.72, 0.80)
void_  = (0.10 + 3.2 * (0.045 - stone.id) - stone.f1 + 0.12 * (hue1 - 0.5)).smoothstep(0, 0.12) * (0.045 - stone.id).smoothstep(0, 0.015)          # a hole where one fell out
crumb  = fbm3d(p, scale=160, octaves=5, gain=0.72, seed=s + 504).levels(0.27, 0.73)             # crumbs of 1 to 6 mm
heap   = cloud(0.018, 567, 5, 0.65)                                 # no sand is evenly mixed: here more grains show, there the lime lies over them
bare_  = (0.25 + 0.75 * (heap - 0.34).smoothstep(0, 0.28)) * (0.35 + 0.65 * fract(hue2 * 91))
def sandy(a, b): return mix(mix(mix(mix(a, b, 0.30 * hue1 + 0.14 * hue2 + 0.26 * crumb + 0.18 * grit + 0.12 * heap), "#3b322a", 0.68 * dark_ * bare_), "#d2cabb", 0.45 * pale_ * bare_), "#80543a", 0.32 * rusty * bare_) * (1 - 0.6 * void_)

# ---- how things break: off in angular bits of two sizes, not along a soft line
bend   = vec3(crumb - 0.5, cloud(0.012, 505, 4, 0.6) - 0.5, cloud(0.012, 506, 4, 0.6) - 0.5) * 0.005
bits1  = worley3d(p + bend, scale=75, seed=s + 507)
bits2  = worley3d(p + bend, scale=260, seed=s + 508)
snap   = (0.45 - bits1.f1) * 0.0060 + (0.45 - bits2.f1) * 0.0016 + (cloud(0.045, 509, 5, 0.55) - 0.5) * 0.020
rim_   = thing.film_rim + snap * (1 - (abs(thing.film_rim) / 0.034).smoothstep(0.3, 1.0))
ledge  = 0.030 * cloud(0.10, 510, 3, 0.55).smoothstep(0.30, 0.80) + (0.45 - bits1.f1) * 0.006 + (cloud(0.03, 511, 5, 0.52) - 0.5) * 0.014
rim2   = rim_ + ledge                                               # the coarse coat reaches so much further

# ---- bricks, no two alike, laid by hand
row    = P.z / (brick * 0.30) + (cloud(0.40, 540, 2) - 0.5) * 0.09
line_  = row - fract(row)
along_ = U / brick + 0.5 * mod(line_, 2) + 0.12 * (fbm3d(vec3(line_, 0, 0), scale=0.73, octaves=1, seed=s + 541) - 0.5)
one_   = along_ - fract(along_)
def of(k): return fbm3d(vec3(one_, line_, k), scale=0.73, octaves=1, seed=s + 510).levels(0.25, 0.75)
fx     = (fract(along_) - 0.5) * brick
fz     = (fract(row) - 0.5) * brick * 0.30 + fx * 0.045 * (of(20) - 0.5)
bx     = max(abs(fx) - (brick * 0.5 - 0.0125 - 0.004 * of(3)), 0) * (thing.edge_convex / 0.045).smoothstep(0.55, 1.0)            # no upright joint at a corner of the wall
bz     = max(abs(fz) - (brick * 0.15 - 0.0125 - 0.003 * of(5)), 0)
notch  = (bits1.id - 0.45).smoothstep(0, 0.6) * (cloud(0.06, 542, 3) - 0.35).smoothstep(0, 0.4)                           # bits knocked off its edges
edge_  = 0.006 - pow(bx * bx + bz * bz + 0.0000001, 0.5) + (cloud(0.05, 543, 5, 0.58) - 0.5) * 0.007 + (crumb - 0.5) * 0.0016 - 0.007 * notch     # metres into the brick
burnt  = cloud(0.055, 511, 7, 0.66)
scaled = (cloud(0.05, 544, 5, 0.55) + 0.22 * (bits1.id - 0.5) + 0.10 * (bits2.id - 0.5) + 0.35 * (of(9) - 0.5) + 0.25 * (1 - (edge_ / 0.012).smoothstep(0, 1)) - 0.60)       # above 0 the fired skin is off
core   = scaled.smoothstep(-0.012, 0.012)
rubble = fbm3d(p, scale=95, octaves=6, gain=0.68, seed=s + 545).levels(0.27, 0.73)
tear   = worley3d(p + bend * 1.6, scale=46, seed=s + 546)           # hairlines from firing, short
fired  = (1 - ((tear.f2 - tear.f1) / 0.035).smoothstep(0.2, 1)) * (cloud(0.035, 547, 4, 0.6) - 0.60).smoothstep(0, 0.12)
pore   = (fbm3d(p, scale=130, octaves=4, gain=0.6, seed=s + 548) - 0.60).smoothstep(0, 0.05) * (cloud(0.03, 549, 5, 0.6) - 0.35).smoothstep(0, 0.4)
high_b = 0.0022 * (of(14) - 0.5) + 0.018 * (fx * (of(15) - 0.5) + 1.8 * fz * (of(16) - 0.5)) + mix(0.0007 * (cloud(0.02, 550, 5, 0.6) - 0.5) + 0.00016 * bead, 0.0034 * (rubble - 0.75) + 0.0004 * bead - 0.0008, core) - 0.0011 * fired - 0.0010 * pore
high_b = min(high_b, edge_ * 1.4 - 0.0035 + 0.0010 * crumb) - 0.030 * (0 - edge_).smoothstep(0.003, 0.005)
kiln   = of(31)                                                      # where it lay in the kiln: some came out dark as plums, some pale
clay   = mix(mix(mix("#643a34", "#825248", of(0)), mix("#4f3432", "#80604e", of(8)), 0.85 * burnt), mix("#403031", "#8c6852", (kiln - 0.5).smoothstep(0, 0.02)), 0.75 * (abs(kiln - 0.5) - 0.22).smoothstep(0, 0.18)) * (0.62 + 0.70 * cloud(0.012, 551, 7, 0.80)) * (0.84 + 0.30 * grit)
raw    = mix(mix(mix("#673d33", "#8c5c49", rubble), mix("#503530", "#774e40", hue2), 0.40), clay, 0.35) * (0.58 + 0.64 * cloud(0.02, 556, 7, 0.76)) * (0.82 + 0.34 * grit)       # broken open: orange and rough
flour  = clamp((cloud(0.07, 514, 7, 0.74) + 0.30 * (grit - 0.5) + 0.35 * (crumb - 0.5) + 0.5 * (of(11) - 0.5) - 0.50).smoothstep(0, 0.22), 0, 1) * (1 - 0.8 * core)         # what the lime left on it, worn to specks
col_b  = mix(mix(mix(clay, raw, core) * (0.74 + 0.46 * of(30)), mix("#8f8478", "#b5ac9e", grit), 0.55 * flour), "#cfc8bc", 0.6 * pale_ * (cloud(0.02, 557, 3) - 0.55).smoothstep(0, 0.2)) * (1 - 0.55 * max(fired, pore))

# ---- mortar: pressed out over the bricks here, crumbled away there, and gone in a gap below many a brick
swell  = cloud(0.035, 552, 5, 0.62)
high_m = -0.0040 + 0.0062 * swell + 0.0034 * (crumb - 0.5) + 0.0006 * bead + 0.0009 * lump - 0.0020 * void_
slit   = (1 - (abs(edge_ + 0.0016 + 0.0010 * (crumb - 0.5)) / 0.0018).smoothstep(0.5, 1.0)) * (0 - fz).smoothstep(0, 0.012) * (cloud(0.05, 553, 4, 0.6) + 0.35 * (of(17) - 0.5) - 0.42).smoothstep(0, 0.10)
fell   = (cloud(0.045, 554, 5, 0.65) - 0.66).smoothstep(0, 0.06) * (0 - edge_).smoothstep(0, 0.002)
high_m = high_m - 0.012 * slit - 0.009 * fell - 0.0025 * (edge_ + 0.001).smoothstep(0, 0.006)
col_m  = sandy("#85796a", "#bdb2a1") * (0.86 + 0.24 * swell)

# ---- the two coats
high_c = layer_ * 0.55 + 0.0020 * (cloud(0.05, 520, 4) - 0.5) + 0.0016 * (crumb - 0.5) + 0.0005 * bead + 0.0008 * lump - 0.0018 * void_
high_c = min(high_c, rim2 * 0.65 + 0.0014 * (crumb - 0.5) + 0.0007 * bead - 0.0010)
scrap  = 0.0040 * (cloud(0.06, 512, 6, 0.60) - 0.60).smoothstep(0, 0.10) + 0.0012 * (crumb - 0.5) - 0.0032 + 0.0004 * bead        # thin scraps that stayed on the bricks
high_c = max(high_c, scrap)
col_c  = sandy("#7b6f60", "#aca08d") * (0.84 + 0.28 * cloud(0.05, 526, 6, 0.65))

trowel = fbm3d(vec3(P.x, P.y, P.z * 1.6), scale=7, octaves=4, gain=0.5, seed=s + 502)
loose  = (1 - (rim_ / 0.045).smoothstep(0, 1)) * cloud(0.12, 524, 3)                                                       # beside the hole it has come off the wall and stands out a little
sway   = vec3(cloud(0.09, 530, 6, 0.48) - 0.5, cloud(0.09, 531, 6, 0.48) - 0.5, cloud(0.09, 532, 6, 0.48) - 0.5) * 0.055 + bend * 0.6 + (odd - p) * 0.8      # they go round the grains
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
def line(far, wide): return clamp((0.5 * max(wide, thing.pixel) + 0.5 * thing.pixel - far) / thing.pixel, 0, 1) * clamp(wide / thing.pixel, 0, 1)        # as wide as it is, or one pixel wide and fainter
weak   = clamp(0.8 * worn * cloud(0.5, 533, 3) + 0.65 * worn * (1 - (rim_ / 0.14).smoothstep(0, 1)) + 0.3 * thing.film_open - 0.20, 0, 1)
net1   = net(0.21, 535)
net2   = net(0.060, 536)
wide1  = 0.0007 * (weak * 1.6 + 0.5 * (cloud(0.05, 534, 5, 0.6) - 0.5) - 0.34).smoothstep(0, 0.9) * (0.75 + 0.5 * crumb)
wide2  = 0.0003 * (weak * 1.6 + 0.6 * (cloud(0.05, 534, 5, 0.6) - 0.5) - 0.62).smoothstep(0, 0.7) * (0.75 + 0.5 * crumb)
split  = max(line(net1, wide1), line(net2, wide2))
split_ = max(line(net1, wide1 + 1.5 * thing.pixel) * (wide1 / thing.pixel).smoothstep(0.6, 2.5), line(net2, wide2 + 1.5 * thing.pixel) * (wide2 / thing.pixel).smoothstep(0.6, 2.5))        # as a groove only where it is wider than a pixel
high_p = layer_ + 0.0032 * (trowel - 0.5) + 0.0013 * loose + 0.0009 * (cloud(0.025, 521, 5, 0.6) - 0.5) + 0.00026 * bead + 0.0004 * lump - 0.0012 * void_

# the washes on it, one over the other, each as thin as paper: they wear through coat by coat, first where rain runs and from the backs of the grains
rain   = fbm3d(vec3(P.x, P.y, P.z * 0.28), scale=55, octaves=8, gain=0.72, seed=s + 503).levels(0.30, 0.70)
flecks = fbm3d(vec3(P.x, P.y, P.z * 0.6), scale=170, octaves=6, gain=0.75, seed=s + 504).levels(0.30, 0.70)
brush  = fbm3d(vec3(P.x, P.y, P.z * 0.10), scale=170, octaves=5, gain=0.75, seed=s + 565).levels(0.28, 0.72)             # strokes of the brush, and what the rain washed out along them
wear_  = 0.46 * rain + 0.34 * flecks + 0.28 * area + 0.05 * (brush - 0.5) + 0.30 * out + 0.10 * (1 - (rim_ / 0.05).smoothstep(0, 1)) + 0.07 * (bead - 0.5)
first  = (wear_ - (0.99 - 0.62 * worn)).smoothstep(0, 0.07) * worn.smoothstep(0, 0.1)
second = (wear_ - (1.12 - 0.62 * worn)).smoothstep(0, 0.07) * worn.smoothstep(0, 0.1)
mottle = cloud(0.07, 561, 8, 0.74)                                   # no wash is even: brushed on thick and thin, chalky here, damp there
third  = (0.50 * cloud(0.10, 566, 6, 0.66) + 0.30 * flecks + 0.30 * rain - 0.60 + 0.08 * (brush - 0.5)).smoothstep(0, 0.05) * worn.smoothstep(0.1, 0.5) * 0.65      # and in places a cream coat from before that
chalk  = (cloud(0.055, 568, 7, 0.70) + 0.25 * (rain - 0.5) + 0.12 * (grit - 0.5) - 0.60).smoothstep(0, 0.06) * worn.smoothstep(0.1, 0.5)      # lime that the water brought out, in pale runs
net3   = net(0.017, 569)                                            # the last one has crazed here and there, and scales off along these lines
crazed = (cloud(0.13, 570, 6, 0.65) - 0.55).smoothstep(0, 0.12) * worn.smoothstep(0.1, 0.5)
scale_ = (crazed * (0.5 + 0.5 * bits2.id) - 0.70 + 0.50 * (1 - net3 / 0.0022).smoothstep(0, 1)).smoothstep(0, 0.05)
hair   = line(net3, 0.00016 + 0.00014 * crazed) * crazed.smoothstep(0.1, 0.5) * (1 - scale_)
first  = max(first, 0.85 * scale_)
thin   = 0.00014 * first + 0.00012 * second - 0.00010 * chalk - 0.00012 * hair.smoothstep(0.5, 1)

# the lime skin on it, as thick as a fingernail, scales off in patches with a sharp border
area   = cloud(0.30, 505, 6, 0.62)
holds  = cloud(0.13, 560, 6, 0.55) + 0.10 * (bits1.f1 - 0.5) + 0.05 * (bits2.f1 - 0.5) + 0.16 * weak * max(1 - net1 / 0.006, 0.8 - net2 / 0.004).smoothstep(0, 1) + 0.26 * (1 - (rim_ / 0.05).smoothstep(0, 1)) + 0.10 * out + 0.25 * (area - 0.5) - (1.06 - 0.34 * worn)
peeled = (holds / (0.002 + 9 * thing.pixel)).smoothstep(-1, 1) * worn.smoothstep(0, 0.1)
high_p = high_p - thin - peeled * (0.0007 + 0.0004 * crumb - 0.00022 * bead) - 0.0022 * split_
whole_ = high_p
high_p = min(high_p, rim_ * 0.75 + layer_ * 0.60 + 0.0014 * (crumb - 0.5) + 0.0010 * (0.45 - bits2.f1) + 0.0007 * bead)

# ---- colour
older  = clamp(pow(base.albedo, 1.45) * 1.25, 0, 1)                 # the coat before it was stronger in colour
warm   = cloud(0.24, 562, 6, 0.62)
faded  = mix(tone, "#c3bbab", clamp(0.10 + 0.50 * worn * flecks * rain + 0.45 * worn * (warm - 0.35) + 0.40 * worn * (mottle - 0.45), 0, 0.7)) * mix(color(1.05, 0.99, 0.90), color(0.90, 1.0, 1.05), mottle * 0.6 + warm * 0.4)
sandy_ = sandy("#83705a", "#b9a88c")
limed  = mix(mix(mix(faded, "#c9c6ba", 0.42 * chalk), mix(older, "#b9a98c", third), max(first, 0.75 * third)), mix("#a39b8e", "#c2bbae", crumb), 0.85 * second)
skin_  = mix(limed * (0.62 + 0.07 * hue1 + 0.18 * grit + 0.20 * crumb + 0.42 * mottle + 0.06 * brush) * (1 - 0.60 * hair), sandy_, clamp(0.10 + 0.12 * first + 0.30 * second + (0.25 + 0.35 * second + 0.4 * mottle) * dark_, 0, 1) * 0.75) * (1 - 0.5 * void_)
broken = (high_p - whole_).smoothstep(-0.0007, -0.0001)            # below its face one sees into the coat
col_p  = mix(col_c * 1.08, mix(skin_, sandy_, peeled), broken)

# ---- water: soot and algae where it runs and stays wet, grain by grain from the pits upward; damp at the foot
runs0  = thing.runs(0.6) * (0.35 + 0.35 * rain + 0.55 * mottle)
foot   = (1 - P.z / 0.35).smoothstep(0, 1) * wall
wet    = 0.60 * runs0 + 0.75 * cloud(0.45, 508, 6, 0.6) + 0.16 * (rain - 0.5) + 0.30 * (mottle - 0.5) + 0.35 * hold + 0.30 * foot + 0.35 * (cloud(0.10, 529, 7, 0.7) - 0.5)
black  = clamp((wet * (0.55 + 0.6 * dirt) + 0.20 * (0.5 - bead) + 0.26 * (0.5 - grit) + 0.16 * (0.5 - crumb) - 0.38).smoothstep(0, 0.42), 0, 1) * dirt.smoothstep(0, 0.2)
tan_   = clamp(dirt * (cloud(0.14, 528, 7, 0.7) + 0.3 * (0.5 - bead)).smoothstep(0.28, 0.85), 0, 1)
stain  = mix(color(1, 1, 1), color(0.76, 0.66, 0.53), 0.75 * tan_) * mix(color(1, 1, 1), color(0.20, 0.20, 0.20), 0.88 * black) * (1 - 0.25 * dirt * weak * (1 - (net1 / 0.004).smoothstep(0, 1)))

# ---- what stands highest is seen
def over(a, b): return (a - b).smoothstep(-0.00015, 0.00015)
under_ = max(high_b, high_m)
inner  = mix(col_m, col_b, over(high_b, high_m)) * mix(color(1, 1, 1), color(0.66, 0.58, 0.50), clamp((0 - under_ - 0.003).smoothstep(0, 0.006) + 0.5 * dirt * cloud(0.12, 525, 6, 0.65), 0, 1))
all1   = max(under_, high_c)
mid_   = mix(inner, col_c, over(high_c, under_))
top_   = over(high_p, all1)
relief_ = max(all1, high_p)
seen2  = mix(mid_ * mix(color(1, 1, 1), stain, 0.35), mix(col_p * stain, col_c * 0.45, 0.85 * split), top_)
coat   = 0

material(base=surface(albedo=clamp(seen2, 0, 1), roughness=mix(0.95, clamp(base.roughness, 0.75, 1), top_ * broken), metallic=0, height=relief_), layers=[
    layer("dust", surface(albedo=mix("#8d877b", "#a19a8d", fine), roughness=0.97, metallic=0), mask=settle * 0.5, height=keep()),
])
