# A large steel casting out of a sand mould, under one thin sprayed coat. Built from the inside out: steel; the cast skin with the print of the sand, blow holes, scabs, cold laps and sand burnt on in inward corners;
# places where runners were cut off and ground; faces cut by a machine round pins and bolts; the coat, which fills the finest grain. Each is a body with a height of its own (metres), and what stands highest is seen.
# Then its life in order: the coat wears off the backs of the grains and off knocked edges, open steel rusts, oil creeps out below the joints, rain runs, dust lies on top, mud dries low down.
# The lines up to "how it is made" are filled in by m.stuff(..., worn=, dirt=, dust=, rust=). Lengths in metres.
base  = surface(albedo="#3b3e40", roughness=0.6, metallic=0, height=0)      # the coat when it was new
under = surface(albedo="#77767a", roughness=0.42, metallic=1)       # the steel
worn  = 0.35
dirt  = 0.4
dust  = 0.3
rust  = 0.0
chip  = 0.004                                                       # how wide a typical chip is
big   = 2.0                                                         # how large the whole thing is
s     = 0                                                           # another number: the same wear in other places
sand  = 1.0                                                         # how coarse the sand of the mould was: 0.5 a small neat casting, 1.5 a rough one
faults = 1.0                                                        # how much went wrong in the mould: scabs, laps, holes, burnt-on sand; 0 none, 2 a poor casting
ground = 1.0                                                        # how much of it was ground: 0 nothing, 2 many places
machined = 0.030                                                    # how wide the face is that is cut flat round pins and bolts, metres, and narrower on a thing below 1 m; 0 none
oil    = 1.0                                                        # how much grease creeps out of the joints: 0 none, 2 a leaking machine
parting = 1.0                                                       # how much is left of the seam between the two halves of the mould: 0 none, 2 a ridge all along
seam_at = 0.0                                                       # how far that seam lies beside the middle of the piece, metres: say it when it falls on an edge or out of sight
mud    = 0.10                                                       # how high mud was thrown up, as a share of the size of the whole thing; 0 none

# ------------------------------------------------------------ how it is made
p = thing.position
n = thing.normal_ws
P = split_vec3(p)
wall = 1 - abs(n.z).smoothstep(0.5, 0.85)

def cloud(size, k, octaves=5, gain=0.5):                            # patches about as large as size, 0 to 1
    return fbm3d(p, scale=0.6 / size, octaves=octaves, gain=gain, seed=s + k).levels(0.28, 0.72)
def seen_(size): return 1 - (thing.pixel / size).smoothstep(0.35, 1.0)       # what the picture is too coarse for melts into its mean

