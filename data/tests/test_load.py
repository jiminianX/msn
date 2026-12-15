import pytest

import data.cache as cache
import data.db_connect as dbc
import data.load as ld

VENUE_COUNT = 60
TEAM_COUNT = 60


def test_load_countries_from_csv():
    countries = ld.load_countries_from_csv()
    assert 'US' in countries
    assert 'CA' in countries
    assert countries['CA']['name'] == 'Canada'


def test_load_leagues_from_csv():
    leagues = ld.load_leagues_from_csv()
    assert 'NBA' in leagues
    assert 'MLS' in leagues
    assert leagues['MLS']['sport'] == 'Soccer'


def test_load_leagues_from_csv_types_the_founded_year():
    """
    Until this conversion existed, the seeder wrote founded_year as
    '1946' and /leagues served it as text, so comparing leagues by
    year compared strings.
    """
    for code, league in ld.load_leagues_from_csv().items():
        assert isinstance(league[ld.FOUNDED_YEAR], int), code
    assert ld.load_leagues_from_csv()['NBA'][ld.FOUNDED_YEAR] == 1946


def test_typed_league_rejects_a_bad_year():
    with pytest.raises(ValueError) as err:
        ld.typed_league({'code': 'BAD', 'founded_year': 'soon'})
    assert 'BAD' in str(err.value)


def test_load_csv_missing_file():
    with pytest.raises(FileNotFoundError):
        ld.load_csv('no/such/file.csv')


def test_get_country(mongo_countries):
    country = ld.get_country('us')
    assert country['name'] == 'United States'
    assert ld.get_country('US') == country


def test_get_country_not_found(mongo_countries):
    assert ld.get_country('ZZ') is None
    assert ld.get_country(None) is None


def test_get_league(mongo_leagues):
    league = ld.get_league('nba')
    assert league['sport'] == 'Basketball'
    assert ld.get_league('NBA') == league


def test_get_league_not_found(mongo_leagues):
    assert ld.get_league('XFL') is None
    assert ld.get_league(None) is None


VENUE_FIELDS = (
    'venue_id', 'name', 'city', 'state_code', 'country_code',
    'capacity', 'opened_year', 'latitude', 'longitude', 'indoor',
)


def test_load_venues():
    venues = ld.load_venues_from_csv()
    assert isinstance(venues, dict)
    assert len(venues) > 10
    assert 'MSG' in venues
    assert venues['MSG']['name'] == 'Madison Square Garden'


def test_load_venues_has_every_documented_field():
    for venue_id, venue in ld.load_venues_from_csv().items():
        for field in VENUE_FIELDS:
            assert field in venue, f'{venue_id} is missing {field}'
            assert venue[field] != '', f'{venue_id} has an empty {field}'


def test_load_venues_coordinates_are_usable():
    # The geo utilities float() these, so a bad row would only
    # surface as a ValueError deep inside a distance calculation.
    for venue_id, venue in ld.load_venues_from_csv().items():
        latitude = float(venue['latitude'])
        longitude = float(venue['longitude'])
        assert -90 <= latitude <= 90, venue_id
        assert -180 <= longitude <= 180, venue_id


def test_load_venues_covers_both_countries():
    countries = {v['country_code'] for v in ld.load_venues_from_csv().values()}
    assert countries == {'US', 'CA'}


def test_get_venue(mongo_venues):
    venue = ld.get_venue('msg')
    assert venue['city'] == 'New York'
    assert venue['state_code'] == 'NY'
    assert ld.get_venue('MSG') == venue


def test_get_venue_not_found(mongo_venues):
    assert ld.get_venue('NOPE') is None
    assert ld.get_venue(None) is None


VENUE_FIELD_TYPES = {
    'venue_id': str,
    'name': str,
    'city': str,
    'state_code': str,
    'country_code': str,
    'capacity': int,
    'opened_year': int,
    'latitude': float,
    'longitude': float,
    'indoor': bool,
}


def test_load_venues_field_types():
    for venue_id, venue in ld.load_venues_from_csv().items():
        for field, expected in VENUE_FIELD_TYPES.items():
            assert isinstance(venue[field], expected), (
                f'{venue_id}.{field} is {type(venue[field]).__name__}, '
                f'expected {expected.__name__}')


def test_load_venues_indoor_distinguishes_outdoor_venues():
    """
    The reason the conversion exists: a non-empty string is truthy, so
    an unconverted 'false' makes every venue read as indoor.
    """
    venues = ld.load_venues_from_csv()
    assert venues['MSG']['indoor'] is True
    assert venues['BMOFIELD']['indoor'] is False
    indoor = [v for v in venues.values() if v['indoor']]
    assert 0 < len(indoor) < len(venues)


def test_load_venues_capacity_compares_numerically():
    # '9000' > '19812' is True as text, which silently mis-sorts any
    # ranking built on the raw CSV values.
    venues = ld.load_venues_from_csv()
    assert venues['MSG']['capacity'] == 19812
    assert venues['BARCLAYS']['capacity'] < venues['MSG']['capacity']


def test_load_venues_does_not_mutate_the_source_row():
    row = {
        'venue_id': 'X', 'name': 'X', 'city': 'X', 'state_code': 'XX',
        'country_code': 'US', 'capacity': '100', 'opened_year': '2000',
        'latitude': '1.5', 'longitude': '2.5', 'indoor': 'true',
    }
    typed = ld.typed_venue(row)
    assert typed['capacity'] == 100
    assert row['capacity'] == '100'


