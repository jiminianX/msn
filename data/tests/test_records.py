import math
import re

import pytest

import data.db_connect as dbc
import data.load as ld
import data.records as rec
from data.tests.fake_mongo import as_documents, install_store

SPECS = (rec.COUNTRY, rec.STATE, rec.CITY)
COUNTS = {rec.COUNTRY: 2, rec.STATE: 55, rec.CITY: 50}

NEW_CITY = {
    'city_id': 'BUFFALO_NY', 'name': 'Buffalo', 'state_abbrev': 'NY',
    'latitude': 42.8864, 'longitude': -78.8784, 'population': 278349,
}
NEW_STATE = {
    'abbrev': 'AB', 'name': 'Alberta', 'country_code': 'CA',
    'latitude': 55.0, 'longitude': -115.0,
}
NEW_COUNTRY = {'code': 'MX', 'name': 'Mexico'}


def payload(base, **changes):
    """A copy of `base` with fields changed, or removed when None."""
    return {k: v for k, v in dict(base, **changes).items() if v is not None}


@pytest.fixture
def store(monkeypatch):
    """Every collection, seeded from the CSV files like `make seed`."""
    return install_store(monkeypatch, {
        rec.COUNTRY.collection: as_documents(
            rec.load_from_csv(rec.COUNTRY).values()),
        rec.STATE.collection: as_documents(
            rec.load_from_csv(rec.STATE).values()),
        rec.CITY.collection: as_documents(
            rec.load_from_csv(rec.CITY).values()),
        ld.VENUES_COLLECTION: as_documents(
            ld.load_venues_from_csv().values()),
    })


@pytest.fixture
def db_down(monkeypatch):
    monkeypatch.setattr(dbc, 'is_db_up', lambda: False)


# --- the CSV files ---------------------------------------------------

@pytest.mark.parametrize('spec', SPECS, ids=lambda s: s.collection)
def test_load_from_csv_keys_every_row(spec):
    records = rec.load_from_csv(spec)
    assert len(records) == COUNTS[spec]
    for key, record in records.items():
        assert record[spec.key] == key
        assert list(record) == list(spec.field_names)


def test_load_from_csv_types_the_numbers():
    toronto = rec.load_from_csv(rec.CITY)['TORONTO_ON']
    assert isinstance(toronto['latitude'], float)
    assert isinstance(toronto['population'], int)
    assert isinstance(rec.load_from_csv(rec.STATE)['NY']['longitude'],
                      float)


@pytest.mark.parametrize('spec', SPECS, ids=lambda s: s.collection)
def test_every_csv_row_is_a_valid_record(spec):
    for record in rec.load_from_csv(spec).values():
        assert rec.validated(spec, record) == record


def test_typed_row_names_the_record_with_a_bad_value():
    row = {k: str(v) for k, v in NEW_CITY.items()}
    with pytest.raises(ValueError, match='BUFFALO_NY.*population'):
        rec.typed_row(rec.CITY, dict(row, population='lots'))


def test_every_state_is_in_a_known_country():
    countries = rec.load_from_csv(rec.COUNTRY)
    for state in rec.load_from_csv(rec.STATE).values():
        assert state['country_code'] in countries, state


def test_every_city_is_in_a_known_state():
    states = rec.load_from_csv(rec.STATE)
    for city in rec.load_from_csv(rec.CITY).values():
        assert city['state_abbrev'] in states, city


def test_every_venue_is_in_a_known_city_state_and_country():
    states = rec.load_from_csv(rec.STATE)
    cities = {(c['name'], c['state_abbrev'])
              for c in rec.load_from_csv(rec.CITY).values()}
    for venue in ld.load_venues_from_csv().values():
        state = states[venue['state_code']]
        assert state['country_code'] == venue['country_code'], venue
        assert (venue['city'], venue['state_code']) in cities, venue


def test_every_city_has_a_venue():
    venue_cities = {(v['city'], v['state_code'])
                    for v in ld.load_venues_from_csv().values()}
    for city in rec.load_from_csv(rec.CITY).values():
        assert (city['name'], city['state_abbrev']) in venue_cities, city


def test_city_ids_are_the_name_and_state():
    for city in rec.load_from_csv(rec.CITY).values():
        name = re.sub(r'[^A-Z0-9]+', '_', city['name'].upper()).strip('_')
        assert city['city_id'] == f"{name}_{city['state_abbrev']}"


