const LEAGUE_OPTIONS = [
  { label: 'All', value: null },
  { label: 'NBA', value: 'NBA' },
  { label: 'MLS', value: 'MLS' },
]

function countLabel(shown, total) {
  const totalLabel = `${total} ${total === 1 ? 'venue' : 'venues'}`
  return shown === total ? totalLabel : `${shown} of ${totalLabel}`
}

function SearchBox({ query, onQueryChange }) {
  return (
    <label className="search">
      <span className="visually-hidden">Search venues</span>
      <svg className="search__icon" viewBox="0 0 20 20" aria-hidden="true">
        <circle cx="9" cy="9" r="6" />
        <path d="m13.5 13.5 4 4" />
      </svg>
      <input
        type="search"
        className="search__input"
        placeholder="Search by venue, city or team"
        value={query}
        onChange={(event) => onQueryChange(event.target.value)}
      />
    </label>
  )
}

function LeagueFilter({ league, onLeagueChange }) {
  return (
    <div className="league-filter" role="group" aria-label="League">
      {LEAGUE_OPTIONS.map(({ label, value }) => (
        <button
          key={label}
          type="button"
          className="league-filter__option"
          aria-pressed={league === value}
          onClick={() => onLeagueChange(value)}
        >
          {label}
        </button>
      ))}
    </div>
  )
}

export default function VenueToolbar({
  query,
  onQueryChange,
  league,
  onLeagueChange,
  shown,
  total,
}) {
  return (
    <div className="toolbar">
      <SearchBox query={query} onQueryChange={onQueryChange} />
      <LeagueFilter league={league} onLeagueChange={onLeagueChange} />
      <p className="toolbar__count" role="status">
        {countLabel(shown, total)}
      </p>
    </div>
  )
}
