// The part of the sheet that draws stuffs with a Surface (patina/model/surface.py): the whole OpenPBR model of openpbr.wgsl. Joined to openpbr.wgsl and view.wgsl
// only when a model has such a stuff. The sun and the lights of the sky work as for all others; what the surface mirrors is looked up in the sky in some
// directions per frame, spread as the lobe is, so that a broad, brushed or doubled highlight has its true form.
// In the studio every stuff is drawn like that, also one without a Surface.

struct Full { spec: vec4<f32>, coat: vec4<f32>, fuzz: vec4<f32>, a: vec4<f32>, b: vec4<f32> };   // see patina.model.surface.table

@group(0) @binding(11) var<storage, read> fulls: array<Full>;
@group(0) @binding(12) var<storage, read> films: array<vec4<f32>>;                          // 32 for each look; w: the weight of the film
@group(0) @binding(13) var g_along: texture_2d<f32>;
@group(0) @binding(14) var g_share: texture_2d<f32>;
@group(0) @binding(15) var op_table: texture_2d<f32>;

const MIRRORED: u32 = 12u;                                             // directions per frame for the base, half as many for the coat

struct More { @location(0) along: vec4<f32>, @location(1) share: vec4<f32> };              // the direction in which a brushed highlight is drawn out, how much; shares of the coat, of specular_weight

@fragment fn fs_more(i: V, @builtin(front_facing) front: bool) -> More {
    let dx = dpdx(i.p);
    let dy = dpdy(i.p);
    let ux = dpdx(i.uv);
    let uy = dpdy(i.uv);
    var face = normalize(cross(dy, dx));
    if (dot(face, u.eye.xyz - i.p) < 0.0) { face = -face; }
    let cell = dot(dx, dx) * dot(dy, dy) - dot(dx, dy) * dot(dx, dy);
    let at = sunk(i, normalize(i.n) * select(-1.0, 1.0, dot(i.n, face) >= 0.0), select(0.0, sqrt(min(dot(dx, dx), dot(dy, dy))), cell > 1e-24), dx, dy, ux, uy);        // the same place of the picture as in fs_main
    let k = textureSampleGrad(coated, smp, at, ux, uy);
    if (mine.solid.x < 1.0) {                                         // the same frames as in fs_main
        let q = dot(vec3<f32>(floor(i.clip.xy), f32(mine.num.x) * 7.0 + select(0.0, 3.0, front)), vec3<f32>(0.754877, 0.569840, 0.380277));
        if (fract(q + f32(u.num.y) * 0.618034) > mine.solid.x) { discard; }
    }
    let det = sign(ux.x * uy.y - uy.x * ux.y);
    let t = normalize((dx * uy.y - dy * ux.y) * det + vec3<f32>(1e-20, 0.0, 0.0));
    let s = normalize((dy * ux.x - dx * uy.x) * det + vec3<f32>(0.0, 1e-20, 0.0));         // along v, down the picture
    let own = mine.num.w == 1u && mine.num.z == 0u;                                       // the picture says it as an arrow of twice its angle (View.shares)
    let turn = mine.solid.w + select(0.0, 0.5 * atan2(k.a, k.g + 1e-9), own);
    return More(vec4<f32>(t * cos(turn) - s * sin(turn), select(1.0, length(k.ga), own)), select(vec4<f32>(select(k.r, 1.0, mine.num.z == 1u), 1.0, 0.0, 0.0), vec4<f32>(k.r, k.b, 0.0, 0.0), mine.num.w == 1u));
}

fn film_at(look: u32, c: f32) -> vec3<f32> {
    let x = clamp(c, 0.0, 1.0) * 31.0;
    let i = min(u32(x), 30u);
    return mix(films[look * 32u + i].rgb, films[look * 32u + i + 1u].rgb, x - f32(i));
}

fn scattered(at: vec2<u32>) -> u32 {                                  // PCG of the pixel's number (O'Neill 2014)
    let k = (at.x + at.y * 65536u) * 747796405u + 2891336453u;
    let w = ((k >> ((k >> 28u) + 4u)) ^ k) * 277803737u;
    return (w >> 22u) ^ w;
}

