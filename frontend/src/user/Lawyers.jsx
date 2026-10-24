
import { useState } from 'react'
import './Lawyers.css'

const sampleLawyers = [
  {
    id: 1,
    name: 'Ananya Sharma',
    initials: 'AS',
    specialization: 'Family Law',
    experience: 8,
    location: 'Bengaluru',
    languages: 'English, Kannada, Hindi',
    consultationFee: 400,
    color: 'blue',
    description:
      'Family disputes, divorce proceedings and maintenance matters.',
  },
  {
    id: 2,
    name: 'Rahul Mehta',
    initials: 'RM',
    specialization: 'Property Law',
    experience: 10,
    location: 'Bengaluru',
    languages: 'English, Hindi',
    consultationFee: 800,
    color: 'purple',
    description:
      'Property disputes, rental agreements and documentation.',
  },
  {
    id: 3,
    name: 'Priya Nair',
    initials: 'PN',
    specialization: 'Consumer Rights',
    experience: 6,
    location: 'Mysuru',
    languages: 'English, Kannada, Malayalam',
    consultationFee: 600,
    color: 'green',
    description:
      'Consumer complaints, refunds and service-related disputes.',
  },
  {
    id: 4,
    name: 'Arjun Rao',
    initials: 'AR',
    specialization: 'Cyber Law',
    experience: 7,
    location: 'Bengaluru',
    languages: 'English, Kannada',
    consultationFee: 1000,
    color: 'orange',
    description:
      'Online fraud, digital privacy and cybercrime-related matters.',
  },
  {
    id: 5,
    name: 'Sneha Reddy',
    initials: 'SR',
    specialization: 'Employment Law',
    experience: 5,
    location: 'Hyderabad',
    languages: 'English, Telugu, Hindi',
    consultationFee: 1200,
    color: 'pink',
    description:
      'Workplace disputes, employment agreements and labour matters.',
  },
  {
    id: 6,
    name: 'Kiran Kumar',
    initials: 'KK',
    specialization: 'Criminal Law',
    experience: 12,
    location: 'Bengaluru',
    languages: 'English, Kannada, Hindi',
    consultationFee: 1800,
    color: 'teal',
    description:
      'Criminal proceedings, legal representation and case guidance.',
  },
]

const budgetOptions = [
  'Any Budget',
  'Under ₹500',
  '₹500–₹1,000',
  '₹1,000–₹2,000',
]