# --- reading -----------------------------------------------------------

@pytest.mark.parametrize('spec', SPECS, ids=lambda s: s.collection)
def test_load_all_reads_the_collection(spec, store):
    assert rec.load_all(spec) == rec.load_from_csv(spec)


def test_load_all_is_cached(store, monkeypatch):
    rec.load_all(rec.CITY)
    monkeypatch.setattr(dbc, 'is_db_up', lambda: False)
    assert len(rec.load_all(rec.CITY)) == COUNTS[rec.CITY]


def test_load_all_raises_when_the_database_is_down(db_down):
    with pytest.raises(dbc.DatabaseDown, match='city data'):
        rec.load_all(rec.CITY)


@pytest.mark.parametrize('spec,key', [
    (rec.COUNTRY, 'ca'), (rec.STATE, ' ny '), (rec.CITY, 'toronto_on'),
], ids=['country', 'state', 'city'])
def test_get_one_ignores_case_and_spaces(spec, key, store):
    assert rec.get_one(spec, key)[spec.key] == key.strip().upper()


@pytest.mark.parametrize('key', ['NOPE', '', None, 5])
def test_get_one_returns_none_for_an_unknown_key(key, store):
    assert rec.get_one(rec.CITY, key) is None


# --- validation --------------------------------------------------------

def test_validated_tidies_the_record():
    record = rec.validated(rec.CITY, payload(
        NEW_CITY, city_id=' buffalo_ny ', name=' Buffalo ',
        state_abbrev='ny', latitude=43, longitude=-79))
    assert record == payload(NEW_CITY, latitude=43.0, longitude=-79.0)
    assert isinstance(record['latitude'], float)


def test_validated_does_not_change_the_payload():
    body = payload(NEW_CITY, name=' Buffalo ')
    rec.validated(rec.CITY, body)
    assert body['name'] == ' Buffalo '


@pytest.mark.parametrize('body', [None, [], 'city', 5])
def test_validated_needs_an_object(body):
    with pytest.raises(ValueError, match='JSON object'):
        rec.validated(rec.CITY, body)


@pytest.mark.parametrize('field', list(NEW_CITY))
def test_validated_needs_every_field(field):
    with pytest.raises(ValueError, match=f'missing.*{field}'):
        rec.validated(rec.CITY, payload(NEW_CITY, **{field: None}))


def test_validated_refuses_unknown_fields():
    with pytest.raises(ValueError, match='unknown.*mayor'):
        rec.validated(rec.CITY, payload(NEW_CITY, mayor='Someone'))


@pytest.mark.parametrize('field,bad', [
    ('city_id', ''), ('city_id', 'BAD ID'), ('city_id', 'X' * 41),
    ('city_id', 7),
    ('name', ''), ('name', '   '), ('name', 'x' * 101), ('name', 5),
    ('state_abbrev', 'NEW'), ('state_abbrev', 'N1'), ('state_abbrev', 5),
    ('latitude', 90.5), ('latitude', -91), ('latitude', '42'),
    ('latitude', True), ('latitude', math.nan), ('latitude', math.inf),
    ('longitude', 180.5), ('longitude', -181),
    ('population', -1), ('population', 1.5), ('population', True),
    ('population', '5'), ('population', [5]),
])
def test_validated_refuses_bad_values(field, bad):
    with pytest.raises(ValueError, match=field):
        rec.validated(rec.CITY, payload(NEW_CITY, **{field: bad}))


def test_validated_accepts_the_coordinate_limits():
    record = rec.validated(rec.CITY, payload(
        NEW_CITY, latitude=-90, longitude=180, population=0))
    assert (record['latitude'], record['longitude']) == (-90.0, 180.0)


# --- create ------------------------------------------------------------

@pytest.mark.parametrize('spec,body', [
    (rec.COUNTRY, NEW_COUNTRY), (rec.STATE, NEW_STATE),
    (rec.CITY, NEW_CITY),
], ids=['country', 'state', 'city'])
def test_create_stores_and_returns_the_record(spec, body, store):
    record = rec.create(spec, body)
    assert record == body
    assert dbc.MONGO_ID not in record
    assert rec.get_one(spec, body[spec.key]) == body


def test_create_shows_in_a_cached_list_at_once(store):
    rec.load_all(rec.CITY)
    rec.create(rec.CITY, NEW_CITY)
    assert 'BUFFALO_NY' in rec.load_all(rec.CITY)