# ---- the print of the sand: grains of three sizes run together by the skin of the steel, soft wrinkles between them; single grains stand proud, others were torn out
dress  = worley3d(p + vec3(cloud(0.05, 735, 3) - 0.5, cloud(0.05, 736, 3) - 0.5, cloud(0.05, 737, 3) - 0.5) * 0.030, scale=11, seed=s + 738)
dressed = (cloud(0.38, 739, 3) - 0.70 + 0.10 * ground).smoothstep(0, 0.16) * clamp(ground * 10, 0, 1)      # the fettler went over it with the disc: broad shallow facets that meet in soft edges
# what carries a large casting from a few steps away: its walls gave way in broad waves, and the fettler's disc left facets as wide as a hand or an arm. A small part has none of it
large  = big.smoothstep(0.5, 1.8)
wide   = clamp(0.12 * big, 0.10, 0.36)
away   = (thing.edge_concave / 0.05).smoothstep(0.1, 0.95)            # near a machined face the pattern was true
plane  = worley3d(p + vec3(cloud(0.12, 742, 4) - 0.5, cloud(0.12, 743, 4) - 0.5, cloud(0.12, 744, 4) - 0.5) * 0.35 * wide, scale=1.6 / wide, seed=s + 745)
slow   = cloud(0.40 * wide, 746, 3, 0.45)
heave  = clamp(1.3 * plane.f1 * plane.f1 + 0.35 * slow, 0, 1)      # 0 in the hollow of a facet, 1 on the ridge between two
ledge  = large * away * wide * (0.048 * plane.f1 * plane.f1 + 0.016 * (slow - 0.5))      # 2 to 5 mm on 10 to 20 cm, with a kink between two facets: the sun catches it
ridge  = large * heave.smoothstep(0.45, 0.75)
drift  = (area - 0.5) * (1 - 0.85 * large)                           # clouds of 20 cm in colour and dirt are life on a small part and camouflage on a large one
area   = cloud(0.20, 700, 4, 0.55)                                   # the sand was not rammed equally hard everywhere
mid    = cloud(0.030, 701, 6, 0.62)
fine   = cloud(0.0045 * sand, 702, 4, 0.60)
grit   = fbm3d(p, scale=2400, octaves=2, gain=0.9, seed=s + 703).levels(0.25, 0.75)
bend   = vec3(fine - 0.5, cloud(0.0045 * sand, 704, 4, 0.60) - 0.5, cloud(0.0045 * sand, 705, 4, 0.60) - 0.5)
q      = p + bend * 0.0035 * sand
g1     = worley3d(q, scale=260 / sand, seed=s + 706)                 # 4 mm: lumps of sand
g2     = worley3d(q, scale=560 / sand, seed=s + 707)                 # 2 mm
g3     = worley3d(p + bend * 0.001, scale=1500 / sand, seed=s + 708) # single grains
swell  = cloud(0.013 * sand, 726, 3, 0.55)                           # and slow waves of about a centimetre
see1   = seen_(0.0038 * sand)
see2   = seen_(0.0018 * sand)
see3   = seen_(0.0007 * sand)
back1  = mix(0.30, (1 - g1.f1).smoothstep(0, 1) * g1.id, see1)     # round backs: no tips, no sharp valleys
back2  = mix(0.30, (1 - g2.f1).smoothstep(0, 1) * g2.id, see2)
back3  = mix(0.35, (1 - g3.f1) * g3.id, see3)
wrink  = fbm3d(q, scale=170 / sand, octaves=3, gain=0.55, seed=s + 709).levels(0.27, 0.73)
bits   = worley3d(p + bend * 0.006 + vec3(mid - 0.5, 0.5 - mid, mid - 0.5) * 0.010, scale=85, seed=s + 712)
where_ = (cloud(0.17, 713, 5, 0.62) + 0.12 * (bits.id - 0.5) + 0.10 * (fine - 0.5) - 0.80 + 0.07 * faults).smoothstep(0, 0.05) * clamp(faults, 0, 1)
proud  = (0.46 - g1.f1).smoothstep(0, 0.44) * (g1.id - 0.97 + 0.06 * loose_).smoothstep(0, 0.03) * see1
torn_  = (0.46 - g1.f1).smoothstep(0, 0.40) * (0.05 * where_ - g1.id).smoothstep(0, 0.02) * see1
loose_ = (0.6 * area + 0.55 * cloud(0.09, 730, 5, 0.6) - 0.52).smoothstep(0, 0.22)     # where the sand was loose it is coarse and full of holes; the rest is calm
nook   = max(1 - (thing.edge_concave / 0.016).smoothstep(0.1, 1), (0.5 - thing.curvature(0.03)).smoothstep(0.01, 0.12))      # inward corners, sharp or round: here the sand got hottest
calm   = cloud(0.32, 734, 3, 0.5)                                    # over 10 to 30 cm the print is strong here and nearly gone there
force  = (0.32 + 1.05 * calm.smoothstep(0.20, 0.75) + 0.40 * loose_ + 0.25 * nook) * (1 - 0.75 * dressed)
boost  = 1 + large * (1.1 * calm.smoothstep(0.35, 0.8) - 0.25)       # the lumps only: single grains that grew with them would stand out of the coat and rust
coarse = sand * force * boost * (0.00160 * (swell - 0.5) + 0.00060 * (wrink - 0.5) + 0.00030 * back1 + 0.0005 * proud - 0.0006 * torn_)
finest = sand * (0.25 + 0.75 * force) * (0.00013 * back2 + 0.00008 * back3 + 0.00003 * grit)

