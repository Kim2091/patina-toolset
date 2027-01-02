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
    assert d.log == ["submit", "wait"] * 4                  # each time an empty one behind it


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


@pytest.mark.parametrize("text,want", [("0.5", 0.5), ("7", 1.0), ("0", 0.05), ("auto", 1.0)])
def test_share(monkeypatch, text, want):
    monkeypatch.setenv("PATINA_GPU_SHARE", text)
    assert P.share() == want


def _stepped(monkeypatch, times, share="auto", work=None):
    monkeypatch.setenv("PATINA_GPU_SHARE", share)
    monkeypatch.setattr(P, "_seen", {})
    clock, slept = iter(times), []
    monkeypatch.setattr(P, "time", SimpleNamespace(perf_counter=lambda: next(clock), sleep=slept.append))
    p = P.Pace(Card(), 1000, 10, 5000)
    for _ in range(len(times) // 4):
        p.submit(Card().create_command_encoder(), work)
    return p, slept


def test_it_rests_as_long_as_it_worked(monkeypatch):
    assert _stepped(monkeypatch, [0.0, 0.02, 0.02, 0.02], "0.5")[1] == [pytest.approx(0.02)]


def test_no_rest_while_nobody_else_wants_the_card(monkeypatch):
    assert _stepped(monkeypatch, [0.0, 0.008, 0.008, 0.0081])[1] == []


def test_it_rests_when_somebody_else_wants_the_card(monkeypatch):
    times = [t + 0.02 * i for i in range(30) for t in (0.0, 0.013, 0.013, 0.018)]     # of each 13 ms 5 are theirs
    slept = _stepped(monkeypatch, times)[1]
    assert len(slept) == 30 and slept[0] < slept[3] and slept[-1] == pytest.approx(0.008)


def test_waiting_for_a_game_is_not_our_work(monkeypatch):
    """30 ms, of which 25 are the turn of somebody else: neither tiny steps nor long rests follow."""
    p, slept = _stepped(monkeypatch, [0.0, 0.030, 0.030, 0.055], "0.5", 1000)
    assert slept == [pytest.approx(0.005)] and p.size == 1600
