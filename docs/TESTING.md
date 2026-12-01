# Testing

How to check FIBlock on your own computer, what the tests cover, and with
which Python and NumPy versions and on which operating system the library
has actually been run.

## Checking an installation

`scripts/verify_installation.py` checks the library the way a user gets it
(for the two forms that read the directory `dist`, create it first with
`python -m pip install build` and `python -m build`):
it creates a fresh virtual environment in a temporary directory, installs
FIBlock into it, copies the tests, examples and documents to a directory
outside the source tree, and there runs the tests, every example, and a
seeded campaign in two separate processes. It needs only Python and access
to the Python Package Index (for NumPy and pytest).

```text
python scripts/verify_installation.py .                          from this copy of the repository
python scripts/verify_installation.py path/to/fiblock-0.3.1-py3-none-any.whl
python scripts/verify_installation.py dist --wheel               the wheel in the directory dist
python scripts/verify_installation.py dist --sdist               the source distribution in dist
python scripts/verify_installation.py . --numpy "numpy==1.22.*"  with a particular NumPy
```

It ends with a summary such as

```text
installed   : fiblock-0.3.1-py3-none-any.whl
environment : Python 3.12.16, NumPy 2.5.5, fiblock 0.3.1, darwin
tests       : 181 passed, 0 failed, 0 skipped
examples    : 7 of 7 ran without error
seeded run  : same in two processes: True; same as the stored reference: True; digest 95c91baaaf00820f
RESULT      : everything succeeded
```

The `digest` is a fingerprint of the realisation of the seeded campaign in
`tests/reference_campaign.py`. It must be the same in every environment; if
yours differs from the one above, random numbers are drawn differently on your
system and seeded results will not match those obtained elsewhere.

## Running the tests while working on the library

```text
python -m pip install --upgrade pip        (an installation "in place" needs pip 21.3 or newer)
python -m pip install -e ".[test]"         from the root of the repository
python -m pytest
```

The tests import the installed package. The source tree is deliberately not
put on the import path by the test configuration, so that a test run also
says something about the installation; the first lines of the report name the
version and the location of the library that was tested. Installed "in place"
(`-e`), that location is `src/fiblock` of your copy, and changes to the source
take effect at once. After changing the version number, install again, or the
test that compares the installed version with the code will fail.

## What the tests cover

| File | Subject |
|---|---|
| `test_types.py`, `test_events.py`, `test_effects.py` | every fault type, fault event and fault effect on its own |
| `test_injector.py` | an injector used without a campaign |
| `test_campaign.py` | several injectors, order at one point, chained faults, seeds, fault types of the user |
| `test_stepping.py` | one step of a campaign: every event is asked once; chains resolve through the trigger inputs; realisations that are the same as in version 0.2.0 |
| `test_shared_objects.py` | one fault type, event, effect or trigger object given to two injectors (corrected in 0.3.1), also through copies and pickles; a campaign that shares nothing gives the realisation of version 0.3.0 |
| `test_logger.py`, `test_spec_replay.py` | the records; saving a campaign as plain data and replaying it |
| `test_interface.py` | the public names, the catalogue, `python -m fiblock`, the version, writing the log as JSON |
| `test_reproducibility.py`, `reference_campaign.py` | a seeded campaign gives the stored reference realisation, in this process and in two separate processes |
| `test_examples.py` | every script in `examples/` runs in a process of its own and prints what its description promises |
| `test_documentation.py` | every Python block of the README and of `docs/` runs on its own and prints the output shown after it; links between the documents lead somewhere; the reference lists every building block with its real parameters |

Reference values from an earlier version are kept in the tests only where a
correction must not change a realisation (`test_stepping.py`,
`reference_campaign.py`). They are compared as activation times and a few
drawn values, not byte by byte.

## Where the library has been run

On 1 December 2026, version 0.3.1 was checked with
`scripts/verify_installation.py` on **macOS 26.6 on Apple silicon (arm64)**,
in a fresh environment for every line:

| Python | NumPy | From the wheel | From the source distribution | Tests | Examples | Seeded campaign |
|---|---|---|---|---|---|---|
| 3.9.6 | 2.0.2 | installed | installed | 181 passed | 7 of 7 | reference, same in two processes |
| 3.10.22 | 2.2.6 | installed | installed | 181 passed | 7 of 7 | reference, same in two processes |
| 3.11.18 | 2.4.6 | installed | installed | 181 passed | 7 of 7 | reference, same in two processes |
| 3.12.16 | 2.5.5 | installed | installed | 181 passed | 7 of 7 | reference, same in two processes |
| 3.13.18 | 2.5.5 | installed | installed | 181 passed | 7 of 7 | reference, same in two processes |
| 3.14.10 | 2.5.5 | installed | installed | 181 passed | 7 of 7 | reference, same in two processes |
| 3.9.6 | 1.22.4 (oldest supported) | installed | not run | 181 passed | 7 of 7 | reference, same in two processes |
| 3.10.22 | 1.22.4 (oldest supported) | installed | not run | 181 passed | 7 of 7 | reference, same in two processes |

The tests, the examples and the seeded campaign were run once after the
installation from the wheel and once after the installation from the source
distribution, with the same result. The NumPy version in each line is the one
pip chose for that Python, except in the last two lines. The digest of the
seeded campaign was `95c91baaaf00820f` in every line, so the same seed gave
the same realisation with all these Python and NumPy versions.

**Not yet run: Linux and Windows.** Nothing in the library is specific to an
operating system (pure Python, NumPy as the only dependency), and the tests
and examples avoid what is known to differ (they use no shell commands, no
fixed path separators, read and write text as UTF-8, and print only ASCII),
but this is an expectation, not an observation.

## Automated testing on other platforms

`.github/workflows/tests.yml` describes the same check for GitHub's machines:
on every push and pull request it builds the wheel and the source
distribution once, and then runs `scripts/verify_installation.py` for both on
Linux, Windows and macOS with Python 3.10 to 3.14, and with Python 3.9 on
Windows and macOS (Python 3.9 is no longer offered for GitHub's current Linux
machines), plus one job with the oldest supported NumPy.

**This workflow has been written but never executed**, because executing it
requires the file to be pushed to GitHub. What remains to be done:

1. push the commit that contains `.github/workflows/tests.yml` (GitHub
   Actions must be enabled for the repository; for a public repository the
   use is free of charge);
2. open the "Actions" tab of the repository and read the result of each job;
   each job ends with the summary shown at the top of this document;
3. compare the digest of the seeded campaign in the Linux and Windows jobs
   with `95c91baaaf00820f`. If it is the same, seeded results carry over
   between the three operating systems; record the outcome in the table
   above.

Until then, the statement of this document for Linux and Windows is "prepared,
not run".
