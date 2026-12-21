import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import PublicPageNavbar from '../components/PublicPageNavbar'
import './Consultation.css'

import { API_BASE } from './apiBase.js'
import { getAccessToken } from './authUtils.js'
const LEGAL_CATEGORIES = [
  'General',
  'Family Law',
  'Property Law',
  'Consumer Rights',
  'Cyber Law',
  'Employment Law',
  'Criminal Law',
]

async function readApiResponse(response, fallback = 'Unable to submit consultation request.') {
  const body = await response.text()
  let result
  try {
    result = body ? JSON.parse(body) : {}
  } catch {
    result = { detail: body }
  }
  if (!response.ok) {
    throw new Error(result.detail || fallback)
  }
  return result
}

function initialCategory(specialization) {
  return LEGAL_CATEGORIES.includes(specialization) ? specialization : 'General'
}

function Consultation() {
  const { t } = useTranslation()
  const [selectedLawyer] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem('selectedLawyer') || 'null')
    } catch {
      return null
    }
  })

  const [form, setForm] = useState({
    name: '',
    email: '',
    phone: '',
    subject: 'Legal consultation',
    category: initialCategory(selectedLawyer?.specialization),
    date: '',
    details: '',
  })
  const [submitted, setSubmitted] = useState(false)
  const [submissionError, setSubmissionError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [submittedToBackend, setSubmittedToBackend] = useState(false)
  const today = new Date().toLocaleDateString('en-CA')

  function handleChange(event) {
    const { name, value } = event.target
    setForm((previous) => ({ ...previous, [name]: value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmissionError('')

    if (!selectedLawyer?.id) {
      setSubmissionError(t('consultationPage.lawyerRequired'))
      return
    }

    const token = getAccessToken()
    if (selectedLawyer?.source === 'recommendation' && !token) {
      setSubmissionError(t('consultationPage.signInRequired'))
      return
    }

    const request = {
      ...form,
      lawyer_id: selectedLawyer?.id ?? null,
      lawyer_name: selectedLawyer?.name ?? null,
      status: 'submission',
      created_at: new Date().toISOString(),
    }

    if (token) {
      setSubmitting(true)
      try {
        const response = await fetch(`${API_BASE}/api/v1/consultations`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            lawyer_id: request.lawyer_id,
            subject: `${form.category}: ${form.subject.trim()}`.slice(0, 200),
            description: form.details.trim(),
            contact_name: form.name.trim(),
            contact_email: form.email.trim(),
            contact_phone: form.phone.trim(),
            requested_date: new Date(`${form.date}T12:00:00`).toISOString(),
          }),
        })
        await readApiResponse(response, t('consultationPage.submitFailed'))
        setSubmittedToBackend(true)
      } catch (error) {
        setSubmissionError(
          error.message || t('consultationPage.connectionFailed')
        )
        return
      } finally {
        setSubmitting(false)
      }
    } else {
      setSubmittedToBackend(false)
    }

    let existing
    try {
      existing = JSON.parse(sessionStorage.getItem('Consultations') || '[]')
      if (!Array.isArray(existing)) existing = []
    } catch {
      existing = []
    }
    sessionStorage.setItem(
      'Consultations',
      JSON.stringify([...existing, request])
    )
    setSubmitted(true)
  }

  function resetForm() {
    setForm({
      name: '',
      email: '',
      phone: '',
      subject: 'Legal consultation',
      category: initialCategory(selectedLawyer?.specialization),
      date: '',
      details: '',
    })
    setSubmissionError('')
    setSubmittedToBackend(false)
    setSubmitted(false)
  }

  return (
    <div className="consultation-page">
      <PublicPageNavbar activePage="consultation" />

      <main className="consult-main">
        <div className="consult-heading">
          <span className="consult-eyebrow">{t('consultationPage.eyebrow')}</span>
          <h1>{t('consultationPage.title')}</h1>
          <p>{t('consultationPage.description')}</p>
        </div>

        {submitted ? (
          <section className="consult-success" aria-live="polite">
            <div className="success-icon">✓</div>
            <h2>{t('consultationPage.submitted')}</h2>
            <p>
              {submittedToBackend
                ? t('consultationPage.savedToAccount')
                : t('consultationPage.savedToBrowser')}
            </p>
            {selectedLawyer && (
              <p><strong>{t('consultationPage.selectedLawyer')}:</strong> {selectedLawyer.name}</p>
            )}
            <div className="success-actions">
              <a href="/lawyers.html">{t('consultationPage.backToLawyers')}</a>
              <button type="button" onClick={resetForm}>
                {t('consultationPage.submitAnother')}
              </button>
            </div>
          </section>
        ) : (
          <div className="consult-layout">
            <section className="consult-form-panel">
              <h2>{t('consultationPage.detailsTitle')}</h2>
              <p className="consult-description">
                {t('consultationPage.requiredFields')}
              </p>

              {selectedLawyer ? (
                <div className="selected-lawyer">
                  <div className="selected-avatar">
                    {selectedLawyer.initials ||
                      selectedLawyer.name
                        .split(/\s+/)
                        .map((part) => part[0])
                        .join('')
                        .slice(0, 2)}
                  </div>
                  <div>
                    <small>{t('consultationPage.consultingWith')}</small>
                    <strong>{selectedLawyer.name}</strong>
                    <span>{selectedLawyer.specialization}</span>
                    <span>{selectedLawyer.city || selectedLawyer.location}</span>
                    {selectedLawyer.requires_supervision && (
                      <>
                        <span>{t('directory.juniorProfile')}</span>
                        <span role="note">
                          {t('directory.supervisedJuniorNotice', {
                            supervisor: selectedLawyer.supervisor_name || t('legalQueryPage.notListed'),
                          })}
                        </span>
                      </>
                    )}
                  </div>
                  <a href="/lawyers.html">{t('consultationPage.change')}</a>
                </div>
              ) : (
                <div className="no-selected-lawyer">
                  {t('consultationPage.noLawyerSelected')}{' '}
                  <a href="/lawyers.html">{t('consultationPage.chooseLawyer')}</a>.
                </div>
              )}

              <form onSubmit={handleSubmit}>
                {submissionError && (
                  <p className="consult-error" role="alert">
                    {submissionError}
                  </p>
                )}

                <label htmlFor="consult-name">{t('consultationPage.fullName')} *</label>
                <input
                  id="consult-name"
                  name="name"
                  value={form.name}
                  onChange={handleChange}
                  placeholder={t('consultationPage.enterFullName')}
                  autoComplete="name"
                  required
                />

                <div className="consult-form-row">
                  <div>
                    <label htmlFor="consult-email">{t('consultationPage.email')} *</label>
                    <input
                      id="consult-email"
                      type="email"
                      name="email"
                      value={form.email}
                      onChange={handleChange}
                      placeholder={t('profilePage.emailPlaceholder')}
                      autoComplete="email"
                      required
                    />
                  </div>
                  <div>
                    <label htmlFor="consult-phone">{t('consultationPage.phone')} *</label>
                    <input
                      id="consult-phone"
                      type="tel"
                      name="phone"
                      value={form.phone}
                      onChange={handleChange}
                      placeholder={t('consultationPage.enterPhone')}
                      autoComplete="tel"
                      pattern="[0-9+() -]{7,20}"
                      title={t('profilePage.validPhone')}
                      required
                    />
                  </div>
                </div>

                <label htmlFor="consult-subject">{t('consultationPage.subject')} *</label>
                <input
                  id="consult-subject"
                  name="subject"
                  value={form.subject}
                  onChange={handleChange}
                  maxLength={200}
                  required
                />

                <label htmlFor="consult-category">{t('consultationPage.category')} *</label>
                <select
                  id="consult-category"
                  name="category"
                  value={form.category}
                  onChange={handleChange}
                  required
                >
                  {LEGAL_CATEGORIES.map((category) => (
                    <option key={category} value={category}>
                      {t(`consultationPage.categories.${category}`)}
                    </option>
                  ))}
                </select>

                <label htmlFor="consult-date">{t('consultationPage.preferredDate')} *</label>
                <input
                  id="consult-date"
                  type="date"
                  name="date"
                  min={today}
                  value={form.date}
                  onChange={handleChange}
                  required
                />

                <label htmlFor="consult-details">
                  {t('consultationPage.describeConcern')} *
                </label>
                <textarea
                  id="consult-details"
                  name="details"
                  value={form.details}
                  onChange={handleChange}
                  placeholder={t('consultationPage.concernPlaceholder')}
                  rows="5"
                  maxLength={2000}
                  required
                />

                <button
                  className="consult-submit"
                  type="submit"
                  disabled={submitting}
                >
                  {submitting
                    ? t('consultationPage.submitting')
                    : t('consultationPage.submit')}
                </button>

                <p className="consult-privacy">
                  {selectedLawyer?.source === 'recommendation'
                    ? t('consultationPage.authenticatedPrivacy')
                    : t('consultationPage.signedOutPrivacy')}
                </p>
              </form>
            </section>

            <aside className="consult-info">
              <div className="consult-info-icon">⚖</div>
              <h3>{t('consultationPage.nextTitle')}</h3>
              <div className="consult-step">
                <span>1</span>
                <div>
                  <strong>{t('consultationPage.step1Title')}</strong>
                  <p>{t('consultationPage.step1Description')}</p>
                </div>
              </div>
              <div className="consult-step">
                <span>2</span>
                <div>
                  <strong>{t('consultationPage.step2Title')}</strong>
                  <p>{t('consultationPage.step2Description')}</p>
                </div>
              </div>
              <div className="consult-step">
                <span>3</span>
                <div>
                  <strong>{t('consultationPage.step3Title')}</strong>
                  <p>{t('consultationPage.step3Description')}</p>
                </div>
              </div>
            </aside>
          </div>
        )}
      </main>

      <footer className="consult-footer">
        <strong>NyayaMarga</strong>
        <p>
          {t('consultationPage.footerDisclaimer')}
        </p>
      </footer>
    </div>
  )
}

export default Consultation
