# Changes

The versions of FIBlock for Python, newest first. A version number is written
into every saved campaign (`campaign.spec()["fiblock"]`), so stored campaigns
and results can be told apart. Where a version changes the random realisation
of a seeded campaign, this is stated under "Implication for reproducibility".

No version has been published as a release or on the Python Package Index
yet; the dates are those of the corresponding state of the repository.

## 0.3.1 (not yet published)

### Corrected: one object given to two injectors

*What was wrong (up to 0.3.0).* A fault type, fault event, fault effect and
trigger object keeps run-time state for one injector: a `Deterministic` event
remembers that it has fired, a `MeanTimeToRepair` effect the duration it
drew, a `Freeze` the value it holds. When the same object was given to two
injectors, for example through a shared description

```text
window = dict(event=Deterministic(600.0), effect=ConstantTime(300.0))
FaultInjector(Bias(1), name="a", **window)
FaultInjector(Bias(1), name="b", **window)
```

the two injectors disturbed each other, and nothing reported it. In this
example the second injector never activated, because the shared event had
already fired for the first. A copy of a whole dictionary of injectors made
with `copy.deepcopy` preserved the sharing and with it the defect.

Affected were objects that keep state:

| Shared object | Effect of sharing up to 0.3.0 |
|---|---|
| `Deterministic` | only one of the injectors activated |
| `FailureProbability(repeat=False)`, `FailureRate(repeat=False)` | only one of the injectors activated |
| `MeanTimeToFailure`, `FailureTimeDistribution` | one failure time for both; the injectors took each other's activations |
| `MeanTimeToRepair`, `DurationDistribution` | the duration drawn for the later activation replaced that of the earlier |
| `Freeze`, `Delay` | the held value, or the queue of delayed values, of one injection point appeared at the other |
| `Trigger` with a drawn `delay` or a `probability` below 1 | the injectors took each other's scheduled activations |
| a fault type, event or effect of the user that keeps state | as its state implies |

Not affected, because they keep no state or their state has no influence:
`Never`, `FailureProbability` and `FailureRate` with `repeat=True`, `Once`,
`ConstantTime`, `InfiniteTime`, `Bias`, `Drift`, `Noise`, `Gain`, `StuckAt`,
`BitFlip`, `PacketLoss`, a `Trigger` without delay and probability, and all
distribution objects.

*What is corrected.* An injector uses the objects it is given. If one of them
is already in use by another injector, that other injector continues with a
copy of its own, taken at that moment together with its state. Every injector
therefore behaves as if it had been given separate objects: alone, in a
campaign, and in copies made with `copy.deepcopy` or `pickle`. The rule is
applied when an injector is created, when it is restored from a copy, and at
every reset.

*What to be aware of.* A parameter changed through an object that was given
to several injectors now reaches the injector that received the object last,
not all of them. To change a parameter of a particular injector, address it
through the injector (`injector.fault.value = ...`, `injector.event.time = ...`);
these are always the objects the injector uses. For an object given to one
injector only, nothing changes: `bias.value = ...` still reaches that injector.

*Implication for reproducibility.* None for campaigns in which no object is
shared between injectors: their random realisations are identical to 0.3.0
(a stored realisation of 0.3.0 is part of the tests). Campaigns that did
share an object with state gave wrong results before and give the results of
separate objects now.

### Corrected: writing the log as JSON

`campaign.log.to_json()` failed with a `TypeError` as soon as the log held a
data-error record whose value was `MISSING` or a NumPy array, that is, with
`record_data_errors=True` after the first lost packet. Such values are now
written as plain data (`{"kind": "MISSING"}`, a list). `to_dicts()` is
unchanged.

### Added

* `fiblock.catalogue()` lists the available fault types, fault events, fault
  effects and distributions; printing it gives a table with parameters and
  one line of description. `python -m fiblock` prints the installed version
  and that table.
* One-line descriptions for the classes that had none.
* `Campaign.get`, and with it `activate` and `deactivate`, name the known
  injectors when asked for an unknown one.
* Documentation in `docs/` (user guide, reference, limitations, testing), an
  example of FIBlock inside a simulator (`examples/06_inside_a_simulator.py`),
  `CITATION.cff`, this file.
* Tests that run every Python block of the documentation and every example,
  and that compare a seeded campaign across separate processes.
