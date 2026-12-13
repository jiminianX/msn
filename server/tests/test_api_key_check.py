"""
Which requests need an API key, and what happens without one.

The data layer is replaced by a stub that fails the test when touched,
so a refused write is shown to never reach the database.
"""
from http import HTTPStatus

import pytest

import data.load as data_load
import security.api_keys as ak
import server.endpoints as ep
from server.tests.conftest import TEST_API_KEY

VENUE = f'{ep.VENUES_EP}/MSG'
WRITES = [
    ('POST', ep.VENUES_EP),
    ('PUT', VENUE),
    ('PATCH', VENUE),
    ('DELETE', VENUE),
]
WRITERS = ('create_venue', 'update_venue', 'patch_venue', 'delete_venue')


@pytest.fixture
def client():
    """A client that, unlike TEST_CLIENT, sends no key by default."""
    return ep.app.test_client()


@pytest.fixture
def no_writes(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail('A refused request reached the data layer.')
    for name in WRITERS:
        monkeypatch.setattr(data_load, name, fail)


@pytest.mark.parametrize('method,path', WRITES)
def test_write_without_a_key_is_refused(client, no_writes, method, path):
    resp = client.open(path, method=method, json={'capacity': 1})
    assert resp.status_code == HTTPStatus.UNAUTHORIZED
    assert ep.API_KEY_HEADER in resp.get_json()['message']


@pytest.mark.parametrize('method,path', WRITES)
def test_write_with_a_wrong_key_is_refused(client, no_writes, method, path):
    resp = client.open(path, method=method, json={'capacity': 1},
                       headers={ep.API_KEY_HEADER: 'wrong'})
    assert resp.status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.parametrize('method,path', WRITES)
def test_write_is_refused_when_no_keys_are_set(
        client, no_writes, monkeypatch, method, path):
    monkeypatch.delenv(ak.API_KEYS_VAR)
    resp = client.open(path, method=method, json={'capacity': 1},
                       headers={ep.API_KEY_HEADER: TEST_API_KEY})
    assert resp.status_code == HTTPStatus.SERVICE_UNAVAILABLE


def test_write_with_a_valid_key_goes_through(client, monkeypatch):
    monkeypatch.setattr(data_load, 'delete_venue', lambda venue_id: True)
    resp = client.delete(VENUE, headers={ep.API_KEY_HEADER: TEST_API_KEY})
    assert resp.status_code == HTTPStatus.OK


@pytest.mark.parametrize('path', [
    ep.HELLO_EP, ep.VENUES_EP, VENUE, ep.TEAMS_EP, ep.LEAGUES_EP,
])
def test_reads_need_no_key(client, monkeypatch, path):
    monkeypatch.delenv(ak.API_KEYS_VAR)
    assert client.get(path).status_code == HTTPStatus.OK


def test_road_trip_needs_no_key(client):
    """It is a POST, but it only computes and stores nothing."""
    resp = client.post(ep.ROAD_TRIP_EP, json={ep.ROAD_TRIP_VENUES: []})
    assert resp.status_code == HTTPStatus.OK


def test_every_stored_write_is_marked_secure_in_swagger(client):
    """Catches a write endpoint added later without the key check."""
    paths = client.get('/swagger.json').get_json()['paths']
    unprotected = [
        (method, path)
        for path, operations in paths.items()
        for method in ('post', 'put', 'patch', 'delete')
        if method in operations and 'security' not in operations[method]
    ]
    assert unprotected == [('post', ep.ROAD_TRIP_EP)]


def test_browser_may_send_the_key_header(client):
    resp = client.options(VENUE, headers={
        'Origin': 'https://example.com',
        'Access-Control-Request-Method': 'DELETE',
        'Access-Control-Request-Headers': ep.API_KEY_HEADER,
    })
    allowed = resp.headers['Access-Control-Allow-Headers'].lower()
    assert ep.API_KEY_HEADER.lower() in allowed
