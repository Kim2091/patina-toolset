# Bare steel that was turned, milled or ground and is in use. The marks of the tool are thousandths of a millimetre deep: they hardly show as relief, but they draw every highlight out across
# them. Then its life in order: a thin dark film (oxide, phosphate, blueing), rubbing, dents, scratches, oil and dust, flash rust. Metal stays metal: a dark film mirrors less and duller.
# The lines up to "where the tool went" are filled in by m.stuff(..., skin="machined", metal=1, worn=, dirt=, dust=, rust=). Lengths in metres.
base  = surface(albedo="#8a8a88", roughness=0.4, metallic=1, height=0)     # with film=0 the metal, else the film on it
under = surface(albedo=color(0.46, 0.455, 0.445), roughness=0.3, metallic=1, height=0)     # the steel below that film
worn  = 0.4
dirt  = 0.3
dust  = 0.2
rust  = 0.0
chip  = 0.004                                                       # how wide a typical ding is
big   = 0.2                                                         # how large the whole thing is
s     = 0                                                           # another number: the same wear in other places
tool  = 1.0                                                         # how strongly the marks of the tool draw out the highlights: 0 polished, 1 as it came off the machine
feed  = 0.0009                                                      # metres from one mark of the tool to the next one that can be seen
milled = 1.0                                                        # faces that were not turned: 1 arcs of a milling cutter in passes, 0 ground in short straight lines
cutter = 0.022                                                      # radius of that cutter
film  = 0.0                                                         # a dark film over the steel: 0 none, 1 oxide, phosphate or blueing. It is rubbed through to bright steel
drag  = 0.0                                                         # how much has slid over it along one way: chutes, rails, feed ramps
oil   = 0.4                                                         # a film of oil, which holds dust
tarnish = 1.0                                                       # how far bare steel goes dull and straw coloured by itself: 0 for chrome and stainless steel

# ------------------------------------------------------------ where the tool went
p = thing.position
n = thing.normal_ws
P = split_vec3(p)
N = split_vec3(n)
one = tile_random(thing.piece_id).value
def of(k): return fract(one * (17.3 + 7.7 * k) + 0.31 * k)
q = p + vec3(of(1), of(2), of(3)) * 3.0
def cloud(size, k, octaves=5, gain=0.5): return fbm3d(q, scale=0.6 / size, octaves=octaves, gain=gain, seed=s + k).levels(0.28, 0.72)       # patches about as large as size, 0 to 1
def fades(size): return 1 - (thing.pixel / size).smoothstep(0.25, 0.8)

L  = split_vec3(thing.lay)                                          # along its marks
Ax = N.y * L.z - N.z * L.y                                          # and across them, in the surface
Ay = N.z * L.x - N.x * L.z
Az = N.x * L.y - N.y * L.x
R  = split_vec3(thing.turned)
lathe = R.z
u = P.x * L.x + P.y * L.y + P.z * L.z
v = P.x * Ax + P.y * Ay + P.z * Az

# a cutter goes along the face in passes; each of its marks is a piece of a circle
arcs  = milled * (1 - lathe) * (1 - drag)                           # a sheet that things slide over was rolled, not milled
lane_ = 1.55 * cutter
pass_ = (v + 0.7 * lane_ * of(4)) / lane_
side  = (fract(pass_) - 0.5) * lane_
bow   = sqrt(cutter * cutter - side * side)
which = floor(pass_)
lay   = vec3(mix(L.x, (Ax * bow - L.x * side) / cutter, arcs), mix(L.y, (Ay * bow - L.y * side) / cutter, arcs), mix(L.z, (Az * bow - L.z * side) / cutter, arcs))

# how far one is across the marks: along the profile of what was turned, from arc to arc, from line to line
over_ = mix(mix(v, u - bow, arcs), R.x + R.y, lathe)
long_ = mix(mix(u, 0.3 * side, arcs), 0.0, lathe)                   # a ring is the same all round, a ground line is short
def marks(size, k, o=3): return fbm3d(vec3(over_ / size + 13.7 * one + 3.1 * which * arcs, long_ / 0.035 + 0.37, 1.7 * one), scale=1.0, octaves=o, gain=0.6, seed=s + k).levels(0.28, 0.72)
even  = mix(0.45, 1.0, max(arcs, lathe))                            # a grinding wheel leaves fine lines, all about alike
fine  = 0.5 + (mix(0.5, marks(feed * mix(0.5, 1, max(arcs, lathe)), 1), fades(feed * mix(0.5, 1, max(arcs, lathe)))) - 0.5) * mix(0.8, 1, even)
broad = 0.5 + (marks(feed * 9, 2, 4) - 0.5) * even                                       # the machine trembled, a tool grew dull
step_ = arcs * (1 - (abs(side) / lane_ - 0.5 + 0.0004 / lane_).smoothstep(-0.02, 0)) + (1 - arcs)       # where one pass meets the next
groove = 0.0000120 * tool * (fine - 0.5) + 0.0000060 * tool * (broad - 0.5) + 0.0000030 * tool * (step_ - 1)

