# Third-party notices

Patina is under the Apache License 2.0 (`LICENSE`). These parts come from others, or have a licence of their own.

## Shape formulas by Inigo Quilez (MIT)

The signed distance formulas for polygons, stars, ellipses and rhombuses follow Inigo Quilez, https://iquilezles.org/articles/distfunctions2d/.
Used in `patina/tex/wgsl/shape/shape.wgsl`, `patina/tex/wgsl/lib/pattern.wgsl`, `patina/tex/wgsl/pattern/scatter.wgsl` and their Python
counterparts in `patina/tex/reference/`.

```
The MIT License
Copyright © Inigo Quilez

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY
CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

## Methods from papers (own code)

The pictures by rays (`patina/mesh/bvh.py`, `patina/mesh/bvh.wgsl`, `patina/model/trace.wgsl`, `patina/model/denoise.wgsl`) are Patina's own code after published methods: Wald 2007 (binned surface
area trees), Ylitie, Karras and Laine 2017 (compressed wide trees), Laine and Karras 2011 and Burley 2020 (scrambled Sobol points and the constants of their hash), O'Neill 2014 (PCG random numbers), Duff et
al. 2017 (a basis round a normal), Dammertz et al. 2010 and Schied et al. 2017 (smoothing along edges).

## Blender worker (GPL-3.0-or-later)

The scripts in `patina/mesh/blender_worker/` run inside Blender and use its Python interface. They are Patina's own work under the GPL 3.0 or
later; see `patina/mesh/blender_worker/LICENSE`. Patina talks to them as a separate program.

## manifold3d (Apache-2.0)

`fuse` and `carve` (`patina/shape/fuse.py`) use Manifold, https://github.com/elalish/manifold, by Emmett Lalish and others, under the Apache License 2.0. It is
installed as the Python package `manifold3d`; no part of it is in this repository.

## MaterialX, sheen fits (Apache-2.0)

The fuzz of the preview's surface model (`op_fuzz_albedo` and `op_fuzz_ltc` in `patina/preview/openpbr.wgsl`, the same in `openpbr.py`) uses the fitted formulas of
`mx_microfacet_sheen.glsl` of MaterialX, https://github.com/AcademySoftwareFoundation/MaterialX, Copyright Contributors to the MaterialX Project, Apache License 2.0. They follow
Tizian Zeltner, Brent Burley and Matt Jen-Yuan Chiang, "Practical Multiple-Scattering Sheen Using Linearly Transformed Cosines", 2022.

## Downloaded separately

Blender, bc7enc_rdo, meshoptimizer (MIT, Arseny Kapoulkine) and the Python packages in `pyproject.toml` are not part of this repository. They come from their own projects and keep
their own licences.
