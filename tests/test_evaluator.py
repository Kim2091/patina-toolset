"""Graph evaluator: references, laziness, liveness pool, budget, errors, NaN trace."""

import numpy as np
import pytest

from patina.core.evaluator import Evaluator, EvaluationError, evaluate
from patina.core.registry import Context
from patina.tex.reference import blur, levels, perlin


def doc(nodes, outputs, seed=42):
    for i, n in enumerate(nodes):
        n.setdefault("id", f"n{i}")
        n.setdefault("inputs", {})
        n.setdefault("params", {})
    return {"patina_ir": 1, "kind": "material", "seed": seed, "wrap": True,
            "nodes": nodes, "outputs": outputs}


CHAIN = dict(
    nodes=[{"type": "perlin", "version": 2, "params": {"freq": 8, "seed": 3}},
           {"type": "blur", "version": 1, "params": {"sigma": 0.03}, "inputs": {"x": "n0.out"}},
           {"type": "levels", "version": 1,
            "params": {"in_lo": 0.3, "in_hi": 0.7, "gamma": 1.5, "out_lo": 0.1, "out_hi": 0.9},
            "inputs": {"x": "n1.out"}}],
    outputs={"height": "n2.out"})


@pytest.fixture(scope="module")
def ev(gpu_device):
    return Evaluator(gpu_device)


@pytest.mark.parametrize("size", [64, 256])
def test_chain_matches_numpy(ev, size):
    d = doc(**CHAIN)
    r = ev.evaluate(d, size=(size, size), outputs=["height", "n0.out", "n1"])
    ctx = Context((size, size), 42)
    p = perlin.perlin(ctx, {}, {"freq": 8, "seed": 3})["out"]
    b = blur.blur(ctx, {"x": p}, {"sigma": 0.03 * size})["out"]
    lv = levels.levels(ctx, {"x": b}, {"in_lo": 0.3, "in_hi": 0.7, "gamma": 1.5,
                                       "out_lo": 0.1, "out_hi": 0.9})["out"]
    assert np.abs(r.fields["n0.out"] - p).max() < 1e-5
    assert np.abs(r.fields["n1"] - b).max() < 1e-4
    assert np.abs(r.fields["height"] - lv).max() < 1e-4
    assert r.fields["height"].shape == (size, size) and r.fields["height"].dtype == np.float32


def test_module_api_default_outputs_and_adapter(gpu_device):
    r = evaluate(doc(**CHAIN), size=(64, 64), device=gpu_device)
    assert list(r.fields) == ["height"]
    assert r.adapter and r.timings is None and r.warnings == []


def test_profile_gives_per_node_timings(ev):
    r = ev.evaluate(doc(**CHAIN), size=(64, 64), profile=True)
    assert {"n0", "n1", "n2", "total"} <= set(r.timings)
    assert all(v >= 0 for v in r.timings.values())


def test_lazy_only_needed_nodes_run(ev):
    nodes = CHAIN["nodes"] + [{"type": "blur", "params": {"sigma": 0.2}, "inputs": {"x": "n0.out"}}]
    r = ev.evaluate(doc(nodes, {"a": "n0.out"}), size=(64, 64))
    assert r.stats["nodes"] == 1 and r.stats["passes"] == 1


def test_nodes_that_do_the_same_run_once(ev):
    """Also those that read twins; another setting or another input makes another node."""
    more = [{"type": "perlin", "version": 2, "params": {"seed": 3, "freq": 8}},
            {"type": "blur", "version": 1, "params": {"sigma": 0.03}, "inputs": {"x": "n3"}},
            {"type": "blur", "version": 1, "params": {"sigma": 0.04}, "inputs": {"x": "n3.out"}},
            {"type": "perlin", "version": 2, "params": {"freq": 8, "seed": 4}}]
    r = ev.evaluate(doc(CHAIN["nodes"] + more, {"a": "n1.out", "b": "n4.out", "c": "n5.out", "d": "n6.out"}), size=(64, 64))
    assert r.stats["nodes"] == 4
    F = r.fields
    assert np.array_equal(F["a"], F["b"]) and not np.array_equal(F["a"], F["c"])
    alone = ev.evaluate(doc([more[0], {**more[2], "inputs": {"x": "n3.out"}}], {"c": "n5.out"}), size=(64, 64)).fields["c"]
    assert np.array_equal(alone, F["c"])


