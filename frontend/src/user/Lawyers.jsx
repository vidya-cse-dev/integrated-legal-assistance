
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import './Lawyers.css'
import { cleanDisplayText } from '../displayText'

import { API_BASE } from './apiBase.js'
import PublicPageNavbar from '../components/PublicPageNavbar'
import {
  filterLawyerDirectory,
  LAWYER_BUDGET_FILTERS,
  LAWYER_EXPERIENCE_FILTERS,
} from './lawyerDirectoryFilters.js'
import { rankLawyerProfiles } from './lawyerRanking.js'
const avatarColors = ['blue', 'green', 'orange', 'pink', 'teal', 'purple']

function Lawyers() {
  const { t } = useTranslation()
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
  const [rankingEnabled, setRankingEnabled] = useState(false)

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
  const rankedLawyers = rankingEnabled
    ? rankLawyerProfiles(filteredLawyers)
    : []

  function clearFilters() {
    setSearch('')
    setSpecialization('')
    setLocation('')
    setBudget('')
    setExperience('')
    setLanguage('')
    setAvailability('')
    setRankingEnabled(false)
  }

  function requestConsultation(lawyer) {
    if (lawyer.is_sample_data) return
    sessionStorage.setItem('selectedLawyer', JSON.stringify(lawyer))
    window.location.assign('/consultation.html')
  }

  return (
    <div className="lawyers-page">
      <PublicPageNavbar activePage="lawyers" />

      <main>
        <section className="lawyers-hero">
          <span className="lawyers-eyebrow">
            {t('directory.eyebrow')}
          </span>

          <h1>{t('directory.title')}</h1>

          <p>{t('directory.description')}</p>

          <div className="lawyer-search">
            <span aria-hidden="true">⌕</span>
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={t('directory.searchPlaceholder')}
              aria-label={t('directory.search')}
            />
          </div>
        </section>

        <section className="lawyers-content">
          <div className="lawyers-title-row">
            <div>
              <h2>{t('directory.exploreTitle')}</h2>
              <p>{t('directory.exploreDescription')}</p>
            </div>

            <span className="lawyer-count">
              {t(filteredLawyers.length === 1 ? 'directory.oneLawyerFound' : 'directory.lawyersFound', {
                count: filteredLawyers.length,
              })}
            </span>
          </div>

          <div className="lawyer-filters">
            <label>
              {t('directory.specialization')}
              <select
                value={specialization}
                onChange={(event) => setSpecialization(event.target.value)}
              >
                <option value="">{t('directory.allCategories')}</option>
                {categories.map((category) => <option key={category}>{category}</option>)}
              </select>
            </label>

            <label>
              {t('directory.location')}
              <select
                value={location}
                onChange={(event) => setLocation(event.target.value)}
              >
                <option value="">{t('directory.allLocations')}</option>
                {locations.map((city) => <option key={city}>{city}</option>)}
              </select>
            </label>

            <label>
              {t('directory.budget')}
              <select
                value={budget}
                onChange={(event) => setBudget(event.target.value)}
              >
                <option value="">{t('directory.anyBudget')}</option>
                {LAWYER_BUDGET_FILTERS.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>

            <label>
              {t('directory.experience')}
              <select value={experience} onChange={(event) => setExperience(event.target.value)}>
                <option value="">{t('directory.anyExperience')}</option>
                {LAWYER_EXPERIENCE_FILTERS.map((option) => (
                  <option key={option.value} value={option.value}>{option.label}</option>
                ))}
              </select>
            </label>

            <label>
              {t('directory.language')}
              <select value={language} onChange={(event) => setLanguage(event.target.value)}>
                <option value="">{t('directory.anyLanguage')}</option>
                {languages.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>

            <label>
              {t('directory.availability')}
              <select value={availability} onChange={(event) => setAvailability(event.target.value)}>
                <option value="">{t('directory.anyAvailability')}</option>
                {availabilities.map((value) => <option key={value} value={value}>{value}</option>)}
              </select>
            </label>

            <button
              type="button"
              className="clear-filters"
              onClick={clearFilters}
            >
              {t('directory.clearFilters')}
            </button>
          </div>

          <section className="lawyer-ranking-panel" aria-labelledby="lawyer-ranking-title">
            <div className="lawyer-ranking-copy">
              <h3 id="lawyer-ranking-title">{t('directory.rankingTitle')}</h3>
              <p>{t('directory.rankingDescription')}</p>
            </div>
            <label>
              {t('directory.specialization')}
              <select
                value={specialization}
                onChange={(event) => {
                  setSpecialization(event.target.value)
                  setRankingEnabled(false)
                }}
              >
                <option value="">{t('directory.allCategories')}</option>
                {categories.map((category) => <option key={category}>{category}</option>)}
              </select>
            </label>
            <label>
              {t('directory.location')}
              <select
                value={location}
                onChange={(event) => {
                  setLocation(event.target.value)
                  setRankingEnabled(false)
                }}
              >
                <option value="">{t('directory.allLocations')}</option>
                {locations.map((city) => <option key={city}>{city}</option>)}
              </select>
            </label>
            <button
              type="button"
              className="lawyer-ranking-button"
              disabled={!specialization && !location}
              onClick={() => setRankingEnabled(true)}
            >
              {t('directory.rankLawyers')}
            </button>
          </section>

          {rankingEnabled && (
            <section className="lawyer-ranking-results" aria-live="polite">
              <div className="lawyer-ranking-heading">
                <h3>{t('directory.rankedResults')}</h3>
                <button type="button" onClick={() => setRankingEnabled(false)}>
                  {t('directory.hideRanking')}
                </button>
              </div>
              {rankedLawyers.length > 0 ? (
                <ol>
                  {rankedLawyers.slice(0, 10).map((lawyer) => (
                    <li key={lawyer.id}>
                      <span className="lawyer-ranking-position">{lawyer.performance_rank}</span>
                      <div>
                        <strong>{lawyer.name}</strong>
                        <span>{lawyer.specialization} · {lawyer.location}</span>
                        <small>
                          {t('directory.performanceSummary', {
                          experience: lawyer.experience || 0,
                          completed: lawyer.completed_consultations || 0,
                          })} · {lawyer.rating_count
                            ? t('directory.ratingSummary', {
                              rating: lawyer.average_rating,
                              count: lawyer.rating_count,
                            })
                            : t('directory.noRatingsYet')}
                        </small>
                      </div>
                      <b>{t('directory.performanceScore', { score: lawyer.rankingScore })}</b>
                    </li>
                  ))}
                </ol>
              ) : (
                <p>{t('directory.noRankingMatches')}</p>
              )}
              <p className="lawyer-ranking-limitations">{t('directory.rankingLimitations')}</p>
            </section>
          )}

          {loading ? (
            <p className="lawyer-directory-status" role="status">{t('directory.loading')}</p>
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
                          alt={t('directory.profilePhotoAlt', { name: lawyer.name })}
                          onError={(event) => { event.currentTarget.hidden = true }}
                        />
                      ) : lawyer.initials}
                    </div>
                    <span className="lawyer-rank-badge">
                      {t('directory.rankPosition', { rank: lawyer.performance_rank })}
                    </span>
                  </div>

                  <h3>{lawyer.name}</h3>
                  {lawyer.is_sample_data && (
                    <p className="sample-label" role="note">
                      {t('directory.sampleProfileNotice')}
                    </p>
                  )}
                  {lawyer.lawyer_id && (
                    <span className="lawyer-source-id">{lawyer.lawyer_id}</span>
                  )}

                  <span className="lawyer-specialty">
                    {lawyer.specialization}
                  </span>
                  {lawyer.requires_supervision && (
                    <>
                      <span className="junior-practice-level-label">
                        {t('directory.juniorProfile')}
                      </span>
                      <p className="junior-lawyer-notice" role="note">
                        {t('directory.supervisedJuniorNotice', {
                          supervisor: lawyer.supervisor_name || t('legalQueryPage.notListed'),
                        })}
                      </p>
                    </>
                  )}

                  <div className="lawyer-detail">
                    <span aria-hidden="true">▤</span>
                    {t('directory.yearsExperience', { count: lawyer.experience })}
                  </div>

                  <div className="lawyer-detail">
                    <span aria-hidden="true">✓</span>
                    {t('directory.completedConsultations', {
                      count: lawyer.completed_consultations || 0,
                    })}
                  </div>

                  <div className="lawyer-detail">
                    <span aria-hidden="true">★</span>
                    {lawyer.average_rating == null
                      ? t('directory.noRatingsYet')
                      : t('directory.ratingSummary', {
                        rating: lawyer.average_rating,
                        count: lawyer.rating_count,
                      })}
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
                      <span className="fee-caption">{t('directory.consultationFee')}</span>
                    </div>
                  )}

                  {cleanDisplayText(lawyer.description) && (
                    <p className="lawyer-description">
                      {cleanDisplayText(lawyer.description)}
                    </p>
                  )}

                  <div className="lawyer-card-actions">
                    <button
                      type="button"
                      className="profile-button"
                      onClick={() => setSelectedLawyer(lawyer)}
                    >
                      {t('directory.viewProfile')}
                    </button>

                    <button
                      type="button"
                      className="consult-button"
                      disabled={lawyer.is_sample_data}
                      onClick={() => requestConsultation(lawyer)}
                    >
                      {lawyer.is_sample_data
                        ? t('directory.sampleConsultationDisabled')
                        : t('directory.requestConsultation')}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <div className="no-lawyers">
              <div aria-hidden="true">⌕</div>
              <h3>{t('directory.noMatches')}</h3>
              <p>{t('directory.noMatchesHint')}</p>
              <button
                type="button"
                className="profile-button"
                onClick={clearFilters}
              >
                {t('directory.showAll')}
              </button>
            </div>
          )}
        </section>
      </main>

      <footer className="lawyers-footer">
        <strong>NyayaMarga</strong>
        <p>{t('directory.footerDescription')}</p>
        <small>
          {t('directory.verifyCredentials')}
        </small>
        {lawyers.some((lawyer) => lawyer.photo_attribution) && (
          <small className="generated-photo-attribution">
            {t('directory.photoBy')}{' '}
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
              aria-label={t('directory.closeProfile')}
            >
              ×
            </button>

            <div
              className={`lawyer-avatar modal-avatar ${selectedLawyer.color}`}
            >
              {selectedLawyer.photo_url ? (
                <img
                  src={`${API_BASE}${selectedLawyer.photo_url}`}
                  alt={t('directory.profilePhotoAlt', { name: selectedLawyer.name })}
                  onError={(event) => { event.currentTarget.hidden = true }}
                />
              ) : selectedLawyer.initials}
            </div>


            <h2 id="profile-title">{selectedLawyer.name}</h2>
            {selectedLawyer.is_sample_data && (
              <p className="sample-label" role="note">
                {t('directory.sampleProfileNotice')}
              </p>
            )}
            {selectedLawyer.photo_attribution && (
              <p className="lawyer-photo-attribution" role="note">
                {t('directory.generatedPortraitNotice')}{' '}
                {t('directory.photoBy')}{' '}
                <a href="https://generated.photos" target="_blank" rel="noreferrer">
                  Generated Photos
                </a>.
              </p>
            )}
            {selectedLawyer.lawyer_id && (
              <p>              <strong>{t('directory.profileId')}:</strong> {selectedLawyer.lawyer_id}</p>
            )}
            <p className="lawyer-specialty">
              {selectedLawyer.specialization}
            </p>
            {selectedLawyer.requires_supervision && (
              <>
                <span className="junior-practice-level-label">
                  {t('directory.juniorProfile')}
                </span>
                <p className="junior-lawyer-notice" role="note">
                  {t('directory.supervisedJuniorNotice', {
                    supervisor: selectedLawyer.supervisor_name || t('legalQueryPage.notListed'),
                  })}
                </p>
              </>
            )}

            {cleanDisplayText(selectedLawyer.description) && (
              <p>{cleanDisplayText(selectedLawyer.description)}</p>
            )}

            <p>
              <strong>{t('directory.experience')}:</strong> {t('directory.yearsExperience', { count: selectedLawyer.experience })}
            </p>

            <p>
              <strong>{t('directory.location')}:</strong> {selectedLawyer.location}
            </p>

            <p>
              <strong>{t('directory.languages')}:</strong> {selectedLawyer.languages}
            </p>

            {selectedLawyer.availability && (
              <p><strong>{t('directory.availability')}:</strong> {selectedLawyer.availability}</p>
            )}

            {selectedLawyer.consultationFee != null && (
              <p className="modal-fee">
                <strong>{t('directory.consultationFee')}:</strong>{' '}
                ₹{Number(selectedLawyer.consultationFee).toLocaleString('en-IN')}
              </p>
            )}

            <button
              type="button"
              className="consult-button modal-consult"
              disabled={selectedLawyer.is_sample_data}
              onClick={() => requestConsultation(selectedLawyer)}
            >
              {selectedLawyer.is_sample_data
                ? t('directory.sampleConsultationDisabled')
                : t('directory.requestConsultation')}
            </button>
          </section>
        </div>
      )}
    </div>
  )
}

export default Lawyers
