// Draws a model (patina/model/view.py). Every frame looks from a slightly different place inside the pixel, with other points on the sun and in
// the sky, each with a shadow map of its own; the frames are added up. So shadows, edges and thin wires are smooth without a ray tracer.
// World: metres, +Z up. Texture v runs down.

struct U {
    view: mat4x4<f32>,
    back: mat4x4<f32>,           // the inverse
    eye: vec4<f32>,
    size: vec4<f32>,             // width, height, height of the ground, 1 = there is a ground
    middle: vec4<f32>,           // middle of the model, distance where the ground has faded
    num: vec4<u32>,              // lights in this frame, frames so far, 1 = grey clay 2 = mirror stripes, 1 = the shadow maps show only what is close
    tone: vec4<f32>,             // exposure, weight of this frame
};
struct Light { m: mat4x4<f32>, to: vec4<f32>, colour: vec4<f32> };                      // to.w: size of a texel in metres; colour.w: 1 = the sun
struct Look { through: vec4<f32>, more: vec4<f32> };                                    // more: clear coat, how much brighter glass mirrors (it is drawn in some frames only), glow, 1 = its light is a picture of its own

const PI: f32 = 3.14159265;

@group(0) @binding(0) var<uniform> u: U;

// ------------------------------------------------------------------ shadow maps
@group(0) @binding(1) var<uniform> light: Light;
@vertex fn vs_shadow(@location(0) p: vec3<f32>) -> @builtin(position) vec4<f32> { return light.m * vec4<f32>(p, 1.0); }

// ------------------------------------------------------------------ what each pixel shows
struct Mine { num: vec4<u32>, solid: vec4<f32> };                                       // num: which look, 1 = seen from both sides, 1 = the coat's picture shows its light; solid.x: share of the frames in which it is there (glass); solid.y: the highest place of its relief, millimetres, 0 = it has none
@group(1) @binding(0) var<uniform> mine: Mine;
@group(1) @binding(1) var colour_metal: texture_2d<f32>;
@group(1) @binding(2) var normal_rough: texture_2d<f32>;
@group(1) @binding(3) var smp: sampler;
@group(1) @binding(4) var coated: texture_2d<f32>;                                      // where the clear coat still is, or the light of a look that has a picture of it
@group(1) @binding(5) var relief: texture_2d<f32>;                                      // millimetres above its lowest place, far below 0 where there is no surface

struct V { @builtin(position) clip: vec4<f32>, @location(0) p: vec3<f32>, @location(1) n: vec3<f32>, @location(2) uv: vec2<f32>, @location(3) c: vec4<f32> };
@vertex fn vs_main(@location(0) p: vec3<f32>, @location(1) n: vec3<f32>, @location(2) uv: vec2<f32>, @location(3) c: vec4<f32>) -> V {
    return V(u.view * vec4<f32>(p, 1.0), p, n, uv, c);
}
// Which lights (one bit each) do not reach this place because the texture's own relief stands in the way: the lip of a chip, a lifted flake, a pit. A ray goes from here
// towards the light over the height picture until it is above everything. Where such shadows are finer than half a pixel nothing is done. Every frame starts its steps
// at another place, so a few are enough: 12 for the sun, 5 for the sky, whose lights stand elsewhere in every frame.
fn hidden(i: V, n: vec3<f32>, dx: vec3<f32>, dy: vec3<f32>, ux: vec2<f32>, uy: vec2<f32>) -> u32 {
    let g = vec3<f32>(dot(dx, dx), dot(dx, dy), dot(dy, dy));
    let det = g.x * g.z - g.y * g.y;
    if (mine.solid.y <= 0.0 || det <= 1e-24) { return 0u; }
    let dim = vec2<f32>(textureDimensions(relief));
    let lod = max(0.0, log2(max(max(length(ux * dim), length(uy * dim)), 1e-6)));
    let here = textureSampleLevel(relief, smp, i.uv, lod).r;
    if (here < -0.001) { return 0u; }
    let pixel = sqrt(min(g.x, g.z));                                  // metres
    let start = fract(dot(floor(i.clip.xy), vec2<f32>(0.754877, 0.569840)) + f32(u.num.y) * 0.618034);
    var bits = 0u;
    for (var k = 0u; k < min(u.num.x, 4u); k += 1u) {
        let to = lights[k].to.xyz;
        let e = dot(n, to);
        if (e < 0.02) { continue; }
        let w = to - n * e;                                           // along the surface
        let long = min((mine.solid.y - here) * 0.001 / e, 0.008 / max(length(w), 1e-6));      // metres on the way to the light, at most 8 mm along the surface
        if (long * length(w) < 0.5 * pixel) { continue; }
        let r = vec2<f32>(dot(w, dx), dot(w, dy));
        let along = ((r.x * g.z - r.y * g.y) * ux + (r.y * g.x - r.x * g.y) * uy) / det;
        let steps = select(5u, 12u, lights[k].colour.w > 0.5);
        for (var j = 0u; j < steps; j += 1u) {
            let t = (f32(j) + start) / f32(steps);
            let s = long * t * (0.35 + 0.65 * t);                     // closer together near by
            let h = textureSampleLevel(relief, smp, i.uv + along * s, lod).r;
            if (h < -0.001) { break; }                                // the piece of the picture ends here
            if (h > here + s * e * 1000.0 + 0.012) { bits |= 1u << k; break; }
        }
    }
    return bits;
}

