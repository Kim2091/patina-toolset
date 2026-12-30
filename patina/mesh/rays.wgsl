// Rays against all triangles that stand round a place (rays.py): how open it is, how thick the body behind it is, how the surface bends round it.
// The triangles lie in a full binary tree of boxes: node i has the children 2i and 2i + 1, the lowest row holds PER triangles each. No stack: the next node follows from the number.

struct Place { p: vec3f, n: u32, f: u32, k: u32, a: u32, b: u32 }
struct Job { count: u32, leaves: u32, rays: u32, turns: u32, reach: f32, lift: f32, extra: f32, pad: f32 }
struct Hit { t: f32, tri: u32, front: bool, u: f32, v: f32 }

@group(0) @binding(0) var<uniform> job: Job;
@group(0) @binding(1) var<storage, read> places: array<Place>;
@group(0) @binding(2) var<storage, read> boxes: array<vec4f>;
@group(0) @binding(3) var<storage, read> corners: array<f32>;
@group(0) @binding(4) var<storage, read_write> result: array<vec4f>;

const PER = 4u;
const PI = 3.14159265358979;
const NONE = 0xffffffffu;

fn direction(e: u32) -> vec3f {
    let q = unpack2x16snorm(e);
    var v = vec3f(q, 1.0 - abs(q.x) - abs(q.y));
    if v.z < 0.0 { v = vec3f((1.0 - abs(q.yx)) * select(vec2f(-1.0), vec2f(1.0), q >= vec2f(0.0)), v.z); }
    return normalize(v);
}

// Two directions square to n (Duff et al. 2017, "Building an Orthonormal Basis, Revisited").
fn across(n: vec3f) -> mat2x3f {
    let s = select(-1.0, 1.0, n.z >= 0.0);
    let a = -1.0 / (s + n.z);
    let b = n.x * n.y * a;
    return mat2x3f(vec3f(1.0 + s * n.x * n.x * a, s * b, -s * n.x), vec3f(b, s + n.y * n.y * a, -n.y));
}

fn corner(i: u32) -> vec3f { return vec3f(corners[i], corners[i + 1u], corners[i + 2u]); }

fn facing(tri: u32) -> vec3f { return normalize(cross(corner(9u * tri + 3u), corner(9u * tri + 6u))); }

// The nearest triangle that the ray meets before far.
fn meet(o: vec3f, d: vec3f, far: f32) -> Hit {
    var h = Hit(far, NONE, true, 0.0, 0.0);
    let one = 1.0 / select(d, vec3f(1e-20), abs(d) < vec3f(1e-20));
    var i = 1u;
    loop {
        let a = (boxes[2u * i].xyz - o) * one;
        let b = (boxes[2u * i + 1u].xyz - o) * one;
        let lo = min(a, b);
        let hi = max(a, b);
        if max(max(lo.x, lo.y), max(lo.z, 0.0)) <= min(min(hi.x, hi.y), min(hi.z, h.t)) {
            if i < job.leaves { i = 2u * i; continue; }
            let first = (i - job.leaves) * PER;
            for (var j = first; j < first + PER; j++) {
                let e1 = corner(9u * j + 3u);
                let e2 = corner(9u * j + 6u);
                let q = cross(d, e2);
                let det = dot(e1, q);
                if abs(det) < 1e-20 { continue; }
                let s = o - corner(9u * j);
                let u = dot(s, q) / det;
                let r = cross(s, e1);
                let v = dot(d, r) / det;
                let t = dot(e2, r) / det;
                if u >= -1e-6 && v >= -1e-6 && u + v <= 1.000001 && t > 0.0 && t < h.t { h = Hit(t, j, det > 0.0, u, v); }
            }
        }
        i = i >> countTrailingZeros(~i);
        if i == 0u { break; }
        i += 1u;
    }
    return h;
}

// Direction i of the job's rays, spread over the half of the world above n as light counts it; turned by a share of a step for each pattern.
fn ray(i: u32, k: u32, n: vec3f, t: mat2x3f) -> vec3f {
    let u = (f32(i) + 0.5) / f32(job.rays);
    let a = 2.0 * PI * (f32(i) * 0.61803398875 + f32(k) / f32(job.turns));
    return sqrt(u) * (t[0] * cos(a) + t[1] * sin(a)) + sqrt(1.0 - u) * n;
}

