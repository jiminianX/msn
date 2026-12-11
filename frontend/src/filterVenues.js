// Case-insensitive match of the query against each venue's name and city.
// Always returns a new array and never changes the one it is given.
/**
 * @template {{ name?: string, city?: string }} Venue
 * @param {readonly Venue[]} venues
 * @param {string} query
 * @returns {Venue[]}
 */
export function filterVenues(venues, query) {
  const needle = query.trim().toLocaleLowerCase()
  if (needle === '') {
    return [...venues]
  }
  return venues.filter((venue) =>
    [venue.name, venue.city].some((field) => field?.toLocaleLowerCase().includes(needle)),
  )
}