* `scripts/verify_installation.py`, which checks the library as installed
  into a fresh environment, and `.github/workflows/tests.yml`, which describes
  the same check for Linux, Windows and macOS (written, not yet executed; see
  `docs/TESTING.md`).

### Changed

* Package metadata: the licence is declared as an SPDX expression, the tested
  Python versions are listed, the version number is read from the package, and
  the source distribution contains the documentation, examples and tests.
* The tests run against the installed package; the test configuration no
  longer adds the source tree to the import path.
* The README is now an entry point; its former sections are in `docs/`, and
  its former section "Changes" is the entry for 0.3.0 below.

## 0.3.0 (2026-11-26)

Corrected: a fault event is now asked exactly once per injector per step.

*What was wrong (0.2.0).* After stepping all injectors, the campaign delivers
the records of the step to the trigger inputs so that chained faults resolve
within the step. In doing so it asked every dormant injector again, and that
question went to the fault event as well as to the trigger input. An event
that draws a random number per step (`FailureProbability`, `FailureRate`)
therefore drew a second number in every step in which any injector of the
campaign produced a record: another injector activating or expiring, a manual
`campaign.activate` / `deactivate`, or the injector's own effect expiring. Its
probability of activating in such a step was about twice the specified one,
so its activation statistics depended on how active the rest of the campaign
was.

*What is corrected.* Chained faults are resolved through the trigger inputs
only (`FaultInjector.poll_trigger`); the fault events are asked in
`FaultInjector.step` and nowhere else. Chaining itself is unchanged: a trigger
without delay still activates its injector in the step of its source, through
chains of any length.

*Implication for reproducibility.* For a given seed, 0.3.0 gives a different
random realisation from 0.2.0 for a campaign in which an injector with a
`FailureProbability` or `FailureRate` event was dormant in a step in which a
record was produced. This covers campaigns with several injectors, and also a
single injector whose event repeats after its effect has expired (from the
first expiry onwards; in 0.2.0 it drew twice in the step of the expiry).
Results of such campaigns obtained with 0.2.0 cannot be reproduced exactly
with 0.3.0, and the other way round, and their 0.2.0 activation frequencies
were higher than specified. Unaffected, with identical realisations in both
versions: deterministic events; events that draw their activation time in
advance (`MeanTimeToFailure`, `FailureTimeDistribution`), in any campaign; a
per-step event up to its first activation when no other injector produces a
record before it; a per-step event with `repeat=False`, or with an effect that
never expires, in a campaign without other records. A campaign specification
(`campaign.spec()`, `campaign.to_json()`) records the library version it was
made with under `"fiblock"`, so stored campaigns can be told apart.

*Noticed at the time, not changed* (both still hold and are listed in
[docs/LIMITATIONS.md](docs/LIMITATIONS.md)): calling `advance` twice with the
same time gives a `FailureProbability` event another draw; a trigger's
probability and delay are drawn from the dependent injector's own random
stream.

## 0.2.0 (2026-11-10)

The first numbered version: the state of the library after its initial
development (22 to 28 September 2026).

* The mechanism: `FaultInjector` = fault type + fault event + fault effect,
  with a trigger input for chained faults, an enable switch, a limit on the
  number of activations, and a record of every activation and deactivation.
* Fault types `Bias`, `Drift`, `Noise`, `Gain`, `Freeze`, `StuckAt`,
  `BitFlip`, `Delay`, `PacketLoss`; the `MISSING` value for "nothing arrived".
* Fault events `Deterministic`, `FailureProbability`, `MeanTimeToFailure`,
  `FailureTimeDistribution`, `FailureRate` (with `TabulatedRate`), `Never`.
* Fault effects `Once`, `ConstantTime`, `InfiniteTime`, `MeanTimeToRepair`,
  `DurationDistribution`.
* Distributions `Constant`, `Uniform`, `Normal`, `LogNormal`, `Exponential`,
  `Weibull`, `Gamma`, `Choice`, `Empirical`, `Mixture`, and, added on
  28 September 2026, `Poisson` and `Binomial`.
* `Campaign`: named injection points, one seed with an independent random
  stream per injector, one clock, chaining, observation of data errors,
  export as plain data and exact replay.
* `InjectionLog` with fault records and data-error records.
* Packages `core`, `types`, `events`, `effects`, `distributions`, `campaign`,
  `logger`; examples 00 to 05.
* With this version the package metadata, `fiblock.__version__` and the
  version written into a saved campaign carry the same number.
