// The one BSDF of every lit preview (sheet, turntable, mesh views, scan comparisons): OpenPBR Surface 1.1, the part a texture
// set can drive. base_color = albedo, base_metalness = metallic, specular_roughness = roughness, specular_ior = 1.5, all
// weights 1, no coat, fuzz, film, transmission or subsurface.
//   metal       GGX with F82-tint Fresnel; with specular_color = white (no map for it) that is Schlick from base_color
//   dielectric  GGX with the exact Fresnel term over a rough diffuse base (EON: energy-preserving Oren-Nayar, Portsmouth, Kutz
//               and Hill 2025), which gets the energy the specular lobe leaves over (OpenPBR's albedo scaling)
//   both        light that bounces several times between the microfacets is added back (Turquin 2019), so a white surface in
//               white light is white at every roughness
// base_diffuse_roughness has no map either: DIFFUSE_ROUGHNESS x roughness, like diffuseRoughnessScale in the runtime; 0 = Lambert.
// Mirror and energy test: patina/preview/openpbr.py, tests/test_openpbr.py. No bindings here: textures are passed in.
// lut: rgb = GGX directional albedo split for Schlick (scale, bias), and with the dielectric Fresnel term (ior 1.5).

const OP_PI: f32 = 3.14159265;
const OP_IOR: f32 = 1.5;
const OP_F0: f32 = 0.04;                    // ((ior - 1) / (ior + 1))^2
const DIFFUSE_ROUGHNESS: f32 = 1.0;
const FON_1: f32 = 0.28779341;              // 1/2 - 2 / (3 pi)
const FON_2: f32 = 0.07248821;              // 2/3 - 28 / (15 pi)

fn op_fresnel(mu: f32) -> f32 {
    let t = sqrt(max(1.0 - (1.0 - mu * mu) / (OP_IOR * OP_IOR), 0.0));
    let s = (mu - OP_IOR * t) / (mu + OP_IOR * t);
    let p = (OP_IOR * mu - t) / (OP_IOR * mu + t);
    return 0.5 * (s * s + p * p);
}

// Directional albedo of the Fujii Oren-Nayar lobe at albedo 1.
fn op_fon_albedo(mu: f32, r: f32) -> f32 {
    let c = 1.0 - mu;
    let g = c * (0.0571085289 + c * (0.491881867 + c * (-0.332181442 + c * 0.0714429953)));
    return (1.0 + r * g) / (1.0 + FON_1 * r);
}

fn op_eon_ms(rho: vec3<f32>, r: f32) -> vec3<f32> {
    let avg = (1.0 + FON_2 * r) / (1.0 + FON_1 * r);
    return rho * rho * avg / (vec3<f32>(1.0) - rho * (1.0 - avg));
}

fn op_eon(rho: vec3<f32>, r: f32, ndl: f32, ndv: f32, ldv: f32) -> vec3<f32> {
    let s = ldv - ndl * ndv;
    let st = select(s, s / max(max(ndl, ndv), 1e-6), s > 0.0);
    let single = rho * (1.0 + r * st) / (1.0 + FON_1 * r);
    let avg = (1.0 + FON_2 * r) / (1.0 + FON_1 * r);
    let multi = op_eon_ms(rho, r) * max(1.0 - op_fon_albedo(ndv, r), 1e-7) * max(1.0 - op_fon_albedo(ndl, r), 1e-7) / max(1.0 - avg, 1e-7);
    return (single + multi) / OP_PI;
}

fn op_eon_albedo(rho: vec3<f32>, r: f32, ndv: f32) -> vec3<f32> {
    let e = op_fon_albedo(ndv, r);
    return rho * e + op_eon_ms(rho, r) * (1.0 - e);
}

// Share of the light the first bounce loses inside the microfacets, over what it returns.
fn op_lost(lut: vec3<f32>) -> f32 {
    let e = clamp(lut.x + lut.y, 1e-3, 1.0);
    return (1.0 - e) / e;
}

