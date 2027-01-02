// Rays through the tree of bvh.py. It needs two arrays from the shader it is put into: bvh_nodes: array<vec4u>, bvh_triangles: array<vec4f>.
//     meet(o, d, far) -> Hit       the nearest triangle                       blocked(o, d, far) -> bool       is there any
// The way through the children follows Ylitie, Karras and Laine 2017 (see bvh.py): a group of 32 bits holds what is still to do of a node, the nearest child on top, so a stack holds
// one entry for each level and never more. No subgroup operations: every card and the processor run the same.
struct Hit { t: f32, tri: u32, front: bool, u: f32, v: f32 }
const NONE = 0xffffffffu;
const BVH_DEEP = 32u;

struct BvhGroups { nodes: vec2u, leaves: vec2u }          // x: where the first child or triangle lies; y: the children still to visit in the top 8 bits (by nearness) and which of all are nodes in the lowest 8; or the triangles, one bit each

fn bvh_open(at: u32, o: vec3f, one: vec3f, turn: u32, far: f32) -> BvhGroups {
    let a = bvh_nodes[at * 5u]; let b = bvh_nodes[at * 5u + 1u]; let lx = bvh_nodes[at * 5u + 2u]; let l2 = bvh_nodes[at * 5u + 3u]; let l3 = bvh_nodes[at * 5u + 4u];
    let step = bitcast<vec3f>((vec3u(a.w, a.w >> 8u, a.w >> 16u) & vec3u(255u)) << vec3u(23u)) * one;
    let from_ = (bitcast<vec3f>(a.xyz) - o) * one;
    let back = one < vec3f(0.0);
    // the words of the near and the far side along each axis, children 0 to 3 and 4 to 7
    let nx = select(lx.xy, l2.zw, back.x); let fx = select(l2.zw, lx.xy, back.x);
    let ny = select(lx.zw, l3.xy, back.y); let fy = select(l3.xy, lx.zw, back.y);
    let nz = select(l2.xy, l3.zw, back.z); let fz = select(l3.zw, l2.xy, back.z);
    var hits = 0u;
    for (var k = 0u; k < 2u; k++) {
        let t0 = max(max(bvh_bytes(nx[k]) * step.x + from_.x, bvh_bytes(ny[k]) * step.y + from_.y), max(bvh_bytes(nz[k]) * step.z + from_.z, vec4f(0.0)));
        let t1 = min(min(bvh_bytes(fx[k]) * step.x + from_.x, bvh_bytes(fy[k]) * step.y + from_.y), min(bvh_bytes(fz[k]) * step.z + from_.z, vec4f(far)));
        let kind = (vec4u(b[2u + k]) >> vec4u(0u, 8u, 16u, 24u)) & vec4u(255u);
        let node = (kind & (kind << vec4u(1u)) & vec4u(16u)) != vec4u(0u) & (kind >> vec4u(5u)) == vec4u(1u);
        let place = select(kind & vec4u(31u), (kind & vec4u(31u)) ^ vec4u(turn), node);
        let bits = select(vec4u(0u), (kind >> vec4u(5u)) << place, t0 <= t1 * 1.0000004);
        hits |= bits.x | bits.y | bits.z | bits.w;
    }
    return BvhGroups(vec2u(b.x, (hits & 0xff000000u) | (a.w >> 24u)), vec2u(b.y, hits & 0x00ffffffu));
}
fn bvh_bytes(w: u32) -> vec4f { return vec4f((vec4u(w) >> vec4u(0u, 8u, 16u, 24u)) & vec4u(255u)); }

// Takes the nearest child off the group and gives its node.
fn bvh_next(g: ptr<function, vec2u>, turn: u32) -> u32 {
    let bit = firstLeadingBit((*g).y);
    (*g).y &= ~(1u << bit);
    let seat = (bit - 24u) ^ turn;
    return (*g).x + countOneBits((*g).y & 0xffu & ((1u << seat) - 1u));
}
fn bvh_one(d: vec3f) -> vec3f { return 1.0 / select(d, select(vec3f(-1e-20), vec3f(1e-20), d >= vec3f(0.0)), abs(d) < vec3f(1e-20)); }
fn bvh_turn(one: vec3f) -> u32 { return select(1u, 0u, one.x < 0.0) | select(2u, 0u, one.y < 0.0) | select(4u, 0u, one.z < 0.0); }       // seat 0 lies towards -, and the highest place is taken first

fn meet(o: vec3f, d: vec3f, far: f32) -> Hit {
    var h = Hit(far, NONE, true, 0.0, 0.0);
    let one = bvh_one(d); let turn = bvh_turn(one);
    var stack: array<vec2u, BVH_DEEP>; var high = 0u;
    var g = bvh_open(0u, o, one, turn, h.t);
    loop {
        while g.leaves.y != 0u {
            let j = g.leaves.x + firstTrailingBit(g.leaves.y); g.leaves.y &= g.leaves.y - 1u;
            let e1 = bvh_triangles[3u * j + 1u].xyz; let e2 = bvh_triangles[3u * j + 2u].xyz;
            let q = cross(d, e2); let det = dot(e1, q);
            if abs(det) < 1e-20 { continue; }
            let s = o - bvh_triangles[3u * j].xyz; let f = 1.0 / det;
            let u = dot(s, q) * f; let r = cross(s, e1); let v = dot(d, r) * f; let t = dot(e2, r) * f;
            if u >= -1e-6 && v >= -1e-6 && u + v <= 1.000001 && t > 0.0 && t < h.t { h = Hit(t, j, det > 0.0, u, v); }
        }
        var group = g.nodes;
        if group.y <= 0x00ffffffu {
            if high == 0u { break; }
            high--; group = stack[high];
        }
        let at = bvh_next(&group, turn);
        if group.y > 0x00ffffffu { stack[high] = group; high++; }
        g = bvh_open(at, o, one, turn, h.t);
    }
    return h;
}

fn blocked(o: vec3f, d: vec3f, far: f32) -> bool {
    let one = bvh_one(d); let turn = bvh_turn(one);
    var stack: array<vec2u, BVH_DEEP>; var high = 0u;
    var g = bvh_open(0u, o, one, turn, far);
    loop {
        while g.leaves.y != 0u {
            let j = g.leaves.x + firstTrailingBit(g.leaves.y); g.leaves.y &= g.leaves.y - 1u;
            let e1 = bvh_triangles[3u * j + 1u].xyz; let e2 = bvh_triangles[3u * j + 2u].xyz;
            let q = cross(d, e2); let det = dot(e1, q);
            if abs(det) < 1e-20 { continue; }
            let s = o - bvh_triangles[3u * j].xyz; let f = 1.0 / det;
            let u = dot(s, q) * f; let r = cross(s, e1); let v = dot(d, r) * f; let t = dot(e2, r) * f;
            if u >= -1e-6 && v >= -1e-6 && u + v <= 1.000001 && t > 0.0 && t < far { return true; }
        }
        var group = g.nodes;
        if group.y <= 0x00ffffffu {
            if high == 0u { break; }
            high--; group = stack[high];
        }
        let at = bvh_next(&group, turn);
        if group.y > 0x00ffffffu { stack[high] = group; high++; }
        g = bvh_open(at, o, one, turn, far);
    }
    return false;
}

fn facing(tri: u32) -> vec3f { return normalize(cross(bvh_triangles[3u * tri + 1u].xyz, bvh_triangles[3u * tri + 2u].xyz)); }
