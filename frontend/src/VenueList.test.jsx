import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, test, vi } from 'vitest'
import VenueList from './VenueList'
import { fetchVenues } from './api'

vi.mock('./api', () => ({ fetchVenues: vi.fn() }))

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

function search(text) {
  fireEvent.change(screen.getByRole('searchbox', { name: /search venues/i }), {
    target: { value: text },
  })
}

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
})
