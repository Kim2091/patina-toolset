"""A streamlined toaster: a smooth body from a sketch, pressed lines, real openings, ready-made details. It is the worked example of `patina guide shape`.

    patina sheet examples/shapes/toaster.py
"""

from patina.shape import *


def build():
    detail(0.00015)
    m = Model()
    m.stuff("shell", colour="#c9d6cf", rough=0.35, coat=1)

    # the body: a few lines from the bottom to the top, the last one closed by a flat lid
    lines = [ring(wide, deep, z, n=16) for z, wide, deep in ((0.012, .276, .148), (0.020, .290, .162), (0.034, .301, .173), (0.060, .306, .178), (0.090, .308, .180), (0.140, .300, .170), (0.168, .276, .144),
                                                              (0.178, .244, .112))]
    cage = Cage().rows(lines, closed=True).cap(lines[-1])
    cage.edge([*lines[0], lines[0][0]], round=0.002)
    body = sheet(cage, sharp=80, hem=0.006)

    # pressed lines all the way round
    for z in (0.052, 0.062, 0.072):
        body = press(body, around(body, (0, 0, z)), bead(0.005, 0.0016))

    # two slots in the top, with what one sees in them
    top = ground(body, look=(0, 0, 1))
    slots = [rect(0.19, 0.024, 0.006, at=(0, y)) for y in (-0.021, 0.021)]
    for s in slots:
        body, _ = punch(body, top, s)
    rooms = [dark_room(top, s, deep=0.12) for s in slots]
    m.add("slot_rooms", rooms)
    m.add("slot_frames", [frame(s, 0.003, 0.002, round=0.0009).over(top) for s in slots], "chrome")
    floor = rooms[0].lo[2]                                                  # the wires stand on it
    wires = [tube([(x, y, floor), (x, y, 0.165)], 0.0009) for x in np.linspace(-0.08, 0.08, 9) for y in (-0.029, -0.013, 0.013, 0.029)]
    m.add("slot_wires", wires, "steel")

    # its left side: the lever in its slit, a knob and a button
    side = ground(body, look=(1, 0, 0), at=(0, 0, 0.095))
    slit = np.array(slot(0.075, 0.007, turn=90)) + (0, 0.018)
    body, _ = punch(body, side, slit)
    m.add("lever_room", dark_room(side, slit, deep=0.02))
    m.add("lever_frame", frame(slit, 0.002, 0.0015, round=0.0006).over(side), "chrome")
    lever = box(0.034, 0.013, 0.007, round=0.003).move(z=0.016).of("plastic") + box(0.005, 0.004, 0.024).move(z=-0.007).of("steel")
    lever = lever + box(0.011, 0.006, 0.004).move(z=-0.006).of("steel")    # the slide it rides on: as wide as the room behind the slit
    m.add("lever", lever.on(side.place(0, 0.040)))
    at = (0.040, 0.003)                                                     # clear of the pressed lines
    m.add("browning", knob(0.012, 0.014, ribs=24, pointer=True, skirt=0.003).turn(-50).on(side.place(*at)))
    m.add("browning_ring", frame(circle(0.0153, at), 0.003, 0.002).over(side), "chrome")    # the wall is round, the knob flat: the ring follows the wall and hides the gap
    m.add("stop", button(circle(0.006), 0.004).on(side.place(-0.040, -0.010)))
    back = ground(body, look=(0, 1, 0), at=(-0.10, 0, 0.030))
    body, _ = punch(body, back, circle(0.006))
    m.add("body", body, "shell")

    # what it stands on: the body rests on the base, the base on its feet
    under = grown(lines[0][:, :2], -0.003)
    m.add("base", plate(curve(under, closed=True), 0.006, back="round").move(z=0.006), "plastic")
    m.add("feet", turned([(0, 0), (0.010, 0), (0.012, 0.006), (0, 0.006)], round=0.0015).move(0.095, 0.045, 0).both("x").both("y"), "rubber")

    # the maker's name lies on the front; the cable's sleeve leaves the back through a real hole with a ring round it
    front = ground(body, look=(0, -1, 0), at=(0, 0, 0.118))
    m.add("name", letters("AURORA", 0.013, 0.0016).over(front), "chrome")
    m.add("cable", tube(curve([(-0.10, 0.100, 0.030), (-0.10, 0.108, 0.0295), (-0.096, 0.140, 0.010), (-0.075, 0.170, 0.0034), (-0.03, 0.187, 0.0032), (0.05, 0.190, 0.0032), (0.13, 0.15, 0.0032)]), 0.0032), "rubber")
    m.add("cable_sleeve", bellows([(-0.10, 0.070, 0.030), (-0.10, 0.100, 0.030)], 0.0055, 0.001, 0.0035), "rubber")
    m.add("cable_ring", frame(circle(0.0056), 0.003, 0.002).over(back), "chrome")
    return m
