# Examples

Seven complete scripts, each a little further than the one before. Every
script runs on its own against the installed library, needs nothing but
FIBlock and NumPy, leaves no file behind, and finishes in a moment:

```text
python -m pip install "git+https://github.com/TagirFabarisov/FIBlock-Py"
python examples/00_minimal_noise.py
```

Most scripts print the values as they pass the injection points and then the
log, so the output shows both what the system saw and what FIBlock did (`02`
prints the activation records of three seeds, `05` the saved description of a
campaign, `06` a summary table of a small simulation).

| Script | What it shows | Guide section | In the output, look for |
|---|---|---|---|
| `00_minimal_noise.py` | **Start here.** A system that already exists (a tank, a temperature sensor, a thermostat) and the two calls that connect FIBlock to it. Noise on the sensor from t = 3 for 4 time units. | [2](../docs/USER_GUIDE.md#2-one-fault-in-your-own-simulation) | the readings differ from the true value at t = 3 to 6; one activation and one deactivation record |
| `01_deterministic.py` | Faults at fixed times, nothing random: a bias on one sensor, a freeze on another, two injection points. | [2](../docs/USER_GUIDE.md#2-one-fault-in-your-own-simulation), [6](../docs/USER_GUIDE.md#6-several-faults) | methane reads 1.30 at t = 120 to 140; the water reading at t = 140 is still the one of t = 130 |
| `02_stochastic_seeded.py` | Random activation and random duration under a seed: a Weibull wear-out with a mean time to repair, a link with a failure rate. | [5](../docs/USER_GUIDE.md#5-stochastic-faults-and-seeds) | `seed 42 twice identical: True`, `seed 42 vs 43 identical: False`; the drawn times in the records |
| `03_custom_fault_type.py` | A fault type of your own in a dozen lines: a class with one method. | [10](../docs/USER_GUIDE.md#10-a-fault-type-of-your-own) | the reading is cut at a ceiling that sinks from 8.0; the parameters of your class in the saved description of the injector |
| `04_chained_faults.py` | Chained faults through the trigger input: a bit flip forces a delay on a link, the delay forces packet loss, the loss forces a spike on a command. Which fault caused which wrong value. | [7](../docs/USER_GUIDE.md#7-chained-faults-the-trigger-input), [3](../docs/USER_GUIDE.md#3-what-happened-flags-outcomes-records) | the chain `via trigger:flip`, `via trigger:late`, `via trigger:drop`; the data-error records name the injectors that caused each wrong value |
| `05_programmatic_and_replay.py` | Another program in control: a search writes the fault value between runs; the campaign is exported as plain data and replayed exactly. | [8](../docs/USER_GUIDE.md#8-faults-controlled-by-another-program), [9](../docs/USER_GUIDE.md#9-saving-and-replaying-a-campaign) | `replayed worst deviation identical: True`; the exported description |
| `06_inside_a_simulator.py` | FIBlock built into a simulator used by others: named injection points, a campaign per run, a receiver that handles lost values, a summary of the evidence over several seeds, saving the campaign and the log to files and repeating the run from the file. | [11](../docs/USER_GUIDE.md#11-fiblock-inside-a-larger-application) | the table over seeds 1 to 3; `run repeated from the file is identical: True` |

The scripts are run by the tests of the library
([docs/TESTING.md](../docs/TESTING.md)), so they work with the version they
are distributed with.