// How open it is: what hides it counts less the farther off it is, nothing beyond reach.
@compute @workgroup_size(64)
fn open(@builtin(global_invocation_id) id: vec3u, @builtin(num_workgroups) g: vec3u) {
    let i = id.x + id.y * g.x * 64u;
    if i >= job.count { return; }
    let at = places[i];
    let n = direction(at.n);
    let f = direction(at.f);
    let t = across(n);
    let o = at.p + f * job.lift;
    var hidden = 0.0;
    for (var j = 0u; j < job.rays; j++) {
        var d = ray(j, at.k, n, t);
        let below = dot(d, f);
        if below < 0.0 { d -= 2.0 * below * f; }        // a direction under the flat triangle itself, where the smooth one leans
        let h = meet(o, d, job.reach);
        if h.tri != NONE { hidden += 1.0 - h.t / job.reach; }
    }
    result[i] = vec4f(1.0 - hidden / f32(job.rays), 0.0, 0.0, 0.0);
}

// Metres of material behind the surface: how far below it rays into the body come out again, on average, at most reach.
@compute @workgroup_size(64)
fn thick(@builtin(global_invocation_id) id: vec3u, @builtin(num_workgroups) g: vec3u) {
    let i = id.x + id.y * g.x * 64u;
    if i >= job.count { return; }
    let at = places[i];
    let n = -direction(at.n);
    let f = -direction(at.f);
    let t = across(n);
    var deep = 0.0;
    for (var j = 0u; j < job.rays; j++) {
        var d = ray(j, at.k, n, t);
        let below = dot(d, f);
        if below < 0.0 { d -= 2.0 * below * f; }
        let steep = max(dot(d, n), 1e-4);                // a slanting ray goes a longer way to the same depth
        var o = at.p + f * job.lift;
        var way = 0.0;
        var within = 1;                                  // in how many bodies the ray is: parts stand in each other
        for (var step = 0u; step < 6u; step++) {
            let h = meet(o, d, 1e6);
            if h.tri == NONE { break; }                  // it never comes out: an open sheet, or a place right on an edge. Nothing is behind it
            way += h.t;
            if way * steep >= job.reach { break; }
            within += select(-1, 1, h.front);
            if within <= 0 { break; }
            o += d * (h.t + job.lift);
            way += job.lift;
        }
        deep += min(way * steep, job.reach);
    }
    result[i] = vec4f(deep / f32(job.rays), 0.0, 0.0, 0.0);
}

// Is all that lies within reach of p in the plane through p? Then nothing bends there.
fn plane(p: vec3f, f: vec3f) -> bool {
    let r = job.reach;
    var i = 1u;
    loop {
        let q = max(max(boxes[2u * i].xyz - p, p - boxes[2u * i + 1u].xyz), vec3f(0.0));
        if dot(q, q) < r * r {
            if i < job.leaves { i = 2u * i; continue; }
            let first = (i - job.leaves) * PER;
            for (var j = first; j < first + PER; j++) {
                let a = corner(9u * j);
                let b = corner(9u * j + 3u);
                let c = corner(9u * j + 6u);
                let n = cross(b, c);
                let l = length(n);
                if l < 1e-20 { continue; }
                let lo = min(min(a, a + b), a + c);
                let hi = max(max(a, a + b), a + c);
                let far = max(max(lo - p, p - hi), vec3f(0.0));
                if dot(far, far) >= r * r { continue; }
                if dot(n, f) < 0.99999 * l || abs(dot(a - p, f)) > 0.004 * r { return false; }
            }
        }
        i = i >> countTrailingZeros(~i);
        if i == 0u { break; }
        i += 1u;
    }
    return true;
}

// How the surface that one can see bends within reach: the mean height of it over the plane through the place, in shares of reach (a right-angled edge: about -1/3).
// Each sample goes out through the air to a point over the disc round the place, then down: so the far side of a sheet and what is buried in another part never count.
@compute @workgroup_size(64)
fn bend(@builtin(global_invocation_id) id: vec3u, @builtin(num_workgroups) g: vec3u) {
    let i = id.x + id.y * g.x * 64u;
    if i >= job.count { return; }
    let at = places[i];
    let n = direction(at.n);
    let f = direction(at.f);
    let r = job.reach;
    if dot(n, f) > 0.9999 && plane(at.p, f) { result[i] = vec4f(0.0); return; }
    let t = across(n);
    let o = at.p + f * job.lift;
    var sum = 0.0;
    for (var j = 0u; j < job.rays; j++) {
        let u = (f32(j) + 0.5) / f32(job.rays);
        let a = 2.0 * PI * (f32(j) * 0.61803398875 + f32(at.k) / f32(job.turns));
        let side = r * sqrt(u) * (t[0] * cos(a) + t[1] * sin(a));
        let top = r * sqrt(1.0 - u);                     // as high as the ball round the place reaches there
        let way = side + top * n;
        let w = meet(o, way / r, r);
        if w.tri != NONE {                               // something stands in the way: its plane, carried on to where the sample was going
            let m = facing(w.tri) * select(-1.0, 1.0, w.front);
            let up = dot(m, n);
            let rest = dot(m, side) * (1.0 - w.t / r);
            sum += select(clamp(w.t / r * top - rest / max(up, 1e-4), -top, top), top, up < 0.02);
            continue;
        }
        let h = meet(o + way, -n, 2.0 * top);
        sum += select(top - h.t, -top, h.tri == NONE);
    }
    result[i] = vec4f(sum / f32(job.rays) / r, 0.0, 0.0, 0.0);
}