struct G { @location(0) place: vec4<f32>, @location(1) normal: vec4<f32>, @location(2) colour: vec4<f32> };
@fragment fn fs_main(i: V, @builtin(front_facing) front: bool) -> G {
    let dx = dpdx(i.p);
    let dy = dpdy(i.p);
    let ux = dpdx(i.uv);
    let uy = dpdy(i.uv);
    let a = textureSample(colour_metal, smp, i.uv);
    let b = textureSample(normal_rough, smp, i.uv);
    var face = normalize(cross(dy, dx));                              // the triangle's own side, turned to the viewer
    if (dot(face, u.eye.xyz - i.p) < 0.0) { face = -face; }
    var n = normalize(i.n);
    if (dot(n, face) < 0.0) { n = -n; }
    var rough = clamp(b.w, 0.03, 1.0);
    var nt = b.xyz;
    let l = clamp(length(nt), 0.05, 1.0);                             // far away the bumps of many texels are in one pixel: they become roughness
    rough = pow(clamp(pow(rough, 4.0) + (1.0 - l * l) / (3.0 * l - l * l * l), 0.0, 1.0), 0.25);
    let det = ux.x * uy.y - uy.x * ux.y;
    if (abs(det) > 1e-20) {
        var t = (dx * uy.y - dy * ux.y) * sign(det);
        var s = (dy * ux.x - dx * uy.x) * sign(det);                  // along v, down the picture
        t = t - n * dot(n, t);
        s = s - n * dot(n, s);
        n = normalize(n * nt.z + normalize(t + vec3<f32>(1e-20)) * nt.x + normalize(s + vec3<f32>(1e-20)) * nt.y);
    }
    var c = a.rgb * i.c.rgb;
    var metal = a.w;
    var shut = 0u;
    if (u.num.z == 0u) { shut = hidden(i, normalize(i.n) * select(-1.0, 1.0, dot(i.n, face) >= 0.0), dx, dy, ux, uy); }
    if (u.num.z >= 1u) {
        c = vec3<f32>(0.5);
        metal = 0.0;
        rough = 0.8;
        n = normalize(i.n) * sign(dot(normalize(i.n), face) + 1e-6);
        if (!front && mine.num.y == 0u) { c = vec3<f32>(0.9, 0.03, 0.35); }                    // seen from behind: a hole, or a face that is turned round
    } else if (mine.solid.x < 1.0) {
        let k = dot(vec3<f32>(floor(i.clip.xy), f32(mine.num.x) * 7.0 + select(0.0, 3.0, front)), vec3<f32>(0.754877, 0.569840, 0.380277));
        if (fract(k + f32(u.num.y) * 0.618034) > mine.solid.x) { discard; }
    }
    let more = textureSample(coated, smp, i.uv).rgb;
    var behind = clamp(more.r, 0.0, 1.0);                             // goes along behind the point of the look's number
    if (mine.num.z == 1u) {                                           // light: three colours of 16 steps, and the frames together show what lies between the steps
        let k = fract(dot(floor(i.clip.xy), vec2<f32>(0.754877, 0.569840)) + f32(u.num.y) * 0.618034);
        let q = floor(pow(clamp(more, vec3<f32>(0.0), vec3<f32>(1.0)), vec3<f32>(0.5)) * 15.0 + k * 0.999);
        behind = (q.x * 256.0 + q.y * 16.0 + q.z + 0.5) / 4096.0;
    }
    return G(vec4<f32>(i.p, f32(mine.num.x) + 1.0 + 0.9 * behind), vec4<f32>(n, rough), vec4<f32>(c, f32(shut) + 0.9 * clamp(metal, 0.0, 1.0)));       // colour.w: the lights that its relief hides, one bit each, and behind the point the metal
}

