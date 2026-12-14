import { describe, expect, test } from 'vitest'
import { filterVenues } from './filterVenues'

const VENUES = [
  {
    venue_id: 'MSG',
    name: 'Madison Square Garden',
    city: 'New York',
    teams: [{ name: 'New York Knicks', league_code: 'NBA' }],
  },
  {
    venue_id: 'BARCLAYS',
    name: 'Barclays Center',
    city: 'Brooklyn',
    teams: [{ name: 'Brooklyn Nets', league_code: 'NBA' }],
  },
  {
    venue_id: 'BMOFIELD',
    name: 'BMO Field',
    city: 'Toronto',
    teams: [{ name: 'Toronto FC', league_code: 'MLS' }],
  },
]

function idsFor(filters) {
  return filterVenues(VENUES, filters).map((venue) => venue.venue_id)
}

describe('filterVenues', () => {
  test('returns every venue when there are no filters', () => {
    expect(filterVenues(VENUES)).toEqual(VENUES)
    expect(filterVenues(VENUES, { query: '   ', league: null })).toEqual(VENUES)
  })

  test.each([
    ['venue names', 'GARDEN', ['MSG']],
    ['cities', 'brook', ['BARCLAYS']],
    ['team names', 'knicks', ['MSG']],
    ['text with spaces around it', '  center  ', ['BARCLAYS']],
    ['nothing', 'wembley', []],
  ])('query matches %s', (_label, query, expected) => {
    expect(idsFor({ query })).toEqual(expected)
  })

  test('keeps only venues with a team in the league', () => {
    expect(idsFor({ league: 'NBA' })).toEqual(['MSG', 'BARCLAYS'])
    expect(idsFor({ league: 'MLS' })).toEqual(['BMOFIELD'])
  })

  test('applies the query and the league together', () => {
    expect(idsFor({ query: 'toronto', league: 'MLS' })).toEqual(['BMOFIELD'])
    expect(idsFor({ query: 'toronto', league: 'NBA' })).toEqual([])
  })

  test('does not mutate the input array', () => {
    const input = [...VENUES]

    const result = filterVenues(input)

    expect(input).toEqual(VENUES)
    expect(result).not.toBe(input)
  })
})