def test_seed_override_and_determinism(ev):
    d = doc(**CHAIN)
    a = ev.evaluate(d, size=(64, 64)).fields["height"]
    b = ev.evaluate(d, size=(64, 64)).fields["height"]
    c = ev.evaluate(d, size=(64, 64), seed=7).fields["height"]
    assert a.tobytes() == b.tobytes()
    assert not np.array_equal(a, c)


def test_liveness_pool_reuses_textures(gpu_device):
    ev = Evaluator(gpu_device)
    nodes = [{"type": "perlin", "params": {"freq": 4}}]
    for i in range(12):
        nodes.append({"type": "levels", "params": {"gamma": 1.1}, "inputs": {"x": f"n{i}.out"}})
    ev.evaluate(doc(nodes, {"out": "n12.out"}), size=(64, 64))
    # a chain needs two live textures at a time, plus nothing else
    assert ev.pool.created == 2
    assert ev.pool.peak == 2 * 64 * 64 * 4


def test_budget_flushes_and_evicts_other_sizes(gpu_device):
    # sigma 0.2 at 128 -> decimated path with 32x32 temporaries; budget fits three
    # 128 Gray textures, so the evaluator must submit and destroy free ones to go on.
    tex = 128 * 128 * 4
    ev = Evaluator(gpu_device, budget=3 * tex)
    nodes = [{"type": "perlin", "params": {"freq": 4}},
             {"type": "blur", "params": {"sigma": 0.2}, "inputs": {"x": "n0.out"}},
             {"type": "levels", "params": {"gamma": 2.0}, "inputs": {"x": "n1.out"}},
             {"type": "blur", "params": {"sigma": 0.01}, "inputs": {"x": "n2.out"}}]
    ref = Evaluator(gpu_device).evaluate(doc(nodes, {"o": "n3.out"}), size=(128, 128))
    r = ev.evaluate(doc(nodes, {"o": "n3.out"}), size=(128, 128))
    assert r.fields["o"].tobytes() == ref.fields["o"].tobytes()
    assert ev.pool.peak <= 3 * tex
    assert r.stats["submits"] >= 2


def test_budget_exceeded_is_e505(gpu_device):
    ev = Evaluator(gpu_device, budget=64 * 64 * 4)
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(doc(**CHAIN), size=(64, 64))
    assert e.value.diagnostics[0]["code"] == "E505"


@pytest.mark.parametrize("nodes,code", [
    ([{"type": "nope"}], "E216"),
    ([{"type": "levels"}], "E203"),
    ([{"type": "perlin", "params": {"freq": 0}}], "E205"),
    ([{"type": "perlin", "params": {"bogus": 1}}], "E205"),
    ([{"type": "levels", "inputs": {"x": "n1.out"}}, {"type": "perlin"}], "E216"),
    ([{"type": "perlin", "version": 9}], "E216"),
])
def test_bad_documents(ev, nodes, code):
    target = next((i for i, n in enumerate(nodes) if n.get("inputs")), len(nodes) - 1)
    d = doc(nodes, {"o": f"n{target}.out"})
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(d, size=(64, 64))
    assert e.value.diagnostics[0]["code"] == code
    assert e.value.diagnostics[0]["severity"] == "error"


def test_nan_is_traced_to_first_bad_node(ev):
    bad = np.full((64, 64), 0.5, np.float32)
    bad[3, 5] = np.nan
    nodes = [{"type": "perlin"},
             {"type": "__feed__"},
             {"type": "blur", "params": {"sigma": 0.02}, "inputs": {"x": "n1.out"}},
             {"type": "blur", "params": {"sigma": 0.02}, "inputs": {"x": "n2.out"}}]
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(doc(nodes, {"o": "n3.out"}), size=(64, 64), feeds={"n1": {"out": bad}})
    d = e.value.diagnostics[0]
    assert d["code"] == "E501" and d["node"] == "n1"


