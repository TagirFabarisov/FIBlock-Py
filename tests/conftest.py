"""Shared helpers: build a campaign with one injector at point "x" and drive it.

The tests use the library as Python finds it: the installed package. Nothing
here adds the source tree to the import path, so a test run says something
about the installation. The first lines of the test report name the version
and the place of the library that was tested.
"""
from pathlib import Path

import numpy
import pytest

import fiblock
from fiblock import Campaign, FaultInjector


def pytest_report_header(config):
    return [f"fiblock {fiblock.__version__} from {Path(fiblock.__file__).parent}", f"numpy {numpy.__version__}"]


def single(fault, event, effect, point="x", seed=1, name=None, **kw):
    """A campaign with one injector at ``point``."""
    return Campaign({point: FaultInjector(fault, event, effect, name=name, **kw)}, seed=seed)


def drive(campaign, point, values, times=None, host=None):
    times = list(times) if times is not None else list(range(len(values)))
    return [campaign.inject(point, v, t=float(t), host=host) for t, v in zip(times, values)]


def values(campaign, point, n, value=0.0):
    return [campaign.apply(point, value, t=float(t)) for t in range(n)]


@pytest.fixture
def make_single():
    return single
