import { afterEach, describe, expect, test, vi } from 'vitest'
import { API_BASE_URL, fetchTeams, fetchVenues } from './api'

const VENUES_BODY = {
  Venues: {
    MSG: { venue_id: 'MSG', name: 'Madison Square Garden', city: 'New York' },
    CHASE: { venue_id: 'CHASE', name: 'Chase Center', city: 'San Francisco' },
  },
}

function mockFetch(response) {
  const fetchMock = vi.fn().mockResolvedValue(response)
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('fetchVenues', () => {
  test('requests /venues from the API base URL', async () => {
    const fetchMock = mockFetch({ ok: true, json: async () => VENUES_BODY })

    await fetchVenues()

    expect(fetchMock).toHaveBeenCalledWith(`${API_BASE_URL}/venues`, expect.anything())
  })

  test('returns the venues as an array sorted by name', async () => {
    mockFetch({ ok: true, json: async () => VENUES_BODY })

    const venues = await fetchVenues()

    expect(venues.map((venue) => venue.venue_id)).toEqual(['CHASE', 'MSG'])
  })

  test('throws the server message when the response is not ok', async () => {
    mockFetch({
      ok: false,
      status: 503,
      json: async () => ({ message: 'MongoDB is not reachable' }),
    })

    await expect(fetchVenues()).rejects.toThrow('MongoDB is not reachable')
  })

  test('throws a status message when the error body is not JSON', async () => {
    mockFetch({
      ok: false,
      status: 500,
      json: async () => {
        throw new SyntaxError('bad json')
      },
    })

    await expect(fetchVenues()).rejects.toThrow('500')
  })

  test('explains that the API is unreachable when the network request fails', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await expect(fetchVenues()).rejects.toThrow(`Can't reach the API at ${API_BASE_URL}`)
  })

  test('lets an aborted request reject with its AbortError', async () => {
    const abortError = new DOMException('Aborted', 'AbortError')
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(abortError))

    await expect(fetchVenues()).rejects.toBe(abortError)
  })

  test('throws when the body has no Venues object', async () => {
    mockFetch({ ok: true, json: async () => ({ unexpected: true }) })

    await expect(fetchVenues()).rejects.toThrow('Unexpected response')
  })
})

describe('fetchTeams', () => {
  test('requests /teams and returns the teams as an array', async () => {
    const knicks = { team_id: 'NYK', name: 'New York Knicks' }
    const fetchMock = mockFetch({ ok: true, json: async () => ({ Teams: { NYK: knicks } }) })

    const teams = await fetchTeams()

    expect(fetchMock).toHaveBeenCalledWith(`${API_BASE_URL}/teams`, expect.anything())
    expect(teams).toEqual([knicks])
  })

  test('throws when the body has no Teams object', async () => {
    mockFetch({ ok: true, json: async () => ({ unexpected: true }) })

    await expect(fetchTeams()).rejects.toThrow('Unexpected response from /teams')
  })
})
