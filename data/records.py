"""
Create, read, update and delete countries, states and cities.

The three collections follow the same rules, so one set of functions
serves them all, driven by a Spec that describes each one: its fields,
the record it belongs to (its parent), and the records that refer to
it (its dependants).

The rules:
  * Every field is required and no others are accepted. Codes are
    stored upper-case and text is trimmed.
  * A record's parent must exist: a state's country, a city's state.
  * A record cannot be deleted while others refer to it, and the fields
    they refer to it by cannot change. That keeps every venue's city,
    state and country, and every city's state, pointing at a record.
  * The key cannot change. A different key is a different record.
  * Reads come through the RAM cache; every write clears it.
"""
import math
import os
import re
from dataclasses import dataclass

import data.cache as cache
import data.db_connect as dbc
import data.load as ld

MAX_TEXT = 100
CODE_PATTERN = re.compile(r'[A-Z]{2}')
ID_PATTERN = re.compile(r'[A-Z0-9_]{1,40}')
COORDINATE_LIMITS = {'latitude': 90, 'longitude': 180}
STATES_COLLECTION = 'states'
CITIES_COLLECTION = 'cities'


class RecordExists(Exception):
    """A create used a key that is already taken. Answers 409."""


class RecordInUse(Exception):
    """A delete or change would leave other records pointing nowhere.
    Answers 409."""


@dataclass(frozen=True)
class Field:
    """
    One field of a record. `kind` says how it is checked:
    'code' (two letters), 'id' (letters, digits and _), 'text',
    'latitude', 'longitude' or 'count' (a whole number, 0 or more).
    `description` and `example` are for the Swagger page.
    """
    name: str
    kind: str
    description: str
    example: object


@dataclass(frozen=True)
class Parent:
    """This record's `field` names a record in `collection` by `key`."""
    field: str
    collection: str
    key: str
    what: str


@dataclass(frozen=True)
class Dependants:
    """
    Records in `collection` that refer to this one. `match` pairs each
    of their fields with the field of this record it must equal.
    """
    collection: str
    match: tuple
    what: str


@dataclass(frozen=True)
class Spec:
    collection: str
    key: str
    what: str
    csv_path: str
    fields: tuple
    parents: tuple = ()
    dependants: tuple = ()

    @property
    def field_names(self):
        return tuple(f.name for f in self.fields)


COUNTRY = Spec(
    collection=ld.COUNTRIES_COLLECTION, key='code', what='country',
    csv_path=ld.COUNTRIES_CSV,
    fields=(
        Field('code', 'code', 'Two-letter country code', 'US'),
        Field('name', 'text', 'Country name', 'United States'),
    ),
    dependants=(
        Dependants(STATES_COLLECTION, (('country_code', 'code'),),
                   'states'),
        Dependants(ld.VENUES_COLLECTION, (('country_code', 'code'),),
                   'venues'),
    ),
)

STATE = Spec(
    collection=STATES_COLLECTION, key='abbrev', what='state',
    csv_path=os.path.join(ld.DATA_DIR, 'states.csv'),
    fields=(
        Field('abbrev', 'code', 'Two-letter state or province code', 'NY'),
        Field('name', 'text', 'State or province name', 'New York'),
        Field('country_code', 'code',
              'Code of its country, see /countries', 'US'),
        Field('latitude', 'latitude',
              'Latitude of its center, -90 to 90', 42.165726),
        Field('longitude', 'longitude',
              'Longitude of its center, -180 to 180', -74.948051),
    ),
    parents=(Parent('country_code', ld.COUNTRIES_COLLECTION, 'code',
                    'country'),),
    dependants=(
        Dependants(CITIES_COLLECTION, (('state_abbrev', 'abbrev'),),
                   'cities'),
        Dependants(ld.VENUES_COLLECTION, (
            ('state_code', 'abbrev'), ('country_code', 'country_code')),
            'venues'),
    ),
)

