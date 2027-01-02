# Matt military paint on thick rolled plate, built like the real thing: each thing is a body with a thickness of its own, and what is left on top is what one sees.
# From the inside out: rolled steel with its waves, its grain and the pits where scale was rolled in; plates of mill scale that stayed on; the cut sides with the marks of the torch;
# primer; an older coat of paint in another shade; the top coat, sprayed in passes, and patches brushed over it later. Then its life: sun, knocks, branches and boots, rust, rain, dust, mud.
# The lines up to "how it is made" are filled in by m.stuff(..., worn=, dirt=, dust=, rust=, under=). Lengths in metres.
base  = surface(albedo="#5a6046", roughness=0.60, metallic=0, height=0)     # the paint when it was new
under = surface(albedo="#6a3a2e", roughness=0.80, metallic=0)       # the primer below it: red, or grey
worn  = 0.4
dirt  = 0.4
dust  = 0.3
rust  = 0.2
chip  = 0.005                                                       # how wide a typical chip is
big   = 2.0                                                         # how large the whole thing is
light = 0.12                                                        # how light its colour is, 0 to 1: the older coat below it is of the other kind
s     = 0                                                           # another number: the same wear in other places
# more to turn by hand
mill    = 0.45                                                      # how much of a plate still has its mill scale, smooth islands with torn edges: 0 none, 1 all of it
rough_  = 1.0                                                       # how rough the rolled steel is: 0 ground flat, 2 badly pitted
cutting = 1.0                                                       # marks of the torch on the sides of a plate: 0 machined, 2 cut in a hurry
peel    = 1.0                                                       # orange peel of the sprayed coat: 0 none, 2 sprayed too dry
patches = 1.0                                                       # how much was touched up with a brush later: 0 nothing, 2 a lot
mud     = 1.2                                                       # up to what height mud splashes, metres above 0; 0 none
uneven  = 1.0                                                       # how much tone and gloss vary where nothing has happened yet: 0 not at all
melt    = 0.0                                                       # water from melting snow has stood and run here: 0 never, 1 large patches of rust below it, 2 most of the paint is gone
burn    = 0.0                                                       # a shell or a fire: how far from its middle the paint is blown off, metres; charred paint and soot reach further. 0: none
burn_x  = 0.0                                                       # the place of its middle, metres in the model, across
burn_y  = 0.0                                                       # the same, deep
burn_z  = 0.0                                                       # the same, up

# ------------------------------------------------------------ how it is made
p = thing.position
n = thing.normal_ws
P = split_vec3(p)
wall = 1 - abs(n.z).smoothstep(0.5, 0.85)
one  = tile_random(thing.piece_id).value                            # no two plates alike: each lies at another place of every noise
def of(k): return fract(one * (17.3 + 7.7 * k) + 0.31 * k)
q    = p + vec3(of(1), of(2), of(3)) * 9.0
Q    = split_vec3(q)
def cloud(size, k, octaves=5, gain=0.5): return fbm3d(q, scale=0.6 / size, octaves=octaves, gain=gain, seed=s + k).levels(0.28, 0.72)       # patches about as large as size, 0 to 1
def fades(size): return 1 - (thing.pixel / size).smoothstep(0.25, 0.8)                                                                     # what is finer than the picture melts into its mean

