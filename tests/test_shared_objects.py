"""One fault type, event, effect or trigger object given to two injectors.

These objects keep run-time state for one injector. Up to version 0.3.0 two
injectors that were given the same object disturbed each other without any
report; with a shared ``Deterministic`` event the second injector never
activated. Since 0.3.1 an injector uses the object it is given and an injector
that already used it continues with a copy of its own, so every injector
behaves as if it had been given separate objects.

The reference values in ``test_nothing_shared_gives_the_realisation_of_version_0_3_0``
(and in ``reference_campaign.py``) were computed with version 0.3.0, before
the correction (NumPy 1.22.0, 2.0.2 and 2.5.5 gave the same values).
"""
import copy
import gc
import pickle

import pytest

import reference_campaign
from fiblock import (MISSING, Bias, Campaign, ConstantTime, Delay, Deterministic, Drift, DurationDistribution,
                     Exponential, FailureProbability, FailureRate, FailureTimeDistribution, FaultInjector, FaultType,
                     Freeze, InfiniteTime, MeanTimeToFailure, MeanTimeToRepair, Mixture, Never, Noise, Normal, Once,
                     PacketLoss, Trigger, Uniform, Weibull)


# ------------------------------------------------------------------ helpers
def realisation(points, seed=11, steps=300):
    """Everything a run of a campaign produces: the fault records and the values leaving every point."""
    campaign = Campaign(points, seed=seed)
    values = []
    for k in range(steps):
        campaign.advance(float(k))
        values.append(tuple(campaign.apply(p, float(k) + (100.0 if p == "q" else 0.0)) for p in campaign.points()))
    records = [(r.injector, r.kind, r.time, sorted((k, str(v)) for k, v in r.sampled.items())) for r in campaign.log.faults()]
    return records, values


def pair(fault=lambda: Bias(1.0), event=lambda: MeanTimeToFailure(20.0), effect=lambda: MeanTimeToRepair(6.0), share=()):
    """Two injectors "a" at point "p" and "b" at point "q"; the roles named in ``share`` get one object for both."""
    common = {"fault": fault(), "event": event(), "effect": effect()}
    make = {"fault": fault, "event": event, "effect": effect}

    def injector(name):
        parts = {role: common[role] if role in share else make[role]() for role in make}
        return FaultInjector(parts["fault"], parts["event"], parts["effect"], name=name)
    return {"p": injector("a"), "q": injector("b")}


def activation_times(campaign, name):
    return [r.time for r in campaign.log.filter(kind="activation", injector=name)]


# ------------------------------------------------------- the reported defect
def test_two_injectors_given_the_same_event_and_effect_both_activate_in_a_campaign():
    window = dict(event=Deterministic(600.0), effect=ConstantTime(300.0))
    a = FaultInjector(Bias(1), name="a", **window)
    b = FaultInjector(Bias(1), name="b", **window)
    campaign = Campaign({"p": a, "q": b}, seed=1)
    seen = []
    for t in range(0, 1200, 60):
        campaign.advance(float(t))
        seen.append((campaign.apply("p", 0.0), campaign.apply("q", 0.0)))
    assert activation_times(campaign, "a") == [600.0] and activation_times(campaign, "b") == [600.0]
    assert [r.time for r in campaign.log.filter(kind="deactivation")] == [900.0, 900.0]
    assert seen == [(1.0, 1.0) if 600 <= t < 900 else (0.0, 0.0) for t in range(0, 1200, 60)]


def test_two_injectors_given_the_same_event_and_effect_both_activate_on_their_own():
    window = dict(event=Deterministic(600.0), effect=ConstantTime(300.0))
    a = FaultInjector(Bias(1), name="a", seed=1, **window)
    b = FaultInjector(Bias(1), name="b", seed=2, **window)
    for t in range(0, 1200, 60):
        a.step(float(t))
        b.step(float(t))
    assert a.injection_points == [600.0] and b.injection_points == [600.0]
    assert a.t_deactivated == 900.0 and b.t_deactivated == 900.0