@pytest.mark.parametrize('field,bad_value', [
    ('capacity', ''),
    ('capacity', 'many'),
    ('opened_year', '19x8'),
    ('latitude', 'north'),
    ('longitude', ''),
    ('indoor', 'maybe'),
    ('indoor', ''),
])
def test_typed_venue_rejects_bad_values(field, bad_value):
    row = {
        'venue_id': 'BAD', 'name': 'X', 'city': 'X', 'state_code': 'XX',
        'country_code': 'US', 'capacity': '100', 'opened_year': '2000',
        'latitude': '1.5', 'longitude': '2.5', 'indoor': 'true',
    }
    row[field] = bad_value
    with pytest.raises(ValueError) as err:
        ld.typed_venue(row)
    # The message has to name the venue and the field, or a typo in a
    # 60-row CSV means hunting for which row broke.
    assert 'BAD' in str(err.value)
    assert field in str(err.value)


@pytest.mark.parametrize('raw,expected', [
    ('true', True), ('TRUE', True), ('Yes', True), ('1', True),
    ('false', False), ('FALSE', False), ('no', False), ('0', False),
    (' true ', True),
])
def test_typed_venue_boolean_spellings(raw, expected):
    row = {
        'venue_id': 'X', 'name': 'X', 'city': 'X', 'state_code': 'XX',
        'country_code': 'US', 'capacity': '100', 'opened_year': '2000',
        'latitude': '1.5', 'longitude': '2.5', 'indoor': raw,
    }
    assert ld.typed_venue(row)['indoor'] is expected


# --- the Mongo-backed read path -------------------------------------
#
# load_venues() reads the venues collection, so these exercise that
# path against an in-memory store. No mongod is needed, and the live
# round trip stays covered by the RUN_DB_INTEGRATION test in
# states/tests/test_fancier.py.


class PingableAdmin:
    def command(self, name, **kwargs):
        return {'ok': 1}


class StoredCollection:
    def __init__(self, docs):
        self._docs = docs

    def find(self, filt=None):
        # Fresh copies on purpose. db_connect.read() deletes _id from
        # each document it is handed, so returning the stored dicts
        # would make a second read raise KeyError. Real pymongo decodes
        # new dicts per call, so copying is the faithful behaviour.
        docs = [dict(doc) for doc in self._docs]
        if filt:
            docs = [doc for doc in docs
                    if all(doc.get(k) == v for k, v in filt.items())]
        return docs

    def insert_one(self, doc):
        stored = dict(doc)
        stored[dbc.MONGO_ID] = len(self._docs) + 1
        self._docs.append(stored)
        # Real pymongo mutates the dict it is given by setting _id on
        # it. Mimicking that is what makes the "no _id in the returned
        # record" test meaningful rather than vacuous.
        doc[dbc.MONGO_ID] = stored[dbc.MONGO_ID]
        return stored

    def update_one(self, filt, update, upsert=False):
        for doc in self._docs:
            if all(doc.get(k) == v for k, v in filt.items()):
                doc.update(update['$set'])
                return StoredUpdateResult(1)
        return StoredUpdateResult(0)

    def delete_one(self, filt):
        for index, doc in enumerate(self._docs):
            if all(doc.get(k) == v for k, v in filt.items()):
                del self._docs[index]
                return StoredDeleteResult(1)
        return StoredDeleteResult(0)


class StoredDeleteResult:
    def __init__(self, deleted_count):
        self.deleted_count = deleted_count


class StoredUpdateResult:
    def __init__(self, modified_count):
        self.modified_count = modified_count
        self.matched_count = modified_count


class StoredDB:
    def __init__(self, by_collection):
        self._by_collection = by_collection

    def __getitem__(self, collection):
        # setdefault, not a bare get: an insert into a collection the
        # store was not seeded with has to persist, the way it would
        # in a real database.
        return StoredCollection(
            self._by_collection.setdefault(collection, []))


class StoredClient:
    def __init__(self, by_collection):
        self._by_collection = by_collection
        self.admin = PingableAdmin()

    def __getitem__(self, db):
        return StoredDB(self._by_collection)


def as_documents(records):
    """
    Give each record an _id, the way a seeded collection would have.
    """
    return [dict(record, **{dbc.MONGO_ID: number})
            for number, record in enumerate(records, start=1)]


def install_store(monkeypatch, by_collection):
    client = StoredClient(by_collection)
    monkeypatch.delenv('CLOUD_MONGO', raising=False)
    monkeypatch.setattr(dbc, 'client', None)
    monkeypatch.setattr(dbc.pm, 'MongoClient', lambda *a, **kw: client)
    return client


@pytest.fixture
def mongo_venues(monkeypatch):
    """
    Serve the venues collection from an in-memory store seeded with the
    CSV, which is what `make seed` does against a real database.
    """
    return install_store(monkeypatch, {
        ld.VENUES_COLLECTION: as_documents(
            ld.load_venues_from_csv().values()),
    })


@pytest.fixture
def mongo_teams(monkeypatch):
    """
    Same, for the teams collection.
    """
    return install_store(monkeypatch, {
        ld.TEAMS_COLLECTION: as_documents(
            ld.load_teams_from_csv().values()),
    })


@pytest.fixture
def mongo_countries(monkeypatch):
    """
    Same, for the countries collection.
    """
    return install_store(monkeypatch, {
        ld.COUNTRIES_COLLECTION: as_documents(
            ld.load_countries_from_csv().values()),
    })


@pytest.fixture
def mongo_leagues(monkeypatch):
    """
    Same, for the leagues collection.
    """
    return install_store(monkeypatch, {
        ld.LEAGUES_COLLECTION: as_documents(
            ld.load_leagues_from_csv().values()),
    })


