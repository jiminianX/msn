"""
Hold every endpoint to one documentation standard, read from the
Swagger file the API serves at /swagger.json.

The checks are generic, so a new endpoint is held to the same standard
without a new test. The last group sends real requests and checks each
answer against the schema documented for it, so the documentation
cannot drift from what the API actually returns.
"""
import csv
from http import HTTPStatus

import pytest
from flask import Flask
from flask_restx import Api, fields

import data.load as data_load
import data.records as rec
import server.endpoints as ep
import server.models as models

TEST_CLIENT = ep.app.test_client()
SPEC = TEST_CLIENT.get('/swagger.json').get_json()
DEFINITIONS = SPEC.get('definitions', {})

HTTP_METHODS = ('get', 'post', 'put', 'patch', 'delete')
BODY_METHODS = ('post', 'put', 'patch')
SUCCESS_CODES = (str(HTTPStatus.OK.value), str(HTTPStatus.CREATED.value))
ERROR_REF = '#/definitions/Error'

OPERATIONS = [
    (path, method, spec)
    for path, item in SPEC['paths'].items()
    for method, spec in item.items()
    if method in HTTP_METHODS
]
OPERATION_IDS = [f'{method.upper()} {path}'
                 for path, method, _ in OPERATIONS]

# Operations that change stored data, so they need an API key. Every
# POST does, except /road_trip, which only computes a distance.
WRITES = [
    (path, method, spec) for path, method, spec in OPERATIONS
    if method in ('put', 'patch', 'delete')
    or (method == 'post' and path != ep.ROAD_TRIP_EP)
]


def resolve(schema):
    """Follow a $ref to the definition it names."""
    if '$ref' in schema:
        return DEFINITIONS[schema['$ref'].rsplit('/', 1)[-1]]
    return schema


def schema_errors(schema, value, where='body'):
    """
    Return how `value` breaks `schema`, as a list of messages.

    Covers the parts of JSON Schema these models use: objects with
    properties or additionalProperties, arrays, allOf (how flask-restx
    writes a nested model that has a description) and the four scalars.
    """
    if 'allOf' in schema:
        return [err for part in schema['allOf']
                for err in schema_errors(part, value, where)]
    schema = resolve(schema)
    kind = schema.get('type', 'object')
    if kind == 'array':
        if not isinstance(value, list):
            return [f'{where} should be a list']
        return [err for i, item in enumerate(value)
                for err in schema_errors(schema['items'], item,
                                         f'{where}[{i}]')]
    if kind == 'object':
        return object_errors(schema, value, where)
    expected = {'string': str, 'integer': int,
                'number': (int, float), 'boolean': bool}[kind]
    wrong_bool = isinstance(value, bool) and kind != 'boolean'
    if not isinstance(value, expected) or wrong_bool:
        return [f'{where} should be {kind}, got {value!r}']
    return []


def object_errors(schema, value, where):
    """The object half of schema_errors()."""
    if not isinstance(value, dict):
        return [f'{where} should be an object']
    props = schema.get('properties', {})
    extra = schema.get('additionalProperties')
    errors = [f'{where} is missing {name!r}'
              for name in schema.get('required', []) if name not in value]
    for key, item in value.items():
        if key in props:
            errors += schema_errors(props[key], item, f'{where}.{key}')
        elif extra:
            errors += schema_errors(extra, item, f'{where}.{key}')
        else:
            errors.append(f'{where} has undocumented field {key!r}')
    return errors


def csv_header(path):
    with open(path, newline='') as f:
        return next(csv.reader(f))


@pytest.mark.parametrize('path,method,spec', OPERATIONS, ids=OPERATION_IDS)
def test_every_operation_has_a_summary_and_description(path, method, spec):
    assert spec.get('summary', '').strip()
    assert spec.get('description', '').strip()


@pytest.mark.parametrize('path,method,spec', OPERATIONS, ids=OPERATION_IDS)
def test_every_success_response_has_a_schema(path, method, spec):
    success = [code for code in spec['responses'] if code in SUCCESS_CODES]
    assert success, 'no success response documented'
    for code in success:
        assert spec['responses'][code].get('schema'), code


