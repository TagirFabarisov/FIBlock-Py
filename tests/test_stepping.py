"""One step of a campaign: each fault event is asked once, chained faults resolve through the trigger inputs only.

A fault event must be asked at most once per injector per step, whatever the
other injectors of the campaign do in that step. Otherwise an event that draws
a random number per step (``FailureProbability``, ``FailureRate``) would get a
second chance to activate whenever any injector produced a record, and its
activation probability would depend on the activity of unrelated injectors.

The expected activation times marked "version 0.2.0" below were computed with
version 0.2.0, before the stepping was corrected in 0.3.0; they cover the
campaigns whose random realisation the correction does not change.
"""
import math

import pytest

from fiblock import (Bias, Campaign, ConstantTime, Deterministic, FailureProbability, FailureRate, FaultEvent,
                     FaultInjector, InfiniteTime, MeanTimeToFailure, MeanTimeToRepair, Never, Once, Trigger)
from fiblock.core.rng import derived_rng


class Counting(FaultEvent):
    """An event that never activates and notes the time of every call of ``poll``."""

    def __init__(self):
        self.polls = []

    def poll(self, ctx):
        self.polls.append(ctx.t)
        return None


def busy(name="busy"):
    """An injector that produces a deactivation and an activation record on every step."""
    return FaultInjector(Bias(1.0), FailureProbability(1.0), Once(), name=name)


def run(campaign, steps, dt=1.0):
    for k in range(steps):
        campaign.advance(k * dt)
    return campaign


def activations(campaign, name):
    return [r.time for r in campaign.log.filter(injector=name, kind="activation")]


def first_activation(event, seed, steps, dt=1.0, with_busy=False):
    """Time of the first activation of an injector named "f", alone or next to a busy injector (None if none)."""
    points = {"x": FaultInjector(Bias(1.0), event, InfiniteTime(), name="f")}
    if with_busy:
        points["y"] = busy()
    times = activations(run(Campaign(points, seed=seed), steps, dt), "f")
    return times[0] if times else None


def one_draw_per_dormant_step(seed, name, probability, duration, steps):
    """Activation times of a repeating per-step event with a constant duration, computed directly from the
    injector's own random stream with exactly one draw in every step in which the injector is dormant."""
    rng, _ = derived_rng(seed, name)
    times, active_since = [], None
    for k in range(steps):
        t = float(k)
        if active_since is not None and t >= active_since + duration:
            active_since = None
        if active_since is None and rng.random() < probability:
            active_since = t
            times.append(t)
    return times


# ------------------------------------------------------- one poll of the event per step
def test_event_is_polled_exactly_once_per_step_whatever_other_injectors_do():
    event = Counting()
    src = FaultInjector(Bias(1.0), Deterministic(3.0), ConstantTime(2.0), name="src")
    c = Campaign({"x": FaultInjector(Bias(1.0), event, InfiniteTime(), name="quiet"),
                  "y": busy(),
                  "z": [src, FaultInjector(Bias(1.0), Never(), Once(), trigger=Trigger(by="src"), name="chained")]}, seed=1)
    run(c, 10)
    assert len(c.log.filter(injector="busy")) >= 18, "the busy injector must produce records on every step"
    assert event.polls == [float(t) for t in range(10)], "one poll per step, not one more per record of another injector"


def test_manual_activation_and_deactivation_do_not_poll_the_events():
    event = Counting()
    c = Campaign({"x": FaultInjector(Bias(1.0), event, InfiniteTime(), name="quiet"),
                  "y": FaultInjector(Bias(1.0), Never(), InfiniteTime(), name="manual")}, seed=1)
    c.advance(0.0)
    c.activate("manual")
    c.deactivate("manual")
    c.activate("manual")
    assert event.polls == [0.0]
    c.advance(1.0)
    c.deactivate("manual")
    assert event.polls == [0.0, 1.0]
    assert [r.source for r in c.log.filter(injector="manual")] == ["manual"] * 4


