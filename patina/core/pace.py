"""Short steps on a graphics card that also draws somebody's desktop.

A card finishes one submitted step before it draws the next picture of the desktop, so a step of a second is a second in
which the mouse stands still, and a queue of steps is as bad as a long one. ``Pace`` therefore hands over one step at a
time, waits for it, and tells how much work fits the next one. ``PATINA_GPU_SHARE`` (0.05 to 1, default 1) leaves the card
alone in between: with 0.5 it rests as long as it worked. A step also takes long when a game has the card and ours waits for
its turn; smaller steps would not help then, only make more of them. So after a slow step an empty one is timed, and that much
is not ours. On a CPU adapter none of this is needed, and nothing waits.
"""

from __future__ import annotations

import os
import time

AIM = 0.008          # seconds a step should take: half a picture at 60 Hz
REST_MAX = 0.5       # seconds of rest after one step at most
SLOW = 1.5           # so many times AIM: look whether it was the card that was busy


def share() -> float:
    try:
        return min(1.0, max(0.05, float(os.environ.get("PATINA_GPU_SHARE", "1"))))
    except ValueError:
        return 1.0


class Pace:
    """``size``: work in the first step, in any unit, kept between ``least`` and ``most``."""

    def __init__(self, device, size: int = 1, least: int = 1, most: int = 1):
        self.device, self.least, self.most = device, least, most
        self.card = device.adapter.info.get("adapter_type") != "CPU"
        self.size, self.share, self.steps, self.longest = (size if self.card else most), share(), 0, 0.0

    def submit(self, enc, work: int | None = None) -> None:
        """Hand over one step and wait for it. ``work``: how much it held, to size the next one."""
        self.steps += 1
        t = time.perf_counter()
        self.device.queue.submit([enc.finish()])
        if not self.card:
            return
        self.device.queue.on_submitted_work_done_sync()
        took = time.perf_counter() - t
        if took > SLOW * AIM:
            took = max(took - self.others(), took / 10)
        self.longest = max(self.longest, took)
        if work:
            self.size = self.sized(work, took)
        if self.share < 1:
            time.sleep(min(REST_MAX, took * (1 / self.share - 1)))

    def others(self) -> float:
        """Seconds that an empty step takes now: the turn of whoever else is on the card."""
        t = time.perf_counter()
        self.device.queue.submit([self.device.create_command_encoder().finish()])
        self.device.queue.on_submitted_work_done_sync()
        return time.perf_counter() - t

    def sized(self, work: int, took: float) -> int:
        """The next step: at once smaller, but at most twice as large as the last."""
        return int(min(self.most, max(self.least, min(2 * self.size, work * AIM / max(took, 1e-6)))))

    def cut(self, enc):
        """End the step here and go on in a new one; on a CPU the work simply goes on in the same."""
        if not self.card:
            return enc
        self.submit(enc)
        return self.device.create_command_encoder()
