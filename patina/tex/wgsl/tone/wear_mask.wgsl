// wear_mask: where cause * 2 * noise passes a level. Nothing comes out where the cause is 0. Mirror: patina/tex/reference/wear_mask.py.
@compute @workgroup_size(8, 8)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (gid.x >= ctx.size.x || gid.y >= ctx.size.y) { return; }
    let p = vec2<i32>(gid.xy);
    var x = max(textureLoad(cause, p, 0).r, 0.0);
    if (params.has_noise == 1u) { x = x * 2.0 * max(textureLoad(noise, p, 0).r, 0.0); }
    let soft = 1.0 - params.contrast;
    let lo = params.level * (1.0 - 0.9 * soft);
    let hi = params.level * (1.0 + 0.9 * soft);
    var o = select(0.0, 1.0, x >= params.level);
    if (hi - lo > 1e-6) {
        let t = clamp((x - lo) / (hi - lo), 0.0, 1.0);
        o = t * t * (3.0 - 2.0 * t);
    }
    textureStore(out_out, p, gray4(o));
}
