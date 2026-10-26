import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getAccessToken, logout, requireAuth } from '../../user/authUtils'

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

function Consultations() {
  const { t } = useTranslation()
  const [appointments, setAppointments] = useState([])
  const [slots, setSlots] = useState([])
  const [startsAt, setStartsAt] = useState('')
  const [endsAt, setEndsAt] = useState('')
  const [mode, setMode] = useState('online')
  const [working, setWorking] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  const loadAppointments = useCallback(async () => {
    const response = await fetch(`${API}/api/v1/lawyer/appointments`, {
      headers: { Authorization: `Bearer ${getAccessToken()}` },
    })
    const data = await response.json().catch(() => ({}))
    if (response.status === 401) {
      logout()
      return
    }
    if (!response.ok) throw new Error(data.detail || 'Unable to load appointments.')
    setAppointments(data.appointments || [])
  }, [])

  const loadSlots = useCallback(async () => {
    const response = await fetch(`${API}/api/v1/lawyer/availability`, {
      headers: { Authorization: `Bearer ${getAccessToken()}` },
    })
    const data = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(data.detail || 'Unable to load availability.')
    setSlots(data.slots || [])
  }, [])

  const refreshAppointments = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      await Promise.all([loadAppointments(), loadSlots()])
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoading(false)
    }
  }, [loadAppointments, loadSlots])

  useEffect(() => {
    let active = true
    requireAuth(['lawyer']).then((user) => {
      if (!user || !active) return
      refreshAppointments().catch((loadError) => active && setError(loadError.message))
    })
    return () => { active = false }
  }, [refreshAppointments])

  async function addSlot(event) {
    event.preventDefault()
    setWorking(true)
    setError('')
    try {
      const response = await fetch(`${API}/api/v1/lawyer/availability`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${getAccessToken()}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          starts_at: new Date(startsAt).toISOString(),
          ends_at: new Date(endsAt).toISOString(),
          mode,
        }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'Unable to save availability.')
      setSlots((current) => [...current, data].sort((a, b) => a.starts_at.localeCompare(b.starts_at)))
      setStartsAt('')
      setEndsAt('')
    } catch (saveError) {
      setError(saveError.message)
    } finally {
      setWorking(false)
    }
  }

  async function removeSlot(slotId) {
    setWorking(true)
    setError('')
    try {
      const response = await fetch(`${API}/api/v1/lawyer/availability/${slotId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${getAccessToken()}` },
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'Unable to remove this slot.')
      setSlots((current) => current.filter((slot) => slot.id !== data.id))
    } catch (removeError) {
      setError(removeError.message)
    } finally {
      setWorking(false)
    }
  }

  async function decide(appointment, action, proposedSlotId = null) {
    setWorking(true)
    setError('')
    try {
      const response = await fetch(`${API}/api/v1/lawyer/appointments/${appointment.id}/decision`, {
        method: 'PATCH',
        headers: {
          Authorization: `Bearer ${getAccessToken()}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ action, proposed_slot_id: proposedSlotId }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'Unable to update appointment.')
      setAppointments((current) => current.map((item) => item.id === data.id ? data : item))
      await loadSlots()
    } catch (decisionError) {
      setError(decisionError.message)
    } finally {
      setWorking(false)
    }
  }

  return (
    <section className="lawyer-workflow-page">
      <div className="lawyer-workflow-heading">
        <h1>{t('legalWorkflow.appointmentsAvailability')}</h1>
        <button type="button" onClick={refreshAppointments}>{t('legalWorkflow.refresh')}</button>
      </div>
      <p>{t('legalWorkflow.configuredTimesOnly')}</p>
      {error && <p role="alert">{error}</p>}

      <section className="lawyer-workflow-item">
        <h2>{t('legalWorkflow.addAvailableTime')}</h2>
        <form className="lawyer-availability-form" onSubmit={addSlot}>
          <label>{t('legalWorkflow.startsAt')}<input type="datetime-local" value={startsAt} onChange={(event) => setStartsAt(event.target.value)} required /></label>
          <label>{t('legalWorkflow.endsAt')}<input type="datetime-local" value={endsAt} onChange={(event) => setEndsAt(event.target.value)} required /></label>
          <label>{t('legalWorkflow.mode')}<select value={mode} onChange={(event) => setMode(event.target.value)}><option value="online">{t('legalWorkflow.online')}</option><option value="in_person">{t('legalWorkflow.inPerson')}</option></select></label>
          <button type="submit" disabled={working}>{working ? t('legalWorkflow.saving') : t('legalWorkflow.addSlot')}</button>
        </form>
        <h3>{t('legalWorkflow.upcomingSlots')}</h3>
        {slots.length === 0 ? <p>{t('legalWorkflow.noFutureSlots')}</p> : slots.map((slot) => (
          <div className="lawyer-workflow-slot" key={slot.id}>
            <p>{new Date(slot.starts_at).toLocaleString()} · {slot.mode === 'online' ? t('legalWorkflow.online') : t('legalWorkflow.inPerson')}{slot.is_booked ? ` · ${t('legalWorkflow.booked')}` : ''}</p>
            {!slot.is_booked && <button type="button" disabled={working} onClick={() => removeSlot(slot.id)}>{t('legalWorkflow.removeSlot')}</button>}
          </div>
        ))}
      </section>

      <h2>{t('legalWorkflow.appointmentRequests')}</h2>
      {loading ? <p role="status">{t('legalWorkflow.loadingAppointments')}</p> : appointments.length === 0 ? (
        <p>{t('legalWorkflow.noAppointments')}</p>
      ) : appointments.map((appointment) => (
        <article className="lawyer-workflow-item" key={appointment.id}>
          <h3>{appointment.subject}</h3>
          <p><strong>{t('legalWorkflow.user')}:</strong> {appointment.requester || t('legalWorkflow.user')}</p>
          <p><strong>{t('legalWorkflow.concern')}:</strong> {appointment.description}</p>
          {appointment.legal_query && <p><strong>{t('legalWorkflow.linkedQuery')}:</strong> {appointment.legal_query}</p>}
          <p><strong>{t('legalWorkflow.requested')}:</strong> {new Date(appointment.starts_at).toLocaleString()} · {appointment.mode === 'online' ? t('legalWorkflow.online') : t('legalWorkflow.inPerson')}</p>
          <p><strong>{t('legalWorkflow.status')}:</strong> {t(`legalWorkflow.${appointment.status}`, { defaultValue: appointment.status.replaceAll('_', ' ') })}</p>
          {appointment.proposed_starts_at && <p><strong>{t('legalWorkflow.proposedTime')}:</strong> {new Date(appointment.proposed_starts_at).toLocaleString()}</p>}
          {appointment.status === 'pending_confirmation' && (
            <div className="lawyer-workflow-actions">
              <button disabled={working} onClick={() => decide(appointment, 'confirm')}>{t('legalWorkflow.confirm')}</button>
              <button disabled={working} onClick={() => decide(appointment, 'reject')}>{t('legalWorkflow.reject')}</button>
              <label>
                {t('legalWorkflow.proposeAnotherTime')}
                <select defaultValue="" onChange={(event) => event.target.value && decide(appointment, 'propose', Number(event.target.value))}>
                  <option value="">{t('legalWorkflow.chooseAvailableSlot')}</option>
                  {slots.filter((slot) => !slot.is_booked).map((slot) => (
                    <option key={slot.id} value={slot.id}>{new Date(slot.starts_at).toLocaleString()} · {slot.mode.replace('_', ' ')}</option>
                  ))}
                </select>
              </label>
            </div>
          )}
          {['confirmed', 'pending_confirmation', 'reschedule_proposed'].includes(appointment.status) && (
            <button disabled={working} onClick={() => decide(appointment, 'cancel')}>{t('legalWorkflow.cancelAppointment')}</button>
          )}
        </article>
      ))}
    </section>
  )
}

export default Consultations