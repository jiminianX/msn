import { useEffect, useState } from 'react'
import { fetchVenues } from './api'
import { filterVenues } from './filterVenues'
import VenueCard, { VenueCardSkeleton } from './VenueCard'

const INITIAL_STATE = { status: 'loading', venues: [], error: null }
const SKELETON_COUNT = 6
const SKELETON_KEYS = Array.from({ length: SKELETON_COUNT }, (_, index) => index)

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

function pluralize(count, word) {
  return `${count} ${word}${count === 1 ? '' : 's'}`
}

function countLabel(shown, total) {
  return shown === total ? pluralize(total, 'venue') : `${shown} of ${pluralize(total, 'venue')}`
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

function SearchBar({ query, onQueryChange, shown, total }) {
  return (
    <div className="toolbar">
      <label className="search">
        <span className="visually-hidden">Search venues</span>
        <svg className="search__icon" viewBox="0 0 20 20" aria-hidden="true">
          <circle cx="9" cy="9" r="6" />
          <path d="m13.5 13.5 4 4" />
        </svg>
        <input
          type="search"
          className="search__input"
          placeholder="Search by venue or city"
          value={query}
          onChange={(event) => onQueryChange(event.target.value)}
        />
      </label>
      <p className="toolbar__count">{countLabel(shown, total)}</p>
    </div>
  )
}

export default function VenueList() {
  const { status, venues, error } = useVenues()
  const [query, setQuery] = useState('')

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

  const visibleVenues = filterVenues(venues, query)

  return (
    <section>
      <SearchBar
        query={query}
        onQueryChange={setQuery}
        shown={visibleVenues.length}
        total={venues.length}
      />
      {visibleVenues.length === 0 ? (
        <p className="empty-state">No venues match “{query.trim()}”.</p>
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
