import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getAccessToken } from './authUtils'

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

function RequestStatusCard({ request, onUpdate }) {
  const { t } = useTranslation()
  const [slots, setSlots] = useState([])
  const [slotId, setSlotId] = useState('')
  const [loadingSlots, setLoadingSlots] = useState(false)
  const [working, setWorking] = useState(false)
  const [chatOpen, setChatOpen] = useState(false)
  const [messages, setMessages] = useState([])
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const token = getAccessToken()
  const headers = { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }

  async function loadSlots() {
    setError('')
    setLoadingSlots(true)
    try {
      const response = await fetch(
        `${API}/api/v1/lawyers/${request.lawyer_id}/availability`,
        { headers: { Authorization: `Bearer ${token}` } }
      )
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || t('legalWorkflow.noFutureSlots'))
      setSlots(data.slots || [])
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoadingSlots(false)
    }
  }

  async function bookAppointment() {
    setWorking(true)
    setError('')
    try {
      const selectedSlot = slots.find((slot) => String(slot.id) === slotId)
      if (!selectedSlot) throw new Error(t('legalWorkflow.chooseAvailableSlot'))
      const response = await fetch(`${API}/api/v1/appointments`, {
        method: 'POST',
        headers,
        body: JSON.stringify({
          request_id: request.id,
          slot_id: selectedSlot.id,
          mode: selectedSlot.mode,
        }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || t('legalWorkflow.requestAppointment'))
      onUpdate({ ...request, appointment: data })
      setSlots([])
    } catch (bookError) {
      setError(bookError.message)
    } finally {
      setWorking(false)
    }
  }

  async function updateAppointment(url, body = {}, method = 'PATCH') {
    setWorking(true)
    setError('')
    try {
      const response = await fetch(`${API}${url}`, {
        method,
        headers,
        body: JSON.stringify(body),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || t('legalWorkflow.cancelAppointment'))
      onUpdate({ ...request, appointment: data })
    } catch (updateError) {
      setError(updateError.message)
    } finally {
      setWorking(false)
    }
  }

  async function openChat() {
    setError('')
    setChatOpen((open) => !open)
    if (chatOpen) return
    try {
      const response = await fetch(
        `${API}/api/v1/consultations/${request.id}/messages`,
        { headers: { Authorization: `Bearer ${token}` } }
      )
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || t('legalWorkflow.privateChat'))
      setMessages(data.messages || [])
    } catch (loadError) {
      setError(loadError.message)
    }
  }

  async function sendMessage(event) {
    event.preventDefault()
    setWorking(true)
    setError('')
    try {
      const response = await fetch(
        `${API}/api/v1/consultations/${request.id}/messages`,
        { method: 'POST', headers, body: JSON.stringify({ body: message }) }
      )
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || t('legalWorkflow.send'))
      setMessages((current) => [...current, data])
      setMessage('')
    } catch (sendError) {
      setError(sendError.message)
    } finally {
      setWorking(false)
    }
  }

  const appointment = request.appointment
  const canRequestAppointment = request.status === 'approved' && (
    !appointment || ['rejected', 'cancelled'].includes(appointment.status)
  )
  const canCancel = appointment && ['pending_confirmation', 'confirmed', 'reschedule_proposed'].includes(appointment.status)

  return (
    <article className="recent-query">
      <div className="request-status-copy">
        <strong>{request.subject}</strong>
        <p>{request.description}</p>
        <p>{request.lawyer?.name} · {request.lawyer?.specialization}</p>
        <span className="query-status">{t(`legalWorkflow.${request.status}`, { defaultValue: request.status })}</span>
        {appointment && (
          <p>
            {t('legalWorkflow.appointmentStatus')}: {t(`legalWorkflow.${appointment.status}`, { defaultValue: appointment.status.replaceAll('_', ' ') })} ·{' '}
            {new Date(appointment.starts_at).toLocaleString()}
          </p>
        )}
        {appointment?.status === 'reschedule_proposed' && (
          <p>
            {t('legalWorkflow.proposedTime')}: {new Date(appointment.proposed_starts_at).toLocaleString()}
            {appointment.proposed_mode && ` · ${appointment.proposed_mode === 'online' ? t('legalWorkflow.online') : t('legalWorkflow.inPerson')}`}
          </p>
        )}
      </div>
      <div className="request-status-actions">
        {canRequestAppointment && (
          <>
            {slots.length === 0 ? (
              <button type="button" disabled={loadingSlots} onClick={loadSlots}>
                {loadingSlots ? t('legalWorkflow.loadTimes') : t('legalWorkflow.viewAvailableTimes')}
              </button>
            ) : (
              <>
                <label>
                  {t('legalWorkflow.appointmentTime')}
                  <select value={slotId} onChange={(event) => setSlotId(event.target.value)}>
                    <option value="">{t('legalWorkflow.selectConfiguredSlot')}</option>
                    {slots.map((slot) => (
                      <option key={slot.id} value={slot.id}>
                        {new Date(slot.starts_at).toLocaleString()} · {slot.mode.replace('_', ' ')}
                      </option>
                    ))}
                  </select>
                </label>
                <button type="button" disabled={working || !slotId} onClick={bookAppointment}>
                  {working ? t('legalWorkflow.booking') : t('legalWorkflow.requestAppointment')}
                </button>
              </>
            )}
          </>
        )}
        {appointment?.status === 'reschedule_proposed' && (
          <button
            type="button"
            disabled={working}
            onClick={() => updateAppointment(`/api/v1/appointments/${appointment.id}/accept-reschedule`, {}, 'POST')}
          >
            {t('legalWorkflow.acceptProposedTime')}
          </button>
        )}
        {canCancel && (
          <button
            type="button"
            disabled={working}
            onClick={() => updateAppointment(`/api/v1/appointments/${appointment.id}/cancel`)}
          >
            {t('legalWorkflow.cancelAppointment')}
          </button>
        )}
        {request.status === 'approved' && (
          <button type="button" onClick={openChat}>
            {chatOpen ? t('legalWorkflow.hideChat') : t('legalWorkflow.privateChat')}
          </button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      {chatOpen && (
        <section className="consultation-chat" aria-label="Private consultation chat">
          <div aria-live="polite">
            {messages.length === 0 ? <p>{t('legalWorkflow.noMessages')}</p> : messages.map((item) => (
              <p key={item.id}><strong>{item.sender_name}</strong>: {item.body}</p>
            ))}
          </div>
          <form onSubmit={sendMessage}>
            <label htmlFor={`message-${request.id}`}>{t('legalWorkflow.message')}</label>
            <textarea
              id={`message-${request.id}`}
              value={message}
              onChange={(event) => setMessage(event.target.value)}
              maxLength={5000}
              required
            />
            <button type="submit" disabled={working || !message.trim()}>
              {t('legalWorkflow.send')}
            </button>
          </form>
        </section>
      )}
    </article>
  )
}

export default function RequestStatusList({ requests, onRefresh }) {
  const { t } = useTranslation()
  function updateRequest(updated) {
    onRefresh(updated)
  }

  if (requests.length === 0) {
    return <div className="recent-empty"><p>{t('legalWorkflow.noRequests')}</p></div>
  }

  return (
    <div className="recent-query-list">
      {requests.map((request) => (
        <RequestStatusCard key={request.id} request={request} onUpdate={updateRequest} />
      ))}
    </div>
  )
}