# ------------------------------------------------------------- shared event
@pytest.mark.parametrize("event", [
    lambda: Deterministic(5.0),
    lambda: FailureProbability(0.05),
    lambda: FailureProbability(0.05, repeat=False),
    lambda: FailureRate(0.05),
    lambda: FailureRate(0.05, repeat=False),
    lambda: MeanTimeToFailure(30.0),
    lambda: MeanTimeToFailure(30.0, spread=5.0, repeat=False),
    lambda: FailureTimeDistribution(Weibull(2.0, 40.0), repeat=True),
    lambda: Never(),
], ids=["Deterministic", "FailureProbability", "FailureProbability-once", "FailureRate", "FailureRate-once",
        "MeanTimeToFailure", "MeanTimeToFailure-once", "FailureTimeDistribution", "Never"])
def test_a_shared_event_behaves_like_separate_events(event):
    shared = realisation(pair(event=event, effect=lambda: ConstantTime(3.0), share=("event",)))
    separate = realisation(pair(event=event, effect=lambda: ConstantTime(3.0)))
    assert shared == separate


# ------------------------------------------------------------ shared effect
@pytest.mark.parametrize("effect", [Once, lambda: ConstantTime(3.0), InfiniteTime, lambda: MeanTimeToRepair(5.0),
                                    lambda: MeanTimeToRepair(5.0, spread=1.0),
                                    lambda: DurationDistribution(Weibull(2.0, 6.0))],
                         ids=["Once", "ConstantTime", "InfiniteTime", "MeanTimeToRepair", "MeanTimeToRepair-normal",
                              "DurationDistribution"])
def test_a_shared_effect_behaves_like_separate_effects(effect):
    assert realisation(pair(effect=effect, share=("effect",))) == realisation(pair(effect=effect))


def test_a_shared_effect_with_a_drawn_duration_ends_each_fault_at_its_own_time():
    """Before 0.3.1 the duration drawn for the later activation replaced the one of the earlier."""
    repair = MeanTimeToRepair(10.0)
    a = FaultInjector(Bias(1.0), Deterministic(5.0), repair, name="a")
    b = FaultInjector(Bias(1.0), Deterministic(6.0), repair, name="b")
    campaign = Campaign({"p": a, "q": b}, seed=3)
    for k in range(200):
        campaign.advance(float(k))
    for name in ("a", "b"):
        start = campaign.log.filter(kind="activation", injector=name)[0]
        end = campaign.log.filter(kind="deactivation", injector=name)[0]
        assert end.time == pytest.approx(start.time + start.sampled["duration"], abs=1.0) and end.time >= start.time + start.sampled["duration"]
    assert a.effect is not b.effect and a.effect._current != b.effect._current


# -------------------------------------------------- shared fault type (state)
@pytest.mark.parametrize("fault", [Freeze, lambda: Delay(2.0), lambda: Delay(Uniform(1.0, 3.0)), lambda: Delay(2.0, gap="hold"),
                                   lambda: Bias(1.0), lambda: Drift(0.1), lambda: Noise(1.0), lambda: PacketLoss(0.5)],
                         ids=["Freeze", "Delay", "Delay-drawn", "Delay-hold", "Bias", "Drift", "Noise", "PacketLoss"])
def test_a_shared_fault_type_behaves_like_separate_fault_types(fault):
    assert realisation(pair(fault=fault, share=("fault",))) == realisation(pair(fault=fault))


def test_a_shared_freeze_holds_the_value_of_its_own_point():
    """Before 0.3.1 the second injector held the value last seen at the first injector's point."""
    freeze = Freeze()
    a = FaultInjector(freeze, Deterministic(2.0), ConstantTime(2.0), name="a")
    b = FaultInjector(freeze, Deterministic(2.0), ConstantTime(2.0), name="b")
    campaign = Campaign({"p": a, "q": b}, seed=1)
    out = []
    for k in range(5):
        campaign.advance(float(k))
        out.append((campaign.apply("p", 10.0 + k), campaign.apply("q", 20.0 + k)))
    assert out == [(10.0, 20.0), (11.0, 21.0), (11.0, 21.0), (11.0, 21.0), (14.0, 24.0)]