# ---- what went wrong in the mould
lumps  = 0.0080 * (cloud(0.34, 710, 2) - 0.5) + 0.0046 * (cloud(0.10, 711, 2) - 0.5) + dressed * 0.0060 * dress.f1 * dress.f1 + ledge              # its walls gave way a little
scab   = where_ * mix(-0.0008, 0.0009, (bits.id - 0.5).smoothstep(-0.10, 0.10)) * (0.76 - bits.f1).smoothstep(0, 0.60)           # the sand broke away in crumbs and lay down again beside it
flow   = fbm3d(p + bend * 0.004, scale=3.2, octaves=4, gain=0.42, seed=s + 714).levels(0.28, 0.72)
far_   = (flow - 0.52) * 0.19                                        # about metres to a line where two streams of steel met too cold
lapped = (cloud(0.24, 715, 3) - 0.62).smoothstep(0, 0.12) * clamp(faults, 0, 1)
lap    = lapped * (0.0006 * (1 - (abs(far_ - 0.002) / 0.0070).smoothstep(0, 1)) + 0.0004 * far_.smoothstep(-0.003, 0.004) * (1 - far_.smoothstep(0.006, 0.050)))
gas    = worley3d(p + bend * 0.0012, scale=26, seed=s + 716)         # blow holes, few, 2 to 7 mm wide
gas_   = (gas.id - 1.00 + 0.05 * faults + 0.20 * (cloud(0.35, 717, 3) - 0.5)).smoothstep(0, 0.03) * clamp(faults * 2, 0, 1)
hole   = gas_ * (0.0012 + 0.0028 * fract(gas.id * 57) - gas.f1 / 26 + 0.0006 * (fine - 0.5)).smoothstep(0, 0.0018)
pin1   = worley3d(p + bend * 0.0008, scale=105, seed=s + 718)        # pores in swarms, about 1 mm
swarm  = (cloud(0.14, 719, 4) - 0.73 + 0.05 * faults).smoothstep(0, 0.12) * clamp(faults * 2, 0, 1)
pore   = swarm * (pin1.id - 0.70).smoothstep(0, 0.05) * (0.0004 + 0.0007 * fract(pin1.id * 31) - pin1.f1 / 105).smoothstep(0, 0.0008) * seen_(0.0016)
sunk   = max(hole, pore)
burnt  = (nook * 0.75 + 0.55 * (mid - 0.5) + 0.35 * (area - 0.5) + 0.12 * (g1.id - 0.5) - 0.62 + 0.10 * faults).smoothstep(0, 0.55) * clamp(faults * 2, 0, 1)
crust  = burnt * (0.0004 + 0.0010 * back1 + 0.0007 * back2 + 0.0006 * mid)
mend   = worley3d(p + bend * 0.004 + vec3(mid - 0.5, 0.5 - mid, mid - 0.5) * 0.020, scale=3.4, seed=s + 727)
mended = (0.016 + 0.022 * fract(mend.id * 71) - mend.f1 / 3.4).smoothstep(0, 0.003) * (mend.id - 0.86 + 0.06 * faults).smoothstep(0, 0.02) * clamp(faults * 2, 0, 1)      # a hole that was welded shut or filled, and rubbed smooth
skin_  = lumps + (scab + lap) * (1 - mended) + crust

# ---- a stub of a runner stood here. It was cut off and ground nearly flush, one touch of the disc beside the other, each a little tilted
stub   = worley3d(p + vec3(mid - 0.5, 0.5 - mid, 0) * 0.02, scale=1.9, seed=s + 720)
half   = split_vec3(thing.grain).y - seam_at                                   # metres from a level through each loose piece that halves its thinnest direction: here the two halves of the mould met
seam   = (1 - (abs(half + 0.004 * (cloud(0.12, 728, 3) - 0.5) + 0.0016 * (fine - 0.5)) / (0.0042 + 0.0040 * large)).smoothstep(0.10, 1)) * clamp(parting, 0, 1)
strong = cloud(0.16, 729, 3) + 0.25 * (parting - 1)                  # steel ran out into the gap here more, there less
stubs  = (stub.id - 0.86 + 0.20 * ground).smoothstep(0, 0.02) * clamp(ground * 10, 0, 1)
left   = max(0.0032 * stubs * (1 - (stub.f1 / (0.10 + 0.13 * fract(stub.id * 13))).smoothstep(0.55, 1.15)), seam * (0.0013 + 0.0014 * large) * (strong + 0.20 * large - 0.25).smoothstep(0, 0.5) * (1 - 0.8 * dressed) * (1 - thing.corners.smoothstep(0.2, 0.7)))
touch  = worley3d(p + vec3(mid - 0.5, mid - 0.5, 0.5 - mid) * 0.012, scale=24, seed=s + 721)
disc1  = worley3d(p, scale=3.6, seed=s + 722)
disc2  = worley3d(p, scale=3.1, seed=s + 723)
turn_  = mix(disc1.f1 / 3.6, disc2.f1 / 3.1, (touch.id - 0.5).smoothstep(-0.01, 0.01))            # metres from the middle of the disc: its grit leaves arcs
arc    = mix(0.5, fbm3d(vec3(turn_, touch.id * 0.1, 0.002 * area), scale=420, octaves=3, gain=0.75, seed=s + 724).levels(0.28, 0.72), seen_(0.0014))
flat_  = 0.0012 + 0.0012 * (cloud(0.055, 741, 2) - 0.5) + 0.0005 * (touch.f1 - 0.5) + 0.00022 * (arc - 0.5) + lumps

