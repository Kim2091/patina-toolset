// The air of the battle, for patina/model/trace.wgsl: sky, haze, blown sand, smoke and fire.
struct Vol { to: mat4x4<f32>, thick: vec4<f32>, smoke: vec4<f32>, dust: vec4<f32>, lay: vec4<f32> };   // to: world -> 0..1; thick: smoke, dust per metre, glow, size of a unit in metres; lay: where its light lies in the stack (z0, dz, share x, share y)
const VOLUMES = 8u;
@group(1) @binding(0) var<uniform> vols: array<Vol, 8>;
@group(1) @binding(1) var smp: sampler;
@group(1) @binding(2) var v0: texture_3d<f32>;
@group(1) @binding(3) var v1: texture_3d<f32>;
@group(1) @binding(4) var v2: texture_3d<f32>;
@group(1) @binding(5) var v3: texture_3d<f32>;
@group(1) @binding(6) var v4: texture_3d<f32>;
@group(1) @binding(7) var v5: texture_3d<f32>;
@group(1) @binding(8) var v6: texture_3d<f32>;
@group(1) @binding(9) var v7: texture_3d<f32>;
@group(1) @binding(10) var lit: texture_3d<f32>;          // the sun and the sky inside the smoke
@group(1) @binding(11) var veil: texture_3d<f32>;         // haze and sand between the eye and a place of the picture at some distance: light that they send here, and the share that comes through
fn gas(k: u32, p: vec3<f32>) -> vec3<f32> {                                       // thinner towards the sides and the top of its box: it must not end like a cut
    let e = smoothstep(vec3<f32>(0.0), vec3<f32>(0.10), min(p, vec3<f32>(1.0) - p));
    return stored(k, p) * e.x * e.y * select(e.z, 1.0, p.z < 0.5);
}
fn stored(k: u32, p: vec3<f32>) -> vec3<f32> {
    if (any(p < vec3<f32>(0.0)) || any(p > vec3<f32>(1.0))) { return vec3<f32>(0.0); }
    switch k {
        case 0u: { return textureSampleLevel(v0, smp, p, 0.0).xyz; } case 1u: { return textureSampleLevel(v1, smp, p, 0.0).xyz; }
        case 2u: { return textureSampleLevel(v2, smp, p, 0.0).xyz; } case 3u: { return textureSampleLevel(v3, smp, p, 0.0).xyz; }
        case 4u: { return textureSampleLevel(v4, smp, p, 0.0).xyz; } case 5u: { return textureSampleLevel(v5, smp, p, 0.0).xyz; }
        case 6u: { return textureSampleLevel(v6, smp, p, 0.0).xyz; } default: { return textureSampleLevel(v7, smp, p, 0.0).xyz; }
    }
}
fn hash(p: vec3<f32>) -> f32 {                                                     // whole numbers: with fract() the card rounds one corner differently from cell to cell, and that is a straight edge in the sky
    var q = vec3<u32>(vec3<i32>(p)) * vec3<u32>(1597334677u, 3812015801u, 2798796415u); var h = (q.x ^ q.y ^ q.z) * 1597334677u; h ^= h >> 16u; h *= 2246822519u; h ^= h >> 13u;
    return f32(h >> 8u) / 16777216.0;
}
fn noise(p: vec3<f32>) -> f32 {
    let i = floor(p); let f = fract(p); let w = f * f * (3.0 - 2.0 * f);
    let a = mix(mix(hash(i), hash(i + vec3<f32>(1.0, 0.0, 0.0)), w.x), mix(hash(i + vec3<f32>(0.0, 1.0, 0.0)), hash(i + vec3<f32>(1.0, 1.0, 0.0)), w.x), w.y);
    let b = mix(mix(hash(i + vec3<f32>(0.0, 0.0, 1.0)), hash(i + vec3<f32>(1.0, 0.0, 1.0)), w.x), mix(hash(i + vec3<f32>(0.0, 1.0, 1.0)), hash(i + vec3<f32>(1.0, 1.0, 1.0)), w.x), w.y);
    return mix(a, b, w.z);
}
fn fbm(p0: vec3<f32>) -> f32 { var p = p0; var s = 0.0; var a = 0.5; for (var i = 0; i < 6; i += 1) { s += a * noise(p); p = p * 2.03 + 17.1; a *= 0.52; } return s; }
fn thick(k: u32, g: vec3<f32>) -> f32 { return g.x * vols[k].thick.x + g.z * vols[k].thick.y; }
fn into(k: u32, p: vec3<f32>) -> vec3<f32> { return (vols[k].to * vec4<f32>(p, 1.0)).xyz; }
fn span(k: u32, o: vec3<f32>, d: vec3<f32>) -> vec2<f32> {
    let a = into(k, o); let b = (vols[k].to * vec4<f32>(d, 0.0)).xyz;
    let i = 1.0 / select(b, vec3<f32>(1e-7), abs(b) < vec3<f32>(1e-7));
    let x = (vec3<f32>(0.0) - a) * i; let y = (vec3<f32>(1.0) - a) * i;
    let lo = min(x, y); let hi = max(x, y);
    return vec2<f32>(max(max(lo.x, lo.y), lo.z), min(min(hi.x, hi.y), hi.z));
}
fn through(k: u32, p: vec3<f32>, d: vec3<f32>, n: u32, j: f32) -> f32 {          // share of the light that comes through volume k from p towards d
    let s = span(k, p, d); let a = max(s.x, 0.0);
    if (s.y <= a) { return 1.0; }
    let h = (s.y - a) / f32(n); var o = 0.0;
    for (var i = 0u; i < n; i += 1u) { o += thick(k, gas(k, into(k, p + d * (a + (f32(i) + j) * h)))); }
    return exp(-o * h);
}
// ------------------------------------------------------------------ worked out once for a picture
@group(2) @binding(0) var made: texture_storage_3d<rgba16float, write>;
@group(2) @binding(1) var<uniform> which: vec4<u32>;
@group(2) @binding(2) var<uniform> from_: mat4x4<f32>;
@compute @workgroup_size(4, 4, 4) fn light_up(@builtin(global_invocation_id) g: vec3<u32>) {
    let k = which.x; let n = which.yzw;
    if (any(g >= n)) { return; }
    let p = (from_ * vec4<f32>((vec3<f32>(g) + 0.5) / vec3<f32>(n), 1.0)).xyz;
    let s = through(k, p, c.sun.xyz, 40u, 0.5);
    let up = (through(k, p, vec3<f32>(0.0, 0.0, 1.0), 20u, 0.5) * 2.0 + through(k, p, normalize(vec3<f32>(1.0, 0.3, 0.7)), 16u, 0.5) + through(k, p, normalize(vec3<f32>(-0.7, 0.8, 0.7)), 16u, 0.5) + through(k, p, normalize(vec3<f32>(-0.3, -1.0, 0.7)), 16u, 0.5)) / 5.0;
    textureStore(made, g + vec3<u32>(0u, 0u, u32(vols[k].lay.x)), vec4<f32>(s, up, 0.0, 0.0));
}