// the edges of the triangles, a little nearer to the eye than the faces
@vertex fn vs_wire(@location(0) p: vec3<f32>, @location(1) n: vec3<f32>, @location(2) uv: vec2<f32>, @location(3) c: vec4<f32>) -> V {
    return V(u.view * vec4<f32>(mix(p, u.eye.xyz, 0.0007), 1.0), p, n, uv, c);
}
@fragment fn fs_wire(i: V) -> G { return G(vec4<f32>(i.p, 1001.0), vec4<f32>(normalize(i.n), 1.0), vec4<f32>(0.0)); }

// ------------------------------------------------------------------ light
@group(0) @binding(2) var g_place: texture_2d<f32>;
@group(0) @binding(3) var g_normal: texture_2d<f32>;
@group(0) @binding(4) var g_colour: texture_2d<f32>;
@group(0) @binding(5) var shadows: texture_depth_2d_array;
@group(0) @binding(6) var cmp: sampler_comparison;
@group(0) @binding(7) var<storage, read> lights: array<Light>;
@group(0) @binding(8) var<storage, read> looks: array<Look>;
@group(0) @binding(9) var<storage, read_write> sum: array<vec4<f32>>;
@group(0) @binding(10) var<storage, read_write> shown: array<u32>;

fn sky(d: vec3<f32>, rough: f32) -> vec3<f32> {                       // a bright day with thin cloud, trees on the horizon, ground below
    let w = 0.02 + 0.55 * rough;
    let up = mix(vec3<f32>(0.95, 0.98, 1.0), vec3<f32>(0.42, 0.58, 0.86), pow(clamp(d.z, 0.0, 1.0), 0.6));
    let trees = mix(vec3<f32>(0.16, 0.17, 0.14), up, smoothstep(-w, w, d.z - 0.10 - 0.03 * d.x));             // a calm line: round corners squeeze the whole horizon together, and waves in it would look like dents
    return mix(vec3<f32>(0.20, 0.185, 0.165), trees, smoothstep(-w, w, d.z));
}

fn seen(i: u32, p: vec3<f32>, n: vec3<f32>) -> f32 {                  // 1 lit, 0 in shadow, -1 the map does not reach here
    let l = lights[i];
    let side = n * sign(dot(n, l.to.xyz) + 1e-6);
    let q = l.m * vec4<f32>(p + (side + l.to.xyz) * l.to.w * 1.1, 1.0);
    let uv = vec2<f32>(q.x * 0.5 + 0.5, 0.5 - q.y * 0.5);
    if (any(uv < vec2<f32>(0.002)) || any(uv > vec2<f32>(0.998))) { return select(1.0, -1.0, u.num.w == 1u); }
    return textureSampleCompareLevel(shadows, cmp, uv, i32(i), q.z);
}

