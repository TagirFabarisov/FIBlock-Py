"""The public names, the catalogue, the version, and the export of the log."""
import importlib.metadata
import json
import re
import subprocess
import sys

import numpy as np
import pytest

import fiblock
from fiblock import (MISSING, Bias, Campaign, Deterministic, FaultEffect, FaultEvent, FaultInjector, FaultType, InfiniteTime,
                     PacketLoss, register)


def test_every_public_name_exists_and_star_import_gives_exactly_those():
    assert len(set(fiblock.__all__)) == len(fiblock.__all__)
    for name in fiblock.__all__:
        assert hasattr(fiblock, name), name
    namespace = {}
    exec("from fiblock import *", namespace)
    assert set(namespace) - {"__builtins__"} == set(fiblock.__all__)


def test_the_installed_version_is_the_version_of_the_code():
    assert importlib.metadata.version("fiblock") == fiblock.__version__
    assert Campaign({}, seed=1).spec()["fiblock"] == fiblock.__version__


def test_catalogue_groups_the_building_blocks():
    table = fiblock.catalogue()
    assert list(table) == ["fault types", "fault events", "fault effects", "distributions"]
    built_in = {group: sorted(n for n, c in classes.items() if c.__module__.startswith("fiblock.")) for group, classes in table.items()}
    assert built_in["fault types"] == ["Bias", "BitFlip", "Delay", "Drift", "Freeze", "Gain", "Noise", "PacketLoss", "StuckAt"]
    assert built_in["fault events"] == ["Deterministic", "FailureProbability", "FailureRate", "FailureTimeDistribution",
                                        "MeanTimeToFailure", "Never"]
    assert built_in["fault effects"] == ["ConstantTime", "DurationDistribution", "InfiniteTime", "MeanTimeToRepair", "Once"]
    assert built_in["distributions"] == ["Binomial", "Choice", "Constant", "Empirical", "Exponential", "Gamma", "LogNormal",
                                         "Mixture", "Normal", "Poisson", "Uniform", "Weibull"]
    assert all(issubclass(c, FaultType) for c in table["fault types"].values())
    assert all(issubclass(c, FaultEvent) for c in table["fault events"].values())
    assert all(issubclass(c, FaultEffect) for c in table["fault effects"].values())
    for group in table.values():
        for name, cls in group.items():
            assert getattr(fiblock, name, cls) is cls or not cls.__module__.startswith("fiblock.")


def test_catalogue_prints_a_table_with_parameters_and_a_description_for_every_entry():
    text = str(fiblock.catalogue())
    assert text.isascii(), "the table must print on any console"
    assert "fault types (what the error looks like)" in text
    assert "MeanTimeToFailure(value, spread=None, repeat=True)" in text and "PacketLoss(value=1.0, substitute=MISSING)" in text
    for line in text.splitlines():
        if line.startswith("  "):
            assert len(line.split(")  ", 1)) == 2 and line.split(")  ", 1)[1].strip(), f"no description: {line!r}"


def test_catalogue_includes_registered_classes_of_the_user():
    @register
    class Hiccup(FaultType):
        """Repeats the previous value once."""
        def __init__(self, value=1):
            self.value = value

        def apply(self, value, ctx):
            return value

    assert fiblock.catalogue()["fault types"]["Hiccup"] is Hiccup
    assert re.search(r"Hiccup\(value=1\)\s+Repeats the previous value once\.", str(fiblock.catalogue()))


def test_running_the_package_prints_version_and_catalogue(tmp_path):
    done = subprocess.run([sys.executable, "-m", "fiblock"], cwd=str(tmp_path), capture_output=True, text=True,
                          encoding="utf-8", timeout=300)
    assert done.returncode == 0 and done.stderr == ""
    assert done.stdout.splitlines()[0] == f"fiblock {fiblock.__version__}" and "Deterministic(time=0.0)" in done.stdout


def test_log_with_lost_values_and_arrays_can_be_written_as_json():
    campaign = Campaign({"link": FaultInjector(PacketLoss(), Deterministic(0.0), InfiniteTime(), name="loss"),
                         "vector": FaultInjector(Bias(1.0), Deterministic(0.0), InfiniteTime(), name="bias")},
                        seed=1, record_data_errors=True)
    campaign.apply("link", 5.0, t=0.0)
    campaign.apply("vector", np.array([1.0, 2.0]))
    stored = json.loads(campaign.log.to_json())
    errors = [r for r in stored if r["kind"] == "data_error"]
    assert errors[0]["before"] == 5.0 and errors[0]["after"] == {"kind": "MISSING"} and errors[0]["caused_by"] == ["loss"]
    assert errors[1]["before"] == [1.0, 2.0] and errors[1]["after"] == [2.0, 3.0]
    assert campaign.log.data_errors()[0].to_dict()["after"] is MISSING, "to_dicts keeps the values as they were observed"


def test_unknown_injector_name_is_reported_with_the_known_names():
    campaign = Campaign({"x": FaultInjector(Bias(1.0), Deterministic(0.0), InfiniteTime(), name="known")}, seed=1)
    with pytest.raises(KeyError, match="no injector named 'nope'.*known"):
        campaign.activate("nope")
