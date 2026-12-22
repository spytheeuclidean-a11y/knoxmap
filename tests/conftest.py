"""pytest only: marks the slowest tests so `-m "not slow"` skips them.

The list lives in ``tests/slow.py`` so ``tools/run_tests.py --fast`` and
``KNOXMAP_FAST=1`` skip the same tests. Done here, not with @pytest.mark in the
tests, because CI runs them under unittest with no pytest installed.
"""
from __future__ import annotations

try:
    from tests.slow import SLOW
except ImportError:  # pytest may import this file by path, with tests/ on sys.path
    from slow import SLOW


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: see tests/slow.py")


def pytest_collection_modifyitems(items):
    import pytest

    for item in items:
        if item.nodeid.split("tests/", 1)[-1] in SLOW:
            item.add_marker(pytest.mark.slow)