fn ggx(n: vec3<f32>, v: vec3<f32>, l: vec3<f32>, f0: vec3<f32>, a: f32) -> vec3<f32> {
    let h = normalize(l + v);
    let nl = max(dot(n, l), 0.0);
    let nv = max(dot(n, v), 1e-3);
    let nh = max(dot(n, h), 0.0);
    let a2 = a * a;
    let d = nh * nh * (a2 - 1.0) + 1.0;
    let g = nl * sqrt(nv * nv * (1.0 - a2) + a2) + nv * sqrt(nl * nl * (1.0 - a2) + a2);
    let f = f0 + (1.0 - f0) * pow(1.0 - max(dot(h, v), 0.0), 5.0);
    return a2 / (PI * d * d) * 0.5 / max(g, 1e-5) * f * nl;
}

fn backdrop(y: f32) -> vec3<f32> { return mix(vec3<f32>(0.60, 0.62, 0.64), vec3<f32>(0.42, 0.46, 0.52), clamp(1.0 - y, 0.0, 1.0)); }

@compute @workgroup_size(8, 8) fn shade(@builtin(global_invocation_id) id: vec3<u32>) {
    let size = vec2<u32>(u.size.xy);
    if (any(id.xy >= size)) { return; }
    let at = id.y * size.x + id.x;
    var g = textureLoad(g_place, id.xy, 0);
    var nr = textureLoad(g_normal, id.xy, 0);
    var cm = textureLoad(g_colour, id.xy, 0);
    let xy = (vec2<f32>(id.xy) + 0.5) / u.size.xy;
    let behind = backdrop(xy.y);
    var fade = 0.0;
    if (u.size.w > 0.5) {                                             // the ground
        let f = u.back * vec4<f32>(xy.x * 2.0 - 1.0, 1.0 - xy.y * 2.0, 1.0, 1.0);
        let d = normalize(f.xyz / f.w - u.eye.xyz);
        let t = (u.size.z - u.eye.z) / d.z;
        if (t > 0.0 && abs(d.z) > 1e-5 && (g.w == 0.0 || t < distance(g.xyz, u.eye.xyz))) {
            let p = u.eye.xyz + d * t;
            g = vec4<f32>(p, 1000.0);
            nr = vec4<f32>(0.0, 0.0, sign(u.eye.z - u.size.z), 0.95);
            cm = vec4<f32>(0.21, 0.20, 0.185, 0.0);
            fade = smoothstep(0.35 * u.middle.w, u.middle.w, distance(p.xy, u.middle.xy));
        }
    }
    var out = behind;
    if (g.w > 0.0 && fade < 1.0) {
        let p = g.xyz;
        let n = nr.xyz;
        let v = normalize(u.eye.xyz - p);
        let a = max(nr.w * nr.w, 0.02);
        let metal = clamp(fract(cm.w) / 0.9, 0.0, 1.0);
        let shut = u32(cm.w);
        let f0 = mix(vec3<f32>(0.04), cm.rgb, metal);
        let body = cm.rgb * (1.0 - metal) / PI;
        var through = vec3<f32>(0.0);
        var more = vec4<f32>(0.0, 1.0, 0.0, 0.0);
        var light = cm.rgb;
        if (g.w < 999.0) {
            let look = looks[u32(g.w) - 1u];
            if (look.more.w > 0.5) {
                let q = u32(fract(g.w) / 0.9 * 4096.0);
                light = pow(vec3<f32>(vec3<u32>(q >> 8u, (q >> 4u) & 15u, q & 15u)) / 15.0, vec3<f32>(2.0));
            }
            through = look.through.rgb * (1.0 - metal) / PI;
            if (u.num.z == 0u) { more = look.more * vec4<f32>(fract(g.w) / 0.9, 1.0, 1.0, 1.0); }
        }
        let edge = 0.04 + 0.96 * pow(1.0 - max(dot(n, v), 0.0), 5.0);
        let coat = more.x * edge;                                      // the share of the light that a clear coat mirrors
        let under = 1.0 - coat;
        let r = reflect(-v, n);
        let sharp = 2.0 / max(a * a, 0.02);
        var c = vec3<f32>(0.0);
        var open = 0.0;
        var skies = 0.0;
        var near = 0.0;
        var near_open = 0.0;
        for (var i = 0u; i < u.num.x; i += 1u) {
            let l = lights[i];
            var s = seen(i, p, n);
            if (s < 0.0) { return; }                                   // a frame with a close map says nothing about places outside it
            if ((shut >> i & 1u) == 1u) { s = 0.0; }
            let nl = dot(n, l.to.xyz);
            let e = l.colour.rgb * s;
            c += e * (body * max(nl, 0.0) + through * max(-nl, 0.0)) * under;
            if (l.colour.w > 0.5) { c += e * (ggx(n, v, l.to.xyz, f0, a) * more.y * under + ggx(n, v, l.to.xyz, vec3<f32>(0.04), 0.02) * more.x); }
            else {
                let w = pow(max(dot(r, l.to.xyz), 0.0), sharp) + 1e-3;
                near += w;
                near_open += w * s;
                open += s;
                skies += 1.0;
            }
        }
        open = open / max(skies, 1.0);
        let below = vec3<f32>(0.24, 0.22, 0.195) * (0.35 + 0.65 * open);                  // light from the ground
        c += below * PI * (body * (0.5 - 0.5 * n.z) + through * (0.5 + 0.5 * n.z));
        let nv = max(dot(n, v), 0.0);
        let f = f0 + (max(vec3<f32>(1.0 - nr.w), f0) - f0) * pow(1.0 - nv, 5.0);
        let mirrored = mix(open, near_open / max(near, 1e-6), 0.7) * 0.9;
        c += (sky(r, nr.w) * f * more.y * under + sky(r, 0.02) * coat) * mirrored + light * more.z;
        if (u.num.z == 2u && g.w < 999.0) {                            // tubes of light all round, one above the other
            let s = sin(asin(clamp(r.z, -1.0, 1.0)) * 30.0);
            c = mix(vec3<f32>(0.015), vec3<f32>(0.95), smoothstep(-0.12, 0.12, s)) * (0.35 + 0.65 * open);
            if (cm.r > 0.6) { c = cm.rgb; }
        }
        out = mix(c, behind, fade);
    }
    sum[at] += vec4<f32>(out, 1.0) * u.tone.y;
}

