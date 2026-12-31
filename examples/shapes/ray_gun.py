"""A toy ray gun, 28 cm long: smooth bodies along a bent line (`rings`), small parts along one axis, grooves on a grip.

    patina sheet examples/shapes/ray_gun.py
"""
from patina.shape import *

AXIS = 0.150                                                             # height of the barrel's middle


def hull():
    """A drop: round nose at the back, narrowing to the front."""
    y = np.array([0.112, 0.108, 0.098, 0.080, 0.050, 0.010, -0.030, -0.060, -0.078])
    d = np.array([0.010, 0.026, 0.044, 0.060, 0.072, 0.070, 0.056, 0.042, 0.034])
    r = rings(np.c_[0 * y, y, 0 * y + AXIS], d * 0.92, d, n=16, up=(0, 0, 1))
    return sheet(Cage().rows(r, closed=True).cap(r[0], flip=True).cap(r[-1]), sharp=80)


def grip():
    way = curve([(0, 0.030, 0.128), (0, 0.040, 0.095), (0, 0.056, 0.050), (0, 0.068, 0.008)], n=9)
    k = np.linspace(0, 1, 9)
    r = rings(way, 0.027 + 0.004 * np.sin(k * 5), 0.044 - 0.006 * np.sin(k * 3.1) + 0.008 * k**4, square=2.6, n=16, up=(0, 1, 0))
    return sheet(Cage().rows(r, closed=True).cap(r[0], flip=True).cap(r[-1]), sharp=50, round=0.003)


def bar(r):
    """The guard's bent bar. A little thicker it is also the tool that bores its two holes."""
    return tube([(0, -0.030, 0.127), (0, -0.030, 0.092), (0, 0.030, 0.086), (0, 0.040, 0.090)], r, bend=0.012)


def front(part):
    """What is built along z looks to the front and sits on the barrel's middle."""
    return part.turn(90, "x").move(z=AXIS)


def build():
    detail(0.0001)
    m = Model()
    m.stuff("shell", colour="#a8321e", rough=0.3, coat=1)
    m.stuff("cream", colour="#e6dcc3", rough=0.4, coat=0.6)

    body = hull()
    body = press(body, around(body, (0, -0.050, AXIS), out=(0, -1, 0)), bead(0.005, 0.0016))
    body = seam(body, around(body, (0, 0.072, AXIS), out=(0, 1, 0)), 0.0012)
    left = ground(body, look=(1, 0, 0), at=(0, 0.02, AXIS))
    # one casting: a stub for the charging knob at the back, a flat seat for the gauge on the round side; then the bores for rod and guard, and the trigger's slot
    dial = left.place(0.030, 0.008)
    body = fuse(body, tube([(0, 0.100, AXIS), (0, 0.114, AXIS)], 0.0055), tube([(0, 0, -0.006), (0, 0, 0.0012)], 0.0108).on(dial), round=0.0015)
    body = carve(body, front(tube([(0, 0, 0.073), (0, 0, 0.090)], 0.0087)), bar(0.0024), box(0.0074, 0.012, 0.030).move(0, 0.0005, 0.1055), round=0.0004)
    whole = body                                                         # without the vents: the grip is cut to fit it
    vents = [slot(0.034, 0.0045, at=(0, y)) for y in (-0.016, -0.007, 0.002)]
    sides = [left, ground(body, look=(-1, 0, 0), at=(0, 0.02, AXIS))]
    for g in sides:
        for s in vents:
            body, _ = punch(body, g, s)
            m.add("slot_rooms", dark_room(g, s, deep=0.008))
    m.add("body", body, "shell")
    for g in sides:
        m.add("slot_rims", [frame(s, 0.0012, 0.0008).over(g) for s in vents], "chrome")

    # the barrel: rod, cooling discs, glass tube with a glowing coil, emitter. All slide onto the rod with a little air and stand on each other
    m.add("rod", front(turned([(0, 0.073), (0.0085, 0.073), (0.0085, 0.144), (0, 0.144)], round=0.0005)), "steel")
    m.add("discs", [front(turned([(0.0086, -0.0011), (r, -0.0011), (r, 0.0011), (0.0086, 0.0011)], round=0.0009).move(z=z)) for z, r in ((0.0825, .024), (0.0893, .022), (0.0961, .020), (0.1029, .018))], "chrome")
    m.add("coil", front(spring(0.0105, 0.0011, 0.0034, 8).move(z=0.109)), "copper")
    m.add("tube_glass", front(turned([(0.0133, 0.1092), (0.0145, 0.1092), (0.0145, 0.1388), (0.0133, 0.1388), (0.0133, 0.1092)], n=40)), "glass")
    m.add("collars", [front(turned([(0.0086, 0), (0.0165, 0), (0.0165, 0.005), (0.0086, 0.005)], round=0.0012).move(z=z)) for z in (0.104, 0.139)], "brass")
    m.add("emitter", front(turned([(0, 0.144), (0.006, 0.144), (0.012, 0.1465), (0.0175, 0.158), (0.0165, 0.160), (0.0105, 0.150), (0.0, 0.1495)], round=[0, 0, .003, .0008, .0008, .003, 0])), "brass")
    m.add("lens", front(ball(0.0065).move(z=0.156)), "lens_red")

    # the grip with its grooves, the trigger and its guard, the butt plate
    g = grip()
    for look in ((1, 0, 0), (-1, 0, 0)):
        board = ground(g, look=look, at=(0, 0.052, 0.062))
        for y in np.linspace(-0.030, 0.025, 6):
            x = -0.37 * y * look[0]                                      # the grip leans
            g = press(g, board.line([(x - 0.011, y), (x + 0.011, y)]), groove(0.003, 0.0011))
    m.add("grip", carve(g, whole, bar(0.0024)), "cream")
    m.add("butt", plate(ellipse(0.0175, 0.028), 0.005, 0.0018, back="round").on(land(g, (0, 0.080, -0.034), (0, -0.012, 0.042))), "brass")
    m.add("guard", bar(0.0023), "steel")
    m.add("trigger", sweep(rect(0.007, 0.0035, 0.0012), curve([(0, 0.004, 0.1204), (0, -0.004, 0.110), (0, -0.002, 0.098)], n=10)), "chrome")

    # on top and at the back: sight, gauge, screws, the charging knob
    top = ground(body, look=(0, 0, 1), at=(0, 0.02, 0))
    bow = sweep(rect(0.004, 0.003, 0.001), curve([(0, -0.045, 0.0006), (0, -0.035, 0.010), (0, 0.010, 0.010), (0, 0.022, 0.0006)], n=20))
    feet = [plate(slot(0.011, 0.006, turn=90, at=(0, y)), 0.0014, 0.0005) for y in (-0.045, 0.022)]
    m.add("sight", fuse(bow, ball(0.0032).move(0, -0.034, 0.012), *feet, round=0.0006).over(top), "chrome")
    m.add("gauge", gauge(0.0095, ticks=7, value=0.7).on(dial.lift(0.0012)))
    m.add("screws", [bolt(0.0042, "slot", turn=55 * i).on(s.place(x, y)) for s in sides for i, (x, y) in enumerate(((-0.030, 0.006), (-0.030, -0.018), (0.026, -0.018)))])
    m.add("knob", knob(0.009, 0.010, ribs=16).of({"plastic": "brass"}).turn(-90, "x").move(0, 0.114, AXIS))
    return m
