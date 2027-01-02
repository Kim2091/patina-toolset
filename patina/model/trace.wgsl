// The light of a picture, followed by rays from every place that it shows (trace.py): the sun and its shadow, what bounces off the things round about (twice), what metal and lacquer
// mirror. Behind openpbr.wgsl and patina/mesh/bvh.wgsl; what fills the air and the sky comes from the shader that stands behind this one, which has
//     behind(id, d): what one sees where nothing stands      sky(d): what metal and lacquer mirror from the direction d      calm(d): the same for dull things, without what is small and bright      sunlit(p) -> f32: the share of the sun that the air lets through to p
//     medium(id, d, far) -> vec4f: what the air adds to the light from the direction d up to far metres, and the share that comes through it
//
// Each round looks at another place of the pixel and adds to some sums. What bounces, what is mirrored and the sun are kept apart from the rest, and from the colour that they meet: they are
// noisy but change little from place to place, so denoise.wgsl may smooth them without touching an edge, a texture or smoke.

struct C { eye: vec4f, back: mat4x4f, size: vec4f, sun: vec4f, suncol: vec4f, skycol: vec4f, haze: vec4f, num: vec4u, mid: vec4f };
// size: w, h, round, steps in the air; sun: to, its radius; haze: what the air needs; num: what the air needs, number of the picture, first and last row; mid: middle of the triangles;
// suncol.w, skycol.w: height of the ground of a preview and how far from the middle it has faded, 0 = there is none
struct Full { spec: vec4f, coat: vec4f, fuzz: vec4f, a: vec4f, b: vec4f };                  // patina.model.surface.table
struct Look { through: vec4f, more: vec4f };
struct Sum { rest: vec4f, soft: vec4f, soft_by: vec4f, sharp: vec4f, sharp_by: vec4f, sun: vec4f, sun_by: vec4f, guide: vec4f };
// rest: light, rounds; soft: light from all sides with the colour it meets, brightness squared; soft_by: that colour alone, rounds that met a thing; sharp, sharp_by: the same for what is mirrored, roughness; sun, sun_by: for the sun, whose shadow has a soft edge; guide: normal, distance
@group(0) @binding(0) var<uniform> c: C;
@group(0) @binding(1) var<storage, read> bvh_nodes: array<vec4u>;
@group(0) @binding(2) var<storage, read> bvh_triangles: array<vec4f>;
@group(0) @binding(3) var<storage, read> tint: array<u32>;
@group(0) @binding(4) var<storage, read> fulls: array<Full>;
@group(0) @binding(5) var<storage, read> films: array<vec4f>;
@group(0) @binding(6) var<storage, read> looks: array<Look>;
@group(0) @binding(7) var<storage, read_write> sums: array<Sum>;
@group(0) @binding(8) var g_place: texture_2d<f32>;
@group(0) @binding(9) var g_normal: texture_2d<f32>;
@group(0) @binding(10) var g_colour: texture_2d<f32>;
@group(0) @binding(11) var g_along: texture_2d<f32>;
@group(0) @binding(12) var g_share: texture_2d<f32>;
@group(0) @binding(13) var op_table: texture_2d<f32>;

const REACH = 400.0;
const GROUND = vec3f(0.21, 0.20, 0.185);                   // as in view.wgsl