@pytest.fixture
def mongo_down(monkeypatch):
    monkeypatch.setattr(dbc, 'is_db_up', lambda: False)


def test_load_venues_reads_the_collection(mongo_venues):
    venues = ld.load_venues()
    assert len(venues) == VENUE_COUNT
    assert venues['MSG']['name'] == 'Madison Square Garden'


def test_load_venues_strips_the_mongo_id(mongo_venues):
    """
    `_id` is an ObjectId in a real database and is not JSON
    serializable, so it must not reach the API response.
    """
    for venue in ld.load_venues().values():
        assert dbc.MONGO_ID not in venue


def test_load_venues_can_be_read_twice(mongo_venues):
    """
    read() deletes _id from each document as it goes. If that mutated
    stored state, the second call would fail -- so this pins that
    reading is not destructive.
    """
    first = ld.load_venues()
    cache.clear()
    assert ld.load_venues() == first


def test_load_venues_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown) as err:
        ld.load_venues()
    assert 'not reachable' in str(err.value)


def test_get_venue_raises_when_the_database_is_down(mongo_down):
    """
    get_venue() resolves load_venues through the module namespace, so
    it inherits the same failure rather than quietly returning None --
    which would be indistinguishable from 'no such venue'.
    """
    with pytest.raises(dbc.DatabaseDown):
        ld.get_venue('MSG')


def test_csv_loader_still_works_when_the_database_is_down(mongo_down):
    """
    The CSV path is the seed source and must not depend on Mongo,
    otherwise `make seed` could never run against an empty database.
    """
    assert len(ld.load_venues_from_csv()) == VENUE_COUNT


# --- creating a venue -----------------------------------------------

NEW_VENUE = {
    'venue_id': 'YANKEE',
    'name': 'Yankee Stadium',
    'city': 'New York',
    'state_code': 'NY',
    'country_code': 'US',
    'capacity': 46537,
    'opened_year': 2009,
    'latitude': 40.8296,
    'longitude': -73.9262,
    'indoor': False,
}


def a_venue(**overrides):
    """
    Return a valid payload, with any field replaced or removed.

    Passing None removes the field, which is how the missing-field
    cases are written without repeating the whole dict each time.
    """
    payload = dict(NEW_VENUE)
    for field, value in overrides.items():
        if value is None:
            payload.pop(field, None)
        else:
            payload[field] = value
    return payload


def test_create_venue_stores_and_returns_the_record(mongo_venues):
    record = ld.create_venue(a_venue())
    assert record['venue_id'] == 'YANKEE'
    assert record['capacity'] == 46537
    assert ld.load_venues()['YANKEE']['name'] == 'Yankee Stadium'


def test_create_venue_returns_a_record_without_a_mongo_id(mongo_venues):
    """
    insert_one sets _id on the dict it is given, and an ObjectId is
    not JSON serializable -- so the driver gets a copy and the caller
    gets a record it can return straight over HTTP.
    """
    record = ld.create_venue(a_venue())
    assert dbc.MONGO_ID not in record


def test_create_venue_does_not_mutate_the_payload(mongo_venues):
    payload = a_venue(venue_id='yankee')
    ld.create_venue(payload)
    assert payload['venue_id'] == 'yankee'
    assert dbc.MONGO_ID not in payload


def test_create_venue_upper_cases_the_id(mongo_venues):
    """
    get_venue() upper-cases its lookup, so a lower-case id would be
    stored but unreachable through GET /venues/<id>.
    """
    record = ld.create_venue(a_venue(venue_id='yankee'))
    assert record['venue_id'] == 'YANKEE'
    assert ld.get_venue('yankee') is not None
    assert ld.get_venue('YANKEE') is not None


def test_create_venue_rejects_a_duplicate_id(mongo_venues):
    ld.create_venue(a_venue())
    with pytest.raises(ld.VenueExists) as err:
        ld.create_venue(a_venue())
    assert 'YANKEE' in str(err.value)


def test_create_venue_rejects_a_duplicate_in_any_case(mongo_venues):
    ld.create_venue(a_venue())
    with pytest.raises(ld.VenueExists):
        ld.create_venue(a_venue(venue_id='yankee'))


def test_create_venue_rejects_an_existing_seeded_id(mongo_venues):
    with pytest.raises(ld.VenueExists):
        ld.create_venue(a_venue(venue_id='MSG'))


def test_create_venue_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown):
        ld.create_venue(a_venue())


@pytest.mark.parametrize('field', ld.VENUE_FIELDS)
def test_create_venue_requires_every_documented_field(field, mongo_venues):
    with pytest.raises(ValueError) as err:
        ld.create_venue(a_venue(**{field: None}))
    assert field in str(err.value)


def test_create_venue_rejects_unknown_fields(mongo_venues):
    """
    A misspelled key must fail rather than being dropped, or the venue
    is stored with a stray field and a missing real one.
    """
    payload = a_venue()
    payload['capcity'] = 46537
    with pytest.raises(ValueError) as err:
        ld.create_venue(payload)
    assert 'capcity' in str(err.value)


@pytest.mark.parametrize('payload', [
    None, 'a string', 42, ['a', 'list'],
])
def test_create_venue_rejects_a_non_object_body(payload, mongo_venues):
    with pytest.raises(ValueError):
        ld.create_venue(payload)