def test_a_shared_user_defined_fault_type_with_state_is_separated_too():
    class Counter(FaultType):
        """Adds the number of values it has corrupted so far (state kept in the object)."""
        def __init__(self, value=1.0):
            self.value = value
            self.seen = 0

        def reset(self):
            self.seen = 0

        def apply(self, value, ctx):
            self.seen += 1
            return value + self.value * self.seen

    counter = Counter()
    a = FaultInjector(counter, Deterministic(0.0), InfiniteTime(), name="a")
    b = FaultInjector(counter, Deterministic(0.0), InfiniteTime(), name="b")
    campaign = Campaign({"p": a, "q": b}, seed=1)
    out = [(campaign.apply("p", 0.0, t=float(k)), campaign.apply("q", 0.0)) for k in range(3)]
    assert out == [(1.0, 1.0), (2.0, 2.0), (3.0, 3.0)]


# ----------------------------------------------------------- shared trigger
def chained(shared, **trigger_parameters):
    source = FaultInjector(Bias(1.0), MeanTimeToFailure(15.0), Once(), name="src")
    trigger = Trigger(by="src", **trigger_parameters)
    a = FaultInjector(Bias(1.0), Never(), ConstantTime(2.0), trigger=trigger, name="a")
    b = FaultInjector(Bias(1.0), Never(), ConstantTime(2.0), name="b",
                      trigger=trigger if shared else Trigger(by="src", **trigger_parameters))
    return {"s": source, "p": a, "q": b}


@pytest.mark.parametrize("parameters", [{}, {"repeat": False}, {"delay": 3.0}, {"delay": Uniform(0.0, 6.0)},
                                        {"probability": 0.5}, {"delay": Exponential(0.5), "probability": 0.7}],
                         ids=["plain", "once", "fixed-delay", "drawn-delay", "probability", "delay-and-probability"])
def test_a_shared_trigger_behaves_like_separate_triggers(parameters):
    assert realisation(chained(True, **parameters)) == realisation(chained(False, **parameters))


def test_a_copy_of_a_trigger_still_refers_to_the_same_source_injector():
    """The source is given as an injector object that is only named when the campaign attaches it."""
    source = FaultInjector(Bias(1.0), Deterministic(3.0), Once())
    trigger = Trigger(by=source, delay=1.0)
    a = FaultInjector(Bias(1.0), Never(), Once(), trigger=trigger, name="a")
    b = FaultInjector(Bias(1.0), Never(), Once(), trigger=trigger, name="b")
    assert a.trigger is not b.trigger and a.trigger.by is source and b.trigger.by is source
    campaign = Campaign({"s": source, "p": a, "q": b}, seed=1)
    for k in range(8):
        campaign.advance(float(k))
    assert activation_times(campaign, "a") == [4.0] and activation_times(campaign, "b") == [4.0]
    assert campaign.log.filter(kind="activation", injector="b")[0].source == "trigger:Bias@s#0"


# ---------------------------------------------------- shared distributions
def test_shared_distribution_objects_are_harmless():
    """A distribution keeps no state: each injector draws from its own random stream through it."""
    e = Exponential(0.2)
    m = Mixture([Uniform(-1.0, 1.0), Normal(0.0, 3.0)], [0.8, 0.2])

    def campaign_points(shared):
        d = (lambda: e) if shared else (lambda: Exponential(0.2))
        n = (lambda: m) if shared else (lambda: Mixture([Uniform(-1.0, 1.0), Normal(0.0, 3.0)], [0.8, 0.2]))
        return {"p": [FaultInjector(Delay(d()), FailureTimeDistribution(d(), repeat=True), DurationDistribution(d()), name="a"),
                      FaultInjector(Noise(1.0, distribution=n()), Deterministic(5.0), ConstantTime(30.0), name="n1")],
                "q": [FaultInjector(Delay(d()), Never(), DurationDistribution(d()), trigger=Trigger(by="a", delay=d()), name="b"),
                      FaultInjector(Noise(1.0, distribution=n()), Deterministic(5.0), ConstantTime(30.0), name="n2")]}
    assert realisation(campaign_points(True)) == realisation(campaign_points(False))


# ------------------------------------------- sharing through copies and pickles
def test_a_deep_copy_of_a_mapping_of_injectors_built_from_shared_objects():
    window = dict(event=Deterministic(600.0), effect=ConstantTime(300.0))
    mapping = {"p": [FaultInjector(Bias(1), name="a", **window)], "q": [FaultInjector(Bias(1), name="b", **window)]}
    for _ in range(2):                                  # the mapping is a description that can be copied again and again
        campaign = Campaign(copy.deepcopy(mapping), seed=1)
        for t in range(0, 1200, 60):
            campaign.advance(float(t))
        assert activation_times(campaign, "a") == [600.0] and activation_times(campaign, "b") == [600.0]
    assert all(inj.activation_count == 0 for injs in mapping.values() for inj in injs), "the description itself was never run"


