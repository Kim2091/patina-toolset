"""The way in and the cockpit: hatch, shaft, standing room in the hull, seat, dash, side desks, overhead panel, pedals. Frame of the torso, metres; the pilot looks along -y.
Way: ladder outside, hatch, rungs on the back wall, floor behind the seat, past the left of the seat, sit down. The back of the seat folds and the seat turns."""
import details as d
from details import *
from lib import _slab

FLOOR, SEAT_Y = 0.42, -1.80
WELL = (0.43, -1.25, -0.48, 1.93)                                # half its width, front, back, ceiling
HG = HULL.on("ftop", 0.07)                                       # the hatch sits here
HINGE = (0, HATCH_R + 0.10, 0.075)
BACK = (0, 1, 0)


# ---------------------------------------------------------------- the openings
def well():
    """The room behind the cockpit, cut out of the hull."""
    w, a, b, top = WELL
    return box(2 * w, b - a, top - FLOOR + 0.05, 0.03).move(0, (a + b) / 2, FLOOR - 0.05).of("inside")


def shaft():
    return turned([(0, -0.62), (HATCH_R, -0.62), (HATCH_R, 0.20), (0, 0.20)], n=36).of("inside").on(HG)


def hull():
    """Solid no longer: the cockpit, the standing room and the shaft are cut out of it."""
    return carve(d.hull(), POD.body(-0.02).of("inside"), well(), shaft())


def hull_armour():
    """The plates in front end where the cockpit comes out."""
    def cut(p):
        small = [float(np.ptp(n.P, axis=0).max()) < 0.3 for n in p.nets]                   # bolts and their washers stay as they are
        return carve(Part([n for n, s in zip(p.nets, small) if not s]), POD.body(0.014)) + Part([n for n, s in zip(p.nets, small) if s])
    return d.hull_armour(cut)


def cockpit():
    """The shell with its panes; open at the back into the standing room, and above into the shaft."""
    p = d.cockpit(carve(d.shell(), well(), shaft()))
    pot = turned([(0, -0.165), (0.080, -0.165), (0.122, -0.130), (0.122, -0.098), (0.090, -0.098), (0.090, -0.125), (0, -0.140)], n=30).of("frame")      # behind each lamp, else one looks out through its hole
    return p + join([pot.on(POD.on("nose").slide(x, 0.0)) for x in (-0.36, 0.36)])


# ---------------------------------------------------------------- small things, each on a flat place, z out of it
def toggle(on=1, guard=False):
    p = turned([(0.0085, 0), (0.0085, 0.003), (0.0055, 0.004), (0.0055, 0.008), (0, 0.008)], n=6).of("steel") + turned([(0.0022, 0), (0.0036, 0.020), (0.0028, 0.0225), (0, 0.0232)], n=8).turn(-20 * on, "x").move(z=0.006).of("steel")
    if guard:                                                    # a red cover over it, hinged behind
        p += join([plate(rounded([(-0.014, 0), (0.016, 0), (0.016, 0.020), (-0.014, 0.027)], 0.004), 0.0018, 0.0004).turn(90, "x").turn(90, "z").move(s * 0.0115 - 0.0009) for s in (-1, 1)]).of("red")
        p += box(0.0235, 0.032, 0.002, 0.0008).turn(-13, "x").move(0, 0.001, 0.0235).of("red")
    return p


def knob(r=0.012, a=30):
    P = np.concatenate([[(r * (1 if i % 2 else 0.93) * math.cos(t), r * (1 if i % 2 else 0.93) * math.sin(t))] for i, t in enumerate(np.linspace(0, 2 * np.pi, 24, endpoint=False))])
    return disc(r * 1.35, 0.002, 0.0005, n=20).of("steel") + plate(P, r * 1.25, 0.0012).move(z=0.0018).of("plastic") + plate(rect(r * 0.16, r * 0.8, at=(0, r * 0.5)), 0.0006).move(z=r * 1.25 + 0.0017).turn(a).of("white")


def key(w=0.013, h=0.011, stuff="plastic"):
    return plate(rect(w, h, 0.0018), 0.006, 0.0012, dome=0.0006).of(stuff)


def lamp(stuff, r=0.005):
    return turned([(r * 1.5, 0), (r * 1.5, 0.0025), (r * 1.1, 0.004), (r * 1.1, 0.002)], n=14).of("steel") + turned([(r * 1.1, 0.001), (r * 1.05, 0.003), (r * 0.6, 0.0065), (0, 0.0075)], n=12).of(stuff)


