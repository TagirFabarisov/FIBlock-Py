# FIBlock documentation

Start with the [README](../README.md) of the repository: what the library is
for, how to install it, and a first example. Then, in this order:

| Document | What it is | When to read it |
|---|---|---|
| [USER_GUIDE.md](USER_GUIDE.md) | the library step by step: one fault in your own simulation, what your simulation has to do, reading the evidence, random faults and seeds, several faults, chained faults, control by another program, saving and replaying, a fault type of your own, FIBlock inside a larger application | first, from top to bottom |
| [REFERENCE.md](REFERENCE.md) | tables: every fault type, event, effect and distribution with the meaning and unit of each parameter; `Trigger`, `FaultInjector`, `Campaign`; the fields of an outcome and of a record; which names are public | while working, to look things up |
| [LIMITATIONS.md](LIMITATIONS.md) | what the library does not do, and behaviour to know before relying on a result | before the first real experiment |
| [ARCHITECTURE.md](ARCHITECTURE.md) | how the library is built, the life of one injector within a step, the map from the terms of the original Simulink block to the Python names | to understand or extend the library, or if you know the original FIBlock |
| [TESTING.md](TESTING.md) | how to run the tests, how to check the library on your computer, with which Python and NumPy versions it was run | to verify an installation, or before changing the library |
| [../examples/](../examples/README.md) | seven complete scripts with a table of what each shows | alongside the user guide |
| [../CHANGELOG.md](../CHANGELOG.md) | what changed in each version, and what that means for reproducing earlier results | when changing the version |

The Python blocks in these documents are run by the tests of the library, and
the output shown after a block is compared with what the block really prints.
