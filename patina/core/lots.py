"""Work on large arrays in lots, on several threads: numpy lets go of the interpreter, so it takes a fraction of the time and gives the same result."""

from __future__ import annotations

import os

WORKERS = min(8, len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1)


def lots(f, n: int, size: int) -> list:
    """f(slice) for each lot of `size` out of n, in their order; f may write into its own part of an array."""
    parts = [slice(a, min(a + size, n)) for a in range(0, n, size)]
    if len(parts) < 2 or WORKERS < 2:
        return [f(p) for p in parts]
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(min(WORKERS, len(parts))) as pool:
        return list(pool.map(f, parts))
