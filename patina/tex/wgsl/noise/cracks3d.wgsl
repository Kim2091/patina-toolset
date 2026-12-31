// cracks3d: a net of cracks on a surface, from its position (metres) and normal: the borders between
// the cells of worley3d (same points, same seed). scale = cells per metre. far = distance from here to
// the nearest border ALONG the surface, in cell widths; id = a random gray per cell.
// A border is the plane half way between two cell points. Its distance in space, divided by the share
// of its direction that lies in the surface, is the distance along the surface, so a line keeps its
// width where three cells meet and where a border runs nearly flat below the surface.
// Not periodic. Mirror: patina/tex/reference/noise3d.py (cracks3d).

fn cell_hash(s: u32, c: vec3<i32>) -> u32 {
    return hash3(s, bitcast<u32>(c.x), bitcast<u32>(c.y), bitcast<u32>(c.z));
}

fn cell_point(h: u32, c: vec3<i32>) -> vec3<f32> {
    let j = vec3<f32>(u01(lowbias32(h ^ 0x68e31da4u)), u01(lowbias32(h ^ 0xb5297a4du)),
                      u01(lowbias32(h ^ 0x1b56c4e9u)));
    return vec3<f32>(c) + 0.5 + (j - 0.5) * params.jitter;
}

@compute @workgroup_size(8, 8)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (gid.x >= ctx.size.x || gid.y >= ctx.size.y) { return; }
    let p = vec2<i32>(gid.xy);
    let q = textureLoad(position, p, 0).xyz * params.scale;
    let n = textureLoad(normal, p, 0).xyz;
    let nn = max(dot(n, n), 1e-12);
    let s = hash_seed(ctx.seed, params.seed);
    let i = vec3<i32>(floor(q));
    var best = 1e9;
    var own = i;
    var e1 = vec3<f32>(0.0);
    var id = 0u;
    for (var k = 0; k < 27; k++) {
        let c = i + vec3<i32>(k % 3, (k / 3) % 3, k / 9) - 1;
        let h = cell_hash(s, c);
        let e = cell_point(h, c) - q;
        let d = dot(e, e);
        if (d < best) {
            best = d;
            own = c;
            e1 = e;
            id = h;
        }
    }
    var far = 2.0;
    for (var k = 0; k < 125; k++) {
        let c = own + vec3<i32>(k % 5, (k / 5) % 5, k / 25) - 2;
        if (all(c == own)) { continue; }
        let e = cell_point(cell_hash(s, c), c) - q;
        let w = e - e1;
        let along = dot(w, n);
        let flat_ = sqrt(max(dot(w, w) - along * along / nn, 1e-8));
        far = min(far, max(dot(e, e) - best, 0.0) * 0.5 / flat_);
    }
    textureStore(out_far, p, gray4(far));
    textureStore(out_id, p, gray4(u01(id)));
}