# ---- the steel: rolled hot, so it is wavy, a little rough all over, and pitted where scale was pressed into it
grit   = fbm3d(q, scale=1500, octaves=2, gain=0.9, seed=s + 40).levels(0.25, 0.75)                 # 0.2 to 0.7 mm
crumb  = cloud(0.006, 41, 5, 0.66)
bend   = vec3(crumb - 0.5, cloud(0.012, 42, 4, 0.6) - 0.5, cloud(0.012, 43, 4, 0.6) - 0.5) * 0.007
bits2  = worley3d(q + bend, scale=130, seed=s + 45)                  # paint is brittle and breaks off in angular bits of two sizes
bits3  = worley3d(q + bend * 0.4, scale=360, seed=s + 46)
wave   = 0.0024 * (fbm3d(vec3(Q.x, Q.y, Q.z * 2.0), scale=1.1, octaves=3, gain=0.4, seed=s + 1).levels(0.28, 0.72) - 0.5) + 0.0003 * (cloud(0.14, 2, 2) - 0.5)
harsh  = 0.40 + 0.90 * cloud(0.20, 3, 4).smoothstep(0.22, 0.80)                            # here coarser, there finer
grains = worley3d(q + vec3(grit - 0.5, crumb - 0.5, grit - 0.5) * 0.0008, scale=420, seed=s + 4)
pebble = mix(0.5, 1 - grains.f1, fades(0.0024)) * 0.35 + 0.65 * cloud(0.0045, 5, 5, 0.62)
holes  = worley3d(q + bend * 0.5, scale=105, seed=s + 6)
spots  = (cloud(0.10, 7, 4) + 0.25 * (of(4) - 0.5) - 0.38).smoothstep(0, 0.16)
pit    = (0.40 * holes.id + 0.05 - holes.f1 + 0.16 * (crumb - 0.5)).smoothstep(0, 0.10) * (holes.id - 0.45).smoothstep(0, 0.1) * spots
gouge  = scratches3d(q, n, density=1.6, length=(0.02, 0.09), width=0.006, depth=(0.4, 1), spread=25, direction=(1, 1, 0.1), bundle_size=1, bundle_width=0.01, seed=s + 8)          # torn by the rolls, seldom
ground = rough_ * (0.00085 * harsh * (pebble - 0.52) - 0.00085 * pit * (0.5 + 0.5 * grit) - 0.0007 * gouge * crumb)

# ---- mill scale: a hard smooth skin. Before anybody painted, bites of it had come off, round ones of three sizes, close together here and few there; between them it stays as islands
# with a closed outline. Everything is a distance in metres (above 0 inside a bite), so the paint can lie round over every step, equally wide everywhere
thick_ = cloud(0.13, 10, 4, 0.55) + 0.30 * (cloud(0.035, 11, 3, 0.55) - 0.5) - 0.40 * (mill - 0.45) + 0.16 * (of(5) - 0.5)
ragged = 0.0022 * (crumb - 0.5) + 0.0007 * (cloud(0.0028, 12, 3, 0.6) - 0.5)
def bites(cell, k, more):
    w = worley3d(q + bend * 1.3, scale=1 / cell, seed=s + k)
    return (clamp(0.95 * (thick_ - 0.36 + more) + 0.42 * (fract(w.id * 7.3) - 0.5), -0.5, 0.52) - w.f1) * cell
gone_a = max(max(bites(0.030, 13, 0.00), bites(0.017, 14, 0.04)), bites(0.0085, 15, 0.02))
gone_s = max(gone_a, 0.05 * (thick_ - 0.86)) + ragged                # and here and there all of it
lip    = max(0.0005, 1.2 * thing.pixel)
skin1  = 1 - (gone_s / lip).smoothstep(-1, 1)
skin2  = 1 - ((gone_s + 0.0005 + 0.0075 * cloud(0.02, 16, 3, 0.55) - 0.0025) / lip).smoothstep(-1, 1)        # it lay in two layers; the upper one broke further back
flat_  = 0.00034 * skin1 + 0.00016 * skin2 + 0.00005 * (crumb - 0.5)
def torn(x, wide): return (x / (wide + 5 * thing.pixel)).smoothstep(-0.5, 0.5)

# ---- its sides were cut with a torch: a fine line for every beat of the flame, drawn back towards the far face, and a gouge where the hand stopped
side   = split_vec3(thing.cut_side(0.09))
sawn   = side.z.smoothstep(0.4, 0.9) * cutting.smoothstep(0, 0.2)
at_    = side.x + 2.2 * side.y * side.y + 0.0016 * (cloud(0.02, 20, 3) - 0.5) + 11.0 * one
def beat(size, k, o=3, tall=0.10): return fbm3d(vec3(at_, side.y * tall, 0.37), scale=1 / size, octaves=o, gain=0.62, seed=s + k).levels(0.28, 0.72)
stops  = (beat(0.10, 23, 3, 0.02) - 0.70).smoothstep(0, 0.09) * (0.4 + 0.6 * (side.y / 0.03).smoothstep(0, 1))
drag   = cutting * (0.0021 * (beat(0.0075, 21) - 0.5) + 0.0014 * (beat(0.028, 22, 2, 0.35) - 0.5) - 0.0016 * stops + 0.00012 * (crumb - 0.5))