// ------------------------------------------------------------------ numbers
var<private> seed: u32;
var<private> pixel: u32;
var<private> pair: u32;
fn scrambled(x: u32) -> u32 { let w = ((x >> ((x >> 28u) + 4u)) ^ x) * 277803737u; return (w >> 22u) ^ w; }          // PCG (O'Neill 2014)
fn dice() -> f32 { seed = seed * 747796405u + 2891336453u; return f32(scrambled(seed) >> 8u) / 16777216.0; }
fn owen(x0: u32, s: u32) -> u32 {                          // the same order of all numbers, but turned over at random in each half, quarter ... (Laine and Karras 2011, Burley 2020)
    var x = reverseBits(x0) + s;
    x ^= x * 0x6c50b47cu; x ^= x * 0xb82f1e52u; x ^= x * 0xc7afe638u; x ^= x * 0x8d22f6e6u;
    return reverseBits(x);
}
fn two() -> vec2f {                                        // two numbers that the rounds of a pixel spread evenly over the square: a square of its own for each `pair`, so what is asked for what must be the same in every round
    pair += 1u;
    let s = scrambled((pixel ^ pair * 0x9e3779b9u) * 747796405u + 2891336453u);
    var i = owen(u32(c.size.z), s);
    let x = reverseBits(i);
    var y = 0u;
    for (var v = 0x80000000u; i != 0u; i >>= 1u) { if (i & 1u) == 1u { y ^= v; } v ^= v >> 1u; }                     // Sobol's second row
    return vec2f(vec2u(owen(x, s * 0x6c8e9cf5u + 1u), owen(y, s * 0xa511e9b3u + 2u)) >> vec2u(8u)) / 16777216.0;
}
fn begin(at: u32) { pixel = scrambled(at * 747796405u + c.num.y * 2654435769u); seed = pixel ^ (u32(c.size.z) * 0x9e3779b9u); _ = dice(); pair = 0u; }

// ------------------------------------------------------------------ rays
fn across(n: vec3f) -> mat2x3f {                           // Duff et al. 2017, "Building an Orthonormal Basis, Revisited"
    let s = select(-1.0, 1.0, n.z >= 0.0);
    let a = -1.0 / (s + n.z);
    let b = n.x * n.y * a;
    return mat2x3f(vec3f(1.0 + s * n.x * n.x * a, s * b, -s * n.x), vec3f(b, s + n.y * n.y * a, -n.y));
}
fn above(n: vec3f) -> vec3f {                              // a direction above n, as often as light counts it
    let u = two(); let a = 6.2831853 * u.y; let t = across(n);
    return normalize(sqrt(u.x) * (t[0] * cos(a) + t[1] * sin(a)) + sqrt(max(1.0 - u.x, 0.0)) * n);
}
fn sunray() -> vec3f {                                     // a place on the sun
    let u = two(); let t = across(c.sun.xyz); let a = 6.2831853 * u.y; let r = c.sun.w * sqrt(u.x);
    return normalize(c.sun.xyz + r * (t[0] * cos(a) + t[1] * sin(a)));
}
fn free_to(p: vec3f, d: vec3f) -> f32 { return select(1.0, 0.0, blocked(p - c.mid.xyz, d, REACH)); }

struct Spot { p: vec3f, n: vec3f, col: vec3f, hit: bool };
fn land(p: vec3f, d: vec3f) -> Spot {
    let h = meet(p - c.mid.xyz, d, REACH);
    if h.tri == NONE { return Spot(p, d, vec3f(0.0), false); }
    let n = facing(h.tri) * select(-1.0, 1.0, h.front);
    return Spot(p + d * h.t + n * 0.004, n, pow(unpack4x8unorm(tint[h.tri]).rgb, vec3f(2.2)), true);
}
fn comes(p: vec3f, d: vec3f, clear: bool, which: u32) -> vec3f {       // light that arrives at p from the direction d; which: 1, 2 ... of the ways that a round follows
    pair = 8u * which;
    let a = land(p, d);
    if !a.hit { if clear { return min(sky(normalize(vec3f(d.xy, max(d.z, 0.0)))), vec3f(3.0)); } return calm(d); }
    let s = sunray(); let nl = dot(a.n, s);
    var light = vec3f(0.0);
    if nl > 0.0 { light = c.suncol.rgb * nl / 3.14159 * free_to(a.p, s); }
    let d2 = above(a.n); let b = land(a.p, d2);
    if b.hit { let n2 = max(dot(b.n, c.sun.xyz), 0.0); light += b.col * (select(0.0, n2 / 3.14159 * free_to(b.p, c.sun.xyz), n2 > 0.0) * c.suncol.rgb + 0.35 * c.skycol.rgb); } else { light += calm(d2); }
    return a.col * light;
}
fn film_at(look: u32, x0: f32) -> vec3f { let x = clamp(x0, 0.0, 1.0) * 31.0; let i = min(u32(x), 30u); return mix(films[look * 32u + i].rgb, films[look * 32u + i + 1u].rgb, x - f32(i)); }
fn bright(x: vec3f) -> f32 { return dot(x, vec3f(0.2126, 0.7152, 0.0722)); }

