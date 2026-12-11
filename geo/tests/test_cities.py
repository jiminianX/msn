"""
Tests for identifying cities with both leagues.
"""

import pytest

from geo.cities import cities_with_both_leagues


@pytest.fixture
def city_data():
    teams = {
        'TOR': {'venue_id': 'A', 'league_code': 'NBA'},
        'TFC': {'venue_id': 'B', 'league_code': 'MLS'},
    }

    venues = {
        'A': {'city': 'Toronto', 'state_code': 'ON',
              'country_code': 'CA'},
        'B': {'city': 'Toronto', 'state_code': 'ON',
              'country_code': 'CA'},
    }

    return teams, venues


def test_city_with_both_leagues(city_data):
    teams, venues = city_data

    assert cities_with_both_leagues(teams, venues) == [{
        'city': 'Toronto',
        'state_code': 'ON',
        'country_code': 'CA',
        'leagues': ['MLS', 'NBA'],
    }]


def test_cities_in_different_states(city_data):
    teams, venues = city_data
    venues['B']['state_code'] = 'BC'

    assert cities_with_both_leagues(teams, venues) == []


def test_missing_home_venue(city_data):
    teams, venues = city_data
    del venues['B']

    assert cities_with_both_leagues(teams, venues) == []


def test_empty_city_data():
    assert cities_with_both_leagues({}, {}) == []
