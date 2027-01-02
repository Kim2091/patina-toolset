// weave: cloth, thread by thread. Mirror: patina/tex/reference/weave.py (layout notes there).
// rough (k = 2 x rough, 0 = smooth wire): threads that wander, thicken and thin; each is a bundle of fibres with ends of their own, with
// wisps of finer hairs along its sides.
// #include "lib/fractal.wgsl"

const HAIR: f32 = 0.05;

fn weave_cs(d: f32, hw: f32) -> f32 {
    let q = d / hw;
    return sqrt(clamp(1.0 - q * q, 0.0, 1.0));
}

// 1 where the thread running down (column i) lies on top of the one running across (row j): the draft of the cloth.
fn weave_up(i: i32, j: i32) -> f32 {
    let m = params.over + 1;
    if (params.pattern == 1u) { return select(1.0, 0.0, wrap_coord(i + j, m) == 0); }           // twill
    if (params.pattern == 2u) {                                                                  // herringbone: a twill that turns back
        let f = wrap_coord(i, 8 * m);
        return select(1.0, 0.0, wrap_coord(select(8 * m - 1 - f, f, f < 4 * m) + j, m) == 0);
    }
    if (params.pattern == 3u) {                                                                  // basket: groups of threads
        return f32((wrap_coord(i, 2 * params.over) / params.over + wrap_coord(j, 2 * params.over) / params.over) & 1);
    }
    if (params.pattern == 4u) { return select(1.0, 0.0, wrap_coord(2 * i + j, 5) == 0); }        // satin
    return f32((i + j) & 1);
}

// Place of crossing (i, j) in the float of the thread running down, as that thread lies on top: -1 at its first crossing, 1 at its last.
fn weave_float(i: i32, j: i32) -> f32 {
    if (weave_up(i, j) == 0.0) { return 0.0; }
    var before = 0;
    var after = 0;
    for (var n = 1; n < 8 && weave_up(i, j - n) > 0.0; n++) { before++; }
    for (var n = 1; n < 8 && weave_up(i, j + n) > 0.0; n++) { after++; }
    return f32(before - after) / f32(max(before + after, 1));
}

// Which way the diagonal of the cloth climbs at column i: 1 to the right, -1 to the left, 0 where there is none.
fn weave_climb(i: i32) -> f32 {
    if (params.pattern == 1u || params.pattern == 4u) { return 1.0; }
    let m = params.over + 1;
    return select(0.0, select(-1.0, 1.0, wrap_coord(i, 8 * m) < 4 * m), params.pattern == 2u);
}

// Height of a thread between two crossings, a at the one behind and b at the one ahead. It cannot rise or dip before it is clear of the
// thread it crosses: flat is that part, from each crossing on.
fn weave_path(a: f32, b: f32, t: f32, flat_: f32) -> f32 {
    return a + (b - a) * (0.5 - 0.5 * cos(3.14159265 * clamp((t - flat_) / (1.0 - 2.0 * flat_), 0.0, 1.0)));
}

struct Yarn {
    z: f32,         // height, before the thread goes over and under
    tone: f32,      // lightness, 0.5 on average
    fuzz: f32,      // cover of the loose fibres that lie over it, and their tone
    fuzz_tone: f32,
    fuzz_z: f32,    // how high they stand: they leave from the side of the thread and sink away from it
    fray: f32,      // 0 where the yarn is tight and sleek, 1 where it is worn loose
};

struct Fibre {
    h: f32,         // height of the topmost fibre, 0..1
    tone: f32,
};

const FIBRE_H: f32 = 0.62;       // a fibre this high leaves the thread as wide and as light as it is
const FIBRE_MEAN: f32 = 0.43;    // mean height of the topmost fibre (measured): what threads too fine to show their fibres fade to
const FIBRE_TONE: f32 = 0.56;    // and their mean tone: above 0.5, since the darkest gaps between fibres stop at black

