export default function VenueCard({ venue }) {
  return (
    <li className="venue-card">
      <div className="venue-card__header">
        <h2 className="venue-card__name">{venue.name}</h2>
        <p className="venue-card__location">
          {venue.city}, {venue.state_code} · {venue.country_code}
        </p>
      </div>

      {venue.teams.length > 0 && (
        <ul className="venue-card__teams" aria-label="Teams">
          {venue.teams.map((team) => (
            <li key={team.team_id} className="venue-card__team">
              <span>{team.name}</span>
              <span className="venue-card__league">{team.league_code}</span>
            </li>
          ))}
        </ul>
      )}

      <div className="venue-card__badges">
        <span className={`badge ${venue.indoor ? 'badge--indoor' : 'badge--outdoor'}`}>
          {venue.indoor ? 'Indoor' : 'Outdoor'}
        </span>
        <span className="badge">Opened {venue.opened_year}</span>
      </div>

      <p className="venue-card__capacity">
        <span className="venue-card__capacity-value">{venue.capacity.toLocaleString()}</span>
        <span className="venue-card__capacity-label">seats</span>
      </p>
    </li>
  )
}

export function VenueCardSkeleton() {
  return (
    <li className="venue-card venue-card--skeleton" aria-hidden="true">
      <span className="skeleton skeleton--title" />
      <span className="skeleton skeleton--line" />
      <span className="skeleton skeleton--badges" />
      <span className="skeleton skeleton--number" />
    </li>
  )
}
