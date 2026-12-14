/**
 * Return a copy of each venue with a `teams` list, sorted by name, of the
 * teams that play there.
 * @template {{ venue_id: string }} Venue
 * @template {{ venue_id: string, name: string }} Team
 * @param {readonly Venue[]} venues
 * @param {readonly Team[]} teams
 * @returns {Array<Venue & { teams: Team[] }>}
 */
export function attachTeams(venues, teams) {
  const teamsByVenue = Map.groupBy(
    teams.toSorted((a, b) => a.name.localeCompare(b.name)),
    (team) => team.venue_id,
  )
  return venues.map((venue) => ({ ...venue, teams: teamsByVenue.get(venue.venue_id) ?? [] }))
}
