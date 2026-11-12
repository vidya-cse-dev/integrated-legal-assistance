
import { useEffect, useState } from 'react'
import './Lawyers.css'
import { cleanDisplayText } from '../displayText'

import { API_BASE } from './apiBase.js'
import {
  filterLawyerDirectory,
  LAWYER_BUDGET_FILTERS,
  LAWYER_EXPERIENCE_FILTERS,
} from './lawyerDirectoryFilters.js'
const avatarColors = ['blue', 'green', 'orange', 'pink', 'teal', 'purple']

function Lawyers() {
  const [lawyers, setLawyers] = useState([])
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [search, setSearch] = useState('')
  const [specialization, setSpecialization] = useState('')
  const [location, setLocation] = useState('')
  const [budget, setBudget] = useState('')
  const [experience, setExperience] = useState('')
  const [language, setLanguage] = useState('')
  const [availability, setAvailability] = useState('')
  const [selectedLawyer, setSelectedLawyer] = useState(null)

  useEffect(() => {
    let active = true
    fetch(`${API_BASE}/api/v1/lawyers/directory`)
      .then(async (response) => {
        const body = await response.json().catch(() => null)
        if (!response.ok) {
          throw new Error(cleanDisplayText(body?.detail) || 'Unable to load the lawyer directory.')
        }
        return body
      })
      .then((body) => {
        if (!active) return
        if (!Array.isArray(body?.lawyers)) {
          throw new Error('The lawyer directory returned invalid profiles.')
        }
        const directoryLawyers = body.lawyers.map((lawyer, index) => ({
          ...lawyer,
          consultationFee: lawyer.consultation_fee,
          initials: lawyer.name.split(/\s+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase(),
          color: avatarColors[index % avatarColors.length],
        }))
        setLawyers(directoryLawyers)
        const selectedId = new URLSearchParams(window.location.search).get('lawyer_id')
        const selected = directoryLawyers.find((lawyer) => (
          String(lawyer.id) === selectedId
        ))
        if (selected) setSelectedLawyer(selected)
      })
      .catch((failure) => {
        if (active) setLoadError(failure.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const categories = [...new Set(lawyers.map((lawyer) => lawyer.specialization).filter(Boolean))]
  const locations = [...new Set(lawyers.map((lawyer) => lawyer.location).filter(Boolean))]
  const languages = [...new Set(lawyers.flatMap((lawyer) => (
    String(lawyer.languages || '')
      .split(/[,;/|]/)
      .map((value) => value.trim())
      .filter(Boolean)
  )))]
  const availabilities = [...new Set(lawyers.map((lawyer) => lawyer.availability).filter(Boolean))]
  const filteredLawyers = filterLawyerDirectory(lawyers, {
    search,
    specialization,
    city: location,
    budget,
    experience,
    language,
    availability,
  })

  function clearFilters() {
    setSearch('')
    setSpecialization('')
    setLocation('')
    setBudget('')
    setExperience('')
    setLanguage('')
    setAvailability('')
  }

  function requestConsultation(lawyer) {
    sessionStorage.setItem('selectedLawyer', JSON.stringify(lawyer))
    window.location.assign('/consultation.html')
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
                <option value="">All Categories</option>
                {categories.map((category) => <option key={category}>{category}</option>)}
              </select>
            </label>

            <label>
              Location
              <select
                value={location}
                onChange={(event) => setLocation(event.target.value)}
              >
                <option value="">All Locations</option>
                {locations.map((city) => <option key={city}>{city}</option>)}
              </select>
            </label>

            <label>
              Consultation Budget
              <select
                value={budget}
                onChange={(event) => setBudget(event.target.value)}
              >
                <option value="">Any Budget</option>
                {LAWYER_BUDGET_FILTERS.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>

            <label>
              Experience
              <select value={experience} onChange={(event) => setExperience(event.target.value)}>
                <option value="">Any Experience</option>
                {LAWYER_EXPERIENCE_FILTERS.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>

            <label>
              Language
              <select value={language} onChange={(event) => setLanguage(event.target.value)}>
                <option value="">Any Language</option>
                {languages.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>

            <label>
              Availability
              <select value={availability} onChange={(event) => setAvailability(event.target.value)}>
                <option value="">Any Availability</option>
                {availabilities.map((value) => <option key={value} value={value}>{value}</option>)}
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

          {loading ? (
            <p className="lawyer-directory-status" role="status">Loading lawyer profiles...</p>
          ) : loadError ? (
            <p className="lawyer-directory-status lawyer-directory-error" role="alert">{cleanDisplayText(loadError)}</p>
          ) : filteredLawyers.length > 0 ? (
            <div className="lawyer-grid">
              {filteredLawyers.map((lawyer) => (
                <article className="lawyer-card" key={lawyer.id}>
                  <div className="lawyer-card-top">
                    <div className={`lawyer-avatar ${lawyer.color}`}>
                      {lawyer.photo_url ? (
                        <img
                          src={`${API_BASE}${lawyer.photo_url}`}
                          alt={`${lawyer.name} profile`}
                          onError={(event) => { event.currentTarget.hidden = true }}
                        />
                      ) : lawyer.initials}
                    </div>
                  </div>

                  <h3>{lawyer.name}</h3>
                  {lawyer.lawyer_id && (
                    <span className="lawyer-source-id">{lawyer.lawyer_id}</span>
                  )}
                  {lawyer.is_sample_data && (
                    <span className="lawyer-sample-badge">Imported profile · not verified</span>
                  )}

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

                  {lawyer.availability && (
                    <div className="lawyer-detail">
                      <span aria-hidden="true">•</span>
                      {lawyer.availability}
                    </div>
                  )}

                  {lawyer.consultationFee != null && (
                    <div className="lawyer-detail lawyer-fee">
                      <span aria-hidden="true">₹</span>
                      <strong>₹{Number(lawyer.consultationFee).toLocaleString('en-IN')}</strong>
                      <span className="fee-caption">consultation fee</span>
                    </div>
                  )}

                  <p className="lawyer-description">
                    {cleanDisplayText(lawyer.description)}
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
          Confirm credentials and terms before engaging legal services.
        </small>
        {lawyers.some((lawyer) => lawyer.photo_attribution) && (
          <small className="generated-photo-attribution">
            AI-generated demo portraits do not identify the listed lawyers.
            {' '}Photo by{' '}
            <a href="https://generated.photos" target="_blank" rel="noreferrer">
              Generated Photos
            </a>.
          </small>
        )}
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
              {selectedLawyer.photo_url ? (
                <img
                  src={`${API_BASE}${selectedLawyer.photo_url}`}
                  alt={`${selectedLawyer.name} profile`}
                  onError={(event) => { event.currentTarget.hidden = true }}
                />
              ) : selectedLawyer.initials}
            </div>


            <h2 id="profile-title">{selectedLawyer.name}</h2>
            {selectedLawyer.photo_attribution && (
              <p className="lawyer-photo-attribution" role="note">
                AI-generated demo portrait, not a photo of this lawyer. Photo by{' '}
                <a href="https://generated.photos" target="_blank" rel="noreferrer">
                  Generated Photos
                </a>.
              </p>
            )}
            {selectedLawyer.lawyer_id && (
              <p><strong>Profile ID:</strong> {selectedLawyer.lawyer_id}</p>
            )}
            {selectedLawyer.is_sample_data && (
              <p className="lawyer-sample-notice" role="note">
                This profile is not independently verified as an advocate.
              </p>
            )}

            <p className="lawyer-specialty">
              {selectedLawyer.specialization}
            </p>

            <p>{cleanDisplayText(selectedLawyer.description)}</p>

            <p>
              <strong>Experience:</strong> {selectedLawyer.experience} years
            </p>

            <p>
              <strong>Location:</strong> {selectedLawyer.location}
            </p>

            <p>
              <strong>Languages:</strong> {selectedLawyer.languages}
            </p>

            {selectedLawyer.availability && (
              <p><strong>Availability:</strong> {selectedLawyer.availability}</p>
            )}

            {selectedLawyer.consultationFee != null && (
              <p className="modal-fee">
                <strong>Consultation fee:</strong>{' '}
                ₹{Number(selectedLawyer.consultationFee).toLocaleString('en-IN')}
              </p>
            )}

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
