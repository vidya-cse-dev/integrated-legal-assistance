import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getAccessToken } from '../../user/authUtils.js'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

function CaseRequests() {
  const { t } = useTranslation()
  const [requests, setRequests] = useState([])
  const [loading, setLoading] = useState(true)
  const [updatingId, setUpdatingId] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    fetch(`${API_BASE}/api/v1/lawyer/consultations`, {
      headers: { Authorization: `Bearer ${getAccessToken()}` },
    })
      .then(async (response) => {
        const body = await response.json().catch(() => null)
        if (!response.ok) throw new Error(body?.detail || 'Unable to load case requests.')
        return body
      })
      .then((body) => {
        if (active) setRequests(body.consultations || [])
      })
      .catch((failure) => {
        if (active) setError(failure.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [])

  async function updateStatus(id, status) {
    setUpdatingId(id)
    setError('')
    try {
      const response = await fetch(`${API_BASE}/api/v1/lawyer/consultations/${id}`, {
        method: 'PATCH',
        headers: {
          Authorization: `Bearer ${getAccessToken()}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ status }),
      })
      const result = await response.json().catch(() => null)
      if (!response.ok) throw new Error(result?.detail || 'Unable to update this request.')
      setRequests((previous) => previous.map((request) => (
        request.id === id ? { ...request, status: result.status } : request
      )))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setUpdatingId(null)
    }
  }

  return (
    <div className="lawyer-requests-page">
      <header className="lawyer-requests-header">
        <h1>{t('lawyerPages.caseRequests')}</h1>
        <p>{t('lawyerPages.caseRequestsDescription')}</p>
      </header>

      {error && <p className="lawyer-request-error" role="alert">{error}</p>}
      {loading ? <p role="status">{t('lawyerPages.loadingRequests')}</p> : requests.length === 0 ? (
        <p className="lawyer-requests-empty">{t('lawyerPages.noRequestsAssigned')}</p>
      ) : <div className="lawyer-request-grid">
        {requests.map((request) => (
          <article className="lawyer-card lawyer-request-card" key={request.id}>
            <div className="lawyer-request-heading">
              <div>
                <h2>{request.client_name}</h2>
                <p className="lawyer-request-id">{t('lawyerPages.requestId', { id: request.id })}</p>
              </div>
              <span className={`lawyer-request-status status-${request.status.toLowerCase()}`}>
                {t(`lawyerPages.status.${request.status.toLowerCase()}`, { defaultValue: request.status })}
              </span>
            </div>

            <dl className="lawyer-request-details">
              <div>
                <dt>{t('lawyerPages.caseType')}</dt>
                <dd>{request.subject}</dd>
              </div>
              <div>
                <dt>{t('lawyerPages.description')}</dt>
                <dd>{request.description}</dd>
              </div>
              <div>
                <dt>{t('lawyerPages.preferredDate')}</dt>
                <dd>{new Date(request.requested_date).toLocaleString()}</dd>
              </div>
            </dl>

            {request.status === 'Pending' && (
              <div className="lawyer-request-actions">
                <button disabled={updatingId === request.id} className="lawyer-request-accept" onClick={() => updateStatus(request.id, 'Accepted')}>
                  {t('lawyerPages.accept')}
                </button>
                <button disabled={updatingId === request.id} className="lawyer-request-reject" onClick={() => updateStatus(request.id, 'Rejected')}>
                  {t('lawyerPages.reject')}
                </button>
              </div>
            )}
          </article>
        ))}
      </div>}
    </div>
  )
}

export default CaseRequests