# Known limitations

What FIBlock does not do, and the behaviour a user should know about before
relying on a result. Each item was checked against version 0.3.1. None of
them is hidden by the library; where a check on your side is cheap, it is
given.

## Scope

* **No propagation model, no failure criterion.** FIBlock changes values at
  injection points and records it. How an error travels through the system
  and what counts as a failure of the system is decided by your simulation.
* **Discrete steps only.** Faults start and end at the times at which your
  simulation calls `advance`. A fault scheduled between two steps starts at
  the later one, and a fault shorter than a step still acts on the values of
  one step. With a solver of variable step size, the times at which faults
  start and end follow the solver's steps.
* **Simulations in Python.** There is no connection to Simulink or to other
  simulation tools in this library. The original FIBlock for Simulink is a
  separate library.
* **Not a real-time or hardware tool.** Time is the number your simulation
  passes in; nothing is measured against a clock.

## Stepping and time

* **A second `advance` with the same time counts as a step for an event that
  draws at every step.** `FailureProbability` draws once per call of
  `advance`, so calling `advance(5.0)` twice gives the fault two chances at
  t = 5. (`FailureRate` is not affected: the second call has a step length of
  zero. Events with a drawn or fixed time are not affected.) Call `advance`
  once per step; `apply(point, value, t=...)` never advances twice for the
  same time.
* **`FailureProbability` depends on the step size.** It is a probability per
  step. Halving the step doubles the expected number of activations per unit
  of time. Use `FailureRate` when the step size may change.
* **`FailureRate` cannot activate at the first step of a run**, because no
  time has passed yet. It also reads a time-varying rate at the end of each
  step, so a rate that changes strongly within one step is approximated.
* **Order within a step.** `advance` first, then the values. A value passed
  before the first `advance` of a run meets dormant injectors.
* **Injectors act in the order of the campaign.** Within one step the
  injectors are stepped in the order in which they were attached, and the
  injectors of one point act on a value in that order.

## Triggers

* **A trigger's random numbers come from the dependent injector.** The
  decision whether a trigger fires (`probability`) and a drawn `delay` use the
  random stream of the injector that owns the trigger, not that of the source.
  Changing the trigger's parameters therefore shifts the later draws of the
  dependent injector's event, effect and fault type, and leaves the source's
  realisation untouched.
* **A source name that matches no injector is not reported.** The trigger
  simply never fires. Compare the names in `by` with
  `[injector.name for injector in campaign.injectors]`.
* **A trigger that falls due while its injector is active waits.** The
  injector is activated again at the step at which its current activation
  ends. It is not lost and not merged with the running activation.
* **Triggers need a campaign.** An injector used alone has nobody to deliver
  the activations of other injectors to it.
* **A trigger listens to activations only**, not to deactivations and not to
  data errors.

## Evidence

* **A data error means "the value changed", decided by `!=`.** A `NaN` is
  never equal to itself, so a `NaN` that passes an injection point is
  reported as a data error even when no fault is active. If your signals can
  be `NaN`, count data errors only where `outcome.active` is not empty.
* **An injector used alone does not report data errors.** `data_error` and
  `caused_by` of the outcome are filled in by the campaign.
* **A misspelt injection point is not an error.** `campaign.apply("presure", x)`
  returns `x` unchanged, as for any point without injectors. Check
  `campaign.points()` against the names your simulation uses.
* **The log is emptied by `reset`,** and a log object passed to a second
  campaign is emptied when that campaign is created. Copy or save the records
  of a run before the next one starts; use one log per campaign.
* **A fault still active when the run ends has no deactivation record.** To
  compute the time under fault, close such an activation at the end time of
  the run yourself (example `06` does so).
* **Records hold the parameters of the fault type only.** The parameters of
  the event and the effect are in the saved campaign (`campaign.spec()`), and
  what they drew is in `sampled`.

## Arguments are not checked

* **The values of arguments are taken as given.** `PacketLoss(1.5)` acts like
  1.0; a trigger probability above 1, a negative rate or a negative duration
  is accepted without a message. Give probabilities between 0 and 1 and
  non-negative times.
* **A misplaced argument is reported late and not helpfully.** An event and
  an effect given in each other's place, a class given without parentheses
  (`Freeze` for `Freeze()`), or a fault type given where a `FaultInjector` is
  expected is accepted at first and fails with an `AttributeError` or
  `TypeError` when the campaign is created or first stepped. The order is
  always `FaultInjector(fault type, fault event, fault effect)`.
* **Injector names within one campaign must differ;** a repeated name is
  refused when the campaign is created.

## Objects and copies

* **One injector belongs to one campaign.** Placing the same injector object
  in two campaigns lets both drive it and sends its records to the campaign
  that took it last. Describe the injector again, or use `copy.deepcopy`.
* **A parameter changed through an object shared by several injectors reaches
  one of them.** An object given to a second injector stays with that one,
  and the first continues with a copy (this is what keeps the injectors from
  disturbing each other). Change parameters through `injector.fault`,
  `injector.event`, `injector.effect`, which are always the objects in use.
* **The copy is a deep copy.** A fault type, event or effect of your own that
  refers to a large object of your simulation would have that object copied
  with it if it is ever shared by two injectors. Pass such objects as
  `host=` instead of storing them in the fault description.

## Reproducibility

* **A realisation belongs to a version.** Version 0.3.0 changed the stepping
  of events that draw at every step, so some seeded campaigns give other
  realisations than under 0.2.0 ([change log](../CHANGELOG.md)). The version
  is written into every saved campaign.
* **NumPy's random generator.** The streams come from
  `numpy.random.default_rng`. NumPy does not promise that the same seed gives
  the same numbers in every future version. A stored reference realisation is
  part of the tests ([testing](TESTING.md)), so a change would be noticed.
* **Injectors without a name** get a name that contains their position in the
  campaign; adding an injector before them changes their name and thereby
  their random stream.
* **Functions cannot be saved.** A distribution or a rate given as a Python
  function is saved as text and has to be supplied again in code.
* **A campaign cannot be saved in the middle of a run** as a description; the
  description always starts at the beginning. (A running campaign can be
  copied with `copy.deepcopy` or pickled, state included.)

## Fault types

* **`Freeze` and `Delay(gap="hold")` need to have seen a value.** If the fault
  activates before any value has passed the point, `Freeze` lets values
  through unchanged and `Delay(gap="hold")` returns the current value until a
  delayed one is due.
* **`BitFlip` acts on every value that passes while it is active**, not once
  per activation; combine it with `Once()` for a single upset. Flipping bits
  of a float can produce infinity or `NaN`.
* **`Delay` drops what is under way when it ends.** Values still queued at
  the deactivation are not delivered.
* **`MeanTimeToFailure` and `FailureTimeDistribution` have different defaults
  for `repeat`** (`True` and `False`).

## Platforms

The library is pure Python and uses only NumPy. It was run with the Python
and NumPy versions and on the operating system listed in
[TESTING.md](TESTING.md); other platforms are prepared for automated testing
but have not been run yet, as that document states.