def test_sharing_that_a_deep_copy_or_a_pickle_preserves_is_separated():
    """Sharing can still arise after construction (``b.event = a.event``); copying the mapping preserves it."""
    a = FaultInjector(Freeze(), MeanTimeToFailure(20.0), MeanTimeToRepair(6.0), name="a")
    b = FaultInjector(Freeze(), MeanTimeToFailure(20.0), MeanTimeToRepair(6.0), name="b")
    b.fault, b.event, b.effect = a.fault, a.event, a.effect
    mapping = {"p": a, "q": b}
    separate = realisation(pair(fault=Freeze))
    for copied in (copy.deepcopy(mapping), pickle.loads(pickle.dumps(mapping))):
        assert copied["p"].event is not copied["q"].event and copied["p"].fault is not copied["q"].fault
        assert realisation(copied) == separate
    assert realisation(mapping) == separate, "and the original mapping is separated when its campaign resets it"


def test_a_copied_campaign_continues_independently_of_the_original():
    def build():
        return Campaign({"p": FaultInjector(Freeze(), MeanTimeToFailure(10.0), MeanTimeToRepair(4.0), name="a"),
                         "q": FaultInjector(Delay(2.0), FailureRate(0.05), DurationDistribution(Uniform(2.0, 5.0)), name="b")}, seed=5)

    def run(campaign, start, stop):
        return [(campaign.apply("p", float(k), t=float(k)), campaign.apply("q", float(k))) for k in range(start, stop)]

    whole = build()
    reference = run(whole, 0, 120)
    first = build()
    head = run(first, 0, 50)
    for fork in (copy.deepcopy(first), pickle.loads(pickle.dumps(first))):
        assert head + run(fork, 50, 120) == reference
    assert head + run(first, 50, 120) == reference


# ------------------------------------------------------------- the rule itself
def test_an_injector_uses_the_object_it_is_given_and_the_earlier_one_continues_with_a_copy():
    bias, event, effect = Bias(0.5), Deterministic(2.0), ConstantTime(3.0)
    a = FaultInjector(bias, event, effect, name="a")
    assert a.fault is bias and a.event is event and a.effect is effect, "nothing shared: the objects themselves"
    b = FaultInjector(bias, event, effect, name="b")
    assert b.fault is bias and b.event is event and b.effect is effect
    assert a.fault is not bias and a.event is not event and a.effect is not effect
    assert a.fault.value == 0.5 and a.event.time == 2.0 and a.effect.value == 3.0, "the copy has the same parameters"
    bias.value = 0.7                                      # reaches the injector that was given the object last
    a.fault.value = 0.9                                   # every injector can be addressed through its own objects
    campaign = Campaign({"p": a, "q": b}, seed=1)
    assert (campaign.apply("p", 0.0, t=2.0), campaign.apply("q", 0.0)) == (0.9, 0.7)


def test_the_copy_keeps_the_state_of_a_running_fault():
    a = FaultInjector(Freeze(), Deterministic(1.0), InfiniteTime(), name="a", seed=1)
    seen = []
    for k in range(3):
        a.step(float(k))
        seen.append(a.inject(10.0 + k).value)
    b = FaultInjector(a.fault, Deterministic(0.0), InfiniteTime(), name="b", seed=1)    # takes the object while a is active
    b.step(0.0)
    b.inject(99.0)
    a.step(3.0)
    seen.append(a.inject(13.0).value)
    assert seen == [10.0, 10.0, 10.0, 10.0], "a still holds the value it froze at t = 1"