def test_event_of_a_chained_injector_is_polled_at_most_once_per_step():
    event = Counting()
    src = FaultInjector(Bias(1.0), Deterministic(2.0), Once(), name="src")
    late = FaultInjector(Bias(1.0), Deterministic(6.0), Once(), name="late")
    dep = FaultInjector(Bias(1.0), event, ConstantTime(2.0), trigger=Trigger(by=["src", "late"]), name="dep")
    dep2 = FaultInjector(Bias(1.0), Never(), Once(), trigger=Trigger(by="dep"), name="dep2")
    c = Campaign({"a": [src, late], "b": dep, "c": dep2, "d": busy()}, seed=1)
    run(c, 10)
    assert activations(c, "dep") == [2.0, 6.0] and activations(c, "dep2") == [2.0, 6.0]
    # dormant at 0, 1, 2 (forced at 2 after its event was asked), active at 3, expires at 4, forced again at 6,
    # active at 7, expires at 8
    assert event.polls == [0.0, 1.0, 2.0, 4.0, 5.0, 6.0, 8.0, 9.0]


def test_standalone_injector_polls_its_event_once_per_step():
    event = Counting()
    inj = FaultInjector(Bias(1.0), event, Once(), seed=1)
    for t in range(4):
        inj.step(float(t))
    assert event.polls == [0.0, 1.0, 2.0, 3.0]
    assert inj.poll() is None and len(event.polls) == 5, "poll() still asks the event when the host calls it directly"
    assert inj.poll_trigger() is None and len(event.polls) == 5, "poll_trigger() does not"


# ------------------------------------------------- stochastic events: independence
N_CAMPAIGNS = 250


def within_sampling_error(fraction, expected, n=N_CAMPAIGNS):
    """Within four standard errors of a proportion estimated from ``n`` independent campaigns."""
    return abs(fraction - expected) < 4.0 * math.sqrt(expected * (1.0 - expected) / n)


def test_failure_probability_does_not_depend_on_other_injectors_records():
    p, steps = 0.003, 200
    alone = [first_activation(FailureProbability(p), s, steps) for s in range(N_CAMPAIGNS)]
    together = [first_activation(FailureProbability(p), s, steps, with_busy=True) for s in range(N_CAMPAIGNS)]
    assert alone == together, "same seed, same activation time, whatever the other injector does"
    one_draw = 1.0 - (1.0 - p) ** steps                    # 0.45; two draws per step would give 0.70
    two_draws = 1.0 - (1.0 - p) ** (2 * steps)
    fraction = sum(t is not None for t in together) / N_CAMPAIGNS
    assert within_sampling_error(fraction, one_draw) and not within_sampling_error(fraction, two_draws)


def test_failure_rate_does_not_depend_on_other_injectors_records():
    lam, steps, dt = 0.006, 200, 0.5
    alone = [first_activation(FailureRate(lam), s, steps, dt) for s in range(N_CAMPAIGNS)]
    together = [first_activation(FailureRate(lam), s, steps, dt, with_busy=True) for s in range(N_CAMPAIGNS)]
    assert alone == together, "same seed, same activation time, whatever the other injector does"
    exposure = (steps - 1) * dt                            # no draw on the first step, whose length is zero
    one_draw = 1.0 - math.exp(-lam * exposure)             # 0.45; two draws per step would give 0.70
    two_draws = 1.0 - math.exp(-2.0 * lam * exposure)
    fraction = sum(t is not None for t in together) / N_CAMPAIGNS
    assert within_sampling_error(fraction, one_draw) and not within_sampling_error(fraction, two_draws)


def test_repeating_per_step_event_draws_once_in_every_dormant_step():
    """Also in the step in which its own effect expires, and next to an injector that produces records on every step."""
    for seed in (1, 2, 3):
        expected = one_draw_per_dormant_step(seed, "f", 0.02, 5.0, 600)
        assert len(expected) >= 5
        for with_busy in (False, True):
            points = {"x": FaultInjector(Bias(1.0), FailureProbability(0.02), ConstantTime(5.0), name="f")}
            if with_busy:
                points["y"] = busy()
            assert activations(run(Campaign(points, seed=seed), 600), "f") == expected


def test_chained_injector_with_a_stochastic_event_gets_no_extra_draw_from_the_chain():
    """Forced once by its source at t=2 for 3 time units; apart from that its own event draws once per dormant step."""
    seed, p, steps = 5, 0.02, 600
    rng, _ = derived_rng(seed, "dep")
    expected, active_since = [], None
    for k in range(steps):
        t = float(k)
        if active_since is not None and t >= active_since + 3.0:
            active_since = None
        if active_since is None:
            if rng.random() < p or t == 2.0:               # the event is asked first, then the source forces it
                active_since = t
                expected.append(t)
    src = FaultInjector(Bias(1.0), Deterministic(2.0), InfiniteTime(), name="src")
    dep = FaultInjector(Bias(1.0), FailureProbability(p), ConstantTime(3.0), trigger=Trigger(by="src"), name="dep")
    c = run(Campaign({"x": src, "y": dep, "z": busy()}, seed=seed), steps)
    assert activations(c, "dep") == expected and expected[0] == 2.0 and len(expected) >= 5
    assert c.log.filter(injector="dep", kind="activation")[0].source == "trigger:src"