// The topmost fibre at one place of a thread. phi: the place around it, in turns (-0.25..0.25 is the visible half); along: thread spacings;
// c: spacings per tile; turns: of the bundle per tile. Three layers of fibres and one of loose fibrils on top. No two fibres are alike: thick
// or thin as a hair, each at a slant of its own, so that they cross; each ends somewhere in a thin tip.
fn weave_bundle(key: u32, phi: f32, along: f32, c: i32, turns: i32, line: vec2<f32>, W: f32) -> Fibre {
    var o = Fibre(0.0, 0.5);
    for (var l = 0; l < 4; l++) {
        let loose = l == 3;
        let ks = hash2(key, u32(l), 21u);
        let lanes = max(i32(round(f32(2 * params.fibres) * select(1.0 - 0.22 * f32(l), 0.8, loose))), 3);
        let tl = turns + i32(round(select(f32(l - 1) * 0.3, -0.6, loose) * f32(max(abs(turns), c / 4))));
        let sway = fr_noise(ks, line, c, 3, 0.6, W);
        let bends = 3 + 2 * l;
        let x = f32(lanes) * (phi - along * f32(tl) / f32(c)) + 1.6 * sway + 0.9 * fr_perlin(ks + 7u, vec2<f32>(phi * f32(params.fibres), along * f32(bends)), vec2<i32>(4096, bends * c));
        let x0 = floor(x);
        let cells = max(i32(round(f32(c) / select(0.9 + 0.4 * f32(l), 0.7, loose))), 1);                      // fibres end to end
        for (var n = -1; n < 2; n++) {
            let ki = hash2(ks, u32(wrap_coord(i32(x0) + n, lanes)), 22u);
            let b = along * f32(cells) / f32(c) + u01(ki);
            let ke = hash2(ki, u32(wrap_coord(i32(floor(b)), cells)), 23u);
            let r = vec4<f32>(u01(hash2(ke, 1u, 0u)), u01(hash2(ke, 2u, 0u)), u01(hash2(ke, 3u, 0u)), u01(hash2(ke, 4u, 0u)));
            if (loose && r.w > 0.45) { continue; }
            let g = b - floor(b);
            let tip = fr_smooth(0.0, 0.15 + 0.35 * r.z, min(g, 1.0 - g));
            let wide = select(0.18 + 0.62 * r.w * r.w, 0.10 + 0.25 * r.w, loose) * (0.25 + 0.75 * tip);
            let e = (x - x0 - f32(n) - 0.5 - 0.3 * (r.z - 0.5) - 1.5 * (r.x - 0.5) * (g - 0.5) - 0.5 * (r.y - 0.5) * (2.0 * g - 1.0) * (2.0 * g - 1.0)) / wide;
            if (abs(e) >= 1.0) { continue; }
            let h = select(0.25 + 0.6 * fract(r.x * 7.0 + r.w), 0.75 + 0.25 * r.z, loose) * (0.4 + 0.6 * tip) * pow(1.0 - e * e, 0.75);
            if (h > o.h) { o = Fibre(h, 0.5 + (r.y - 0.5) * (1.0 - 0.6 * e * e)); }
        }
    }
    return o;
}

const FUZZ: i32 = 18;            // wisps that work loose, per thread and about one spacing of its length

// 1 on thin tangled lines (where a noise is zero), thicker where w is larger: the finest down of a yarn.
fn weave_down(key: u32, at: vec2<f32>, n: vec2<i32>, w: f32) -> f32 {
    let a = 1.0 - abs(fr_perlin(key, at, n)) / max(w, 1e-4);
    let b = 1.0 - abs(fr_perlin(key + 1u, at * 2.0 + 0.5, n * 2)) / max(w, 1e-4);
    return max(max(a, 0.8 * b), 0.0);
}