# ------------------------------------------------------------ what happened to it
fuzz_ = cloud(0.003, 10, 5, 0.65)
slow  = cloud(0.09, 11, 4)
mid   = cloud(0.014, 12, 5, 0.6)
grit  = fbm3d(q, scale=2600, octaves=2, gain=0.9, seed=s + 13).levels(0.25, 0.75)
edge  = 1 - (thing.edge_convex / (0.0007 + 0.0022 * worn * mid)).smoothstep(0.2, 1.0)
stick = thing.corners.smoothstep(0.25, 0.95)
wall  = 1 - N.z.smoothstep(0.3, 0.8)
nook  = max(thing.hollows, (1 - thing.ao).smoothstep(0.15, 0.85) * 0.8)
seat  = clamp(nook + 1.10 * (cloud(0.028, 15, 4, 0.55) - 0.5) + 0.35 * (cloud(0.006, 16, 4, 0.6) - 0.5) - 0.28 * wall, 0, 1) * nook.smoothstep(0.02, 0.45)      # water stands longest where it can lie; up a wall it reaches here high, there not at all
tip   = (thing.edges - 0.74).smoothstep(0, 0.18)                     # where edges meet

# parts that lie on each other rub each other bright: first the edges, then what stands out of the whole, then the high places of an open face. The rubbing follows the marks a little
hit    = edge * (0.22 * tip + 0.10 * stick + 1.10 * (0.65 * cloud(0.024, 14, 4, 0.55) + 0.35 * cloud(0.006, 17, 4, 0.6)).smoothstep(0.46, 0.82) - 0.12) + 0.10 * (stick - 0.4) + 0.34 * (mid - 0.5) + 0.22 * (slow - 0.5) + 0.16 * (fuzz_ - 0.5) + 0.12 * (fine - 0.5) - 0.40 * seat
rub    = (hit - (0.74 - 0.70 * worn)).smoothstep(-0.06, 0.16) * worn.smoothstep(0, 0.08)

# what slid along: streaks from one end to the other, close together where most of it went
W      = split_vec3(vec3(P.x - Ax * v, P.y - Ay * v, P.z - Az * v))                          # on a turned rod it goes along the axis, across the marks of the lathe
def streaks(long, wide): return vec3(mix(u * long, W.x * wide + Ax * v * long, lathe), mix(v * wide, W.y * wide + Ay * v * long, lathe), mix(3.0 * one, W.z * wide + Az * v * long, lathe))
way_   = fbm3d(streaks(9.0, 900.0), scale=1.0, octaves=4, gain=0.7, seed=s + 20).levels(0.30, 0.70)
track  = fbm3d(streaks(3.0, 95.0) + vec3(0, 0, 5), scale=1.0, octaves=3, gain=0.6, seed=s + 21).levels(0.30, 0.70)
slid   = drag * ((0.55 * way_ + 0.65 * track - 0.25 * seat - (0.80 - 0.45 * worn)).smoothstep(-0.05, 0.22))

# dents: something hard hit it. The steel gave way and stands up round the hole as a lip
spot   = worley3d(q + vec3(fuzz_, mid, fuzz_) * chip * 0.25, scale=0.22 / chip, seed=s + 30)
deep_  = chip * (0.10 + 0.22 * fract(spot.id * 9.7)) * (spot.id - (0.97 - 0.50 * worn * (0.4 + 0.6 * edge))).smoothstep(0, 0.03)
gap    = spot.f1 * chip / 0.22 - deep_                              # metres to the border of the dent, below 0 in it
dent   = (deep_ / 0.0001).smoothstep(0, 1) * (1 - (gap / (0.35 * chip * 0.3)).smoothstep(-1, 0))
lip    = (deep_ / 0.0001).smoothstep(0, 1) * (1 - abs(gap / (0.09 * chip) - 0.6)).smoothstep(0, 1)
# scratches from handling: hairlines in bundles, a few deeper
hair   = scratches3d(p, n, density=clamp(9000 * worn, 0, 5700), length=(0.008, 0.06), width=0.00018, spread=180, bundle_size=4, bundle_width=0.004, seed=s + 31) * (1 - 0.8 * seat)
score  = scratches3d(p, n, density=1300 * worn, length=(0.008, 0.045), width=0.0003, depth=(0.4, 1), spread=180, bundle_size=2, bundle_width=0.003, seed=s + 32) * (1 - 0.8 * seat)

bright = clamp(max(max(rub, slid), max(0.85 * score, max(0.7 * hair, 0.8 * lip))), 0, 1)                                      # here is clean steel
skin_  = film * (1 - bright)                                        # the dark film where it still is
dull   = tarnish * (1 - film) * (1 - bright) * worn.smoothstep(0, 0.3) * (0.12 + 0.88 * (0.60 * slow + 0.45 * mid + 0.4 * seat - 0.30).smoothstep(0, 0.75))        # bare steel goes dull and a little brown by itself where nothing rubs it

