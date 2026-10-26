import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getAccessToken } from './authUtils'
import './Consultation.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

function readSelectedLawyer() {
  try {
    return JSON.parse(sessionStorage.getItem('selectedLawyer') || 'null')
  } catch {
    return null
  }
}

export default function RequestConsultation() {
  const { t } = useTranslation()
  const [lawyer] = useState(readSelectedLawyer)
  const [subject, setSubject] = useState('Legal consultation')
  const [description, setDescription] = useState(
    () => sessionStorage.getItem('legalQuestion') || ''
  )
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [savedRequest, setSavedRequest] = useState(null)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    const token = getAccessToken()
    if (!token) {
      window.location.assign('/auth.html')
      return
    }
    if (!lawyer?.id) {
      setError(t('legalWorkflow.noLawyerSelected'))
      return
    }

    setLoading(true)
    try {
      const response = await fetch(`${API_BASE}/api/v1/consultations`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          lawyer_id: lawyer.id,
          legal_query_id: lawyer.legalQueryId || null,
          subject: subject.trim(),
          description: description.trim(),
        }),
      })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(result.detail || t('legalWorkflow.requestConsultation'))
      }
      setSavedRequest(result)
    } catch (requestError) {
      setError(requestError.message || 'Could not connect to the service.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="consultation-page">
      <header className="consult-nav">
        <a className="consult-brand" href="/">NyayaMarga</a>
        <nav>
          <a href="/dashboard.html">{t('user.dashboard', { defaultValue: 'Dashboard' })}</a>
          <a href="/legal-query.html">{t('user.legalAssistance', { defaultValue: 'Legal assistance' })}</a>
          <a href="/lawyers.html">{t('legalWorkflow.directoryEyebrow')}</a>
        </nav>
      </header>
      <main className="consult-main">
        <div className="consult-heading">
          <span className="consult-eyebrow">{t('legalWorkflow.requestEyebrow')}</span>
          <h1>{t('legalWorkflow.contactLawyer')}</h1>
          <p>{t('legalWorkflow.requestIntro')}</p>
        </div>
        {savedRequest ? (
          <section className="consult-success" aria-live="polite">
            <h2>{t('legalWorkflow.requestSubmitted')}</h2>
            <p>
              {t('legalWorkflow.requestNumber', { id: savedRequest.id, status: savedRequest.status })}{' '}
              {t('legalWorkflow.bookingAfterApproval')}
            </p>
            <a href="/dashboard.html">{t('legalWorkflow.viewRequestStatus')}</a>
          </section>
        ) : (
          <div className="consult-layout">
            <section className="consult-form-panel">
              {lawyer ? (
                <div className="selected-lawyer">
                  <div className="selected-avatar" aria-hidden="true">
                    {lawyer.name?.slice(0, 1) || 'L'}
                  </div>
                  <div>
                    <small>{t('legalWorkflow.selectedLawyer')}</small>
                    <strong>{lawyer.name}</strong>
                    <span>{lawyer.specialization}</span>
                    {lawyer.city && <span>{lawyer.city}</span>}
                  </div>
                  <a href="/legal-query.html">{t('legalWorkflow.change')}</a>
                </div>
              ) : (
                <p className="no-selected-lawyer">
                  {t('legalWorkflow.noLawyerSelected')} <a href="/lawyers.html">{t('legalWorkflow.browseProfiles')}</a>.
                </p>
              )}
              <form onSubmit={handleSubmit}>
                {error && <p className="consult-error" role="alert">{error}</p>}
                <label htmlFor="request-subject">{t('legalWorkflow.subject')}</label>
                <input
                  id="request-subject"
                  value={subject}
                  onChange={(event) => setSubject(event.target.value)}
                  maxLength={200}
                  required
                />
                <label htmlFor="request-description">{t('legalWorkflow.describeConcern')}</label>
                <textarea
                  id="request-description"
                  value={description}
                  onChange={(event) => setDescription(event.target.value)}
                  maxLength={5000}
                  rows={6}
                  required
                />
                <button
                  className="consult-submit"
                  type="submit"
                  disabled={loading || !lawyer?.id}
                >
                  {loading ? t('legalWorkflow.sendingRequest') : t('legalWorkflow.sendRequest')}
                </button>
              </form>
            </section>
            <aside className="consult-info">
              <h2>{t('legalWorkflow.whatNext')}</h2>
              <p>{t('legalWorkflow.lawyerReviews')}</p>
              <p>{t('legalWorkflow.bookingRequiresApproval')}</p>
              <p>{t('legalWorkflow.avoidSensitiveData')}</p>
            </aside>
          </div>
        )}
      </main>
    </div>
  )
}