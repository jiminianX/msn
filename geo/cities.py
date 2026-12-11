"""
Identify cities containing both NBA and MLS teams.
"""


def cities_with_both_leagues(teams, venues):
    """
    Return cities containing teams from both leagues.

    Teams and venues are dictionaries keyed by their IDs.
    """
    city_leagues = {}
    required = {'NBA', 'MLS'}

    for team in teams.values():
        venue = venues.get(team['venue_id'])
        league = team['league_code']

        if venue is None or league not in required:
            continue

        key = (
            venue['country_code'],
            venue['state_code'],
            venue['city'],
        )

        city_leagues.setdefault(key, set()).add(league)

    return [
        {
            'country_code': country,
            'state_code': state,
            'city': city,
            'leagues': sorted(leagues),
        }
        for (country, state, city), leagues
        in sorted(city_leagues.items())
        if required.issubset(leagues)
    ]
