// Smooths what trace.wgsl kept apart: the light from all sides, what is mirrored and the edges of the shadows, each without the colour it meets. Wavelets with holes (Dammertz et al. 2010), led by normal and place, and by
// how sure each place is of its own light (Schied et al. 2017, "Spatiotemporal Variance-Guided Filtering"; here without the past: nothing of an earlier picture is used, so nothing smears).
struct Sum { rest: vec4f, soft: vec4f, soft_by: vec4f, sharp: vec4f, sharp_by: vec4f, sun: vec4f, sun_by: vec4f, guide: vec4f };
struct How { back: mat4x4f, eye: vec4f, size: vec4u, more: vec4f };          // size: w, h, step; more: a pixel in metres at 1 m, 0 = leave all as it is
@group(0) @binding(0) var<uniform> how: How;
@group(0) @binding(1) var<storage, read> sums: array<Sum>;
@group(0) @binding(2) var<storage, read_write> guide: array<vec4f>;          // normal, distance (0: nothing there)
@group(0) @binding(3) var<storage, read> from_: array<vec4f>;                // three for each place, soft, sharp and sun: light, its variance
@group(0) @binding(4) var<storage, read_write> to: array<vec4f>;
@group(0) @binding(5) var<storage, read_write> picture: array<vec4f>;

fn bright(x: vec3f) -> f32 { return dot(x, vec3f(0.2126, 0.7152, 0.0722)); }
fn place(id: vec2u, far: f32) -> vec3f {
    let xy = (vec2f(id) + 0.5) / vec2f(how.size.xy); let f = how.back * vec4f(xy.x * 2.0 - 1.0, 1.0 - xy.y * 2.0, 1.0, 1.0);
    return how.eye.xyz + normalize(f.xyz / f.w - how.eye.xyz) * far;
}
fn alone(light: vec4f, by: vec3f, n: f32) -> vec4f {
    let m = bright(light.rgb) / n; let b = max(bright(by) / n, 1e-4);
    return vec4f(light.rgb / max(by, vec3f(1e-4 * n)), max(light.w / n - m * m, 0.0) / n / (b * b));
}
@compute @workgroup_size(8, 8) fn part(@builtin(global_invocation_id) id: vec3u) {
    if any(id.xy >= how.size.xy) { return; }
    let at = id.y * how.size.x + id.x; let s = sums[at]; let n = max(s.rest.w, 1.0); let met = s.soft_by.w;
    guide[at] = select(vec4f(0.0), vec4f(normalize(s.guide.xyz + vec3f(0.0, 0.0, 1e-9)), s.guide.w / max(met, 1.0)), met > 0.0);
    to[3u * at] = alone(s.soft, s.soft_by.rgb, n); to[3u * at + 1u] = alone(s.sharp, s.sharp_by.rgb, n); to[3u * at + 2u] = alone(s.sun, s.sun_by.rgb, n);
}
@compute @workgroup_size(8, 8) fn smooth_(@builtin(global_invocation_id) id: vec3u) {
    if any(id.xy >= how.size.xy) { return; }
    let w = how.size.x; let at = id.y * w + id.x; let g = guide[at]; let step = i32(how.size.z);
    let mine = array<vec4f, 3>(from_[3u * at], from_[3u * at + 1u], from_[3u * at + 2u]);
    if g.w <= 0.0 { to[3u * at] = mine[0]; to[3u * at + 1u] = mine[1]; to[3u * at + 2u] = mine[2]; return; }
    let p = place(id.xy, g.w); let size = vec2i(how.size.xy); let here = vec2i(id.xy); let n_ = sums[at].soft_by.w; let rough = sums[at].sharp_by.w / max(n_, 1.0);
    var v = vec3f(0.0); var vw = 0.0;                       // how unsure: of the 3 x 3 places round it, one alone does not know it well
    for (var y = -1; y <= 1; y++) { for (var x = -1; x <= 1; x++) {
        let q = clamp(here + vec2i(x, y), vec2i(0), size - 1); let j = u32(q.y) * w + u32(q.x); let k = f32((2 - abs(x)) * (2 - abs(y))); v += k * vec3f(from_[3u * j].w, from_[3u * j + 1u].w, from_[3u * j + 2u].w); vw += k; } }
    let tell = 1.0 / (2.5 * sqrt(v / vw) + vec3f(1e-3) + 0.02 * vec3f(bright(mine[0].rgb), bright(mine[1].rgb), 0.0));
    let thin = 1.0 / (how.more.x * g.w * (0.35 + 0.35 * f32(step)));
    let narrow = f32(step * step) * how.more.x * how.more.x / max(pow(rough, 4.0) * 0.05, 1e-7);         // a smooth thing mirrors a picture: only neighbours may speak for it
    var sum = array<vec4f, 3>(); var all = vec3f(0.0);
    var kernel = array<f32, 3>(0.375, 0.25, 0.0625);
    for (var y = -2; y <= 2; y++) { for (var x = -2; x <= 2; x++) {
        let q = here + vec2i(x, y) * step;
        if any(q < vec2i(0)) || any(q >= size) { continue; }
        let j = u32(q.y) * w + u32(q.x); let h = guide[j];
        if h.w <= 0.0 { continue; }
        let even = max(dot(g.xyz, h.xyz), 0.0); let off = abs(dot(g.xyz, place(vec2u(q), h.w) - p));
        let k = kernel[abs(x)] * kernel[abs(y)] * exp(-off * thin);
        if k < 1e-5 { continue; }
        for (var i = 0u; i < 3u; i++) {
            let a = from_[3u * j + i]; let b = bright(select(select(sums[j].soft_by.rgb, sums[j].sharp_by.rgb, i == 1u), sums[j].sun_by.rgb, i == 2u)) / max(sums[j].rest.w, 1.0);
            let m = k * pow(even, select(32.0, 96.0, i == 1u)) * exp(-abs(bright(a.rgb) - bright(mine[i].rgb)) * tell[i] - select(0.0, narrow * f32(x * x + y * y), i == 1u)) * (b / (b + 0.01) + 1e-3);
            sum[i] += vec4f(m * a.rgb, m * m * a.w); all[i] += m;
        }
    } }
    for (var i = 0u; i < 3u; i++) { to[3u * at + i] = select(mine[i], vec4f(sum[i].rgb / max(all[i], 1e-20), sum[i].w / max(all[i] * all[i], 1e-20)), all[i] > 1e-12); }
}
@compute @workgroup_size(8, 8) fn join(@builtin(global_invocation_id) id: vec3u) {
    if any(id.xy >= how.size.xy) { return; }
    let at = id.y * how.size.x + id.x; let s = sums[at]; let n = max(s.rest.w, 1e-9);
    var light = s.rest.rgb + s.soft.rgb + s.sharp.rgb + s.sun.rgb;
    if how.more.y > 0.5 { light = s.rest.rgb + from_[3u * at].rgb * s.soft_by.rgb + from_[3u * at + 1u].rgb * s.sharp_by.rgb + from_[3u * at + 2u].rgb * s.sun_by.rgb; }
    picture[at] = vec4f(light / n, select(0.0, s.guide.w / max(s.soft_by.w, 1.0), s.soft_by.w > 0.5 * n));           // w: metres to what stands there, 0 = the sky
}