def word(t, high=0.006, stuff="white"):
    return letters(t, high, 0.0005, weight=0.16).of(stuff)


def line_(P, w, stuff):
    """A drawn line, flat on a screen or a dial."""
    P = np.asarray(P, float); out = []
    for a, b in zip(P, P[1:]):
        t = (b - a) / np.linalg.norm(b - a); n = np.array([-t[1], t[0]]) * w / 2
        out.append(plate([a - n, b - n, b + n, a + n], 0.0005, 0, back="open"))
    return join(out).of(stuff)


def ring_(r, w, stuff, a=0, b=360, n=36):
    t = np.radians(np.linspace(a, b, n)); return line_(np.stack([r * np.cos(t), r * np.sin(t)], 1), w, stuff)


def dial(r=0.032, needle=40, red=(300, 330)):
    """A round gauge: ring with four screws, dark face, scale, needle, glass is left out."""
    p = plate(rounded(rect(2.3 * r, 2.3 * r), r * 0.5), 0.003, 0.0008).of("frame") + ringof(r * 0.94, r * 1.1, 0.008, 0.0015, n=32).of("frame") + disc(r * 0.95, 0.0032, 0.0002, n=32).of("glass_dark")
    p += join([hexbolt(0.005, washer=False, turn=17 * i).move(x * r * 0.97, y * r * 0.97, 0.0028) for i, (x, y) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1)))])
    for i in range(11):
        t = math.radians(225 - 27 * i); u = np.array([math.cos(t), math.sin(t)])
        p += line_([u * r * (0.70 if i % 5 else 0.62), u * r * 0.86], r * 0.045, "white").move(z=0.0033)
    p += ring_(r * 0.88, r * 0.05, "lit_red", -45, 0, 8).move(z=0.0033)
    t = math.radians(225 - needle * 2.7); u = np.array([math.cos(t), math.sin(t)])
    return p + line_([u * r * -0.18, u * r * 0.74], r * 0.07, "lit_amber").move(z=0.0042) + disc(r * 0.13, 0.0055, 0.001, n=12).of("steel")


def display(w, h, kind):
    """A screen in a thick frame, keys all round, a picture of lit lines on it."""
    p = frame(rect(w, h, 0.006), 0.027, 0.016, round=0.003).of("plastic") + plate(rect(w + 0.004, h + 0.004), 0.006, 0).of("glass_dark")
    nx, ny = int(w / 0.032), int(h / 0.032)
    for s in (-1, 1):
        p += join([key().move((i - (nx - 1) / 2) * 0.032, s * (h / 2 + 0.0135), 0.0155) for i in range(nx)]) + join([key(0.011, 0.013).move(s * (w / 2 + 0.0135), (i - (ny - 1) / 2) * 0.032, 0.0155) for i in range(ny)])
        p += join([hexbolt(0.007, washer=False, turn=11 * s).move(s * (w / 2 + 0.015), q * (h / 2 + 0.015), 0.0155) for q in (-1, 1)])
    g, a = "screen_lit", "lit_amber"
    c = Part()
    if kind == "walk":                                           # the machine from the front: body, legs, load on each foot
        c += line_([(-0.030, 0.030), (0.030, 0.030), (0.036, 0.008), (0.015, -0.004), (-0.015, -0.004), (-0.036, 0.008), (-0.030, 0.030)], 0.0016, g)
        for s in (-1, 1):
            c += line_([(s * 0.012, -0.004), (s * 0.028, -0.022), (s * 0.022, -0.044), (s * 0.034, -0.050), (s * 0.014, -0.050), (s * 0.022, -0.044)], 0.0016, g) + line_([(s * 0.036, 0.022), (s * 0.052, 0.018), (s * 0.052, -0.004)], 0.0016, g)
            c += join([plate(rect(0.010, 0.005), 0.0005, 0, back="open").move(s * 0.072, -0.045 + 0.008 * i).of(g if i < 6 else a) for i in range(7 if s > 0 else 5)])
        c += word("LOAD", 0.006, g).move(0, 0.052)
    if kind == "sight":                                          # horizon, ladder, aim
        c += line_([(-0.085, -0.008), (-0.024, -0.004)], 0.0015, g) + line_([(0.024, -0.001), (0.085, 0.003)], 0.0015, g) + ring_(0.020, 0.0014, a) + ring_(0.003, 0.0014, a, n=10)
        for i in (-2, -1, 1, 2):
            c += line_([(-0.018 - 0.006 * abs(i), 0.022 * i), (-0.008, 0.022 * i)], 0.0012, g) + line_([(0.008, 0.022 * i), (0.018 + 0.006 * abs(i), 0.022 * i)], 0.0012, g)
        c += join([line_([(-0.06 + 0.02 * i, 0.058), (-0.06 + 0.02 * i, 0.064 if i % 3 else 0.068)], 0.0012, g) for i in range(7)]) + word("270", 0.008, g).move(0, 0.050) + word("1240 M", 0.007, a).move(0.055, -0.056)
    if kind == "map":
        c += join([ring_(r, 0.0011, g) for r in (0.020, 0.040, 0.058)]) + line_([(0, 0), (0.030, 0.050)], 0.0016, g) + line_([(0, 0), (-0.030, 0.050)], 0.0016, g)
        c += join([plate(ngon(3, 0.005), 0.0005, 0, back="open").turn(90).move(x, y).of(a) for x, y in ((0.012, 0.034), (-0.022, 0.041), (0.044, 0.012))]) + line_([(-0.085, -0.030), (-0.060, -0.014), (-0.056, 0.020), (-0.074, 0.055)], 0.0013, g)
    return p + c.move(z=0.0062)