// Haze and sand, all along the way of every fourth pixel. They are soft, so a picture of them is enough, and the rounds only look into it: fourteen shadow rays fewer for each pixel and round.
const VEIL_FAR = 420.0;
fn veil_way(u: f32) -> f32 { return VEIL_FAR * (0.02 * u + 0.28 * u * u + 0.70 * u * u * u * u); }
@compute @workgroup_size(4, 4) fn veil_up(@builtin(global_invocation_id) id0: vec3<u32>) {
    let n = textureDimensions(made); let id = vec2<u32>(id0.x, id0.y + c.num.z);
    if (any(id >= n.xy) || id.y >= c.num.w) { return; }
    begin(id.y * n.x + id.x);
    var got = vec3<f32>(0.0); var open = 1.0; var was = 0.0;
    let f0 = c.back * vec4<f32>((f32(id.x) + 0.5) / f32(n.x) * 2.0 - 1.0, 1.0 - (f32(id.y) + 0.5) / f32(n.y) * 2.0, 1.0, 1.0); let mid = normalize(f0.xyz / f0.w - c.eye.xyz);
    let s = dot(mid, c.sun.xyz); let ph = 0.62 * hg(s, 0.62) + 0.38 * hg(s, -0.15);
    let grey = c.skycol.rgb * vec3<f32>(0.72, 0.66, 0.59) + c.suncol.rgb * (0.018 + 0.09 * pow(max(s, 0.0), 4.0));
    textureStore(made, vec3<u32>(id, 0u), vec4<f32>(0.0, 0.0, 0.0, 1.0));
    for (var k = 1u; k < n.z; k += 1u) {
        let t = veil_way(f32(k) / f32(n.z - 1u)); let h = t - was; var light = vec3<f32>(0.0); var both = 0.0;
        for (var i = 0u; i < which.x; i += 1u) {                                      // some places of the cell
            let xy = (vec2<f32>(id) + vec2<f32>(dice(), dice())) / vec2<f32>(n.xy); let f = c.back * vec4<f32>(xy.x * 2.0 - 1.0, 1.0 - xy.y * 2.0, 1.0, 1.0); let d = normalize(f.xyz / f.w - c.eye.xyz);
            let p = c.eye.xyz + d * (was + (f32(i) + dice()) / f32(which.x) * h);
            let a = c.haze.x * exp(-max(p.z, 0.0) / c.haze.y); let b = sand(p); let sunny = free_to(p, c.sun.xyz);
            light += a * grey * (0.45 + 0.55 * sunny) + b * (vec3<f32>(1.0, 0.80, 0.56) * (c.suncol.rgb * (1.25 * ph + 0.045) * sunny + c.skycol.rgb * 0.62)); both += a + b;
        }
        let q = exp(-both / f32(which.x) * h); got += open * (1.0 - q) * light / max(both, 1e-7); open *= q; was = t;
        textureStore(made, vec3<u32>(id, k), vec4<f32>(got, open));
    }
}
fn lit_at(k: u32, p: vec3<f32>) -> vec2<f32> {
    let d = vec3<f32>(textureDimensions(lit)); let l = vols[k].lay;
    let n = vec3<f32>(l.z * d.x, l.w * d.y, l.y);
    let q = clamp(p * n, vec3<f32>(0.5), n - 0.5) + vec3<f32>(0.0, 0.0, l.x);
    return textureSampleLevel(lit, smp, q / d, 0.0).xy;
}
fn glow(h: f32) -> vec3<f32> {                                                     // soot that hot: dark red, orange, yellow white
    let t = clamp(h, 0.0, 2.2);
    return vec3<f32>(3.4, 0.80, 0.09) * pow(t, 1.8) * smoothstep(0.06, 0.35, t) + vec3<f32>(5.0, 4.0, 2.2) * pow(max(t - 0.55, 0.0), 2.0) * 2.5;
}
fn sky(d: vec3<f32>) -> vec3<f32> {
    let s = max(dot(d, c.sun.xyz), 0.0); let z = max(d.z, 0.0);
    var col = mix(c.skycol.rgb * vec3<f32>(0.98, 0.90, 0.80), c.skycol.rgb * vec3<f32>(0.30, 0.44, 0.72), smoothstep(0.0, 0.55, z));
    col += c.suncol.rgb * (0.022 * pow(s, 5.0) + 0.05 * pow(s, 60.0));
    let q = d.xy / (z + 0.16);                                                     // broken cloud, lit by the sun, and old smoke low over the land
    let a = fbm(vec3<f32>(q * 1.1, 1.3)); let b = fbm(vec3<f32>(q * 2.6 + a * 2.2, 4.0)); let e = fbm(vec3<f32>(q * 1.1 + 0.16 * c.sun.xy, 1.3));
    let cover = smoothstep(0.40, 0.66, 0.66 * a + 0.38 * b);
    let bright = 0.56 + 0.44 * tanh(7.0 * (a - e));                           // thinner towards the sun: that side is lit
    let cloud = c.suncol.rgb * 0.066 * bright + c.skycol.rgb * vec3<f32>(0.50, 0.54, 0.62) * 0.60;
    col = mix(col, cloud, cover * smoothstep(0.02, 0.20, z) * 0.9);
    return mix(col, c.skycol.rgb * vec3<f32>(0.60, 0.55, 0.50), 0.5 * smoothstep(0.24, 0.0, z) * smoothstep(0.35, 0.65, fbm(vec3<f32>(d.xy * 3.0, z * 9.0))));
}
fn curled(p: vec3<f32>, k: f32) -> vec3<f32> {                                     // what is finer than a cell of the grid
    let a = p / k * 2.3; let b = p / k * 6.1;
    return p + k * (0.34 * (vec3<f32>(noise(a), noise(a + 31.7), noise(a + 77.3)) - 0.5) + 0.15 * (vec3<f32>(noise(b + 9.1), noise(b + 53.9), noise(b + 91.3)) - 0.5));
}
fn hg(x: f32, g: f32) -> f32 { return (1.0 - g * g) / (12.566 * pow(1.0 + g * g - 2.0 * g * x, 1.5)); }
fn hazed(o: vec3<f32>, d: vec3<f32>, t: f32) -> f32 {                             // share that comes through the haze over t metres; it thins out upwards
    let h = c.haze.y; let a = c.haze.x * exp(-max(o.z, 0.0) / h);
    let k = d.z / h; let x = k * t;
    return exp(-a * select(t * (1.0 - 0.5 * x), (1.0 - exp(-min(x, 60.0))) / k, abs(x) > 1e-3));
}
fn air(d: vec3<f32>) -> vec3<f32> {
    let s = dot(d, c.sun.xyz);
    return c.skycol.rgb * vec3<f32>(0.72, 0.66, 0.59) + c.suncol.rgb * (0.018 + 0.09 * pow(max(s, 0.0), 4.0));
}
fn calm(d: vec3<f32>) -> vec3<f32> {                                       // the sky without its single clouds and without the sun itself
    let s = max(dot(d, c.sun.xyz), 0.0);
    return mix(c.skycol.rgb * vec3<f32>(1.16, 1.06, 0.95), c.skycol.rgb * vec3<f32>(0.62, 0.74, 0.95), smoothstep(0.0, 0.55, max(d.z, 0.0))) + c.suncol.rgb * 0.035 * pow(s, 5.0);
}
fn sand(p: vec3<f32>) -> f32 {                                    // blown sand per metre, in clouds that are dragged along the ground
    let go = vec2<f32>(-0.841, 0.541); let q = p.xy - vec2<f32>(-5.60, 3.60) * c.haze.z;
    let along = dot(q, go); let side = dot(q, vec2<f32>(-go.y, go.x)); let t = c.haze.z;
    let big = noise(vec3<f32>(along * 0.030, side * 0.055, p.z * 0.07 - t * 0.05)); let mid = fbm(vec3<f32>(along * 0.10 + 1.4 * big, side * 0.22, p.z * 0.30 + along * 0.05 - t * 0.12));
    let cloud = smoothstep(0.34, 0.80, 0.55 * big + 0.50 * mid) * exp(-max(p.z, 0.0) / 6.5);
    let low = smoothstep(0.42, 0.75, fbm(vec3<f32>(along * 0.16 - t * 0.5, side * 0.75, p.z * 1.1 - t * 0.3))) * exp(-max(p.z, 0.0) / 0.55);      // streams over the ground
    return c.haze.w * (0.10 * exp(-max(p.z, 0.0) / 14.0) + 1.0 * cloud + 2.2 * low * smoothstep(3.0, 9.0, distance(p, c.eye.xyz)));
}
fn veiled(xy: vec2<f32>, t: f32) -> vec4<f32> {
    let n = f32(textureDimensions(veil).z); var a = 0.0; var b = 1.0;
    for (var i = 0; i < 10; i += 1) { let m = 0.5 * (a + b); if (veil_way(m) < t) { a = m; } else { b = m; } }
    return textureSampleLevel(veil, smp, vec3<f32>(xy, (0.5 * (a + b) * (n - 1.0) + 0.5) / n), 0.0);
}
fn behind(id: vec2<u32>, d: vec3<f32>) -> vec3<f32> { return sky(normalize(vec3f(d.xy, max(d.z, 0.0)))); }
fn sunlit(p: vec3<f32>) -> f32 { var e = 1.0; for (var k = 0u; k < c.num.x; k += 1u) { e *= through(k, p, c.sun.xyz, 12u, dice()); } return e; }