@pytest.mark.parametrize('field,bad_value', [
    ('latitude', 200.0),
    ('latitude', -91),
    ('longitude', 181),
    ('latitude', 'north'),
    ('capacity', -5),
    ('capacity', 'many'),
    ('opened_year', 1200),
    ('opened_year', '19x8'),
    ('indoor', 'maybe'),
    ('name', ''),
    ('name', '   '),
    ('city', ''),
    ('venue_id', ''),
    ('state_code', ''),
    ('country_code', ''),
])
def test_create_venue_rejects_bad_values(field, bad_value, mongo_venues):
    with pytest.raises(ValueError):
        ld.create_venue(a_venue(**{field: bad_value}))


def test_create_venue_trims_surrounding_whitespace(mongo_venues):
    record = ld.create_venue(a_venue(name='  Yankee Stadium  '))
    assert record['name'] == 'Yankee Stadium'


def test_nothing_is_stored_when_validation_fails(mongo_venues):
    """
    Validation runs before the connection check and the insert, so a
    rejected payload must leave the collection exactly as it was.
    """
    before = len(ld.load_venues())
    with pytest.raises(ValueError):
        ld.create_venue(a_venue(latitude=200.0))
    assert len(ld.load_venues()) == before


def test_a_created_venue_is_usable_by_the_geo_utilities(mongo_venues):
    """
    The point of validating on write: everything in the collection
    stays safe to hand to the geo package afterwards.
    """
    from geo.capacity import rank_venues_by_capacity
    from geo.nearest import nearest_venue
    # In Alaska, so that no real venue is nearer to it.
    ld.create_venue(a_venue(latitude=61.2, longitude=-149.9))
    venues = list(ld.load_venues().values())
    assert len(rank_venues_by_capacity(venues)) == len(venues)
    assert nearest_venue(61.2, -149.9, venues)['venue'][
        'venue_id'] == 'YANKEE'


# --- deleting a venue -----------------------------------------------


def test_delete_venue_removes_it(mongo_venues):
    assert ld.delete_venue('MSG') is True
    assert 'MSG' not in ld.load_venues()
    assert len(ld.load_venues()) == VENUE_COUNT - 1


def test_delete_venue_is_case_insensitive(mongo_venues):
    assert ld.delete_venue('msg') is True
    assert 'MSG' not in ld.load_venues()


def test_delete_venue_tolerates_surrounding_whitespace(mongo_venues):
    assert ld.delete_venue('  msg  ') is True
    assert 'MSG' not in ld.load_venues()


def test_delete_venue_reports_an_unknown_id(mongo_venues):
    assert ld.delete_venue('NOPE') is False
    assert len(ld.load_venues()) == VENUE_COUNT


@pytest.mark.parametrize('venue_id', [None, '', '   ', 17, ['MSG']])
def test_delete_venue_reports_a_bad_id(venue_id, mongo_venues):
    assert ld.delete_venue(venue_id) is False
    assert len(ld.load_venues()) == VENUE_COUNT


def test_delete_venue_removes_only_one(mongo_venues):
    before = set(ld.load_venues())
    ld.delete_venue('MSG')
    assert before - set(ld.load_venues()) == {'MSG'}


def test_delete_venue_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown):
        ld.delete_venue('MSG')


def test_create_then_delete_round_trip(mongo_venues):
    """
    The pair is what makes either one testable without residue: a
    create can be undone, so a test need not leave a document behind
    to prove the write worked.
    """
    ld.create_venue(a_venue())
    assert 'YANKEE' in ld.load_venues()
    assert ld.delete_venue('YANKEE') is True
    assert 'YANKEE' not in ld.load_venues()
    assert len(ld.load_venues()) == VENUE_COUNT


def test_an_id_can_be_reused_after_deletion(mongo_venues):
    """
    The duplicate check reads the collection rather than a cache, so a
    deleted id must become available again.
    """
    ld.create_venue(a_venue())
    ld.delete_venue('YANKEE')
    ld.create_venue(a_venue())
    assert 'YANKEE' in ld.load_venues()


def test_delete_clears_a_poisoned_document(mongo_venues):
    """
    The operational reason delete exists. A document with an
    out-of-range latitude -- however it got there -- breaks
    nearest_venue for every caller, and this is now the supported way
    to remove it.
    """
    from geo.nearest import nearest_venue
    bad = dict(NEW_VENUE)
    bad['latitude'] = 200.0
    dbc.create(ld.VENUES_COLLECTION, bad)
    with pytest.raises(ValueError):
        nearest_venue(40.7, -74.0, list(ld.load_venues().values()))
    assert ld.delete_venue('YANKEE') is True
    assert nearest_venue(
        40.7, -74.0, list(ld.load_venues().values())) is not None


# --- replacing a venue ------------------------------------------------

MSG_REPLACEMENT = {
    'venue_id': 'MSG',
    'name': 'Madison Square Garden',
    'city': 'New York',
    'state_code': 'NY',
    'country_code': 'US',
    'capacity': 20000,
    'opened_year': 1968,
    'latitude': 40.7505,
    'longitude': -73.9934,
    'indoor': True,
}


def an_msg_replacement(**overrides):
    """
    A full MSG record, since PUT replaces rather than merges.

    Built by copy-then-override rather than by passing keywords
    through a_venue(), which would mean the same keyword twice.
    None removes a field, as in a_venue().
    """
    payload = dict(MSG_REPLACEMENT)
    for field, value in overrides.items():
        if value is None:
            payload.pop(field, None)
        else:
            payload[field] = value
    return payload


def test_update_venue_replaces_the_record(mongo_venues):
    record = ld.update_venue('MSG', an_msg_replacement())
    assert record['capacity'] == 20000
    assert ld.load_venues()['MSG']['capacity'] == 20000