def keypad():
    return plate(rect(0.072, 0.090, 0.004), 0.003, 0.0008).of("frame") + join([key(0.015, 0.014).move((i - 1) * 0.021, (1.5 - j) * 0.0195, 0.0028) + word("123456789-0."[j * 3 + i], 0.006).move((i - 1) * 0.021, (1.5 - j) * 0.0195, 0.0091) for i in range(3) for j in range(4)])


def plaque(w, h):
    """A panel with four quick screws: what is on it can be taken out as one."""
    return plate(rect(w, h, 0.004), 0.003, 0.0008).of("frame") + join([turned([(0.0055, 0), (0.0055, 0.0015), (0, 0.0022)], n=12).of("steel").move(x * (w / 2 - 0.008), y * (h / 2 - 0.008), 0.0028) for x in (-1, 1) for y in (-1, 1)])


def switches(n, rows, step=0.027, guard=(), names=None):
    p = plaque(n * step + 0.022, rows * 0.046 + 0.014)
    for j in range(rows):
        for i in range(n):
            x, y = (i - (n - 1) / 2) * step, ((rows - 1) / 2 - j) * 0.046 - 0.004
            p += toggle(1 if (i * 7 + j * 3) % 5 else -1, (i, j) in guard).move(x, y, 0.0028) + word((names or "PWR HYD GUN AIR FAN RAD NAV LMP PMP ENG".split())[(i + j * n) % 10], 0.0052).move(x, y + 0.021, 0.0029)
    return p


# ---------------------------------------------------------------- the large pieces
def extruded(P, y0, y1, r=0.006):
    """An outline in x, z drawn along y."""
    P = np.asarray(P, float); P = P if area2(P) > 0 else P[::-1]
    return plate(P, y1 - y0, r, back="round").turn(90, "x").move(y=y1)


def floor():
    w, a, b, _ = WELL
    p = plate(rect(2 * w - 0.01, b + 2.36 - 0.01, at=(0, (b - 2.36) / 2)), 0.02, 0.003).move(z=FLOOR - 0.02).of("frame")
    y = np.arange(-2.28, b - 0.05, 0.075)
    for i, v in enumerate(y):                                    # raised bars against slipping, two by two
        p += join([plate(rect(0.050, 0.009, 0.004), 0.003, 0.001).turn(45 if (i + j) % 2 else -45).move((j - 4.5) * 0.085, v, FLOOR - 0.0005) for j in range(10) if math.hypot((j - 4.5) * 0.085, v - SEAT_Y) > 0.25]).of("frame")
    return p


