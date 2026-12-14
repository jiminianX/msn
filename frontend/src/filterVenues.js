/**
 * Keep the venues that match every filter given. `query` is looked for,
 * ignoring case, in the venue's name, its city and its teams' names.
 * `league` is a league code, or null for every league.
 *
 * Always returns a new array and never changes the one it is given.
 * @template {{ name: string, city: string, teams: Array<{ name: string, league_code: string }> }} Venue
 * @param {readonly Venue[]} venues
 * @param {{ query?: string, league?: string | null }} [filters]
 * @returns {Venue[]}
 */
export function filterVenues(venues, { query = '', league = null } = {}) {
  const needle = query.trim().toLocaleLowerCase()

  const matchesQuery = ({ name, city, teams }) =>
    [name, city, ...teams.map((team) => team.name)].some((text) =>
      text.toLocaleLowerCase().includes(needle),
    )
  const matchesLeague = ({ teams }) =>
    league === null || teams.some((team) => team.league_code === league)

  return venues.filter((venue) => matchesLeague(venue) && matchesQuery(venue))
}