steel  = mix(ground, drag, sawn)
scale_ = mix(flat_, -1.0, sawn)
body   = max(steel, scale_)
mean_  = mix(0.00016, 0.0, sawn)
proud  = clamp((body - mean_) / mix(0.00042, 0.0014, sawn), -1, 1)    # what stands out is worn first, what lies low keeps its paint and its dirt

# ---- three thin coats. They follow what lies below and fill its finest grain
orange = mix(0.5, cloud(0.0028, 30, 2, 0.4), fades(0.0028))
pass_  = fbm3d(vec3(Q.x * 0.22, Q.y * 0.22, Q.z), scale=4.2, octaves=3, gain=0.45, seed=s + 31).levels(0.28, 0.72)          # one pass of the gun over the other
dry    = (cloud(0.35, 32, 4) - 0.55).smoothstep(0, 0.25)            # here it was sprayed from too far off, and lies like dust
primer = 0.00008                                                    # with every overhaul another coat: together about 0.4 mm
older  = 0.00012 + 0.00004 * cloud(0.06, 33, 3)
top    = 0.00018 + 0.00004 * (pass_ - 0.5)

# ---- where it gets knocked: edges and corners in runs with clean stretches between; branches and boots on what is open
edge   = max(thing.edges, 0.45 * thing.corners.smoothstep(0.4, 0.95))
runs   = 0.60 * cloud(0.07, 50, 4, 0.55) + 0.50 * cloud(0.40, 51, 3)
knock  = edge.smoothstep(0.08, 0.72) * (0.10 + 1.15 * runs.smoothstep(0.28, 0.85))
open_  = (1 - thing.hollows.smoothstep(0.05, 0.4)) * thing.ao.smoothstep(0.25, 0.6)
bite   = 0.42 * (cloud(0.030, 48, 3, 0.5) - 0.5) + 0.26 * (bits2.id - 0.5) + 0.12 * (bits3.id - 0.5) + 0.14 * (crumb - 0.5)          # whole flakes, not specks
field  = knock + bite * (0.25 + 0.55 * edge) + 0.16 * proud * (0.3 + edge) - (1.21 - 0.80 * worn)

# ---- water from snow that lay on what looks up under an open sky. It stands there and runs down from there: the paint lifts in large patches, and what is below rusts
settled = n.z.smoothstep(0.20, 0.80) * thing.sky.smoothstep(0.15, 0.70)
under_  = thing.edges * (0 - n.z).smoothstep(0.05, 0.50)             # drops hang at the lower edge
watered = clamp(max(max(0.75 * settled, thing.runs(0.40)), max(0.6 * thing.hollows, 0.9 * under_)), 0, 1)
pools   = fbm3d(q, scale=2.3, octaves=6, gain=0.60, seed=s + 110).levels(0.28, 0.72)           # an open wall that only got splashed keeps its paint
soaked  = mix(-1.0, 0.85 * pools + 0.55 * watered + 0.26 * cloud(0.060, 111, 5, 0.65) + 0.16 * cloud(0.015, 119, 4, 0.65) + 0.06 * (bits2.id - 0.5) - (1.34 - 0.24 * melt), melt.smoothstep(0, 0.05))       # above 0 the rust has lifted the paint off
blister = worley3d(q + bend, scale=40, seed=s + 117)                 # ahead of that single blisters burst, the more the closer
burst   = mix(-1.0, 0.10 + 0.24 * fract(blister.id * 13) - blister.f1 + 0.16 * (crumb - 0.5), (0.55 * soaked.smoothstep(-0.32, 0.02) - blister.id).smoothstep(0, 0.01))       # far below 0 where there is none: the paint there is whole
field   = max(field, max(7 * soaked, 2.5 * burst - 0.0005))          # it breaks off at a clear edge, the coats show for some millimetres only
# ---- a blast comes last of all and takes everything off
scorch_at   = p
scorch_from = vec3(burn_x, burn_y, burn_z)
scorch_size = burn
scorch_edge = edge
scorch_seed = s
use("shared/scorch.pat")
field   = max(mix(-9.0, field, worn.smoothstep(0, 0.03)), 0.5 * scorch_gone)            # new paint is whole, unless it was hit
off1   = torn(field + 0.150 + 0.08 * (cloud(0.022, 49, 3) - 0.5), 0.005)       # the top coat
off2   = torn(field + 0.085 + 0.05 * (bits2.id - 0.5), 0.005)       # the older one
off3   = torn(field, 0.005)               # and the primer
single = worley3d(q + bend * 0.5, scale=0.30 / chip, seed=s + 52)    # a stone, a tool: single chips on open faces, few, and several where it was hit; most are only millimetres wide
small  = fract(single.id * 37)
hit    = (0.03 + 0.30 * small * small * small - single.f1 + 0.16 * (crumb - 0.5) + 0.20 * (bits3.id - 0.5)) * (single.id - 0.955 + 0.07 * (worn - 0.4) + 0.16 * (cloud(0.45, 53, 3) - 0.56)).smoothstep(0, 0.002) * open_ * worn.smoothstep(0, 0.1)
hit1   = torn(hit - 0.005, 0.006)
hit3   = torn(hit - 0.040, 0.006)                                   # a stone goes through all coats at once: steel in the middle, the coats only as a thin rim
twigs  = scratches3d(q, n, density=70 * worn, length=(0.03, 0.30), width=0.0009, depth=(0.2, 1), direction=(1, 1, 0.25), spread=32, bundle_size=7, bundle_width=0.05, seed=s + 54) * open_
deep_  = scratches3d(q, n, density=7 * worn, length=(0.03, 0.16), width=0.0016, depth=(0.5, 1), direction=(1, 1, 0.4), spread=60, bundle_size=2, bundle_width=0.012, seed=s + 55) * open_
rubbed = (0.55 * cloud(0.22, 56, 6, 0.62) + 0.35 * cloud(0.02, 57, 4, 0.7) + 0.30 * proud + 0.55 * edge - 1.02 + 0.45 * worn).smoothstep(0, 0.35) * open_ * worn.smoothstep(0, 0.2)     # worn thin, not through