@pytest.mark.parametrize('key', ['TORONTO_ON', 'toronto_on'])
def test_create_refuses_a_taken_key(key, store):
    body = payload(NEW_CITY, city_id=key, name='Toronto', state_abbrev='ON')
    with pytest.raises(rec.RecordExists, match='TORONTO_ON'):
        rec.create(rec.CITY, body)


@pytest.mark.parametrize('spec,body,message', [
    (rec.STATE, payload(NEW_STATE, country_code='MX'), "country 'MX'"),
    (rec.CITY, payload(NEW_CITY, state_abbrev='AB'), "state 'AB'"),
], ids=['state', 'city'])
def test_create_needs_the_parent_to_exist(spec, body, message, store):
    with pytest.raises(ValueError, match=message):
        rec.create(spec, body)
    assert rec.get_one(spec, body[spec.key]) is None


def test_create_checks_the_body_before_the_database(db_down):
    with pytest.raises(ValueError):
        rec.create(rec.CITY, payload(NEW_CITY, latitude=100))


def test_create_raises_when_the_database_is_down(db_down):
    with pytest.raises(dbc.DatabaseDown):
        rec.create(rec.CITY, NEW_CITY)


# --- replace -----------------------------------------------------------

def test_replace_stores_and_returns_the_record(store):
    toronto = rec.get_one(rec.CITY, 'TORONTO_ON')
    record = rec.replace(rec.CITY, 'toronto_on',
                         dict(toronto, population=3000000))
    assert record['population'] == 3000000
    assert rec.get_one(rec.CITY, 'TORONTO_ON')['population'] == 3000000


def test_replace_an_unknown_key_returns_none(store):
    assert rec.replace(rec.CITY, 'BUFFALO_NY', NEW_CITY) is None


@pytest.mark.parametrize('key', [None, '', '  '])
def test_replace_needs_a_key(key, store):
    with pytest.raises(ValueError, match='city_id is required'):
        rec.replace(rec.CITY, key, NEW_CITY)


def test_replace_cannot_change_the_key(store):
    with pytest.raises(ValueError, match='does not match'):
        rec.replace(rec.CITY, 'TORONTO_ON', NEW_CITY)


def test_replace_needs_the_parent_to_exist(store):
    toronto = rec.get_one(rec.CITY, 'TORONTO_ON')
    with pytest.raises(ValueError, match="state 'AB'"):
        rec.replace(rec.CITY, 'TORONTO_ON', dict(toronto, state_abbrev='AB'))


def test_replace_cannot_rename_a_city_venues_refer_to(store):
    toronto = rec.get_one(rec.CITY, 'TORONTO_ON')
    with pytest.raises(rec.RecordInUse, match='venues'):
        rec.replace(rec.CITY, 'TORONTO_ON', dict(toronto, name='York'))
    assert rec.get_one(rec.CITY, 'TORONTO_ON')['name'] == 'Toronto'


def test_replace_can_rename_a_city_no_venue_refers_to(store):
    rec.create(rec.CITY, NEW_CITY)
    renamed = rec.replace(rec.CITY, 'BUFFALO_NY',
                          dict(NEW_CITY, name='Buffalo City'))
    assert renamed['name'] == 'Buffalo City'


def test_replace_raises_when_the_database_is_down(db_down):
    with pytest.raises(dbc.DatabaseDown):
        rec.replace(rec.CITY, 'BUFFALO_NY', NEW_CITY)


# --- patch -------------------------------------------------------------

def test_patch_changes_only_the_fields_sent(store):
    before = rec.get_one(rec.CITY, 'TORONTO_ON')
    record = rec.patch(rec.CITY, 'toronto_on', {'population': 3000000})
    assert record == dict(before, population=3000000)
    assert rec.get_one(rec.CITY, 'TORONTO_ON') == record


def test_patch_may_restate_the_key(store):
    record = rec.patch(rec.CITY, 'TORONTO_ON',
                       {'city_id': 'toronto_on', 'population': 1})
    assert record['city_id'] == 'TORONTO_ON'


@pytest.mark.parametrize('body,message', [
    ({}, 'at least one field'), ([], 'JSON object'), (None, 'JSON object'),
    ({'mayor': 'x'}, 'unknown.*mayor'),
])
def test_patch_refuses_an_unusable_patch_before_the_database(
        body, message, db_down):
    with pytest.raises(ValueError, match=message):
        rec.patch(rec.CITY, 'TORONTO_ON', body)


