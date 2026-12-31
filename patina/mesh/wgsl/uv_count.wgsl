// Pass 1 of the UV-space raster (uv_common.wgsl is prepended).

@group(0) @binding(3) var<storage, read_write> counts: array<atomic<u32>>;
@group(0) @binding(4) var<storage, read_write> owner: array<atomic<u32>>;

// ceil(n / 256) and floor(n / 256) for n >= -256; below that some number under 0, which the borders of the picture make 0 or empty
fn ceil_div_frac(n: i32) -> i32 {
    return (n + 2 * FRAC - 1) / FRAC - 1;
}

fn floor_div_frac(n: i32) -> i32 {
    return (n + FRAC) / FRAC - 1;
}

@compute @workgroup_size(64)
fn count_main(@builtin(workgroup_id) wg: vec3<u32>, @builtin(local_invocation_index) li: u32) {
    let t = wg.x + wg.y * P.groups_x;
    if (t >= P.n_tris) {
        return;
    }
    let tri = tris[2u * t];
    let a = uvs[tri.x];
    let b = uvs[tri.y];
    let c = uvs[tri.z];
    let lo = min(min(a, b), c);
    let hi = max(max(a, b), c);
    // texel centres 256 x + 128 inside [lo, hi]
    let x0 = max(ceil_div_frac(lo.x - HALF), 0);
    let x1 = min(floor_div_frac(hi.x - HALF), i32(P.size.x) - 1);
    let y0 = max(ceil_div_frac(lo.y - HALF), 0);
    let y1 = min(floor_div_frac(hi.y - HALF), i32(P.size.y) - 1);
    if (x1 < x0 || y1 < y0) {
        return;
    }
    let bw = u32(x1 - x0 + 1);
    let n = bw * u32(y1 - y0 + 1);
    for (var i = li; i < n; i = i + 64u) {
        let x = x0 + i32(i % bw);
        let y = y0 + i32(i / bw);
        if (covers(a, b, c, centre_fixed(x, y))) {
            let idx = u32(y) * P.size.x + u32(x);
            atomicAdd(&counts[idx], 1u);
            atomicMax(&owner[idx], t + 1u);
        }
    }
}
