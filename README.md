# FIBlock for Python

FIBlock is a library for **model-based fault injection** into simulations of
cyber-physical systems. You have a simulation, written by you, in Python; you
want to know what the system does when a sensor drifts, a message is lost, an
actuator loses effectiveness or a controller word has a flipped bit. FIBlock
introduces such faults into the values of your simulation, at places you
choose, at times that are fixed, random or decided by another program, and it
keeps a record of every fault it activated.

A fault is described by three independent choices, as in the original FIBlock
block for Simulink:

```text
FaultInjector( fault type , fault event , fault effect , trigger=... )
               what         when          how long       forced by another injector
```

FIBlock does not simulate anything itself and makes no assumption about your
simulator. It is a library your simulation calls at two places.

## Installation

FIBlock needs Python 3.9 or newer and NumPy (1.22 or newer); NumPy is
installed automatically. The package is not on the Python Package Index yet;
install it from this repository:

```text
python -m pip install "git+https://github.com/TagirFabarisov/FIBlock-Py"
```

(this form needs `git`; a separate environment, `python3 -m venv .venv` and
`source .venv/bin/activate`, on Windows `.venv\Scripts\activate`, is
recommended; to obtain a particular state of the library, append `@` and a
commit identifier or tag to the address)

or, from a copy of the repository on your computer (`git clone`, or the ZIP
file from GitHub):

```text
python -m pip install /path/to/FIBlock-Py
```

To check the installation, print the version and the list of available fault
types, events and effects:

```text
python -m fiblock
```

## Quick start

A tank whose temperature sensor feeds a thermostat. The sensor reading passes
through FIBlock at an **injection point** called `"temp_sensor"`; the
thermostat then acts on what FIBlock returns. Paste this into a file and run
it; the block after it is what it prints.

```python
from fiblock import Campaign, ConstantTime, Deterministic, FaultInjector, Noise

# --- your system, unchanged: a tank whose temperature sensor feeds a thermostat
temperature = 20.0

def thermostat(reading):
    return reading < 21.0          # heater on below 21 degrees

# --- FIBlock: one injection point named "temp_sensor", one injector on it
campaign = Campaign({
    "temp_sensor": FaultInjector(
        Noise(value=0.5),          # what: gaussian noise, amplitude 0.5 degrees
        Deterministic(time=3.0),   # when: from t = 3
        ConstantTime(value=4.0),   # how long: for 4 time units
    ),
}, seed=1)

# --- your loop, with the two FIBlock calls inserted
for t in range(10):
    campaign.advance(t)                                   # (1) once per step: faults start and end here
    reading = campaign.apply("temp_sensor", temperature)  # (2) the sensor value passes the injection point
    heater_on = thermostat(reading)                       # the controller sees the corrupted reading
    temperature += 0.3 if heater_on else -0.3             # your physics, untouched
    print(f"t={t}  true={temperature:5.2f}  sensor reads={reading:5.2f}  heater={'on' if heater_on else 'off'}")

for record in campaign.log:                               # what FIBlock did
    print(record)
```

```text
t=0  true=20.30  sensor reads=20.00  heater=on
t=1  true=20.60  sensor reads=20.30  heater=on
t=2  true=20.90  sensor reads=20.60  heater=on
t=3  true=21.20  sensor reads=19.58  heater=on
t=4  true=20.90  sensor reads=21.87  heater=off
t=5  true=21.20  sensor reads=20.71  heater=on
t=6  true=21.50  sensor reads=20.70  heater=on
t=7  true=21.20  sensor reads=21.50  heater=off
t=8  true=20.90  sensor reads=21.20  heater=off
t=9  true=21.20  sensor reads=20.90  heater=on
t=3 activation    Noise@temp_sensor#0 (Noise on temp_sensor) via Deterministic sampled={'activation_time': 3.0, 'scheduled_time': 3.0, 'duration': 4.0}
t=7 deactivation  Noise@temp_sensor#0 (Noise on temp_sensor) via expired
```

From t = 3 to t = 6 the thermostat acts on a noisy reading, so its decisions
can differ from those it would take without the fault; before and after, it
reads the true value (the reading at a
step is the temperature at the end of the step before). The last two lines
are FIBlock's own record of the fault: when it started, why, what was drawn at
that moment, and when it ended. With the same `seed` the run is the same every
time.

The same two calls connect FIBlock to any simulation: `advance(t)` once per
step, and `apply(point, value)` wherever a value passes a place at which a
fault may occur. An injection point can be a sensor reading, a message on a
link, a controller word, or a parameter of a component (route a pump's
capacity through a point with a `Gain(0.6)` on it and the pump runs at 60 %
while the fault is active).

## Where to go next

| You want to | Read |
|---|---|
| learn the library step by step, from one fault to chained and stochastic faults, saving and replaying | [docs/USER_GUIDE.md](docs/USER_GUIDE.md) |
| look up a fault type, event or effect, the exact meaning and time unit of each parameter, the fields of a record | [docs/REFERENCE.md](docs/REFERENCE.md) |
| know what the library does not do, and what to be careful about | [docs/LIMITATIONS.md](docs/LIMITATIONS.md) |
| run complete scripts | [examples/](examples/README.md) |
| understand how the library is built, and how its terms map to the original block | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| run the tests, or check the library on your computer | [docs/TESTING.md](docs/TESTING.md) |
| see what changed between versions | [CHANGELOG.md](CHANGELOG.md) |

From Python, `print(fiblock.catalogue())` lists every fault type, event, effect
and distribution with its parameters.

## Scope

FIBlock introduces faults at injection points chosen by you and records what
it did. It reports whether the value leaving a point differs from the one
that entered (a *data error*). It does not model how an error propagates
through the rest of the system, and it does not decide what a failure of the
system is; both belong to your model of the system.

## Relation to the original FIBlock

The original FIBlock is a block library for MATLAB/Simulink:
<https://github.com/TagirFabarisov/FIBlock>. This Python library is written
from scratch; it shares no code with the Simulink library and does not need
MATLAB. It keeps the structure of the original block (fault type, fault
event, fault effect, trigger input, enable switch, record of injection
points) and its names; the table that maps the original terms to the Python
names is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#terminology-map).

## How to cite

If you use FIBlock in your research, please cite the paper that introduced it:

> T. Fabarisov, I. Mamaev, A. Morozov, and K. Janschek,
> "Model-based Fault Injection Experiments for the Safety Analysis of
> Exoskeleton System," *Proceedings of ESREL 2020 / PSAM 15*, 2020.
> arXiv:[2101.01283](https://arxiv.org/abs/2101.01283).

and, to make your results reproducible, name the version of this library that
you used (`fiblock.__version__`; it is also written into every saved
campaign). [CITATION.cff](CITATION.cff) holds the same information in a form
that reference managers and GitHub ("Cite this repository") can read.

## Licence

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