CITY = Spec(
    collection=CITIES_COLLECTION, key='city_id', what='city',
    csv_path=os.path.join(ld.DATA_DIR, 'cities.csv'),
    fields=(
        Field('city_id', 'id',
              'City identifier: its name and state code, upper-case, '
              'joined by _', 'NEW_YORK_NY'),
        Field('name', 'text', 'City name', 'New York'),
        Field('state_abbrev', 'code',
              'Code of its state or province, see /states', 'NY'),
        Field('latitude', 'latitude', 'Latitude, -90 to 90', 40.7128),
        Field('longitude', 'longitude', 'Longitude, -180 to 180',
              -74.0061),
        Field('population', 'count',
              'Residents at the last census (US 2020, Canada 2021)',
              8804190),
    ),
    parents=(Parent('state_abbrev', STATES_COLLECTION, 'abbrev',
                    'state'),),
    dependants=(
        Dependants(ld.VENUES_COLLECTION, (
            ('city', 'name'), ('state_code', 'state_abbrev')), 'venues'),
    ),
)

CSV_TYPES = {'latitude': float, 'longitude': float, 'count': int}


# --- reading ---------------------------------------------------------

def typed_row(spec, row):
    """Return a CSV row with its numbers converted from text."""
    record = dict(row)
    for field in spec.fields:
        convert = CSV_TYPES.get(field.kind)
        if convert is None:
            continue
        try:
            record[field.name] = convert(record[field.name])
        except (KeyError, TypeError, ValueError):
            raise ValueError(
                f'{spec.what} {record.get(spec.key)!r} has an invalid '
                f'{field.name}: {record.get(field.name)!r}')
    return record


def load_from_csv(spec):
    """Every record in the spec's CSV file, keyed on its key. The seed
    source for the collection."""
    return ld.load_reference_from_csv(
        spec.csv_path, spec.key, lambda row: typed_row(spec, row))


def load_all(spec):
    """Every record in the collection, keyed on its key, through the
    RAM cache. Raises dbc.DatabaseDown when MongoDB is not reachable."""
    return ld.load_reference(spec.collection, spec.key, spec.what)


def normal_key(key):
    """The stored form of a key from a URL, or None if it is unusable."""
    if not isinstance(key, str) or not key.strip():
        return None
    return key.strip().upper()


def get_one(spec, key):
    """One record by its key, ignoring case, or None."""
    target = normal_key(key)
    return None if target is None else load_all(spec).get(target)


# --- checking --------------------------------------------------------

def checked_value(field, value):
    """Return `value` in its stored form, or raise ValueError."""
    if field.kind in ('code', 'id', 'text'):
        return checked_text(field, value)
    if field.kind == 'count':
        if isinstance(value, bool) or not isinstance(value, int) \
                or value < 0:
            raise ValueError(f'{field.name} must be a whole number, 0 or '
                             f'more, got {value!r}')
        return value
    return checked_coordinate(field, value)


def checked_text(field, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{field.name} must be non-empty text, '
                         f'got {value!r}')
    text = value.strip()
    if field.kind == 'text':
        if len(text) > MAX_TEXT:
            raise ValueError(f'{field.name} must be at most {MAX_TEXT} '
                             f'characters')
        return text
    code = text.upper()
    pattern = CODE_PATTERN if field.kind == 'code' else ID_PATTERN
    if not pattern.fullmatch(code):
        rule = ('two letters' if field.kind == 'code' else
                'up to 40 letters, digits and underscores')
        raise ValueError(f'{field.name} must be {rule}, got {value!r}')
    return code


def checked_coordinate(field, value):
    limit = COORDINATE_LIMITS[field.kind]
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or abs(value) > limit:
        raise ValueError(f'{field.name} must be a number from -{limit} to '
                         f'{limit}, got {value!r}')
    return float(value)


def validated(spec, payload):
    """
    Return a storage-ready record built from a client's payload.

    Raises:
        ValueError: if it is not an object, lacks a field, has an
            unknown one, or has a value that breaks its field's rule.
    """
    if not isinstance(payload, dict):
        raise ValueError(f'a {spec.what} must be a JSON object')
    missing = [name for name in spec.field_names if name not in payload]
    if missing:
        raise ValueError(f'missing field(s): {", ".join(missing)}')
    check_known_fields(spec, payload)
    return {field.name: checked_value(field, payload[field.name])
            for field in spec.fields}


def check_known_fields(spec, payload):
    unknown = sorted(set(payload) - set(spec.field_names))
    if unknown:
        raise ValueError(f'unknown field(s): {", ".join(unknown)}')


def required_key(spec, key):
    target = normal_key(key)
    if target is None:
        raise ValueError(f'a {spec.key} is required')
    return target


def ensure_db_up(spec, action):
    if not dbc.is_db_up():
        raise dbc.DatabaseDown(
            f'MongoDB is not reachable; the {spec.what} was not {action}.')


