"""Every example script runs in a process of its own and prints what its description promises.

The scripts are started with the interpreter that runs the tests, from an
empty working directory, so they use the library as that interpreter finds
it, with no import path arranged for them. They are looked for next to the
``tests`` directory; when the tests are copied elsewhere without the examples,
these tests are skipped.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import fiblock

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"

pytestmark = pytest.mark.skipif(not EXAMPLES.is_dir(), reason="examples/ is not next to the tests directory")

EXPECTED = {       # for each script, lines or parts of lines that must be in its output
    "00_minimal_noise.py": ["t=3  true=21.20  sensor reads=19.58", "t=7  true=21.20  sensor reads=21.50",
                            "t=3 activation    Noise@temp_sensor#0", "t=7 deactivation  Noise@temp_sensor#0"],
    "01_deterministic.py": ["t=  120  methane true=1.00 read=1.30", "t=  140  methane true=1.00 read=1.30   water true=2.70 read=2.65",
                            "t=  150  methane true=1.00 read=1.00   water true=2.75 read=2.75",
                            "t=120 activation    methane_bias", "t=150 deactivation  water_freeze"],
    "02_stochastic_seeded.py": ["seed 42 twice identical: True", "seed 42 vs 43 identical: False", "noisy_methane", "bus_drop"],
    "03_custom_fault_type.py": ["t=3  true=10.0  read=8.0", "t=8  true=10.0  read=5.5", "t=9  true=10.0  read=10.0",
                                "'fault': {'kind': 'Saturation', 'value': 8.0, 'decay_rate': 0.5}"],
    "04_chained_faults.py": ["via Deterministic", "via trigger:flip", "via trigger:late", "via trigger:drop",
                             "t=10 data_error    bus: 10.0 -> 9.0 caused by ['late']"],
    "05_programmatic_and_replay.py": ["most damaging bias found:", "replayed worst deviation identical: True", '"kind": "Bias"'],
    "06_inside_a_simulator.py": ["without faults: worst deviation of the level = 0.35", "the description was never run itself: True",
                                 "a misspelt point is caught by the simulator", "run repeated from the file is identical: True",
                                 f"written by fiblock {fiblock.__version__}"],
}


def run(script, cwd):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(script)], cwd=str(cwd), env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=300)


def test_every_example_is_checked_and_described():
    scripts = sorted(p.name for p in EXAMPLES.glob("*.py"))
    assert scripts == sorted(EXPECTED), "a script was added or removed: update EXPECTED"
    described = re.findall(r"^\| `(\d\d_\w+\.py)` \|", (EXAMPLES / "README.md").read_text(encoding="utf-8"), flags=re.M)
    assert described == scripts, "examples/README.md must list every script, in order"


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_example_runs_and_prints_what_it_promises(name, tmp_path):
    done = run(EXAMPLES / name, tmp_path)
    assert done.returncode == 0, f"{name} ended with an error:\n{done.stderr}"
    assert done.stderr == "", f"{name} wrote warnings or errors:\n{done.stderr}"
    for part in EXPECTED[name]:
        assert part in done.stdout, f"{name}: expected to find {part!r} in the output"
    assert list(tmp_path.iterdir()) == [], f"{name} left files behind"


def test_the_seeded_example_prints_the_same_in_two_processes(tmp_path):
    first, second = (run(EXAMPLES / "02_stochastic_seeded.py", tmp_path) for _ in range(2))
    assert first.returncode == 0 and first.stdout == second.stdout


def test_no_example_arranges_an_import_path():
    for script in EXAMPLES.glob("*.py"):
        text = script.read_text(encoding="utf-8")
        assert "sys.path" not in text and "PYTHONPATH" not in text, f"{script.name} must run against the installed library"