# ------------------------------------ realisations that the correction does not change
PROBABILITY_FIRST = {1: 3.0, 2: 223.0, 3: 146.0, 4: 90.0, 5: 84.0, 6: 6.0}      # version 0.2.0
RATE_FIRST = {1: 2.0, 2: 112.0, 3: 73.5, 4: 45.5, 5: 42.5, 6: 3.5}              # version 0.2.0


def test_single_injector_first_activation_is_as_in_version_0_2_0():
    for seed, expected in PROBABILITY_FIRST.items():
        assert first_activation(FailureProbability(0.01), seed, 400) == expected
        c = Campaign({"x": FaultInjector(Bias(1.0), FailureProbability(0.01, repeat=False), ConstantTime(5.0), name="f")},
                     seed=seed)
        assert activations(run(c, 400), "f") == [expected]
    for seed, expected in RATE_FIRST.items():
        assert first_activation(FailureRate(0.02), seed, 400, dt=0.5) == expected


def test_single_injector_with_drawn_failure_and_repair_times_is_as_in_version_0_2_0():
    c = Campaign({"x": FaultInjector(Bias(1.0), MeanTimeToFailure(40.0), MeanTimeToRepair(8.0), name="f")}, seed=1)
    assert activations(run(c, 600), "f") == [6.0, 45.0, 66.0, 107.0, 122.0, 181.0, 212.0, 228.0, 262.0, 326.0, 445.0,
                                             484.0, 567.0]                      # version 0.2.0


def test_two_injectors_whose_records_miss_the_dormant_steps_are_as_in_version_0_2_0():
    """The deterministic injector acts only at 300, when the stochastic one has long been active."""
    for seed, expected in PROBABILITY_FIRST.items():
        c = Campaign({"x": FaultInjector(Bias(1.0), FailureProbability(0.01), InfiniteTime(), name="f"),
                      "y": FaultInjector(Bias(1.0), Deterministic(300.0), ConstantTime(5.0), name="d")}, seed=seed)
        run(c, 400)
        assert activations(c, "f") == [expected] and activations(c, "d") == [300.0]


def test_two_injectors_with_drawn_activation_times_are_as_in_version_0_2_0():
    """Events that draw their activation time in advance draw nothing when polled, so coinciding records never mattered."""
    c = Campaign({"x": FaultInjector(Bias(1.0), MeanTimeToFailure(15.0), MeanTimeToRepair(4.0), name="a"),
                  "y": FaultInjector(Bias(1.0), MeanTimeToFailure(25.0), ConstantTime(3.0), name="b")}, seed=1)
    run(c, 200)
    assert activations(c, "a") == [9.0, 15.0, 20.0, 26.0, 29.0, 49.0, 75.0, 110.0, 128.0, 138.0, 155.0, 179.0,
                                   188.0]                                       # version 0.2.0
    assert activations(c, "b") == [18.0, 30.0, 62.0, 105.0, 188.0, 195.0]       # version 0.2.0


# ------------------------------------------------------------- deterministic events
def test_deterministic_activates_once_at_the_first_step_reached_also_next_to_other_activations():
    c = Campaign({"x": FaultInjector(Bias(1.0), Deterministic(2.5), ConstantTime(2.0), name="d1"),
                  "y": FaultInjector(Bias(1.0), Deterministic(2.5), ConstantTime(4.0), name="d2"),
                  "z": FaultInjector(Bias(1.0), Deterministic(3.0), Once(), name="d3"),
                  "w": busy()}, seed=1)
    run(c, 12)
    assert [activations(c, n) for n in ("d1", "d2", "d3")] == [[3.0], [3.0], [3.0]]
    assert [r.time for r in c.log.filter(injector="d1", kind="deactivation")] == [5.0]
    assert [r.time for r in c.log.filter(injector="d2", kind="deactivation")] == [7.0]


