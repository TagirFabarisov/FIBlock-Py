# FIBlock user guide

This guide goes from a first fault to chained and stochastic faults, the
evidence FIBlock records, saving and replaying, and fault types of your own.
Read it in order the first time. Every Python block can be pasted into a file
and run on its own; the block printed after it is its exact output (both are
executed by the tests of the library, so they stay true).

Contents:
[1 The idea](#1-the-idea) ·
[2 One fault in your own simulation](#2-one-fault-in-your-own-simulation) ·
[3 What happened: flags, outcomes, records](#3-what-happened-flags-outcomes-records) ·
[4 One injector without a campaign](#4-one-injector-without-a-campaign) ·
[5 Stochastic faults and seeds](#5-stochastic-faults-and-seeds) ·
[6 Several faults](#6-several-faults) ·
[7 Chained faults: the trigger input](#7-chained-faults-the-trigger-input) ·
[8 Faults controlled by another program](#8-faults-controlled-by-another-program) ·
[9 Saving and replaying a campaign](#9-saving-and-replaying-a-campaign) ·
[10 A fault type of your own](#10-a-fault-type-of-your-own) ·
[11 FIBlock inside a larger application](#11-fiblock-inside-a-larger-application)

## 1 The idea

A simulation computes values and hands them from one part to the next: a
sensor reading goes to a controller, a command goes over a link to an
actuator. FIBlock sits on such a hand-over. You give the place a name, an
**injection point**, and pass the value through FIBlock there; what comes back
is what the next part sees. While no fault is active the value comes back
unchanged.

A **fault** is described by three independent choices:

| Choice | Question it answers | Examples |
|---|---|---|
| **fault type** | what does the error look like? | `Bias(0.3)` adds 0.3; `Freeze()` holds the last value; `PacketLoss(0.5)` loses each value with probability 0.5 |
| **fault event** | when does the fault activate? | `Deterministic(120.0)` at time 120; `FailureRate(0.02)` at random, 0.02 times per unit of time |
| **fault effect** | how long does it stay active? | `Once()` one step; `ConstantTime(30.0)` 30 time units; `MeanTimeToRepair(10.0)` a random time with mean 10 |

A **fault injector** combines one of each. It is dormant until its event says
*now*, then active until its effect says *over*, then dormant again. An
injector can also have a **trigger** input: the activation of another injector
forces this one to activate (chained faults). A **campaign** holds the
injectors of one experiment, wires each to its injection point, gives all of
them one clock and one random seed, and collects the **log**: one record for
every activation and deactivation.

FIBlock injects *faults*. Whether an active fault produces a wrong value, a
*data error*, is a separate question that FIBlock answers for every value
(section 3). What the wrong value does to the rest of your system is for your
simulation to show.

## 2 One fault in your own simulation

The level sensor of a tank reads 0.5 too high from t = 2 s for 3 s:

```python
from fiblock import Bias, Campaign, ConstantTime, Deterministic, FaultInjector

campaign = Campaign({
    "level_sensor": FaultInjector(Bias(0.5), Deterministic(2.0), ConstantTime(3.0), name="sensor_bias"),
}, seed=1)

level = 1.0
for step in range(7):
    t = step * 1.0                                     # the time of your simulation, in your unit (here: seconds)
    campaign.advance(t)                                # (1) once per step
    reading = campaign.apply("level_sensor", level)    # (2) where the value is handed over
    print(f"t={t:.0f} s  level={level:.2f}  reading={reading:.2f}")
    level += 0.1                                       # your model
```

```text
t=0 s  level=1.00  reading=1.00
t=1 s  level=1.10  reading=1.10
t=2 s  level=1.20  reading=1.70
t=3 s  level=1.30  reading=1.80
t=4 s  level=1.40  reading=1.90
t=5 s  level=1.50  reading=1.50
t=6 s  level=1.60  reading=1.60
```

### What your simulation has to do

1. **Build the campaign once per run**: a dictionary from injection point
   names (any text you choose) to an injector or a list of injectors, and a
   `seed`.
2. **Call `campaign.advance(t)` once per step, before the values of that step
   are handed over.** This is where faults start and end. `t` is the time of
   your simulation.
3. **Call `campaign.apply(point, value)` at each injection point** and use
   what it returns in place of the value. Call it for every value that
   passes, also while no fault is active: some fault types need to see the
   correct values (`Freeze` holds the last one it saw).
4. **Decide what the receiver does when nothing arrives.** `Delay` and
   `PacketLoss` can return `fiblock.MISSING` in place of a value (section 3).

To start a second run, call `campaign.reset()`; everything is dormant again
and the clock is back at the start.

### What time means

`t` is any number that never decreases from one call of `advance` to the
next. FIBlock attaches no unit to it; every time in a fault description
(`Deterministic(2.0)`, `ConstantTime(3.0)`, a mean time to failure, a delay)
is in the unit of your `t`, and every rate is per unit of your `t`. Steps
need not be equally long.

FIBlock looks at the faults only when you call `advance`, so everything
happens at your step times:

* A fault whose event names a time **activates at the first step whose time
  is equal to or later than that time**. With steps at 0, 10, 20 s, a fault
  scheduled for 12 s activates at the step t = 20 s. The record keeps both:
  `time` (20) and `sampled["scheduled_time"]` (12).
* The duration counts **from the step of activation**. The fault ends at the
  first step whose time is equal to or later than activation time plus
  duration; the values of that step are already correct. In the output above
  the fault is active at t = 2, 3, 4 and over at t = 5.
* `Once()` means one step, whatever its length.
* `FailureProbability(p)` means probability `p` *per call of `advance`*, so
  its meaning changes with the step size. `FailureRate` is the event to use
  for a random activation that does not depend on the step size.

Calling `advance` twice with the same time is allowed, but it counts as two
steps for an event that draws at every step
([limitations](LIMITATIONS.md#stepping-and-time)). If it is more convenient,
give the time to `apply` and leave `advance` out:
`campaign.apply("level_sensor", level, t=t)` advances the campaign when `t`
is later than the last step, and only then.

## 3 What happened: flags, outcomes, records

FIBlock answers three questions: is the fault active *now*, did it change
*this value*, and what happened *over the run*.

```python
from fiblock import MISSING, Campaign, ConstantTime, Deterministic, FaultInjector, PacketLoss

loss = FaultInjector(PacketLoss(0.5), Deterministic(2.0), ConstantTime(4.0), name="link_loss")
campaign = Campaign({"link": loss}, seed=7, record_data_errors=True)

for t in range(8):
    campaign.advance(t)
    outcome = campaign.inject("link", 10 + t)          # like apply, but returns the whole outcome
    arrived = "nothing" if outcome.value is MISSING else outcome.value
    print(f"t={t}  fault active: {loss.error_flag!s:<5}  arrived: {arrived!s:<7}  "
          f"data error: {outcome.data_error!s:<5}  caused by: {list(outcome.caused_by)}")

print()
print("activation times:", loss.injection_points, " number of activations:", loss.activation_count)
print("records by kind :", campaign.log.counts())
for record in campaign.log.faults():
    print(record.kind, "at", record.time, "because of", record.source, "| drawn:", record.sampled)
for record in campaign.log.data_errors():
    print(record)
```

```text
t=0  fault active: False  arrived: 10       data error: False  caused by: []
t=1  fault active: False  arrived: 11       data error: False  caused by: []
t=2  fault active: True   arrived: nothing  data error: True   caused by: ['link_loss']
t=3  fault active: True   arrived: 13       data error: False  caused by: []
t=4  fault active: True   arrived: nothing  data error: True   caused by: ['link_loss']
t=5  fault active: True   arrived: 15       data error: False  caused by: []
t=6  fault active: False  arrived: 16       data error: False  caused by: []
t=7  fault active: False  arrived: 17       data error: False  caused by: []

activation times: [2.0]  number of activations: 1
records by kind : {'activation': 1, 'data_error': 2, 'deactivation': 1}
activation at 2.0 because of Deterministic | drawn: {'activation_time': 2.0, 'scheduled_time': 2.0, 'duration': 4.0}
deactivation at 6.0 because of expired | drawn: {}
t=2 data_error    link: 12 -> MISSING caused by ['link_loss']
t=4 data_error    link: 14 -> MISSING caused by ['link_loss']
```

**The fault and the data error are two different things.** The fault was
active for four steps; it produced a wrong value in two of them. At t = 3 and
t = 5 the fault was active and the value arrived unharmed. This distinction is
the core of the evidence:

| You ask | You read | Meaning |
|---|---|---|
| is the fault active now? | `injector.error_flag` (the same as `injector.active`), or `campaign.active()` for the list of active injectors | the fault is active between its activation and its deactivation, whether or not it changes anything |
| was the fault applied to this value? | `outcome.active` | names of the injectors at this point whose fault was active **and was applied to this value** (an injector that is active but receives a value already lost by an earlier injector at the same point is not listed; `campaign.active()` lists every active injector) |
| is this value wrong? | `outcome.data_error` | the value that left the point differs from the one that entered |
| which fault made it wrong? | `outcome.caused_by` | names of the injectors whose fault changed the value |
| did nothing arrive? | `outcome.missing`, or `value is MISSING` | the value was lost, or is not yet delivered |
| when did the fault start and end? | `campaign.log` (records), `injector.injection_points` (activation times; the name is that of the original block's output, it does not mean the named places) | one record per activation and per deactivation; a fault still active when the run ends has no deactivation record |

### `MISSING`

`fiblock.MISSING` is what an injection point returns when **no value
arrives**: a packet lost by `PacketLoss`, or a value that `Delay` has not yet
delivered. It is one fixed object, not a number. Test for it with
`value is MISSING` (or `outcome.missing`) before you compute with the value.
What happens next is a property of the receiver and therefore of your model,
not of the fault: hold the previous value, use a default, raise an alarm,
switch to a safe state. If your receiver always substitutes a fixed value,
`PacketLoss(0.5, substitute=0.0)` returns that value in place of `MISSING`.

### The records

Every activation and every deactivation is an `InjectionRecord` with: `kind`
(`"activation"` or `"deactivation"`), `time` (the step at which it happened),
`injector` (its name), `fault_type`, `point`, `parameters` (the parameters of
the fault type at that moment), `sampled` (everything that was drawn or
computed at that moment: the scheduled time, the duration, a delay, the
source of a trigger), `source` (the cause: the name of the event class,
`"trigger:<injector>"`, `"manual"` or `"expired"`) and `seed`. The exact
content of `sampled` for each event, effect and type is listed in the
[reference](REFERENCE.md#what-sampled-contains).

Data errors are counted in the outcome always, and stored in the log only
when the campaign is created with `record_data_errors=True` (one
`DataErrorRecord` per wrong value, with the value before and after). The log
is a Python list with a few additions: `campaign.log.faults()`,
`.data_errors()`, `.filter(kind=..., injector=..., point=...)`, `.counts()`,
`.to_dicts()` and `.to_json()`. `campaign.reset()` empties it, so store what
you need before the next run.

A data error says that the value at the injection point is wrong. A fault
that is active without a data error is a real and frequent case: a `Freeze`
on a signal that does not change, a `PacketLoss` that happened to let the
value through, a `Bias(0.0)`.

## 4 One injector without a campaign

A single `FaultInjector` can be used on its own. It then needs its own
`seed`, and the two calls are `step(t)` and `inject(value)`:

```python
from fiblock import ConstantTime, Deterministic, Drift, FaultInjector, InjectionLog

log = InjectionLog()
drift = FaultInjector(Drift(0.2), Deterministic(1.0), ConstantTime(3.0), name="gyro_drift", seed=1, recorder=log)

for t in range(6):
    drift.step(t)                                 # once per step
    reading = drift.inject(5.0).value             # inject returns an outcome; .value is the value
    print(f"t={t}  active={drift.error_flag!s:<5}  reading={reading:.1f}")

for record in log:
    print(record)
```

```text
t=0  active=False  reading=5.0
t=1  active=True   reading=5.0
t=2  active=True   reading=5.2
t=3  active=True   reading=5.4
t=4  active=False  reading=5.0
t=5  active=False  reading=5.0
t=1 activation    gyro_drift (Drift) via Deterministic sampled={'activation_time': 1.0, 'scheduled_time': 1.0, 'duration': 3.0}
t=4 deactivation  gyro_drift (Drift) via expired
```

Three things only a campaign provides: the trigger input is served by the
campaign (a `trigger=` on an injector used alone never fires), `data_error`
and `caused_by` of the outcome are filled in by the campaign (alone they stay
`False` and empty), and one seed for all injectors. Use a campaign as soon as
there is more than one injector.

## 5 Stochastic faults and seeds

An event can draw the activation time at random, an effect the duration, a
type the error itself. All random numbers come from the campaign's `seed`:

```python
from fiblock import Campaign, FailureRate, FaultInjector, MeanTimeToRepair, Noise

def run(seed):
    campaign = Campaign({
        "pressure_sensor": FaultInjector(Noise(0.2), FailureRate(0.01), MeanTimeToRepair(15.0), name="noisy_sensor"),
    }, seed=seed)
    readings = [campaign.apply("pressure_sensor", 1.0, t=float(t)) for t in range(300)]
    starts = [record.time for record in campaign.log.filter(kind="activation")]
    return campaign, starts, readings

campaign, starts, readings = run(seed=5)
print("seed 5      activations at", starts)
print("seed 5 again, same run   :", run(seed=5)[1:] == (starts, readings))
print("seed 6      activations at", run(seed=6)[1])

first = campaign.log.filter(kind="activation")[0]
print("drawn at the first activation:", {k: round(v, 3) for k, v in first.sampled.items()})

campaign.reset()                                  # the same seed again: the same run
print("after reset, same run    :", [campaign.apply("pressure_sensor", 1.0, t=float(t)) for t in range(300)] == readings)
print("the seed of this campaign:", campaign.seed)
```

```text
seed 5      activations at [25.0, 121.0]
seed 5 again, same run   : True
seed 6      activations at [91.0, 205.0, 213.0]
drawn at the first activation: {'activation_time': 25.0, 'rate': 0.01, 'step_probability': 0.01, 'duration': 34.409}
after reset, same run    : True
the seed of this campaign: 5
```

`FailureRate(0.01)` means 0.01 activations per unit of time while the fault is
dormant (on average one per 100 time units), `MeanTimeToRepair(15.0)` an
exponentially distributed duration with mean 15. Because faults start and end
at your step times, a drawn duration of 4.3 with steps of 1 keeps the fault
active for 5 steps.

For other shapes, give a distribution: `FailureTimeDistribution(Weibull(shape=2.0, scale=500.0))`
is a wear-out activation, `DurationDistribution(Uniform(2.0, 6.0))` a duration
between 2 and 6. The distributions are listed in the
[reference](REFERENCE.md#distributions).

### Seeds, and what is reproducible

* A campaign has **one seed**. Created without one, it draws a seed from the
  operating system and keeps it: `campaign.seed` can always be stored.
* **Every injector has its own random stream**, derived from the campaign
  seed and the injector's *name*. Everything random about an injector comes
  from its own stream: its event, its effect, its fault type and its trigger.
  Adding, removing or reordering *other* injectors therefore does not change
  what a *named* injector draws.
* **Give your injectors names.** An injector without a name is named by the
  campaign as `<FaultType>@<point>#<position>`, and the position changes when
  injectors are added or reordered; so does its stream.

A run is repeated exactly when all of the following are the same:

1. the description of the campaign (types, events, effects, parameters,
   injector names) and the seed;
2. the sequence of calls: the times given to `advance`, and which values
   pass which point how many times (a `Noise` draws once per value);
3. the version of FIBlock, as far as the stepping is concerned (the
   [change log](../CHANGELOG.md) says which versions differ; the version is
   written into every saved campaign);
4. the random generator of NumPy (`numpy.random.default_rng`, PCG64). NumPy
   does not promise identical streams across its versions; the tests of this
   library compare a seeded campaign with stored values, and those were
   identical for every NumPy version tried ([testing](TESTING.md)).

Not reproducible from the seed: anything random inside a callable you supply
unless it uses the generator it is given, and anything that depends on the
order in which *your* program makes its calls if that order is not fixed.
The seed does not depend on the process: a seeded campaign gives the same
run in another process and on another day.

## 6 Several faults

A campaign takes as many injection points as you like, and one injector or a
list of injectors per point. The injectors of one point act **in the order in
which they are listed**, each on the output of the one before:

```python
from fiblock import Bias, Campaign, ConstantTime, Deterministic, FaultInjector, Gain, InfiniteTime, StuckAt

campaign = Campaign({
    "flow_sensor": [
        FaultInjector(Gain(0.5), Deterministic(1.0), ConstantTime(3.0), name="half_flow"),
        FaultInjector(Bias(1.0), Deterministic(2.0), ConstantTime(1.0), name="offset"),
    ],
    "valve_command": FaultInjector(StuckAt(0.0), Deterministic(3.0), InfiniteTime(), name="valve_stuck"),
    "pump_command": FaultInjector(StuckAt(0.0), Deterministic(0.0), InfiniteTime(), name="pump_stuck", enabled=False),
}, seed=1)

for t in range(5):
    campaign.advance(t)
    flow = campaign.inject("flow_sensor", 8.0)
    valve = campaign.apply("valve_command", 1.0)
    pump = campaign.apply("pump_command", 1.0)
    print(f"t={t}  flow={flow.value:4.1f} changed by {list(flow.caused_by)!s:<24} valve={valve}  pump={pump}")

print("active at the end:", [injector.name for injector in campaign.active()])
```

```text
t=0  flow= 8.0 changed by []                       valve=1.0  pump=1.0
t=1  flow= 4.0 changed by ['half_flow']            valve=1.0  pump=1.0
t=2  flow= 5.0 changed by ['half_flow', 'offset']  valve=1.0  pump=1.0
t=3  flow= 4.0 changed by ['half_flow']            valve=0.0  pump=1.0
t=4  flow= 8.0 changed by []                       valve=0.0  pump=1.0
active at the end: ['valve_stuck']
```

At t = 2 the flow reading is 8.0 × 0.5 + 1.0: first the gain, then the bias.
`enabled=False` keeps an injector in the campaign without letting it
activate, as the enable check box of the original block does; set
`campaign.get("pump_stuck").enabled = True` to let it act. Two more settings
of an injector: `max_activations=1` limits how often it may activate in a
run, and `name=` gives it the name used in every record.

`campaign.points()`, `campaign.at(point)`, `campaign.get(name)` and
`campaign.active(point=None)` look into a campaign;
`campaign.attach(point, injector)` adds an injector later.

### One object given to two injectors

A fault type, event, effect or trigger object keeps the state of *one*
injector (a `Deterministic` event remembers that it has fired). It is
nevertheless safe to describe a common window once and give it to several
injectors:

```python
from fiblock import Bias, Campaign, ConstantTime, Deterministic, FaultInjector

window = dict(event=Deterministic(600.0), effect=ConstantTime(300.0))
campaign = Campaign({
    "sensor_a": FaultInjector(Bias(1.0), name="a", **window),
    "sensor_b": FaultInjector(Bias(2.0), name="b", **window),
}, seed=1)

for t in range(0, 1200, 300):
    campaign.advance(t)
    print(t, campaign.apply("sensor_a", 0.0), campaign.apply("sensor_b", 0.0))

a, b = campaign.get("a"), campaign.get("b")
print("separate objects:", a.event is not b.event, " same description:", a.event == b.event)
```

```text
0 0.0 0.0
300 0.0 0.0
600 1.0 2.0
900 0.0 0.0
separate objects: True  same description: True
```

The rule: **an injector uses the objects it is given; if one of them is
already used by another injector, that other injector continues with a copy
of its own.** Every injector therefore behaves as if it had been given
separate objects. One consequence to remember: a parameter changed through a
shared object (`window["event"].time = 700.0`) reaches only the injector that
was given the object last. To change a parameter of a particular injector,
address it through the injector: `campaign.get("a").event.time = 700.0`.
(Up to version 0.3.0 the second injector above never activated; see the
[change log](../CHANGELOG.md).) Distribution objects keep no state and can be
shared freely.

## 7 Chained faults: the trigger input

Every injector has a trigger input. When it fires, the fault activates
whatever the injector's own event says. Connecting the activation of one
injector to the trigger input of another gives a chain of faults:

```python
from fiblock import (BitFlip, Campaign, ConstantTime, Delay, Deterministic, FaultInjector, Never, Once, PacketLoss,
                     Trigger)

flip = FaultInjector(BitFlip(1), Deterministic(5.0), Once(), name="flip")
late = FaultInjector(Delay(1.0), Never(), ConstantTime(4.0), trigger=Trigger(by="flip", delay=2.0), name="late")
drop = FaultInjector(PacketLoss(1.0), Never(), ConstantTime(2.0), trigger=Trigger(by="late"), name="drop")

campaign = Campaign({"controller_word": flip, "bus": [late, drop]}, seed=3)
for t in range(12):
    campaign.advance(t)
    campaign.apply("controller_word", 1024)
    campaign.apply("bus", float(t))

for record in campaign.log:
    print(f"t={record.time:<4} {record.kind:<12} {record.injector:<5} because of {record.source}")
```

```text
t=5.0  activation   flip  because of Deterministic
t=6.0  deactivation flip  because of expired
t=7.0  activation   late  because of trigger:flip
t=7.0  activation   drop  because of trigger:late
t=9.0  deactivation drop  because of expired
t=11.0 deactivation late  because of expired
```

`Trigger(by, delay=0.0, probability=1.0, repeat=True)`:

* `by` names the source: the name of an injector, the injector object, or a
  list of either. The trigger reacts to **activations** of a source, not to
  deactivations.
* `delay` is added to the time of the source's activation, in your time unit;
  it can be a number or a distribution (drawn once per activation of the
  source). The triggered fault activates at the first step at or after that
  time; without delay, in the same step as its source.
* `probability` lets the trigger fire only sometimes (decided once per
  activation of the source); `repeat=False` lets it fire once per run.
* `Never()` is the event of an injector that has no event of its own. An
  injector may have both an event and a trigger: either can activate it.

Things to know: triggers work between the injectors of one campaign; a name
in `by` that matches no injector never fires and is not reported, so check
the spelling against `[i.name for i in campaign.injectors]`; the names of the injectors of one campaign must differ (a repeated name is refused); a trigger that falls
due while its injector is already active is not lost, it activates the
injector again as soon as the current activation is over. The random numbers
of a trigger (probability, drawn delay) come from the stream of the injector
that owns the trigger, not from the source's.

## 8 Faults controlled by another program

Nothing in a fault description is hidden: parameters are ordinary attributes
and activation can be commanded. This is what a search, an optimiser or a
learning agent uses.

```python
from fiblock import Bias, Campaign, ConstantTime, Deterministic, FaultInjector, InfiniteTime, Never, StuckAt

bias = Bias(0.0)
campaign = Campaign({
    "level_sensor": FaultInjector(bias, Deterministic(2.0), ConstantTime(2.0), name="sensor_bias"),
    "valve_command": FaultInjector(StuckAt(0.0), Never(), InfiniteTime(), name="valve_stuck"),
}, seed=1)

def run():
    readings = []
    for t in range(6):
        campaign.advance(t)
        if t == 3:
            campaign.activate("valve_stuck")           # commanded by the program, now
        if t == 5:
            campaign.deactivate("valve_stuck")
        readings.append((campaign.apply("level_sensor", 1.0), campaign.apply("valve_command", 1.0)))
    return readings

for candidate in (0.1, 0.4):
    bias.value = candidate                             # the program writes the fault value
    campaign.get("sensor_bias").event.time = 1.0       # any parameter of any injector can be addressed like this
    campaign.reset()                                   # same seed, a fresh run
    print(candidate, run())

print([(record.injector, record.kind, record.time, record.source) for record in campaign.log.filter(injector="valve_stuck")])
```

```text
0.1 [(1.0, 1.0), (1.1, 1.0), (1.1, 1.0), (1.0, 0.0), (1.0, 0.0), (1.0, 1.0)]
0.4 [(1.0, 1.0), (1.4, 1.0), (1.4, 1.0), (1.0, 0.0), (1.0, 0.0), (1.0, 1.0)]
[('valve_stuck', 'activation', 3.0, 'manual'), ('valve_stuck', 'deactivation', 5.0, 'manual')]
```

`campaign.activate(name)` and `campaign.deactivate(name)` act at the current
step, regardless of the injector's event and effect, and are recorded with
the source `"manual"`; `activate(name, t=...)` advances to `t` first. A
commanded activation still ends by its effect (`InfiniteTime()` above means:
until commanded). An activation by hand also drives the triggers that listen
to this injector.

To let a fault depend on the state of your simulation, pass any object as
`host=` to `advance` and `apply`; it reaches the fault type, event and effect
as `ctx.host` (section 10 uses this).

## 9 Saving and replaying a campaign

A campaign describes itself as plain data, and is rebuilt from it:

```python
import json
from pathlib import Path

from fiblock import Campaign, DurationDistribution, FailureRate, FaultInjector, Noise, Uniform

campaign = Campaign({
    "pressure_sensor": FaultInjector(Noise(0.2), FailureRate(0.02), DurationDistribution(Uniform(5.0, 20.0)), name="noisy_sensor"),
}, seed=11, name="pressure study, case 3")

def run(c):
    return [c.apply("pressure_sensor", 1.0, t=float(t)) for t in range(200)]

original = run(campaign)
Path("campaign.json").write_text(campaign.to_json(indent=2), encoding="utf-8")       # the description
Path("log.json").write_text(campaign.log.to_json(indent=2), encoding="utf-8")        # the evidence of this run

rebuilt = Campaign.from_json(Path("campaign.json").read_text(encoding="utf-8"))
print("same run from the file:", run(rebuilt) == original)
print("same records          :", rebuilt.log.to_dicts() == campaign.log.to_dicts())

description = campaign.spec()                                  # the same description as a Python dictionary
print("entries               :", list(description))
print(json.dumps(description["points"], indent=2))
```

```text
same run from the file: True
same records          : True
entries               : ['fiblock', 'name', 'seed', 't0', 'record_data_errors', 'points']
{
  "pressure_sensor": [
    {
      "kind": "FaultInjector",
      "name": "noisy_sensor",
      "enabled": true,
      "max_activations": null,
      "fault": {
        "kind": "Noise",
        "value": 0.2,
        "relative": false,
        "distribution": {
          "kind": "Normal",
          "mean": 0.0,
          "std": 1.0
        }
      },
      "event": {
        "kind": "FailureRate",
        "value": 0.02,
        "repeat": true
      },
      "effect": {
        "kind": "DurationDistribution",
        "distribution": {
          "kind": "Uniform",
          "low": 5.0,
          "high": 20.0
        }
      },
      "trigger": null
    }
  ]
}
```

What the description contains: the version of FIBlock that wrote it (the
entry `"fiblock"`), the campaign's name, seed, start time (`"t0"`) and
`record_data_errors` setting, and for every point its injectors with name,
`enabled`, `max_activations`, fault type, event, effect and trigger, each with
its parameters. `campaign.spec()` gives the same as a Python dictionary,
`Campaign.from_spec(...)` rebuilds from it.

What it does not contain:

* **the state of a run.** A rebuilt campaign starts at its start time, like
  the original after `reset()`.
* **the log.** Save it separately with `campaign.log.to_json()`.
* **functions.** A distribution or rate given as a Python function is written
  as its text representation and cannot be rebuilt; rebuilding such a campaign
  raises an error that says so. Use the named distributions and
  `TabulatedRate` where a campaign must be replayable from a file.
* **classes of your own**, unless they are known under their name: decorate
  them with `@register`, or pass `classes={"Name": Class}` to `from_json`
  (section 10).

The rebuilt campaign repeats the run exactly under the conditions of
section 5: same sequence of calls, a version of FIBlock with the same
stepping, the same NumPy generator.

## 10 A fault type of your own

A fault type is a class with one method, `apply(value, ctx)`, that returns the
corrupted value:

```python
from fiblock import Campaign, ConstantTime, Deterministic, FaultInjector, FaultType, register

@register                                    # optional: lets a saved campaign name this class
class Saturation(FaultType):
    """The reading cannot exceed a ceiling that sinks while the fault lasts (a clogging intake)."""

    def __init__(self, value, decay_rate=0.0):   # the arguments are the parameters of the fault
        self.value = value                       # keep each one under its own name
        self.decay_rate = decay_rate

    def apply(self, value, ctx):
        ceiling = self.value - self.decay_rate * ctx.elapsed
        return min(value, ceiling)

campaign = Campaign({"flow_sensor": FaultInjector(Saturation(8.0, decay_rate=0.5), Deterministic(2.0), ConstantTime(3.0))}, seed=1)
print([campaign.apply("flow_sensor", 10.0, t=float(t)) for t in range(6)])
print(campaign.log[0].parameters)
print(Campaign.from_json(campaign.to_json()).injectors[0].fault)
```

```text
[10.0, 10.0, 8.0, 7.5, 7.0, 10.0]
{'value': 8.0, 'decay_rate': 0.5}
Saturation(value=8.0, decay_rate=0.5)
```

Activation, duration, seeding, chaining, records and saving come from the
library. The rules for a fault type:

* **Parameters.** Every argument of `__init__` is a parameter; store it in an
  attribute of the same name. That is what makes it appear in the records and
  in a saved campaign, and what lets another program change it. By convention
  the main parameter is called `value` (the "fault value" of the original
  block).
* **`ctx`** tells `apply` where it is: `ctx.t` (current time), `ctx.dt` (time
  since the previous step), `ctx.elapsed` (time since this activation),
  `ctx.rng` (the injector's own random generator: use it for anything random,
  so that the seed governs it), `ctx.host` (whatever your simulation passed as
  `host=`), `ctx.injector`.
* **State.** A fault type may keep state in its attributes (as `Freeze` keeps
  the value it holds). Then also define `reset(self)` to clear it, so that a
  second run starts clean.
* **Other optional methods:** `observe(value, ctx)` sees every correct value
  that passes, active or not; `on_activate(ctx)` may return a dictionary of
  values to add to the activation record's `sampled`; `on_deactivate(ctx)`.
* Return `fiblock.MISSING` when nothing arrives. `apply` is only called while
  the fault is active and a value is there.

Fault events and fault effects are written the same way. Make them
dataclasses, so that they can describe themselves in a saved campaign:

```python
from dataclasses import dataclass

from fiblock import Bias, Campaign, FaultEffect, FaultEvent, FaultInjector, register

@register
@dataclass
class LevelAbove(FaultEvent):
    """Activates when the level of the plant, which the simulation passes as host, exceeds a limit."""
    limit: float

    def poll(self, ctx):                         # asked once per step while the fault is dormant
        if ctx.host["level"] > self.limit:
            return {"level": ctx.host["level"]}  # activate now; this is added to the record
        return None                              # stay dormant

@register
@dataclass
class WhileLevelAbove(FaultEffect):
    """Lasts until the level is back under a limit."""
    limit: float

    def expired(self, ctx):                      # asked once per step while the fault is active
        return ctx.host["level"] <= self.limit

campaign = Campaign({"level_sensor": FaultInjector(Bias(-0.5), LevelAbove(2.0), WhileLevelAbove(1.5), name="overflow_bias")}, seed=1)
for t, level in enumerate([1.0, 1.8, 2.2, 2.4, 1.9, 1.4, 1.0]):
    plant = {"level": level}
    campaign.advance(t, host=plant)
    print(f"t={t}  level={level:.1f}  reading={campaign.apply('level_sensor', level, host=plant):.1f}")
for record in campaign.log:
    print(record)
```

```text
t=0  level=1.0  reading=1.0
t=1  level=1.8  reading=1.8
t=2  level=2.2  reading=1.7
t=3  level=2.4  reading=1.9
t=4  level=1.9  reading=1.4
t=5  level=1.4  reading=1.4
t=6  level=1.0  reading=1.0
t=2 activation    overflow_bias (Bias on level_sensor) via LevelAbove sampled={'activation_time': 2.0, 'level': 2.2}
t=5 deactivation  overflow_bias (Bias on level_sensor) via expired
```

An event has `poll(ctx)` (return `None`, or a dictionary to activate now),
and optionally `reset(ctx)` (called at the start of a run: draw a failure
time here) and `on_deactivated(ctx)` (called when its fault has ended: draw
the next one). An effect has `expired(ctx)` and optionally `start(ctx)`
(called at activation; may return a dictionary such as `{"duration": ...}`
for the record). State that belongs to a run goes into dataclass fields
declared with `field(default=..., init=False)`, as in the events of the
library.

## 11 FIBlock inside a larger application

When FIBlock is built into a simulator that others use, a few arrangements
have proved useful. [examples/06_inside_a_simulator.py](../examples/06_inside_a_simulator.py)
shows all of them in one script.

* **Name the injection points in the simulator, once.** The simulator calls
  `campaign.apply(point, value)` at every point on every step, whether or not
  the experiment at hand puts a fault there; a point without injectors returns
  the value unchanged. The user of the simulator then only writes the
  dictionary from points to injectors. Publish the list of point names, and
  check a user's dictionary against it: a misspelt point name is not an error
  for FIBlock, the fault would simply never act.
* **One campaign per run.** Build a fresh campaign for every run from a
  function, or keep one and call `reset(seed=...)`. Do not put one injector
  object into two campaigns; describe it again, or copy the description with
  `copy.deepcopy`. A deep copy of a campaign, or of a dictionary of injectors,
  is independent of its original; both can also be pickled, for example to
  send them to another process.
* **Let the receiver handle `MISSING`.** Decide in the model of each receiver
  what it does when nothing arrives, and keep that out of the fault
  description.
* **Store with every result** the saved campaign (`campaign.to_json()`: it
  contains the seed and the version of FIBlock), the log
  (`campaign.log.to_json()`), and the versions of Python and NumPy.
* **Runs in parallel.** A seed gives the same run in every process, so each
  worker process can build its campaign from the description and the seed of
  its run; nothing needs to be shared between processes.