// Loose fibres. Each is a wisp, not a line: three hairs that kink, drift apart and thin out toward the end, in a faint haze. It is rooted
// in the thread and swings out in an arc of its own. q: place across, in half widths.
// Result: how much of the point is covered (h), and the tone of what covers it.
fn weave_fuzz(key: u32, q: f32, along: f32, c: i32, hw0: f32, fray: f32, texel: f32) -> Fibre {
    let grain = hw0 / f32(params.fibres);
    let fine = clamp(1.5 * grain / texel - 0.5, 0.0, 1.0);                                  // 0: finer than a texel, only its mean shows
    var clear = 1.0;
    var tone = 0.0;
    var sum = 1e-4;
    for (var n = 0; n < FUZZ; n++) {
        let kn = hash2(key, u32(n), 24u);
        let r0 = vec2<f32>(u01(kn), u01(hash2(kn, 1u, 0u)));
        let cells = max(i32(round(f32(c) / (0.35 + 0.9 * r0.x * r0.x))), 1);
        let b = along * f32(cells) / f32(c) + r0.y;
        let ke = hash2(kn, u32(wrap_coord(i32(floor(b)), cells)), 25u);
        let grown = fr_smooth(u01(ke), u01(ke) + 0.2, params.hairs * (0.35 + 1.3 * fray));   // more of them where it is worn
        if (grown <= 0.0) { continue; }
        let r = vec4<f32>(u01(hash2(ke, 1u, 0u)), u01(hash2(ke, 2u, 0u)), u01(hash2(ke, 3u, 0u)), u01(hash2(ke, 4u, 0u)));
        let r2 = vec3<f32>(u01(hash2(ke, 5u, 0u)), u01(hash2(ke, 6u, 0u)), u01(hash2(ke, 7u, 0u)));
        let g0 = b - floor(b);
        let g = select(g0, 1.0 - g0, (n & 1) == 1);                                         // root to tip, half of them each way
        // the line of the wisp: a slant that grows, a bow and an S
        let swing = min(0.06 + 0.6 * r.y * r.y, 1.6 * hw0 + 0.35) / hw0;
        let slant = 2.0 * r.z - 1.0;
        let bow = 1.6 * (r.w - 0.5);
        let ess = 1.6 * (r2.x - 0.5);
        let y = 1.6 * (r.x - 0.5) + swing * (slant * g * (0.3 + 0.7 * g) + bow * 2.0 * g * (1.0 - g) + ess * 3.0 * g * (1.0 - g) * (1.0 - 2.0 * g));
        let slope = swing * (slant * (0.3 + 1.4 * g) + bow * 2.0 * (1.0 - 2.0 * g) + ess * 3.0 * (1.0 - 6.0 * g + 6.0 * g * g)) * hw0 * f32(cells) / f32(c);
        let steep = sqrt(1.0 + slope * slope);
        let off = (q - y) * hw0 / steep;
        let spread = grain * (0.6 + 5.0 * r2.y * g * g);
        if (abs(off) > spread + 4.0 * grain + 0.8 * texel) { continue; }
        let there = fr_smooth(0.0, 0.08, g) * fr_smooth(1.0, 0.75, g);
        let run = 4.0 * (g * f32(c) / f32(cells) * steep + select(1.0, -1.0, (n & 1) == 1) * off * slope);      // length along the hair
        var best = 0.0;
        var both = 0.0;
        for (var m = 0; m < 3; m++) {
            let u = f32(m) - 1.0;
            let kink = 2.2 * fr_perlin(ke + 10u * u32(m), vec2<f32>(run, 0.37), vec2<i32>(8192, 4)) + 0.7 * fr_perlin(ke + 10u * u32(m) + 1u, vec2<f32>(3.7 * run, 0.37), vec2<i32>(8192, 4));
            let half_ = grain * (0.28 + 0.22 * fract(r2.z * 7.0 + 0.4 * u)) * (1.0 - 0.5 * g);
            let e = (off - u * spread - grain * kink) / max(half_, 0.8 * texel);
            let ink = clamp(0.75 + 0.9 * fr_perlin(ke + 10u * u32(m) + 2u, vec2<f32>(1.7 * run, 0.61), vec2<i32>(8192, 4)), 0.1, 1.0) * select(0.7, 1.0, m == 1);
            let hair = max(1.0 - e * e, 0.0) * min(half_ / (0.8 * texel), 1.0) * ink;
            best = max(best, hair);
            both += hair;
        }
        best = mix(best, min(both, 1.0), 1.0 - fine);                                       // in one texel they add up
        let haze = off / (spread + 1.5 * grain);
        let cover = grown * there * max(best, 0.14 * max(1.0 - haze * haze, 0.0));
        clear *= 1.0 - cover;
        tone += cover * cover * (0.15 + 0.85 * r2.z);
        sum += cover * cover;
    }
    // down: everywhere on the thread, thinning out beside it
    let near = exp(-2.2 * max(abs(q) - 0.8, 0.0));
    let f = f32(params.fibres) * 0.36;
    let rows = max(i32(round(0.22 * f / hw0)), 1);                                          // it lies mostly along the thread
    let down = weave_down(hash2(key, 3u, 26u), vec2<f32>(q * f, along * f32(rows)), vec2<i32>(4096, rows * c), 0.16 * near);
    let lint = params.hairs * near * mix(0.39 * near, down, fine) * (0.25 + 0.5 * fray);          // 0.39: its mean
    return Fibre(1.0 - clear * (1.0 - lint), (tone + 0.8 * lint * lint) / (sum + lint * lint));
}

