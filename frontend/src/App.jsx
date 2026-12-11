import VenueList from './VenueList'
import './App.css'

function App() {
  return (
    <>
      <header className="site-header">
        <div className="container site-header__inner">
          <span className="logo" aria-hidden="true">
            ◎
          </span>
          <span className="site-header__title">Venue Directory</span>
        </div>
      </header>

      <main className="container">
        <section className="hero">
          <p className="hero__eyebrow">Explore</p>
          <h1 className="hero__title">Pro Sports Venue Directory</h1>
          <p className="hero__subtitle">
            Arenas and stadiums across the NBA and MLS, with location, capacity and opening year.
          </p>
        </section>

        <VenueList />
      </main>
    </>
  )
}

export default App
