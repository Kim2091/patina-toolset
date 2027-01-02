"""Work for the processor that goes on behind the graphics card: pictures are finished and written in processes of their own while the next ones are traced.

    with Behind(finish, workers=2) as b:                 # finish: a function of a module, so that another process finds it
        for ...: b.put(array, path)                      # waits only when two are waiting already

What goes wrong in there comes out of the next put(), or of the end of the with block: no picture is lost in silence. Processes, not threads: Python
runs one thread at a time, and the steps for the card would wait for the arithmetic. Such a script needs ``if __name__ == "__main__":``, for each process
reads it again. threads=True for work that is done outside of Python, like packing a PNG: that runs side by side in threads too, and from any script.
"""

from __future__ import annotations

import multiprocessing
import os
from collections import deque
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path


class Behind:
    def __init__(self, work, workers: int = 1, waiting: int = 2, threads: bool = False):
        self.work, self.most, self.jobs = work, workers + waiting, deque()
        # spawn: a fork would take the open card along
        self.pool = ThreadPoolExecutor(workers) if threads else ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn"))

    def put(self, *a, **k) -> None:
        while self.jobs and (len(self.jobs) >= self.most or self.jobs[0].done()):
            self.jobs.popleft().result()
        self.jobs.append(self.pool.submit(self.work, *a, **k))

    def close(self) -> None:
        """Wait for all of it; the first error is raised once the others are done."""
        self.pool.shutdown(wait=True)
        while self.jobs:
            self.jobs.popleft().result()

    def __enter__(self) -> Behind:
        return self

    def __exit__(self, kind, *_) -> None:
        if kind is None:
            self.close()
        else:
            self.pool.shutdown(wait=True)                # what was handed over is still written


def whole(path, save) -> None:
    """save(path of a file beside it), then its name: a file with the right name is never half written."""
    path = Path(path)
    half = path.with_name(f".{os.getpid()}-{path.name}")
    try:
        save(half)
        os.replace(half, path)
    finally:
        half.unlink(missing_ok=True)


__all__ = ["Behind", "whole"]
