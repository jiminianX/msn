"""
The countries, states and cities endpoints, end to end. The conftest
serves them from an in-memory database seeded from the CSV files, so
these run the real code in data/records.py.
"""
from http import HTTPStatus

import pytest

import data.db_connect as dbc
import server.common as common
import server.endpoints as ep
import server.places as places
from server.tests.conftest import TEST_API_KEY

CLIENT = ep.app.test_client()
KEYED = {ep.API_KEY_HEADER: TEST_API_KEY}

COUNTRY, STATE, CITY = places.PLACES
NEW = {
    COUNTRY: {'code': 'MX', 'name': 'Mexico'},
    STATE: {'abbrev': 'AB', 'name': 'Alberta', 'country_code': 'CA',
            'latitude': 55.0, 'longitude': -115.0},
    CITY: {'city_id': 'BUFFALO_NY', 'name': 'Buffalo', 'state_abbrev': 'NY',
           'latitude': 42.8864, 'longitude': -78.8784, 'population': 278349},
}
COUNTS = {COUNTRY: 2, STATE: 55, CITY: 50}
# A record each place has that other records refer to.
IN_USE = {COUNTRY: 'CA', STATE: 'ON', CITY: 'TORONTO_ON'}
IDS = ['countries', 'states', 'cities']


def url(place, key=None):
    return place.path if key is None else f'{place.path}/{key}'


def create(place, body=None):
    return CLIENT.post(url(place), json=body or NEW[place], headers=KEYED)


@pytest.fixture
def db_down(monkeypatch):
    monkeypatch.setattr(dbc, 'is_db_up', lambda: False)


# --- reading -----------------------------------------------------------

@pytest.mark.parametrize('place', places.PLACES, ids=IDS)
def test_list_returns_every_record(place):
    resp = CLIENT.get(url(place))
    assert resp.status_code == HTTPStatus.OK
    assert len(resp.get_json()[place.plural]) == COUNTS[place]


@pytest.mark.parametrize('query,expected', [
    ('country=ca', {'BC', 'ON', 'QC'}),
    ('country=MX', set()),
])
def test_states_filter_by_country(query, expected):
    resp = CLIENT.get(f'{places.STATES_EP}?{query}')
    assert set(resp.get_json()[places.STATES_RESP]) == expected


@pytest.mark.parametrize('query,expected', [
    ('state=tx', {'AUSTIN_TX', 'DALLAS_TX', 'FRISCO_TX', 'HOUSTON_TX',
                  'SAN_ANTONIO_TX'}),
    ('name=SAN', {'SAN_ANTONIO_TX', 'SAN_DIEGO_CA', 'SAN_FRANCISCO_CA',
                  'SAN_JOSE_CA', 'SANDY_UT'}),
    ('state=CA&name=san', {'SAN_DIEGO_CA', 'SAN_FRANCISCO_CA',
                           'SAN_JOSE_CA'}),
    ('state=ZZ', set()),
])
def test_cities_filter_by_state_and_name(query, expected):
    resp = CLIENT.get(f'{places.CITIES_EP}?{query}')
    assert set(resp.get_json()[places.CITIES_RESP]) == expected


@pytest.mark.parametrize('place,key', [
    (COUNTRY, 'ca'), (STATE, 'qc'), (CITY, 'toronto_on'),
], ids=IDS)
def test_get_one_ignores_case(place, key):
    resp = CLIENT.get(url(place, key))
    assert resp.status_code == HTTPStatus.OK
    assert resp.get_json()[place.one][place.spec.key] == key.upper()


@pytest.mark.parametrize('place', places.PLACES, ids=IDS)
def test_get_one_unknown_is_404(place):
    resp = CLIENT.get(url(place, 'ZZ'))
    assert resp.status_code == HTTPStatus.NOT_FOUND
    assert resp.get_json() == {
        'message': f"No {place.spec.what} found with {place.spec.key} 'ZZ'."}