def ladder_in():
    """Rungs on the back wall, a handle in the shaft, a lamp, the box for first aid."""
    b = WELL[2]; g = lambda x, z: place((x, b, z), (0, -1, 0))  # noqa: E731
    p = join([rung_(0.34, 0.11, 0.013).on(g(0, z)) for z in (0.72, 1.00, 1.28, 1.56)])
    p += grip(0.26, 0.055, 0.012).on(place((0.0, b, 1.82), (0, -1, 0)))
    p += (box(0.15, 0.05, 0.05, 0.01).of("frame") + plate(rect(0.11, 0.032, 0.006), 0.006, 0.002).move(z=0.049).of("lit_warm")).on(place((0.30, b, 1.78), (0, -1, 0)))
    q = box(0.20, 0.26, 0.10, 0.012).of("aid") + plate([(-0.018, -0.06), (0.018, -0.06), (0.018, -0.018), (0.06, -0.018), (0.06, 0.018), (0.018, 0.018), (0.018, 0.06), (-0.018, 0.06), (-0.018, 0.018), (-0.06, 0.018), (-0.06, -0.018), (-0.018, -0.018)], 0.0012, 0).move(z=0.0995).of("white")
    p += q.on(place((WELL[0], -0.80, 1.20), (-1, 0, 0)))
    e = turned([(0, 0), (0.055, 0), (0.060, 0.02), (0.060, 0.34), (0.045, 0.38), (0.018, 0.39), (0.018, 0.42), (0, 0.42)], n=24).of("red") + box(0.02, 0.11, 0.018, 0.003).turn(12, "x").move(0, -0.02, 0.42).of("steel")
    e += join([ringof(0.0595, 0.067, 0.022, 0.002, n=24).move(z=z).of("frame") for z in (0.07, 0.26)]) + hose([(0, -0.015, 0.405), (0, -0.075, 0.40), (0.0, -0.085, 0.30), (0, -0.078, 0.12)], 0.009, ends=False, stuff="hose")
    p += e.move(-WELL[0] + 0.068, -0.72, FLOOR + 0.0)
    return p


def cushion(w, h, t, n=4, stuff="leather"):
    """A pad of n ribs across, lying on z = 0, middle at the origin: x wide, y high."""
    P, k = [], h / n
    for i in range(n):
        y = -h / 2 + i * k
        P.append(plate(rect(w - 0.006, k - 0.004, min(0.02, k * 0.3)), t, min(0.022, t * 0.4, k * 0.3), dome=0.008).move(0, y + k / 2))
    return join(P).of(stuff)