# ---- cut by a machine: flat faces round whatever goes through, with the rings of the tool. The shape tells: exactly level or upright, and close to where another part sits on it
true_  = max(max(abs(n.x), abs(n.y)), abs(n.z)).smoothstep(0.9990, 0.9998)
face_  = min(machined, 0.03 * big)                                  # on a part of 30 cm a washer is followed by 9 mm of it, not by 30
faced  = true_ * (1 - (thing.edge_touch - face_).smoothstep(0, 0.0006)) * clamp(machined * 1000, 0, 1)
ring   = mix(0.5, fbm3d(vec3(thing.edge_touch, 0, 0), scale=900, octaves=3, gain=0.8, seed=s + 725).levels(0.28, 0.72), seen_(0.0012))
bright_ = -0.0016 * clamp(face_ / 0.030, 0.3, 1) + 0.00003 * (ring - 0.5)

# ---- steel and coat: the coat lies in the finest grain and is thin on every back
even   = 1 - 0.85 * mended
raw    = skin_ + left + (coarse + finest) * even - 0.0030 * hole - 0.0008 * pore
smooth_ = skin_ + left + coarse * even + max(0.30 * finest * even + 0.00009 + 0.00005 * large, finest * even + 0.000045 - 0.0004 * worn.smoothstep(0, 0.2)) - 0.0026 * hole - 0.0006 * pore
cut_   = (raw - flat_).smoothstep(-0.00008, 0.00008) * (left / 0.0010).smoothstep(0.4, 1)         # here the disc reached it: as ragged as the grain that stood there
steel_ = mix(mix(raw, flat_, cut_), bright_, faced)

# ---- worn: hands, boots and other parts take the coat off what sticks out, first the backs of the grains
edge_  = max(max(1 - (thing.edge_convex / 0.004).smoothstep(0.1, 1), 0.85 * thing.edges), 0.40 * thing.corners.smoothstep(0.2, 0.95))
runs_  = 0.60 * cloud(0.07, 730, 4, 0.55) + 0.50 * cloud(0.40, 731, 2)
knock  = edge_ * runs_.smoothstep(0.30, 0.80)
high_  = 0.40 * back1 + 0.35 * back2 + 0.35 * proud + 0.20 * wrink   # how far a grain stands out, 0 to about 1
chips  = worley3d(p + bend * chip * 1.2, scale=0.6 / chip, seed=s + 732)
rim    = (1 - ((thing.edge_convex + 0.0022 * (fine - 0.5)) / 0.0021).smoothstep(0.35, 1)) * (runs_ + 0.9 * worn - 0.76).smoothstep(0, 0.12) * worn.smoothstep(0, 0.1)     # the edge itself, a millimetre or two wide, here and there
bite   = (knock + 0.45 * (chips.id - 0.5) + 0.25 * (fine - 0.5) - (1.12 - 0.80 * worn)).smoothstep(0, 0.05) * worn.smoothstep(0, 0.05)
stray  = (chips.id - 0.988 + 0.012 * worn).smoothstep(0, 0.003) * (0.55 - chips.f1).smoothstep(0, 0.1) * worn.smoothstep(0.1, 0.4) * (edge_ + 0.4 * thing.sky).smoothstep(0.15, 0.6)
rubbed = max(0.95 * rim, 0) + (1 - 0.95 * rim) * (1.15 * knock + 0.45 * high_ * (1 - cut_) + 0.22 * (mid - 0.5) + 0.12 * (grit - 0.5) - (1.12 - 0.72 * worn)).smoothstep(0, 0.40) * worn.smoothstep(0, 0.05)
coat_  = mix(mix(smooth_, flat_ + 0.00006, cut_), bright_ - 0.0002, faced) + 0.000015 * (mid - 0.5) - 0.00034 * rubbed.smoothstep(0.25, 1) - 0.00060 * max(bite, stray)
over_  = (coat_ - steel_).smoothstep(-0.00003, 0.00003)
over_  = mix(over_, 1 - max(max(bite, stray), 0.8 * rubbed), 1 - seen_(0.0022 * sand)) * (1 - faced)      # from afar single grains can not be told apart
bare_  = 1 - over_
relief_ = max(steel_, mix(steel_, coat_, over_))

