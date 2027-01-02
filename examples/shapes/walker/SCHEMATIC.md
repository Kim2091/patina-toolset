# Heavy two-legged walker: how it works

One person, about 9 m high with the antenna, hull roof at 7.6 m, 7.4 m wide over the arms. An own design. Metres, z up, front -y.

## Bones
pelvis -> hip carrier (roll, axis y) -> thigh (pitch, axis x) -> shin (knee, axis x) -> cross piece (ankle pitch, axis x) -> foot (ankle roll, axis y) -> toes (hinge, axis x, passive).
Thigh 1.85, shin 2.00, ankle 1.05 above ground. The roll axis is 0.72 from the middle, the leg 0.70 further out.

| Joint | Range | Bearing | Actuator | Closed / stroke | Lever arm |
|---|---|---|---|---|---|
| hip roll | -16 .. +14 deg | pin along y through both walls of the pelvis, a bolted cap at each end | cylinder 190 mm bore; the two cross behind the apron, one before the other | 1.06 / 0.36 | 0.58 .. 0.64 |
| hip pitch | -55 .. +10 | axle 0.9 wide, held on both sides: by the carrier inside and by the outer arm | 200 mm, on the outer arm, to the outside of the thigh | 1.46 / 0.81 | 0.41 .. 0.91 |
| knee | 12 .. 85 | boss of the thigh between two cheeks of the shin, caps outside | 250 mm, behind the knee: it pushes to straighten the leg, so gravity keeps it under pressure | 1.37 / 0.87 | 0.56 .. 0.69 |
| ankle pitch and roll | -36 .. +24, +-16 | cross piece: pitch pin in the fork of the shin, roll pin in the ears of the foot | two of 180 mm behind the shin: both together = pitch, against each other = roll | 1.42 / 0.87 | 0.48 .. 0.72 |
| toes | -30 .. +5 | three knuckles on a pin | none, they follow the ground | | |
| torso | +-60 | slewing ring 1.6 across with 60 teeth | two motors in the hull, their pinions show under it | | |
| shoulder | -22 .. +28 | drum on a neck of the hull | 120 mm between hull and crank | 0.80 / 0.40 | 0.26 |
| elbow (weapon) | -18 .. +32 | eye of the arm between two ears of the weapon | 120 mm behind the arm | 0.83 / 0.42 | 0.33 |

A cylinder must be at least as long, run in, as its stroke plus piston, gland and both eyes. A search over the eye places looked for the largest smallest lever arm under that rule; `lib.cylinder()` refuses to draw one
outside its stroke, so a pose with a rod that leaves its barrel cannot be built.

## Load
Mass from volumes and densities about 130 t (plates counted as layered armour of half the weight of steel, castings as hollow). Standing on one leg with the knee 0.5 m before the centre of mass asks about 640 kNm at the knee;
its cylinder gives 770 kNm at 280 bar in its weakest place. That leaves little for a jump, enough for walking. One sole is about 3 m2, so 0.4 MPa on one foot: rock, concrete, hard ground, not mud. This is the honest weak point of any such machine.

## Parts and their work
- **Pelvis:** two cast walls that carry the roll pins at both ends, a block with the slewing ring, an apron before the roll cylinders.
- **Castings** (carrier, thigh, shin, foot, arms): dark, with fillets, ears and slots for the eyes. **Armour:** plates of 40 to 70 mm on ribs and spacers, off the casting, corners cut, folds welded, bolted where a rib lies behind.
- **Knee guard:** rides on the shin, so nothing needs to give way when the knee bends. On the left its edge is a step.
- **Foot:** cast shoe, heel pad and two toes with rubber cleats, a collar of plates open at the top for the ankle.
- **Hull:** plate box; brow with the pilot's hatch (0.72 clear), three vision blocks, two lights; engine behind.
- **Cooling:** air in through the louvres on both rear corners and the vents of the hump, pushed out by the fan on top and through the two outlets at the back. Exhaust through two stacks with perforated shields and rain flaps.
- **Cockpit:** welded shell 100 mm thick with clamped armoured panes, seat, sticks and desk behind them.
- **Way in:** toes, foot collar, three rungs on the left greave, step on the knee guard, two rungs on the thigh, stirrup under the hull, four rungs beside the cockpit, rail on the brow, hatch. With squatting legs the steps close up further.
- **Cannon arm:** gun in a cradle with two recoil cylinders, slotted sleeve, muzzle brake open to the sides; the ammunition box rides on the same cradle, so the jointed chute does not have to follow the elbow.
- **Launcher arm:** six tubes, one fired; hatch above them, held open by two small cylinders; caps at the back that the blast throws open.
- **Hoses:** hull to arm, pelvis to thigh, thigh to shin, each with slack over the joint, ending in blocks; from there to the ports of the cylinders.

## Poses
Standing: feet flat, legs 7 deg out, left foot 0.34 before the right, knees bent 43 deg. Centre of mass between the feet.
Mid-step: weight on the left foot, body shifted 0.66 to it, right foot 0.45 up and 0.9 before the left. Centre of mass x 0.68, y -0.18; the left sole reaches from x 0.30 to 2.14 and y -2.1 to 0.9, so it stands without falling.

## Sources
- Bores after the row of ISO 6022 for 250 bar cylinders (.. 100, 125, 160, 200, 250, 320 ..; https://cdn.standards.iteh.ai/samples/12225/b203a407399a4eff90978460f547c5cf/ISO-6022-1981.pdf); 180 and 190 lie between and are my own. The closed length rule is my estimate, the tables are not public.
- Steps: older editions of ISO 2867 (access to earth-moving machines) name at least 320 mm for a step for both feet and at most 700 mm to the first one (https://cdn.standards.iteh.ai/samples/7879/1d3e1536ccfe4b0a8c76350e5caa42b8/ISO-2867-1980.pdf). Rungs here: 340 wide, 300 apart, 120 off the wall.
- Everything else (densities, 280 bar, wall thickness) is general engineering knowledge, not looked up.

## Mistakes to avoid
Cylinders without lever arm or longer than they can be; ball joints without a bearing; armour that runs into the hull when the leg lifts; plates that float; guns fed from nowhere; vents without a hole; a cockpit nobody can reach; the same amount of detail everywhere.
