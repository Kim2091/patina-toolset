"""Short steps on a graphics card that also draws somebody's desktop.

A card finishes one submitted step before it draws the next picture of the desktop, so a step of a second is a second in
which the mouse stands still, and a queue of steps is as bad as a long one. ``Pace`` therefore hands over one step at a
time, waits for it, and tells how much work fits the next one. (Measured: the gap between two steps of 9 ms is 0.1 ms, and
wgpu lets nobody submit while it waits, so two steps in flight would gain nothing.)

After each step an empty one is timed. While that comes back at once nobody else wants the card, and the next step follows
immediately; the longer it takes, the longer ours rest, up to as long as they worked. ``PATINA_GPU_SHARE`` (0.05 to 1) is a
limit on top of that: with 0.5 it rests at least as long as it worked, whether or not somebody is waiting. Unset or
``auto``: no such limit. The time of the empty step is also taken off a slow step, for smaller steps would not help against
somebody else's turn, only make more of them. On a CPU adapter none of this is needed, and nothing waits.
"""

from __future__ import annotations

import os
import time

AIM = 0.008          # seconds a step should take: half a picture at 60 Hz
REST_MAX = 0.5       # seconds of rest after one step at most
FREE = 0.0003        # seconds an empty step may take on a card that nobody else uses
GIVE = 4             # so many times as long as others were seen at work, ours rest; never longer than they worked themselves


_seen: dict = {}     # device -> seconds that empty steps waited for others lately, a running mean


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
        other = self.others()
        took = max(took - other, took / 10)
        key = id(self.device)                            # kept for the card, not for this Pace: many live only for a few steps
        seen = _seen[key] = 0.9 * _seen.get(key, 0.0) + 0.1 * max(0.0, other - FREE)
        self.longest = max(self.longest, took)
        if work:
            self.size = self.sized(work, took)
        rest = max(took * (1 / self.share - 1), min(took, GIVE * seen))
        if rest > 1e-4:
            time.sleep(min(REST_MAX, rest))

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
