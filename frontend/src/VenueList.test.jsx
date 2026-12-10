import { render, screen } from '@testing-library/react'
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
    capacity: 18064,
  },
  {
    venue_id: 'MSG',
    name: 'Madison Square Garden',
    city: 'New York',
    state_code: 'NY',
    capacity: 19812,
  },
]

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
})
