"""Blown sand for the film: uneven, driven by the wind, lit by the sun with the shadows of things in it. Puts itself in the place of the even haze of trace.wgsl, for what stands in it and for the smoke alike."""
import numpy as np

WIND = np.array((-5.6, 3.6, 0.0))                                 # metres a second, the way the smoke leans
CODE = """
const SAND = 14u;
var<private> veil: array<vec4<f32>, 15>;                          // up to each distance: light that the sand sends here, and the share that comes through
var<private> veil_at: array<f32, 15>;
fn sand(p: vec3<f32>) -> f32 {                                    // blown sand per metre, in clouds that are dragged along the ground
    let go = vec2<f32>(-0.841, 0.541); let q = p.xy - vec2<f32>(WINDX, WINDY) * c.haze.z;
    let along = dot(q, go); let side = dot(q, vec2<f32>(-go.y, go.x)); let t = c.haze.z;
    let big = noise(vec3<f32>(along * 0.030, side * 0.055, p.z * 0.07 - t * 0.05)); let mid = fbm(vec3<f32>(along * 0.10 + 1.4 * big, side * 0.22, p.z * 0.30 + along * 0.05 - t * 0.12));
    let cloud = smoothstep(0.34, 0.80, 0.55 * big + 0.50 * mid) * exp(-max(p.z, 0.0) / 6.5);
    let low = smoothstep(0.42, 0.75, fbm(vec3<f32>(along * 0.16 - t * 0.5, side * 0.75, p.z * 1.1 - t * 0.3))) * exp(-max(p.z, 0.0) / 0.55);      // streams over the ground
    return c.haze.w * (0.10 * exp(-max(p.z, 0.0) / 14.0) + 1.0 * cloud + 2.2 * low * smoothstep(3.0, 9.0, distance(p, c.eye.xyz)));
}
fn blow(d: vec3<f32>, far: f32) {
    let s = dot(d, c.sun.xyz); let ph = 0.62 * hg(s, 0.62) + 0.38 * hg(s, -0.15);
    let far_ = min(far, 420.0); var got = vec3<f32>(0.0); var open = 1.0; var was = 0.0; veil[0] = vec4<f32>(0.0, 0.0, 0.0, 1.0); veil_at[0] = 0.0;
    let grey = c.skycol.rgb * vec3<f32>(0.72, 0.66, 0.59) + c.suncol.rgb * (0.018 + 0.09 * pow(max(s, 0.0), 4.0));
    for (var i = 1u; i <= SAND; i += 1u) {
        let u = f32(i) / f32(SAND); let t = far_ * (0.35 * u + 0.65 * u * u * u); let h = t - was; let p = c.eye.xyz + d * (was + dice() * h);
        let a = c.haze.x * exp(-max(p.z, 0.0) / c.haze.y); let b = sand(p); let both = a + b;
        let sunny = free_to(p, c.sun.xyz);
        let light = (a * grey * (0.45 + 0.55 * sunny) + b * (vec3<f32>(1.0, 0.80, 0.56) * (c.suncol.rgb * (1.25 * ph + 0.045) * sunny + c.skycol.rgb * 0.62))) / max(both, 1e-7);
        let k = exp(-both * h); got += open * (1.0 - k) * light; open *= k; was = t; veil[i] = vec4<f32>(got, open); veil_at[i] = t;
    }
    if (far > far_) { let k = hazed(c.eye.xyz + d * far_, d, far - far_); got += open * (1.0 - k) * grey; open *= k; veil[SAND] = vec4<f32>(got, open); veil_at[SAND] = far; }
}
fn veiled(t: f32) -> vec4<f32> {
    for (var i = 1u; i <= SAND; i += 1u) { if (t <= veil_at[i]) { return mix(veil[i - 1u], veil[i], clamp((t - veil_at[i - 1u]) / max(veil_at[i] - veil_at[i - 1u], 1e-5), 0.0, 1.0)); } }
    return veil[SAND];
}
""".replace("WINDX", f"{WIND[0]:.2f}").replace("WINDY", f"{WIND[1]:.2f}")


def source(code):
    def put(a, b):
        nonlocal code
        assert code.count(a) == 1, (code.count(a), a); code = code.replace(a, b)
    put("struct Spot {", CODE + "struct Spot {")
    put("col = mix(air(d), col, hazed(c.eye.xyz, d, far));", "blow(d, far); let w_ = veil[SAND]; col = w_.rgb + w_.w * col;")
    put("} else { col = mix(air(d), sky(normalize(vec3<f32>(d.xy, max(d.z, 0.0)))), hazed(c.eye.xyz, d, far)); }", "} else { blow(d, far); let w_ = veil[SAND]; col = w_.rgb + w_.w * sky(normalize(vec3<f32>(d.xy, max(d.z, 0.0)))); }")
    put("let hz = hazed(c.eye.xyz, d, t);", "let hz = veiled(t);")
    put("mix(air(d), alb * light, hz)", "(hz.rgb + hz.w * alb * light)")
    put("* vols[k].thick.z * h * hz);", "* vols[k].thick.z * h * hz.w);")
    return code


def grains(t, eye, to, n=1500):
    """Single grains close to the camera, drawn as the short lines that they are while the shutter is open."""
    g = np.random.default_rng(17); box = np.array((26.0, 26.0, 5.0)); p0 = g.uniform(0, 1, (n, 3)) * box; v = WIND * g.uniform(.8, 1.5, n)[:, None] + g.normal(0, .5, (n, 3)) * (1, 1, .8)
    ahead = (np.asarray(to, float) - eye) * (1, 1, 0); mid = np.asarray(eye) + ahead / np.linalg.norm(ahead) * 12 - (13, 13, 0); mid[2] = 0.05
    p = (p0 + v * t) % box; p[:, 2] = (p0[:, 2] + .25 * np.sin(2.1 * t + p0[:, 0])) % box[2]; p += mid
    return [(a, a + b * 0.010, 0.003, np.array((1, .80, .55)) * k) for a, b, k in zip(p, v, g.uniform(.05, .32, n)) if np.linalg.norm(a - eye) > 1.6]