@compute @workgroup_size(8, 8) fn follow(@builtin(global_invocation_id) id0: vec3u) {
    let id = vec2u(id0.x, id0.y + c.num.z);
    let size = vec2u(c.size.xy);
    if any(id >= size) || id.y >= c.num.w { return; }
    let at = id.y * size.x + id.x;
    begin(at);
    let xy = (vec2f(id) + 0.5) / c.size.xy;
    let f = c.back * vec4f(xy.x * 2.0 - 1.0, 1.0 - xy.y * 2.0, 1.0, 1.0);
    let d = normalize(f.xyz / f.w - c.eye.xyz);
    let g = textureLoad(g_place, id, 0);
    var got: Sum;
    var far = 2500.0;
    if g.w > 0.0 { far = distance(g.xyz, c.eye.xyz); }
    let down = (c.suncol.w - c.eye.z) / d.z;
    let ground = c.skycol.w > 0.0 && abs(d.z) > 1e-5 && down > 0.0 && (g.w <= 0.0 || down < far);
    if ground { far = down; }
    let air = medium(id, d, far);
    if ground {
        let p = c.eye.xyz + d * down; let n = vec3f(0.0, 0.0, sign(-d.z)); let q = p + n * (0.003 + far * 0.00006);
        let there = 1.0 - smoothstep(0.35, 1.0, distance(p.xy, c.mid.xy) / c.skycol.w);
        got.rest = vec4f(behind(id, d) * (1.0 - there), 1.0);
        if there > 0.0 {
            pair = 0u; let l = sunray(); let by = GROUND * there * air.w;
            got.sun_by = vec4f(c.suncol.rgb * by * max(dot(n, l), 0.0) / 3.14159, 0.0);
            if free_to(q, l) > 0.0 { got.sun = got.sun_by * sunlit(q); }
            pair = 1u; got.soft_by = vec4f(by, 1.0); got.soft = vec4f(by * min(comes(q, above(n), false, 1u), vec3f(12.0)), 0.0);
            got.soft.w = pow(bright(got.soft.rgb), 2.0); got.sun.w = pow(bright(got.sun.rgb), 2.0);
        }
        got.guide = vec4f(n, far); got.sharp_by.w = 1.0;
    }
    else if g.w <= 0.0 { got.rest = vec4f(behind(id, d), 1.0); }
    else {
        let nr = textureLoad(g_normal, id, 0); let cm = textureLoad(g_colour, id, 0); let v = -d;
        var n = v; if dot(nr.xyz, nr.xyz) > 1e-6 { n = normalize(nr.xyz); }
        let look = u32(g.w) - 1u; let F = fulls[look]; let along = textureLoad(g_along, id, 0); let share = textureLoad(g_share, id, 0); let more = looks[look].more;
        let x = normalize(along.xyz - n * dot(n, along.xyz) + vec3f(1e-6, 2e-6, 0.0)); let fr = mat3x3f(x, cross(n, x), n);
        var vl = v * fr; vl.z = max(vl.z, 1e-3); vl = normalize(vl);
        let s = OpSurface(cm.rgb, clamp(fract(cm.w) / 0.9, 0.0, 1.0), F.spec.rgb, nr.w, F.coat.rgb, F.coat.w * share.x, F.fuzz.rgb, F.fuzz.w, F.a.x, F.a.y * share.y, F.a.z, F.a.w * along.w, F.b.x, F.b.y, F.b.z, F.b.w, films[look * 32u].w);
        let r = op_ready(s, vl, film_at(look, vl.z), op_table);
        let p = g.xyz + n * (0.003 + far * 0.00006) + v * 0.002;
        // the sun
        pair = 0u; let l = sunray(); let ll = l * fr;
        if ll.z > 0.0 {
            let h = normalize(vl + ll);
            let soft = op_body(r, vl, ll) * r.below * op_through_coat(r, ll.z, vl.z) * ll.z;
            got.sun_by = vec4f(c.suncol.rgb * (soft + min(op_full(r, vl, ll, film_at(look, dot(vl, h))) - soft, vec3f(12.0)) * more.y), 0.0);
            if (u32(cm.w) & 1u) == 0u && free_to(p, l) > 0.0 { got.sun = got.sun_by * sunlit(p); }
        }
        else if dot(looks[look].through.rgb, vec3f(1.0)) > 0.0 {     // a leaf with the sun behind it
            got.sun_by = vec4f(c.suncol.rgb * looks[look].through.rgb * -ll.z / 3.14159, 0.0);
            if free_to(g.xyz - n * (0.003 + far * 0.00006), l) > 0.0 { got.sun = got.sun_by * sunlit(p); }
        }
        var glow = cm.rgb;
        if more.w > 0.5 { let q = u32(fract(g.w) / 0.9 * 4096.0); glow = pow(vec3f(vec3u(q >> 8u, (q >> 4u) & 15u, q & 15u)) / 15.0, vec3f(2.0)); }
        got.rest = vec4f(glow * more.z, 1.0);
        // what comes from all sides, and bounces
        pair = 1u; let o = above(n); let ol = o * fr;
        if ol.z > 0.0 {
            got.soft_by = vec4f(op_body(r, vl, ol) * r.below * op_through_coat(r, ol.z, vl.z) * 3.14159 + s.fuzz_color * r.fuzz_e * op_fuzz_lobe(vl, ol, clamp(s.fuzz_rough, 0.01, 1.0)), 0.0);
            got.soft = got.soft_by * vec4f(min(comes(p, o, false, 1u), vec3f(12.0)), 0.0);
        }
        // what it mirrors: the metal or the body, and the coat over it
        pair = 2u; let q = op_reflected(vl, r.alpha, two());
        if q.w > 0.0 {
            let vh = dot(vl, normalize(vl + q.xyz)); let by = more.y * op_base_mirror(r, vh, film_at(look, vh)) * r.below * op_through_coat(r, q.z, vl.z) * q.w;
            got.sharp_by = vec4f(by, 0.0); got.sharp = vec4f(by * min(comes(p, fr * q.xyz, true, 2u), vec3f(12.0)), 0.0);
        }
        if s.coat > 0.0 {
            pair = 3u; let k = op_reflected(vl, vec2f(r.coat_alpha), two());
            if k.w > 0.0 {
                let by = vec3f(more.y * s.coat * op_fresnel_eta(dot(vl, normalize(vl + k.xyz)), s.coat_ior) * r.coat_more * (1.0 - r.fuzz_e) * k.w);
                got.sharp_by += vec4f(by, 0.0); got.sharp += vec4f(by * min(comes(p, fr * k.xyz, true, 3u), vec3f(12.0)), 0.0);
            }
        }
        got.soft *= air.w; got.soft_by *= air.w; got.sharp *= air.w; got.sharp_by *= air.w; got.sun *= air.w; got.sun_by *= air.w;
        got.soft.w = pow(bright(got.soft.rgb), 2.0); got.sharp.w = pow(bright(got.sharp.rgb), 2.0); got.sun.w = pow(bright(got.sun.rgb), 2.0);
        got.soft_by.w = 1.0; got.sharp_by.w = select(nr.w, min(nr.w, 0.15), s.coat > 0.1);
        got.guide = vec4f(n, far);
    }
    got.rest = vec4f(got.rest.rgb * air.w + air.rgb, 1.0);
    let sure = dot(got.rest, vec4f(1.0)) + dot(got.soft, vec4f(1.0)) + dot(got.sharp + got.sun + got.sun_by, vec4f(1.0)) + dot(got.soft_by + got.sharp_by, vec4f(1.0));
    if !(abs(sure) < 1e9) { return; }                      // no number: this round says nothing
    sums[at].rest += got.rest; sums[at].soft += got.soft; sums[at].soft_by += got.soft_by; sums[at].sharp += got.sharp; sums[at].sharp_by += got.sharp_by; sums[at].sun += got.sun; sums[at].sun_by += got.sun_by; sums[at].guide += got.guide;
}
