// Talks to the msn Flask API. Set VITE_API_URL in frontend/.env.local
// to point somewhere other than the local dev server (e.g. PythonAnywhere).
const DEFAULT_API_URL = 'http://localhost:8000'
const VENUES_KEY = 'Venues'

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

export async function fetchVenues({ signal } = {}) {
  const response = await fetch(`${API_BASE_URL}/venues`, { signal })
  if (!response.ok) {
    throw new Error(await readErrorMessage(response))
  }

  const body = await response.json()
  const venuesById = body?.[VENUES_KEY]
  if (venuesById === null || typeof venuesById !== 'object') {
    throw new Error('Unexpected response from /venues')
  }

  return Object.values(venuesById).toSorted((a, b) => a.name.localeCompare(b.name))
}
