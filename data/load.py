#!/usr/bin/env python3
"""
Loaders for the reference CSV files that live in this directory.

Paths are built from this file's own location, so the loaders work no
matter which directory the caller runs from.
"""

import csv
import os

import data.cache as cache
import data.db_connect as dbc
from geo.distance import distance_miles

DATA_DIR = os.path.dirname(__file__)
COUNTRIES_CSV = os.path.join(DATA_DIR, 'countries.csv')
LEAGUES_CSV = os.path.join(DATA_DIR, 'leagues.csv')
VENUES_CSV = os.path.join(DATA_DIR, 'venues.csv')
TEAMS_CSV = os.path.join(DATA_DIR, 'teams.csv')

VENUES_COLLECTION = 'venues'
TEAMS_COLLECTION = 'teams'
COUNTRIES_COLLECTION = 'countries'
LEAGUES_COLLECTION = 'leagues'

CODE = 'code'
VENUE_ID = 'venue_id'
TEAM_ID = 'team_id'
LEAGUE_CODE = 'league_code'
FOUNDED_YEAR = 'founded_year'

VENUE_INT_FIELDS = ('capacity', 'opened_year')
VENUE_FLOAT_FIELDS = ('latitude', 'longitude')
VENUE_BOOL_FIELDS = ('indoor',)
TRUE_VALUES = ('true', 'yes', '1')
FALSE_VALUES = ('false', 'no', '0')

# Every field docs/DATA_MODEL.md lists for a venue. A create must supply
# all of them and nothing else.
VENUE_FIELDS = (
    VENUE_ID, 'name', 'city', 'state_code', 'country_code',
    'capacity', 'opened_year', 'latitude', 'longitude', 'indoor',
)
VENUE_TEXT_FIELDS = (VENUE_ID, 'name', 'city', 'state_code',
                     'country_code')

# Anything earlier than this is a typo rather than an opening year.
MIN_OPENED_YEAR = 1850


class VenueExists(Exception):
    """
    Raised when creating a venue whose venue_id is already taken.

    Deliberately not a ValueError: the payload is well formed, so the
    caller earns a 409 Conflict rather than a 400. That difference is
    actionable -- it says "change the id", not "fix the request".
    """


def load_csv(file_path):
    """
    Read a CSV file and return its rows as a list of dicts.

    Args:
        file_path (str): The path to the CSV file.

    Raises:
        FileNotFoundError: If file_path does not exist.
    """
    with open(file_path, mode='r') as csvfile:
        return list(csv.DictReader(csvfile))


def load_reference_from_csv(csv_path, key, convert=None):
    """
    Return a reference CSV's rows as a dict keyed on `key`.

    `convert` is applied per row when the collection has non-text
    fields. Shared by countries and leagues, which differ only in the
    file, and in leagues needing its founded_year converted.
    """
    rows = load_csv(csv_path)
    if convert is not None:
        rows = [convert(row) for row in rows]
    return {row[key]: row for row in rows}


def load_reference(collection, key, what):
    """
    Return a whole collection, keyed on `key`, from RAM or MongoDB.

    Every collection the API serves is read through here, so each is
    kept in the RAM cache (data/cache.py) and MongoDB is read at most
    once per cache.TTL_SECONDS per server process. Writes to a
    collection must call cache.invalidate() with its name.

    `what` names the data in the error, so a 503 says which endpoint
    could not be served.

    Raises:
        dbc.DatabaseDown: when MongoDB is not reachable and the
            collection is not in the cache.
    """
    return cache.get_or_load(
        collection, lambda: read_collection(collection, key, what))


def read_collection(collection, key, what):
    """
    Read a whole collection from MongoDB, keyed on `key`.

    Raises:
        dbc.DatabaseDown: when MongoDB is not reachable.
    """
    if not dbc.is_db_up():
        raise dbc.DatabaseDown(
            f'MongoDB is not reachable; {what} data is unavailable.')
    return dbc.read_dict(collection, key)


def load_countries_from_csv():
    """
    Return every country from the CSV, keyed on its code.

    The seed source for the countries collection. Every field is
    text, so no conversion is needed.
    """
    return load_reference_from_csv(COUNTRIES_CSV, CODE)