# oil creeps into corners and lies in thin clouds on the faces; dust sticks to it
wet    = oil * clamp(0.9 * seat + (1 - 0.95 * drag.smoothstep(0, 0.3)) * (0.45 * (cloud(0.03, 40, 5, 0.6) - 0.35) + 0.25 * (slow - 0.4)) - 0.3 * rub, 0, 1)
grime  = ((0.85 * seat + 0.30 * wet + 0.30 * (cloud(0.008, 41, 5, 0.62) - 0.5) + 0.7 * dirt - 0.78).smoothstep(0, 0.6)) * dirt.smoothstep(0, 0.1) * (1 - 0.8 * bright)
lies   = (thing.sky * (0.7 + 0.45 * cloud(0.05, 42, 5, 0.6)) + 0.35 * wet + 0.3 * seat * thing.sky + 0.12 * (grit - 0.5) - (1.12 - 0.70 * dust)).smoothstep(0, 0.6) * dust.smoothstep(0, 0.1) * (1 - 0.6 * slid)

# flash rust: only where the film has gaps or the bare steel stood open for long, and no oil lies; pin pricks first, then a bloom
open_  = max(dull, film * (bright - bright * bright) * 3.0) * (1 - wet) * (1 - 0.9 * slid)
pins   = worley3d(q, scale=520, seed=s + 50)
rusty  = ((open_ * (0.45 + 0.8 * cloud(0.02, 51, 5, 0.65)) + 0.25 * seat + 0.8 * rust - 0.92).smoothstep(0, 0.4)) * rust.smoothstep(0, 0.08)
speck  = (1 - (pins.f1 + 0.2 * (grit - 0.5)).smoothstep(0.10, 0.34)) * (1.6 * rusty - pins.id).smoothstep(0, 0.2)
bloom  = clamp(max(speck, (rusty - 0.55).smoothstep(0, 0.4)), 0, 1)

# ------------------------------------------------------------ colour, last
steel  = mix(base.albedo, under.albedo, film)
clean  = steel * (1 + 0.16 * bright * (1 - film)) * (1 + tool * (0.12 * (fine - 0.5) + 0.08 * (broad - 0.5)))
oxide_  = mix(color(0.97, 0.90, 0.74), color(0.78, 0.66, 0.54), (0.6 * cloud(0.035, 60, 5, 0.6) + 0.5 * dull - 0.35).smoothstep(0, 0.5))      # the oxide of bare steel is as thin as light waves: straw first, then brown
bare_   = mix(clean, under.albedo * 1.08, 0.65 * slid) * mix(color(1, 1, 1), oxide_, dull)
dark   = mix(base.albedo, steel, 0.24) * (0.86 + 0.20 * slow + 0.10 * (fuzz_ - 0.5)) * (1 + 0.12 * tool * (fine - 0.5))
metal_ = mix(bare_, dark, skin_)
oiled  = metal_ * (1 - 0.22 * wet)
ferric = mix(mix("#3a2016", "#6e4326", fuzz_), "#96602f", (grit - 0.45).smoothstep(0, 0.4) * 0.5)
dirt_  = mix("#1f1b16", "#3d352a", fuzz_)
powder = mix("#857b69", "#a0957f", grit)
hidden = clamp(max(bloom, max(0.85 * grime, 0.75 * lies)), 0, 1)    # share of the metal that no longer shows

# ------------------------------------------------------------ how it mirrors
plain  = clamp(base.roughness + 0.10 * (slow - 0.5) * worn + (0.07 * (broad - 0.5) + 0.12 * (fine - 0.5)) * tool, 0.05, 1)
gloss  = mix(mix(mix(plain, plain * 0.72, film * bright), plain + 0.16, dull), plain + 0.10 + 0.08 * (fuzz_ - 0.5), skin_) - 0.06 * rub * (1 - film) + 0.10 * hair - 0.04 * slid
satin  = clamp(mix(gloss, 0.30, 0.45 * wet), 0.06, 1)
specular_roughness_anisotropy = clamp(tool * (0.80 - 0.30 * skin_ - 0.25 * dull - 0.35 * rub * (1 - drag) + 0.10 * slid - 0.30 * hair) * (1 - 0.5 * wet) * (1 - hidden), 0, 0.9)
specular_weight = clamp(1 - 0.7 * hidden, 0, 1)

material(base=surface(
    albedo=clamp(mix(mix(mix(oiled, dirt_, 0.85 * grime), powder, 0.75 * lies), ferric, bloom), 0, 0.95),
    roughness=clamp(mix(mix(mix(satin, 0.72, 0.85 * grime), 0.95, 0.75 * lies), 0.90, bloom), 0.05, 1),
    metallic=clamp((1 - hidden) * (1 - 0.30 * skin_ - 0.18 * dull), 0, 1),
    height=groove - 0.09 * chip * 0.3 * dent + 0.02 * chip * 0.35 * lip - 0.000014 * score - 0.000004 * hair - 0.000005 * slid + 0.0000025 * skin_ + 0.00003 * bloom * (0.5 + 0.5 * grit) + 0.00001 * lies * grit))