def test_update_venue_is_a_replacement_not_an_insert(mongo_venues):
    before = len(ld.load_venues())
    ld.update_venue('MSG', an_msg_replacement(capacity=21000))
    assert len(ld.load_venues()) == before


def test_update_venue_is_case_insensitive(mongo_venues):
    assert ld.update_venue('msg', an_msg_replacement()) is not None
    assert ld.load_venues()['MSG']['capacity'] == 20000


def test_update_venue_reports_an_unknown_id(mongo_venues):
    assert ld.update_venue('NOPE', a_venue(venue_id='NOPE')) is None
    assert 'NOPE' not in ld.load_venues()


def test_update_venue_does_not_create(mongo_venues):
    """
    POST owns creation along with its 409-on-duplicate contract, so a
    PUT to an unknown id must not quietly insert one.
    """
    before = len(ld.load_venues())
    assert ld.update_venue('NOPE', a_venue(venue_id='NOPE')) is None
    assert len(ld.load_venues()) == before


def test_update_venue_rejects_a_body_id_that_disagrees(mongo_venues):
    """
    Letting the body win would make PUT /venues/MSG able to overwrite
    an unrelated document.
    """
    with pytest.raises(ValueError) as err:
        ld.update_venue('MSG', a_venue(venue_id='BARCLAYS'))
    assert 'MSG' in str(err.value)
    assert 'BARCLAYS' in str(err.value)
    assert ld.load_venues()['MSG']['name'] == 'Madison Square Garden'


@pytest.mark.parametrize('venue_id', [None, '', '   ', 17])
def test_update_venue_requires_an_id(venue_id, mongo_venues):
    with pytest.raises(ValueError):
        ld.update_venue(venue_id, an_msg_replacement())


def test_update_venue_refuses_a_partial_body(mongo_venues):
    """
    A replacement, so a partial body is refused rather than merged --
    that is what PATCH would be for.
    """
    with pytest.raises(ValueError) as err:
        ld.update_venue('MSG', an_msg_replacement(capacity=None))
    assert 'capacity' in str(err.value)


def test_update_venue_cannot_poison_the_collection(mongo_venues):
    """
    The same gate POST uses. An update must not be able to put the
    collection into a state a create would have refused.
    """
    with pytest.raises(ValueError):
        ld.update_venue('MSG', an_msg_replacement(latitude=200.0))
    assert ld.load_venues()['MSG']['capacity'] == 19812


def test_update_venue_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown):
        ld.update_venue('MSG', an_msg_replacement())


def test_update_venue_does_not_mutate_the_payload(mongo_venues):
    payload = an_msg_replacement(venue_id='msg')
    ld.update_venue('MSG', payload)
    assert payload['venue_id'] == 'msg'
    assert dbc.MONGO_ID not in payload


def test_update_venue_returns_a_record_without_a_mongo_id(mongo_venues):
    record = ld.update_venue('MSG', an_msg_replacement())
    assert dbc.MONGO_ID not in record


def test_an_updated_venue_is_still_usable_by_the_geo_utilities(
        mongo_venues):
    from geo.nearest import nearest_venue
    ld.update_venue('MSG', an_msg_replacement(capacity=25000))
    venues = list(ld.load_venues().values())
    assert nearest_venue(40.75, -73.99, venues)['venue'][
        'venue_id'] == 'MSG'


# --- patching a venue -------------------------------------------------
#
# merged_venue() is pure, so these need no store at all. A stored
# record carries its _id, which is why STORED has one.

STORED = dict(MSG_REPLACEMENT, **{dbc.MONGO_ID: '1'})


@pytest.mark.parametrize('payload', [
    None, 'a string', 42, ['a', 'list'],
])
def test_check_patch_shape_rejects_a_non_object(payload):
    with pytest.raises(ValueError):
        ld.check_patch_shape(payload)


def test_check_patch_shape_rejects_an_empty_patch():
    """
    A patch that changes nothing is a client bug. Answering as though
    it worked would hide it.
    """
    with pytest.raises(ValueError) as err:
        ld.check_patch_shape({})
    assert 'at least one field' in str(err.value)


def test_check_patch_shape_rejects_unknown_fields():
    with pytest.raises(ValueError) as err:
        ld.check_patch_shape({'capcity': 21000})
    assert 'capcity' in str(err.value)


def test_merged_venue_changes_only_what_was_given():
    record = ld.merged_venue(STORED, {'capacity': 21000})
    assert record['capacity'] == 21000
    for field in ld.VENUE_FIELDS:
        if field != 'capacity':
            assert record[field] == STORED[field], field


def test_merged_venue_drops_the_mongo_id():
    """
    A document read back from Mongo carries _id, and
    validated_venue() refuses unknown fields -- so the merge rebuilds
    from VENUE_FIELDS rather than copying the stored record.
    """
    record = ld.merged_venue(STORED, {'capacity': 21000})
    assert dbc.MONGO_ID not in record
    assert set(record) == set(ld.VENUE_FIELDS)


def test_merged_venue_does_not_mutate_its_inputs():
    payload = {'capacity': 21000}
    before = dict(STORED)
    ld.merged_venue(STORED, payload)
    assert STORED == before
    assert payload == {'capacity': 21000}


def test_merged_venue_can_change_several_fields_at_once():
    record = ld.merged_venue(STORED, {'capacity': 21000,
                                      'indoor': False})
    assert record['capacity'] == 21000
    assert record['indoor'] is False
    assert record['name'] == STORED['name']