def seat():
    """On a ring that lets it turn, a column with a damper, rails; shell with side pads, a harness of five belts with its lock."""
    p = turned([(0.20, 0), (0.20, 0.022), (0.185, 0.030), (0, 0.030)], n=40).of("cast") + bolts_round(0.165, 10, 0.022, 0.0295) + turned([(0.075, 0.028), (0.075, 0.12), (0.055, 0.13), (0.055, 0.22), (0, 0.22)], n=24).of("steel_worn") + bellows([(0, 0, 0.125), (0, 0, 0.215)], 0.082, 0.014, 0.018).of("rubber")
    p += box(0.40, 0.44, 0.035, 0.008).move(0, 0.0, 0.215).of("frame") + join([box(0.035, 0.46, 0.028, 0.004).move(s * 0.15, 0, 0.248).of("steel_worn") for s in (-1, 1)])
    pan = plate(rect(0.50, 0.50, 0.05), 0.03, 0.008).move(0, -0.02, 0.272).of("frame")
    p += pan + cushion(0.36, 0.46, 0.085, 4).turn(3, "x").move(0, -0.02, 0.300)
    roll = lambda l: loft([[(0.045 * k * math.cos(t), v, 0.055 * k * math.sin(t)) for t in np.linspace(0, 2 * np.pi, 16, endpoint=False)] for v, k in ((-l / 2, 0.55), (-l / 2 + 0.03, 0.95), (0, 1.0), (l / 2 - 0.03, 0.95), (l / 2, 0.55))]).of("leather")  # noqa: E731
    p += join([roll(0.44).turn(s * 12, "y").move(s * 0.218, -0.02, 0.345) for s in (-1, 1)])
    back = box(0.50, 0.035, 0.74, 0.012, corner=0.012).of("frame") + cushion(0.34, 0.66, 0.075, 6).turn(90, "x").move(0, -0.016, 0.37) + join([roll(0.58).turn(90, "x").move(s * 0.212, -0.071, 0.37) for s in (-1, 1)])
    back += join([tube([(s * 0.07, 0, 0.72), (s * 0.07, 0.005, 0.84)], 0.009, n=10).of("steel") for s in (-1, 1)]) + box(0.27, 0.10, 0.17, 0.035).move(0, -0.018, 0.81).of("leather")
    back += join([box(0.045, 0.018, 0.62, 0.006).move(s * 0.14, 0.025, 0.06).of("frame") for s in (-1, 1)]) + join([box(0.24, 0.012, 0.035, 0.004).move(0, 0.0225, z).of("frame") for z in (0.14, 0.38, 0.60)])
    back += box(0.20, 0.03, 0.17, 0.008).move(0, 0.0315, 0.18).of("pad")            # a pouch for papers between them
    hub = (0, 0.235, 0.300)
    p += back.turn(-14, "x").move(*hub) + join([disc(0.045, 0.022, 0.004, n=24).turn(90, "y").move(s * 0.262 - 0.011, 0.225, 0.325).of("cast") for s in (-1, 1)])
    # harness: lies on the pads, both shoulder belts run through slots over the back
    B = T_(*hub) @ R_(-14)
    up = lambda x, z, y=-0.108: at(B, (x, y, z))  # noqa: E731
    lock = np.array([0, 0.075, 0.415])
    for s in (-1, 1):
        p += belt([at(B, (s * 0.085, 0.045, 0.60)), at(B, (s * 0.085, 0.040, 0.755)), at(B, (s * 0.085, -0.03, 0.765)), up(s * 0.085, 0.66), up(s * 0.083, 0.45), up(s * 0.065, 0.24), lock + (s * 0.032, 0.014, 0.034)], 0.045)
        p += belt([(s * 0.262, 0.15, 0.345), (s * 0.245, 0.10, 0.405), (s * 0.16, 0.085, 0.408), lock + (s * 0.040, 0.004, 0.0)], 0.045, across=(0, 0.35, 1))
        p += box(0.062, 0.012, 0.045, 0.003).turn(-14, "x").move(*up(s * 0.083, 0.43, -0.112)).of("steel")
    p += belt([lock + (0, -0.004, -0.02), (0, -0.02, 0.398), (0, -0.16, 0.400), (0, -0.265, 0.370)], 0.045)
    p += (turned([(0.036, 0), (0.036, 0.016), (0.030, 0.021), (0, 0.021)], n=24).of("steel") + box(0.012, 0.048, 0.010, 0.003).turn(35).move(z=0.0205).of("red")).on(place(lock + (0, -0.006, 0.004), (0, -0.8, 0.7)))
    return p.move(0, SEAT_Y, FLOOR - 0.001)


def belt(P, w, across=(1, 0, 0), thick=0.003):
    """A strap along a soft line; across: the way its width lies."""
    from patina.shape.lines import curve
    P = np.asarray(curve(np.asarray(P, float))); a = np.asarray(across, float); rows = []
    for i, q in enumerate(P):
        t = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]; t = t / np.linalg.norm(t); x = a - t * (a @ t); x = x / np.linalg.norm(x); n = np.cross(t, x)
        rows.append([q - x * w / 2 - n * thick / 2, q + x * w / 2 - n * thick / 2, q + x * w / 2 + n * thick / 2, q - x * w / 2 + n * thick / 2])
    return loft(rows, smooth=False).of("belt")


DASH = place((0, -2.405, 0.945), (0, 1, 0.42), (0, -0.42, 1))    # its face, turned up to the eyes


