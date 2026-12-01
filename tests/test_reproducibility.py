"""A seeded campaign gives the same realisation in every process and in every environment.

The random streams are derived from the campaign seed and the injector names
with SHA-256, not with Python's built-in ``hash`` (which differs from process
to process). The stored reference values of ``reference_campaign.py`` make
the comparison across Python versions, NumPy versions and operating systems:
every environment in which these tests pass produced the same activation
times.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import reference_campaign

SCRIPT = Path(reference_campaign.__file__).resolve()


def in_a_new_process(hash_seed, cwd):
    env = dict(os.environ, PYTHONHASHSEED=str(hash_seed))
    done = subprocess.run([sys.executable, str(SCRIPT)], cwd=str(cwd), env=env, capture_output=True, text=True,
                          encoding="utf-8", timeout=300)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_two_separate_processes_give_the_same_realisation(tmp_path):
    first = in_a_new_process(hash_seed=1, cwd=tmp_path)
    second = in_a_new_process(hash_seed=987654, cwd=tmp_path)
    assert first == second


def test_a_separate_process_gives_the_stored_reference(tmp_path):
    printed = in_a_new_process(hash_seed=0, cwd=tmp_path)
    assert printed["activations"] == reference_campaign.ACTIVATION_TIMES
    assert printed["deactivations"] == reference_campaign.DEACTIVATION_TIMES
    assert printed["first_time_to_failure"] == 22.721296521 and printed["first_duration"] == 2.253375968


def test_this_process_gives_the_stored_reference_and_reset_repeats_it():
    campaign = reference_campaign.build()
    values = reference_campaign.run(campaign)
    assert reference_campaign.times(campaign, "activation") == reference_campaign.ACTIVATION_TIMES
    records = campaign.log.to_dicts()
    campaign.reset()
    assert reference_campaign.run(campaign) == values and campaign.log.to_dicts() == records