def test_a_parameter_object_reused_for_one_campaign_after_another_keeps_reaching_the_newest_one():
    """A search that builds a new campaign per candidate from one fault-type object, and writes its value afterwards."""
    bias = Bias(0.0)
    seen, campaigns = [], []
    for candidate in (0.1, 0.2, 0.3):
        campaign = Campaign({"x": FaultInjector(bias, Deterministic(0.0), InfiniteTime())}, seed=1)
        campaigns.append(campaign)                       # earlier campaigns stay alive
        bias.value = candidate
        seen.append(campaign.apply("x", 0.0, t=0.0))
    assert seen == [0.1, 0.2, 0.3]
    assert [c.injectors[0].fault.value for c in campaigns] == [0.1, 0.2, 0.3], "the earlier ones kept what they had"


def test_one_campaign_reset_between_runs_keeps_its_objects():
    bias = Bias(0.0)
    campaign = Campaign({"x": FaultInjector(bias, Deterministic(0.0), InfiniteTime())}, seed=1)
    for candidate in (0.1, 0.2):
        bias.value = candidate
        campaign.reset()
        assert campaign.injectors[0].fault is bias and campaign.apply("x", 0.0, t=0.0) == candidate


def test_the_table_of_owners_keeps_no_object_alive():
    from fiblock.core import ownership
    before = len(ownership._OWNERS)
    injectors = [FaultInjector(Freeze(), Deterministic(1.0), ConstantTime(1.0), trigger=Trigger(by="x")) for _ in range(50)]
    assert len(ownership._OWNERS) == before + 200
    assert ownership.owner_of(injectors[0].event) is injectors[0]
    event = injectors[0].event
    del injectors
    gc.collect()
    assert ownership.owner_of(event) is None, "its injector no longer exists"
    del event
    gc.collect()
    assert len(ownership._OWNERS) == before


def test_an_object_that_cannot_be_copied_gives_a_clear_error():
    class Uncopyable(FaultType):
        def __init__(self, value=0.0):
            self.value = value

        def __deepcopy__(self, memo):
            raise RuntimeError("holds an open device")

        def apply(self, value, ctx):
            return value

    fault = Uncopyable()
    first = FaultInjector(fault, Never(), InfiniteTime(), name="first")
    with pytest.raises(TypeError, match="used by two injectors and could not be copied"):
        FaultInjector(fault, Never(), InfiniteTime(), name="second")
    assert first.fault is fault


# --------------------------------- nothing shared: the realisation is unchanged
def test_nothing_shared_gives_the_realisation_of_version_0_3_0():
    campaign = reference_campaign.build()
    values = reference_campaign.run(campaign)
    assert reference_campaign.times(campaign, "activation") == reference_campaign.ACTIVATION_TIMES
    assert reference_campaign.times(campaign, "deactivation") == reference_campaign.DEACTIVATION_TIMES
    first = {n: campaign.log.filter(kind="activation", injector=n)[0].sampled for n in ("wear", "rate", "late", "mttf")}
    assert first["wear"] == pytest.approx({"activation_time": 23.0, "scheduled_time": 22.72129652058502,
                                           "time_to_failure": 22.72129652058502, "duration": 2.253375967952252}, rel=1e-12)
    assert first["rate"] == pytest.approx({"activation_time": 32.0, "rate": 0.03, "step_probability": 0.029554466451491845,
                                           "duration": 2.6308684239115694}, rel=1e-12)
    assert first["late"]["trigger_source"] == "wear"
    assert [first["late"][k] for k in ("scheduled_time", "trigger_delay", "duration", "delay")] == pytest.approx(
        [23.202845898233175, 0.20284589823317467, 5.0, 2.5605232504198696], rel=1e-12)
    assert first["mttf"]["time_to_failure"] == pytest.approx(23.323168230849923, rel=1e-12)
    assert sum(sensor for sensor, _, _ in values) == pytest.approx(748.3849412077194, rel=1e-12)
    assert sum(1 for _, bus, _ in values if bus is MISSING) == 30
    assert sum(bus for _, bus, _ in values if bus is not MISSING) == 39085.0


def test_nothing_shared_keeps_every_object_that_was_given():
    campaign = reference_campaign.build()
    before = [(inj.fault, inj.event, inj.effect, inj.trigger) for inj in campaign.injectors]
    for k in range(50):
        campaign.advance(float(k))
    campaign.reset()
    after = [(inj.fault, inj.event, inj.effect, inj.trigger) for inj in campaign.injectors]
    assert all(x is y for row, col in zip(before, after) for x, y in zip(row, col))