def test_patch_cannot_change_the_key(store):
    with pytest.raises(ValueError, match='cannot be changed'):
        rec.patch(rec.CITY, 'TORONTO_ON', {'city_id': 'YORK_ON'})


def test_patch_checks_the_merged_record(store):
    with pytest.raises(ValueError, match='latitude'):
        rec.patch(rec.CITY, 'TORONTO_ON', {'latitude': 100})


def test_patch_an_unknown_key_returns_none(store):
    assert rec.patch(rec.CITY, 'BUFFALO_NY', {'population': 1}) is None


@pytest.mark.parametrize('key', [None, '', 5])
def test_patch_needs_a_key(key, store):
    with pytest.raises(ValueError, match='city_id is required'):
        rec.patch(rec.CITY, key, {'population': 1})


def test_patch_needs_the_parent_to_exist(store):
    with pytest.raises(ValueError, match="country 'MX'"):
        rec.patch(rec.STATE, 'ON', {'country_code': 'MX'})


def test_patch_cannot_move_a_state_venues_refer_to(store):
    rec.create(rec.COUNTRY, NEW_COUNTRY)
    with pytest.raises(rec.RecordInUse, match='venues'):
        rec.patch(rec.STATE, 'ON', {'country_code': 'MX'})


def test_patch_can_move_a_state_no_venue_refers_to(store):
    rec.create(rec.COUNTRY, NEW_COUNTRY)
    assert rec.patch(rec.STATE, 'WY', {'country_code': 'MX'})[
        'country_code'] == 'MX'


def test_patch_can_change_other_fields_of_a_city_in_use(store):
    assert rec.patch(rec.CITY, 'TORONTO_ON', {'latitude': 43.7})[
        'latitude'] == 43.7


def test_patch_raises_when_the_database_is_down(db_down):
    with pytest.raises(dbc.DatabaseDown):
        rec.patch(rec.CITY, 'TORONTO_ON', {'population': 1})


# --- remove ------------------------------------------------------------

def test_remove_deletes_a_record_nothing_refers_to(store):
    rec.create(rec.CITY, NEW_CITY)
    rec.load_all(rec.CITY)
    assert rec.remove(rec.CITY, 'buffalo_ny') is True
    assert rec.get_one(rec.CITY, 'BUFFALO_NY') is None


@pytest.mark.parametrize('key', ['BUFFALO_NY', '', None, 5])
def test_remove_an_unknown_key_returns_false(key, store):
    assert rec.remove(rec.CITY, key) is False


@pytest.mark.parametrize('spec,key,what', [
    (rec.COUNTRY, 'CA', 'states'),
    (rec.STATE, 'ON', 'cities'),
    (rec.CITY, 'TORONTO_ON', 'venues'),
], ids=['country', 'state', 'city'])
def test_remove_refuses_a_record_in_use(spec, key, what, store):
    with pytest.raises(rec.RecordInUse, match=what):
        rec.remove(spec, key)
    assert rec.get_one(spec, key) is not None


def test_remove_refuses_a_state_only_venues_refer_to(store):
    """With its one city gone, DC is still home to two venues."""
    remaining = [doc for doc in store.documents(rec.CITY.collection)
                 if doc['state_abbrev'] != 'DC']
    store.replace_documents(rec.CITY.collection, remaining)
    with pytest.raises(rec.RecordInUse, match='venues'):
        rec.remove(rec.STATE, 'DC')


def test_remove_raises_when_the_database_is_down(db_down):
    with pytest.raises(dbc.DatabaseDown):
        rec.remove(rec.CITY, 'TORONTO_ON')


# --- the helpers, each on its own ----------------------------------------

@pytest.mark.parametrize('key,expected', [
    (' toronto_on ', 'TORONTO_ON'), ('ny', 'NY'),
    ('', None), ('   ', None), (None, None), (5, None),
])
def test_normal_key(key, expected):
    assert rec.normal_key(key) == expected


