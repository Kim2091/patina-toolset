"""A small delivery van of the 1950s, 4.2 m long: a large smooth body with two colours, pressed lines, doors, windows, arches, lamps and wheels. The first build takes a few minutes.

    patina sheet examples/shapes/van.py
"""
from patina.shape import *

#        z     front   back   width: the outline of the body from above at each height; the bonnet is where the front runs back
PLAN = ((0.30, -1.96, 2.00, 1.54), (0.38, -2.04, 2.05, 1.62), (0.52, -2.09, 2.085, 1.68), (0.70, -2.10, 2.095, 1.71), (0.86, -2.06, 2.092, 1.70), (0.95, -1.97, 2.089, 1.688),
        (1.005, -1.80, 2.086, 1.68), (1.045, -1.52, 2.084, 1.673), (1.08, -1.24, 2.082, 1.667), (1.115, -1.06, 2.08, 1.66), (1.17, -0.985, 2.075, 1.648), (1.30, -0.91, 2.062, 1.615),
        (1.55, -0.76, 2.02, 1.52), (1.70, -0.62, 1.965, 1.41), (1.80, -0.42, 1.845, 1.23), (1.845, -0.15, 1.62, 0.94))
FRONT, REAR, R = -1.36, 1.30, 0.325                                           # the axles, the wheels' radius


def shell():
    lines = [ring(w, b - a, z, square=4.2, n=28, at=(0, (a + b) / 2)) for z, a, b, w in PLAN]
    cage = Cage().rows(lines, closed=True).cap(lines[-1], flat=False)
    return sheet(cage, sharp=75, hem=0)