// What runs down to here. From the place one goes up over the surface, close above it, until something juts out over the way (a ledge, a bolt, the lip of a lid), the surface
// falls away behind (a groove, a seam, the top edge of the wall), or reach is passed. Water does not run dead straight: the way sways a little, the same for all that comes by a
// place, and neighbours start a little beside each other, so that a run has no edge like a ruler. x: 1 right below such a place, fading to 0 at reach. yzw: where it is.
fn sway(p: vec3f, side: vec3f, reach: f32) -> f32 {
    let z = 6.2832 * p.z / reach;
    let x = 6.2832 * dot(p, abs(side)) / reach;
    return 0.10 * sin(5.0 * z + 2.0 * sin(3.1 * x)) + 0.10 * sin(13.0 * z + 2.0 * sin(7.3 * x) + 1.7) + 0.08 * sin(37.0 * z + 2.0 * sin(17.0 * x) + 4.1);
}

@compute @workgroup_size(64)
fn runs(@builtin(global_invocation_id) id: vec3u, @builtin(num_workgroups) g: vec3u) {
    let i = id.x + id.y * g.x * 64u;
    if i >= job.count { return; }
    let at = places[i];
    var n = direction(at.f);
    let over = job.extra;                                // metres above the surface at which one goes
    let step = job.reach / f32(job.rays);
    var p = at.p + n * over;
    let beside = cross(n, vec3f(0.0, 0.0, 1.0));
    let start = p + beside * (f32((at.k * 7u) % job.turns) / f32(job.turns) - 0.5) * 0.008 * job.reach;
    let there = meet(start, -n, 2.0 * over);
    if there.tri != NONE { p = start; }                  // not over an edge
    var way = 0.0;
    var found = 0.0;
    // the first step is shorter, by another share for each pattern, so that narrow grooves are not stepped over by all neighbours alike
    var next = step * (f32(at.k) + 0.5) / f32(job.turns);
    for (var j = 0u; j <= job.rays; j++) {
        var up = vec3f(0.0, 0.0, 1.0) - n * n.z;
        let steep = length(up);
        if steep < 0.35 || n.z < -0.5 { break; }         // no wall any more
        up /= steep;
        let side = cross(n, up);
        up = normalize(up + side * sway(p, side, job.reach));
        let h = meet(p, up, next);
        if h.tri != NONE {
            let m = facing(h.tri) * select(-1.0, 1.0, h.front);
            if dot(m, up) < -0.5 { found = 1.0; way += h.t; p += up * h.t; break; }
            p += up * max(h.t - over, 0.0) + m * over;   // it only leans out: on over it
            way += h.t;
            n = m;
        } else {
            p += up * next;
            way += next;
            let d = meet(p, -n, 4.0 * over);
            if d.tri == NONE || d.t > 1.6 * over {
                found = 0.6;                             // water stands on a top face as well, but less of it than under a ledge
                var a = 0.0;                             // exactly where: halved six times
                var b = next;
                for (var q = 0u; q < 6u; q++) {
                    let c = (a + b) / 2.0;
                    let e = meet(p - up * (next - c), -n, 4.0 * over);
                    if e.tri == NONE || e.t > 1.6 * over { b = c; } else { a = c; }
                }
                p -= up * (next - b);
                way -= next - b;
                break;
            }
            n = facing(d.tri) * select(-1.0, 1.0, d.front);
            p += n * (over - d.t);
        }
        next = step;
        if way >= job.reach { break; }
    }
    result[i] = vec4f(found * clamp(1.0 - way / job.reach, 0.0, 1.0), p);
}

// What a ray of its own meets: a place holds where it starts, and f, a, b are the three numbers of its direction (its length does not matter). x: metres, below 0 = nothing;
// y: the triangle, z and w: where on it.
@compute @workgroup_size(64)
fn hits(@builtin(global_invocation_id) id: vec3u, @builtin(num_workgroups) g: vec3u) {
    let i = id.x + id.y * g.x * 64u;
    if i >= job.count { return; }
    let at = places[i];
    let h = meet(at.p, normalize(bitcast<vec3f>(vec3u(at.f, at.a, at.b))), job.reach);
    result[i] = vec4f(select(h.t, -1.0, h.tri == NONE), bitcast<f32>(h.tri), h.u, h.v);
}
