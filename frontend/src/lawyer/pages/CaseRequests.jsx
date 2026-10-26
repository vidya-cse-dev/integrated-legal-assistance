import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getAccessToken, logout, requireAuth } from '../../user/authUtils'

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

function CaseRequests() {
  const { t } = useTranslation()
  const [requests, setRequests] = useState([])
  const [loading, setLoading] = useState(true)
  const [workingId, setWorkingId] = useState(null)
  const [error, setError] = useState('')

  async function loadRequests() {
    setError('')
    const response = await fetch(`${API}/api/v1/lawyer/requests`, {
      headers: { Authorization: `Bearer ${getAccessToken()}` },
    })
    if (response.status === 401) {
      logout()
      return
    }
    const data = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(data.detail || 'Unable to load requests.')
    setRequests(data.requests || [])
  }

  async function refreshRequests() {
    setLoading(true)
    try {
      await loadRequests()
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true
    requireAuth(['lawyer']).then((user) => {
      if (!user || !active) return
      loadRequests()
        .catch((loadError) => active && setError(loadError.message))
        .finally(() => active && setLoading(false))
    })
    return () => { active = false }
  }, [])

  async function decide(requestId, decision) {
    setWorkingId(requestId)
    setError('')
    try {
      const response = await fetch(
        `${API}/api/v1/lawyer/requests/${requestId}/decision`,
        {
          method: 'PATCH',
          headers: {
            Authorization: `Bearer ${getAccessToken()}`,
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({ decision }),
        }
      )
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'Unable to update request.')
      setRequests((current) => current.map((item) => item.id === data.id ? data : item))
    } catch (decisionError) {
      setError(decisionError.message)
    } finally {
      setWorkingId(null)
    }
  }

  return (
    <section className="lawyer-workflow-page">
      <div className="lawyer-workflow-heading">
        <h1>{t('legalWorkflow.requestTitle')}</h1>
        <button type="button" onClick={refreshRequests}>{t('legalWorkflow.refresh')}</button>
      </div>
      <p>{t('legalWorkflow.assignedRequests')}</p>
      {error && <p role="alert">{error}</p>}
      {loading ? <p role="status">{t('legalWorkflow.loadingRequests')}</p> : requests.length === 0 ? (
        <p>{t('legalWorkflow.noIncomingRequests')}</p>
      ) : requests.map((request) => (
        <article className="lawyer-workflow-item" key={request.id}>
          <div>
            <h2>{request.subject}</h2>
            <p><strong>{t('legalWorkflow.from')}:</strong> {request.requester?.name || t('legalWorkflow.user')}</p>
            <p><strong>{t('legalWorkflow.submittedAt')}:</strong> {new Date(request.created_at).toLocaleString()}</p>
            <p>{request.description}</p>
            {request.legal_query && <p><strong>{t('legalWorkflow.linkedQuery')}:</strong> {request.legal_query}</p>}
            <p><strong>{t('legalWorkflow.status')}:</strong> {t(`legalWorkflow.${request.status}`, { defaultValue: request.status })}</p>
            {request.legal_query_id && <p><strong>{t('legalWorkflow.linkedQuery')}:</strong> #{request.legal_query_id}</p>}
          </div>
          {request.status === 'pending' && (
            <div className="lawyer-workflow-actions">
              <button disabled={workingId === request.id} onClick={() => decide(request.id, 'approved')}>
                {t('legalWorkflow.approve')}
              </button>
              <button disabled={workingId === request.id} onClick={() => decide(request.id, 'rejected')}>
                {t('legalWorkflow.reject')}
              </button>
            </div>
          )}
          {request.status === 'approved' && <RequestChat requestId={request.id} />}
        </article>
      ))}
    </section>
  )
}

function RequestChat({ requestId }) {
  const { t } = useTranslation()
  const [messages, setMessages] = useState([])
  const [body, setBody] = useState('')
  const [open, setOpen] = useState(false)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)

  async function loadMessages() {
    const response = await fetch(`${API}/api/v1/lawyer/requests/${requestId}/messages`, {
      headers: { Authorization: `Bearer ${getAccessToken()}` },
    })
    const data = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(data.detail || 'Unable to load messages.')
    setMessages(data.messages || [])
  }

  async function toggleChat() {
    if (!open) {
      try {
        setError('')
        await loadMessages()
      } catch (loadError) {
        setError(loadError.message)
      }
    }
    setOpen((current) => !current)
  }

  async function send(event) {
    event.preventDefault()
    setSending(true)
    setError('')
    try {
      const response = await fetch(`${API}/api/v1/lawyer/requests/${requestId}/messages`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${getAccessToken()}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ body }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'Unable to send message.')
      setMessages((current) => [...current, data])
      setBody('')
    } catch (sendError) {
      setError(sendError.message)
    } finally {
      setSending(false)
    }
  }

  return (
    <section className="lawyer-workflow-chat">
      <button type="button" onClick={toggleChat}>{open ? t('legalWorkflow.hideChat') : t('legalWorkflow.privateChat')}</button>
      {error && <p role="alert">{error}</p>}
      {open && (
        <>
          <div aria-live="polite">
            {messages.length === 0 ? <p>{t('legalWorkflow.noMessages')}</p> : messages.map((item) => (
              <p key={item.id}><strong>{item.sender_name}</strong>: {item.body}</p>
            ))}
          </div>
          <form onSubmit={send}>
            <label htmlFor={`lawyer-message-${requestId}`}>{t('legalWorkflow.message')}</label>
            <textarea id={`lawyer-message-${requestId}`} value={body} onChange={(event) => setBody(event.target.value)} maxLength={5000} required />
            <button type="submit" disabled={sending || !body.trim()}>{sending ? t('legalWorkflow.sendingRequest') : t('legalWorkflow.send')}</button>
          </form>
        </>
      )}
    </section>
  )
}

export default CaseRequests