def test_merged_venue_applies_the_same_validation_as_a_create():
    """
    The whole point of merge-then-validate: a patch cannot produce a
    document a POST would have refused.
    """
    with pytest.raises(ValueError):
        ld.merged_venue(STORED, {'latitude': 200.0})


@pytest.mark.parametrize('field,bad_value', [
    ('latitude', 200.0),
    ('longitude', 181),
    ('capacity', -5),
    ('opened_year', 1200),
    ('indoor', 'maybe'),
    ('name', '   '),
])
def test_merged_venue_rejects_bad_values(field, bad_value):
    with pytest.raises(ValueError):
        ld.merged_venue(STORED, {field: bad_value})


def test_merged_venue_converts_text_values():
    """
    JSON can carry a number as a string; validated_venue coerces it,
    so a patch gets the same treatment a create does.
    """
    record = ld.merged_venue(STORED, {'capacity': '21000'})
    assert record['capacity'] == 21000


def test_merged_venue_refuses_to_rename():
    with pytest.raises(ValueError) as err:
        ld.merged_venue(STORED, {'venue_id': 'BARCLAYS'})
    assert 'MSG' in str(err.value)
    assert 'BARCLAYS' in str(err.value)


def test_merged_venue_allows_the_same_id_restated():
    """
    Restating the id a patch is aimed at is harmless, so only a
    different one is refused.
    """
    record = ld.merged_venue(STORED, {'venue_id': 'msg',
                                      'capacity': 21000})
    assert record['venue_id'] == 'MSG'
    assert record['capacity'] == 21000


def test_merged_venue_rejects_an_incomplete_stored_record():
    """
    A hand-inserted document missing documented fields cannot be
    patched into a valid one, and the error should say what to do.
    """
    incomplete = {k: v for k, v in STORED.items() if k != 'capacity'}
    with pytest.raises(ValueError) as err:
        ld.merged_venue(incomplete, {'indoor': False})
    assert 'capacity' in str(err.value)
    assert 'PUT' in str(err.value)


def test_patch_venue_stores_the_change(mongo_venues):
    record = ld.patch_venue('MSG', {'capacity': 21000})
    assert record['capacity'] == 21000
    assert ld.load_venues()['MSG']['capacity'] == 21000
    assert ld.load_venues()['MSG']['name'] == 'Madison Square Garden'


def test_patch_venue_is_case_insensitive(mongo_venues):
    assert ld.patch_venue('msg', {'capacity': 21000}) is not None


def test_patch_venue_does_not_change_the_count(mongo_venues):
    before = len(ld.load_venues())
    ld.patch_venue('MSG', {'capacity': 21000})
    assert len(ld.load_venues()) == before


def test_patch_venue_reports_an_unknown_id(mongo_venues):
    assert ld.patch_venue('NOPE', {'capacity': 21000}) is None


def test_patch_venue_does_not_create(mongo_venues):
    before = len(ld.load_venues())
    ld.patch_venue('NOPE', {'capacity': 21000})
    assert len(ld.load_venues()) == before


@pytest.mark.parametrize('venue_id', [None, '', '   ', 17])
def test_patch_venue_requires_an_id(venue_id, mongo_venues):
    with pytest.raises(ValueError):
        ld.patch_venue(venue_id, {'capacity': 21000})


def test_patch_venue_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown):
        ld.patch_venue('MSG', {'capacity': 21000})


def test_a_malformed_patch_is_reported_even_when_the_db_is_down(
        mongo_down):
    """
    The shape check runs before the connection check, so a client
    with a misspelled field is told so rather than being sent away to
    retry a request that can never work.
    """
    with pytest.raises(ValueError) as err:
        ld.patch_venue('MSG', {'capcity': 21000})
    assert 'capcity' in str(err.value)


def test_nothing_is_stored_when_a_patch_fails_validation(mongo_venues):
    with pytest.raises(ValueError):
        ld.patch_venue('MSG', {'latitude': 200.0})
    assert ld.load_venues()['MSG']['latitude'] == 40.7505


def test_load_teams_from_csv():
    teams = ld.load_teams_from_csv()
    assert len(teams) == TEAM_COUNT
    assert teams['NYK']['name'] == 'New York Knicks'
    assert teams['NYK']['venue_id'] == 'MSG'
    assert teams['NYK']['founded_year'] == 1946


def test_load_teams_from_csv_types():
    for team in ld.load_teams_from_csv().values():
        assert isinstance(team['founded_year'], int)


def test_every_team_links_to_a_known_league_and_venue():
    leagues = ld.load_leagues_from_csv()
    venues = ld.load_venues_from_csv()
    for team_id, team in ld.load_teams_from_csv().items():
        assert team['league_code'] in leagues, team_id
        assert team['venue_id'] in venues, team_id


def test_mls_teams_have_no_division():
    mls = [t for t in ld.load_teams_from_csv().values()
           if t['league_code'] == 'MLS']
    assert mls
    assert all(t['division'] == '' for t in mls)


def test_get_team(mongo_teams):
    team = ld.get_team('nyk')
    assert team['name'] == 'New York Knicks'
    assert ld.get_team(' NYK ') == team


def test_get_team_not_found(mongo_teams):
    assert ld.get_team('XYZ') is None
    assert ld.get_team(None) is None


def test_typed_team_rejects_bad_year():
    with pytest.raises(ValueError):
        ld.typed_team({'team_id': 'BAD', 'founded_year': 'soon'})


# --- teams read from MongoDB -----------------------------------------


