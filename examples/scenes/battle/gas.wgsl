// Speeds sit on the faces of the cells (x on the left one, y on the front one, z on the lower one), all else in their middles.
// Hot gas on a grid: it is carried along by its own movement, hot parts rise and cool, and nothing is pressed together. Metres and seconds.
struct U { n: vec4<u32>, a: vec4<f32>, b: vec4<f32>, wind: vec4<f32>, c: vec4<f32> };
// n: cells, number of sources; a: dx, dt, time, 1 = there is a ground; b: lift by heat, weight of smoke and dust, cooling 1/s, swirl; wind: metres per second, how fast the air takes it on; c: thinning 1/s smoke, dust; noise; 0
struct Source { at: vec4<f32>, go: vec4<f32>, gives: vec4<f32>, more: vec4<f32> };   // at, radius; speed, how strongly it is forced 1/s; smoke, heat, dust per second, swelling 1/s; second end of it, how ragged
@group(0) @binding(0) var<uniform> u: U;
@group(0) @binding(1) var vel: texture_3d<f32>;
@group(0) @binding(2) var phi: texture_3d<f32>;
@group(0) @binding(3) var hat: texture_3d<f32>;
@group(0) @binding(4) var smp: sampler;
@group(0) @binding(5) var out_: texture_storage_3d<rgba16float, write>;
@group(0) @binding(6) var<storage, read_write> prs: array<f32>;
@group(0) @binding(7) var<storage, read_write> div: array<f32>;
@group(0) @binding(8) var<storage, read> src: array<Source>;
@group(0) @binding(9) var<uniform> colour: vec4<u32>;