// Thread `key` at distance d0 from its middle, at `along` (thread spacings along it) of c. swell: change of its width at this place.
fn weave_yarn(key: u32, d0: f32, along: f32, hw0: f32, c: i32, k: f32, swell: f32, W: f32) -> Yarn {
    let m = min(k, 1.0);
    let line = vec2<f32>(along / f32(c), 0.37);
    let slow = fr_noise(hash_seed(key, 3u), line, max(c / 8, 1), 5, 0.6, W);
    let fray = clamp(0.5 + 0.35 * (u01(hash2(key, 5u, 1u)) - 0.5) + 1.5 * fr_noise(hash_seed(key, 5u), line, max(c / 3, 1), 4, 0.6, W), 0.0, 1.0);
    let thick = 0.12 * m * (fray - 0.5) + 0.75 * k * slow + 1.6 * k * max(slow - 0.22, 0.0);                       // now and then a slub
    let d = d0 + k * (0.08 * (u01(hash2(key, 1u, 1u)) - 0.5) + 0.30 * fr_noise(hash_seed(key, 2u), line, max(c / 8, 1), 4, 0.5, W)
        + 0.20 * hw0 * fr_noise(hash_seed(key, 4u), line, c, 2, 0.5, W));
    let hw = hw0 * max(1.0 - 0.22 * m * u01(hash2(key, 2u, 1u)) + thick + m * swell, 0.3);
    let texels = 2.0 * hw0 * W / f32(c);                                                 // width of the thread
    // the bundle: hard twist in thin places, loose in the slubs
    let turns = i32(round(f32(c) * params.twist * 0.7 / max(6.2831853 * hw0, 0.3)));
    let phi = asin(clamp(d / hw, -1.0, 1.0)) / 6.2831853 + 0.12 * k * slow;
    let flank = sqrt(clamp(1.0 - d * d / (hw * hw), 0.0, 1.0));                          // fibres get narrower toward the sides
    let detail = clamp(texels / f32(params.fibres) * (0.35 + 0.65 * flank) - 0.8, 0.0, 1.0) * m;
    var f = Fibre(mix(FIBRE_H, FIBRE_MEAN, m), mix(0.5, FIBRE_TONE, m));
    var ply = 1.0;
    if (params.plies > 1) {
        let x = f32(params.plies) * (phi - along * f32(turns) / f32(c));
        let e = 2.0 * (x - floor(x)) - 1.0;
        ply = mix(0.8, sqrt(max(1.0 - e * e, 0.0)), clamp(texels / f32(3 * params.plies) - 1.0, 0.0, 1.0));
    }
    if (detail > 0.0) {
        let g = weave_bundle(key, phi, along, c, select(turns, -turns, params.plies > 1), line, W);
        f = Fibre(mix(f.h, g.h, detail), mix(f.tone, g.tone, detail));
    }
    // the grain: fine wobbly streaks along the thread, finer than its fibres
    let wob = 1.1 * fr_perlin(hash2(key, 6u, 1u), vec2<f32>(0.9 * d / hw0, 5.0 * along), vec2<i32>(4096, 5 * c));
    let grain = m * clamp(0.8 * texels / f32(params.fibres) - 0.6, 0.0, 1.0)
        * fr_perlin(hash2(key, 7u, 1u), vec2<f32>(0.62 * f32(params.fibres) * d / hw0 + wob, 2.0 * along), vec2<i32>(4096, 2 * c));
    // fibres stand out at the sides: the edge is no line. Crammed threads are pressed flat: a lens, not a circle
    let q = d / (hw * (1.0 + 0.30 * m * (f.h - FIBRE_H)));
    let round_ = pow(clamp(1.0 - q * q, 0.0, 1.0), 0.5 + 0.25 * m + 0.4 * m * clamp(2.0 * hw0 - 0.8, 0.0, 0.8));
    var o = Yarn(0.0, 0.5, 0.0, 0.5, 0.0, mix(0.5, clamp(fray + 0.7 * (FIBRE_H - f.h), 0.0, 1.0), m));
    let own = 0.30 * (u01(hash2(key, 4u, 1u)) - 0.5) + 0.35 * clamp(slow, -0.5, 0.5);
    o.z = round_ * (1.0 - 0.12 * m * u01(hash2(key, 3u, 1u))) * (1.0 - min(1.3 / f32(params.fibres), 0.3) * (0.4 + 1.2 * fray) * m * (1.0 - f.h)) * (1.0 - 0.35 * (1.0 - ply));
    o.tone = 0.5 + m * (own + (0.7 + 0.6 * fray) * (0.60 * (f.tone - 0.5) + 0.90 * (f.h - FIBRE_H)) + 0.75 * grain);                       // dark between the fibres
    if (params.hairs > 0.0 && abs(d0) < 1.0) {
        let g = weave_fuzz(key, d / hw0, along, c, hw0, fray, f32(c) / W);
        o.fuzz = g.h * m * fr_smooth(1.0, 0.8, abs(d0));
        o.fuzz_z = 0.55 * exp(-1.8 * max(abs(d) / hw - 0.75, 0.0));
        o.fuzz_tone = 0.5 + m * (own + 0.70 * (g.tone - 0.5) + 0.08);
    }
    return o;
}