def test_both_leagues_is_not_taken_for_a_city_id():
    resp = CLIENT.get(ep.BOTH_LEAGUES_EP)
    assert resp.status_code == HTTPStatus.OK
    assert ep.BOTH_LEAGUES_RESP in resp.get_json()


@pytest.mark.parametrize('path', [places.CITIES_EP,
                                  f'{places.CITIES_EP}/TORONTO_ON'])
def test_reads_answer_503_when_the_database_is_down(path, db_down):
    assert CLIENT.get(path).status_code == HTTPStatus.SERVICE_UNAVAILABLE


# --- create ------------------------------------------------------------

@pytest.mark.parametrize('place', places.PLACES, ids=IDS)
def test_create_stores_the_record(place):
    resp = create(place)
    assert resp.status_code == HTTPStatus.CREATED
    key = NEW[place][place.spec.key]
    assert resp.get_json()[place.one] == NEW[place]
    assert resp.headers['Location'].endswith(url(place, key))
    assert CLIENT.get(url(place, key)).get_json()[place.one] == NEW[place]
    assert len(CLIENT.get(url(place)).get_json()[place.plural]) == \
        COUNTS[place] + 1


@pytest.mark.parametrize('place', places.PLACES, ids=IDS)
def test_create_a_taken_key_is_409(place):
    create(place)
    assert create(place).status_code == HTTPStatus.CONFLICT


@pytest.mark.parametrize('body', [
    dict(NEW[CITY], population=-5),
    dict(NEW[CITY], state_abbrev='AB'),
    {'city_id': 'X'},
    'not an object',
])
def test_create_an_invalid_city_is_400(body):
    resp = create(CITY, body)
    assert resp.status_code == HTTPStatus.BAD_REQUEST
    assert resp.get_json()['message'].startswith('Invalid city')


def test_create_answers_503_when_the_database_is_down(db_down):
    assert create(CITY).status_code == HTTPStatus.SERVICE_UNAVAILABLE


# --- replace and patch ---------------------------------------------------

def test_put_replaces_the_record():
    body = dict(CLIENT.get(url(CITY, 'TORONTO_ON')).get_json()[CITY.one],
                population=3000000)
    resp = CLIENT.put(url(CITY, 'toronto_on'), json=body, headers=KEYED)
    assert resp.status_code == HTTPStatus.OK
    assert resp.get_json()[CITY.one]['population'] == 3000000
    assert CLIENT.get(url(CITY, 'TORONTO_ON')).get_json()[CITY.one][
        'population'] == 3000000


@pytest.mark.parametrize('key,body,status', [
    ('BUFFALO_NY', NEW[CITY], HTTPStatus.NOT_FOUND),
    ('TORONTO_ON', NEW[CITY], HTTPStatus.BAD_REQUEST),
    ('TORONTO_ON', dict(NEW[CITY], city_id='TORONTO_ON', name='Toronto',
                        state_abbrev='ON', population=-1),
     HTTPStatus.BAD_REQUEST),
])
def test_put_refusals(key, body, status):
    resp = CLIENT.put(url(CITY, key), json=body, headers=KEYED)
    assert resp.status_code == status


def test_put_cannot_rename_a_city_venues_are_in():
    body = dict(CLIENT.get(url(CITY, 'TORONTO_ON')).get_json()[CITY.one],
                name='York')
    resp = CLIENT.put(url(CITY, 'TORONTO_ON'), json=body, headers=KEYED)
    assert resp.status_code == HTTPStatus.CONFLICT
    assert 'venues' in resp.get_json()['message']


def test_patch_changes_one_field():
    resp = CLIENT.patch(url(STATE, 'on'), json={'name': 'Ontario!'},
                        headers=KEYED)
    assert resp.status_code == HTTPStatus.OK
    assert resp.get_json()[STATE.one] == dict(
        CLIENT.get(url(STATE, 'ON')).get_json()[STATE.one], name='Ontario!')