# ---- rust: a thin brown breath where steel is open, thicker in pores
damp   = cloud(0.05, 740, 6, 0.70)
gather = clamp(nook + (max(thing.hollows, 1 - thing.ao) - 0.15).smoothstep(0, 0.4), 0, 1)      # water stands in hollows and under ledges: from afar rust is there and hardly anywhere else
brown  = clamp(max((bare_ * (1 - 0.55 * faced) * (1 - 0.9 * rim) * (0.45 + 0.9 * (damp - 0.3)) + rust * 1.1 - 0.80).smoothstep(0, 0.45) * bare_, max(hole, max(pore, torn_) * mix(1, gather, large)) * (damp + rust - 0.55).smoothstep(0, 0.3)), 0, 1) * rust.smoothstep(0, 0.12)
bleed  = (max(max(hole, pore * mix(1, gather, large)), 0.7 * bite) + 0.55 * thing.runs(0.05) * gas_ + 0.45 * nook * (mid - 0.3) + 0.5 * (damp - 0.5) * (1 - 0.6 * large) + 0.5 * rust - 0.68).smoothstep(0, 0.5) * rust.smoothstep(0, 0.3) * over_

# ---- oil and grease from the joints; rain; dust; mud
fast   = fbm3d(vec3(P.x, P.y, P.z * 0.04), scale=70, octaves=5, gain=0.62, seed=s + 750).levels(0.30, 0.70)
lane   = fbm3d(vec3(P.x, P.y, P.z * 0.06) + bend * 0.004, scale=14, octaves=6, gain=0.60, seed=s + 751).levels(0.30, 0.70)
joint  = 1 - ((thing.edge_touch + 0.006 * (mid - 0.5)) / 0.014).smoothstep(0.15, 1)
seep   = thing.runs(0.45) * thing.drips.smoothstep(0, 0.4) * (1 - 0.8 * faced)
wet    = (0.75 * joint + 0.85 * seep * (0.35 + 0.8 * lane) * wall + 0.30 * (fast - 0.5) * wall + 0.35 * (mid - 0.5) + 0.25 * drift - 0.12 * high_ + 0.50 * dirt - 0.82 - 0.08 * large + 0.12 * oil).smoothstep(0, 0.45) * dirt.smoothstep(0, 0.2) * clamp(oil * 2, 0, 1)
caked  = (wet * 1.2 * (1 - 0.7 * joint) + 0.5 * (mid - 0.5) + 0.4 * (fine - 0.5) + 0.35 * dust - 0.45).smoothstep(0, 0.4) * wet     # dust that stuck in it
rain   = wall * (0.55 * fast + 0.70 * lane + 0.35 * thing.drips - 0.78).smoothstep(0, 0.45) * dirt * (1 - wet)
low_   = 0.55 * (1 - high_) + 0.30 * (1 - grit) + 0.15 * (1 - fine)   # dirt keeps to the valleys between the grains
seat   = max(thing.hollows, 1 - thing.ao) + 0.45 * (mid - 0.5)
grime  = (0.65 * seat + 0.45 * nook + 0.45 * drift + 0.55 * (low_ - 0.5) + 0.75 * dirt - 0.62).smoothstep(0, 0.8) * dirt.smoothstep(0, 0.2)
settle = (thing.sky * (0.895 + 0.35 * drift) + 0.30 * thing.hollows * thing.sky + 0.40 * (low_ - 0.5) + 0.15 * (mid - 0.5) - (1.0 - 0.75 * dust)).smoothstep(0, 0.6) * dust.smoothstep(0, 0.1)
splash = worley3d(p + bend * 0.004, scale=60, seed=s + 755)
low    = 1 - (P.z / (mud * big + 0.0001)).smoothstep(0.2, 1.4)
muddy  = max((low * 1.1 + 0.55 * (mid - 0.5) + 0.60 * (area - 0.5) + 0.25 * (low_ - 0.5) + 0.35 * thing.hollows - 1.10 + 0.55 * dirt).smoothstep(0, 0.14), (0.45 * splash.id - splash.f1).smoothstep(0, 0.10) * (splash.id - 1.05 + 0.50 * low).smoothstep(0, 0.05)) * dirt.smoothstep(0, 0.2) * clamp(mud * 100, 0, 1)