// BSDF x cosine for one light direction.
fn op_direct(base: vec3<f32>, metal: f32, rough: f32, lut: vec3<f32>, n: vec3<f32>, v: vec3<f32>, l: vec3<f32>) -> vec3<f32> {
    let ndl = dot(n, l);
    if (ndl <= 0.0) { return vec3<f32>(0.0); }
    let ndv = max(dot(n, v), 1e-4);
    let h = normalize(v + l);
    let ndh = max(dot(n, h), 0.0);
    let vdh = clamp(dot(v, h), 0.0, 1.0);
    let a = max(rough * rough, 4e-4);
    let a2 = a * a;
    let dd = ndh * ndh * (a2 - 1.0) + 1.0;
    // GGX x height-correlated Smith
    let dg = a2 / (OP_PI * dd * dd) * 0.5 / max(ndl * sqrt(ndv * ndv * (1.0 - a2) + a2) + ndv * sqrt(ndl * ndl * (1.0 - a2) + a2), 1e-6);
    let lost = op_lost(lut);
    let f_metal = base + (vec3<f32>(1.0) - base) * pow(1.0 - vdh, 5.0);
    let f_diel = 1.0 + OP_F0 * lost;
    let mt = dg * f_metal * (vec3<f32>(1.0) + base * lost);
    let di = vec3<f32>(dg * op_fresnel(vdh) * f_diel) + max(1.0 - lut.z * f_diel, 0.0) * op_eon(base, rough * DIFFUSE_ROUGHNESS, ndl, ndv, dot(l, v));
    return mix(di, mt, metal) * ndl;
}

// The same surface under an environment: env_spec = its prefiltered GGX radiance in the mirror direction, env_diff = irradiance / pi.
fn op_ambient(base: vec3<f32>, metal: f32, rough: f32, lut: vec3<f32>, ndv: f32, env_spec: vec3<f32>, env_diff: vec3<f32>,
              spec_ao: f32, diff_ao: vec3<f32>) -> vec3<f32> {
    let lost = op_lost(lut);
    let once = base * lut.x + vec3<f32>(lut.y);
    let mt = (once * env_spec + once * base * lost * env_diff) * spec_ao;
    let di = lut.z * (env_spec + OP_F0 * lost * env_diff) * spec_ao
           + max(1.0 - lut.z * (1.0 + OP_F0 * lost), 0.0) * op_eon_albedo(base, rough * DIFFUSE_ROUGHNESS, ndv) * env_diff * diff_ao;
    return mix(di, mt, metal);
}

// ---------------------------------------------------------------- the light tables (patina/preview/hdri.py)

fn op_wrap(p: i32, n: i32) -> i32 {
    let neg = p < 0;                          // signed % is wrong on the NVIDIA driver (internals 3.2)
    let q = select(u32(p), u32(-(p + 1)), neg) % u32(n);
    return i32(select(q, u32(n) - 1u - q, neg));
}

fn op_lut(t: texture_2d<f32>, ndv: f32, rough: f32) -> vec3<f32> {
    let n = i32(textureDimensions(t).x);
    let tc = vec2<f32>(clamp(ndv, 0.0, 1.0), clamp(rough, 0.0, 1.0)) * f32(n - 1);
    let f = floor(tc);
    let fr = tc - f;
    let a = vec2<i32>(f);
    let b = min(a + 1, vec2<i32>(n - 1));
    return mix(mix(textureLoad(t, a, 0).rgb, textureLoad(t, vec2<i32>(b.x, a.y), 0).rgb, fr.x),
               mix(textureLoad(t, vec2<i32>(a.x, b.y), 0).rgb, textureLoad(t, b, 0).rgb, fr.x), fr.y);
}

// Prefiltered equirectangular environment: 6 levels of 128 x 64 stacked downwards (0..4 GGX by roughness, 5 = irradiance / pi).
// y down, so up is -y.
fn op_env_level(t: texture_2d<f32>, d: vec3<f32>, level: i32) -> vec3<f32> {
    let dir = normalize(d);
    let tc = vec2<f32>((atan2(dir.x, dir.z) / (2.0 * OP_PI) + 0.5) * 128.0 - 0.5, acos(clamp(-dir.y, -1.0, 1.0)) / OP_PI * 64.0 - 0.5);
    let f = floor(tc);
    let fr = tc - f;
    let x0 = op_wrap(i32(f.x), 128);
    let x1 = op_wrap(x0 + 1, 128);
    let y0 = clamp(i32(f.y), 0, 63);
    let y1 = clamp(y0 + 1, 0, 63);
    let o = level * 64;
    return mix(mix(textureLoad(t, vec2<i32>(x0, o + y0), 0).rgb, textureLoad(t, vec2<i32>(x1, o + y0), 0).rgb, fr.x),
               mix(textureLoad(t, vec2<i32>(x0, o + y1), 0).rgb, textureLoad(t, vec2<i32>(x1, o + y1), 0).rgb, fr.x), fr.y);
}