@pytest.mark.parametrize('key,body,status', [
    ('ON', {}, HTTPStatus.BAD_REQUEST),
    ('ON', {'abbrev': 'OT'}, HTTPStatus.BAD_REQUEST),
    ('ON', {'latitude': 95}, HTTPStatus.BAD_REQUEST),
    ('ZZ', {'name': 'Nowhere'}, HTTPStatus.NOT_FOUND),
])
def test_patch_refusals(key, body, status):
    resp = CLIENT.patch(url(STATE, key), json=body, headers=KEYED)
    assert resp.status_code == status


def test_patch_cannot_move_a_state_venues_are_in():
    create(COUNTRY)
    resp = CLIENT.patch(url(STATE, 'ON'), json={'country_code': 'MX'},
                        headers=KEYED)
    assert resp.status_code == HTTPStatus.CONFLICT


# --- delete --------------------------------------------------------------

@pytest.mark.parametrize('place', places.PLACES, ids=IDS)
def test_delete_removes_a_record_nothing_refers_to(place):
    create(place)
    key = NEW[place][place.spec.key]
    resp = CLIENT.delete(url(place, key.lower()), headers=KEYED)
    assert resp.status_code == HTTPStatus.OK
    assert resp.get_json() == {place.deleted: key}
    assert CLIENT.get(url(place, key)).status_code == HTTPStatus.NOT_FOUND


@pytest.mark.parametrize('place', places.PLACES, ids=IDS)
def test_delete_unknown_is_404(place):
    resp = CLIENT.delete(url(place, 'ZZ'), headers=KEYED)
    assert resp.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.parametrize('place', places.PLACES, ids=IDS)
def test_delete_a_record_in_use_is_409(place):
    resp = CLIENT.delete(url(place, IN_USE[place]), headers=KEYED)
    assert resp.status_code == HTTPStatus.CONFLICT
    assert CLIENT.get(url(place, IN_USE[place])).status_code == \
        HTTPStatus.OK


# --- the API key ---------------------------------------------------------

@pytest.mark.parametrize('place', places.PLACES, ids=IDS)
@pytest.mark.parametrize('method', ['post', 'put', 'patch', 'delete'])
def test_every_write_needs_a_key(place, method):
    path = url(place) if method == 'post' else url(place, IN_USE[place])
    resp = CLIENT.open(path, method=method.upper(), json=NEW[place])
    assert resp.status_code == HTTPStatus.UNAUTHORIZED
    assert CLIENT.get(url(place, IN_USE[place])).status_code == \
        HTTPStatus.OK


# --- helpers -------------------------------------------------------------

@pytest.mark.parametrize('record,wanted,partial,keeps', [
    ({'name': 'San Jose'}, 'jose', True, True),
    ({'name': 'San Jose'}, 'jose', False, False),
    ({'name': 'San Jose'}, ' san jose ', False, True),
    ({}, 'x', False, False),
])
def test_filter_keeps(record, wanted, partial, keeps):
    filt = places.Filter('name', 'name', 'Name', partial=partial)
    assert filt.keeps(record, wanted) is keeps


def test_in_use_text_names_who_refers_to_it():
    assert places.in_use_text(COUNTRY) == 'states or venues'
    assert places.in_use_text(CITY) == 'venues'


# --- the version header --------------------------------------------------

def test_every_answer_names_the_running_version():
    resp = CLIENT.get(ep.HELLO_EP)
    assert resp.headers[common.VERSION_HEADER] == common.APP_VERSION


def test_read_version_reads_the_file(tmp_path):
    version = tmp_path / 'VERSION'
    version.write_text('abc123\n')
    assert common.read_version(str(version)) == 'abc123'


@pytest.mark.parametrize('content', [None, '', '  \n'])
def test_read_version_without_a_version_is_unknown(tmp_path, content):
    version = tmp_path / 'VERSION'
    if content is not None:
        version.write_text(content)
    assert common.read_version(str(version)) == common.UNKNOWN_VERSION