// -1 in w: this frame says nothing about the place
fn described(at: vec2<u32>, look: u32, p: vec3<f32>, n: vec3<f32>, v: vec3<f32>, cm: vec4<f32>, rough: f32, light: vec3<f32>, shut: u32) -> vec4<f32> {
    let f = fulls[look];
    let along = textureLoad(g_along, at, 0);
    let share = textureLoad(g_share, at, 0);
    let x = normalize(along.xyz - n * dot(n, along.xyz) + vec3<f32>(1e-6, 2e-6, 0.0));
    let frame = mat3x3<f32>(x, cross(n, x), n);
    var vl = v * frame;
    vl.z = max(vl.z, 1e-3);
    vl = normalize(vl);
    let film = films[look * 32u].w;
    let s = OpSurface(cm.rgb, clamp(cm.w, 0.0, 1.0), f.spec.rgb, rough, f.coat.rgb, f.coat.w * share.x, f.fuzz.rgb, f.fuzz.w,
                      f.a.x, f.a.y * share.y, f.a.z, f.a.w * along.w, f.b.x, f.b.y, f.b.z, f.b.w, film);
    let r = op_ready(s, vl, film_at(look, vl.z), op_table);
    var by_sun = r;                                                   // the sun is no point
    by_sun.alpha = max(r.alpha, vec2<f32>(0.02));
    by_sun.coat_alpha = max(r.coat_alpha, 0.02);
    let more = looks[look].more;
    let through = looks[look].through.rgb * (1.0 - s.metal) / PI;
    let below_coat = r.below * op_through_coat(r, 0.6, vl.z);
    let mirror = reflect(-v, n);
    let sharp = 2.0 / max(r.alpha.x * r.alpha.y, 0.02);
    var c = vec3<f32>(0.0);
    var open = 0.0;
    var skies = 0.0;
    var near = 0.0;
    var near_open = 0.0;
    for (var i = 0u; i < u.num.x; i += 1u) {
        let l = lights[i];
        var shade = seen(i, p, n);
        if (shade < 0.0) { return vec4<f32>(0.0, 0.0, 0.0, -1.0); }
        if ((shut >> i & 1u) == 1u) { shade = 0.0; }
        let ll = l.to.xyz * frame;
        let e = l.colour.rgb * shade;
        var soft = vec3<f32>(0.0);
        if (ll.z > 0.0) { soft = op_body(r, vl, ll) * r.below * op_through_coat(r, ll.z, vl.z) * ll.z; }
        else { soft = through * -ll.z; }
        if (l.colour.w > 0.5) {
            let h = normalize(vl + ll);
            c += e * (soft + (op_full(by_sun, vl, ll, film_at(look, dot(vl, h))) - soft) * more.y);
        } else {
            if (ll.z > 0.0) { soft += s.fuzz_color * r.fuzz_e * op_fuzz_lobe(vl, ll, clamp(s.fuzz_rough, 0.01, 1.0)); }
            c += e * soft;
            let w = pow(max(dot(mirror, l.to.xyz), 0.0), sharp) + 1e-3;
            near += w;
            near_open += w * shade;
            open += shade;
            skies += 1.0;
        }
    }
    open = open / max(skies, 1.0);
    let ground = vec3<f32>(0.24, 0.22, 0.195) * (0.35 + 0.65 * open) * (0.5 - 0.5 * n.z) * light_below();
    c += ground * (cm.rgb * r.diffuse * (1.0 - s.metal) * below_coat + s.fuzz_color * r.fuzz_e);
    let mirrored = mix(open, near_open / max(near, 1e-6), 0.7) * 0.9;
    let dice = scattered(at);                                         // each pixel starts elsewhere, its frames together fill the lobe evenly
    let shift = vec2<f32>(vec2<u32>(dice, dice * 747796405u + 2891336453u) >> vec2<u32>(8u)) / 16777216.0;
    var seen_in = vec3<f32>(0.0);
    for (var i = 0u; i < MIRRORED; i += 1u) {
        let xi = fract(f32(u.num.y * MIRRORED + i) * vec2<f32>(0.7548777, 0.5698403) + shift);
        let d = op_reflected(vl, r.alpha, xi);
        if (d.w > 0.0) {
            let vh = dot(vl, normalize(vl + d.xyz));
            seen_in += min(sky(frame * d.xyz, 0.02), vec3<f32>(20.0)) * op_base_mirror(r, vh, film_at(look, vh)) * r.below * op_through_coat(r, d.z, vl.z) * d.w / f32(MIRRORED);
        }
        if (s.coat > 0.0 && i % 2u == 0u) {
            let q = op_reflected(vl, vec2<f32>(r.coat_alpha), xi);
            if (q.w > 0.0) {
                let share_ = s.coat * op_fresnel_eta(dot(vl, normalize(vl + q.xyz)), s.coat_ior) * r.coat_more * (1.0 - r.fuzz_e);
                seen_in += min(sky(frame * q.xyz, 0.02), vec3<f32>(20.0)) * share_ * q.w * 2.0 / f32(MIRRORED);
            }
        }
    }
    return vec4<f32>(c + seen_in * mirrored * more.y + light * more.z * (1.0 - r.coat_share), 1.0);
}