fn op_env_spec(t: texture_2d<f32>, d: vec3<f32>, rough: f32) -> vec3<f32> {
    let lv = clamp(rough * 4.0, 0.0, 4.0);
    let i = i32(floor(lv));
    return mix(op_env_level(t, d, i), op_env_level(t, d, min(i + 1, 4)), lv - f32(i));
}

// ---------------------------------------------------------------- the whole layered surface
// What a stuff of a shape can say (patina/model/surface.py): fuzz over coat over (thin film over) metal or dielectric with a rough diffuse body. Above is the
// part of it that a texture set can drive; op_full with a default OpSurface is that part, except for base_diffuse_roughness, which is an input of its own here.
// Layers are put together by albedo scaling, as the specification proposes: what lies below gets 1 - E(v) of the layer above.
// Departures from the specification: energy of anisotropic lobes is that of a round lobe as rough as they are along the view; the coat has no anisotropy and no normal of its own;
// coat_darkening uses E_F averaged over the hemisphere (K_r) for all bases, as MaterialX does; a film is an Airy sum over the spectrum, looked up by angle.
// table: OP_N x 4 OP_N texels, x = N.V, y = roughness: page 0 = Schlick scale, Schlick bias, the F82 term; pages 1 to 3 = the albedo with the exact dielectric
// Fresnel term at (ior - 1) / (ior + 1) = 0 .. 0.5 in 12 steps.

const OP_N: i32 = 32;

struct OpSurface {
    base: vec3<f32>, metal: f32,
    specular_color: vec3<f32>, rough: f32,
    coat_color: vec3<f32>, coat: f32,
    fuzz_color: vec3<f32>, fuzz: f32,
    diffuse_rough: f32, specular_weight: f32, ior: f32, aniso: f32,
    coat_rough: f32, coat_ior: f32, coat_dark: f32, fuzz_rough: f32,
    film: f32,
};

struct OpReady {                          // the same for one direction one looks from
    s: OpSurface,
    alpha: vec2<f32>,                     // along the tangent, across
    eta: f32,                             // of the base below what lies on it, with specular_weight in it
    diel: f32,                            // what multiplies the dielectric lobe for the light of later bounces
    metal_more: vec3<f32>,
    b82: vec3<f32>,
    diffuse: f32,                         // what the dielectric lobe leaves for the body
    below: vec3<f32>,                     // what the coat (without its absorption) and the fuzz leave for the base
    coat_alpha: f32, coat_more: f32, coat_share: f32,
    fuzz_e: f32,
    film_v: vec3<f32>,                    // the film's reflectance as one looks at it, 1 / lost light
    lost: f32,
};

fn op_page(t: texture_2d<f32>, ndv: f32, rough: f32, page: i32) -> vec4<f32> {
    let tc = vec2<f32>(clamp(ndv, 0.0, 1.0), clamp(rough, 0.0, 1.0)) * f32(OP_N - 1);
    let a = vec2<i32>(floor(tc));
    let fr = tc - floor(tc);
    let b = min(a + 1, vec2<i32>(OP_N - 1));
    let o = page * OP_N;
    return mix(mix(textureLoad(t, vec2<i32>(a.x, o + a.y), 0), textureLoad(t, vec2<i32>(b.x, o + a.y), 0), fr.x),
               mix(textureLoad(t, vec2<i32>(a.x, o + b.y), 0), textureLoad(t, vec2<i32>(b.x, o + b.y), 0), fr.x), fr.y);
}

// Directional albedo of the first bounce of a dielectric lobe.
fn op_diel_albedo(t: texture_2d<f32>, ndv: f32, rough: f32, eta: f32) -> f32 {
    let x = clamp(abs(eta - 1.0) / (eta + 1.0) * 22.0, 0.0, 10.999);
    let i = i32(floor(x));
    let p = op_page(t, ndv, rough, 1 + i / 4);
    let q = op_page(t, ndv, rough, 1 + (i + 1) / 4);
    return mix(p[i % 4], q[(i + 1) % 4], x - f32(i));
}

