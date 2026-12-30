"""numpy reference for wear_mask (patina/tex/wgsl/tone/wear_mask.wgsl)."""

from __future__ import annotations

import numpy as np

F32 = np.float32


def wear_mask(ctx, inputs, params):
    x = np.maximum(np.asarray(inputs["cause"], F32), F32(0))
    if inputs.get("noise") is not None:
        x = x * F32(2) * np.maximum(np.asarray(inputs["noise"], F32), F32(0))
    level, soft = F32(params["level"]), F32(1) - F32(params["contrast"])
    lo, hi = level * (F32(1) - F32(0.9) * soft), level * (F32(1) + F32(0.9) * soft)
    if hi - lo <= 1e-6:
        return {"out": (x >= level).astype(F32)}
    t = np.clip((x - lo) / (hi - lo), F32(0), F32(1))
    return {"out": (t * t * (F32(3) - F32(2) * t)).astype(F32)}
