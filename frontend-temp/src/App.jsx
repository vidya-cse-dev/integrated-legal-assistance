
import { useState } from 'react'
import './App.css'

function App() {
  const [searchQuery, setSearchQuery] = useState('')

  const handleSearch = (event) => {
    event.preventDefault()
    if (searchQuery.trim()) {
      alert(`Case search for "${searchQuery}" will be connected to the backend.`)
    }
  }

  return (
    <div className="court-app">
      <div className="top-bar">
        <span>INTEGRATED LEGAL ASSISTANCE & CASE ANALYTICS</span>
        <span>Digital Access to Justice</span>
      </div>

      <header className="main-header">
        <a className="brand" href="#home">
          <div className="brand-emblem" aria-hidden="true">⚖</div>
          <div>
            <h1>NyayaSetu</h1>
            <p>COURT & LEGAL ASSISTANCE PORTAL</p>
          </div>
        </a>

        <nav className="main-nav" aria-label="Main navigation">
          <a href="#home">Home</a>
          <a href="#cases">Case Search</a>
          <a href="#services">Legal Services</a>
          <a href="#about">About</a>
        </nav>

        <a className="login-button" href="#login">Sign In ↗</a>
      </header>

      <main>
        <section className="hero-section" id="home">
          <div className="hero-content">
            <div className="eyebrow">
              <span className="status-dot" />
              YOUR DIGITAL GATEWAY TO JUSTICE
            </div>

            <h2>
              Justice begins with
              <span> access.</span>
            </h2>

            <p className="hero-description">
              A unified platform to explore court information, track cases,
              access legal assistance, and stay informed throughout your
              legal journey.
            </p>

            <div className="hero-actions">
              <a className="primary-button" href="#cases">
                Explore Case Services <span>→</span>
              </a>
              <a className="secondary-button" href="#services">
                Find Legal Assistance
              </a>
            </div>

            <div className="hero-note">
              <span>✓</span> Designed for accessible, transparent legal services
            </div>
          </div>

          <div className="hero-visual" aria-label="Court building illustration">
            <div className="visual-orbit orbit-one" />
            <div className="visual-orbit orbit-two" />
            <div className="court-illustration">
              <div className="court-roof" />
              <div className="court-upper">
                <div /><div /><div /><div /><div />
              </div>
              <div className="court-steps" />
              <div className="court-base" />
            </div>
            <div className="visual-caption">
              <span className="caption-icon">⚖</span>
              <div>
                <strong>Justice for Everyone</strong>
                <p>Information · Access · Transparency</p>
              </div>
            </div>
            <div className="decorative-seal">JUSTICE<br />FOR ALL</div>
          </div>
        </section>

        <section className="quick-access" id="services">
          <div className="section-heading">
            <div>
              <span className="section-kicker">HOW CAN WE HELP?</span>
              <h2>Access court services</h2>
            </div>
            <p>Choose a service to get started.</p>
          </div>

          <div className="service-grid">
            <a className="service-card" href="#cases">
              <span className="service-icon blue-icon">⌕</span>
              <span className="service-arrow">↗</span>
              <h3>Case Search</h3>
              <p>Search for cases and access case-related information.</p>
              <span className="card-link">Search cases →</span>
            </a>

            <a className="service-card" href="#hearings">
              <span className="service-icon gold-icon">▦</span>
              <span className="service-arrow">↗</span>
              <h3>Hearing Schedule</h3>
              <p>Stay informed about hearing dates and court schedules.</p>
              <span className="card-link">View schedules →</span>
            </a>

            <a className="service-card" href="#legal-aid">
              <span className="service-icon green-icon">⚖</span>
              <span className="service-arrow">↗</span>
              <h3>Legal Assistance</h3>
              <p>Explore legal support and assistance resources.</p>
              <span className="card-link">Explore assistance →</span>
            </a>

            <a className="service-card" href="#court-access">
              <span className="service-icon purple-icon">▤</span>
              <span className="service-arrow">↗</span>
              <h3>Court Access</h3>
              <p>Submit a request to register a court on the platform.</p>
              <span className="card-link">Request access →</span>
            </a>
          </div>
        </section>

        <section className="case-search-section" id="cases">
          <div>
            <span className="section-kicker">QUICK LOOKUP</span>
            <h2>Looking for a case?</h2>
            <p>Enter a case number or other available reference.</p>
          </div>
          <form className="case-search-form" onSubmit={handleSearch}>
            <label className="sr-only" htmlFor="case-search">
              Case number or reference
            </label>
            <span aria-hidden="true">⌕</span>
            <input
              id="case-search"
              type="search"
              placeholder="Enter case number or reference..."
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
            />
            <button type="submit">Search cases →</button>
          </form>
          <p className="search-disclaimer">
            Case search will display results once connected to the case database.
          </p>
        </section>

        <section className="trust-section" id="about">
          <div>
            <span className="trust-symbol">◎</span>
            <div>
              <h3>Accessible</h3>
              <p>Legal information in one place.</p>
            </div>
          </div>
          <div>
            <span className="trust-symbol">◇</span>
            <div>
              <h3>Transparent</h3>
              <p>Clear access to available case information.</p>
            </div>
          </div>
          <div>
            <span className="trust-symbol">✳</span>
            <div>
              <h3>Connected</h3>
              <p>Designed for citizens, lawyers, and courts.</p>
            </div>
          </div>
        </section>
      </main>

      <footer className="main-footer">
        <a className="footer-brand" href="#home">⚖ NyayaSetu</a>
        <p>Integrated Legal Assistance & Case Analytics Application</p>
        <span>Academic project · Information subject to verification</span>
      </footer>
    </div>
  )
}

export default App
