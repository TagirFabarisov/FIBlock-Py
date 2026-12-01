"""A seeded campaign with a stored realisation, used to compare environments.

Run as a script it prints, as one line of JSON, the activation times of every
injector and a few of the values that were drawn. The same seed must give the
same line in every process, with every supported Python and NumPy version and
on every operating system; ``ACTIVATION_TIMES`` is what version 0.3.0 gave
(with NumPy 1.22.0, 2.0.2 and 2.5.5), and no later version may change it for
this campaign, in which no object is shared between injectors.

The campaign uses every kind of random draw the library makes: a failure time
from a distribution, a rate, a probability per step, a mean time to failure;
drawn durations; noise, packet loss and a drawn delay; a trigger with a drawn
delay and a probability.
"""
import json

from fiblock import (Campaign, ConstantTime, Delay, Drift, DurationDistribution, Exponential, FailureProbability, FailureRate,
                     FailureTimeDistribution, FaultInjector, Freeze, MeanTimeToFailure, MeanTimeToRepair, Never, Noise, Once,
                     PacketLoss, Trigger, Uniform, Weibull)

NAMES = ("wear", "rate", "step", "late", "mttf")

ACTIVATION_TIMES = {"wear": [23.0, 76.0, 127.0, 180.0, 234.0],
                    "rate": [32.0, 91.0, 194.0, 221.0, 258.0, 271.0, 282.0, 296.0],
                    "step": [43.0, 64.0, 216.0],
                    "late": [24.0, 128.0, 235.0],
                    "mttf": [24.0, 26.0, 61.0, 105.0, 171.0, 203.0, 257.0]}
DEACTIVATION_TIMES = {"wear": [26.0, 91.0, 139.0, 181.0, 249.0],
                      "rate": [35.0, 97.0, 197.0, 224.0, 264.0, 275.0, 287.0],
                      "step": [47.0, 68.0, 220.0],
                      "late": [29.0, 133.0, 240.0],
                      "mttf": [25.0, 27.0, 62.0, 106.0, 172.0, 204.0, 258.0]}


def build(seed=2027):
    wear = FaultInjector(Noise(0.2), FailureTimeDistribution(Weibull(2.0, 40.0), repeat=True), MeanTimeToRepair(8.0), name="wear")
    rate = FaultInjector(PacketLoss(0.5), FailureRate(0.03), DurationDistribution(Uniform(2.0, 6.0)), name="rate")
    step = FaultInjector(Freeze(), FailureProbability(0.02), ConstantTime(4.0), name="step")
    late = FaultInjector(Delay(Uniform(1.0, 3.0)), Never(), ConstantTime(5.0),
                         trigger=Trigger(by="wear", delay=Exponential(0.5), probability=0.7), name="late")
    mttf = FaultInjector(Drift(0.1), MeanTimeToFailure(60.0), Once(), name="mttf")
    return Campaign({"sensor": [wear, step], "bus": [rate, late], "level": mttf}, seed=seed)


def run(campaign, steps=300):
    """Drive the campaign; returns the values that left the three points at every step."""
    values = []
    for k in range(steps):
        campaign.advance(float(k))
        values.append((campaign.apply("sensor", 1.0 + 0.01 * k), campaign.apply("bus", float(k)), campaign.apply("level", 2.0)))
    return values


def times(campaign, kind):
    return {name: [r.time for r in campaign.log.filter(kind=kind, injector=name)] for name in NAMES}


if __name__ == "__main__":
    campaign = build()
    run(campaign)
    first = campaign.log.filter(kind="activation", injector="wear")[0].sampled
    print(json.dumps({"activations": times(campaign, "activation"), "deactivations": times(campaign, "deactivation"),
                      "first_time_to_failure": round(first["time_to_failure"], 9), "first_duration": round(first["duration"], 9)},
                     sort_keys=True))