@pytest.mark.parametrize('path,method,spec', OPERATIONS, ids=OPERATION_IDS)
def test_every_error_response_is_described_with_the_error_model(
        path, method, spec):
    errors = {code: resp for code, resp in spec['responses'].items()
              if code not in SUCCESS_CODES}
    for code, resp in errors.items():
        assert resp.get('description', '').strip(), code
        assert resp.get('schema') == {'$ref': ERROR_REF}, code


@pytest.mark.parametrize('path,method,spec', OPERATIONS, ids=OPERATION_IDS)
def test_every_parameter_is_described(path, method, spec):
    params = (spec.get('parameters', [])
              + SPEC['paths'][path].get('parameters', []))
    for param in params:
        if param['in'] != 'body':
            assert param.get('description', '').strip(), param['name']


@pytest.mark.parametrize('path,method,spec', OPERATIONS, ids=OPERATION_IDS)
def test_every_body_method_documents_its_body(path, method, spec):
    if method not in BODY_METHODS:
        pytest.skip('takes no body')
    bodies = [p for p in spec.get('parameters', []) if p['in'] == 'body']
    assert len(bodies) == 1
    assert bodies[0]['required'] is True
    assert resolve(bodies[0]['schema']).get('properties')


@pytest.mark.parametrize('path,method,spec', WRITES,
                         ids=[f'{m.upper()} {p}' for p, m, _ in WRITES])
def test_every_write_needs_a_key_and_says_so(path, method, spec):
    assert spec.get('security') == [{ep.API_KEY_AUTH: []}]
    assert str(HTTPStatus.UNAUTHORIZED.value) in spec['responses']


def test_venue_filters_are_listed_on_get_only():
    item = SPEC['paths'][ep.VENUES_EP]
    get_params = {p['name'] for p in item['get'].get('parameters', [])}
    post_params = {p['name'] for p in item['post'].get('parameters', [])
                   if p['in'] != 'body'}
    assert get_params == {'country', 'state', 'city', 'name'}
    assert not post_params
    assert 'parameters' not in item


def test_venue_model_lists_every_venue_field_as_required():
    venue = DEFINITIONS['Venue']
    assert list(venue['properties']) == list(data_load.VENUE_FIELDS)
    assert sorted(venue['required']) == sorted(data_load.VENUE_FIELDS)


def test_venue_patch_model_has_every_field_and_requires_none():
    patch = DEFINITIONS['VenuePatch']
    assert list(patch['properties']) == list(data_load.VENUE_FIELDS)
    assert not patch.get('required')


@pytest.mark.parametrize('model,spec', [
    ('Country', rec.COUNTRY), ('State', rec.STATE), ('City', rec.CITY),
])
def test_place_models_document_every_field_as_required(model, spec):
    assert list(DEFINITIONS[model]['properties']) == list(spec.field_names)
    assert sorted(DEFINITIONS[model]['required']) == sorted(
        spec.field_names)
    assert not DEFINITIONS[f'{model}Patch'].get('required')


@pytest.mark.parametrize('model,csv_path', [
    ('Country', data_load.COUNTRIES_CSV),
    ('State', rec.STATE.csv_path),
    ('City', rec.CITY.csv_path),
    ('League', data_load.LEAGUES_CSV),
    ('Team', data_load.TEAMS_CSV),
    ('Venue', data_load.VENUES_CSV),
])
def test_record_models_match_the_data_files(model, csv_path):
    assert list(DEFINITIONS[model]['properties']) == csv_header(csv_path)


def test_schema_errors_catches_each_kind_of_mismatch():
    schema = {'type': 'object', 'required': ['n'],
              'properties': {'n': {'type': 'integer'},
                             'tags': {'type': 'array',
                                      'items': {'type': 'string'}}}}
    assert schema_errors(schema, {'n': 1, 'tags': ['a']}) == []
    assert schema_errors(schema, {}) == ["body is missing 'n'"]
    assert schema_errors(schema, {'n': True}) == [
        'body.n should be integer, got True']
    assert schema_errors(schema, {'n': 1, 'tags': 'a'}) == [
        'body.tags should be a list']
    assert schema_errors(schema, {'n': 1, 'x': 2}) == [
        "body has undocumented field 'x'"]
    assert schema_errors(schema, []) == ['body should be an object']
    assert schema_errors({'allOf': [schema]}, {}) == [
        "body is missing 'n'"]