def dash():
    """Under the windscreen: body, a hood of leather against glare, three screens, a row of switches, four gauges, lamps; two wings turned to the pilot."""
    u, n = DASH.y, DASH.z
    top, low = DASH.at + u * 0.125, DASH.at - u * 0.162
    body = _slab([(low[1], low[2]), (top[1], top[2]), (-2.66, 1.065), (-2.66, 0.86), (-2.55, 0.72)], -0.49, 0.49).of("lining")
    p = body
    h = top + n * 0.10                                           # the hood reaches 10 cm over the screens
    p += _slab([(-2.655, 1.058), (top[1] - 0.005, top[2] - 0.004), (h[1], h[2] + 0.004), (h[1] - 0.002, h[2] + 0.026), (top[1] - 0.03, top[2] + 0.030), (-2.655, 1.085)], -0.50, 0.50).of("leather")
    f = lambda q, x, y: q.move(x, y, -0.001).on(DASH)            # noqa: E731
    for x, k in ((-0.285, "walk"), (0.0, "sight"), (0.285, "map")):
        p += f(display(0.205, 0.145, k), x, 0.021)
    p += f(switches(8, 1, guard=((2, 0),)), 0.0, -0.117)
    for s in (-1, 1):
        p += join([f(dial(0.024, a), s * (0.215 + 0.066 * i), -0.114) for i, a in enumerate((35, 62, 48, 20))])
    for s in (-1, 1):                                            # wings
        W = place((s * 0.615, -2.335, 0.925), (-s * 0.62, 1, 0.42), (0, -0.42, 1))
        p += box(0.235, 0.235, 0.20, 0.008).move(z=-0.20).of("lining").on(W)
        q = (display(0.135, 0.100, "map" if s < 0 else "sight_") + plaque(0.19, 0.055).move(0, -0.082) + join([knob(0.011, 40 * i).move((i - 1.5) * 0.042, -0.082, 0.0028) for i in range(4)])).move(0, 0.028, -0.001)
        if s > 0:
            q += join([line_([(-0.05, 0.05 - 0.013 * i), (-0.05 + (0.09, 0.05, 0.075, 0.03, 0.085, 0.06)[i], 0.05 - 0.013 * i)], 0.005, "screen_lit" if i % 4 else "lit_amber") for i in range(6)]).move(0, 0.010, 0.0052)
        p += q.on(W)
    w = join([lamp(c).move(0.020 * i) for i, c in enumerate(("lit_amber", "lit_red", "lit_green", "lit_green", "lit_amber", "lit_green"))]).move(-0.05)
    p += (plaque(0.15, 0.026).of({"": "frame"}) + w.move(z=0.0028)).move(0, 0.108, -0.001).on(DASH)
    return p


def stick(s):
    """A grip on a rubber boot: trigger, a hat and two buttons, a rest for the hand."""
    p = plate(ngon(8, 0.062), 0.008, 0.002).of("frame") + bellows([(0, 0, 0.006), (0, 0, 0.055)], 0.042, 0.012, 0.013).of("rubber") + turned([(0.034, 0.05), (0.022, 0.066), (0.011, 0.068), (0.011, 0.13), (0, 0.13)], n=18).of("rubber")
    R = [(0.021, 0.024, 0.100, 0.0), (0.019, 0.022, 0.125, 0.002), (0.017, 0.021, 0.165, 0.0), (0.0185, 0.023, 0.200, -0.005), (0.022, 0.029, 0.228, -0.012), (0.021, 0.028, 0.245, -0.016), (0.015, 0.021, 0.252, -0.017)]
    g = loft([[(a * math.cos(t), y + b * math.sin(t) * (1 if math.sin(t) > 0 else 1 - 0.08 * math.sin(4 * t)), z) for t in np.linspace(0, 2 * np.pi, 24, endpoint=False)] for a, b, z, y in R]).of("plastic")
    g += plate(ngon(8, 0.036, 0.008), 0.010, 0.003).move(0, 0, 0.096).of("plastic")
    g += plate(rounded([(-0.006, 0), (0.008, 0), (0.014, 0.028), (-0.004, 0.032)], 0.003), 0.010, 0.002).turn(90, "x").turn(90, "z").move(-0.005, -0.026, 0.196).of("red" if s < 0 else "steel")
    g += (turned([(0.0075, 0), (0.0075, 0.004), (0.004, 0.007), (0.0055, 0.010), (0, 0.011)], n=14).of("rubber") + key(0.009, 0.009, "red").move(-0.012, 0.010) + key(0.009, 0.009).move(0.012, 0.010)).move(0, -0.008, 0.2515)
    return p + g.turn(6, "x")


SIDE_P = [(0.405, 0.60), (0.405, 0.775), (0.420, 0.790), (0.745, 0.845), (0.800, 0.853), (0.829, 0.846), (0.812, 0.765), (0.66, 0.60)]


