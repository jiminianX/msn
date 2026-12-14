import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, test, vi } from 'vitest'
import VenueList from './VenueList'
import { fetchTeams, fetchVenues } from './api'

vi.mock('./api', () => ({ fetchTeams: vi.fn(), fetchVenues: vi.fn() }))

const VENUES = [
  {
    venue_id: 'CHASE',
    name: 'Chase Center',
    city: 'San Francisco',
    state_code: 'CA',
    country_code: 'US',
    capacity: 18064,
    opened_year: 2019,
    indoor: true,
  },
  {
    venue_id: 'MSG',
    name: 'Madison Square Garden',
    city: 'New York',
    state_code: 'NY',
    country_code: 'US',
    capacity: 19812,
    opened_year: 1968,
    indoor: true,
  },
  {
    venue_id: 'BMO',
    name: 'BMO Field',
    city: 'Toronto',
    state_code: 'ON',
    country_code: 'CA',
    capacity: 30000,
    opened_year: 2007,
    indoor: false,
  },
]

const TEAMS = [
  { team_id: 'GSW', name: 'Golden State Warriors', league_code: 'NBA', venue_id: 'CHASE' },
  { team_id: 'NYK', name: 'New York Knicks', league_code: 'NBA', venue_id: 'MSG' },
  { team_id: 'TFC', name: 'Toronto FC', league_code: 'MLS', venue_id: 'BMO' },
]

function chooseLeague(name) {
  fireEvent.click(screen.getByRole('button', { name }))
}

function search(text) {
  fireEvent.change(screen.getByRole('searchbox', { name: /search venues/i }), {
    target: { value: text },
  })
}

beforeEach(() => {
  fetchTeams.mockResolvedValue(TEAMS)
})

afterEach(() => {
  vi.resetAllMocks()
})

describe('VenueList', () => {
  test('shows a loading message while the request is pending', () => {
    fetchVenues.mockReturnValue(new Promise(() => {}))

    render(<VenueList />)

    expect(screen.getByText(/loading venues/i)).toBeInTheDocument()
  })

  test('lists every venue returned by the API', async () => {
    fetchVenues.mockResolvedValue(VENUES)

    render(<VenueList />)

    expect(await screen.findByText('Chase Center')).toBeInTheDocument()
    expect(screen.getByText('Madison Square Garden')).toBeInTheDocument()
    expect(screen.getByText(/New York, NY/)).toBeInTheDocument()
  })

  test('shows how many venues are listed', async () => {
    fetchVenues.mockResolvedValue(VENUES)

    render(<VenueList />)

    expect(await screen.findByText('3 venues')).toBeInTheDocument()
  })

  test('shows the error when the request fails', async () => {
    fetchVenues.mockRejectedValue(new Error('MongoDB is not reachable'))

    render(<VenueList />)

    expect(await screen.findByRole('alert')).toHaveTextContent('MongoDB is not reachable')
  })

  test('says so when the API returns no venues', async () => {
    fetchVenues.mockResolvedValue([])

    render(<VenueList />)

    expect(await screen.findByText(/no venues found/i)).toBeInTheDocument()
  })

  test('typing in the search box filters the cards', async () => {
    fetchVenues.mockResolvedValue(VENUES)
    render(<VenueList />)
    await screen.findByText('Chase Center')

    search('toronto')

    expect(screen.getByText('BMO Field')).toBeInTheDocument()
    expect(screen.queryByText('Chase Center')).not.toBeInTheDocument()
    expect(screen.getByText('1 of 3 venues')).toBeInTheDocument()
  })

  test('shows a no-matches message when the search finds nothing', async () => {
    fetchVenues.mockResolvedValue(VENUES)
    render(<VenueList />)
    await screen.findByText('Chase Center')

    search('wembley')

    expect(screen.getByText(/no venues match “wembley”/i)).toBeInTheDocument()
  })

  test('cards show the roof type, opening year and formatted capacity', async () => {
    fetchVenues.mockResolvedValue(VENUES)
    render(<VenueList />)

    const card = (await screen.findByText('BMO Field')).closest('li')

    expect(within(card).getByText('Outdoor')).toBeInTheDocument()
    expect(within(card).getByText('Opened 2007')).toBeInTheDocument()
    expect(within(card).getByText((30000).toLocaleString())).toBeInTheDocument()
  })
  test('cards show the teams that play there and their league', async () => {
    fetchVenues.mockResolvedValue(VENUES)
    render(<VenueList />)

    const card = (await screen.findByText('Madison Square Garden')).closest('li')

    expect(within(card).getByText('New York Knicks')).toBeInTheDocument()
    expect(within(card).getByText('NBA')).toBeInTheDocument()
  })

  test('searching for a team finds its venue', async () => {
    fetchVenues.mockResolvedValue(VENUES)
    render(<VenueList />)
    await screen.findByText('Chase Center')

    search('knicks')

    expect(screen.getByText('Madison Square Garden')).toBeInTheDocument()
    expect(screen.getByText('1 of 3 venues')).toBeInTheDocument()
  })

  test('the league buttons filter the cards and show which is chosen', async () => {
    fetchVenues.mockResolvedValue(VENUES)
    render(<VenueList />)
    await screen.findByText('Chase Center')
    expect(screen.getByRole('button', { name: 'All' })).toHaveAttribute('aria-pressed', 'true')

    chooseLeague('MLS')

    expect(screen.getByText('BMO Field')).toBeInTheDocument()
    expect(screen.queryByText('Chase Center')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'MLS' })).toHaveAttribute('aria-pressed', 'true')

    chooseLeague('All')

    expect(screen.getByText('3 venues')).toBeInTheDocument()
  })

  test('the no-matches message names the league being filtered', async () => {
    fetchVenues.mockResolvedValue(VENUES)
    render(<VenueList />)
    await screen.findByText('Chase Center')

    chooseLeague('NBA')
    search('toronto')

    expect(screen.getByText('No NBA venues match “toronto”.')).toBeInTheDocument()
  })

  test('shows the error when the teams cannot be loaded', async () => {
    fetchVenues.mockResolvedValue(VENUES)
    fetchTeams.mockRejectedValue(new Error('MongoDB is not reachable'))

    render(<VenueList />)

    expect(await screen.findByRole('alert')).toHaveTextContent('MongoDB is not reachable')
  })
})