def test_load_teams_reads_the_collection(mongo_teams):
    teams = ld.load_teams()
    assert len(teams) == TEAM_COUNT
    assert teams['NYK']['name'] == 'New York Knicks'


def test_load_teams_keeps_the_founded_year_an_int(mongo_teams):
    """
    typed_team converts on the way in, so the stored documents hold
    integers and the read path must not turn them back into text.
    """
    for team_id, team in ld.load_teams().items():
        assert isinstance(team['founded_year'], int), team_id


def test_load_teams_strips_the_mongo_id(mongo_teams):
    """
    _id is an ObjectId in a real database and is not JSON
    serializable, so it must not reach the API response.
    """
    for team in ld.load_teams().values():
        assert dbc.MONGO_ID not in team


def test_load_teams_can_be_read_twice(mongo_teams):
    """
    read() deletes _id from each document as it goes; this pins that
    reading is not destructive.
    """
    assert ld.load_teams() == ld.load_teams()


def test_load_teams_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown) as err:
        ld.load_teams()
    assert 'not reachable' in str(err.value)


def test_get_team_raises_when_the_database_is_down(mongo_down):
    """
    get_team() resolves load_teams through the module namespace, so it
    inherits the failure rather than returning None -- which would be
    indistinguishable from 'no such team'.
    """
    with pytest.raises(dbc.DatabaseDown):
        ld.get_team('NYK')


def test_the_team_csv_loader_works_with_the_database_down(mongo_down):
    """
    The CSV path is the seed source and must not need Mongo, or
    `make seed` could never populate an empty database.
    """
    assert len(ld.load_teams_from_csv()) == TEAM_COUNT


def test_load_countries_reads_the_collection(mongo_countries):
    countries = ld.load_countries()
    assert set(countries) == {'US', 'CA'}
    assert countries['US']['name'] == 'United States'


def test_load_countries_strips_the_mongo_id(mongo_countries):
    """
    _id is an ObjectId in a real database and is not JSON
    serializable, so it must not reach the API response.
    """
    for country in ld.load_countries().values():
        assert dbc.MONGO_ID not in country


def test_load_countries_is_not_destructive(mongo_countries):
    assert ld.load_countries() == ld.load_countries()


def test_load_countries_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown) as err:
        ld.load_countries()
    assert 'not reachable' in str(err.value)


def test_get_country_raises_when_the_database_is_down(mongo_down):
    """
    get_country() resolves load_countries through the module
    namespace, so it inherits the failure rather than returning None
    -- which would be indistinguishable from 'no such code'.
    """
    with pytest.raises(dbc.DatabaseDown):
        ld.get_country('US')


def test_the_country_csv_loader_works_with_the_database_down(mongo_down):
    """
    The CSV path is the seed source and must not need Mongo, or
    `make seed` could never populate an empty database.
    """
    assert len(ld.load_countries_from_csv()) == 2


def test_load_leagues_reads_the_collection(mongo_leagues):
    leagues = ld.load_leagues()
    assert set(leagues) == {'NBA', 'MLS'}
    assert leagues['NBA']['sport'] == 'Basketball'


def test_load_leagues_keeps_the_founded_year_an_int(mongo_leagues):
    """
    typed_league converts on the way in, so the stored documents hold
    integers and the read path must not turn them back into text.
    """
    for code, league in ld.load_leagues().items():
        assert isinstance(league[ld.FOUNDED_YEAR], int), code


def test_load_leagues_strips_the_mongo_id(mongo_leagues):
    for league in ld.load_leagues().values():
        assert dbc.MONGO_ID not in league


def test_load_leagues_is_not_destructive(mongo_leagues):
    assert ld.load_leagues() == ld.load_leagues()


def test_load_leagues_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown) as err:
        ld.load_leagues()
    assert 'not reachable' in str(err.value)


def test_get_league_raises_when_the_database_is_down(mongo_down):
    with pytest.raises(dbc.DatabaseDown):
        ld.get_league('NBA')


def test_the_league_csv_loader_works_with_the_database_down(mongo_down):
    assert len(ld.load_leagues_from_csv()) == 2


def test_countries_and_leagues_are_separate_collections(mongo_leagues):
    """
    Both are keyed on `code`, so naming the wrong collection would
    still return a plausible-looking dict. Only leagues is seeded
    here, so countries must read empty rather than echoing it.
    """
    assert set(ld.load_leagues()) == {'NBA', 'MLS'}
    assert ld.load_countries() == {}


def test_teams_and_venues_are_separate_collections(mongo_teams):
    """
    The two loaders name different collections, so a teams read must
    never return venue documents or the reverse. Here only teams is
    seeded, so venues reads empty rather than echoing the teams.
    """
    teams = ld.load_teams()
    assert teams
    assert ld.load_venues() == {}
    assert 'NYK' not in ld.load_venues()


# --- the shared reference loaders ------------------------------------


@pytest.fixture
def reference_csv(tmp_path):
    path = tmp_path / 'things.csv'
    path.write_text('code,name,year\nB,Bee,2001\nA,Ay,1999\n')
    return str(path)


def test_load_reference_from_csv_keys_rows_on_the_given_field(
        reference_csv):
    rows = ld.load_reference_from_csv(reference_csv, 'code')
    assert rows == {
        'A': {'code': 'A', 'name': 'Ay', 'year': '1999'},
        'B': {'code': 'B', 'name': 'Bee', 'year': '2001'},
    }


def test_load_reference_from_csv_applies_the_converter(reference_csv):
    def typed(row):
        return dict(row, year=int(row['year']))

    rows = ld.load_reference_from_csv(reference_csv, 'code', typed)
    assert rows['A']['year'] == 1999