# ------------------------------------------------------------------- chained faults
def test_trigger_without_delay_activates_in_the_step_of_its_source():
    src = FaultInjector(Bias(1.0), FailureProbability(0.05, repeat=False), ConstantTime(3.0), name="src")
    dep = FaultInjector(Bias(1.0), Never(), ConstantTime(3.0), trigger=Trigger(by="src"), name="dep")
    c = run(Campaign({"y": dep, "x": src}, seed=3), 200)
    assert len(activations(c, "src")) == 1 and activations(c, "dep") == activations(c, "src")
    assert c.log.filter(injector="dep", kind="activation")[0].source == "trigger:src"


def test_trigger_with_delay_activates_at_the_first_step_at_or_after_the_delayed_time():
    src = FaultInjector(Bias(1.0), Deterministic(1.0), InfiniteTime(), name="src")
    dep = FaultInjector(Bias(1.0), Never(), InfiniteTime(), trigger=Trigger(by="src", delay=1.75), name="dep")
    c = run(Campaign({"x": src, "y": dep}, seed=1), 16, dt=0.5)
    rec = c.log.filter(injector="dep", kind="activation")
    assert [r.time for r in rec] == [3.0] and rec[0].sampled["scheduled_time"] == 2.75


def test_chain_of_three_with_and_without_delay():
    a = FaultInjector(Bias(1.0), Deterministic(1.0), InfiniteTime(), name="a")
    b = FaultInjector(Bias(1.0), Never(), InfiniteTime(), trigger=Trigger(by="a"), name="b")
    cc = FaultInjector(Bias(1.0), Never(), InfiniteTime(), trigger=Trigger(by="b", delay=2.0), name="c")
    d = FaultInjector(Bias(1.0), Never(), InfiniteTime(), trigger=Trigger(by="c"), name="d")
    c = run(Campaign({"w": d, "z": cc, "y": b, "x": a}, seed=1), 6)           # deliberately reversed order
    assert [(r.injector, r.time) for r in c.log] == [("a", 1.0), ("b", 1.0), ("c", 3.0), ("d", 3.0)]


def test_manual_activation_drives_the_chain_in_the_same_step():
    a = FaultInjector(Bias(1.0), Never(), InfiniteTime(), name="a")
    b = FaultInjector(Bias(1.0), Never(), InfiniteTime(), trigger=Trigger(by="a"), name="b")
    cc = FaultInjector(Bias(1.0), Never(), InfiniteTime(), trigger=Trigger(by="b"), name="c")
    c = Campaign({"x": a, "y": b, "z": cc}, seed=1)
    c.advance(0.0)
    c.activate("a", t=4.0)
    assert [(r.injector, r.time, r.source) for r in c.log] == [("a", 4.0, "manual"), ("b", 4.0, "trigger:a"),
                                                              ("c", 4.0, "trigger:b")]


def test_trigger_listens_to_activations_only_not_to_deactivations():
    src = FaultInjector(Bias(1.0), Deterministic(1.0), ConstantTime(3.0), name="src")
    dep = FaultInjector(Bias(1.0), Never(), Once(), trigger=Trigger(by="src"), name="dep")
    c = run(Campaign({"x": src, "y": dep}, seed=1), 8)
    assert [r.time for r in c.log.filter(injector="src", kind="deactivation")] == [4.0]
    assert activations(c, "dep") == [1.0], "forced once by the activation; the deactivation at t=4 forces nothing"


def test_trigger_probability_is_sampled_once_per_delivered_record():
    def forced(seed, with_busy):
        points = {"x": FaultInjector(Bias(1.0), Deterministic(2.0), InfiniteTime(), name="src"),
                  "y": FaultInjector(Bias(1.0), Never(), InfiniteTime(), trigger=Trigger(by="src", probability=0.5),
                                     name="dep")}
        if with_busy:
            points["z"] = busy()
        return activations(run(Campaign(points, seed=seed), 6), "dep")
    alone = [forced(s, False) for s in range(200)]
    assert alone == [forced(s, True) for s in range(200)], "more records in the step must not give more chances"
    assert all(a in ([], [2.0]) for a in alone)
    assert within_sampling_error(sum(bool(a) for a in alone) / 200, 0.5, n=200)


def test_mutual_triggers_end_within_the_step():
    a = FaultInjector(Bias(1.0), Deterministic(0.0), Once(), trigger=Trigger(by="b"), name="a")
    b = FaultInjector(Bias(1.0), Never(), Once(), trigger=Trigger(by="a"), name="b")
    c = run(Campaign({"x": a, "y": b}, seed=1), 5)
    for name in ("a", "b"):
        times = activations(c, name)
        assert times and len(times) == len(set(times)), "at most one activation of an injector per step"