fn op_f0(eta: f32) -> f32 { let r = (eta - 1.0) / (eta + 1.0); return r * r; }
fn op_mean(f0: f32) -> f32 { return f0 + (1.0 - f0) / 21.0; }

fn op_fresnel_eta(mu: f32, eta: f32) -> f32 {
    let t2 = 1.0 - (1.0 - mu * mu) / (eta * eta);
    if (t2 <= 0.0) { return 1.0; }
    let t = sqrt(t2);
    let s = (mu - eta * t) / (mu + eta * t);
    let p = (eta * mu - t) / (eta * mu + t);
    return 0.5 * (s * s + p * p);
}

// Metal: Schlick, bent so that it reaches tint x Schlick at mu = 1/7 (Hoffman's F82). The bend is held where the curve would fall below 0.
fn op_f82_bend(f0: vec3<f32>, tint: vec3<f32>) -> vec3<f32> {
    let at = f0 + (vec3<f32>(1.0) - f0) * 0.46266436;                                            // (6/7)^5
    return at * (vec3<f32>(1.0) - tint) * 17.6513846;                                            // 1 / (1/7 (6/7)^6)
}
fn op_f82(f0: vec3<f32>, bend: vec3<f32>, mu: f32) -> vec3<f32> {
    let c = 1.0 - mu;
    let c5 = c * c * c * c * c;
    return max(f0 + (vec3<f32>(1.0) - f0) * c5 - bend * mu * c5 * c, vec3<f32>(0.0));
}

// GGX x height-correlated Smith; x along the tangent, y across, z along the normal. alpha: the same two ways.
fn op_ggx(v: vec3<f32>, l: vec3<f32>, h: vec3<f32>, a: vec2<f32>) -> f32 {
    let e = vec3<f32>(h.xy / a, h.z);
    let k = dot(e, e);
    let lv = l.z * length(vec3<f32>(a * v.xy, v.z));
    let ll = v.z * length(vec3<f32>(a * l.xy, l.z));
    return 1.0 / (OP_PI * a.x * a.y * k * k) * 0.5 / max(lv + ll, 1e-6);
}

// Fuzz: Zeltner, Burley and Chiang 2022; the fits are those of MaterialX (THIRD_PARTY_NOTICES.md).
fn op_fuzz_albedo(x: f32, y: f32) -> f32 {
    let s = y * (0.0206607 + 1.58491 * y) / (0.0379424 + y * (1.32227 + y));
    let m = y * (-0.193854 + y * (-1.14885 + y * (1.7932 - 0.95943 * y * y))) / (0.046391 + y);
    let o = y * (0.000654023 + (-0.0207818 + 0.119681 * y) * y) / (1.26264 + y * (-1.92021 + y));
    let d = (x - m) / s;
    return clamp(exp(-0.5 * d * d) / (s * 2.50662827) + o, 0.0, 1.0);
}
fn op_fuzz_ltc(x: f32, y: f32) -> vec2<f32> {
    return vec2<f32>((2.58126 * x + 0.813703 * y) * y / (1.0 + 0.310327 * x * x + 2.60994 * x * y),
                     sqrt(max(1.0 - x, 0.0)) * (y - 1.0) * y * y * y / (0.0000254053 + 1.71228 * x - 1.71506 * x * y + 1.34174 * y * y));
}
// the lobe x cosine for its albedo 1; v, l in the frame of the surface
fn op_fuzz_lobe(v: vec3<f32>, l: vec3<f32>, y: f32) -> f32 {
    let k = op_fuzz_ltc(v.z, y);
    let along = v.xy / max(length(v.xy), 1e-6);
    let w = vec3<f32>(k.x * dot(l.xy, along) + k.y * l.z, k.x * (l.y * along.x - l.x * along.y), l.z);
    let q = dot(w, w);
    return max(w.z, 0.0) / OP_PI * (k.x / q) * (k.x / q);
}

