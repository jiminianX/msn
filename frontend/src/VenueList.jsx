import { useEffect, useState } from 'react'
import { fetchVenues } from './api'

const INITIAL_STATE = { status: 'loading', venues: [], error: null }

function useVenues() {
  const [state, setState] = useState(INITIAL_STATE)

  useEffect(() => {
    const controller = new AbortController()

    fetchVenues({ signal: controller.signal })
      .then((venues) => setState({ status: 'success', venues, error: null }))
      .catch((error) => {
        if (controller.signal.aborted) {
          return
        }
        setState({ status: 'error', venues: [], error: error.message })
      })

    return () => controller.abort()
  }, [])

  return state
}

function VenueCard({ venue }) {
  return (
    <li className="venue-card">
      <h2>{venue.name}</h2>
      <p>
        {venue.city}, {venue.state_code}
      </p>
      <p>Capacity: {venue.capacity.toLocaleString()}</p>
    </li>
  )
}

export default function VenueList() {
  const { status, venues, error } = useVenues()

  if (status === 'loading') {
    return <p>Loading venues…</p>
  }
  if (status === 'error') {
    return (
      <p role="alert" className="error">
        Could not load venues: {error}
      </p>
    )
  }
  if (venues.length === 0) {
    return <p>No venues found.</p>
  }

  return (
    <ul className="venue-list">
      {venues.map((venue) => (
        <VenueCard key={venue.venue_id} venue={venue} />
      ))}
    </ul>
  )
}