def side(s):
    """A desk beside the pilot: stick in front of the arm rest, switches, keypad or throttle, knobs; doors with cooling slots below."""
    a, b = (-2.215, -1.84) if s > 0 else (-2.215, -1.44)         # the one on his left (+x) ends sooner: there one walks past the seat
    p = extruded(SIDE_P, a, b).of("lining")
    T = place((0.58, 0, 0.8175 - 0.0), (-0.055, 0, 0.325), (0, -1, 0))
    f = lambda q, x, y: q.move(-x if s > 0 else x, -y, 0).on(T) if s > 0 else q.move(-x, -y, 0).on(T)  # noqa: E731
    out = [(stick(s), -0.105, -2.06)]
    if s > 0:
        q = plaque(0.13, 0.20) + join([plate(rect(0.010, 0.15), 0.001, 0).move(x, 0, 0.0027).of("rubber") for x in (-0.03, 0.03)])
        for x, y in ((-0.03, 0.035), (0.03, -0.01)):             # two levers for the power
            q += plate(rounded([(-0.010, 0), (0.010, 0), (0.006, 0.075), (-0.006, 0.075)], 0.002), 0.005, 0.001).turn(90, "x").turn(90, "z").move(x - 0.0025, y, 0.003).of("steel") + xtube(0.011, x - 0.020, x + 0.020, chamfer=0.003, n=14).move(y=y, z=0.082).of("red" if x < 0 else "plastic")
        out += [(q, 0.06, -2.075), (switches(3, 1, guard=((1, 0),)), 0.06, -1.90)]
    else:
        out += [(switches(4, 3, guard=((1, 1), (2, 1))), 0.06, -2.07), (keypad(), 0.095, -1.87), (plaque(0.16, 0.10) + join([knob(0.014, 50 * i).move((i % 3 - 1) * 0.048, 0.022 - 0.044 * (i // 3), 0.0028) for i in range(6)]), 0.06, -1.72)]
        out += [(cushion(0.10, 0.34, 0.035, 3), -0.11, -1.66)]
    for q, x, y in out:
        q = q.move(0, 0, -0.001)
        p += q.on(place(T.at + T.z * 0 + np.array([0, y, 0]) + np.array([T.z[2], 0, -T.z[0]]) * x, T.z, (0, -1, 0))) if s > 0 else mirrored(q, T, x, y)
    for y in np.arange(a + 0.06, b - 0.04, 0.022):               # slots in the inner side
        p += box(0.004, 0.010, 0.10, 0.0015).move(0.4045, y, 0.635).of("dark")
    return p if s > 0 else p.mirror("x")


def mirrored(q, T, x, y):
    """Drawn mirrored first, so that words read right when the desk is mirrored to the other side."""
    return q.mirror("x").on(place(T.at + np.array([0, y, 0]) + np.array([T.z[2], 0, -T.z[0]]) * x, T.z, (0, -1, 0)))


def overhead():
    """A panel under the roof, in reach of the hand: switches, breakers, a lamp, two rails to hold on to."""
    z = lambda y: 1.90 + 0.12 * (y + 1.9) - 0.1  # noqa: E731
    g = place((0, -1.94, z(-1.94) - 0.045), (0, 0.10, -1), (0, -1, 0))
    p = box(0.56, 0.30, 0.07, 0.008).of("lining").move(z=-0.07).on(g)
    p += (switches(9, 2, guard=((3, 0), (4, 0))).move(-0.10, 0.06) + switches(4, 2, 0.030).move(0.195, 0.06) + plaque(0.50, 0.095).move(0, -0.072)).move(z=-0.001).on(g)
    br = turned([(0.008, 0), (0.008, 0.003), (0.0055, 0.004), (0.0055, 0.012), (0, 0.013)], n=10)
    p += join([br.of("plastic" if (3 * i + j) % 11 else "red").move((i - 7.5) * 0.029, -0.055 - 0.034 * j, 0.0018) for i in range(16) for j in range(2)]).on(g)
    for s in (-1, 1):
        p += grip(0.24, 0.05, 0.011).turn(90).on(place((s * 0.34, -1.95, z(-1.95) + 0.002), (0, 0.12, -1), (0, -1, 0)))
    return p


def pedals():
    p = box(0.56, 0.06, 0.045, 0.006).move(0, -2.228, FLOOR - 0.001).of("frame")      # the heels rest on it, the pedals turn on top of it
    for s in (-1, 1):
        q = plate(rounded(rect(0.13, 0.24), 0.02), 0.014, 0.003).of("steel_worn") + join([plate(rect(0.105, 0.012, 0.003), 0.006, 0.0015).move(0, -0.09 + 0.03 * i, 0.0135) for i in range(7)]).of("rubber") + box(0.05, 0.16, 0.03, 0.004).move(0, 0, -0.0295).of("frame")
        p += q.on(place((s * 0.17, -2.30, FLOOR + 0.155), (0, 1, 0.75), (0, -0.75, 1))) + xtube(0.016, s * 0.17 - 0.06, s * 0.17 + 0.06, n=16).move(y=-2.228, z=FLOOR + 0.052).of("steel") + tube([(s * 0.17, -2.315, FLOOR + 0.165), (s * 0.17, -2.43, FLOOR + 0.12)], 0.014, n=12).of("steel_worn") + box(0.07, 0.03, 0.07, 0.005).move(s * 0.17, -2.43, FLOOR + 0.085).of("frame")
    return p


def walls():
    """Padding between ribs on the side walls, pipes and cables along them, a handle beside each pane."""
    p = Part()
    n = np.array([-1, 0, -0.08]); n = n / np.linalg.norm(n)
    for s in (-1, 1):
        q = Part(); w = lambda y, z: place((0.92 - 0.08 * (z - 0.9) - 0.1003, y, z), n, (0, 0, 1))  # noqa: E731
        for y, l in ((-2.05, 0.36), (-1.66, 0.36), (-1.29, 0.30)):
            if y > -1.9 or s: q += cushion(l, 0.30, 0.026, 3, "pad").on(w(y, 1.05))
        for y in (-1.855, -1.465):
            q += box(0.022, 0.38, 0.036, 0.003).on(w(y, 1.05)).of("frame") + hexbolt(0.014, washer=False).on(w(y, 1.05).lift(0.035)) + hexbolt(0.014, washer=False).on(w(y, 1.18).lift(0.035))
        q += grip(0.24, 0.05, 0.011).on(place((0.800 - 0.005, -1.66, 1.245), n, (0, 0, 1)))
        for i, r in enumerate((0.011, 0.008, 0.008)):            # along the wall, held by clips
            x = 0.792 - 0.024 * i; q += tube([(x - 0.01, -2.20, 0.870), (x - 0.01, -1.12, 0.870)], r, n=10).smooth(60).of(("steel", "hose", "red")[i])
        q += join([box(0.085, 0.020, 0.012, 0.003).move(0.760, y, 0.878).of("frame") for y in (-2.1, -1.855, -1.465, -1.16)])
        p += q if s > 0 else q.mirror("x")
    return p


def room():
    return floor() + ladder_in() + seat() + dash() + side(1) + side(-1) + overhead() + pedals() + walls()


# ---------------------------------------------------------------- the lid, a link of its own: it opens
def lid():
    """In its closed place, in the frame of the torso: with a wheel, a pad for the head and a strap underneath."""
    p = d.hatch_lid()
    p += (ringof(0.085, 0.103, 0.018, 0.006, n=32).move(z=0.045).of("steel_worn") + turned([(0.022, -0.002), (0.022, 0.066), (0, 0.066)], n=16).of("steel") + join([box(0.19, 0.012, 0.010, 0.003).move(z=0.049).turn(60 * i).of("steel_worn") for i in range(3)])).turn(180, "x").move(z=0.1125)
    return p.on(HG)


def hatch_hinge():
    """Where the lid turns: (place, turn) in the frame of the torso; it opens about its x."""
    M = np.eye(4); M[:3, :3] = np.stack([HG.x, HG.y, HG.z], 1); M[:3, 3] = HG.at
    return M @ T_(*HINGE)


def open_lid(a=-105):
    H = hatch_hinge(); return lid().put(H @ R_(a) @ np.linalg.inv(H))


PARTS = dict(hull=hull, armour=hull_armour, cockpit=cockpit, cabin=room, brow=d.brow, lid=lid, lid_open=open_lid)


def stuffs(m, c):
    c("plastic", "#1b1c1d", 0.55, worn=0.2, dirt=0.2, dust=0.3); c("pad", "#4a4d44", 0.9, worn=0.3, dirt=0.3, dust=0.4)
    c("belt", "#5b5a45", 0.85, worn=0.35, dirt=0.35, dust=0.3); c("red", "#a3211b", 0.45, worn=0.25, dirt=0.25, dust=0.2)
    c("aid", "#3f4a36", 0.6, worn=0.3, dirt=0.3, dust=0.3); c("white", "#d9d8d0", 0.6)
    for n, k, g in (("lit_amber", "#ff9a2e", 1.2), ("lit_red", "#ff2a1a", 1.2), ("lit_green", "#3dff7a", 1.0), ("lit_warm", "#ffe2b0", 1.5)):
        m.stuff(n, colour=k, rough=0.3, glow=g)
