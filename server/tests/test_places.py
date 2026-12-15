"""
The countries, states and cities endpoints, end to end. The conftest
serves them from an in-memory database seeded from the CSV files, so
these run the real code in data/records.py.
"""
from http import HTTPStatus

import pytest
import werkzeug.exceptions as wz
from flask import Flask
from flask_restx import Api, Resource

import data.db_connect as dbc
import data.records as rec
import server.common as common
import server.endpoints as ep
import server.models as models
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


# --- the route builders, each on its own -----------------------------------

def test_key_example():
    assert COUNTRY.key_example == 'US'
    assert CITY.key_example == 'NEW_YORK_NY'


def test_call_store_passes_the_spec_and_returns_the_result():
    result = places.call_store(CITY, lambda spec, value: (spec, value), 1)
    assert result == (rec.CITY, 1)


@pytest.mark.parametrize('error,answer', [
    (rec.RecordExists('taken'), wz.Conflict),
    (rec.RecordInUse('in use'), wz.Conflict),
    (ValueError('bad'), wz.BadRequest),
])
def test_call_store_turns_refusals_into_answers(error, answer):
    def refuse(spec):
        raise error

    with pytest.raises(answer) as err:
        places.call_store(CITY, refuse)
    assert str(error) in err.value.description


def test_call_store_lets_a_database_outage_through():
    def down(spec):
        raise dbc.DatabaseDown('down')

    with pytest.raises(dbc.DatabaseDown):
        places.call_store(CITY, down)


def test_not_found():
    err = places.not_found(STATE, 'zz')
    assert isinstance(err, wz.NotFound)
    assert err.description == "No state found with abbrev 'zz'."


def test_rules_text_lists_the_fields_and_the_parent():
    text = places.rules_text(CITY)
    assert all(f'`{name}`' in text for name in rec.CITY.field_names)
    assert '`state_abbrev` must name an existing state.' in text
    assert 'must name' not in places.rules_text(COUNTRY)


def test_write_docs_needs_a_key_and_documents_every_answer():
    def handler(self):
        return 'done'

    wrapped = places.write_docs(handler, HTTPStatus.CREATED, 'Made', None,
                                (HTTPStatus.CONFLICT, 'Taken'))
    assert set(wrapped.__apidoc__['responses']) == {
        '201', '401', '409', '503'}
    with ep.app.test_request_context(headers=KEYED):
        assert wrapped(None) == 'done'
    with ep.app.test_request_context():
        with pytest.raises(wz.Unauthorized):
            wrapped(None)


def test_list_resource_builds_get_and_post():
    resource = places.list_resource(CITY, models.CITY, None, None)
    assert issubclass(resource, Resource)
    assert resource.__name__ == 'CityCollection'
    assert resource.get.__doc__.startswith(
        'Return every city, keyed on city_id')
    assert set(resource.get.__apidoc__['params']) == {'state', 'name'}
    assert 'security' in resource.post.__apidoc__


def test_item_resource_builds_the_four_item_methods():
    resource = places.item_resource(STATE, models.STATE, models.STATE_PATCH,
                                    None, None)
    assert resource.__name__ == 'StateItem'
    assert {'get', 'put', 'patch', 'delete'} <= set(vars(resource))
    assert 'security' not in resource.get.__apidoc__
    for method in ('put', 'patch', 'delete'):
        assert 'security' in getattr(resource, method).__apidoc__


def test_add_routes_registers_both_routes_and_their_models(monkeypatch):
    app = Flask('add-routes-test')
    fresh = Api(app)
    monkeypatch.setattr(places, 'api', fresh)
    monkeypatch.setattr(common, 'api', fresh)
    places.add_routes(CITY)
    rules = {rule.rule for rule in app.url_map.iter_rules()}
    assert {'/cities', '/cities/<city_id>'} <= rules
    assert {'CityList', 'CityAnswer', 'CityDeleted'} <= set(fresh.models)