# ---- somebody goes round with a pot of paint and a brush, and covers the worst of it. Later knocks go through that too
wipe   = fbm3d(vec3(Q.x * 0.12, Q.y * 0.12, Q.z), scale=190, octaves=4, gain=0.7, seed=s + 58).levels(0.28, 0.72)            # hairs of the brush
spread = 0.60 * cloud(0.11, 59, 3, 0.45) + 0.40 * cloud(0.60, 60, 2) + 0.16 * edge + 0.10 * (wipe - 0.5) + 0.05 * (crumb - 0.5) - (0.86 - 0.09 * patches)
brush  = torn(spread, 0.010) * patches.smoothstep(0, 0.1) * wall
ridge  = brush * (1 - (spread / 0.03).smoothstep(0, 1))              # it is thickest where the brush stopped
off1   = off1 * (1 - brush * (1 - torn(field - 0.03, 0.012)))
off2   = off2 * (1 - brush * (1 - torn(field - 0.05, 0.012)))
off3   = off3 * (1 - brush * (1 - torn(field - 0.06, 0.012)))

# ---- how much is left of the coats, metres from the metal: what that reaches into is what one sees
gone1  = max(max(off1, hit1), 0.85 * deep_.smoothstep(0.35, 0.7))
gone2  = max(off2, hit3)
gone3  = max(off3, hit3)
coat1  = top * (1 - gone1) * (1 - 0.35 * rubbed)
coat2  = older * (1 - gone2) * (1 - 0.8 * deep_.smoothstep(0.75, 0.9))
coat3  = primer * (1 - gone3)
extra  = brush * (1 - gone1) * (0.00006 + 0.00005 * (wipe - 0.5)) + 0.00004 * ridge * (1 - gone1)
film_  = coat1 + coat2 + coat3 + extra
smooth_ = 0.00008 * peel * (orange - 0.5) * (1 - gone1) * (1 - 0.7 * brush) + 0.00002 * dry * (grit - 0.5) * (1 - gone1)

