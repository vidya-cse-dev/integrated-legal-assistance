import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { chooseRecommendedLawyer } from './lawyerRecommendations'
import { getAccessToken } from './authUtils'
import './Lawyers.css'

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const categories = [
  'General',
  'Family Law',
  'Property Law',
  'Consumer Rights',
  'Cyber Law',
  'Employment Law',
  'Criminal Law',
]

export default function LawyerDirectory() {
  const { t } = useTranslation()
  const [category, setCategory] = useState('General')
  const [city, setCity] = useState('')
  const [search, setSearch] = useState('')
  const [lawyers, setLawyers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedLawyer, setSelectedLawyer] = useState(null)

  useEffect(() => {
    const controller = new AbortController()
    async function load() {
      setLoading(true)
      setError('')
      try {
        const params = new URLSearchParams({ category })
        if (city.trim()) params.set('city', city.trim())
        const response = await fetch(`${API}/api/v1/lawyers/recommendations?${params}`, {
          headers: { Authorization: `Bearer ${getAccessToken()}` },
          signal: controller.signal,
        })
        const data = await response.json().catch(() => ({}))
        if (!response.ok) throw new Error(data.detail || t('legalWorkflow.noProfiles'))
        setLawyers(data.lawyers || [])
      } catch (loadError) {
        if (!controller.signal.aborted) setError(loadError.message)
      } finally {
        if (!controller.signal.aborted) setLoading(false)
      }
    }
    load()
    return () => controller.abort()
  }, [category, city, t])

  const filtered = lawyers.filter((lawyer) => {
    const value = search.trim().toLocaleLowerCase()
    return !value || [lawyer.name, lawyer.specialization, lawyer.city, lawyer.languages]
      .filter(Boolean)
      .some((field) => field.toLocaleLowerCase().includes(value))
  })

  return (
    <div className="lawyers-page">
      <header className="lawyers-nav">
        <a className="lawyers-brand" href="/">NyayaMarga</a>
        <nav>
          <a href="/dashboard.html">Dashboard</a>
          <a href="/legal-query.html">Legal assistance</a>
          <a className="nav-current" href="/lawyers.html">Find a lawyer</a>
        </nav>
      </header>
      <main>
        <section className="lawyers-hero">
          <span className="lawyers-eyebrow">{t('legalWorkflow.directoryEyebrow')}</span>
          <h1>{t('legalWorkflow.directoryTitle')}</h1>
          <p>{t('legalWorkflow.directoryIntro')}</p>
          <div className="lawyer-search">
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder={t('legalWorkflow.searchProfiles')}
              aria-label={t('legalWorkflow.searchProfiles')}
            />
          </div>
        </section>
        <section className="lawyers-content">
          <div className="lawyer-filters">
            <label>
              {t('legalWorkflow.practiceArea')}
              <select value={category} onChange={(event) => setCategory(event.target.value)}>
                {categories.map((item) => <option key={item}>{item}</option>)}
              </select>
            </label>
            <label>
              {t('legalWorkflow.city')}
              <input value={city} onChange={(event) => setCity(event.target.value)} maxLength={150} />
            </label>
            <span className="lawyer-count">{loading ? t('legalWorkflow.loadingProfiles') : `${filtered.length} ${t('legalWorkflow.profiles')}`}</span>
          </div>
          {error && <p role="alert">{error}</p>}
          {loading ? <p role="status">{t('legalWorkflow.loadingProfiles')}</p> : filtered.length === 0 ? (
            <div className="no-lawyers">
              <h2>{t('legalWorkflow.noProfiles')}</h2>
              <p>{t('legalWorkflow.tryFilters')}</p>
            </div>
          ) : (
            <div className="lawyer-grid">
              {filtered.map((lawyer) => (
                <article className="lawyer-card" key={lawyer.id}>
                  <h2>{lawyer.name}</h2>
                  <span className="lawyer-specialty">{lawyer.specialization}</span>
                  <p>{t('legalWorkflow.verification')}: {lawyer.is_verified ? t('legalWorkflow.verified') : t('legalWorkflow.notVerified')}</p>
                  <p>{lawyer.experience} {t('legalWorkflow.experience')}</p>
                  {lawyer.city && <p>{lawyer.city}</p>}
                  {lawyer.languages && <p>{lawyer.languages}</p>}
                  {lawyer.consultation_fee !== null && lawyer.consultation_fee !== undefined && (
                    <p>{t('legalWorkflow.fee')}: ₹{Number(lawyer.consultation_fee).toLocaleString('en-IN')}</p>
                  )}
                  <p>{t('legalWorkflow.configuredAvailability')}: {lawyer.is_available ? t('legalWorkflow.available') : t('legalWorkflow.noFutureSlots')}</p>
                  <div className="lawyer-card-actions">
                    <button type="button" className="profile-button" onClick={() => setSelectedLawyer(lawyer)}>
                      {t('legalWorkflow.viewProfile')}
                    </button>
                    <button type="button" className="consult-button" onClick={() => chooseRecommendedLawyer(lawyer)}>
                      {t('legalWorkflow.requestConsultation')}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>
      </main>
      {selectedLawyer && (
        <div className="lawyer-modal-backdrop" onClick={() => setSelectedLawyer(null)}>
          <section className="lawyer-modal" role="dialog" aria-modal="true" aria-labelledby="lawyer-profile-title" onClick={(event) => event.stopPropagation()}>
            <button type="button" className="modal-close" onClick={() => setSelectedLawyer(null)} aria-label="Close profile">×</button>
            <h2 id="lawyer-profile-title">{selectedLawyer.name}</h2>
            <p>{selectedLawyer.specialization}</p>
            <p>{selectedLawyer.biography || 'No profile description provided.'}</p>
            <p>Experience: {selectedLawyer.experience} years</p>
            {selectedLawyer.city && <p>City: {selectedLawyer.city}</p>}
            {selectedLawyer.languages && <p>Languages: {selectedLawyer.languages}</p>}
            <button type="button" className="consult-button" onClick={() => chooseRecommendedLawyer(selectedLawyer)}>
              {t('legalWorkflow.requestConsultation')}
            </button>
          </section>
        </div>
      )}
    </div>
  )
}