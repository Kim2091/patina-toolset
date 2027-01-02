"""What goes on behind the walker while it comes on: a tank that crosses on the old ruts, trails dust and fires twice, and tracers from both sides."""
import march
import numpy as np
import field_ground as G
import tank as TANK
from patina.shape.motion import ease, shift, turn

WAY = np.array([(34, 19), (26, 18.8), (20, 18.2), (12, 16.4), (8, 15.0), (4, 14.1), (0, 13.9), (-3, 13.5), (-9, 11.6), (-17, 6.4), (-22, 3.4), (-27, 1.2), (-34, 0.0), (-46, -0.8)], float)
SPEED, AT = 5.0, (3.0, 16.5)                                      # metres a second; at 3 s it is where x = 16.5, just outside the picture
FIRES = (5.2, 9.0)
_f = None


def _way():
    """The way as places every 5 cm, smoothed, and how far along each is."""
    global _f
    if _f is None:
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(WAY, axis=0), axis=1))]; s = np.arange(0, d[-1], .05); p = np.stack([np.interp(s, d, WAY[:, i]) for i in (0, 1)], 1)
        k = np.hanning(121); k /= k.sum(); p = np.stack([np.convolve(np.pad(p[:, i], 60, mode="reflect", reflect_type="odd"), k, "valid") for i in (0, 1)], 1)
        s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; now = march.NOW[0]; march.NOW[0] = -1e9                           # without the prints of the walker
        t = np.gradient(p, axis=0); t /= np.linalg.norm(t, axis=1, keepdims=True); n = np.stack([-t[:, 1], t[:, 0]], 1)
        z = np.stack([G._rest(*(p + n * e).T) for e in (-1.32, 1.32)], 1); march.NOW[0] = now; k = np.hanning(61); k /= k.sum()
        z = np.stack([np.convolve(np.pad(z[:, i], 30, mode="edge"), k, "valid") for i in (0, 1)], 1); _f = s, p, z
    return _f


def off(x, y):
    """Metres from the middle of its way."""
    from scipy.spatial import cKDTree
    return cKDTree(_way()[1]).query(np.stack([x, y], 1))[0]


def along(t):
    s, p, _ = _way(); return float(s[np.argmin(abs(p[:, 0] - AT[1]))]) + SPEED * (t - AT[0])


def tank(t):
    """Its frame: front -y, tracks on z = 0; it follows the ground and nods when it fires."""
    s, p, z = _way(); d = along(t); at = lambda q, a: np.array([np.interp(a, s, q[:, i]) for i in range(q.shape[1])])
    a, b, m = at(p, d + 2.2), at(p, d - 2.2), at(p, d); za, zb, zm = at(z, d + 2.2), at(z, d - 2.2), at(z, d); w = a - b; L = np.linalg.norm(w)
    kick = sum(1.6 * np.exp(-3.2 * (t - f)) * np.sin(9 * (t - f)) for f in FIRES if t > f)
    nose = np.degrees(np.arctan2(za.mean() - zb.mean(), L)) + 0.5 * np.sin(7.3 * t) + 0.3 * np.sin(11.9 * t) + kick; lean = np.degrees(np.arctan2(zm[1] - zm[0], 2.64))
    return shift(*m, float(max(zm.mean(), (za.mean() + zb.mean()) / 2)) + 0.02 * np.sin(8.1 * t)) @ turn(np.degrees(np.arctan2(w[0], -w[1])), "z") @ turn(-nose) @ turn(-lean, "y")


PARKED = shift(-24, 8, 30)                                        # where it stands as built, free in the air


def how(t):
    """Turret, gun and wheels at t: it looks for the enemy beyond the left edge of the picture; the barrel runs back at each shot and comes home slowly."""
    back = sum(0.34 * min((t - f) / 0.05, 1) * np.exp(-3.5 * max(t - f - 0.05, 0)) for f in FIRES if t > f)
    return dict(yaw=ease(t, (3, -4), (4.6, 16), (6.0, 16), (8.4, -14), (10, -14), (13, 5)), pitch=1.5, recoil=back, travel=along(t) + 1.0)