# ---- rust: where the steel is open, first in its pits and at the border of the paint; brown water runs down from there
bare   = gone3
young  = cloud(0.012, 70, 6, 0.75)
eaten  = bare * (0.45 * young + 0.35 * cloud(0.10, 71, 3) + 0.25 * (0.5 - proud) + 0.20 * (grit - 0.5) + 0.85 * rust - 0.30 * edge - 0.42).smoothstep(0, 0.22) * rust.smoothstep(0, 0.1)
eaten  = max(eaten, bare * max(soaked.smoothstep(0, 0.02), burst.smoothstep(0, 0.02)) * rust.smoothstep(0, 0.1)) * (1 - scorch_char)        # fresh steel has not rusted yet
run_at   = p
run_dir  = n
run_from = thing.run_start(0.60)
run_near = thing.runs(0.60)
run_much = clamp((0.75 * rust + 0.30 * melt) * (1.6 * fbm3d(run_from, scale=5, octaves=3, gain=0.5, seed=s + 72).levels(0.28, 0.72) - 0.10), 0, 0.9) * rust.smoothstep(0, 0.2)       # only below what rusts
run_long = 0.16 + 0.22 * rust + 0.16 * melt
run_wide = 0.005
run_seed = s
use("shared/runs.pat")
lane   = fbm3d(vec3(Q.x, Q.y, Q.z * 0.02), scale=70, octaves=4, gain=0.6, seed=s + 73).levels(0.32, 0.70)
broad  = fbm3d(vec3(Q.x, Q.y, Q.z * 0.03), scale=13, octaves=4, gain=0.55, seed=s + 74).levels(0.30, 0.70)
brown  = clamp(run_streams * (0.75 + 0.5 * (crumb - 0.5)) + 0.45 * run_veil * young, 0, 1)
stain  = (1 - (abs(field) / 0.10).smoothstep(0.2, 1)) * (1 - bare) * rust * young * edge * 1.2      # and it has got a little into the paint beside it

# where it stood long: the rust of bare steel, older the further in
rust_at    = q
rust_seed  = s
rust_chip  = chip
rust_big   = big
rust_much  = rust
rust_reach = 0.7 + max(14 * max(soaked, 0.25 * burst), 2 * field)
use("shared/rust.pat")
halo   = max((soaked + 0.13).smoothstep(0, 0.13), 0.9 * (burst + 0.10).smoothstep(0, 0.10)) * (0.4 + 0.6 * crumb)            # the paint beside it is brown
halo   = halo * (1 - bare) * rust.smoothstep(0, 0.3) * melt.smoothstep(0, 0.05)

# ---- sun, rain, dust
sun    = worn * (0.25 + 0.75 * thing.sky) * (0.55 + 0.9 * cloud(0.30, 80, 6, 0.62))
far    = thing.runs(0.9)
washed = far * broad.smoothstep(0.45, 0.85) * (0.6 + 0.4 * lane) * wall                            # clean lanes below ledges and bolts, with dirt on both sides
dregs  = far * (1 - abs(broad - 0.45) / 0.14).smoothstep(0, 1) * wall * (0.5 + 0.5 * lane)
seat   = max(thing.hollows, (1 - thing.ao).smoothstep(0.10, 0.80) * 0.8)
step_  = max(torn(field + 0.02, 0.01) * (1 - (field / 0.05).smoothstep(0, 1)), torn(hit - 0.035, 0.01) * (1 - torn(hit - 0.07, 0.02))) * gone1      # along the foot of a broken coat, where no cloth gets
grime  = clamp((0.35 * step_ + seat * (0.5 + 0.7 * cloud(0.05, 81, 5, 0.6)) + 0.35 * dregs + 0.20 * (0.4 - proud) + 0.20 * (crumb - 0.5) + 0.7 * dirt - 0.62).smoothstep(0, 0.65), 0, 1) * dirt.smoothstep(0, 0.1)
lies   = clamp((thing.sky * (0.75 + 0.4 * cloud(0.20, 82, 6, 0.6)) - 0.18 * proud + 0.14 * (grit - 0.5) + 0.35 * seat * thing.sky - (1.02 - 0.75 * dust)).smoothstep(0, 0.7), 0, 1) * dust.smoothstep(0, 0.1)
shows  = 0.22 + 0.78 * light.smoothstep(0.08, 0.26)              # the same dust stands out far more on a dark paint than on a sand coloured one
rest_  = clamp(0.10 + max(n.z.smoothstep(0.15, 0.80), seat), 0, 1)     # dust stays where it can lie or is sheltered; next to none on an open upright face
bed    = max((gone_s / 0.0035).smoothstep(0, 1), 0.5 * pit) * (1 - sawn) * (0.55 + 0.45 * (0.55 - pebble).smoothstep(-0.2, 0.3)) * rest_        # in the bites, thinning out over 3 mm towards their borders
film2  = clamp(dust * (0.30 + 0.45 * cloud(0.5, 83, 6, 0.6) - 0.35 * shows * proud - 0.55 * washed + 0.30 * seat - 0.25 * rubbed), 0, 1) * 0.55       # a breath of it on every wall, most in what lies low

