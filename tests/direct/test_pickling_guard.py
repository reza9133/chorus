"""The pickling guard must be armed, or a non-picklable closure would only fail live."""

import threading
import warnings

import pytest

from gltest.direct.loader import _validate_pickling


def test_the_guard_flags_a_closure_that_captured_something_unpicklable():
    lock = threading.Lock()   # what a captured storage proxy or file handle would look like

    def bad():
        return lock

    with pytest.raises(RuntimeWarning, match="not picklable"):
        _validate_pickling(bad, "leader_fn")


def test_the_guard_passes_a_plain_data_closure():
    snapshot = {"question": "q", "answers": ["a", "b"]}

    def good():
        return snapshot

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        _validate_pickling(good, "leader_fn")