fn medium(id: vec2<u32>, d: vec3<f32>, far: f32) -> vec4<f32> {
    let xy = (vec2<f32>(id) + 0.5) / c.size.xy;
    var w = veiled(xy, min(far, VEIL_FAR));
    if (far > VEIL_FAR) {
        let s = dot(d, c.sun.xyz); let grey = c.skycol.rgb * vec3<f32>(0.72, 0.66, 0.59) + c.suncol.rgb * (0.018 + 0.09 * pow(max(s, 0.0), 4.0));
        let k = hazed(c.eye.xyz + d * VEIL_FAR, d, far - VEIL_FAR); w = vec4<f32>(w.rgb + w.w * (1.0 - k) * grey, w.w * k);
    }
    var order: array<u32, 8>; var spans: array<vec2<f32>, 8>; var n = 0u;
    for (var k = 0u; k < c.num.x; k += 1u) {
        var s = span(k, c.eye.xyz, d); s = vec2<f32>(max(s.x, 0.05), min(s.y, far));
        if (s.y <= s.x) { continue; }
        var i = n; while (i > 0u && spans[i - 1u].x > s.x) { spans[i] = spans[i - 1u]; order[i] = order[i - 1u]; i -= 1u; }
        spans[i] = s; order[i] = k; n += 1u;
    }
    var open = 1.0; var got = vec3<f32>(0.0); let look = dot(d, c.sun.xyz);
    let j = fract(f32(pixel >> 8u) / 16777216.0 + c.size.z * 0.61803398875);           // the rounds of a pixel spread their steps evenly
    let turn = (pixel >> 5u) % 7u + u32(c.size.z) * 3u; let ph = 0.60 * hg(look, 0.55) + 0.40 * hg(look, -0.25);
    for (var q = 0u; q < n; q += 1u) {
        let k = order[q]; let s = spans[q]; let steps = u32(c.size.w); let h = (s.y - s.x) / f32(steps); var gate = -1.0;
        for (var i = 0u; i < steps; i += 1u) {
            if (open < 0.004) { break; }
            let t = s.x + (f32(i) + j) * h; let p = c.eye.xyz + d * t; let u = into(k, curled(p, vols[k].thick.w)); var a = gas(k, u);
            if (a.x + a.y + a.z > 0.01) { let w = p / vols[k].thick.w; let r = noise(w * 9.0) * 0.6 + noise(w * 21.0) * 0.4; a *= vec3<f32>(0.45 + 1.1 * r, 0.62 + 0.76 * r, 0.45 + 1.1 * r); }
            let e = thick(k, a); if (e < 1e-3 && a.y < 0.02) { continue; }
            if (gate < 0.0 || i % 7u == turn % 7u) { gate = free_to(p, c.sun.xyz); }              // things throw their shadows through the smoke as well
            let L = lit_at(k, u); let share = a.x * vols[k].thick.x / max(e, 1e-6);
            let alb = mix(vols[k].dust.rgb, vols[k].smoke.rgb, clamp(share, 0.0, 1.0));
            // light that is scattered many times gets deeper and comes out on all sides (Wrenninge 2013: a few weaker, smoother copies)
            let light = c.suncol.rgb * gate * (L.x * ph * 2.2 + 0.11 * pow(L.x, 0.5) + 0.05 * pow(L.x, 0.22)) + c.skycol.rgb * vec3<f32>(0.92, 0.96, 1.05) * (0.2 + 0.8 * L.y) * 0.62;
            let a1 = 1.0 - exp(-e * h); let hz = veiled(xy, t);
            got += open * (a1 * (hz.rgb + hz.w * alb * light) + glow(a.y) * vols[k].thick.z * h * hz.w);
            open *= 1.0 - a1;
        }
    }
    return vec4<f32>(w.rgb * open + got, w.w * open);
}