struct Cloth {
    top: f32,       // height of the axis and half of the thread above it: decides which thread is seen
    z: f32,         // height
    on: f32,        // 1 = a thread running across is on top, turning to 0 over a hair of height
    tone: f32,
    hairs: f32,     // cover of loose fibres
    fray: f32,
    id: u32,
};

// How high thread a passes at the crossing (i, j): no two alike.
fn weave_level(s: u32, i: i32, j: i32, up: f32, side: u32, k: f32) -> f32 {
    return up + 0.45 * k * u01(hash2(hash2(s, u32(i), side), u32(j), 31u)) * (0.5 - up);
}

// The cloth at one point; W = samples across the tile.
fn weave_at(s: u32, k: f32, XY: vec2<f32>, W: f32) -> Cloth {
    let c = params.count;                    // threads running down
    let r = params.rows;                     // threads running across
    let X = XY.x;
    let Y = XY.y;
    let x0 = floor(X);
    let y0 = floor(Y);
    // the two nearest threads each way: crammed ones (width over 1) push over their neighbours
    var o = Cloth(0.0, 0.0, 0.0, 0.5, 0.0, 0.5, 0u);
    let whole = 0.5 * min(k, 1.0);                             // a thread hides the one below it over all of its width
    var high = vec2<f32>(0.0);                                 // of the threads across, of those down
    var crown = 0.01;
    var stands: array<f32, 4>;
    var loose: array<vec4<f32>, 4>;                            // of each thread: cover, height of the thread, tone, 1 = across
    let stand = sqrt(vec2<f32>(params.width, params.across_width) / max(params.width, params.across_width));      // the thicker threads stand higher
    for (var a = 0; a < 2; a++) {                              // running across
        let j = wrap_coord(i32(y0) + a, r);
        let i0 = wrap_coord(i32(x0), c);
        let i1 = wrap_coord(i0 + 1, c);
        var on = vec2<f32>(1.0 - weave_up(i0, j), 1.0 - weave_up(i1, j));
        if (params.shrunk > 0.0) { on *= 1.0 - 0.4 * params.shrunk; }          // they lie deeper between the bowed ones
        let from_ = weave_level(s, i0, j, on.x, 1u, k);
        let to = weave_level(s, i1, j, on.y, 1u, k);
        let lift = weave_path(from_, to, X - x0, min(0.36 * params.width, 0.36) * min(k, 1.0));
        // it swells where it lies on top and is squeezed where it dips between its neighbours
        let swell = 0.55 * min(params.width, 1.0) * (weave_path(from_, to, X - x0, 0.0) - 0.5);
        var y = Yarn(weave_cs(Y - y0 - f32(a), 0.5 * params.across_width), 0.5, 0.0, 0.5, 0.0, 0.5);
        if (k > 0.0) { y = weave_yarn(hash2(s, u32(j), 11u), Y - y0 - f32(a), X, 0.5 * params.across_width, c, k, swell, W); }
        let level = 0.5 + 0.5 * lift;
        let z = min(y.z * level * stand.y, 1.0);
        let top = level * select(0.0, whole + (1.0 - whole) * y.z, y.z > 0.0);
        stands[a] = y.fuzz_z * level * stand.y;
        loose[a] = vec4<f32>(y.fuzz, level, y.fuzz_tone, 1.0);
        high.x = max(high.x, z);
        if (y.z > 0.0) { crown = max(crown, level * stand.y); }
        if (top > o.top) { o = Cloth(top, z, 1.0, y.tone, 0.0, y.fray, u32(1 + j)); }
    }
    let across = o.top;
    var down = 0.0;
    for (var a = 0; a < 2; a++) {                              // running down
        let i = wrap_coord(i32(x0) + a, c);
        let j0 = wrap_coord(i32(y0), r);
        let j1 = wrap_coord(j0 + 1, r);
        var d = X - x0 - f32(a);
        var on = vec2<f32>(weave_up(i, j0), weave_up(i, j1));
        var clear = min(0.36 * params.across_width, 0.36) * min(k, 1.0);
        if (params.shrunk > 0.0) {                             // a branch, so that cloth off the loom keeps every bit
            let ends = vec2<f32>(weave_float(i, j0), weave_float(i, j1));
            on *= 1.0 - 0.45 * params.shrunk * ends * ends;
            d -= -0.32 * params.shrunk * weave_climb(i) * mix(ends.x, ends.y, Y - y0);
            clear *= 1.0 - 0.7 * params.shrunk;
        }
        let from_ = weave_level(s, i, j0, on.x, 2u, k);
        let to = weave_level(s, i, j1, on.y, 2u, k);
        let lift = weave_path(from_, to, Y - y0, clear);
        let swell = 0.55 * min(params.across_width, 1.0) * (weave_path(from_, to, Y - y0, 0.0) - 0.5);
        var y = Yarn(weave_cs(d, 0.5 * params.width), 0.5, 0.0, 0.5, 0.0, 0.5);
        if (k > 0.0) { y = weave_yarn(hash2(s, u32(i), 12u), d, Y, 0.5 * params.width, r, k, swell, W); }
        let level = 0.5 + 0.5 * lift;
        let z = min(y.z * level * stand.x, 1.0);
        let top = level * select(0.0, whole + (1.0 - whole) * y.z, y.z > 0.0);
        stands[2 + a] = y.fuzz_z * level * stand.x;
        loose[2 + a] = vec4<f32>(y.fuzz, level, y.fuzz_tone, 0.0);
        down = max(down, top);
        high.y = max(high.y, z);
        if (y.z > 0.0) { crown = max(crown, level * stand.x); }
        if (top > o.top) { o = Cloth(top, z, 0.0, y.tone, 0.0, y.fray, u32(1 + r + i)); }
    }
    o.on = fr_smooth(-HAIR, HAIR, across - down) * min(across / HAIR, 1.0);
    // the upper thread rests on the lower one: its round back rises from there, not from the ground
    o.z = mix(max(high.x, high.y), high.x + high.y - high.x * high.y / crown, min(k, 1.0));
    // loose fibres lie over the threads next to their own, unless those stand higher
    let under = o.top;
    let ground = o.z;
    for (var a = 0; a < 4; a++) {
        let cover = loose[a].x * fr_smooth(-0.15, 0.10, loose[a].y - under);
        o.z = max(o.z, min(mix(ground, max(ground + 1.0 / f32(params.fibres), stands[a]), cover), 1.0));
        o.on = mix(o.on, loose[a].w, cover);
        o.tone = mix(o.tone, loose[a].z, cover);
        o.hairs = max(o.hairs, cover);
        o.fray = max(o.fray, cover);
    }
    return o;
}