// film_v: the film's reflectance at v.z (any number when s.film is 0)
fn op_ready(s0: OpSurface, v: vec3<f32>, film_v: vec3<f32>, t: texture_2d<f32>) -> OpReady {
    var r: OpReady;
    var s = s0;
    let nv = max(v.z, 1e-3);
    let c4 = s.coat_rough * s.coat_rough * s.coat_rough * s.coat_rough;                          // a rough coat roughens what is seen through it
    let r4 = s.rough * s.rough * s.rough * s.rough;
    s.rough = mix(s.rough, sqrt(sqrt(min(r4 + 2.0 * c4, 1.0))), s.coat);
    let a = max(s.rough * s.rough, 1e-3);
    let along = sqrt(2.0 / (1.0 + (1.0 - s.aniso) * (1.0 - s.aniso)));
    r.alpha = max(vec2<f32>(a * along, a * along * (1.0 - s.aniso)), vec2<f32>(1e-3));
    // a brushed lobe keeps the energy of a round one as rough as it is along the view, or as the mean of both ways when it is rough or one looks straight at it
    let both = 0.5 * (r.alpha.x + r.alpha.y);
    let seen_a = mix(length(r.alpha * v.xy) / max(length(v.xy), 1e-4), both, select(1.0, 1.0 - (1.0 - nv) * (1.0 - s.rough), length(v.xy) > 1e-4));
    let seen_r = select(s.rough, sqrt(min(seen_a, 1.0)), s.aniso > 0.0);
    let under = max(s.ior / s.coat_ior, s.coat_ior / s.ior);
    let eta0 = mix(s.ior, under, s.coat);
    let e = sqrt(clamp(s.specular_weight * op_f0(eta0), 0.0, 0.99999)) * sign(eta0 - 1.0);
    r.eta = (1.0 + e) / (1.0 - e);
    let one = op_page(t, nv, seen_r, 0);
    r.lost = op_lost(one.xyz);
    r.diel = 1.0 + op_mean(op_f0(r.eta)) * r.lost;
    r.film_v = film_v;
    let plain = op_diel_albedo(t, nv, seen_r, r.eta) * r.diel;
    let coloured = film_v * (one.x + one.y) * (vec3<f32>(1.0) + film_v * r.lost);
    r.diffuse = max(1.0 - mix(plain, max(coloured.r, max(coloured.g, coloured.b)), s.film), 0.0);
    r.b82 = op_f82_bend(s.base, s.specular_color);
    r.metal_more = vec3<f32>(1.0) + clamp(s.base + (vec3<f32>(1.0) - s.base) / 21.0 - r.b82 / 126.0, vec3<f32>(0.0), vec3<f32>(1.0)) * r.lost;
    r.coat_alpha = max(s.coat_rough * s.coat_rough, 1e-3);
    let coat = op_page(t, nv, s.coat_rough, 0);
    r.coat_more = 1.0 + op_mean(op_f0(s.coat_ior)) * op_lost(coat.xyz);
    r.coat_share = s.coat * min(op_diel_albedo(t, nv, s.coat_rough, s.coat_ior) * r.coat_more, 1.0);
    r.fuzz_e = s.fuzz * op_fuzz_albedo(nv, clamp(s.fuzz_rough, 0.01, 1.0));
    let k = 1.0 - (1.0 - op_f0(s.coat_ior)) / (s.coat_ior * s.coat_ior);
    let seen = mix(s.base, s.base * s.specular_weight, s.metal);
    let dark = mix(vec3<f32>(1.0), vec3<f32>(1.0 - k) / (vec3<f32>(1.0) - seen * k), s.coat * s.coat_dark);
    r.below = dark * (1.0 - r.coat_share) * (1.0 - r.fuzz_e);
    r.s = s;
    return r;
}

// What the coat's own colour takes out of light that comes in at l and leaves at v (cosines).
fn op_through_coat(r: OpReady, nl: f32, nv: f32) -> vec3<f32> {
    let i = 1.0 / (r.s.coat_ior * r.s.coat_ior);
    let path = 0.5 / sqrt(max(1.0 - (1.0 - nl * nl) * i, 1e-3)) + 0.5 / sqrt(max(1.0 - (1.0 - nv * nv) * i, 1e-3));
    return mix(vec3<f32>(1.0), pow(max(r.s.coat_color, vec3<f32>(1e-5)), vec3<f32>(path)), r.s.coat);
}

