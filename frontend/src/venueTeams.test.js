import { describe, expect, test } from 'vitest'
import { attachTeams } from './venueTeams'

const VENUES = [
  { venue_id: 'MSG', name: 'Madison Square Garden' },
  { venue_id: 'EMPTY', name: 'Empty Arena' },
]
const KNICKS = { team_id: 'NYK', name: 'New York Knicks', league_code: 'NBA', venue_id: 'MSG' }
const CITY = { team_id: 'NYC', name: 'New York City FC', league_code: 'MLS', venue_id: 'MSG' }

describe('attachTeams', () => {
  test('gives each venue the teams that play there, sorted by name', () => {
    const [msg] = attachTeams(VENUES, [KNICKS, CITY])

    expect(msg.teams).toEqual([CITY, KNICKS])
  })

  test('gives a venue with no teams an empty list', () => {
    const [, empty] = attachTeams(VENUES, [KNICKS])

    expect(empty.teams).toEqual([])
  })

  test('ignores a team whose venue is not listed', () => {
    const result = attachTeams(VENUES, [{ ...KNICKS, venue_id: 'GONE' }])

    expect(result.flatMap((venue) => venue.teams)).toEqual([])
  })

  test('does not change its inputs', () => {
    const teams = [KNICKS, CITY]

    attachTeams(VENUES, teams)

    expect(VENUES[0]).not.toHaveProperty('teams')
    expect(teams).toEqual([KNICKS, CITY])
  })
})