# ---- colour
soaked = ((0.6 * calm + 0.7 * lane - 0.62).smoothstep(0, 0.35) * 0.55 * (1 - 0.85 * large) + 0.5 * thing.edges + 0.20 * ridge) * (1 - settle)       # oil that was wiped about has soaked in: half-gloss here, dull where dust lies
faded  = clamp(0.10 + 0.30 * thing.sky + 0.45 * drift + 0.25 * (mid - 0.5) + 0.35 * ridge, 0, 1) * worn      # the coat is thin and chalky on the kinks between facets
paint  = mix(base.albedo * color(0.94, 1.0, 1.08), "#858b90", 0.07 + 0.38 * large + 0.50 * faded) * (1 + (0.20 - 0.14 * large) * (cloud(0.5, 760, 5, 0.6) - 0.5)) * (0.94 + 0.12 * mid) * (0.93 + 0.14 * grit) * (0.90 + 0.22 * back2)
steel  = under.albedo * mix(0.55 + 0.25 * grit + 0.15 * mid, 0.80 + 0.22 * arc, cut_) * mix(color(1, 1, 1), color(0.92, 0.86, 0.80), 0.7 * damp)
steel  = mix(steel, "#b4b3b0", 0.85 * rim)                              # rubbed bright
steel  = mix(steel, mix(under.albedo, "#a4a7ab", 0.65) * (0.85 + 0.22 * ring), faced)
skinny = mix(steel, "#3a3634", 0.45 * (1 - cut_) * (1 - faced) * (1 - max(rubbed, rim)))                    # the skin that the mould burnt on is dark, rubbing brings the steel out
ferric = mix(mix("#33241d", "#573c2d", grit * 0.6 + damp * 0.4), "#2b1912", 0.7 * sunk) * (0.75 + 0.5 * fine)
gloss  = clamp(base.roughness + 0.10 * (mid - 0.5) + 0.10 * drift + 0.08 * (grit - 0.5) + 0.10 * faded + 0.16 * settle - 0.20 * soaked - 0.12 * rubbed, 0.05, 1)
shine  = mix(mix(under.roughness + 0.16 + 0.12 * grit - 0.26 * rim, under.roughness + 0.04 + 0.10 * arc, cut_), under.roughness + 0.06 + 0.10 * ring, faced)
soil   = mix("#2e271f", "#51463a", mid * 0.6 + grit * 0.4)
coat_weight = clamp(max(wet, 0.45 * soaked) * (1 - caked) * (1 - settle), 0, 1) * (1 - muddy)        # oil lies on it as a clear film with a shine of its own; paint, rust and dust have none
specular_weight = clamp(1 - 0.7 * brown - 0.6 * max(muddy, 0.7 * settle) - 0.5 * sunk - 0.35 * grime, 0.1, 1)      # what is full of tiny pits hardly shines

material(base=surface(albedo=mix(mix(skinny, ferric, brown), paint * (1 - 0.35 * sunk), over_), roughness=mix(mix(shine, 0.90, brown), gloss, over_), metallic=mix(under.metallic * (1 - brown), base.metallic, over_), height=relief_), layers=[
    layer("bleed", surface(albedo=mix("#4f301d", "#7d5434", damp), roughness=0.85, metallic=0), mask=bleed * 0.65, height=keep()),
    layer("grime", surface(albedo=soil * 0.62, roughness=0.86, metallic=0), mask=grime * 0.50 * (1 - 0.6 * faced), height=keep()),
    layer("rain", surface(albedo=mix("#5e594f", "#7b7467", fast), roughness=0.84, metallic=0), mask=rain * 0.32, height=keep()),
    layer("oil", surface(albedo=mix("#12100d", "#251f17", fine), roughness=clamp(0.30 + 0.25 * mid + 0.10 * grit, 0, 1), metallic=0), mask=wet * mix(0.55, 0.30, faced), height=keep()),
    layer("caked", surface(albedo=soil * (0.8 + 0.3 * fine), roughness=0.92, metallic=0), mask=caked * 0.75, height=add(thickness=0.0002)),
    layer("dust", surface(albedo=mix("#857d6f", "#a0988a", grit * 0.5 + fine * 0.5), roughness=0.97, metallic=0), mask=clamp(settle * (0.50 - 0.35 * nook) + 0.15 * dust.smoothstep(0, 0.5) * low_ * (1.0 + 0.8 * drift) * (1 - 0.8 * nook) * (1 - rubbed) * (1 - faced), 0, 1), height=keep()),
    layer("mud", surface(albedo=mix("#564a3a", "#85775f", mid * 0.5 + grit * 0.3 + fine * 0.2), roughness=0.96, metallic=0), mask=muddy, height=add(thickness=0.0008 + 0.0022 * mid + 0.0004 * fine)),
])
