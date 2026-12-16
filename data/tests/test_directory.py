"""
Checks on the CSV records themselves, rather than the code reading them.

A typo in a CSV loads without complaint and is then served as fact, so
these look for the mistakes that are easy to make when editing by hand.
"""
from collections import Counter

import pytest

import data.load as ld

TEAMS_PER_LEAGUE = 30
TEAMS_PER_CONFERENCE = 15
TEAMS_PER_DIVISION = 5
NBA_DIVISIONS = {
    'Eastern': {'Atlantic', 'Central', 'Southeast'},
    'Western': {'Northwest', 'Pacific', 'Southwest'},
}


@pytest.fixture(scope='module')
def venues():
    return ld.load_venues_from_csv()


@pytest.fixture(scope='module')
def teams():
    return ld.load_teams_from_csv()


def in_league(teams, league):
    return [team for team in teams.values()
            if team[ld.LEAGUE_CODE] == league]


@pytest.mark.parametrize('league', ['NBA', 'MLS'])
def test_every_team_in_the_league_is_listed(teams, league):
    conferences = Counter(team['conference']
                          for team in in_league(teams, league))
    assert conferences == {'Eastern': TEAMS_PER_CONFERENCE,
                           'Western': TEAMS_PER_CONFERENCE}
    assert sum(conferences.values()) == TEAMS_PER_LEAGUE


def test_nba_divisions_are_full_and_in_the_right_conference(teams):
    sizes = Counter((team['conference'], team['division'])
                    for team in in_league(teams, 'NBA'))
    assert sizes == {(conference, division): TEAMS_PER_DIVISION
                     for conference, divisions in NBA_DIVISIONS.items()
                     for division in divisions}


def test_mls_teams_have_no_division(teams):
    assert {team['division'] for team in in_league(teams, 'MLS')} == {''}


@pytest.mark.parametrize('csv_path,key', [
    (ld.TEAMS_CSV, ld.TEAM_ID), (ld.VENUES_CSV, ld.VENUE_ID),
])
def test_no_id_or_name_is_repeated(csv_path, key):
    """Loading keys rows on their id, which would hide a repeat."""
    rows = list(ld.load_csv(csv_path))
    for field in (key, 'name'):
        counts = Counter(row[field] for row in rows)
        assert [value for value, n in counts.items() if n > 1] == []


def test_every_team_has_a_venue_and_every_venue_a_team(teams, venues):
    assert {team[ld.VENUE_ID] for team in teams.values()} == set(venues)


def test_every_venue_would_be_accepted_by_the_api(venues):
    for venue in venues.values():
        assert ld.validated_venue(venue) == venue


def test_every_venue_is_in_the_us_or_canada(venues):
    """Catches a dropped minus sign or swapped coordinates."""
    for venue in venues.values():
        assert 24 < venue['latitude'] < 54, venue['name']
        assert -125 < venue['longitude'] < -66, venue['name']
