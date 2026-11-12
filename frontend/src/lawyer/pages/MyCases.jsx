import { useEffect, useState } from 'react'
import useConsultationRequests from '../useConsultationRequests'
import { cleanDisplayText as cleanLawyerDisplayText } from '../../displayText'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

function MyCases() {
  const { requests, loading, updatingId, error, updateStatus } = useConsultationRequests()
  const [historicalExamples, setHistoricalExamples] = useState([])
  const [historicalNotice, setHistoricalNotice] = useState('')
  const [historicalCount, setHistoricalCount] = useState(0)
  const [historicalExamplesError, setHistoricalExamplesError] = useState('')
  const cases = requests.filter((request) => (
    request.status === 'Accepted' || request.status === 'Completed'
  ))

  useEffect(() => {
    let active = true
    async function loadHistoricalExamples() {
      const token = sessionStorage.getItem('access_token')
      if (!token) return
      try {
        const response = await fetch(`${API_BASE}/api/v1/lawyer/historical-case-examples`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        const body = await response.json().catch(() => null)
        if (!response.ok) throw new Error(body?.detail || 'Could not load related historical cases.')
        if (active) {
          setHistoricalExamples(body?.cases || [])
          setHistoricalCount(body?.count || 0)
          setHistoricalNotice(body?.notice || '')
          setHistoricalExamplesError('')
        }
      } catch (failure) {
        if (active) setHistoricalExamplesError(failure.message || 'Could not load related historical cases.')
      }
    }

    loadHistoricalExamples()
    return () => {
      active = false
    }
  }, [])

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>My Cases</h1>
        <p>Track matters from your accepted consultation requests.</p>
      </header>

      {error && <p className="lawyer-request-error" role="alert">{error}</p>}
      {loading ? (
        <p className="lawyer-requests-empty" role="status">Loading cases...</p>
      ) : cases.length === 0 ? (
        <p className="lawyer-requests-empty">Cases appear here after you accept a consultation request.</p>
      ) : (
        <div className="lawyer-request-grid">
          {cases.map((caseItem) => (
            <article className="lawyer-card lawyer-request-card" key={caseItem.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{caseItem.subject}</h2>
                <p className="lawyer-request-id">Case ID: {caseItem.id}</p>
              </div>
              <span className={`lawyer-request-status status-${caseItem.status.toLowerCase()}`}>
                {caseItem.status === 'Accepted' ? 'Ongoing' : 'Completed'}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div><dt>Client</dt><dd>{caseItem.client_name}</dd></div>
              <div><dt>Preferred date</dt><dd>{new Date(caseItem.requested_date).toLocaleString()}</dd></div>
              <div><dt>Details</dt><dd>{caseItem.description}</dd></div>
            </dl>

            {caseItem.status === 'Accepted' && (
              <div className="lawyer-request-actions">
                <button
                  className="lawyer-request-accept"
                  disabled={updatingId === caseItem.id}
                  onClick={() => updateStatus(caseItem.id, 'Completed')}
                >
                  {updatingId === caseItem.id ? 'Updating...' : 'Mark completed'}
                </button>
              </div>
            )}
          </article>
          ))}
        </div>
      )}
      <section className="lawyer-uploaded-cases">
        {historicalNotice && (
          <p className="lawyer-requests-empty">
            {cleanLawyerDisplayText(historicalNotice)}
            {historicalCount > historicalExamples.length
              ? ` Showing ${historicalExamples.length} of ${historicalCount} historical cases.`
              : ''}
          </p>
        )}
        {historicalExamplesError && (
          <p className="lawyer-request-error" role="alert">{cleanLawyerDisplayText(historicalExamplesError)}</p>
        )}
        {historicalExamples.length > 0 && (
          <div className="lawyer-request-grid">
            {historicalExamples.map(caseItem => (
              <article
                className="lawyer-card lawyer-request-card"
                key={caseItem.case_number}
              >
                <div className="lawyer-request-heading">
                  <div>
                    <h2>{caseItem.title}</h2>
                    <p className="lawyer-request-id">
                      {caseItem.case_number} · {caseItem.case_type}
                    </p>
                  </div>
                  {caseItem.status && (
                    <span className={`lawyer-request-status status-${caseItem.status.toLowerCase()}`}>
                      {caseItem.status}
                    </span>
                  )}
                </div>
                <dl className="lawyer-request-details">
                  <div><dt>Filing date</dt><dd>{caseItem.filing_date || '—'}</dd></div>
                  <div>
                    <dt>Court</dt>
                    <dd>{[caseItem.court_level, caseItem.court_type].filter(Boolean).join(' · ') || '—'}</dd>
                  </div>
                  <div><dt>Jurisdiction</dt><dd>{caseItem.jurisdiction || '—'}</dd></div>
                  <div><dt>Stage</dt><dd>{caseItem.stage || '—'}</dd></div>
                  <div><dt>Hearings</dt><dd>{caseItem.number_of_hearings || '—'}</dd></div>
                  <div><dt>Resolution</dt><dd>{caseItem.resolution_type || '—'}</dd></div>
                </dl>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}

export default MyCases