# FIBlock reference

What every fault type, fault event, fault effect and distribution does, the
exact meaning and unit of each parameter, the fields of the evidence, and
which names form the public interface. For an introduction read the
[user guide](USER_GUIDE.md) first.

Contents:
[Conventions](#conventions) ·
[Finding out what is available](#finding-out-what-is-available) ·
[Fault types](#fault-types) ·
[Fault events](#fault-events) ·
[Fault effects](#fault-effects) ·
[Distributions](#distributions) ·
[Trigger](#trigger) ·
[FaultInjector](#faultinjector) ·
[Campaign](#campaign) ·
[Outcome and MISSING](#outcome-and-missing) ·
[Records and the log](#records-and-the-log) ·
[What sampled contains](#what-sampled-contains) ·
[Writing your own classes](#writing-your-own-classes) ·
[Public interface and internals](#public-interface-and-internals)

## Conventions

* **Time.** FIBlock has no time unit of its own. "Time unit" below always
  means the unit of the time `t` that your simulation gives to `advance`
  (or `step`). A **step** is one call of `advance`.
* **Signal unit.** The unit of the value that passes the injection point.
* **Fault value.** By the convention of the original block, the main
  parameter of every fault type is called `value`.
* **When things happen.** A fault activates at the first step whose time is
  equal to or later than the time its event names, and ends at the first
  step whose time is equal to or later than the activation step's time plus
  the duration. An active fault acts on the values of at least one step.
* Parameters are written as in Python: `Bias(value, relative=False)` has a
  required parameter `value` and an optional `relative` whose default is
  `False`. All parameters are ordinary attributes afterwards
  (`bias.value = 0.4`).

## Finding out what is available

```python
import fiblock

table = fiblock.catalogue()                  # {group: {name: class}}
print(list(table))
print(list(table["fault effects"]))
print(table["fault types"]["Bias"] is fiblock.Bias)
print()
for line in str(table).splitlines()[:5]:     # print(table) prints the whole catalogue; here its first lines
    print(line)
```

```text
['fault types', 'fault events', 'fault effects', 'distributions']
['ConstantTime', 'DurationDistribution', 'InfiniteTime', 'MeanTimeToRepair', 'Once']
True

fault types (what the error looks like)
  Bias(value, relative=False)                      Add value (relative=True: multiply by 1 + value).
  BitFlip(value=1, width=None)                     Invert value randomly chosen bits of the binary representation.
  Delay(value, gap='missing')                      Values arrive value time units late.
  Drift(value, relative=False)                     Add value * elapsed (relative=True: multiply by 1 + value * elapsed).
```

`print(fiblock.catalogue())` prints the whole catalogue as a table, each entry
with its parameters and one line of description; `python -m fiblock` on the
command line prints the installed version and the same table. The catalogue
is read from the library itself, and it includes classes of your own that you
decorated with `@register`. `fiblock.registry()` returns the underlying
dictionary from names to classes (everything a saved campaign can name).
`help(fiblock.Delay)` shows the full description of one class.

## Fault types

*What the error looks like.* "Value" in the middle column is the value that
enters the injection point.

| Fault type | While active, the value becomes | Parameters |
|---|---|---|
| `Bias(value, relative=False)` | value + `value`; with `relative=True`: value × (1 + `value`) | `value`: the offset in signal units, or as a fraction of the signal if `relative` |
| `Drift(value, relative=False)` | value + `value` × (time since activation); with `relative=True`: value × (1 + `value` × time since activation). The error is zero at the step of activation and grows from there | `value`: the slope, in signal units per time unit (or fraction per time unit if `relative`) |
| `Noise(value, relative=False, distribution=None)` | value + `value` × sample; with `relative=True`: value × (1 + `value` × sample). One new sample for every value that passes (one per element of an array) | `value`: the amplitude. `distribution`: where the sample comes from; `None` means the standard normal `Normal(0, 1)`, so `value` is then the standard deviation of the noise. `relative=True` with `Uniform(-1, 1)` is the noise of the original block: within a fraction `value` of the correct value |
| `Gain(value)` | value × `value` | `value`: the factor, without unit (0.6: a component working at 60 % of its effectiveness) |
| `Freeze()` | the last value that passed the point before the activation. If no value has passed before the activation, values pass unchanged | none |
| `StuckAt(value)` | `value` | `value`: the constant that replaces every value (a number, a boolean, any object) |
| `BitFlip(value=1, width=None)` | the value with `value` randomly chosen bits of its binary word inverted, for **every** value that passes. A float uses its IEEE-754 word (64 bits, or 32 for a NumPy `float32`), an integer a two's-complement word of `width` bits, a boolean is inverted, in a NumPy array one randomly chosen element is hit | `value`: the number of bit positions drawn per value (positions are drawn independently, so two draws can fall on the same bit and cancel). `width`: word length for integers; `None` means 32 |
| `Delay(value, gap='missing')` | the value that entered `value` time units earlier. Values are queued at each step and delivered once they are `value` old; between deliveries the last delivered value stays visible. Until the first value is due, nothing arrives (`MISSING`), or with `gap="hold"` the last value seen before the activation. When the fault ends, queued values are dropped and values arrive on time again | `value`: the delay in time units; a number, or a distribution that is sampled once at every activation. `gap`: `"missing"` or `"hold"` |
| `PacketLoss(value=1.0, substitute=MISSING)` | nothing (`MISSING`) with probability `value`, independently for every value that passes; otherwise the value unchanged | `value`: the probability of losing a value, 0 to 1 (1.0: every value). `substitute`: what is delivered in place of a lost value; the default `MISSING` means nothing arrives |

Numbers and NumPy arrays are accepted by all types (`Bias`, `Drift`, `Noise`
and `Gain` act on every element of an array); `Freeze`, `StuckAt`, `Delay`
and `PacketLoss` accept any object. A value that is already `MISSING` when it
reaches an injector is passed on as `MISSING`.

## Fault events

*When the fault activates.* An event is asked once per step while its
injector is dormant, enabled and below its `max_activations`.

| Fault event | The fault activates | Parameters |
|---|---|---|
| `Deterministic(time=0.0)` | once per run, at the first step whose time is ≥ `time` | `time`: in time units; the default 0 means at the first step |
| `FailureProbability(value, repeat=True)` | at any step, with probability `value`, drawn anew at every step (also at the first). The only event whose meaning depends on the step size; kept because the original block has it | `value`: probability per step, 0 to 1. `repeat=False`: at most once per run |
| `FailureRate(value, repeat=True)` | at random with a rate of `value` activations per time unit: over a step of length dt with probability 1 − exp(−rate × dt). Independent of the step size. Nothing can happen at the first step of a run (dt = 0) | `value`: the rate per time unit; a number, a `TabulatedRate`, or a Python function of time (a function cannot be saved). A varying rate is read at the time of the step. `repeat=False`: at most once per run |
| `MeanTimeToFailure(value, spread=None, repeat=True)` | at a random time, drawn at the start of the run: start time + a time to failure with mean `value` | `value`: the mean time to failure, in time units; exponentially distributed. `spread`: if given, the time is drawn from a normal distribution with mean `value` and standard deviation `spread` instead (a negative draw counts as 0). `repeat=True`: after every deactivation a new time is drawn, counted from the deactivation (the failure and repair cycle) |
| `FailureTimeDistribution(distribution, repeat=False, offset=0.0)` | at a random time, drawn at the start of the run: start time + `offset` + a sample of `distribution` | `distribution`: any [distribution](#distributions) of the time to failure, in time units (a Weibull for wear-out, a mixture, ...). `offset`: a fixed time added, in time units. `repeat=True`: as for `MeanTimeToFailure`. Note the different default of `repeat` |
| `Never()` | never by itself: only through the [trigger](#trigger) or by `campaign.activate(name)` | none |

`TabulatedRate(times, rates)` describes a rate that changes over time by a
list of times and a list of rates of equal length; between the points the
rate is interpolated linearly, before the first and after the last point it
keeps the first and the last rate. It is the Python form of the hand-drawn
"manual distribution" of the original block.

## Fault effects

*How long the fault stays active.* An effect is asked once per step while its
injector is active.

| Fault effect | The fault stays active | Parameters |
|---|---|---|
| `Once()` | for one step: it ends at the next step, whatever the step size | none |
| `ConstantTime(value)` | for `value` time units from the step of activation | `value`: the duration, in time units |
| `InfiniteTime()` | until the end of the run, or until `campaign.deactivate(name)` | none |
| `MeanTimeToRepair(value, spread=None)` | for a random duration, drawn at every activation | `value`: the mean duration, in time units; exponentially distributed. `spread`: if given, normal with mean `value` and standard deviation `spread` instead (a negative draw counts as 0) |
| `DurationDistribution(distribution)` | for a random duration, drawn at every activation from `distribution` | `distribution`: any [distribution](#distributions) of the duration, in time units |

A fault always acts on the values of the step at which it activates, even if
its duration is zero or shorter than a step.

## Distributions

Wherever a time, a duration, a delay or a noise sample is drawn, a
distribution object can be given. A plain number stands for a constant.
Distributions keep no state, so one object may be used in several places.

| Distribution | Draws | Parameters |
|---|---|---|
| `Constant(value)` | always `value` | |
| `Uniform(low, high)` | uniformly between `low` and `high` | |
| `Normal(mean=0.0, std=1.0)` | from a normal distribution | `std`: the standard deviation |
| `LogNormal(mean=0.0, sigma=1.0)` | from a log-normal distribution | `mean`, `sigma`: mean and standard deviation of the logarithm |
| `Exponential(rate)` | from an exponential distribution with mean 1 / `rate` | `rate`: events per time unit |
| `Weibull(shape, scale=1.0)` | from a Weibull distribution | `shape` below 1: early failures; 1: constant rate; above 1: wear-out. `scale`: the characteristic time |
| `Gamma(shape, scale=1.0)` | from a gamma distribution with mean `shape` × `scale` | |
| `Poisson(lam)` | a Poisson count with mean `lam` (returned as a float) | |
| `Binomial(n, p)` | the number of successes in `n` trials with probability `p` (returned as a float) | |
| `Choice(values, probabilities=None)` | one of `values` | `probabilities`: one per value, summing to 1; `None` means equally likely |
| `Empirical(samples)` | one of the recorded `samples`, with replacement | |
| `Mixture(components, weights=None)` | from one of the distributions in `components`, chosen with probability `weights` | `weights`: one per component (they are normalised); `None` means equally likely |

Two adapters accept what the table does not cover. Any Python function of a
NumPy random generator that returns a number can be given directly (it is
wrapped in `FromCallable`), and so can a frozen SciPy distribution, for
example `scipy.stats.weibull_min(2.0, scale=40.0)` (wrapped in `Scipy`; SciPy
is not needed otherwise and is not installed with FIBlock). Neither can be
rebuilt from a saved campaign. `as_distribution(x)` is the function that turns
a number, a function, a SciPy object or a distribution into a distribution;
`Distribution` is the base class, with one method `sample(rng)`.

## Trigger

`Trigger(by, delay=0.0, probability=1.0, repeat=True)` is given to an injector
as `trigger=`. When an injector named in `by` activates, the trigger forces
its own injector to activate, overruling that injector's event.

| Parameter | Meaning |
|---|---|
| `by` | the source: the name of an injector, an injector object, or a list of them. Only activations of a source count |
| `delay` | time added to the source's activation time, in time units: a number, or a distribution sampled once per activation of the source. The fault activates at the first step at or after that time; with the default 0, in the step of the source |
| `probability` | probability that an activation of the source fires the trigger, decided once per activation of the source |
| `repeat` | `False`: the trigger fires at most once per run |

Triggers are served by the campaign and work between injectors of the same
campaign. See the [user guide](USER_GUIDE.md#7-chained-faults-the-trigger-input)
and the [limitations](LIMITATIONS.md#triggers).

## FaultInjector

`FaultInjector(fault, event, effect, *, trigger=None, name=None, enabled=True, max_activations=None, seed=None, recorder=None)`

| Argument | Meaning |
|---|---|
| `fault`, `event`, `effect` | one fault type, one fault event, one fault effect |
| `trigger` | a `Trigger`, or `None` |
| `name` | the name used in records, in `caused_by`, in `Trigger(by=...)` and to derive the random stream. Without a name the campaign assigns `<FaultType>@<point>#<position>` |
| `enabled` | `False`: the injector never activates (it can be switched on later by setting `injector.enabled = True`) |
| `max_activations` | the largest number of activations in one run; `None`: no limit |
| `seed` | only for an injector used without a campaign: the seed of its random stream |
| `recorder` | only for an injector used without a campaign: an `InjectionLog` (or any object with a method `record(record)`, see `Recorder`) that receives its records |

| To read | Meaning |
|---|---|
| `error_flag` (also `active`) | `True` while the fault is active (the `Fflag` output of the original block) |
| `injection_points` | the list of activation times of this run (the `FInjectionPoints` output of the original block) |
| `activation_count`, `t_activated`, `t_deactivated` | number of activations so far; time of the latest activation; time of the latest deactivation (`None` while active or before the first) |
| `last_sampled` | the `sampled` dictionary of the latest activation |
| `fault`, `event`, `effect`, `trigger` | the objects this injector uses; change their parameters here |
| `point`, `name`, `enabled`, `max_activations` | as given, or as assigned by the campaign |

Used without a campaign: `step(t)` once per step (returns the list of records
produced at this step), then `inject(value)` (returns an `Outcome`);
`activate()`, `deactivate()` and `reset(seed=None, t0=0.0)` are available too.
Inside a campaign, call the campaign's methods instead.

An injector uses the fault type, event, effect and trigger objects it is
given. If one of them is already used by another injector, that injector
continues with a copy of its own (made with `copy.deepcopy`, state included).

## Campaign

`Campaign(points=None, *, seed=None, name=None, log=None, record_data_errors=False, t0=0.0)`

| Argument | Meaning |
|---|---|
| `points` | a dictionary from injection point names to one injector or a list of injectors |
| `seed` | an integer; `None` draws one from the operating system and keeps it. A NumPy `SeedSequence` or `Generator` is accepted and reduced to an integer |
| `name` | free text, saved with the campaign |
| `log` | an `InjectionLog` to write to, in place of a new one (it is emptied at every reset) |
| `record_data_errors` | `True`: every wrong value is also stored in the log as a `DataErrorRecord` |
| `t0` | the time at which a run starts (times drawn "from the start of the run" count from here) |

| Method | What it does |
|---|---|
| `advance(t, host=None)` | one step: moves the clock to `t`, ends faults whose effect is over, asks triggers and events, resolves chains. `t` must not decrease |
| `apply(point, value, t=None, host=None)` | passes `value` through the injectors of `point` in their order and returns the resulting value. With `t` later than the last step, advances first. A point without injectors returns the value unchanged |
| `inject(point, value, t=None, host=None)` | the same, but returns the whole `Outcome` |
| `activate(name, t=None, host=None)`, `deactivate(name, t=None, host=None)` | starts or ends the fault of one injector now, regardless of its event or effect; recorded with the source `"manual"` |
| `reset(seed=None, t0=None, host=None)` | a new run: all injectors dormant, clock at the start, log emptied. Without `seed` the same realisation as before; with a new `seed` a new one. Returns the campaign itself, so `copy.deepcopy(campaign).reset()` gives a fresh copy |
| `attach(point, injector)` | adds an injector to a point |
| `get(name)`, `points()`, `at(point)`, `active(point=None)` | one injector by name; the point names; the injectors of a point; the injectors that are active now |
| `seed`, `log`, `injectors`, `t`, `name` | the seed in use; the `InjectionLog`; the list of all injectors; the current time; the name |
| `spec()`, `to_json(**options)` | the description of the campaign as a dictionary, or as JSON text |
| `Campaign.from_spec(spec, classes=None)`, `Campaign.from_json(text, classes=None)` | rebuild a campaign from a description; `classes={"Name": Class}` supplies classes of your own that are not registered |

`host` is any object of your simulation that your own fault types, events or
effects want to look at; it reaches them as `ctx.host`.

## Outcome and MISSING

`campaign.inject` and `injector.inject` return an `Outcome`:

| Field | Meaning |
|---|---|
| `value` | the value that leaves the injection point (possibly `MISSING`) |
| `t`, `point` | the time of the current step; the name of the point |
| `active` | names of the injectors at this point whose fault was active and was applied to this value |
| `data_error` | `True` if the value that leaves differs from the value that entered. Filled in by the campaign only |
| `caused_by` | names of the injectors whose fault changed the value on its way through the point. Filled in by the campaign only |
| `missing` | `True` if `value` is `MISSING` |
| `clean` | the opposite of `data_error` |

`MISSING` is the single object that stands for "no value arrived". It is not
a number and not `None`; compare with `is`:

```python
from fiblock import MISSING, Campaign, ConstantTime, Deterministic, FaultInjector, PacketLoss

campaign = Campaign({"link": FaultInjector(PacketLoss(), Deterministic(2.0), ConstantTime(2.0))}, seed=1)

held = 0.0                                      # the receiver of this model keeps the last value it got
for t in range(5):
    campaign.advance(t)
    message = campaign.apply("link", 10.0 + t)
    if message is not MISSING:
        held = message
    print(t, message, held)
```

```text
0 10.0 10.0
1 11.0 11.0
2 MISSING 11.0
3 MISSING 11.0
4 14.0 14.0
```

## Records and the log

`InjectionRecord`: one per activation and per deactivation of a fault.

| Field | Meaning |
|---|---|
| `kind` | `"activation"` or `"deactivation"` (the constants `ACTIVATION` and `DEACTIVATION`) |
| `time` | the time of the step at which it happened |
| `injector`, `fault_type`, `point` | the injector's name, the class name of its fault type, its injection point |
| `parameters` | the parameters of the fault type at that moment, as plain data |
| `sampled` | what was drawn or computed at that moment ([next section](#what-sampled-contains)); empty for a deactivation |
| `source` | the cause. Activation: the class name of the event (`"Deterministic"`, `"FailureRate"`, ...), `"trigger:<source injector>"`, or `"manual"`. Deactivation: `"expired"` (the effect ended) or `"manual"` |
| `seed` | where the injector's random stream comes from: `{"root_seed": campaign seed, "name_key": number derived from the injector's name}`, or `{"seed": ...}` for an injector used alone |

`DataErrorRecord`: one per wrong value, stored only with
`record_data_errors=True`.

| Field | Meaning |
|---|---|
| `kind` | `"data_error"` (the constant `DATA_ERROR`) |
| `time`, `point` | the time of the step; the injection point |
| `before`, `after` | the value that entered and the value that left (possibly `MISSING`) |
| `caused_by` | names of the injectors whose fault changed the value |
| `active` | names of all injectors whose fault was applied to this value |

`InjectionLog` (`campaign.log`) is a Python list of these records in the order
in which they occurred, with:

| Method | Returns |
|---|---|
| `faults()` | only the activation and deactivation records |
| `data_errors()` | only the data-error records |
| `filter(kind=None, injector=None, point=None)` | the records that match all the given conditions (for a data-error record, `injector` matches `caused_by`); the result is a log again and can be filtered further |
| `counts()` | the number of records of each kind |
| `to_dicts()` | the records as dictionaries |
| `to_json(**options)` | the records as JSON text; a NumPy array is written as a list, `MISSING` as `{"kind": "MISSING"}` |

`print(record)` gives one readable line per record. `Recorder` is the
interface an injector writes to: any object with a method `record(record)`.

## What sampled contains

`sampled` of an activation record always has `activation_time` (the time of
the step). The event, the effect, the fault type and the trigger add:

| Added by | Entries |
|---|---|
| `Deterministic` | `scheduled_time`: the configured time |
| `FailureProbability` | `step_probability`: the configured probability |
| `FailureRate` | `rate`: the rate at this step; `step_probability`: the probability of activating in this step |
| `MeanTimeToFailure`, `FailureTimeDistribution` | `time_to_failure`: the drawn time; `scheduled_time`: the time at which the fault was due |
| a trigger | `trigger_source`: the injector that fired it; `trigger_delay`: the delay; `scheduled_time`: the time at which the fault was due |
| `ConstantTime`, `MeanTimeToRepair`, `DurationDistribution` | `duration`: the configured or drawn duration |
| `Freeze` | `frozen_value`: the value it holds (`None` if no value had passed) |
| `Delay` | `delay`: the configured or drawn delay |

`scheduled_time` can be earlier than `activation_time`: the fault was due
between two steps and activated at the later one.

## Writing your own classes

`FaultType`, `FaultEvent` and `FaultEffect` are the base classes; the
[user guide](USER_GUIDE.md#10-a-fault-type-of-your-own) shows one of each.

| Base class | Method you write | Optional methods |
|---|---|---|
| `FaultType` | `apply(value, ctx)` → the corrupted value, or `MISSING` | `observe(value, ctx)` (sees every value entering, active or not), `on_activate(ctx)` (may return a dictionary for `sampled`), `on_deactivate(ctx)`, `reset()` (clear state at the start of a run) |
| `FaultEvent` | `poll(ctx)` → `None` (stay dormant) or a dictionary for `sampled` (activate now) | `reset(ctx)` (start of a run), `on_deactivated(ctx)` (its fault has ended) |
| `FaultEffect` | `expired(ctx)` → `True` when the fault is over | `start(ctx)` (at activation; may return a dictionary for `sampled`) |

`ctx` is an `InjectionContext`:

| Field | Meaning |
|---|---|
| `t`, `dt` | the time of the current step; the time since the previous step (0 at the first) |
| `elapsed`, `t_activated` | the time since the current activation, and its time (`None` while dormant) |
| `rng` | the injector's own NumPy random generator; use it for everything random |
| `host` | the object your simulation passed as `host=`, or `None` |
| `injector`, `fault` | the injector and its fault type |

`register` is a class decorator that makes a class known under its name, so
that `Campaign.from_json` can rebuild it and `catalogue()` lists it. A fault
type describes itself from the arguments of its `__init__` (store each in an
attribute of the same name); an event or effect should be a dataclass.

## Public interface and internals

**Public** are the names that can be imported from `fiblock` itself, listed
in `fiblock.__all__`, with the arguments, methods and fields described in
this reference, the format of a saved campaign, and `fiblock.__version__`.
These are what a program that uses FIBlock should rely on; a change to them
is recorded in the [change log](../CHANGELOG.md).

**Internal**, and free to change without notice:

* everything whose name starts with an underscore (for example the `_fired`
  or `_scheduled` state of an event);
* the paths of the modules below `fiblock` (`fiblock.core.injector`, ...):
  import from `fiblock`, not from them;
* the methods of `FaultInjector` and `Campaign` that this reference does not
  list (`poll`, `poll_trigger`, `notify`, `seed_from`, `context`, `eligible`):
  they are the mechanism by which a campaign drives its injectors.

The library is at an early stage (version 0.x): the public interface may
still change between versions where a correction requires it, and the change
log says so when it does.
