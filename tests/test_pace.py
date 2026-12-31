"""patina.core.pace: short steps on a card, nothing in the way on a CPU."""

from types import SimpleNamespace

import pytest

from patina.core import pace as P


class Card:
    def __init__(self, kind="DiscreteGPU"):
        self.log, self.adapter = [], SimpleNamespace(info={"adapter_type": kind})
        self.queue = SimpleNamespace(submit=lambda c: self.log.append("submit"), on_submitted_work_done_sync=lambda: self.log.append("wait"))

    def create_command_encoder(self):
        return SimpleNamespace(finish=lambda: None)


def test_every_step_on_a_card_is_waited_for():
    d = Card()
    p, enc = P.Pace(d), d.create_command_encoder()
    assert p.cut(enc) is not enc
    p.submit(enc)
    assert d.log == ["submit", "wait"] * 2


def test_a_cpu_gets_everything_in_one_go():
    d = Card("CPU")
    p, enc = P.Pace(d, 4, 1, 100), d.create_command_encoder()
    assert p.cut(enc) is enc and p.size == 100
    p.submit(enc, 100)
    assert d.log == ["submit"] and p.size == 100


def test_the_next_step_shrinks_at_once_and_grows_slowly():
    p = P.Pace(Card(), 1000, 10, 5000)
    assert p.sized(1000, P.AIM * 10) == 100                 # ten times too long
    assert p.sized(1000, P.AIM / 100) == 2000               # never more than double
    assert p.sized(1000, 100.0) == 10
    p.size = 4000
    assert p.sized(4000, 1e-9) == 5000


@pytest.mark.parametrize("text,want", [("0.5", 0.5), ("7", 1.0), ("0", 0.05), ("fast", 1.0)])
def test_share(monkeypatch, text, want):
    monkeypatch.setenv("PATINA_GPU_SHARE", text)
    assert P.share() == want


def test_it_rests_as_long_as_it_worked(monkeypatch):
    monkeypatch.setenv("PATINA_GPU_SHARE", "0.5")
    clock, slept = iter([0.0, 0.02, 0.02, 0.02]), []
    monkeypatch.setattr(P, "time", SimpleNamespace(perf_counter=lambda: next(clock), sleep=slept.append))
    P.Pace(Card()).submit(Card().create_command_encoder())
    assert slept == [pytest.approx(0.02)]


def test_waiting_for_a_game_is_not_our_work(monkeypatch):
    """30 ms, of which 25 are the turn of somebody else: neither tiny steps nor long rests follow."""
    monkeypatch.setenv("PATINA_GPU_SHARE", "0.5")
    clock, slept = iter([0.0, 0.030, 0.030, 0.055]), []
    monkeypatch.setattr(P, "time", SimpleNamespace(perf_counter=lambda: next(clock), sleep=slept.append))
    p = P.Pace(Card(), 1000, 10, 5000)
    p.submit(Card().create_command_encoder(), 1000)
    assert slept == [pytest.approx(0.005)] and p.size == 1600