def check_parents(spec, record):
    """Raise ValueError if a record this one names does not exist."""
    for parent in spec.parents:
        value = record[parent.field]
        if not dbc.read_one(parent.collection, {parent.key: value}):
            raise ValueError(f'{parent.field}: there is no {parent.what} '
                             f'{value!r}')


def check_dependants(spec, existing, record=None):
    """
    Raise RecordInUse if records refer to `existing` by a field that
    would change: any of them when deleting (`record` is None), or only
    those whose fields `record` changes.
    """
    for deps in spec.dependants:
        mine = [my_field for _, my_field in deps.match]
        if record is not None and all(record[f] == existing[f]
                                      for f in mine):
            continue
        filt = {theirs: existing[my_field]
                for theirs, my_field in deps.match}
        if dbc.read_one(deps.collection, filt):
            change = 'deleted' if record is None else \
                f'given a new {" or ".join(mine)}'
            raise RecordInUse(
                f'{spec.what} {existing[spec.key]!r} cannot be {change}: '
                f'{deps.what} still refer to it')


# --- writing ---------------------------------------------------------

def create(spec, payload):
    """
    Store a new record and return it.

    Raises:
        ValueError: the payload is invalid, or its parent is missing.
        RecordExists: the key is taken.
        dbc.DatabaseDown: MongoDB is not reachable.
    """
    record = validated(spec, payload)
    ensure_db_up(spec, 'created')
    if dbc.read_one(spec.collection, {spec.key: record[spec.key]}):
        raise RecordExists(f'a {spec.what} with {spec.key} '
                           f'{record[spec.key]!r} already exists')
    check_parents(spec, record)
    dbc.create(spec.collection, dict(record))
    cache.invalidate(spec.collection)
    return record


def replace(spec, key, payload):
    """
    Replace a record with `payload` and return it, or None when no
    record has `key`. The payload's key must match.

    Raises:
        ValueError: invalid payload, mismatched key or missing parent.
        RecordInUse: it changes a field other records refer to it by.
        dbc.DatabaseDown: MongoDB is not reachable.
    """
    target = required_key(spec, key)
    record = validated(spec, payload)
    if record[spec.key] != target:
        raise ValueError(f'{spec.key} in the body ({record[spec.key]!r}) '
                         f'does not match the one in the path '
                         f'({target!r})')
    return store_change(spec, target, lambda existing: record)


def patch(spec, key, payload):
    """
    Change some of a record's fields and return the whole record, or
    None when no record has `key`. The key cannot change.

    Raises:
        ValueError: unusable patch, invalid result or missing parent.
        RecordInUse: it changes a field other records refer to it by.
        dbc.DatabaseDown: MongoDB is not reachable.
    """
    target = required_key(spec, key)
    if not isinstance(payload, dict):
        raise ValueError('a patch must be a JSON object')
    if not payload:
        raise ValueError('a patch must change at least one field')
    check_known_fields(spec, payload)

    def merged(existing):
        record = validated(spec, {**existing, **payload})
        if record[spec.key] != target:
            raise ValueError(f'{spec.key} cannot be changed')
        return record

    return store_change(spec, target, merged)


def store_change(spec, target, build):
    """
    The shared second half of replace() and patch(): read the stored
    record, build the new one from it, check it and store it.
    """
    ensure_db_up(spec, 'updated')
    stored = dbc.read_one(spec.collection, {spec.key: target})
    if not stored:
        return None
    existing = {name: stored.get(name) for name in spec.field_names}
    record = build(existing)
    check_parents(spec, record)
    check_dependants(spec, existing, record)
    dbc.update(spec.collection, {spec.key: target}, dict(record))
    cache.invalidate(spec.collection)
    return record


def remove(spec, key):
    """
    Delete a record. Returns True if one was deleted, False if no
    record has `key`.

    Raises:
        RecordInUse: other records still refer to it.
        dbc.DatabaseDown: MongoDB is not reachable.
    """
    target = normal_key(key)
    if target is None:
        return False
    ensure_db_up(spec, 'deleted')
    existing = dbc.read_one(spec.collection, {spec.key: target})
    if not existing:
        return False
    check_dependants(spec, existing)
    dbc.delete(spec.collection, {spec.key: target})
    cache.invalidate(spec.collection)
    return True