function Lawyers() {
  const [search, setSearch] = useState('')
  const [specialization, setSpecialization] = useState('All Categories')
  const [location, setLocation] = useState('All Locations')
  const [budget, setBudget] = useState('Any Budget')
  const [selectedLawyer, setSelectedLawyer] = useState(null)

  const filteredLawyers = sampleLawyers.filter((lawyer) => {
    const searchText = search.toLowerCase().trim()

    const matchesSearch =
      lawyer.name.toLowerCase().includes(searchText) ||
      lawyer.specialization.toLowerCase().includes(searchText) ||
      lawyer.location.toLowerCase().includes(searchText)

    const matchesSpecialization =
      specialization === 'All Categories' ||
      lawyer.specialization === specialization

    const matchesLocation =
      location === 'All Locations' || lawyer.location === location

    const matchesBudget =
      budget === 'Any Budget' ||
      (budget === 'Under ₹500' && lawyer.consultationFee < 500) ||
      (budget === '₹500–₹1,000' &&
        lawyer.consultationFee >= 500 &&
        lawyer.consultationFee <= 1000) ||
      (budget === '₹1,000–₹2,000' &&
        lawyer.consultationFee > 1000 &&
        lawyer.consultationFee <= 2000)

    return (
      matchesSearch &&
      matchesSpecialization &&
      matchesLocation &&
      matchesBudget
    )
  })

  function clearFilters() {
    setSearch('')
    setSpecialization('All Categories')
    setLocation('All Locations')
    setBudget('Any Budget')
  }

  function requestConsultation(lawyer) {
    sessionStorage.setItem('selectedLawyer', JSON.stringify(lawyer))
    window.location.href = '/consultation.html'
  }

  return (
    <div className="lawyers-page">
      <header className="lawyers-nav">
        <a className="lawyers-brand" href="/">
          NyayaMarga
        </a>

        <nav>
          <a
            href={
              sessionStorage.getItem('access_token')
                ? '/dashboard.html'
                : '/'
            }
          >
            Home
          </a>
          <a href="/legal-query.html">Legal Assistance</a>
          <a className="nav-current" href="/lawyers.html">
            Find a Lawyer
          </a>
        </nav>

        <a className="lawyers-nav-button" href="/consultation.html">
          Consultation
        </a>
      </header>

      <main>
        <section className="lawyers-hero">
          <span className="lawyers-eyebrow">
            YOUR LEGAL SUPPORT NETWORK
          </span>

          <h1>Find the right lawyer for you</h1>

          <p>
            Explore legal professionals by specialization and location
            to find support for your legal needs.
          </p>

          <div className="lawyer-search">
            <span aria-hidden="true">⌕</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search lawyer name, specialization or city..."
              aria-label="Search lawyers"
            />
          </div>
        </section>

        <section className="lawyers-content">
          <div className="lawyers-title-row">
            <div>
              <h2>Explore Lawyers</h2>
              <p>
                Find a professional whose experience matches your needs.
              </p>
            </div>

            <span className="lawyer-count">
              {filteredLawyers.length}{' '}
              {filteredLawyers.length === 1 ? 'lawyer' : 'lawyers'} found
            </span>
          </div>

          <div className="lawyer-filters">
            <label>
              Specialization
              <select
                value={specialization}
                onChange={(event) => setSpecialization(event.target.value)}
              >
                <option>All Categories</option>
                <option>Family Law</option>
                <option>Property Law</option>
                <option>Consumer Rights</option>
                <option>Cyber Law</option>
                <option>Employment Law</option>
                <option>Criminal Law</option>
              </select>
            </label>

            <label>
              Location
              <select
                value={location}
                onChange={(event) => setLocation(event.target.value)}
              >
                <option>All Locations</option>
                <option>Bengaluru</option>
                <option>Mysuru</option>
                <option>Hyderabad</option>
              </select>
            </label>

            <label>
              Consultation Budget
              <select
                value={budget}
                onChange={(event) => setBudget(event.target.value)}
              >
                {budgetOptions.map((option) => (
                  <option key={option}>{option}</option>
                ))}
              </select>
            </label>

            <button
              type="button"
              className="clear-filters"
              onClick={clearFilters}
            >
              Clear filters
            </button>
          </div>

          {filteredLawyers.length > 0 ? (
            <div className="lawyer-grid">
              {filteredLawyers.map((lawyer) => (
                <article className="lawyer-card" key={lawyer.id}>
                  <div className="lawyer-card-top">
                    <div className={`lawyer-avatar ${lawyer.color}`}>
                      {lawyer.initials}
                    </div>
                  </div>

                  <h3>{lawyer.name}</h3>

                  <span className="lawyer-specialty">
                    {lawyer.specialization}
                  </span>

                  <div className="lawyer-detail">
                    <span aria-hidden="true">▤</span>
                    {lawyer.experience} years of experience
                  </div>

                  <div className="lawyer-detail">
                    <span aria-hidden="true">⌖</span>
                    {lawyer.location}
                  </div>

                  <div className="lawyer-detail lawyer-fee">
                    <span aria-hidden="true">₹</span>
                    <strong>₹{lawyer.consultationFee.toLocaleString('en-IN')}</strong>
                    <span className="fee-caption">consultation fee</span>
                  </div>

                  <p className="lawyer-description">
                    {lawyer.description}
                  </p>

                  <div className="lawyer-card-actions">
                    <button
                      type="button"
                      className="profile-button"
                      onClick={() => setSelectedLawyer(lawyer)}
                    >
                      View Profile
                    </button>

                    <button
                      type="button"
                      className="consult-button"
                      onClick={() => requestConsultation(lawyer)}
                    >
                      Request Consultation
                    </button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="no-lawyers">
              <div aria-hidden="true">⌕</div>
              <h3>No matching lawyers found</h3>
              <p>
                Try another search term or choose a different budget.
              </p>
              <button
                type="button"
                className="profile-button"
                onClick={clearFilters}
              >
                Show all lawyers
              </button>
            </div>
          )}
        </section>
      </main>

      <footer className="lawyers-footer">
        <strong>NyayaMarga</strong>
        <p>Making legal information easier to access.</p>
        <small>
          Academic project prototype. The profiles and consultation fees
          shown are fictional examples and do not represent verified
          legal professionals or actual fees.
        </small>
      </footer>

      {selectedLawyer && (
        <div
          className="lawyer-modal-backdrop"
          onClick={() => setSelectedLawyer(null)}
        >
          <section
            className="lawyer-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="profile-title"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              type="button"
              className="modal-close"
              onClick={() => setSelectedLawyer(null)}
              aria-label="Close profile"
            >
              ×
            </button>

            <div
              className={`lawyer-avatar modal-avatar ${selectedLawyer.color}`}
            >
              {selectedLawyer.initials}
            </div>

           
            <h2 id="profile-title">{selectedLawyer.name}</h2>

            <p className="lawyer-specialty">
              {selectedLawyer.specialization}
            </p>

            <p>{selectedLawyer.description}</p>

            <p>
              <strong>Experience:</strong> {selectedLawyer.experience} years
            </p>

            <p>
              <strong>Location:</strong> {selectedLawyer.location}
            </p>

            <p>
              <strong>Languages:</strong> {selectedLawyer.languages}
            </p>

            <p className="modal-fee">
              <strong>Consultation fee:</strong>{' '}
              ₹{selectedLawyer.consultationFee.toLocaleString('en-IN')}
            </p>

            <button
              type="button"
              className="consult-button modal-consult"
              onClick={() => requestConsultation(selectedLawyer)}
            >
              Request Consultation
            </button>
          </section>
        </div>
      )}
    </div>
  )
}

export default Lawyers