def test_load_reference_reads_the_named_collection(mongo_countries):
    countries = ld.load_reference(ld.COUNTRIES_COLLECTION, ld.CODE,
                                  'country')
    assert countries == ld.load_countries_from_csv()


def test_load_reference_names_the_data_when_the_database_is_down(
        mongo_down):
    with pytest.raises(dbc.DatabaseDown, match='country data'):
        ld.load_reference(ld.COUNTRIES_COLLECTION, ld.CODE, 'country')


# The RAM cache: what the loaders keep, and when they read MongoDB again.

LOADERS = [
    ('load_countries', ld.COUNTRIES_COLLECTION),
    ('load_leagues', ld.LEAGUES_COLLECTION),
    ('load_teams', ld.TEAMS_COLLECTION),
    ('load_venues', ld.VENUES_COLLECTION),
]


@pytest.fixture
def mongo_all(monkeypatch):
    """Every collection the API serves, seeded from the CSV files."""
    return install_store(monkeypatch, {
        ld.COUNTRIES_COLLECTION: as_documents(
            ld.load_countries_from_csv().values()),
        ld.LEAGUES_COLLECTION: as_documents(
            ld.load_leagues_from_csv().values()),
        ld.TEAMS_COLLECTION: as_documents(
            ld.load_teams_from_csv().values()),
        ld.VENUES_COLLECTION: as_documents(
            ld.load_venues_from_csv().values()),
    })


@pytest.fixture
def db_reads(monkeypatch):
    """Record each whole-collection read, by collection name."""
    reads = []
    real_read = dbc.read_dict

    def counting_read(collection, *args, **kwargs):
        reads.append(collection)
        return real_read(collection, *args, **kwargs)

    monkeypatch.setattr(dbc, 'read_dict', counting_read)
    return reads


@pytest.fixture
def pings(monkeypatch):
    """Record each check that MongoDB is up."""
    calls = []
    real_ping = dbc.is_db_up

    def counting_ping():
        calls.append(1)
        return real_ping()

    monkeypatch.setattr(dbc, 'is_db_up', counting_ping)
    return calls


@pytest.fixture
def later(monkeypatch):
    """Call it to move the cache's clock past the TTL."""
    now = [1000.0]
    monkeypatch.setattr(cache, 'clock', lambda: now[0])

    def move_past_ttl():
        now[0] += cache.TTL_SECONDS

    return move_past_ttl


@pytest.mark.parametrize('loader,collection', LOADERS)
def test_a_second_read_comes_from_ram(loader, collection, mongo_all,
                                      db_reads):
    first = getattr(ld, loader)()
    assert getattr(ld, loader)() == first
    assert db_reads == [collection]


@pytest.mark.parametrize('loader,collection', LOADERS)
def test_a_read_from_ram_does_not_ping_the_database(loader, collection,
                                                    mongo_all, pings):
    getattr(ld, loader)()
    getattr(ld, loader)()
    assert len(pings) == 1


@pytest.mark.parametrize('loader,collection', LOADERS)
def test_the_database_is_read_again_after_the_ttl(loader, collection,
                                                  mongo_all, db_reads,
                                                  later):
    getattr(ld, loader)()
    later()
    getattr(ld, loader)()
    assert db_reads == [collection, collection]


def test_cached_data_is_served_while_the_database_is_down_until_the_ttl(
        mongo_all, monkeypatch, later):
    ld.load_venues()
    monkeypatch.setattr(dbc, 'is_db_up', lambda: False)
    assert len(ld.load_venues()) == VENUE_COUNT
    later()
    with pytest.raises(dbc.DatabaseDown):
        ld.load_venues()


def test_a_down_database_is_not_cached(mongo_all, monkeypatch):
    monkeypatch.setattr(dbc, 'is_db_up', lambda: False)
    with pytest.raises(dbc.DatabaseDown):
        ld.load_venues()
    monkeypatch.undo()
    install_store(monkeypatch, {ld.VENUES_COLLECTION: as_documents(
        ld.load_venues_from_csv().values())})
    assert len(ld.load_venues()) == VENUE_COUNT


def test_get_venue_uses_the_cache(mongo_all, db_reads):
    ld.get_venue('MSG')
    ld.get_venue('BARCLAYS')
    assert db_reads == [ld.VENUES_COLLECTION]


def test_a_created_venue_is_served_at_once(mongo_all):
    ld.load_venues()
    ld.create_venue(a_venue())
    assert 'YANKEE' in ld.load_venues()


def test_a_replaced_venue_is_served_at_once(mongo_all):
    ld.load_venues()
    msg = dict(ld.load_venues_from_csv()['MSG'], capacity=12345)
    ld.update_venue('MSG', msg)
    assert ld.load_venues()['MSG']['capacity'] == 12345


def test_a_patched_venue_is_served_at_once(mongo_all):
    ld.load_venues()
    ld.patch_venue('MSG', {'capacity': 12345})
    assert ld.get_venue('MSG')['capacity'] == 12345


def test_a_deleted_venue_is_gone_at_once(mongo_all):
    ld.load_venues()
    assert ld.delete_venue('MSG')
    assert ld.get_venue('MSG') is None


def test_a_venue_write_leaves_the_other_collections_cached(mongo_all,
                                                           db_reads):
    ld.load_teams()
    ld.patch_venue('MSG', {'capacity': 12345})
    ld.load_teams()
    assert db_reads.count(ld.TEAMS_COLLECTION) == 1