def links(t):
    """{link: matrix} of all that moves on it; before the film begins: as built."""
    base, M = (PARKED, TANK.rest("tank")) if t < 0 else (tank(t), TANK.rest("tank", **how(t)))
    return {f"tank_{k}": base @ m for k, m in M.items()}


_names = None
def link_of(name):
    global _names
    _names = _names or sorted(TANK.rest("tank"), key=len, reverse=True); q = name[5:]
    return "tank_" + next(l for l in _names if q == l or q.startswith(l + "_"))


def muzzle(t):
    p, d = TANK.places("tank", **how(t))["muzzle"]; M = tank(t); return (M @ (*p, 1))[:3], M[:3, :3] @ d


# ---------------------------------------------------------------- tracers: (first, rounds, a second, from, to, colour)
_spot = lambda far, way, z: np.array([16 + far * np.cos(np.radians(way)), -25 + far * np.sin(np.radians(way)), z])  # noqa: E731
RED, PALE = np.array((1, .38, .12)) * 22, np.array((.75, 1, .55)) * 15
FIRE = [(3.1, 9, 11, _spot(98, 101, 7.5), _spot(74, 158, 5), RED), (4.3, 7, 9, _spot(84, 152, 3), _spot(101, 103, 9), PALE), (5.7, 12, 12, _spot(113, 106, 12), _spot(70, 160, 9), RED), (7.2, 8, 9, _spot(92, 149, 4), _spot(112, 108, 7), PALE),
        (8.0, 7, 11, _spot(98, 101, 7.5), _spot(80, 156, 3), RED), (9.6, 12, 12, _spot(118, 114, 14), _spot(66, 163, 12), RED), (10.3, 9, 9, _spot(88, 154, 4), _spot(118, 115, 12), PALE), (12.0, 8, 11, _spot(104, 110, 8), _spot(75, 160, 5), RED),
        (16.1, 8, 9, _spot(92, 151, 4), _spot(104, 111, 8), PALE), (18.3, 9, 11, _spot(104, 110, 8), _spot(75, 162, 7), RED)]


def tracers(t):
    """Bright lines that are on their way at t, a flicker where they come from, and sparks where the last ones strike."""
    out = []
    for n, (first, rounds, rate, a, b, c) in enumerate(FIRE):
        if not first <= t < first + rounds / rate + 1.2: continue
        g = np.random.default_rng(500 + n)
        for k in range(rounds):
            when = first + (k + .3 * g.uniform()) / rate; end = b + g.normal(0, 1.0, 3) * (1.6, 1.6, .9); w = end - a; L = np.linalg.norm(w); w = w / L; s = (t - when) * 210; old = t - when - L / 210
            if 0 <= t - when < .04: out.append((a, a + w * .9, .22, c * 1.3))
            if 0 < s < L: drop = np.array((0, 0, -3.0 * (s / 210) ** 2)); out.append((a + w * max(s - 7, 0) + drop, a + w * s + drop, .05, c))
            if 0 <= old < .3:
                for _ in range(7): v = -w * g.uniform(2, 9) + g.normal(0, 4, 3); p = end + v * old - (0, 0, 4.9 * old * old); out.append((p, p + v * .02, .03, c * (1 - old / .3)))
    for f in FIRES:
        if 0 <= t - f < .9:
            m, d = muzzle(f); s = (t - f) * 420
            if t - f < .05: out += [(m, m + d * 1.9, .34, np.array((1, .62, .28)) * 40), (m - (0, 0, .1), m + np.array((d[1], -d[0], 0)) * .9, .2, np.array((1, .55, .2)) * 26), (m, m - np.array((d[1], -d[0], 0)) * .9, .2, np.array((1, .55, .2)) * 26)]
            out.append((m + d * max(s - 9, 0), m + d * s, .06, np.array((1, .5, .18)) * 26))
    return out