const STRANDS: i32 = 9;          // hairs that may start in one square of the cloth
const BITS: i32 = 4;             // arcs a hair is drawn with, each going on in the direction of the last

// Stray hairs: fibres that leave a thread and curl over the cloth. 0..1.
fn weave_hairs(XY: vec2<f32>, s: u32, W: f32) -> f32 {
    let size = vec2<i32>(params.count, params.rows);
    let square = f32(params.count) / f32(params.rows);         // rows of threads per column: a hair is measured in columns
    let texel = f32(params.count) / W;
    let reach = min(1.0, square);
    let at = floor(XY);
    var best = 0.0;
    let kinks = vec2<i32>(4, max(i32(round(4.0 / square)), 1)) * size;                  // nothing in a yarn is a clean curve
    let ku = XY / vec2<f32>(size) * vec2<f32>(kinks);
    let bent = 0.08 * vec2<f32>(fr_perlin(s + 51u, ku, kinks), fr_perlin(s + 52u, ku, kinks)) + 0.012 * vec2<f32>(fr_perlin(s + 53u, 4.0 * ku, 4 * kinks), fr_perlin(s + 54u, 4.0 * ku, 4 * kinks));
    let faint = 0.65 + 0.7 * fr_perlin(s + 55u, 2.0 * ku, 2 * kinks);
    for (var b = -1; b < 2; b++) {
        for (var a = -1; a < 2; a++) {
            let cell = at + vec2<f32>(f32(a), f32(b));
            let ck = hash2(hash2(s, u32(wrap_coord(i32(cell.x), size.x)), 41u), u32(wrap_coord(i32(cell.y), size.y)), 42u);
            for (var n = 0; n < STRANDS; n++) {
                let hk = hash2(ck, u32(n), 43u);
                if (u01(hk) > params.hairs) { continue; }
                let r = vec4<f32>(u01(hash2(hk, 1u, 0u)), u01(hash2(hk, 2u, 0u)), u01(hash2(hk, 3u, 0u)), u01(hash2(hk, 4u, 0u)));
                let r2 = vec3<f32>(u01(hash2(hk, 5u, 0u)), u01(hash2(hk, 6u, 0u)), u01(hash2(hk, 7u, 0u)));
                let down = (n & 1) == 1;
                // from the side of a thread, at a slant to it, then curling
                let start = select(vec2<f32>(r.x, 0.3 * params.across_width * (2.0 * r.y - 1.0)), vec2<f32>(0.3 * params.width * (2.0 * r.y - 1.0), r.x), down);
                var turn = select(0.0, 1.5707963, down) + select(0.0, 3.1415927, r2.x > 0.5) + 1.8 * (r.z - 0.5);
                let bend = 5.0 * (r2.y - 0.5) / reach;
                let size_ = (0.35 + 0.65 * r.w) * reach * 1.6 / f32(BITS);                    // length of one arc
                var p = (XY - cell - start) * vec2<f32>(1.0, square) + bent * reach;
                let far = length(p);
                if (far > reach) { continue; }
                var near = 9.0;
                var where_ = 0.0;                                                            // along the hair, 0..1
                for (var e = 0; e < BITS; e++) {
                    let arc = bend + 7.0 / reach * (u01(hash2(hk, u32(10 + e), 0u)) - 0.5);        // its curvature
                    let k = select(arc, 0.02, abs(arc) < 0.02);
                    let cs = vec2<f32>(cos(turn), sin(turn));
                    let q = vec2<f32>(dot(p, cs), cs.x * p.y - cs.y * p.x);                          // along the start of the arc, and to its left
                    let ang = atan2(q.x, (1.0 / k - q.y) * sign(k));                                 // where on the circle
                    let t = clamp(ang / (abs(k) * size_), 0.0, 1.0);
                    let on = vec2<f32>(sin(k * size_ * t), 1.0 - cos(k * size_ * t)) / k;
                    let gap = length(q - on);
                    if (gap < near) { near = gap; where_ = (f32(e) + t) / f32(BITS); }
                    let end = vec2<f32>(sin(k * size_), 1.0 - cos(k * size_)) / k;
                    p -= vec2<f32>(cs.x * end.x - cs.y * end.y, cs.y * end.x + cs.x * end.y);
                    turn += k * size_;
                }
                // it splits toward its end: two finer ones beside it, drifting off
                let wide = max(params.width / f32(params.fibres) * (0.3 + 0.4 * r2.z) * (1.0 - 0.6 * where_), 1e-4);
                let split = 3.5 * wide * r2.y * where_ * where_;
                let e = min(near, 1.4 * abs(near - split)) / max(wide, 0.7 * texel);
                let seen = wide + min(split, 1.4 * wide) * clamp(1.0 - wide / texel, 0.0, 1.0);          // the split ends add up in one texel
                let cover = max(1.0 - e * e, 0.0) * min(seen / (0.7 * texel), 1.0) * clamp(faint, 0.25, 1.0);
                best = max(best, cover * (0.45 + 0.55 * r2.z) * clamp(5.0 * (1.0 - far / reach), 0.0, 1.0));
            }
        }
    }
    return best;
}