def load_countries():
    """
    Return every country from the countries collection, keyed on code.

    Reads MongoDB, not the CSV. The CSV stays the seed source in
    version control; run `make seed` on a fresh checkout. No silent
    fallback, for the same reason load_venues() has none: it would
    make a working database and a broken one give identical answers.

    Raises:
        dbc.DatabaseDown: when MongoDB is not reachable.
    """
    return load_reference(COUNTRIES_COLLECTION, CODE, 'country')


def typed_league(row):
    """
    Return a copy of a league row with founded_year as an int.

    Until this existed, `load_leagues()` returned raw CSV rows, so the
    seeder wrote `founded_year` as the string '1946' and `/leagues`
    served it as text. Any client sorting or comparing leagues by year
    compared strings -- the same defect venue capacity had before it
    was typed.

    Raises:
        ValueError: If founded_year is not a whole number.
    """
    league = dict(row)
    try:
        league[FOUNDED_YEAR] = int(league[FOUNDED_YEAR])
    except (KeyError, TypeError, ValueError):
        raise ValueError(
            f'League {league.get(CODE)!r} has an invalid '
            f'{FOUNDED_YEAR}: {league.get(FOUNDED_YEAR)!r}')
    return league


def load_leagues_from_csv():
    """
    Return every league from the CSV, keyed on its code.

    The seed source for the leagues collection, with founded_year
    converted so the stored documents hold a number.
    """
    return load_reference_from_csv(LEAGUES_CSV, CODE, typed_league)


def load_leagues():
    """
    Return every league from the leagues collection, keyed on code.

    Reads MongoDB, not the CSV, on the same terms as load_countries().

    Raises:
        dbc.DatabaseDown: when MongoDB is not reachable.
    """
    return load_reference(LEAGUES_COLLECTION, CODE, 'league')


def typed_team(row):
    """
    Return a copy of a team row with founded_year as an int.

    Every other field is text. MLS has no divisions, so an MLS team's
    division is an empty string rather than missing, which keeps every
    team record the same shape.

    Raises:
        ValueError: If founded_year is not a whole number.
    """
    team = dict(row)
    try:
        team[FOUNDED_YEAR] = int(team[FOUNDED_YEAR])
    except (KeyError, TypeError, ValueError):
        raise ValueError(
            f'Team {team.get(TEAM_ID)!r} has an invalid '
            f'{FOUNDED_YEAR}: {team.get(FOUNDED_YEAR)!r}')
    return team


def load_teams_from_csv():
    """
    Return every team from the CSV, keyed on its team_id.

    This is the seed source: `data/seed.py` reads it to populate the
    teams collection. Kept separate from `load_teams()` so the serving
    path and the seeding path cannot drift apart, and so the CSV stays
    readable without a database. Mirrors load_venues_from_csv().
    """
    return {row[TEAM_ID]: typed_team(row)
            for row in load_csv(TEAMS_CSV)}


def load_teams():
    """
    Return every team from the teams collection, keyed on team_id.

    This reads MongoDB, not the CSV. The CSV stays the seed source in
    version control -- run `make seed` on a fresh checkout -- and the
    database is what the API serves. The seeder already writes this
    collection, so until now those documents were written and never
    read.

    No silent fallback to the CSV, for the same reason load_venues()
    has none: a fallback makes "Mongo is working" and "Mongo is
    broken" produce identical responses, so a passing request proves
    nothing about the database.

    Kept in RAM for up to cache.TTL_SECONDS; see load_reference().

    Raises:
        dbc.DatabaseDown: when MongoDB is not reachable and the
            collection is not in the cache.
    """
    return load_reference(TEAMS_COLLECTION, TEAM_ID, 'team')


def get_team(team_id):
    """
    Return one team's dict, looked up by its team_id
    (case-insensitive), or None if it isn't found.
    """
    if not isinstance(team_id, str):
        return None
    return load_teams().get(team_id.strip().upper())


def get_country(code):
    """
    Return one country's dict, looked up by its two-letter code
    (case-insensitive), or None if it isn't found.
    """
    if not isinstance(code, str):
        return None
    return load_countries().get(code.upper())


def get_league(code):
    """
    Return one league's dict, looked up by its code
    (case-insensitive), or None if it isn't found.
    """
    if not isinstance(code, str):
        return None
    return load_leagues().get(code.upper())