fn neutral(c0: vec3<f32>) -> vec3<f32> {                              // Khronos PBR neutral: colours stay what they are, only highlights are squeezed
    let x = min(c0.r, min(c0.g, c0.b));
    let off = select(0.04, x - 6.25 * x * x, x < 0.08);
    var c = c0 - off;
    let peak = max(c.r, max(c.g, c.b));
    if (peak < 0.76) { return c; }
    let d = 0.24;
    let top = 1.0 - d * d / (peak + d - 0.76);
    c *= top / peak;
    return mix(c, vec3<f32>(top), 1.0 - 1.0 / (0.15 * (peak - top) + 1.0));
}

@compute @workgroup_size(8, 8) fn show(@builtin(global_invocation_id) id: vec3<u32>) {
    let size = vec2<u32>(u.size.xy);
    if (any(id.xy >= size)) { return; }
    let at = id.y * size.x + id.x;
    let s = sum[at];
    var c = max(neutral(s.rgb / max(s.w, 1e-9) * u.tone.x), vec3<f32>(0.0));
    c = select(1.055 * pow(c, vec3<f32>(1.0 / 2.4)) - 0.055, c * 12.92, c <= vec3<f32>(0.0031308));
    shown[at] = pack4x8unorm(vec4<f32>(clamp(c, vec3<f32>(0.0), vec3<f32>(1.0)), 1.0));
}
