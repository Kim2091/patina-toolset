# Rust on steel: the one that every recipe uses, with use("shared/rust.pat"). A recipe says where it is and how far it has come, and never how rust looks.
# It needs, set before the use line:
#   rust_at     the place, metres (thing.position, or moved for each plate)
#   rust_seed   a number
#   rust_chip   how wide a typical nick is, metres: the measure of its plates and lumps
#   rust_big    how large the whole thing is, metres
#   rust_much   0 none, 1 as much as there can be
#   rust_reach  how far behind its rim a place lies, in chips: below 0 not reached yet, 0 to 0.3 young and orange, above 1 old and dark
# It gives: rust_there, rust_colour, rust_rough, rust_rise (metres); round it rust_pins, rust_pin_colour (first single specks) and rust_blush (the metal goes brown and dull).
def rust_cloud(size, k, octaves=5, gain=0.5): return fbm3d(rust_at, scale=0.6 / size, octaves=octaves, gain=gain, seed=rust_seed + k).levels(0.28, 0.72)
rust_xyz    = split_vec3(rust_at)
rust_fine   = rust_cloud(rust_chip * 0.7, 12, 6, 0.68)
rust_age    = rust_reach + (rust_cloud(rust_chip * 2.2, 21, 7, 0.8) - 0.5) * 2.2 + (rust_fine - 0.5) * 0.9
rust_there  = rust_age.smoothstep(-0.05, 0.25) * rust_much.smoothstep(0, 0.05)
rust_old    = rust_age.smoothstep(0.1, 1.1)
rust_near   = rust_age.smoothstep(-3.2, 0.2) * 0.75 + 0.12 * rust_cloud(rust_big * 0.2, 29, 3)          # the closer to its rim the more single specks, a few everywhere
rust_prick  = worley3d(rust_at, scale=1.8 / rust_chip, seed=rust_seed + 27)
rust_speck  = worley3d(rust_at, scale=4.5 / rust_chip, seed=rust_seed + 30)
rust_pins   = max((1 - (rust_prick.f1 + (rust_fine - 0.5) * 0.15).smoothstep(0.08, 0.22)) * (rust_near - rust_prick.id).smoothstep(0, 0.12), (1 - rust_speck.f1.smoothstep(0.12, 0.30)) * (rust_near * 1.25 - rust_speck.id).smoothstep(0, 0.12)) * rust_much.smoothstep(0, 0.1)
rust_blush  = rust_age.smoothstep(-2.6, 0.1) * rust_much.smoothstep(0, 0.1) * (0.35 + 0.65 * rust_fine)
# old rust is a crust in thin plates; where a plate has broken off lies a fresh, lower place
rust_plate  = worley3d(vec3(rust_xyz.x + (rust_cloud(rust_chip * 1.1, 3, 5, 0.6) - 0.5) * rust_chip * 1.5, rust_xyz.y + (rust_cloud(rust_chip * 1.1, 4, 5, 0.6) - 0.5) * rust_chip * 1.5, rust_xyz.z + (rust_cloud(rust_chip * 1.1, 5, 5, 0.6) - 0.5) * rust_chip * 1.5), scale=0.95 / rust_chip, seed=rust_seed + 28)
rust_crust  = rust_old * (0.25 + 0.75 * rust_much)
rust_off    = (rust_plate.id - 1.0 + 0.24 * rust_crust + 0.25 * (rust_cloud(rust_chip * 0.8, 31, 5, 0.65) - 0.5)).smoothstep(0, 0.05) * rust_crust.smoothstep(0.1, 0.4)
rust_lumps  = worley3d(vec3(rust_xyz.x + (rust_cloud(rust_chip * 0.7, 32, 4) - 0.5) * rust_chip * 0.6, rust_xyz.y + (rust_cloud(rust_chip * 0.7, 33, 4) - 0.5) * rust_chip * 0.6, rust_xyz.z + (rust_cloud(rust_chip * 0.7, 34, 4) - 0.5) * rust_chip * 0.6), scale=1.3 / rust_chip, seed=rust_seed + 35)
rust_heap   = (1 - rust_lumps.f1.smoothstep(0.08, 0.60)) * (0.35 + 0.65 * rust_lumps.id) * (0.4 + 0.6 * rust_cloud(rust_chip * 2.5, 36, 4, 0.6))      # rust takes up more room than steel: the crust swells into lumps
rust_lip    = rust_plate.edge.smoothstep(0.0, 0.10)
rust_grit   = fbm3d(rust_at, scale=3200, octaves=2, gain=0.9, seed=rust_seed + 60).levels(0.25, 0.75)           # single grains, 0.1 to 0.3 mm
rust_grain  = clamp(0.5 + 0.9 * (rust_cloud(0.0011, 42, 4, 0.95) - 0.5) + 0.7 * (rust_grit - 0.5), 0, 1)
rust_mottle = clamp(0.5 + 1.2 * (rust_cloud(rust_chip * 0.9, 41, 7, 0.88) - 0.5) + 0.35 * (rust_grain - 0.5), 0, 1)       # straw to dark brown, at every size from 3 mm down
rust_pit    = (1 - worley3d(rust_at, scale=2.6 / rust_chip, seed=rust_seed + 44).f1.smoothstep(0.05, 0.28)) * rust_cloud(rust_chip * 4, 45, 5, 0.7).smoothstep(0.40, 0.75)
rust_young  = mix("#6e381c", "#b4743c", rust_mottle)
rust_aged   = mix(mix("#3a2925", "#78594c", rust_mottle), "#8a7b76", (rust_cloud(rust_chip * 3, 46, 6, 0.75) - 0.45).smoothstep(0, 0.4) * 0.55)      # a grey brown crust; orange only at its rim and where a plate has broken off
rust_colour = mix(mix(rust_young, rust_aged, clamp(rust_old * (1 - 0.8 * rust_off) + 0.25 * (rust_mottle - 0.5), 0, 1)), "#24140f", rust_pit * 0.75) * (0.75 + 0.5 * rust_grain) * mix(color(1, 1, 1), color(0.72, 0.50, 0.42), rust_off * rust_old) * (0.82 + 0.30 * rust_heap)
rust_rise   = 0.00004 + rust_crust * (0.00016 * (1 - rust_off) + 0.00004 * rust_lip + 0.00034 * rust_heap * (1 - 0.6 * rust_off)) + 0.00005 * rust_mottle - 0.00010 * rust_pit
rust_rough  = clamp(0.90 + 0.14 * (rust_grain - 0.5) - 0.08 * rust_crust * (1 - rust_off), 0.05, 1)
rust_pin_colour = mix("#4a2415", "#a8622f", rust_mottle)