def typed_venue(row):
    """
    Return a copy of one venue row with its numeric and boolean fields
    converted from the text a CSV holds.

    Every CSV value arrives as a string, so an unconverted row serves
    `"capacity": "19812"` and `"indoor": "false"` over the API. The
    boolean is the dangerous one: a non-empty string is always truthy,
    in Python and in JavaScript alike, so `if venue['indoor']` is True
    for an outdoor stadium. Converting once here keeps every caller
    from having to coerce, and keeps them from forgetting to.

    Args:
        row (dict): One row as read from the venues CSV.

    Raises:
        ValueError: If a field is missing or cannot be converted,
            naming the venue and the field so a typo in the CSV points
            at itself instead of failing later inside a distance
            calculation.
    """
    venue = dict(row)
    venue_id = venue.get(VENUE_ID, '<unknown>')

    def convert(field, cast):
        try:
            return cast(venue[field])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f'Venue {venue_id!r} has an invalid {field}: '
                f'{venue.get(field)!r}.') from exc

    for field in VENUE_INT_FIELDS:
        venue[field] = convert(field, int)
    for field in VENUE_FLOAT_FIELDS:
        venue[field] = convert(field, float)
    for field in VENUE_BOOL_FIELDS:
        raw = str(venue.get(field, '')).strip().lower()
        if raw in TRUE_VALUES:
            venue[field] = True
        elif raw in FALSE_VALUES:
            venue[field] = False
        else:
            raise ValueError(
                f'Venue {venue_id!r} has an invalid {field}: '
                f'{venue.get(field)!r}.')
    return venue


def load_venues_from_csv():
    """
    Return every venue from the CSV, keyed on its venue_id.

    This is the seed source: `data/seed.py` reads it to populate the
    venues collection. It is kept separate from `load_venues()` so the
    serving path and the seeding path cannot drift apart, and so the
    CSV stays readable without a database.
    """
    return {row[VENUE_ID]: typed_venue(row)
            for row in load_csv(VENUES_CSV)}


def load_venues():
    """
    Return every venue from the venues collection, keyed on venue_id.

    This reads from MongoDB, not from the CSV. The CSV remains the
    seed source in version control -- run `make seed` once on a fresh
    checkout -- and the database is what the API serves.

    No silent fallback to the CSV, deliberately: a fallback would make
    "Mongo is working" and "Mongo is broken" produce identical
    responses, so a passing request would prove nothing about the
    database and a real outage would look like a healthy API serving
    stale file data.

    Kept in RAM for up to cache.TTL_SECONDS; see load_reference().

    Raises:
        dbc.DatabaseDown: when MongoDB is not reachable and the
            collection is not in the cache.
    """
    return load_reference(VENUES_COLLECTION, VENUE_ID, 'venue')


def get_venue(venue_id):
    """
    Return one venue's dict, looked up by its venue_id
    (case-insensitive), or None if it isn't found.
    """
    if not isinstance(venue_id, str):
        return None
    return load_venues().get(venue_id.upper())


def validated_venue(payload):
    """
    Return a storage-ready venue record built from an API payload.

    Validation belongs here, at the boundary, rather than being left to
    the readers. One document with a latitude of 200 or a negative
    capacity makes `/venues/nearest` and `/venues/by_capacity` answer
    400 to every caller until somebody deletes it -- measured against a
    real database, not hypothetical. A write path that cannot produce
    such a document is worth more than four read paths that cope.

    Unknown fields are refused rather than ignored, so `capcity: 19812`
    fails loudly instead of silently storing a venue with no capacity
    and a stray key.

    venue_id is upper-cased because `get_venue()` upper-cases its
    lookup. Storing 'msg' would make `GET /venues/msg` a 404 for a
    venue that does exist, which is the kind of bug that takes an hour
    to find.

    Args:
        payload (dict): The venue as supplied by a client.

    Returns:
        dict: The record to store, with text trimmed, numbers and
            booleans converted, and venue_id upper-cased.

    Raises:
        ValueError: If a field is missing, unknown, empty, of the wrong
            type, or out of range.
    """
    if not isinstance(payload, dict):
        raise ValueError('a venue must be a JSON object')
    missing = [field for field in VENUE_FIELDS if field not in payload]
    if missing:
        raise ValueError(f'missing field(s): {", ".join(missing)}')
    unknown = sorted(set(payload) - set(VENUE_FIELDS))
    if unknown:
        raise ValueError(f'unknown field(s): {", ".join(unknown)}')

    # typed_venue does the conversions and already reports the field
    # and the offending value when one will not convert.
    venue = typed_venue(payload)

    for field in VENUE_TEXT_FIELDS:
        value = venue[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f'{field} must be a non-empty string')
        venue[field] = value.strip()
    venue[VENUE_ID] = venue[VENUE_ID].upper()

    if venue['capacity'] < 0:
        raise ValueError('capacity cannot be negative')
    if venue['opened_year'] < MIN_OPENED_YEAR:
        raise ValueError(
            f'opened_year must be {MIN_OPENED_YEAR} or later')

    # Judge the coordinates with the geo package rather than restating
    # its ranges here, the same way nearest_venue validates its own
    # search point. Keeps one definition of a valid coordinate.
    distance_miles(venue['latitude'], venue['longitude'],
                   venue['latitude'], venue['longitude'])
    return venue


