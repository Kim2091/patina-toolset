"""Diagnostics: the record, the stable code table, sorting, text and JSON forms.

Shape and code ranges follow docs/internals.md section 8. Codes are stable: a retired code is
never reused. Every code has an entry in ``CODES``; ``docs/diagnostics.md`` is generated from it
(``python -m patina.core.diagnostics > docs/diagnostics.md``) and a test keeps the two in sync.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Iterable

Span = tuple[int, int, int, int]  # line, col, end_line, end_col; 1-based, code points

SEVERITY = {"E": "error", "W": "warning", "I": "info"}

# code -> (title, longer explanation for the docs page)
CODES: dict[str, tuple[str, str]] = {
    # E1xx syntax and whitelist
    "E100": ("parse error", "The recipe is not valid Python syntax. The message is Python's own."),
    "E101": (
        "forbidden construct",
        "In a recipe (`.pat`): classes, lambdas, `try`, `with`, imports other than `math` and `random`, and a line that "
        "does nothing. In an asset recipe (`.asset`) also loops, conditionals, comparisons, lists made in a loop, `+=` and "
        "`**`: there it stays with assignments and calls. The hint names what to use instead.",
    ),
    "E102": (
        "forbidden attribute access",
        "Attribute access is only for named outputs (`panels.height`), stack channels "
        "(`below.height`) and method chains (`x.levels(0.2, 0.8)`). Attributes on numbers, strings, "
        "lists, macros and names starting with an underscore are not allowed.",
    ),
    "E103": (
        "bad def",
        "A `def` ends with a `return`. No `*args`/`**kwargs`, no nested `def`, no decorators but `@pixel` and `@helper` "
        "(functions for every pixel, docs/language.md); in those the message says which line cannot be translated.",
    ),
    "E104": (
        "reserved name",
        "Names with double underscores and Python built-ins that could run code (`eval`, `exec`, "
        "`open`, `__import__`, ...) cannot be used or assigned.",
    ),
    "E105": (
        "bad assignment",
        "The name is a word of the language (`below`, `use`), or `seed` is set to something other than a whole "
        "number or inside a `def`. Names of nodes are free: after `erode = ...`, `x.erode(...)` still calls the node.",
    ),
    "E106": (
        "unpacking mismatch",
        "`a, b = ...` needs a tuple or list literal with the same number of items on the right.",
    ),
    "E107": (
        "use(...) cannot take the file",
        "`use(\"original.measured.pat\")` takes over the names set in another .pat file of the recipe's own folder: the tables patina measure "
        "writes. The file must exist there and may only set names and hold defs.",
    ),
    # E2xx names, types, values
    "E201": ("unknown name", "No node, macro or variable has this name. The hint suggests close matches."),
    "E202": ("unknown parameter", "The node or macro has no parameter with this name; also an MCP tool called with an argument it does not take (the hint lists the ones it does)."),
    "E203": ("missing input", "A required field input or macro argument was not given."),
    "E204": (
        "type mismatch",
        "A value of the wrong type was given: Gray where Color is expected (or the reverse), a field "
        "where a number is expected, a string where a field is expected, and so on.",
    ),
    "E205": (
        "value out of range",
        "A number is outside the parameter's declared range, a choice is not one of the allowed "
        "names, a colour string is not `#rrggbb`, a constant mask is outside 0 to 1, or values that are "
        "each in range ask for too much together (`scratches` with `count * bundle_size` above 40000). "
        "With `material(tile_size=)` a length out of range also shows its real size and the allowed range "
        "in mm, and a noise frequency over its cap the cell size; an fbm frequency over 64 says how to get "
        "finer noise (octaves, value_noise, a second finer noise).",
    ),
    "E206": (
        "not a whole number",
        "Integer parameters (frequencies, counts, seeds) need whole numbers, so patterns wrap.",
    ),
    "E207": (
        "below outside a layer",
        "`below` is the material stack under the current layer. It can only be read by a value that "
        "ends up inside a `layer(...)` of a `material(...)`.",
    ),
    "E208": (
        "bad mask_of/alpha_of",
        "`mask_of(\"name\")` and `alpha_of(\"name\")` read an earlier layer of the same material. "
        "The name must belong to a layer that comes before the current one.",
    ),
    "E209": (
        "missing material",
        "This command needs a `material(...)` call (or an explicit `--output NAME`), and the recipe has none.",
    ),
    "E210": ("NaN or infinity", "A literal or a constant expression is NaN or infinite (for example `1 / 0`)."),
    "E211": ("unknown output", "The node has no output with this name. The hint lists its outputs."),
    "E212": (
        "node not available yet",
        "The language knows this node, but the registry of this patina version does not provide it "
        "yet.",
    ),
    "E213": (
        "bad arguments",
        "Too many positional arguments, or the same argument given twice.",
    ),
    "E214": (
        "misplaced material construct",
        "`material(...)` appears more than once or is used as a value; `layer(...)` is used outside "
        "`material(layers=[...])`; a height mode is used as a field or in arithmetic (a height mode can be "
        "named, `flush = replace(level=0.5, scale=0)`, and passed as `layer(..., height=flush)`).",
    ),
    "E215": ("recursive def", "A `def` calls itself, directly or through another `def`."),
    "E216": (
        "IR does not match the registry",
        "An IR document (from `patina compile` or a `.json` file) names a node type this patina "
        "version does not have, a node version other than the registered one, an unsupported "
        "`patina_ir` version, a duplicate node id, or a reference to a missing or later node. "
        "Recompile the recipe with this patina version.",
    ),
    "E217": (
        "recipe too large",
        "The recipe is over a compile limit: more than 128 KiB of text, more than 10 000 nodes or "
        "`def` calls after expansion, or an expression nested too deeply. The evaluator also refuses "
        "IR documents with more than 10 000 nodes. A `def` that calls another `def` twice doubles at "
        "each level; save shared results in a name instead.",
    ),
    "E218": (
        "scan set not found",
        "`scan(\"Name\")` names no set under the scan root (`$PATINA_SCAN_ROOT`, `--scan-root`, default "
        "`reference/quixel`), or the root itself is missing. The hint gives the closest set names; "
        "`patina describe scan` lists every set with its size.",
    ),
    "E219": (
        "scan name refused",
        "A scan name is a plain folder name under the scan root. Absolute paths, `/` or `\\`, `..`, and "
        "sets or files whose real path (links followed) leaves the root are refused, so a recipe can "
        "only read scan sets, never other files.",
    ),
    "E220": (
        "scan set unusable",
        "The set misses a map (`albedo.png`, `roughness.png`, `normal.png`, `displacement.png`, "
        "`ao.png`) or its `asset.json` (the Megascans metadata with `scanArea` and `height`), a file "
        "cannot be read, the maps differ in size, or `height.json` has no usable `depth_m`. `scripts/import_megascans.py` writes complete sets.",
    ),
    # W2xx texture statistics (render time)
    "W205": (
        "value adjusted",
        "A number is outside the parameter's range, or not whole where only whole numbers work. The nearest value that works is used, the "
        "message names it, and the recipe renders. Look whether the picture is what you meant: a size far out of range is often a mix-up of "
        "units (sizes are shares of the tile width; `patina units` turns millimetres into them).",
    ),
    "W208": (
        "tool has a successor",
        "The recipe uses a tool that a better one has replaced. It still renders as before in this version and is taken out in the next one. The hint says what to "
        "use instead.",
    ),
    "W210": (
        "layer covers almost nothing",
        "A layer's final coverage (its mask times opacity, and for height_max, height_min and "
        "height_blend also the height comparison) is under 0.5 % of the tile, so it barely shows. "
        "The hint names the likely cause, measured with one extra evaluation: a factor of the mask that "
        "is 0 (with the input of a threshold/smoothstep/levels that never reaches its edge), a "
        "`scratches` or `scatter` stroke under one texel at the render size, or for height_max/"
        "height_min/height_blend the height below against `level + scale * p`, with a level that would "
        "show the layer (written with `scale=0` when the surface sets no height, since `p` is then 1), or, "
        "when the layer's height already wins the comparison on most of the mask, that the mask and not the "
        "height is the cause. A layer meant to be small is marked `layer(..., small=True)`; it then gets "
        "W210 only when it covers nothing at all. The same code reports a layer whose mask is `1 - x` (or "
        "`invert(x)`) with holes `x` under 0.5 % of the tile (paint with `1 - chips`, the chips nearly empty): "
        "the layer is nearly whole and what should show through its holes barely does; the hint then "
        "explains the holes `x` the same way. `small=True` silences that one too.",
    ),
    "W212": (
        "layer hidden by later layers",
        "A layer covers part of the tile, but layers above it overwrite every channel it sets almost "
        "everywhere it shows: under 0.5 % of the tile stays visible and at least 60 % of the layer is "
        "overwritten. Lower the later layer's mask or opacity, or remove the hidden layer. `add` and "
        "`subtract` above it do not hide its height. A small layer that is mostly visible but hard to see "
        "is not hidden: that is W213 (too faint).",
    ),
    "W213": (
        "layer too faint to see",
        "A layer shows (it is not hidden), but where it shows it changes the albedo by less than about "
        "10/255 in sRGB and the roughness by less than 0.08 (95th percentile over the texels it touches), and "
        "it sets no relief: its mask is weak (a soft mask or a low opacity) or its colour is close to the "
        "colour under it. Measured with one extra evaluation, only for small layers (visible on under 0.5 % "
        "of the tile: scuffs, stains, marks; large subtle films are usually meant). The hint gives the mask's strength and the typical colours of "
        "the layer and of what is under it. Raise the mask (`levels`, a larger factor) or the opacity, or pick "
        "a colour further from the one below; a roughness-only layer needs a roughness difference of 0.1 or "
        "more to read in raking light.",
    ),
    "W214": (
        "layer's colour hidden by a later layer",
        "A layer that sets a colour covers at least 1 % of the tile, but its colour is on top on under 1 % of "
        "its coverage (and under 0.1 % of the tile): a later layer that replaces the colour (normal blend) "
        "covers it wherever it shows. W212 misses this when the layer's `add`/`subtract` height still shows "
        "(a primer coat under paint). The message names the later layer; when both masks are `1 - holes` and "
        "this layer has the dilated holes, the hint says to swap them (the layer under shows as a ring only "
        "where the layer above has the bigger holes).",
    ),
    "W230": (
        "height is flat",
        "The base or a layer sets a height, but the final height is the same everywhere, so the normal "
        "map is flat and ao is 1. Give a surface a height profile, or use add()/subtract() with a mask "
        "that varies.",
    ),
    # W2xx texture statistics (render time; the preview's sheet and the node-warning hook)
    "W220": (
        "clipped channel",
        "A material channel sits at exactly 0 or 1 over a large part of the surface: albedo clipped to "
        "pure black or white on more than 25% of the texels, or roughness stuck at 0 or 1 on more than "
        "half. The detail that was there is lost. Keep the values inside the range (levels "
        "`out_lo`/`out_hi`, darker or lighter ramp stops).",
    ),
    "W231": (
        "height outside height_range",
        "`material(height_range=(lo, hi))` fixes the height normalisation, but the material's height "
        "goes below `lo` or above `hi`; those parts are clipped flat in the exported height map. Widen "
        "the range, or leave it out to normalise to the height's own range.",
    ),
    "W232": (
        "height flattened at one end",
        "The final height is within 2% of its top (or bottom) on more than half of the tile, and a "
        "`smoothstep`, `levels`, `clamp` or `curve` on a surface's height (the base's or a layer's) sits at "
        "its end there: it clipped the shape flat, so the relief is lost (a weave's over/under, a rounded "
        "profile). Widen the clamp's input range, or shape the height with `levels(gamma=...)` or `curve(...)`, "
        "which keep it. Plateaus that come from the pattern itself (tile tops, flat paint) are not reported.",
    ),
    "W233": (
        "layer pushed far from the height under it by its scale term",
        "A `replace`, `height_max`, `height_min` or `height_blend` layer has a flat own height "
        "(`level + scale * p`) that ends far above everything under it on the tile (or below it): at least "
        "0.25 raw height units and a quarter of that height range outside it, while its `level` alone would "
        "not be. `p` is the layer surface's height, or 1 when the surface sets none, so `replace(level=0.5)` "
        "is 1.5 and `height_max(level=0.82)` on a surface of height 0.82 is 1.64: the level is counted twice. "
        "Write `scale=0` for a flat level. A flat level written on purpose (`scale=0`) is never reported, "
        "however high: a thick coat over brick is `replace(level=<above the brick>, scale=0)`, filled seams "
        "are `height_max(level=<just under the faces>, scale=0)`, flush pieces `keep()` or "
        "`replace(level=<height below>, scale=0)`. The hint gives the heights and these modes.",
    ),
    "W234": (
        "add or subtract scaled down by a low surface height",
        "An `add(thickness=t)` or `subtract(depth=d)` layer changes the height by `m * t * p` (or `m * d * p`), "
        "`p` the layer surface's own height. When `p` stays well under 1 where the mask is on (all of it under "
        "0.5), the height moves far less than the number written: `subtract(depth=0.7)` on a surface of height "
        "`0.4 * noise` lowers it by about 0.14. The message gives the real change in raw units (and in mm with "
        "`tile_size`); the hint the fix: stretch the surface height to reach about 1 (`levels`, `auto_levels`), or "
        "the thickness or depth that gives the change meant. A surface height used as a shape that reaches 1 "
        "somewhere (a gouge, scratches, with no mask) is not reported, nor a surface without a height (p = 1).",
    ),
    "W235": (
        "filled joints as deep as they are wide",
        "With `tile_size` given, the joints of a `tiles` pattern that shapes the height, filled by a "
        "`height_max`/`replace`/`height_blend` layer (grout, mortar), sit at least 0.9 times their width below the "
        "faces (median heights of the joints and of the faces, times `relief`): in raking light and AO such joints "
        "read as black lines. The message gives depth and width in mm; the hint the raw heights, a fill level for "
        "a joint about 40 % of its width deep, and the relief in mm per raw unit. Open gaps (no fill layer: setts "
        "in sand, panel grooves) are not reported; a recessed joint meant to look dark can ignore it.",
    ),
    "W236": (
        "a layer's height is ignored",
        "The layer's surface sets a height, but the layer has no `height=`, so the default `keep()` applies: only "
        "colour, roughness and metallic change, and the layer looks painted on however thick it is meant to be. Mortar, "
        "mud, snow, moss and thick paint lie on the surface: `height_max(level=0, follow=0.03, fillet=0.05)` lets the "
        "higher of the two surfaces show, so low pieces get covered and high ones stand clear; `add(thickness=...)` is "
        "an even coat. For a stain, write `height=keep()` or leave the height out of its surface.",
    ),
    "W240": (
        "metallic in between",
        "Metallic is between 0.1 and 0.9 on more than 20% of the surface. Real surfaces are metal (1) or "
        "not (0); in-between values only belong on thin transitions. Blend a metal and a non-metal "
        "surface with a mask instead.",
    ),
    "W250": (
        "implausible albedo",
        "More than 10% of the non-metal area has an albedo darker than charcoal or brighter than snow "
        "(linear luminance outside about 0.012 to 0.9, sRGB 30 to 240), or more than 10% of the metal "
        "area (metallic 0.9 or more) is darker than about sRGB 120. Lighting will look wrong in the game. "
        "The message says how much is too dark and how much too bright; the hint names the layers on top "
        "where it happens (the base if none) with their typical colour, and for metal, layers that set "
        "no metallic (so the metal below stays metallic under them). Weathered copper, bronze and brass: "
        "the brown (cuprite) and green (verdigris) are oxide films, not metal, so author them as a "
        "non-metal layer (metallic 0, the film's own dark brown or green) over bright metal (copper "
        "about sRGB (250, 208, 192) at metallic 1); only fresh or polished spots stay metal. A dark brown "
        "at metallic 1 is what W250 reports: no bare metal is that dark.",
    ),
    "W251": (
        "multiply layer darkens to near black",
        "A `blend_albedo=\"multiply\"` layer multiplies the albedo under it by less than 0.2 on more than 2% "
        "of the tile. Hex colours are sRGB but the multiply factor is the linear value, so dark hex colours "
        "multiply by far less than they read: `#4a4643` is about 0.06, `#808080` 0.22. Light tints (factors "
        "0.6 to 0.8, `#cbcbcb` to `#e7e7e7`) are the usual damp, stain and dirt-film values. A stain meant to be "
        "that dark is a normal blend of its colour at partial opacity (`opacity=0.3` to `0.6`); a colour turning "
        "grey (damp on green paint) is a normal blend of grey at partial opacity, since multiply cannot remove a "
        "hue. The hint gives the linear factor, the hex that multiplies by the number the original hex shows, and "
        "the opacity route.",
    ),
    "W252": (
        "looks like plastic",
        "The roughness has the same value everywhere (its spread is under 0.0015; real surfaces have 0.006 and more) and the "
        "relief has no detail finer than 1/32 of the tile. Such a surface shines evenly like moulded plastic, whatever its "
        "colour. Let the things that change the colour (wear, dirt, damp, grain) change the roughness too, and add fine detail to "
        "the height. Reported from 256 px up. A mirror or a sheet of new plastic is meant to look so: then ignore it.",
    ),
    "W260": (
        "angle snapped to a tileable direction",
        "A node was given an angle and a cycle count (for example `waves(angle=30, cycles=10)`). Only "
        "integer wave vectors tile, so the direction was snapped to the nearest one; the message names "
        "it. Write that vector (`freq=(kx, ky)`) to get the same result without the warning.",
    ),
    # W2xx value warnings (compile time)
    "W270": (
        "same pattern twice",
        "Two generators with the same type, parameters and seed make exactly the same pattern, because "
        "every node's random stream comes from its own `seed=` and the recipe seed. Pass `seed=N` to one "
        "of them, or name the first one and reuse the name.",
    ),
    "W271": (
        "mask or weight leaves 0..1",
        "A layer mask, a `mix` weight `t` or a `blend` mask can go outside 0..1. A mask is clamped to "
        "0..1 by the stack, so the part above 1 is flat and a threshold, smoothstep or levels there "
        "changes nothing (a sum like `gap * (0.3 + 1.3 * patch)` is the usual cause); a `mix` weight "
        "outside 0..1 extrapolates past both values. `check` reports it from a static estimate of the "
        "range (the recipe's numbers and each node's declared range), only when that is more than 0.25 "
        "outside; a render measures the real values in the same evaluation and reports it when more than "
        "1% of the tile is outside, replacing the estimate. The hint names the expression where the "
        "value first leaves 0..1.",
    ),
    "W272": (
        "assigned but never used",
        "A top-level name is assigned, or a `def` is defined, and nothing in the recipe reads it. Often a "
        "leftover from an edit, or a typo in the name where it was meant to be used. Only recipes with "
        "`material(...)` are checked (a recipe of loose values is there to be inspected). Names starting with `_` "
        "are not reported (for values kept only to look at with `inspect` or `stats`).",
    ),
    "W273": (
        "threshold passed by its noise term alone",
        "A `threshold`, `smoothstep` or `levels` in a layer mask takes a sum, `main + noise` (noise added "
        "before the threshold to break up an edge), and the smaller terms alone cross its edge where the main "
        "term (the one with the largest range, added, not subtracted) is off: on more than 2% of the tile and at "
        "least a quarter of everywhere it is passed, after any product the threshold ends up in (a gate like "
        "`ring * near` counts). The mask then shows spots all over the tile, away from what it was built "
        "around. Measured in the same evaluation as the channels. Keep the noise under the edge away from the "
        "main term (a smaller factor, or centre it: `0.3 * (noise - 0.5)`), or gate the sum near the main term. "
        "The hint names the terms and what they add up to.",
    ),
    "W274": (
        "white noise shows as square blocks",
        "A `white_noise(cells=N)` is rendered with each cell 2 to 16 texels wide (render size over `cells`) "
        "and is read somewhere without a `blur` after it, so grain meant as fine speckle shows as hard square "
        "blocks (granite specks, sand, salt). Set `cells` to the render size for one value per texel, or follow "
        "it with `.blur(...)` of about half a cell for soft, larger grain (`value_noise(freq=N)` is the "
        "smooth form). Cells over 16 texels wide count as deliberate blocks (per-panel values, dithering) and "
        "are not reported. Render-time warning; the hint gives the numbers for this size.",
    ),
    "W275": (
        "remap range outside what its input reaches",
        "A `levels`, `smoothstep` or `threshold` that shapes a mask or a density (a layer mask, `density=`, "
        "`source`, `length_by`) has its range (or edge) where its input never goes: the "
        "input's maximum stays below the middle of the range (the output stays under about half: a "
        "nearly empty mask or density), or its minimum is at or above the top of the range (the "
        "output is its high value everywhere). Measured in the same evaluation as the channels, for up to 32 "
        "such nodes. The usual cause is an input that was already scaled down earlier (`a.levels(...) * 0.6 + "
        "b * 0.4` reaches only about 0.66), so every later cut starting at 0.3 is weak. The hint gives the "
        "input's real span; move the range into it, or stretch the input first (`.auto_levels()`). A constant "
        "input, a full-range curve (`levels(0, 1)`) and colour or height curves are not reported.",
    ),
    "W276": (
        "worley line under a texel",
        "A `threshold`, `smoothstep` or `levels` cuts a `worley(...).border` (or `.edge`, also after a `warp`) "
        "into a line narrower than about half a texel (0.45) at this render size. The line is where the input is under "
        "the cut's middle m: `border` is a distance to the outline on both sides, so the line is 2 m / scale "
        "of the tile wide (`edge` grows twice as fast: m / scale). `border.smoothstep(0, 0.06)` at scale 90 "
        "is 0.06 / 90 of the tile, 0.34 texel at 512 px: the line breaks into dots or disappears. Cut higher, "
        "use fewer cells, or render larger. Render-time warning from 512 px up (smaller previews are expected "
        "to lose fine lines), for cells at least 4 texels wide (smaller cells are grit); the hint gives the cut that makes a one-texel line at this size.",
    ),
    "W277": (
        "worley stretch rounds the cell count",
        "`worley(scale=s, stretch=k)` has s cells across and s / k, rounded to a whole number (at least 1), "
        "along the stretch, so it still tiles. When s is not a multiple of k the cells come out longer or "
        "shorter than asked (more than 10% off), and with only one or two cells along the stretch the repeat "
        "shows as a lattice in a tiled view (`scale=7, stretch=3` gives 2 rows, cells 3.5 times longer). "
        "`check` reports it; pick a scale that the stretch divides with at least 3 cells along (the hint "
        "suggests one).",
    ),
    "W278": (
        "tiles parity with an odd count",
        "`tiles(...).parity` is (column + row) mod 2. With an odd count along an "
        "axis that repeats, the last column and the first column of the next repeat get the same value, so the "
        "chessboard breaks there: one doubled column (or row) per repeat, seen only in the tiled view. `check` "
        "reports it. Use an even count on that axis (60 cm tiles on a 3 m tile: a 6 m tile with 10 tiles, or "
        "accept the doubled joint); a strip (`tile=\"x\"`) does not repeat down, so only the count across "
        "matters there.",
    ),
    "W280": (
        "normal map very steep",
        "More than 2% of the surface slopes more than about 73 degrees in the normal map. Usually the "
        "material's `relief` is too high for the height detail, or the height has hard steps. Lower "
        "`relief` or soften the steps (blur, bevel).",
    ),
    "W281": (
        "normals not unit length",
        "The normal channel has vectors whose length is off by more than 0.05. Normals made by "
        "`material(...)` are always unit length, so this is a patina bug; please report it.",
    ),
    "W290": (
        "scan shown above its resolution",
        "A `scan(...)` is rendered with more than 1.5 render texels per scan texel (render size over "
        "repeat times the set's pixels), so it is magnified and looks soft. Render smaller, raise "
        "`repeat`, or import the set at a higher resolution (`scripts/import_megascans.py --res 4096`).",
    ),
    "W291": (
        "scan stretched",
        "`scan(..., repeat=(x, y))` makes the tile a different number of metres wide than tall, so the "
        "scan is stretched (a 2 x 4 m set with repeat (1, 1)). Leave `repeat` out to keep the set's "
        "aspect, or give `tile=` in metres. Compile-time warning.",
    ),
    "W293": (
        "a wall's pattern runs on into an opening",
        "A `recess` sinks (or raises) the surface, and the bricks, stones or boards of the wall keep their joints in there, as if the "
        "wall were one deep block. What lies at another depth is another surface: give it a pattern of its own and join the two with the "
        "opening's mask: `mix(wall.height * 7, infill.height * 7 - 25 * w.depth, w.mask)`, `mix_id(wall.id, infill.id, w.mask)`. A plain "
        "back (boards, glass, darkness) is `mix(wall.height * 7, -25 * w.depth, w.mask)`. Checked by comparing the height inside the "
        "opening with the pattern; carved relief on one stone is the case to ignore it.",
    ),
    "W292": (
        "fewer plants than asked for",
        "`plants` grows at most 400000 leaves and stems per tile and stopped there, so fewer than `count` "
        "plants were grown (spread evenly, only sparser). Lower `count` or `fullness`, or raise `leaf`: "
        "tiny leaves on large plants are the costly case.",
    ),
    # E3xx atlas mode
    "E301": (
        "relief in an atlas material",
        "`material(wrap=False, relief=...)`: atlas heights are metres on the mesh, so there is no "
        "relief to scale them. Leave `relief` out; set heights in metres (`subtract(depth=0.0003)`).",
    ),
    "E302": (
        "atlas material without its mesh",
        "`wrap=False` (an atlas material) needs the mesh's atlas maps: it only renders from an asset "
        "recipe (`patina render FILE.asset`, `patina sheet FILE.asset --mode material`). In an asset, "
        "the material is always an atlas material: `wrap=True` there is this error too.",
    ),
    "E303": (
        "node not available in atlas materials",
        "The node only makes sense on a tiling square (`mirror`, `rotate90`, `repeat`, `offset`), or "
        "needs a tangent frame it does not have (`normal_from_height`: the atlas material's normal "
        "channel uses the mesh's frame). The hint says what to use instead.",
    ),
    "E304": (
        "triplanar source cannot be used",
        "The tiling recipe given to `triplanar(...)` is missing, or it does not compile to a "
        "material. Paths are relative to the asset recipe's folder. `check` / `check_asset` compile the "
        "tile and quote its first errors (recipe text without a folder is checked at the first render).",
    ),
    "W311": (
        "3D noise finer than the texels",
        "An `fbm3d` or `worley3d` in an atlas material whose largest feature (one cycle of the first octave, "
        "one cell) is under about 2 texels at the render size (4 for the thin crests of `mode=\"ridged\"` / "
        "`\"turbulence\"`) averages to a flat value: grain lines or speckle that cannot show. The message gives "
        "the feature in mm and texels at the atlas's texels per metre; the hint the atlas size from which it "
        "shows, or the largest `scale` for this size. Octaves finer than 2 texels are listed as notes by "
        "`stats` (they add nothing at that size).",
    ),
    "W310": (
        "2D generator in an atlas material",
        "A 2D pattern or noise (perlin, fbm, tiles, ...) laid over a mesh atlas follows the UV "
        "islands: it shows seams at every UV cut and its scale changes from island to island. Use "
        "`fbm3d(prop.position, ...)`, `worley3d(...)` or `triplanar(...)` for patterns that run "
        "continuously over the mesh.",
    ),
    "W320": (
        "island texel density off nominal",
        "A UV island of a mesh atlas has a texel density more than 20% above or below the atlas's "
        "nominal density, so texture detail looks larger or smaller there. Usually a stretched chart. "
        "Islands smaller than 64 texels are not checked: xatlas gives every chart a minimum size.",
    ),
    "W322": (
        "most of the picture is empty",
        "The UV islands of an atlas, or of a worn stuff of a shape, cover less than 35% of the picture, so the texture is much "
        "coarser than its size could give. 45 to 70% is usual. For a worn stuff only pictures of more than 1024 pixels are named. Many tiny pieces (screws, letters) need more room between "
        "them than they fill: give them a material of their own.",
    ),
    "W323": (
        "a pixel is larger than asked for",
        "A pixel of a worn stuff's picture covers at least 1.8 times the length that `pixel=` asked for, because its surface is too "
        "large for one picture of 4096 pixels. Grain and scratches finer than two pixels do not show. A stuff gets up to six pictures "
        "by itself, but a single piece is never divided. So this is either one very large piece (make it of several parts, as the real "
        "thing is) or a very large thing (ask for a larger pixel=, or give far apart components stuffs of their own).",
    ),
    "W324": (
        "two places share one spot of the picture",
        "UV islands of an atlas, or of a worn stuff of a shape, lie on top of each other, so two places of the surface get the same "
        "paint and one of them gets wear that belongs elsewhere. It is a fault of the unwrapping, not of your shape: please report it "
        "with the file. Until then, give one of the two parts a stuff of its own.",
    ),
    "W330": (
        "UV island narrower than the filter",
        "An atlas filter's radius (blur, morphology, warp, ao, ...) is wider than some UV islands, "
        "measured in texels at the render size. Filters never read across islands, so on those "
        "islands (typically bevel strips) the filter only sees the narrow strip. Fine for bevels; "
        "for wide effects prefer 3D noise or a smaller length.",
    ),
    "W331": (
        "atlas filter radius clipped",
        "An atlas filter's radius is more than 96 texels at the render size; the island-aware "
        "kernels read every tap directly, so it is clipped to 96. Use a shorter length (metres) or "
        "render at a smaller size.",
    ),
    # E4xx/W4xx mesh: E430-E449 and W430-W449 frozen mesh, UV pack and UV-space raster;
    # E401-E429/W401-W429 belong to the Blender worker side.
    "W420": (
        "UV overlap",
        "Texel centres of the atlas are covered by more than one triangle. At the pack resolution a "
        "packed atlas has none (a patina bug if it happens); when the atlas is rendered smaller than "
        "it was packed, islands closer than the shrunken padding can share texels.",
    ),
    "W421": (
        "many thin triangles",
        "More than 5 000 triangles, and more than a quarter of all, have a corner under 5 degrees. Long thin triangles shade badly and slow down ray tracing. Narrow bevels always have "
        "some; many of them come from cuts and pressed lines. `--mode wire` shows them.",
    ),
    "W422": (
        "much of the surface is never seen",
        "From 32 sides around the object this much of its surface never shows, because it lies inside other parts. It costs triangles, and in a prop also its share of the texture atlas. "
        "Measured with samples, so an inside that shows only through a narrow opening can be among it: look before you leave faces away, and keep what a moving part uncovers.",
    ),
    "W423": (
        "nearly every triangle has corners of its own",
        "Two or more corners per triangle: graphics cards work on corners, so such a mesh costs far more than its number of triangles says. Corners are doubled where the shading breaks, "
        "where the texture has a seam and where the material changes.",
    ),
    "W424": (
        "the mesh was not made lighter",
        "Finished meshes are brought down to the triangles they need by meshoptimizer, a small library that is fetched once: `bash scripts/fetch_toolchain.sh meshoptimizer`, or `PATINA_MESHOPT` "
        "with the path of the library. Without it a mesh keeps every triangle it was made with: it is right, only heavier.",
    ),
    "E430": (
        "malformed frozen mesh",
        "A frozen mesh (internals 6) is missing an array, has a wrong dtype or shape, indices past the "
        "vertex count, NaN/Inf values, non-unit normals, ids past the part or material names, or a "
        "header that is not metres, +Z up, right-handed, counter-clockwise. The message names the "
        "array and the first bad rows.",
    ),
    "E431": (
        "triangle winding against the normals",
        "Triangles must be counter-clockwise seen from outside, so the geometric normal agrees with the "
        "corner normals. The message counts the triangles that do not and lists the first ones.",
    ),
    "W430": (
        "zero-area triangles",
        "Some triangles of the frozen mesh have (almost) no area. They get no UV space and no texels "
        "(island 0), and do not affect anything else.",
    ),
    "E432": (
        "UV islands do not fit the atlas",
        "At the requested texel density the UV islands do not fit one atlas square at the requested "
        "resolution. The hint gives the largest density that fits; lower the density, raise the "
        "resolution, or leave the density out so the largest fitting one is used.",
    ),
    "E433": (
        "bad atlas settings",
        "The atlas resolution must be a power of two from 64 to 8192, the padding a whole number of "
        "texels from 0 to 64, and the texel density a positive number of texels per metre. A mesh that "
        "already has UVs cannot be packed again.",
    ),
    "E434": (
        "raster size out of range",
        "The UV-space raster runs from 16 to 4096 texels a side (it keeps two 4-byte buffers per "
        "texel, and lavapipe binds at most 128 MiB).",
    ),
    "E435": (
        "mesh has no atlas",
        "The UV-space raster needs a packed mesh (with `uv` and `tri_island`). Pack the frozen mesh "
        "first.",
    ),
    # E4xx/W4xx mesh (E430-E449, W430-W449 and W420: the UV atlas)
    "E401": (
        "unknown part name",
        "`prop.part_mask(\"name\")` names a part the mesh does not have. The hint lists the parts. Part names "
        "come from `name=\"...\"`, else from the variable listed in `mesh(parts=[...])`.",
    ),
    "E402": (
        "boolean failed",
        "`boolean(a, b, ...)` left no geometry: the shapes do not overlap (intersect), the cutter covers "
        "everything (difference), or a shape is not closed (the Manifold solver needs closed shapes).",
    ),
    "E403": (
        "unknown material name",
        "`prop.material_mask(\"name\")` names a material slot no part uses. The hint lists the slots "
        "(`material=\"...\"` on the primitives; parts without one use \"default\").",
    ),
    "E404": (
        "part has no name",
        "An item of `mesh(parts=[...])` is neither a plain variable nor a shape with `name=\"...\"`, so it "
        "has no name. Assign it to a variable first, or give it `name=`.",
    ),
    "E405": ("duplicate part name", "Two items of `mesh(parts=[...])` have the same name; part names are unique."),
    "E406": (
        "bad part or material name",
        "Part and material names are 1 to 64 letters, digits and `_` (materials may also use `-`), and do "
        "not start with a digit.",
    ),
    "E407": (
        "bad profile",
        "A 2D profile cannot be used here: `extrude` and `sweep` need a closed profile (`polyline` is open), "
        "a profile encloses no area, it has fewer than 3 distinct points, or a `lathe` profile has a "
        "negative radius (x). Lathe profiles are (radius, height) points; x = 0 lies on the axis.",
    ),
    "E408": (
        "transform given twice",
        "`.at`, `.rotate` and `.scale` set one transform about the part's anchor, so each may appear once "
        "per part. `.array` and `.mirror` can repeat; they apply after it, in call order.",
    ),
    "E409": (
        "bad or missing mesh",
        "An asset needs exactly one `mesh(parts=[...])` or one `model([...])` at the top level, with at least one part, and "
        "`parts` must be a list.",
    ),
    "E410": (
        "unknown or missing mesh map",
        "`mesh(bake=[...])` lists a map that is not a bake (`ao`, `edge_convex`, `edge_concave`), or a recipe "
        "reads a bake map (`prop.ao`) that the mesh does not list in `bake`, or a map name that does not exist.",
    ),
    "E411": (
        "geometry op failed",
        "The Blender worker refused a shape (an argument out of its range) or the shape came out empty. "
        "The message names the part.",
    ),
    "E412": (
        "wrong Blender version",
        "The Blender found is not the pinned 5.2 LTS. Fetch the pinned one (`scripts/fetch_toolchain.sh "
        "blender`) or pass `--allow-blender-version`; the version is part of every mesh cache key.",
    ),
    "E413": (
        "Blender worker cannot start",
        "The pinned Blender was not found (set `PATINA_BLENDER` or run `scripts/fetch_toolchain.sh blender`), "
        "or `$XDG_RUNTIME_DIR` is missing (the worker socket lives there, never in /tmp).",
    ),
    "W410": (
        "triangle count over budget",
        "More triangles than one object of its kind should have: 10 000 for something in the background, 50 000 for a prop (`.asset` with a mesh), 100 000 for something looked at "
        "from near (shapes), 250 000 for a vehicle or a large machine (shapes longer than 2.5 m), 400 000 for a wide thing of wire or leaves (`model(...)`). `--budget background|prop|hero|vehicle|wide` says what it is. Lower segment counts or subdivision "
        "levels; in a shape a larger `detail()`.",
    ),
    "W411": (
        "mesh not closed",
        "Some edges have one triangle (open) or more than two (non-manifold). Fine for a plane or an open "
        "lathe; AO bakes and booleans expect closed parts. A lathe with angle below 360 leaves both cut ends "
        "open; closed segments (staves, sectors) are a full lathe intersected with extruded wedges.",
    ),
    "W412": ("triangles without area", "Some triangles have zero area: a zero-size shape or coinciding profile points."),
    # Bakes, capture ghost and align_to (E414-E419, W413-W419)
    "E414": (
        "capture ghost cannot be read",
        "`capture(path, prim=..., profile=...)` names a file that does not exist, is not USD (`.usd`, "
        "`.usda`, `.usdc`), has no mesh prim, or has no prim at the given path (the hint lists the mesh prims). "
        "Paths are relative to the recipe's folder.",
    ),
    "E415": (
        "capture or align_to given twice",
        "An asset has at most one `capture(...)` (the game mesh it replaces) and at most one `align_to(...)`, at "
        "the top level.",
    ),
    "E417": (
        "a model where a mesh is wanted, or the other way round",
        "`chain_link(...)` and its kind are finished models with their own textures: they go into `model([...])` and are only moved and copied. "
        "`box(...)`, `lathe(...)` and the other shapes go into `mesh(parts=[...])` and get a `material(...)`. A recipe has one or the other.",
    ),
    "E416": (
        "bake failed",
        "A bake (Cycles AO in the Blender worker, or the edge-distance pass) could not run: bad settings or a "
        "worker error. The message says which.",
    ),
    "W416": (
        "boolean cutter without a material",
        "A `boolean(a, b)` difference or intersect leaves faces from the cutter `b` (the walls of a hole). "
        "A cutter with no `material=` takes the material of `a` when `a` has one slot; when `a` has "
        "several, the cut faces go to the slot 'default' and W416 names them. Give the cutter a material.",
    ),
    "W417": (
        "a part's facets count as sharp edges",
        "Most of a part's surface sits on edges whose faces turn more than `mesh(edge_angle=...)` (default "
        "20 degrees) but less than 40: the facets of a curve with too few segments (a 12-segment tube turns 30 "
        "degrees per facet). Every facet edge is then a sharp convex edge, so normals split there (the part "
        "looks faceted) and `prop.edge_convex` is near 0 over the whole part (edge wear covers it). Use more "
        "segments (the hint gives a count) or a larger `edge_angle`.",
    ),
    "W418": (
        "material rendered below the atlas resolution",
        "A sheet or render without `size=` uses the atlas resolution; when that needs more than the texture "
        "budget (E505) the material is rendered at half the size (down to 1024) instead, and W418 says so. "
        "The readout's memory line gives the largest size that fits: the largest single step must fit, and that "
        "grows with the texel count, so a sheet, `stats` or `render_asset` at any size gives the same answer. "
        "Pass `size=` to choose; the budget "
        "scales with the size (2 GiB up to 2048, 4 GiB at 4096, 8 GiB at 8192) and `PATINA_POOL_MIB` sets the base.",
    ),
    "W413": (
        "mesh and capture ghost differ in size",
        "The mesh's bounding box differs from the capture ghost's by more than 10% on some axis. A replacement "
        "usually matches the original's size; check the units (`profile=`) and the dimensions.",
    ),
    "W414": (
        "capture has several meshes",
        "The capture file has more than one mesh prim and `capture(...)` gave no `prim=`; the first one is used. "
        "The hint lists them.",
    ),
    "W415": (
        "mesh is off its capture ghost",
        "Without `align_to(...)`, the mesh's bounding box sits away from the capture ghost's (the pivots "
        "differ). The game places the replacement at the original's pivot, so it would appear shifted. "
        "`align_to(ghost)` moves the mesh onto the ghost; the message gives the offset.",
    ),
    # Device and runtime (used by the CLI around evaluation)
    "E501": (
        "NaN/Inf in a node output",
        "A node produced NaN or infinite values. The message names the node, or the material channel "
        "when the preview's check finds them in a channel.",
    ),
    "E502": ("GPU validation error", "wgpu rejected a shader, pipeline or command. This is a patina bug."),
    "E503": (
        "no matching device",
        "`PATINA_DEVICE` / `--device` matches no adapter (`gpu` with no hardware adapter, or a named "
        "adapter that is not present).",
    ),
    "E504": (
        "Blender worker crashed",
        "The Blender worker died, closed its socket or did not answer in time. The call fails; the next "
        "call starts a fresh worker. The worker log is under the patina cache folder (v1/logs/).",
    ),
    "E505": (
        "out of GPU memory budget",
        "The textures a single step reads and writes do not fit the budget, or the fields that wait do not fit "
        "the free main memory. This is worked out before anything is rendered, and the message says what is "
        "needed and which size fits (each halving needs a quarter). A recipe with many layers is not the cause: "
        "fields that wait for a later step are moved to main memory, which costs time and changes no value. The "
        "budget is 2 GiB up to 2048, 4 GiB at 4096 and 8 GiB at 8192; `PATINA_POOL_MIB` (MiB) in the environment "
        "of the patina command or MCP server sets the first number; an MCP client cannot change it. When another "
        "program has taken the card's memory the render goes on in half the budget. A sheet or render of an "
        "asset without `size=` falls back to a size that fits (W418).",
    ),
    "E440": (
        "not a shape",
        "A shape file (.py) needs a function `build()` that gives back a `Model` with at least one part (`patina guide shape`).",
    ),
    "E441": (
        "a shape tool refused its numbers",
        "One of the tools of `patina.shape` cannot do what it was asked for. The message says what is wrong and in which line of the file; "
        "`patina shape NAME` explains the tool's settings.",
    ),
    "E442": (
        "a shape file failed",
        "Python stopped in the shape file. The message has the line and Python's own words, and the last calls are printed below it.",
    ),
    "W440": (
        "a back side can be seen",
        "Looking at the shape from 25 directions, one sees faces from behind: through an opening with nothing behind it, or because a part is inside out. Games draw "
        "such faces black or not at all. Put a `dark_room` behind openings, give bare sheets a thickness with `thick`, turn a part with `.flip()`; "
        "or say `two_sided=True` for the stuff of a single sheet that is meant to be seen from both sides. `patina sheet FILE.py --mode clay` shows them in pink.",
    ),
    "W441": (
        "two faces in the same place",
        "Two faces that look the same way lie on top of each other (nearer than a 50000th of the shape's size). Which one is seen changes from picture to picture: they flicker. "
        "Set one on the other so that they only touch, or make them one skin with `fuse`. Glass that lies right on what one sees through it does the same: 0.0002 off.",
    ),
    "W442": (
        "faces and their shading disagree",
        "The corners of these triangles say that the surface looks one way, their order says the other. Lit wrongly from outside. Usually a part of your own "
        "(`Net`, `Soup`) is inside out: `.flip()`, or `.smooth()` to work the shading out anew.",
    ),
    "W443": (
        "one part has most of the triangles",
        "Nearly half of a heavy model's triangles are in one part that makes up little of its surface. Coarser: a larger `detail()`, fewer copies, `lighter(part, to=5000)`.",
    ),
    "W444": (
        "open underneath",
        "These parts have no underside, or one sees into them from below. Right for a thing that always stands on the ground or lies on another part; close it (`plate(..., back=\"flat\")`) "
        "when it can be picked up, hangs, or is seen from below.",
    ),
    "W445": (
        "a piece hangs in the air",
        "This piece touches nothing: there is a gap between it and everything else, and it does not stand on the ground. The message says how wide the gap is at its narrowest. Set the piece on "
        "what it is fixed to by a ray (`land`, `nearest`, a place on a `ground`) instead of a guessed height, or make both one skin with `fuse`. Pieces that only stand on the ground side by side are not named.",
    ),
    "W446": (
        "one sees through a slit between two parts",
        "From the front, the side or above, a narrow slit between two parts (under 3 mm wide, and at least five times as long) shows what is behind the whole thing. Real panels have something "
        "behind their gaps: a frame, a lip, a dark inside. Put a part behind it, or let one part reach under the other. Slits that are meant, as in a vent: `m.see_through(\"NAME\")`. Not found: slits "
        "that run out into the open at an end, that show only from an angle, or that are narrower than about a 1600th of a large thing. Not looked for with `--only`.",
    ),
    "W447": (
        "two parts are pushed into each other",
        "The faces of one piece go through the faces of another, deeper than two details() or 0.3 mm: a ring, a word or a pipe that was only moved into a body. Hidden faces stay inside, the joint has no "
        "rounding to catch the light, its line is jagged, and in glass the light goes wrong. What is cast, moulded or welded in one piece is made one closed skin: `fuse(body, ring, round=0.001)`, words with "
        "`fuse(body, letters(..., back=\"flat\"))`, or cut in with `carve`; an open sheet first gets its thickness, `thick(body, 0.002)`, or a lid. What is bolted on stays a part of its own and lies on the surface "
        "(`land`, `ground`). A pin or a cable gets a real hole, or `m.goes_into(\"cable\")` where a collar hides the place. Pieces of one part are joined without a call when both are closed, or when the opening "
        "of the smaller one lies wholly inside the other (the head of a screw, a plate without an underside). A weld or a tube whose open end looks out stays as it is: `ends=\"flat\"`.",
    ),
    "W448": (
        "built in other measures than the real ones",
        "`m.measures()` holds the real size of the thing and its parts; the whole is off by more than 5 %, or a part by more than 10 %. Wrong proportions are the first thing an eye finds, and no "
        "detail hides them. Correct the form, unless the measure itself was wrong.",
    ),
    "W449": (
        "edges as sharp as a knife, or all with the same rounding",
        "Nearly every real edge is broken or rounded and catches a line of light; one that is not looks like a drawing. Named are parts of which more than 30 % of the outward edges that one sees are sharp "
        "(over 60 degrees, longer than 4 mm); the edges of a sheet thinner than 3 mm, and glass, do not count. Say `round=`: `fuse` and `carve` round nothing without it, `box`, `plate` and `turned` only a little. Machined 0.2 to 0.5 mm, a fold "
        "in sheet one to two thicknesses, moulded plastic 1 to 3 mm, a casting 2 to 6 mm. The second message comes when more than 80 % of all roundings, in five parts or more, have the same radius: that looks "
        "like a toy. A blade, or an edge that is meant to be sharp, is nothing to look into.",
    ),
    "W450": (
        "a round form with corners in its outline",
        "Its shading is smooth, but from face to face it turns by more than 24 degrees, and the faces are large enough for the outline to show it; a path tracer also draws a stepped band where light turns "
        "into shadow. More steps (`n=`) or a smaller `detail()`. When it is meant to be an edge, `part.smooth(20)` shades it as one.",
    ),
    "W451": (
        "faces that are joined as no real skin is",
        "At one edge three faces or more meet, or two neighbours look to different sides. Such a part cannot be fused or carved, its shading and shadows break there, and a game may drop it. "
        "`print(faults(part))` says more; `fuse()` closed bodies instead of standing sheets on each other, or draw a new skin with `remesh(part)`.",
    ),
    "W510": ("VRAM guard fell back to lavapipe", "The NVIDIA GPU had too little free memory; the CPU renderer was used."),
    "W511": ("free VRAM unknown", "`nvidia-smi` was unavailable or failed, so free video memory is unknown."),
    "W512": (
        "no hardware GPU visible",
        "`PATINA_DEVICE` is unset and no hardware GPU is visible (for example inside a sandbox); the CPU "
        "renderer was used. Set `PATINA_DEVICE=cpu` to silence this.",
    ),
    # MCP server (patina/mcp_server.py)
    "E506": (
        "internal error",
        "Something failed inside patina, not in the recipe (a patina bug). The MCP server reports it as "
        "this diagnostic instead of a traceback; the traceback goes to the server's log (stderr). A folder "
        "patina cannot write (read-only file system, a sandbox, no permission, a full disk) is not a bug: "
        "that is E601, naming the folder and the setting that moves it.",
    ),
    "W530": (
        "disk cache not writable",
        "The patina cache folder (`$PATINA_CACHE_DIR`, default `$XDG_CACHE_HOME/patina`) cannot be written, so "
        "mesh builds are not cached and run every time. Point `PATINA_CACHE_DIR` at a writable folder.",
    ),
    "E609": (
        "export not available in this build",
        "The exporter (`patina.export`) is not installed in this build of patina. Render the channels "
        "with `render` / `patina render --all` instead, or update patina.",
    ),
    "E601": ("output path not writable", "The output file could not be written, or the input file does not exist. "
             "The hint says when the folder is read-only (a read-only file system, or a sandbox that blocks writes "
             "there) or not writable for lack of permission; then choosing another file name in the same folder "
             "does not help: write to a writable folder, or allow writing to this one. For an input file that does "
             "not exist, the hint says when its folder cannot be written (a recipe written there just before did not "
             "arrive: the write failed), when the folder itself is missing, or the close file names it has. When "
             "the folder is one of patina's own (the cache with the Blender worker's logs and jobs, the MCP output "
             "folder, the worker socket's runtime folder), the hint names it and the setting that moves it "
             "(`PATINA_CACHE_DIR`, `--out` / `PATINA_MCP_OUT`, `XDG_RUNTIME_DIR`)."),
    # Export (patina export, patina.export.export_material)
    "E602": (
        "texture encoder failed",
        "`bc7enc` (the BC4/BC5/BC7 encoder in `toolchain/bin`) exited with an error or wrote a file "
        "patina could not read. The message has the encoder's output.",
    ),
    "E603": (
        "bad export argument",
        "An export argument is out of range: the size (a power of two from 16 to 8192), the profile "
        "(`png`, `remix`, `remix-png`; for assets `remix:fallout4`, `remix:metres`), the key (16 hex "
        "digits), the normal convention (`dx`, `gl`, `octa`), or an asset's `replaces` (`mesh_` and 16 hex "
        "digits), `format` (`usda`, `glb`, `usda+glb`), `textures` (`dds`) or `subsets` (`none`, `parts`, "
        "`materials`).",
    ),
    "E620": (
        "material name read as a number",
        "RTX Remix reads the hex digits (0 to 9, A to F) that follow `mat_` in a material's name as its ID. `mat_dyno_floor` and `mat_dyno_siding` are both number D, "
        "so one of them shows on everything. Blender and other viewers do not do this. Begin the name with another letter: `mat_room_dyno_floor`. Patina's own exports "
        "do it by themselves (`mat_patina_dyno_floor`); `patina check FOLDER` finds such names in USD files written by hand or by another program. "
        "`mat_` with exactly 16 digits is right: it replaces that material of the game.",
    ),
    "W610": (
        "displacement above 0.2",
        "`displace_in` (the height range times `relief`) is above 0.2, the upper end of the range the "
        "Remix material annotates. The runtime accepts it, but parallax that deep usually shows "
        "artefacts. Lower `relief`, or export with clamping.",
    ),
    "W611": (
        "uncompressed DDS",
        "`bc7enc` was not found, so the DDS files are uncompressed (RGBA8, RG8 or R8 with the full mip "
        "chain). They load, but use 4 to 8 times the memory. Build the encoder with "
        "`scripts/fetch_toolchain.sh bc7enc`.",
    ),
    "W612": (
        "displacement clamped",
        "`displace_in` was clamped to 0.2 because clamping was asked for; the parallax is shallower "
        "than the recipe's relief says.",
    ),
    "W613": (
        "placeholder material key",
        "No `--key` was given, so `mod.usda` replaces `mat_<placeholder>`, which matches no game "
        "material. Export again with the key of the game material to replace (the Remix menu logs it).",
    ),
    "W614": (
        "placeholder mesh hash",
        "An asset export without `export(replaces=...)` or `--replaces` writes `mod.usda` for "
        "`mesh_<placeholder>`, which matches no game mesh. Export again with the hash of the captured mesh "
        "the asset replaces (`mesh_` and 16 hex digits, the name of the mesh in a Remix capture).",
    ),
    "W615": (
        "interim asset material",
        "The asset was exported with a tiling preset laid on its atlas as one image, because this build has "
        "no atlas texturing or one was asked for. The texture is not world-aligned and shows seams at UV "
        "cuts; it is meant for checking the mesh, UVs and mod layout only.",
    ),
    "W616": (
        "no .sbsar",
        "The Substance export wrote the `.sbs` source file only: `sbscooker` (part of Adobe Substance 3D Designer or the "
        "Automation Toolkit) was not found, or it failed. Open the `.sbs` in Substance Designer and publish it from there, or "
        "install `sbscooker` and export again. All other files are complete.",
    ),
    "W617": (
        "left out of the GLB",
        "A normal map that was made for one atlas is baked in the frame of RTX Remix. Other programs use MikkTSpace, so the map has to be turned over before it goes "
        "into a GLB, and that needs meshoptimizer; levels of detail (`--lods`) need it too. Fetch and build it with `scripts/fetch_toolchain.sh meshoptimizer` and "
        "export again. The Remix files are complete without it.",
    ),
    "W618": (
        "fewer levels of detail than asked for",
        "A further level would have nearly as many triangles as the one before it: what is left are plain faces, thin parts, or many small ones (leaves, wires) that "
        "would only vanish. The levels that were written are good; from further away let the engine fade the thing out or show a picture of it.",
    ),
    "W619": (
        "something of the surface cannot be said in Remix",
        "A stuff was given an input of the OpenPBR surface that RTX Remix has no counterpart for: a brushed highlight that is turned by anything but 0 or 90 degrees, half a thin film, "
        "a metal darkened with specular, a coat, fuzz or film on glass. The material is written as near to it as Remix allows; the message says how. \"What a surface is like\" in "
        "docs/shapes.md lists what goes where.",
    ),
}

# Codes that were reserved or used once and are gone for good. They are never reused, never emitted,
# and are listed at the end of docs/diagnostics.md so an old log line can still be looked up.
RETIRED: dict[str, str] = {
    "W211": "mask nearly full. Never emitted; retired (a full layer is "
            "usually intended, and the harmful case is W212 on the layer under it).",
}


@dataclass
class Related:
    message: str
    file: str | None = None
    span: Span | None = None

    def to_json(self) -> dict:
        d: dict[str, Any] = {}
        if self.file is not None:
            d["file"] = self.file
        if self.span is not None:
            d["span"] = list(self.span)
        d["message"] = self.message
        return d


@dataclass
class Diagnostic:
    code: str
    message: str
    hint: str | None = None
    file: str | None = None
    span: Span | None = None
    node: str | None = None
    related: list[Related] = field(default_factory=list)
    data: dict | None = None

    @property
    def severity(self) -> str:
        return SEVERITY[self.code[0]]

    @property
    def is_error(self) -> bool:
        return self.code.startswith("E")

    def to_json(self) -> dict:
        d: dict[str, Any] = {"code": self.code, "severity": self.severity, "message": self.message}
        if self.hint:
            d["hint"] = self.hint
        if self.file is not None:
            d["file"] = self.file
        if self.span is not None:
            d["span"] = list(self.span)
        if self.node is not None:
            d["node"] = self.node
        if self.related:
            d["related"] = [r.to_json() for r in self.related]
        if self.data:
            d["data"] = self.data
        return d


def _folder_state(folder) -> str | None:
    """'read-only' or 'not writable' when ``folder`` (which exists) cannot be written, else None."""
    import os

    try:
        if os.statvfs(folder).f_flag & os.ST_RDONLY:
            return "read-only"
    except OSError:
        pass
    if not os.access(folder, os.W_OK):
        return "not writable"
    return None


def _why_unwritable(folder, state: str) -> str:
    if state == "read-only":
        return (f"the folder {folder} is read-only (a read-only file system, or a sandbox that does not allow "
                f"writing there)")
    return f"no permission to write in {folder} (or a sandbox blocks it)"


def write_error_hint(path, err: OSError, otherwise: str | None = None) -> str:
    """The hint for E601 when a file cannot be written: say when the folder is read-only (a sandbox
    or a read-only mount) or not ours to write. Another name in the same folder does not help then,
    so the hint points at the folder, not at -o."""
    import errno
    from pathlib import Path

    p = Path(path)
    folder = p if p.is_dir() else p.parent
    while not folder.exists() and folder != folder.parent:
        folder = folder.parent
    state = ("read-only" if err.errno == errno.EROFS else
             "not writable" if err.errno in (errno.EACCES, errno.EPERM) else _folder_state(folder))
    if state:
        return (f"{_why_unwritable(folder, state)}: allow writing to it, or write to a folder that is writable "
                f"(-o PATH there); a different file name in the same folder fails the same way")
    if err.errno == errno.ENOSPC:
        return f"the disk holding {folder} is full: free some space, or write somewhere else"
    return otherwise or (f"the folder {folder} looks writable; check the path (relative paths start from the "
                         f"current folder), or write somewhere else with -o PATH")


def missing_file_hint(path) -> str:
    """The hint for E601 when an input file does not exist. A missing file in a folder that cannot be
    written is usually a write that failed just before (a sandbox, a read-only mount): say so."""
    import difflib
    import os
    from pathlib import Path

    p = Path(path)
    if p.is_dir():
        return f"{p} is a folder; give the recipe file inside it"
    folder = p.parent if str(p.parent) else Path(".")
    if not folder.exists():
        up = folder
        while not up.exists() and up != up.parent:
            up = up.parent
        return f"the folder {folder} does not exist (the nearest existing folder is {up}); check the path"
    state = _folder_state(folder)
    if state:
        return (f"{_why_unwritable(folder, state)}, so if this file was just written there, that write failed "
                f"(look for 'Read-only file system' or 'Permission denied' in its output): write the recipe to a "
                f"writable folder, or allow writing to this one")
    try:
        names = [n for n in os.listdir(folder) if n.endswith((".pat", ".asset", ".json"))]
    except OSError:
        names = []
    close = difflib.get_close_matches(p.name, names, n=3, cutoff=0.6)
    if close:
        return "did you mean " + " or ".join(str(folder / c) for c in close) + "?"
    return (f"the folder {folder} exists and is writable but has no file {p.name}; if it was just written, check "
            f"where the write went (relative paths start from the current folder, {Path.cwd()})")


FS_WRITE_ERRNOS = ("EROFS", "EACCES", "EPERM", "ENOSPC", "EDQUOT")


def folder_role(path) -> str | None:
    """Which of patina's own folders a path lies in, as a phrase naming the setting that moves it:
    the cache (worker logs, jobs, meshes), the MCP output folder, or the runtime folder of the worker
    socket. None for any other path."""
    import os
    from pathlib import Path

    try:
        p = Path(path).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    roots = []
    env = os.environ.get("PATINA_CACHE_DIR")
    xdg = os.environ.get("XDG_CACHE_HOME")
    cache = Path(env) if env else (Path(xdg) / "patina" if xdg else Path.home() / ".cache" / "patina")
    roots.append((cache, f"the patina cache folder {cache} (worker logs, jobs and built meshes; set "
                         "PATINA_CACHE_DIR in the server's environment to move it)"))
    out = os.environ.get("PATINA_MCP_OUT")
    if out:
        roots.append((Path(out), f"the MCP output folder {out} (saved recipes and renders; the server's --out "
                                 "or PATINA_MCP_OUT moves it)"))
    run = os.environ.get("XDG_RUNTIME_DIR")
    if run:
        roots.append((Path(run), f"the runtime folder {run} (the Blender worker's socket; XDG_RUNTIME_DIR)"))
    for root, phrase in roots:
        try:
            r = root.expanduser().resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if p == r or r in p.parents:
            return phrase
    return None


def fs_error_diagnostic(err: BaseException) -> "Diagnostic | None":
    """An OSError from writing a file (read-only file system, no permission, disk full) as E601 naming the
    file, the folder and the cause; None for any other error (those stay internal errors). Used by the
    MCP server and the command line so a sandbox or a read-only mount is not reported as a patina bug."""
    import errno as _errno

    if not isinstance(err, OSError):
        return None
    codes = {getattr(_errno, n) for n in FS_WRITE_ERRNOS if hasattr(_errno, n)}
    if err.errno not in codes:
        return None
    name = err.filename if err.filename is not None else None
    cause = err.strerror or str(err)
    if name is None:
        return Diagnostic("E601", f"cannot write a file: {cause}",
                          "a folder patina writes to (its cache, the output folder) is read-only or not "
                          "writable; allow writing there or point the setting at a writable folder")
    hint = write_error_hint(name, err, "allow writing there, or write to a folder that is writable")
    role = folder_role(name)
    if role:
        hint += f". This is {role}"
    return Diagnostic("E601", f"cannot write {name}: {cause}", hint,
                      data={"path": str(name), "errno": _errno.errorcode.get(err.errno, str(err.errno))})


def _sort_key(index_and_diag: tuple[int, Diagnostic]):
    i, d = index_and_diag
    if d.span is None:
        # render-time diagnostics without a span come last, in the order they were reported
        return (1, "", (0, 0, 0, 0), "", i)
    return (0, d.file or "", tuple(d.span), d.code, i)


def sort_diagnostics(diags: Iterable[Diagnostic]) -> list[Diagnostic]:
    return [d for _, d in sorted(enumerate(diags), key=_sort_key)]


def has_errors(diags: Iterable[Diagnostic]) -> bool:
    return any(d.is_error for d in diags)


def to_json(diags: Iterable[Diagnostic], ir_hash: str | None = None) -> dict:
    diags = sort_diagnostics(diags)
    out: dict[str, Any] = {"ok": not has_errors(diags)}
    if ir_hash is not None:
        out["ir_hash"] = ir_hash
    out["diagnostics"] = [d.to_json() for d in diags]
    return out


def dumps_json(diags: Iterable[Diagnostic], ir_hash: str | None = None) -> str:
    return json.dumps(to_json(diags, ir_hash), indent=2, ensure_ascii=False)


def _where(file: str | None, span: Span | None) -> str:
    if span is None:
        return file or ""
    return f"{file or '<recipe>'}:{span[0]}:{span[1]}"


def format_text(diags: Iterable[Diagnostic]) -> str:
    """internals 8.2 text form: one entry per diagnostic, hint and related lines indented by 5."""
    lines: list[str] = []
    for d in sort_diagnostics(diags):
        where = _where(d.file, d.span)
        head = f"{d.code} {where}  {d.message}" if where else f"{d.code} {d.message}"
        lines.append(head)
        if d.hint:
            lines.append(f"     {d.hint}")
        for r in d.related:
            rw = _where(r.file, r.span)
            lines.append(f"     note: {rw}  {r.message}" if rw else f"     note: {r.message}")
    return "\n".join(lines)


def summary(diags: Iterable[Diagnostic]) -> str:
    diags = list(diags)
    e = sum(1 for d in diags if d.code.startswith("E"))
    w = sum(1 for d in diags if d.code.startswith("W"))
    parts = [f"{e} error{'s' if e != 1 else ''}"]
    if w:
        parts.append(f"{w} warning{'s' if w != 1 else ''}")
    return ", ".join(parts)


def docs_markdown() -> str:
    """The generated diagnostics reference (docs/diagnostics.md)."""
    out = [
        "# Diagnostic codes",
        "",
        "Generated from `patina/core/diagnostics.py` (`python -m patina.core.diagnostics`). Do not edit by hand.",
        "",
        "The letter is the severity: `E` error (nothing is rendered or written), `W` warning, `I` info.",
        "Code ranges: E1xx syntax, E2xx names/types/values, W2xx texture statistics, E3xx/W3xx atlas,",
        "E4xx/W4xx mesh, E5xx/W5xx device and runtime, E6xx/W6xx export.",
        "",
    ]
    for code, (title, text) in CODES.items():
        out.append(f"## {code} {title}")
        out.append("")
        out.append(text)
        out.append("")
    out += ["## Retired codes", "", "Never emitted and never reused.", ""]
    out += [f"- {code}: {text}" for code, text in RETIRED.items()]
    out.append("")
    return "\n".join(out)


if __name__ == "__main__":  # pragma: no cover
    print(docs_markdown(), end="")