@pytest.mark.parametrize('kind,value,expected', [
    ('code', ' ny ', 'NY'),
    ('id', 'new_york_ny', 'NEW_YORK_NY'),
    ('text', '  New York ', 'New York'),
    ('count', 0, 0),
    ('latitude', 45, 45.0),
    ('longitude', -180, -180.0),
])
def test_checked_value_returns_the_stored_form(kind, value, expected):
    field = rec.Field('f', kind, 'A field', None)
    result = rec.checked_value(field, value)
    assert result == expected
    assert type(result) is type(expected)


@pytest.mark.parametrize('kind,value', [
    ('code', 'NYC'), ('id', 'NEW YORK'), ('text', ''), ('count', -1),
    ('count', False), ('latitude', 91), ('longitude', '0'),
])
def test_checked_value_names_the_field_it_refuses(kind, value):
    with pytest.raises(ValueError, match='^f must'):
        rec.checked_value(rec.Field('f', kind, 'A field', None), value)


def test_checked_text_limits_free_text_but_not_codes():
    text = rec.Field('t', 'text', 'Text', None)
    assert rec.checked_text(text, 'x' * rec.MAX_TEXT) == 'x' * rec.MAX_TEXT
    with pytest.raises(ValueError, match='at most'):
        rec.checked_text(text, 'x' * (rec.MAX_TEXT + 1))
    with pytest.raises(ValueError, match='two letters'):
        rec.checked_text(rec.Field('c', 'code', 'Code', None), 'abc')


@pytest.mark.parametrize('kind,value', [
    ('latitude', 90), ('latitude', -90.0), ('longitude', 180),
])
def test_checked_coordinate_accepts_the_limits(kind, value):
    field = rec.Field(kind, kind, 'A coordinate', None)
    assert rec.checked_coordinate(field, value) == float(value)


@pytest.mark.parametrize('value', [90.0001, math.nan, True, None])
def test_checked_coordinate_refuses(value):
    field = rec.Field('latitude', 'latitude', 'Latitude', None)
    with pytest.raises(ValueError, match='-90 to 90'):
        rec.checked_coordinate(field, value)


def test_check_known_fields():
    rec.check_known_fields(rec.COUNTRY, {'code': 'MX'})
    with pytest.raises(ValueError, match='unknown field.*capital, flag'):
        rec.check_known_fields(rec.COUNTRY, {'flag': 1, 'capital': 2})


def test_required_key():
    assert rec.required_key(rec.STATE, ' on ') == 'ON'
    with pytest.raises(ValueError, match='a abbrev is required'):
        rec.required_key(rec.STATE, ' ')


def test_ensure_db_up_passes_when_the_database_is_up(store):
    rec.ensure_db_up(rec.CITY, 'created')


def test_ensure_db_up_names_what_was_not_done(db_down):
    with pytest.raises(dbc.DatabaseDown, match='city was not created'):
        rec.ensure_db_up(rec.CITY, 'created')


def test_check_parents(store):
    rec.check_parents(rec.CITY, NEW_CITY)
    rec.check_parents(rec.COUNTRY, NEW_COUNTRY)
    with pytest.raises(ValueError, match="state_abbrev: there is no state"):
        rec.check_parents(rec.CITY, payload(NEW_CITY, state_abbrev='AB'))


def test_check_dependants_on_delete(store):
    toronto = rec.load_from_csv(rec.CITY)['TORONTO_ON']
    with pytest.raises(rec.RecordInUse, match='cannot be deleted'):
        rec.check_dependants(rec.CITY, toronto)
    rec.check_dependants(rec.CITY, NEW_CITY)


def test_check_dependants_on_change_looks_only_at_changed_fields(store):
    toronto = rec.load_from_csv(rec.CITY)['TORONTO_ON']
    rec.check_dependants(rec.CITY, toronto, dict(toronto, population=1))
    with pytest.raises(rec.RecordInUse, match='new name or state_abbrev'):
        rec.check_dependants(rec.CITY, toronto, dict(toronto, name='York'))


def test_store_change_builds_from_the_stored_record(store):
    seen = []

    def build(existing):
        seen.append(existing)
        return dict(existing, population=7)

    record = rec.store_change(rec.CITY, 'TORONTO_ON', build)
    assert record['population'] == 7
    assert dbc.MONGO_ID not in seen[0]
    assert rec.get_one(rec.CITY, 'TORONTO_ON')['population'] == 7


def test_store_change_returns_none_for_an_unknown_key(store):
    assert rec.store_change(rec.CITY, 'BUFFALO_NY', lambda e: e) is None