@compute @workgroup_size(8, 8)
fn main(@builtin(global_invocation_id) gid: vec3<u32>) {
    if (gid.x >= ctx.size.x || gid.y >= ctx.size.y) { return; }
    let s = hash_seed(ctx.seed, params.seed);
    let n = params.samples;                  // per texel and axis: threads finer than a few texels show their mean, not stripes
    let W = f32(ctx.size.x) * f32(n);
    let k = 2.0 * params.rough;
    var z = 0.0;
    var on = 0.0;
    var tone = 0.0;
    var hairs = 0.0;
    var fray = 0.0;
    var id = 0u;
    for (var b = 0; b < n; b++) {
        for (var a = 0; a < n; a++) {
            let uv = (vec2<f32>(gid.xy) + (vec2<f32>(f32(a), f32(b)) + 0.5) / f32(n)) / vec2<f32>(ctx.size);
            var XY = uv * vec2<f32>(f32(params.count), f32(params.rows));
            if (k > 0.0) {                   // the cloth is pulled about: whole groups of threads lean
                XY.x += 0.7 * k * fr_noise(hash_seed(s, 1u), uv, max(params.count / 16, 1), 5, 0.5, W);
                XY.y += 0.7 * k * f32(params.rows) / f32(params.count) * fr_noise(hash_seed(s, 2u), uv, max(params.count / 16, 1), 5, 0.5, W);
            }
            let o = weave_at(s, k, XY, W);
            z += o.z;
            on += o.on;
            tone += o.tone;
            fray += o.fray;
            if (params.hairs > 0.0 && k > 0.0) { hairs += max(o.hairs, weave_hairs(XY, s, W)); }
            if (a == n / 2 && b == n / 2) { id = o.id; }
        }
    }
    let p = vec2<i32>(gid.xy);
    let nn = f32(n * n);
    textureStore(out_height, p, gray4(z / nn));
    textureStore(out_id, p, vec4<u32>(id, 0u, 0u, 0u));
    textureStore(out_across, p, gray4(on / nn));
    textureStore(out_tone, p, gray4(clamp(tone / nn, 0.0, 1.0)));
    textureStore(out_hairs, p, gray4(hairs / nn));
    textureStore(out_fray, p, gray4(clamp(fray / nn, 0.0, 1.0)));
}