def build():
    detail(0.001)                                                              # metres: right for a thing of 4 m
    m = Model()
    m.stuff("body", colour="#3f6f73", rough=0.32, coat=1)
    m.stuff("cream", colour="#e2d9c0", rough=0.4, coat=1)
    b = shell()
    side = ground(b, look=(1, 0, 0), at=(0, 0, 0.9))                           # x to the back, y up
    front = ground(b, look=(0, -1, 0), at=(0, 0, 0.7))
    rear = ground(b, look=(0, 1, 0), at=(0, 0, 0.9))
    other = ground(b, look=(-1, 0, 0), at=(0, 0, 0.9))                         # x to the front

    # two colours first, while the skin is smooth; then the lines in it: a waist line, arches with a lip, doors
    low, up = sorted(cut(b, around(b, (0, 0, 0.90))), key=lambda p: p.middle[2])
    b = low.of("body") + up.of("cream")
    b = press(b, around(b, (0, 0, 0.90)), bead(0.022, 0.007))
    arch = [np.array(circle(R + 0.055, at=(y, R - 0.9), n=40)) for y in (FRONT, REAR)]
    door = outline([(-0.72, -0.52), (0.10, -0.52), (0.10, 0.62), (-0.42, 0.62), (-0.72, 0.16)], r=[.05, .05, .06, .08, .06])
    pane = outline([(-0.60, 0.17), (0.02, 0.17), (0.02, 0.53), (-0.38, 0.53)], r=[.03, .04, .05, .05])
    for g, s in ((side, 1), (other, -1)):
        flip = lambda p, s=s: np.asarray(p) * (s, 1)
        for a in arch:
            b = press(b, g.line(flip(a), closed=True), bead(0.034, 0.012))
        b = seam(b, g.line(flip(door), closed=True), 0.006)
        b = press(b, g.line(flip(rect(1.35, 0.40, 0.06, at=(1.00, 0.33))), closed=True), step(-0.007, 0.012))
    screen = outline([(-0.60, 0.52), (0.60, 0.52), (0.52, 0.86), (-0.52, 0.86)], r=0.07)
    doors = outline([(-0.62, -0.42), (0.62, -0.42), (0.56, 0.74), (-0.56, 0.74)], r=0.09)
    b = seam(b, rear.line(doors, closed=True), 0.006)
    b = seam(b, rear.line([(0, -0.42), (0, 0.74)]), 0.006)
    lights = [rect(0.36, 0.30, 0.05, at=(x, 0.44)) for x in (-0.27, 0.27)]

    # what is cut
    for g, s in ((side, 1), (other, -1)):
        flip = lambda p, s=s: np.asarray(p) * (s, 1)
        for a in arch:
            b, _ = punch(b, g, flip(a))
            m.add("arch_rooms", thick(dark_room(g, flip(a[a[:, 1] > -0.59]), deep=0.30), 0.004))
        b, glass = punch(b, g, flip(pane))
        m.add("windows", glass.move(x=-0.004 * s).of({"cream": "glass_dark"}))
        m.add("window_trims", frame(flip(pane), 0.012, 0.006, round=0.003).over(g), "chrome")
    b, glass = punch(b, front, screen)
    m.add("windows", glass.move(y=0.004).of({"cream": "glass_dark"}))
    m.add("window_trims", frame(screen, 0.016, 0.008, round=0.004).over(front), "rubber")
    for q in lights:
        b, glass = punch(b, rear, q)
        m.add("windows", glass.move(y=-0.004).of({"cream": "glass_dark"}))
        m.add("window_trims", frame(q, 0.012, 0.006, round=0.003).over(rear), "rubber")
    mouth = outline([(-0.22, -0.20), (0.22, -0.20), (0.29, -0.10), (0.28, 0.06), (0.20, 0.13), (-0.20, 0.13), (-0.28, 0.06), (-0.29, -0.10)], r=0.06)
    b, _ = punch(b, front, mouth)
    m.add("grille_room", dark_room(front, mouth, deep=0.10))
    m.add("grille", slats(mouth, 0.032, 0.003, 0.026, lean=25).move(z=-0.008).over(front), "chrome")
    m.add("grille_frame", frame(mouth, 0.020, 0.012, round=0.005).over(front), "chrome")
    m.add("body", thick(b, 0.003, inner="dark"))                                 # one looks in through the windows: the sheet needs an inner side

    # lamps, bumpers, wheels, small things
    m.add("lamps", [lamp(0.088, ribs=9).on(front.place(x, 0.06).lift(-0.012)) for x in (-0.52, 0.52)])
    m.add("indicators", [lamp(0.032, lens="lens_amber").on(front.place(x, -0.12)) for x in (-0.54, 0.54)])
    m.add("tail_lamps", [lamp(0.040, lens="lens_red").on(rear.place(x, -0.12)) for x in (-0.70, 0.70)])
    for y, k in ((-2.15, -1), (2.15, 1)):
        way = curve([(-0.80, y - 0.20 * k, 0.45), (-0.62, y - 0.02 * k, 0.45), (0, y + 0.02 * k, 0.45), (0.62, y - 0.02 * k, 0.45), (0.80, y - 0.20 * k, 0.45)], n=40)
        m.add("bumpers", tube(way if k < 0 else way[::-1], 0.040, ends="round"), "chrome")
        m.add("holders", [tube([(x, y + 0.01 * k, 0.45), (x, y - 0.13 * k, 0.45)], 0.016) for x in (-0.33, 0.33)], "dark_steel")
        m.add("overriders", [turned([(0, 0), (0.030, 0), (0.034, 0.05), (0.028, 0.14), (0, 0.16)], round=[0, .01, .02, .02, 0]).move(x, y + 0.02 * k, 0.375) for x in (-0.33, 0.33)], "chrome")
    w = wheel(R, 0.16, kind="steel")
    for y in (FRONT, REAR):
        m.add("wheels", w.turn(90, "y").move(0.73, y, R).both("x"))
    m.add("floor", box(1.30, 3.5, 0.12, round=0.02).move(z=0.26), "dark")
    m.add("handles", [handle(0.11, 0.030, 0.007).on(side.place(0.00, 0.06)), handle(0.11, 0.030, 0.007).on(other.place(0.00, 0.06)), handle(0.10, 0.030, 0.007).turn(90).on(rear.place(0.06, 0.02))], "chrome")
    m.add("rear_hinges", [hinge(0.09, 0.009, leaf=0.03).turn(90).on(rear.place(x, y)) for x in (-0.62, 0.62) for y in (-0.25, 0.10)], "cream")
    number = plate(rect(0.40, 0.10, 0.01), 0.004, 0.001).of("paint_white") + letters("KD 4287", 0.062, 0.002).move(z=0.0035).of("dark") + box(0.30, 0.06, 0.051, round=0.002).move(z=-0.05).of("dark")
    m.add("plates", [number.on(p) for p in (front.place(0, -0.345).lift(0.035), rear.place(0, -0.33).lift(0.004))])
    m.add("name", [letters("MORGEN BAKERY", 0.105, 0.003, weight=0.18).move(1.00 * s, 0.33, -0.007).over(g) for g, s in ((side, 1), (other, -1))], "body")     # the panel lies 7 mm deeper than the side was
    m.add("wipers", [(tube([(0, 0, 0.004), (0, 0, 0.018), (0.26, 0.06, 0.012)], 0.004) + box(0.34, 0.008, 0.010, round=0.002).turn(8).move(0.22, 0.052, 0.002)).move(x, 0.505).over(front) for x in (-0.45, 0.10)], "dark_steel")
    mirror = tube([(0, 0, 0), (0, 0, 0.05), (0, 0.05, 0.09)], 0.006, bend=0.02).of("chrome") + turned([(0, 0), (0.045, 0.002), (0.055, 0.016), (0.052, 0.020), (0, 0.018)], round=[0, .01, .004, .002, 0]).turn(90, "y").move(-0.004, 0.09, 0.10).of("chrome")
    m.add("mirrors", [mirror.on(side.place(-0.78, 0.06)), mirror.mirror("x").on(other.place(0.78, 0.06))])
    return m