# Real requests, with the Swagger path and method each one exercises.
SAMPLE_REQUESTS = [
    ('/hello', 'get', ep.HELLO_EP, None),
    ('/endpoints', 'get', ep.ENDPOINT_EP, None),
    ('/states', 'get', ep.STATES_EP, None),
    ('/states/{abbrev}', 'get', '/states/AL', None),
    ('/cities', 'get', '/cities?state=on', None),
    ('/cities/{city_id}', 'get', '/cities/TORONTO_ON', None),
    ('/countries', 'get', ep.COUNTRIES_EP, None),
    ('/countries/{code}', 'get', '/countries/US', None),
    ('/leagues', 'get', ep.LEAGUES_EP, None),
    ('/leagues/{code}', 'get', '/leagues/NBA', None),
    ('/distance', 'get',
     '/distance?lat1=40.75&lon1=-73.99&lat2=42.37&lon2=-71.06', None),
    ('/road_trip', 'post', ep.ROAD_TRIP_EP,
     {'venues': [{'latitude': 40.75, 'longitude': -73.99},
                 {'latitude': 42.37, 'longitude': -71.06}]}),
    ('/venues', 'get', ep.VENUES_EP, None),
    ('/venues/{venue_id}', 'get', '/venues/MSG', None),
    ('/venues/nearest', 'get', '/venues/nearest?lat=40.7&lon=-74', None),
    ('/venues/by_capacity', 'get', '/venues/by_capacity?limit=3', None),
    ('/teams', 'get', ep.TEAMS_EP, None),
    ('/teams/{team_id}', 'get', '/teams/NYK', None),
    ('/teams/{team_id}/venue', 'get', '/teams/NYK/venue', None),
    ('/teams/{team_id}/distance/{other_team_id}', 'get',
     '/teams/NYK/distance/BOS', None),
    ('/cities/both_leagues', 'get', ep.BOTH_LEAGUES_EP, None),
]


@pytest.mark.parametrize('path,method,url,body', SAMPLE_REQUESTS,
                         ids=[url for _, _, url, _ in SAMPLE_REQUESTS])
def test_responses_match_their_documented_schema(path, method, url, body):
    resp = TEST_CLIENT.open(url, method=method.upper(), json=body)
    assert resp.status_code == HTTPStatus.OK, resp.get_json()
    schema = SPEC['paths'][path][method]['responses']['200']['schema']
    assert schema_errors(schema, resp.get_json()) == []


def test_sample_requests_cover_every_read():
    covered = {(path, method) for path, method, _, _ in SAMPLE_REQUESTS}
    reads = {(path, method) for path, method, _ in OPERATIONS
             if method == 'get' or path == ep.ROAD_TRIP_EP}
    assert reads <= covered


def test_errors_match_the_error_model():
    resp = TEST_CLIENT.get('/venues/NO_SUCH_VENUE')
    assert resp.status_code == HTTPStatus.NOT_FOUND
    assert schema_errors({'$ref': ERROR_REF}, resp.get_json()) == []


def test_spec_model_follows_the_spec():
    model = models.spec_model('SpecModelTest', rec.CITY)
    assert list(model) == list(rec.CITY.field_names)
    assert all(field.required for field in model.values())
    assert isinstance(model['population'], fields.Integer)
    assert isinstance(model['latitude'], fields.Float)
    assert isinstance(model['city_id'], fields.String)
    assert model['name'].description == 'City name'
    loose = models.spec_model('SpecPatchTest', rec.CITY, required=False)
    assert not any(field.required for field in loose.values())


@pytest.mark.parametrize('required', [True, False])
def test_venue_fields(required):
    venue = models.venue_fields(required)
    assert list(venue) == list(data_load.VENUE_FIELDS)
    assert all(field.required is required for field in venue.values())


def test_register_adds_every_model():
    fresh = Api(Flask('register-test'))
    models.register(fresh)
    assert set(fresh.models) == {model.name for model in models.RECORDS}