# ---- mud: thrown up from below, thick in corners and on ledges, thinner higher up; dry, so it has crumbled off again where it is open
low_   = mix(0.0, clamp(1 - P.z / max(mud, 0.01), 0, 1), mud.smoothstep(0, 0.05))
drops  = worley3d(q + bend, scale=60, seed=s + 90)
splash = (0.32 + 0.4 * low_ - drops.f1 - 0.35 * (1 - drops.id)).smoothstep(0, 0.12)
muddy  = 1.25 * low_ + 0.40 * low_.smoothstep(0, 0.2) * seat + 0.45 * (cloud(0.13, 91, 6, 0.62) - 0.5) + 0.22 * (crumb - 0.5) + 0.25 * splash * low_ - 0.25 * edge - (1.18 - 0.75 * dirt)
clod   = min(muddy * 0.012, 0.0016 + 0.0012 * (cloud(0.02, 92, 5, 0.6) - 0.5)) * dirt.smoothstep(0, 0.1) + 0.00022 * (grit - 0.5) - 0.0002
clod   = mix(-1.0, clod, low_.smoothstep(0, 0.03))

# ---- colour, last
tone   = base.albedo * (1 + uneven * (0.12 * (of(6) - 0.5) + 0.08 * (pass_ - 0.5) + 0.22 * (cloud(0.18, 100, 6, 0.65) - 0.5) + 0.06 * (grit - 0.5))) * mix(color(1, 1, 1), mix(color(1.05, 0.99, 0.90), color(0.94, 1.01, 1.08), cloud(0.26, 107, 5, 0.6)), uneven)
fresh  = tone * mix(color(0.86, 0.90, 0.84), color(1.10, 1.06, 1.04), of(7) * 0.5 + 0.5 * cloud(0.7, 101, 2)) * (0.94 + 0.10 * wipe)        # touched up from another tin
rimmed = clamp((1 - abs(gone_s + 0.0010) / 0.0016).smoothstep(0, 1) * (1 - sawn) * worn.smoothstep(0, 0.2) * (0.35 + 0.8 * cloud(0.05, 108, 4)), 0, 1)     # on the lips of the scale it is thin, and rubbed pale first
sunk   = (1 - skin1) * (1 - sawn) * (0.45 + 0.55 * (0.55 - pebble).smoothstep(-0.2, 0.3)) + 0.6 * pit * (1 - sawn)                                                             # wet dirt stays in the bites
faded  = mix(mix(tone, fresh, brush), mix("#7c8076", "#aba595", light.smoothstep(0.08, 0.26)), clamp(0.34 * sun + 0.10 * rubbed + 0.08 * dry + 0.26 * rimmed * shows, 0, 0.6))
paint  = mix(faded, "#c3bdae", clamp(0.42 * twigs + 0.25 * deep_ * (1 - gone1), 0, 0.6))
second = mix(mix("#8a8468", "#4b5140", light.smoothstep(0.08, 0.26)), base.albedo, 0.25) * (0.86 + 0.28 * crumb)                       # a dark paint lies on a sand coloured one, a light one on olive
first_ = under.albedo * (0.80 + 0.22 * young + 0.20 * grit)
metal_ = mix(mix("#4a4744", "#7d7a76", grit * 0.5 + 0.5 * cloud(0.004, 102, 4, 0.7)), "#3a3634", skin1 * 0.7 * (1 - edge))              # mill scale is blue black
rusty  = mix(mix("#2e1e18", "#5a3a29", young), "#80532f", (cloud(0.006, 103, 5, 0.8) + 0.3 * (grit - 0.5) - 0.62).smoothstep(0, 0.25)) * (0.75 + 0.5 * grit)
iron   = mix(metal_ * scorch_tint, mix(rusty, rust_colour, melt.smoothstep(0, 0.05)), eaten)

