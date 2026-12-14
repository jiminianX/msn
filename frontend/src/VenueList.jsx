import { useEffect, useState } from 'react'
import { fetchTeams, fetchVenues } from './api'
import { filterVenues } from './filterVenues'
import VenueCard, { VenueCardSkeleton } from './VenueCard'
import { attachTeams } from './venueTeams'
import VenueToolbar from './VenueToolbar'

const INITIAL_STATE = { status: 'loading', venues: [], error: null }
const SKELETON_COUNT = 6
const SKELETON_KEYS = Array.from({ length: SKELETON_COUNT }, (_, index) => index)

function useVenues() {
  const [state, setState] = useState(INITIAL_STATE)

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    Promise.all([fetchVenues({ signal }), fetchTeams({ signal })])
      .then(([venues, teams]) =>
        setState({ status: 'success', venues: attachTeams(venues, teams), error: null }),
      )
      .catch((error) => {
        if (signal.aborted) {
          return
        }
        setState({ status: 'error', venues: [], error: error.message })
      })

    return () => controller.abort()
  }, [])

  return state
}

function LoadingState() {
  return (
    <section aria-busy="true">
      <p className="status-text">Loading venues…</p>
      <ul className="venue-grid">
        {SKELETON_KEYS.map((key) => (
          <VenueCardSkeleton key={key} />
        ))}
      </ul>
    </section>
  )
}

function noMatchesMessage(query, league) {
  const venues = league ? `${league} venues` : 'venues'
  return query.trim() ? `No ${venues} match “${query.trim()}”.` : `No ${venues} found.`
}

export default function VenueList() {
  const { status, venues, error } = useVenues()
  const [query, setQuery] = useState('')
  const [league, setLeague] = useState(null)

  if (status === 'loading') {
    return <LoadingState />
  }
  if (status === 'error') {
    return (
      <div role="alert" className="callout callout--error">
        <strong>Could not load venues.</strong> {error}
      </div>
    )
  }
  if (venues.length === 0) {
    return <p className="empty-state">No venues found.</p>
  }

  const visibleVenues = filterVenues(venues, { query, league })

  return (
    <section>
      <VenueToolbar
        query={query}
        onQueryChange={setQuery}
        league={league}
        onLeagueChange={setLeague}
        shown={visibleVenues.length}
        total={venues.length}
      />
      {visibleVenues.length === 0 ? (
        <p className="empty-state">{noMatchesMessage(query, league)}</p>
      ) : (
        <ul className="venue-grid">
          {visibleVenues.map((venue) => (
            <VenueCard key={venue.venue_id} venue={venue} />
          ))}
        </ul>
      )}
    </section>
  )
}