def create_venue(payload):
    """
    Validate a payload, store it as a new venue, and return the record.

    Args:
        payload (dict): The venue as supplied by a client.

    Returns:
        dict: The stored record. No `_id`: pymongo's insert_one adds
            one to the dict it is given, and an ObjectId is not JSON
            serializable, so the document handed to the driver is a
            copy and the caller gets the clean record back.

    Raises:
        ValueError: If the payload is not a valid venue.
        VenueExists: If a venue with that venue_id is already stored.
        dbc.DatabaseDown: If MongoDB is not reachable.
    """
    record = validated_venue(payload)
    if not dbc.is_db_up():
        raise dbc.DatabaseDown(
            'MongoDB is not reachable; the venue was not created.')
    if dbc.read_one(VENUES_COLLECTION, {VENUE_ID: record[VENUE_ID]}):
        raise VenueExists(
            f'a venue with id {record[VENUE_ID]!r} already exists')
    dbc.create(VENUES_COLLECTION, dict(record))
    cache.invalidate(VENUES_COLLECTION)
    return record


def update_venue(venue_id, payload):
    """
    Replace one venue's record and return the stored result.

    Full replacement, not a merge: PUT means the body is the new state
    of the resource, so every field is required. That makes
    `validated_venue()` exactly the right gate -- the same one POST
    uses -- so a venue cannot be edited into a shape a create would
    have refused. Without that, one PUT with a latitude of 200 would
    break `/venues/nearest` and `/venues/by_capacity` for every
    caller, which is the failure the create path already prevents.

    The path id and the body's venue_id must agree. Renaming a venue
    is a different operation: it needs a uniqueness check against the
    new id, and silently letting the body win would make
    `PUT /venues/MSG` able to overwrite an unrelated document.

    An unknown id is reported, not created. A strict reading of HTTP
    allows PUT to create, but POST already owns creation here along
    with its 409-on-duplicate contract, and having two routes create
    venues under different rules is worse than one that refuses.

    Args:
        venue_id (str): The id from the request path.
        payload (dict): The replacement venue.

    Returns:
        dict | None: The stored record, or None when no venue has that
            id. Reporting rather than raising leaves the status choice
            with the endpoint, matching delete_venue().

    Raises:
        ValueError: If the payload is not a valid venue, or its
            venue_id disagrees with the path.
        dbc.DatabaseDown: If MongoDB is not reachable.
    """
    if not isinstance(venue_id, str) or not venue_id.strip():
        raise ValueError('a venue id is required')
    target = venue_id.strip().upper()
    record = validated_venue(payload)
    if record[VENUE_ID] != target:
        raise ValueError(
            f'venue_id in the body ({record[VENUE_ID]!r}) does not '
            f'match the one in the path ({target!r})')
    if not dbc.is_db_up():
        raise dbc.DatabaseDown(
            'MongoDB is not reachable; the venue was not updated.')
    if not dbc.read_one(VENUES_COLLECTION, {VENUE_ID: target}):
        return None
    # $set rather than a whole-document replace. Every documented
    # field is present and overwritten, and no document created
    # through this API can carry an extra one, because
    # validated_venue() refuses unknown fields.
    dbc.update(VENUES_COLLECTION, {VENUE_ID: target}, dict(record))
    cache.invalidate(VENUES_COLLECTION)
    return record


def check_patch_shape(payload):
    """
    Reject a patch that cannot apply whatever the stored record says.

    Kept separate so `patch_venue()` can answer before it touches the
    database. Otherwise a client with a misspelled field name would
    get a 503 when MongoDB is down and retry a request that can never
    succeed, however long it waits.

    Raises:
        ValueError: If the patch is not an object, is empty, or names
            a field a venue does not have.
    """
    if not isinstance(payload, dict):
        raise ValueError('a patch must be a JSON object')
    if not payload:
        raise ValueError('a patch must change at least one field')
    unknown = sorted(set(payload) - set(VENUE_FIELDS))
    if unknown:
        raise ValueError(f'unknown field(s): {", ".join(unknown)}')


