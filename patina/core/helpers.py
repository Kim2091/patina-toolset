"""Jobs that do not need each other, in several processes at once: for work that numpy's threads do not speed up."""

from __future__ import annotations

import os
import pickle
import subprocess
import sys


def several(what: str, jobs: list[tuple]) -> list:
    """what(*job) for each job, in their order. what: "module:function", which a process of its own can import. Put the longest first, so that none is left over at the end.
    None where it went wrong, or where there is no second core: the one who asks does that job himself, and then says what is wrong."""
    from concurrent.futures import ThreadPoolExecutor

    from patina.core.lots import WORKERS

    out, n = [None] * len(jobs), min(WORKERS, len(jobs))
    if n < 2:
        return out
    env = os.environ | {"PYTHONPATH": os.pathsep.join(p for p in sys.path if p), "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}
    left = iter(enumerate(jobs))

    def work(_):
        with subprocess.Popen([sys.executable, "-c", "from patina.core.helpers import _helper; _helper()", what], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env) as p:
            try:
                for i, job in left:
                    pickle.dump(job, p.stdin)
                    p.stdin.flush()
                    out[i] = pickle.load(p.stdout)
            except (OSError, EOFError, pickle.PickleError):
                pass
            finally:
                try:
                    p.stdin.close()
                except OSError:
                    pass

    with ThreadPoolExecutor(n) as pool:
        list(pool.map(work, range(n)))
    return out


def _helper() -> None:
    """One of the processes: a job comes in, what came of it goes out."""
    from importlib import import_module

    out = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)                                        # what a library prints must not get between
    module, name = sys.argv[1].split(":")
    f = getattr(import_module(module), name)
    while True:
        try:
            job = pickle.load(sys.stdin.buffer)
        except EOFError:
            return
        try:
            r = f(*job)
        except Exception:  # noqa: BLE001 - the one who asked tries it again himself and then says what is wrong
            r = None
        pickle.dump(r, out)
        out.flush()


__all__ = ["several"]
