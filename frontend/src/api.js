// Talks to the msn Flask API. Set VITE_API_URL in frontend/.env.local
// to point somewhere other than the local dev server (e.g. PythonAnywhere).
const DEFAULT_API_URL = 'http://localhost:8000'

export const API_BASE_URL = (import.meta.env.VITE_API_URL ?? DEFAULT_API_URL).replace(/\/+$/, '')

async function readErrorMessage(response) {
  try {
    const body = await response.json()
    if (body?.message) {
      return body.message
    }
  } catch {
    // The error body was not JSON; fall through to the status code.
  }
  return `Request failed with status ${response.status}`
}

// fetch() rejects with a bare TypeError ("Failed to fetch") when the server
// can't be reached at all. Swap that for a message that says what to check.
// An AbortError is passed through so callers can tell a cancel from a failure.
async function request(url, { signal }) {
  try {
    return await fetch(url, { signal })
  } catch (error) {
    if (error?.name === 'AbortError') {
      throw error
    }
    throw new Error(`Can't reach the API at ${API_BASE_URL}. Is the server running?`, {
      cause: error,
    })
  }
}

// The API answers a list as { [key]: { id: record, ... } }.
async function fetchRecords(path, key, { signal }) {
  const response = await request(`${API_BASE_URL}${path}`, { signal })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }

  const body = await response.json()
  const recordsById = body?.[key]
  if (recordsById === null || typeof recordsById !== 'object') {
    throw new Error(`Unexpected response from ${path}`)
  }
  return Object.values(recordsById)
}

/**
 * Fetch every venue from GET /venues, sorted by name.
 * @param {{ signal?: AbortSignal }} [options]
 * @returns {Promise<Array<{ venue_id: string, name: string, city: string }>>}
 */
export async function fetchVenues({ signal } = {}) {
  const venues = await fetchRecords('/venues', 'Venues', { signal })
  return venues.toSorted((a, b) => a.name.localeCompare(b.name))
}

/**
 * Fetch every team from GET /teams.
 * @param {{ signal?: AbortSignal }} [options]
 * @returns {Promise<Array<{ team_id: string, name: string, league_code: string, venue_id: string }>>}
 */
export async function fetchTeams({ signal } = {}) {
  return fetchRecords('/teams', 'Teams', { signal })
}
