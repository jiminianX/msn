"""
Start every test with an empty cache.

The loaders keep what they read in RAM, so without this a collection
read in one test would answer in the next, whatever that test's fake
database holds.
"""
import pytest

import data.cache as cache


@pytest.fixture(autouse=True)
def empty_cache():
    cache.clear()
    yield
    cache.clear()
