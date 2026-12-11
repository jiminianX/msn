import { describe, expect, test } from 'vitest'
import { filterVenues } from './filterVenues'

const VENUES = [
  { venue_id: 'MSG', name: 'Madison Square Garden', city: 'New York' },
  { venue_id: 'BARCLAYS', name: 'Barclays Center', city: 'Brooklyn' },
  { venue_id: 'CHASE', name: 'Chase Center', city: 'San Francisco' },
]

describe('filterVenues', () => {
  test('returns every venue when the query is empty', () => {
    expect(filterVenues(VENUES, '')).toEqual(VENUES)
  })

  test('returns every venue when the query is only whitespace', () => {
    expect(filterVenues(VENUES, '   ')).toEqual(VENUES)
  })

  test('matches venue names case-insensitively', () => {
    const result = filterVenues(VENUES, 'garden')

    expect(result.map((venue) => venue.venue_id)).toEqual(['MSG'])
  })

  test('matches cities case-insensitively', () => {
    const result = filterVenues(VENUES, 'SAN FRAN')

    expect(result.map((venue) => venue.venue_id)).toEqual(['CHASE'])
  })

  test('ignores surrounding whitespace in the query', () => {
    const result = filterVenues(VENUES, '  center  ')

    expect(result.map((venue) => venue.venue_id)).toEqual(['BARCLAYS', 'CHASE'])
  })

  test('returns an empty array when nothing matches', () => {
    expect(filterVenues(VENUES, 'wembley')).toEqual([])
  })

  test('does not mutate the input array', () => {
    const input = [...VENUES]

    const result = filterVenues(input, 'center')

    expect(input).toEqual(VENUES)
    expect(result).not.toBe(input)
  })
})
