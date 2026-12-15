"""
Unit tests for the helpers in server/endpoints.py, called directly
rather than through an endpoint.
"""
import pytest
import werkzeug.exceptions as wz
from flask import Flask, Response
from flask_restx import Api, fields

import data.db_connect as dbc
import data.load as data_load
import security.api_keys as ak
import server.common as common
import server.endpoints as ep
from server.tests.conftest import TEST_API_KEY


def in_request(query='', headers=None):
    return ep.app.test_request_context(f'/?{query}', headers=headers)


# --- parse_float_args -------------------------------------------------


def test_parse_float_args_returns_floats_in_the_order_asked():
    with in_request('b=2.5&a=-1'):
        assert ep.parse_float_args(('a', 'b')) == [-1.0, 2.5]


def test_parse_float_args_names_every_missing_parameter():
    with in_request('a=1'), pytest.raises(wz.BadRequest) as err:
        ep.parse_float_args(('a', 'b', 'c'))
    assert 'b, c' in err.value.description


def test_parse_float_args_rejects_text():
    with in_request('a=north'), pytest.raises(wz.BadRequest):
        ep.parse_float_args(('a',))


# --- parse_int_arg ----------------------------------------------------


def test_parse_int_arg_returns_none_when_absent():
    with in_request():
        assert ep.parse_int_arg('limit') is None


def test_parse_int_arg_returns_the_whole_number():
    with in_request('limit=7'):
        assert ep.parse_int_arg('limit') == 7


@pytest.mark.parametrize('raw', ['2.5', 'ten', ''])
def test_parse_int_arg_rejects_anything_but_a_whole_number(raw):
    with in_request(f'limit={raw}'), pytest.raises(wz.BadRequest) as err:
        ep.parse_int_arg('limit')
    assert "'limit'" in err.value.description


# --- unavailable_when_db_is_down --------------------------------------


def test_unavailable_when_db_is_down_turns_an_outage_into_a_503():
    @ep.unavailable_when_db_is_down
    def read():
        raise dbc.DatabaseDown('MongoDB is not reachable.')

    with pytest.raises(wz.ServiceUnavailable, match='not reachable'):
        read()


def test_unavailable_when_db_is_down_passes_results_through():
    @ep.unavailable_when_db_is_down
    def read(value):
        return {'got': value}

    assert read(3) == {'got': 3}
    assert read.__name__ == 'read'


def test_unavailable_when_db_is_down_leaves_other_errors_alone():
    @ep.unavailable_when_db_is_down
    def read():
        raise KeyError('x')

    with pytest.raises(KeyError):
        read()


# --- needs_api_key ----------------------------------------------------


@ep.needs_api_key
def protected_write():
    return 'written'


def test_needs_api_key_runs_the_function_for_a_valid_key():
    with in_request(headers={ep.API_KEY_HEADER: TEST_API_KEY}):
        assert protected_write() == 'written'


@pytest.mark.parametrize('headers', [None, {ep.API_KEY_HEADER: 'wrong'}])
def test_needs_api_key_refuses_a_missing_or_wrong_key(headers):
    with in_request(headers=headers), pytest.raises(wz.Unauthorized):
        protected_write()


def test_needs_api_key_refuses_when_no_keys_are_set(monkeypatch):
    monkeypatch.delenv(ak.API_KEYS_VAR)
    with in_request(headers={ep.API_KEY_HEADER: TEST_API_KEY}), \
            pytest.raises(wz.ServiceUnavailable):
        protected_write()


# --- get_team_home_venue ----------------------------------------------


def test_get_team_home_venue_returns_the_team_s_venue():
    assert ep.get_team_home_venue('NYK')['venue_id'] == 'MSG'


def test_get_team_home_venue_unknown_team_is_not_found():
    with pytest.raises(wz.NotFound, match="team found with id 'NOPE'"):
        ep.get_team_home_venue('NOPE')


def test_get_team_home_venue_missing_venue_is_not_found(monkeypatch):
    monkeypatch.setattr(data_load, 'get_venue', lambda venue_id: None)
    with pytest.raises(wz.NotFound, match='home venue'):
        ep.get_team_home_venue('NYK')


def test_envelope_makes_a_one_key_model(monkeypatch):
    fresh = Api(Flask('envelope-test'))
    monkeypatch.setattr(common, 'api', fresh)
    model = common.envelope('Thing', 'The thing', fields.String())
    assert list(model) == ['The thing']
    assert fresh.models['Thing'] is model


def test_add_version_header_names_the_running_version(monkeypatch):
    monkeypatch.setattr(common, 'APP_VERSION', 'abc123')
    response = common.add_version_header(Response('hi'))
    assert response.headers[common.VERSION_HEADER] == 'abc123'