def seen(a, b): return (a - b).smoothstep(-0.000012, 0.000012)
on3    = seen(coat3, 0.000035)
on2    = seen(coat2, 0.000050)
on1    = seen(coat1 + extra, 0.000070)
clean  = mix(mix(mix(iron, first_, on3), second, on2), paint, on1)
clean  = mix(clean, clean * mix(color(0.66, 0.47, 0.33), color(0.17, 0.14, 0.12), scorch_char.smoothstep(0.35, 0.95)) * (0.75 + 0.5 * scorch_grain), scorch_char * on3)          # paint goes brown, then black
gloss  = mix(mix(mix(mix(0.46 + 0.14 * grit, 0.88, eaten), under.roughness, on3), 0.74, on2), clamp(base.roughness + 0.10 * uneven * (cloud(0.06, 104, 6, 0.7) - 0.5) + 0.05 * dry - 0.10 * rubbed + 0.22 * sun + 0.06 * (grit - 0.5) - 0.03 * brush, 0.2, 1), on1)
wet    = mix(clean, clean * color(0.50, 0.41, 0.33), clamp(0.80 * grime + 0.35 * dirt * sunk * (0.6 - pebble).smoothstep(0, 0.4), 0, 1))
stained = mix(wet, mix("#5a3219", mix("#8f5a2c", "#a5632c", melt.smoothstep(0, 0.05)), young), clamp(0.55 * stain + 0.75 * halo, 0, 0.8))
rinsed = clamp(1.3 * brown, 0, 1) * (1 - bare)
stained = stained * mix(mix(color(1, 1, 1), color(0.80, 0.52, 0.27), rinsed.smoothstep(0, 0.5)), color(0.42, 0.19, 0.075), rinsed.smoothstep(0.40, 1.0))       # a thin film of rust is yellow brown, a thick one dark
powder = mix("#9a8c74", "#b1a48c", crumb)
dusty  = mix(stained, powder, (1 - scorch_char) * clamp(0.55 * lies + 0.55 * film2 + 0.33 * dust.smoothstep(0, 0.5) * bed * (1 - 0.6 * washed) * cloud(0.09, 109, 5, 0.6), 0, 0.8))
soil   = mix(mix("#5f4f3c", "#8d7a60", 0.5 * cloud(0.03, 105, 6, 0.7) + 0.5 * grit), "#a3927a", 0.35 * cloud(0.12, 106, 4))

relief_ = body + film_ + smooth_ + scorch_rise * on3 + 0.00003 * eaten * (young + grit) + eaten * rust_rise * melt.smoothstep(0, 0.05)
on_    = (clod - (body - mean_) * 0.6).smoothstep(-0.00006, 0.00006)
shown  = (1 - on_) * on1                                            # the skin of the binder is only on whole paint; sun and dust take it, hands and boots polish it
coat_weight = clamp(shown * (1 - max(scorch_char, scorch_soot)) * (1 - 0.8 * sun) * (1 - lies) * (1 - 0.7 * film2) * (1 - grime) * (0.7 + 0.6 * rubbed + 0.5 * brush), 0, 1)
specular_weight = clamp(1 - 0.75 * max(scorch_soot, max(eaten * (1 - on1), on_), max(0.8 * lies, 0.5 * grime)), 0, 1)      # rust, dirt and dust are full of holes


# ---- wet where the water still runs
damp   = clamp(1.4 * thing.runs(0.45) * lane + 0.5 * settled, 0, 1) * melt.smoothstep(0, 0.1)
dry_c  = clamp(mix(mix(dusty, soil, on_), "#171412", scorch_soot), 0, 1)
dry_r  = clamp(mix(mix(gloss, 0.92, clamp(0.6 * grime + 0.8 * lies + 0.5 * film2 + 0.4 * brown, 0, 1)), 0.96, on_) + 0.35 * max(scorch_soot, scorch_char), 0.05, 0.97)

material(base=surface(albedo=dry_c * mix(1, 0.66, damp), roughness=mix(dry_r, 0.30, 0.6 * damp), metallic=(1 - on3) * (1 - on2) * (1 - on1) * (1 - eaten) * (1 - 0.8 * lies) * (1 - on_) * (1 - 0.85 * scorch_soot), height=wave + relief_ + max(clod, 0) * on_))