fn sz() -> vec3<f32> { return vec3<f32>(u.n.xyz); }
fn take(t: texture_3d<f32>, p: vec3<f32>) -> vec4<f32> { return textureSampleLevel(t, smp, p / sz(), 0.0); }
fn vat(i: vec3<i32>) -> vec3<f32> { return textureLoad(vel, clamp(i, vec3<i32>(0), vec3<i32>(u.n.xyz) - 1), 0).xyz; }
fn speed(p: vec3<f32>) -> vec3<f32> {
    return vec3<f32>(take(vel, p + vec3<f32>(0.5, 0.0, 0.0)).x, take(vel, p + vec3<f32>(0.0, 0.5, 0.0)).y, take(vel, p + vec3<f32>(0.0, 0.0, 0.5)).z);
}
fn mid(i: vec3<i32>) -> vec3<f32> { return 0.5 * (vat(i) + vec3<f32>(vat(i + vec3<i32>(1, 0, 0)).x, vat(i + vec3<i32>(0, 1, 0)).y, vat(i + vec3<i32>(0, 0, 1)).z)); }
fn back(p: vec3<f32>, s: f32) -> vec3<f32> {
    let k = s * u.a.y / u.a.x;
    return p - k * speed(p - 0.5 * k * speed(p));
}
fn idx(i: vec3<i32>) -> i32 { let n = vec3<i32>(u.n.xyz); return (i.z * n.y + i.y) * n.x + i.x; }
fn hash(p: vec3<f32>) -> f32 { var q = fract(p * vec3<f32>(0.1031, 0.1030, 0.0973)); q += dot(q, q.yxz + 33.33); return fract((q.x + q.y) * q.z); }
fn noise(p: vec3<f32>) -> f32 {
    let i = floor(p); let f = fract(p); let w = f * f * (3.0 - 2.0 * f);
    let a = mix(mix(hash(i), hash(i + vec3<f32>(1.0, 0.0, 0.0)), w.x), mix(hash(i + vec3<f32>(0.0, 1.0, 0.0)), hash(i + vec3<f32>(1.0, 1.0, 0.0)), w.x), w.y);
    let b = mix(mix(hash(i + vec3<f32>(0.0, 0.0, 1.0)), hash(i + vec3<f32>(1.0, 0.0, 1.0)), w.x), mix(hash(i + vec3<f32>(0.0, 1.0, 1.0)), hash(i + vec3<f32>(1.0, 1.0, 1.0)), w.x), w.y);
    return mix(a, b, w.z);
}
// the carried quantity at its old place
@compute @workgroup_size(8, 8, 4) fn carry(@builtin(global_invocation_id) g: vec3<u32>) {
    if (any(g >= u.n.xyz)) { return; }
    textureStore(out_, g, take(phi, back(vec3<f32>(g) + 0.5, 1.0)));
}
// the same way there and back shows what was blurred on it: half of that is put back
@compute @workgroup_size(8, 8, 4) fn mend(@builtin(global_invocation_id) g: vec3<u32>) {
    if (any(g >= u.n.xyz)) { return; }
    let p = vec3<f32>(g) + 0.5;
    let q = back(p, 1.0);
    let h = textureLoad(hat, g, 0);
    var v = h + 0.5 * (textureLoad(phi, g, 0) - take(hat, back(p, -1.0)));
    let i = vec3<i32>(floor(q - 0.5));
    var lo = vec4<f32>(1e9); var hi = vec4<f32>(-1e9);
    for (var k = 0; k < 8; k += 1) {
        let c = textureLoad(phi, clamp(i + vec3<i32>(k & 1, (k >> 1) & 1, k >> 2), vec3<i32>(0), vec3<i32>(u.n.xyz) - 1), 0);
        lo = min(lo, c); hi = max(hi, c);
    }
    v = clamp(v, lo, hi);
    let e = min(min(p, sz() - p), vec3<f32>(3.0)) / 3.0;                              // out of the box and gone
    let open = e.x * e.y * min(select(e.z, 1.0, u.a.w > 0.5 && p.z < sz().z * 0.5), 1.0);
    if (colour.x == 1u) { v *= mix(0.9, 1.0, open); }
    textureStore(out_, g, v);
}
@compute @workgroup_size(8, 8, 4) fn carryv(@builtin(global_invocation_id) g: vec3<u32>) {
    if (any(g >= u.n.xyz)) { return; }
    var v = vec3<f32>(0.0);
    for (var k = 0; k < 3; k += 1) {
        var h = vec3<f32>(0.0); h[k] = 0.5;
        v[k] = take(phi, back(vec3<f32>(g) + 0.5 - h, 1.0) + h)[k];
    }
    textureStore(out_, g, vec4<f32>(v, 0.0));
}
@compute @workgroup_size(8, 8, 4) fn mendv(@builtin(global_invocation_id) g: vec3<u32>) {
    if (any(g >= u.n.xyz)) { return; }
    let was = textureLoad(phi, g, 0); let now = textureLoad(hat, g, 0);
    var v = vec3<f32>(0.0);
    for (var k = 0; k < 3; k += 1) {
        var h = vec3<f32>(0.0); h[k] = 0.5;
        let p = vec3<f32>(g) + 0.5 - h;
        let i = vec3<i32>(floor(back(p, 1.0) + h - 0.5));
        var lo = 1e9; var hi = -1e9;
        for (var j = 0; j < 8; j += 1) { let c = textureLoad(phi, clamp(i + vec3<i32>(j & 1, (j >> 1) & 1, j >> 2), vec3<i32>(0), vec3<i32>(u.n.xyz) - 1), 0)[k]; lo = min(lo, c); hi = max(hi, c); }
        v[k] = clamp(now[k] + 0.5 * (was[k] - take(hat, back(p, -1.0) + h)[k]), lo, hi);
    }
    textureStore(out_, g, vec4<f32>(v, 0.0));
}
fn given(p: vec3<f32>, s: Source) -> f32 {
    let w = u.c.z;
    let ab = s.more.xyz - s.at.xyz;
    let t = clamp(dot(p - s.at.xyz, ab) / max(dot(ab, ab), 1e-9), 0.0, 1.0);
    let d = distance(p, s.at.xyz + ab * t) / s.at.w;
    let r = noise(p / s.at.w * 1.7 + vec3<f32>(0.0, 0.0, -u.a.z * 3.0) + w) * 0.6 + noise(p / s.at.w * 4.1 + vec3<f32>(u.a.z * 5.0, 0.0, 0.0) + w) * 0.4;
    return smoothstep(1.0, 0.5, d + s.more.w * (r - 0.5) * 2.0);
}
@compute @workgroup_size(8, 8, 4) fn feed(@builtin(global_invocation_id) g: vec3<u32>) {          // smoke, heat, dust
    if (any(g >= u.n.xyz)) { return; }
    let p = (vec3<f32>(g) + 0.5) * u.a.x;
    var v = textureLoad(phi, g, 0);
    for (var i = 0u; i < u.n.w; i += 1u) {
        let k = given(p, src[i]) * u.a.y;
        v += vec4<f32>(src[i].gives.xyz, 0.0) * k;
    }
    v.y = max(v.y - u.b.z * u.a.y * (0.15 * v.y + v.y * v.y * v.y), 0.0);                    // glowing gas radiates its heat away far faster than warm gas
    v.x *= exp(-u.c.x * u.a.y);
    v.z *= exp(-u.c.y * u.a.y);
    textureStore(out_, g, v);
}
fn spin(i: vec3<i32>) -> vec3<f32> {
    let x = mid(i + vec3<i32>(1, 0, 0)) - mid(i - vec3<i32>(1, 0, 0));
    let y = mid(i + vec3<i32>(0, 1, 0)) - mid(i - vec3<i32>(0, 1, 0));
    let z = mid(i + vec3<i32>(0, 0, 1)) - mid(i - vec3<i32>(0, 0, 1));
    return 0.5 / u.a.x * vec3<f32>(y.z - z.y, z.x - x.z, x.y - y.x);
}
@compute @workgroup_size(8, 8, 4) fn push(@builtin(global_invocation_id) g: vec3<u32>) {          // what moves the gas; phi: smoke, heat, dust
    if (any(g >= u.n.xyz)) { return; }
    let i = vec3<i32>(g);
    let p = (vec3<f32>(g) + 0.5) * u.a.x;
    var v = vat(i);
    let s = textureLoad(phi, g, 0);
    let f = 0.5 * (s + textureLoad(phi, max(i - vec3<i32>(0, 0, 1), vec3<i32>(0)), 0));
    v.z += u.a.y * (u.b.x * f.y - u.b.y * (f.x * 0.3 + f.z));
    let w = spin(i);
    let e = vec3<f32>(length(spin(i + vec3<i32>(1, 0, 0))) - length(spin(i - vec3<i32>(1, 0, 0))), length(spin(i + vec3<i32>(0, 1, 0))) - length(spin(i - vec3<i32>(0, 1, 0))), length(spin(i + vec3<i32>(0, 0, 1))) - length(spin(i - vec3<i32>(0, 0, 1))));
    v += u.a.y * u.b.w * u.a.x * cross(e / (length(e) + 1e-4), w) * clamp(4.0 * (s.x + s.y + s.z), 0.0, 1.0);                          // keeps small whirls alive, which the grid would swallow
    v += (u.wind.xyz - v) * min(1.0, u.wind.w * u.a.y * (1.0 - clamp(s.y, 0.0, 1.0)));
    for (var k = 0u; k < u.n.w; k += 1u) { v = mix(v, src[k].go.xyz, given(p, src[k]) * (1.0 - exp(-src[k].go.w * u.a.y))); }
    if (u.a.w > 0.5 && g.z == 0u) { v = vec3<f32>(v.xy * 0.9, 0.0); }
    let most = 0.9 * 6.0 * u.a.x / u.a.y;
    v *= min(1.0, most / max(length(v), 1e-6));
    textureStore(out_, g, vec4<f32>(v, 0.0));
}
@compute @workgroup_size(8, 8, 4) fn diverge(@builtin(global_invocation_id) g: vec3<u32>) {
    if (any(g >= u.n.xyz)) { return; }
    let i = vec3<i32>(g);
    let p = (vec3<f32>(g) + 0.5) * u.a.x;
    let v = vat(i);
    var d = (vat(i + vec3<i32>(1, 0, 0)).x - v.x + vat(i + vec3<i32>(0, 1, 0)).y - v.y + vat(i + vec3<i32>(0, 0, 1)).z - v.z) / u.a.x;
    for (var k = 0u; k < u.n.w; k += 1u) { d -= given(p, src[k]) * src[k].gives.w; }
    div[idx(i)] = d;
}
fn pr(i: vec3<i32>, here: f32) -> f32 {
    if (i.z < 0 && u.a.w > 0.5) { return here; }
    if (any(i < vec3<i32>(0)) || any(i >= vec3<i32>(u.n.xyz))) { return 0.0; }
    return prs[idx(i)];
}
@compute @workgroup_size(8, 8, 4) fn relax(@builtin(global_invocation_id) g: vec3<u32>) {
    if (any(g >= u.n.xyz) || ((g.x + g.y + g.z) & 1u) != colour.x) { return; }
    let i = vec3<i32>(g);
    let h = prs[idx(i)];
    let s = pr(i + vec3<i32>(1, 0, 0), h) + pr(i - vec3<i32>(1, 0, 0), h) + pr(i + vec3<i32>(0, 1, 0), h) + pr(i - vec3<i32>(0, 1, 0), h) + pr(i + vec3<i32>(0, 0, 1), h) + pr(i - vec3<i32>(0, 0, 1), h);
    prs[idx(i)] = mix(h, (s - u.a.x * u.a.x * div[idx(i)]) / 6.0, 1.72);
}
@compute @workgroup_size(8, 8, 4) fn free(@builtin(global_invocation_id) g: vec3<u32>) {
    if (any(g >= u.n.xyz)) { return; }
    let i = vec3<i32>(g);
    let h = prs[idx(i)];
    let e = vec3<f32>(h - pr(i - vec3<i32>(1, 0, 0), h), h - pr(i - vec3<i32>(0, 1, 0), h), h - pr(i - vec3<i32>(0, 0, 1), h));
    var v = vat(i) - e / u.a.x;
    if (u.a.w > 0.5 && g.z == 0u) { v.z = 0.0; }
    textureStore(out_, g, vec4<f32>(v, 0.0));
}