def merged_venue(existing, payload):
    """
    Return the validated replacement for a partial update.

    Pure -- no database, no HTTP. Given the stored record and the
    fields a client wants changed, produce the full record to store.

    The merged result goes through `validated_venue()`, the same gate
    POST and PUT use, so a patch cannot produce a document a create
    would have refused: `{"latitude": 200}` merges, fails validation,
    and the caller never writes. A separate partial validator would be
    a second set of rules to drift out of step with the first, and the
    one that drifts is the one that lets a bad document through.

    The merge is rebuilt from VENUE_FIELDS rather than copied from
    `existing`, because a document read back from MongoDB carries its
    `_id` and `validated_venue()` refuses unknown fields.

    Args:
        existing (dict): The stored record.
        payload (dict): The fields to change.

    Returns:
        dict: The full record to store.

    Raises:
        ValueError: If the patch is unusable, the stored record is
            missing documented fields, the merged result is not a
            valid venue, or the patch tries to change venue_id.
    """
    check_patch_shape(payload)
    missing = [field for field in VENUE_FIELDS if field not in existing]
    if missing:
        raise ValueError(
            f'the stored venue is missing {", ".join(missing)}; '
            f'replace it with PUT rather than patching it')
    merged = {field: existing[field] for field in VENUE_FIELDS}
    merged.update(payload)
    record = validated_venue(merged)
    if record[VENUE_ID] != existing[VENUE_ID]:
        raise ValueError(
            f'venue_id cannot be changed by a patch '
            f'({existing[VENUE_ID]!r} to {record[VENUE_ID]!r})')
    return record


def patch_venue(venue_id, payload):
    """
    Apply a partial update and return the stored record.

    Only the fields in `payload` change; everything else keeps its
    stored value. For a full replacement use `update_venue()`.

    The patch's shape is checked before the database is touched, so a
    misspelled field name is reported as such even when MongoDB is
    unreachable -- otherwise the client gets a 503 and retries a
    request that can never succeed. Whether the merged result is
    valid cannot be known without the stored record, so that check
    necessarily comes after the read.

    Args:
        venue_id (str): The id from the request path.
        payload (dict): The fields to change.

    Returns:
        dict | None: The stored record, or None when no venue has
            that id, matching update_venue() and delete_venue().

    Raises:
        ValueError: If the id is missing, or the patch cannot apply.
        dbc.DatabaseDown: If MongoDB is not reachable.
    """
    if not isinstance(venue_id, str) or not venue_id.strip():
        raise ValueError('a venue id is required')
    target = venue_id.strip().upper()
    check_patch_shape(payload)
    if not dbc.is_db_up():
        raise dbc.DatabaseDown(
            'MongoDB is not reachable; the venue was not updated.')
    existing = dbc.read_one(VENUES_COLLECTION, {VENUE_ID: target})
    if not existing:
        return None
    record = merged_venue(existing, payload)
    dbc.update(VENUES_COLLECTION, {VENUE_ID: target}, dict(record))
    cache.invalidate(VENUES_COLLECTION)
    return record


def delete_venue(venue_id):
    """
    Remove one venue by its venue_id, case-insensitively.

    Until this existed, a bad document could only be removed with a
    mongosh session against the database -- which matters, because one
    venue with an out-of-range coordinate makes `/venues/nearest` and
    `/venues/by_capacity` answer 400 to every caller.

    Args:
        venue_id (str): The id to remove.

    Returns:
        bool: True when a venue was removed, False when nothing
            matched. Reporting rather than raising leaves the HTTP
            status choice with the endpoint and keeps this callable
            from a script.

    Raises:
        dbc.DatabaseDown: If MongoDB is not reachable.
    """
    if not isinstance(venue_id, str) or not venue_id.strip():
        return False
    if not dbc.is_db_up():
        raise dbc.DatabaseDown(
            'MongoDB is not reachable; the venue was not deleted.')
    removed = dbc.delete(VENUES_COLLECTION,
                         {VENUE_ID: venue_id.strip().upper()})
    cache.invalidate(VENUES_COLLECTION)
    return removed > 0