def test_colour_feed_round_trip(ev):
    rgb = np.random.default_rng(0).random((32, 32, 3), dtype=np.float32)
    r = ev.evaluate(doc([{"type": "__feed__"}], {"c": "n0.out"}), size=(32, 32),
                    feeds={"n0": {"out": rgb}})
    out = r.fields["c"]
    assert out.shape == (32, 32, 4)
    assert np.array_equal(out[..., :3], rgb) and (out[..., 3] == 1).all()


def test_oversize_document_is_e217(ev):
    from patina.core.evaluator import MAX_IR_NODES

    nodes = [{"type": "const_gray", "params": {"value": 0.5}} for _ in range(MAX_IR_NODES + 1)]
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(doc(nodes, {"o": "n0.out"}), size=(64, 64))
    assert e.value.diagnostics[0]["code"] == "E217"


@pytest.mark.parametrize("size", [(1024, 16), (1000, 1000), (64, 128), (96, 96)])
def test_size_must_be_a_square_power_of_two(ev, size):
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(doc(**CHAIN), size=size)
    assert e.value.diagnostics[0]["code"] == "E205"


def test_atlas_mode_is_refused(ev):
    d = doc(**CHAIN)
    d["wrap"] = False
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(d, size=(64, 64))
    assert e.value.diagnostics[0]["code"] == "E302"


@pytest.mark.parametrize("seed,doc_seed", [(-1, 0), (2**32, 0), (1.5, 0), (None, -1), (None, 2**32),
                                           (None, "7"), (True, 0)])
def test_seed_out_of_range_is_e205(ev, seed, doc_seed):
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(doc(**CHAIN, seed=doc_seed), size=(64, 64), seed=seed)
    assert e.value.diagnostics[0]["code"] == "E205"
    ev.evaluate(doc(**CHAIN, seed=2**32 - 1), size=(64, 64))  # the top of the range is fine


def test_render_time_errors_name_the_node(gpu_device):
    ev = Evaluator(gpu_device, budget=64 * 64 * 4 * 2)
    with pytest.raises(EvaluationError) as e:
        ev.evaluate(doc(**CHAIN), size=(64, 64))
    assert e.value.diagnostics[0]["code"] == "E505" and e.value.diagnostics[0]["node"] in ("n1", "n2")


def test_concurrent_evaluations_are_serialised(ev):
    import threading

    want = ev.evaluate(doc(**CHAIN), size=(64, 64)).fields["height"]
    errors, results = [], []

    def run():
        try:
            for _ in range(3):
                results.append(ev.evaluate(doc(**CHAIN), size=(64, 64)).fields["height"])
        except Exception as ex:  # noqa: BLE001
            errors.append(ex)

    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and len(results) == 12
    assert all(np.array_equal(r, want) for r in results)


def test_readback_buffer_kept_only_up_to_the_cap(gpu_device):
    """The mappable readback buffer is reused between calls only while a call needs at most
    readback_keep_max bytes; a larger call gets its own buffer, released after the call, and the
    kept one stays (so the process never holds more than the cap between calls)."""
    from patina.core import evaluator as E

    assert E.READBACK_KEEP_MAX == 256 << 20
    ev = Evaluator(gpu_device)
    d = doc(**CHAIN)
    small = ev.evaluate(d, size=(64, 64), outputs=["height"]).fields["height"]   # 16 KiB
    kept = ev._readback_buf
    assert kept is not None and kept.size >= 64 * 64 * 4
    assert ev.evaluate(d, size=(64, 64), outputs=["height"]).fields["height"].tobytes() == small.tobytes()
    assert ev._readback_buf is kept                      # reused
    ev.readback_keep_max = 128 * 128 * 4 - 1             # a 128 px Gray field is over the cap
    big = ev.evaluate(d, size=(128, 128), outputs=["height"]).fields["height"]
    assert big.shape == (128, 128) and big.flags.writeable and np.isfinite(big).all()
    assert ev._readback_buf is kept and kept.size < 128 * 128 * 4   # not grown, not replaced
    ref = Evaluator(gpu_device).evaluate(d, size=(128, 128), outputs=["height"]).fields["height"]
    assert big.tobytes() == ref.tobytes()
    ev2 = Evaluator(gpu_device)
    ev2.readback_keep_max = 0
    ev2.evaluate(d, size=(64, 64), outputs=["height"])
    assert ev2._readback_buf is None
