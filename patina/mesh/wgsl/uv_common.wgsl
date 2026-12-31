// Shared part of the UV-space raster of a frozen mesh at texel centres (docs/mesh-uv.md).
//
// Pass `count_main` (uv_count.wgsl): one workgroup per triangle walks the texel centres in its bounding
// box and, for every centre the triangle covers, adds 1 to `counts` and keeps the largest triangle
// number + 1 in `owner` (atomicMax, so the result does not depend on scheduling).
// Pass `resolve_main` (uv_resolve.wgsl): one invocation per texel reads `owner` and writes the maps.
//
// Coverage rule, exact on every device:
//  - vertices are snapped on the host to a fixed-point grid of 1/256 texel (i32, FRAC_BITS = 8);
//    a texel centre (x + 0.5, y + 0.5) is (256 x + 128, 256 y + 128) on that grid, exactly;
//  - edge functions are evaluated in exact 64-bit integer arithmetic (built from 32-bit halves, since
//    WGSL has no i64), so two triangles sharing an edge get exactly opposite values on any driver,
//    whatever it does with floating-point contraction;
//  - a centre exactly on an edge belongs to the triangle for which that edge is a top edge
//    (horizontal, interior below it; y grows down) or a left edge (interior to its right):
//    the top-left fill rule. A shared edge is covered exactly once.
//  - zero-area triangles cover nothing.
// Bounds: coordinates are at most 2^29 steps from the corner of the picture (a cut-out has triangles that
// reach beyond it), so every difference fits in 31 bits and every product in 62 bits.

const FRAC: i32 = 256;
const HALF: i32 = 128;

struct Params {
    size: vec2<u32>,
    n_tris: u32,
    groups_x: u32,
};

@group(0) @binding(0) var<uniform> P: Params;
@group(0) @binding(1) var<storage, read> uvs: array<vec2<i32>>;     // fixed-point texel coords, y down
@group(0) @binding(2) var<storage, read> tris: array<vec4<u32>>;    // [2t] = (i0, i1, i2, 0), [2t+1] = (part+1, material+1, island, 0)

// a * b as a two's-complement 64-bit value (x = low word, y = high word); |a|, |b| < 2^31.
fn mul_wide(a: i32, b: i32) -> vec2<u32> {
    let neg = (a < 0) != (b < 0);
    let ua = u32(abs(a));
    let ub = u32(abs(b));
    let a0 = ua & 0xFFFFu;
    let a1 = ua >> 16u;
    let b0 = ub & 0xFFFFu;
    let b1 = ub >> 16u;
    let p00 = a0 * b0;
    let p01 = a0 * b1;
    let p10 = a1 * b0;
    let p11 = a1 * b1;
    let mid = (p00 >> 16u) + (p01 & 0xFFFFu) + (p10 & 0xFFFFu);
    let lo = (p00 & 0xFFFFu) | (mid << 16u);
    let hi = p11 + (p01 >> 16u) + (p10 >> 16u) + (mid >> 16u);
    if (neg) {
        let nlo = ~lo + 1u;
        let nhi = ~hi + select(0u, 1u, nlo == 0u);
        return vec2<u32>(nlo, nhi);
    }
    return vec2<u32>(lo, hi);
}

fn sub_wide(a: vec2<u32>, b: vec2<u32>) -> vec2<u32> {
    let lo = a.x - b.x;
    let hi = a.y - b.y - select(0u, 1u, a.x < b.x);
    return vec2<u32>(lo, hi);
}

// sign of a 64-bit two's-complement value: -1, 0 or 1
fn sign_wide(v: vec2<u32>) -> i32 {
    if (bitcast<i32>(v.y) < 0) {
        return -1;
    }
    if (v.x == 0u && v.y == 0u) {
        return 0;
    }
    return 1;
}

// sign of the edge function (b - a) x (p - a), exact
fn edge_sign(a: vec2<i32>, b: vec2<i32>, p: vec2<i32>) -> i32 {
    let l = mul_wide(b.x - a.x, p.y - a.y);
    let r = mul_wide(b.y - a.y, p.x - a.x);
    return sign_wide(sub_wide(l, r));
}

fn top_left(a: vec2<i32>, b: vec2<i32>) -> bool {
    let d = b - a;
    return (d.y == 0 && d.x > 0) || d.y < 0;
}

fn inside_edge(s: i32, a: vec2<i32>, b: vec2<i32>) -> bool {
    return s > 0 || (s == 0 && top_left(a, b));
}

fn covers(a: vec2<i32>, b_in: vec2<i32>, c_in: vec2<i32>, p: vec2<i32>) -> bool {
    var b = b_in;
    var c = c_in;
    let area = edge_sign(a, b, c);
    if (area == 0) {
        return false;
    }
    if (area < 0) {
        b = c_in;
        c = b_in;
    }
    return inside_edge(edge_sign(a, b, p), a, b)
        && inside_edge(edge_sign(b, c, p), b, c)
        && inside_edge(edge_sign(c, a, p), c, a);
}

// texel centre of texel (x, y) on the fixed-point grid
fn centre_fixed(x: i32, y: i32) -> vec2<i32> {
    return vec2<i32>(x * FRAC + HALF, y * FRAC + HALF);
}