// Fresnel term of the base's mirror lobe with the light of later bounces, dielectric and metal mixed; film_h: the film's reflectance at v.h
fn op_base_mirror(r: OpReady, vh: f32, film_h: vec3<f32>) -> vec3<f32> {
    let film = film_h * (vec3<f32>(1.0) + r.film_v * r.lost);
    let d = r.s.specular_color * mix(vec3<f32>(op_fresnel_eta(vh, r.eta) * r.diel), film, r.s.film);
    let m = r.s.specular_weight * mix(op_f82(r.s.base, r.b82, vh) * r.metal_more, film, r.s.film);
    return mix(d, m, r.s.metal);
}

fn op_body(r: OpReady, v: vec3<f32>, l: vec3<f32>) -> vec3<f32> {
    return r.diffuse * (1.0 - r.s.metal) * op_eon(r.s.base, r.s.diffuse_rough, l.z, max(v.z, 1e-3), dot(l, v));
}

// BSDF x cosine for one light direction. v and l in the frame of the surface: x along the tangent, z along the normal.
fn op_full(r: OpReady, v0: vec3<f32>, l: vec3<f32>, film_h: vec3<f32>) -> vec3<f32> {
    if (l.z <= 0.0) { return vec3<f32>(0.0); }
    let v = vec3<f32>(v0.xy, max(v0.z, 1e-3));
    let h = normalize(v + l);
    let vh = clamp(dot(v, h), 0.0, 1.0);
    let base = op_ggx(v, l, h, r.alpha) * op_base_mirror(r, vh, film_h) + op_body(r, v, l);
    let coat = r.s.coat * op_ggx(v, l, h, vec2<f32>(r.coat_alpha)) * op_fresnel_eta(vh, r.s.coat_ior) * r.coat_more * (1.0 - r.fuzz_e);
    return (base * r.below * op_through_coat(r, l.z, v.z) + vec3<f32>(coat)) * l.z + r.s.fuzz_color * r.fuzz_e * op_fuzz_lobe(v, l, clamp(r.s.fuzz_rough, 0.01, 1.0));
}

// A direction in which a GGX lobe reflects v (Heitz 2018: only what is seen from v), and its weight without the Fresnel term. xi: two numbers from 0 to 1.
fn op_reflected(v: vec3<f32>, a: vec2<f32>, xi: vec2<f32>) -> vec4<f32> {
    let e = normalize(vec3<f32>(a * v.xy, v.z));
    let q = dot(e.xy, e.xy);
    var t1 = vec3<f32>(1.0, 0.0, 0.0);
    if (q > 1e-12) { t1 = vec3<f32>(-e.y, e.x, 0.0) / sqrt(q); }
    let t2 = cross(e, t1);
    let c = sqrt(xi.x);
    let p1 = c * cos(2.0 * OP_PI * xi.y);
    let s = 0.5 * (1.0 + e.z);
    let p2 = (1.0 - s) * sqrt(max(1.0 - p1 * p1, 0.0)) + s * c * sin(2.0 * OP_PI * xi.y);
    let m = t1 * p1 + t2 * p2 + e * sqrt(max(1.0 - p1 * p1 - p2 * p2, 0.0));
    let h = normalize(vec3<f32>(a * m.xy, max(m.z, 1e-6)));
    let l = reflect(-v, h);
    if (l.z <= 0.0) { return vec4<f32>(l, 0.0); }
    let lv = length(vec3<f32>(a * v.xy, v.z));
    let ll = length(vec3<f32>(a * l.xy, l.z));
    return vec4<f32>(l, l.z * (v.z + lv) / max(v.z * ll + l.z * lv, 1e-6));                      // G2 / G1(v)
}

// A direction from the fuzz: a cosine lobe turned by its matrix; its weight is the albedo.
fn op_fuzz_sample(v: vec3<f32>, y: f32, xi: vec2<f32>) -> vec3<f32> {
    let k = op_fuzz_ltc(v.z, y);
    let c = sqrt(xi.x);
    let o = vec3<f32>(c * cos(2.0 * OP_PI * xi.y), c * sin(2.0 * OP_PI * xi.y), sqrt(max(1.0 - xi.x, 0.0)));
    let w = normalize(vec3<f32>((o.x - o.z * k.y) / k.x, o.y / k.x, o.z));
    let along = v.xy / max(length(v.xy), 1e-6);
    return vec3<f32>(along * w.x + vec2<f32>(-along.y, along.x) * w.y, w.z);
}
