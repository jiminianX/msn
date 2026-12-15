"""
Keep the HTTP tests independent of a running database.

`is_db_up()` performs a real ping now, so on a machine with no mongod
every `/states` request answers 503 -- and once the venue loader reads
from the collection, so does every venue request. These tests are about
HTTP behaviour (status codes, response shape, query-parameter handling)
rather than about storage, so they are handed deterministic data.

Patching here rather than skipping keeps the suite meaningful on a
laptop with no database and on the CI runner alike, and keeps the
reason in one place instead of repeated across forty tests.

Storage has its own coverage, so nothing is lost:
  * `data/tests/test_db_connect.py` -- the probe and the CRUD helpers
  * `data/tests/test_load.py` -- the Mongo-backed loader
  * `data/tests/test_seed.py` -- the seeder
  * `data/tests/test_records.py` -- countries, states and cities
  * `data/tests/test_integration.py` -- a real round trip, with
    RUN_DB_INTEGRATION=1

The unavailable paths are still tested in this package. The 503 tests
patch these same two seams in the opposite direction, which is exactly
why the seams are patched rather than the database faked wholesale.

Setting RUN_DB_INTEGRATION=1 makes the fixture step aside, so the same
suite runs end to end against a real seeded database. That flag is the
one `data/tests/test_integration.py` uses.
"""
import os

import pytest

import data.cache as cache
import data.load as data_load
import data.records as rec
import security.api_keys as ak
from data.tests.fake_mongo import as_documents, install_store

INTEGRATION_ENV = 'RUN_DB_INTEGRATION'
TEST_API_KEY = 'test-only-key'


@pytest.fixture(autouse=True)
def empty_cache():
    """
    Start every test with an empty RAM cache, so with
    RUN_DB_INTEGRATION=1 one test's reads cannot answer the next.
    """
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def api_key_configured(monkeypatch):
    """Accept TEST_API_KEY, whatever the developer's shell has set."""
    monkeypatch.setenv(ak.API_KEYS_VAR, f'tests:{TEST_API_KEY}')


@pytest.fixture(autouse=True)
def database_available(monkeypatch):
    """
    Serve every collection from an in-memory database seeded from the
    CSV files, and serve venues, teams and leagues straight from the
    CSV.

    The countries, states and cities endpoints run their real read and
    write code against the in-memory database (data/tests/fake_mongo.py),
    so their tests cover data/records.py end to end. A write in one test
    is gone in the next, since each test gets a fresh database.

    `get_venue()` and `get_team()` resolve `load_venues` and
    `load_teams` through the module namespace at call time, so
    replacing those two attributes covers the single and the plural
    lookup for each.
    """
    if os.getenv(INTEGRATION_ENV) == '1':
        return
    install_store(monkeypatch, {
        spec.collection: as_documents(rec.load_from_csv(spec).values())
        for spec in (rec.COUNTRY, rec.STATE, rec.CITY)
    } | {
        data_load.VENUES_COLLECTION: as_documents(
            data_load.load_venues_from_csv().values()),
    })
    monkeypatch.setattr(data_load, 'load_venues',
                        data_load.load_venues_from_csv)
    monkeypatch.setattr(data_load, 'load_teams',
                        data_load.load_teams_from_csv)
    monkeypatch.setattr(data_load, 'load_leagues',
                        data_load.load_leagues_from_csv)
