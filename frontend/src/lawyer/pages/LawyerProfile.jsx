import { useEffect, useState } from 'react'
import { getAccessToken, requireAuth } from '../../user/authUtils'

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const emptyProfile = {
  full_name: '',
  specialization: '',
  experience_years: 0,
  city: '',
  languages: '',
  consultation_fee: '',
  biography: '',
  is_verified: false,
}

function LawyerProfile() {
  const [lawyer, setLawyer] = useState(null)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    let active = true
    requireAuth(['lawyer']).then(async (user) => {
      if (!user || !active) return
      try {
        const response = await fetch(`${API}/api/v1/lawyer/profile`, {
          headers: { Authorization: `Bearer ${getAccessToken()}` },
        })
        const data = await response.json().catch(() => ({}))
        if (!response.ok) throw new Error(data.detail || 'Unable to load profile.')
        if (active) setLawyer({ ...emptyProfile, ...data })
      } catch (loadError) {
        if (active) setError(loadError.message)
      } finally {
        if (active) setLoading(false)
      }
    })
    return () => { active = false }
  }, [])

  function handleChange(event) {
    const { name, value } = event.target
    setLawyer((current) => ({ ...current, [name]: value }))
  }

  async function handleSave(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setMessage('')
    try {
      const response = await fetch(`${API}/api/v1/lawyer/profile`, {
        method: 'PATCH',
        headers: {
          Authorization: `Bearer ${getAccessToken()}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          ...lawyer,
          experience_years: Number(lawyer.experience_years),
          consultation_fee: lawyer.consultation_fee === ''
            ? null
            : Number(lawyer.consultation_fee),
        }),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(data.detail || 'Unable to update profile.')
      setLawyer({ ...emptyProfile, ...data })
      setMessage('Profile updated.')
    } catch (saveError) {
      setError(saveError.message)
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <p role="status">Loading lawyer profile…</p>
  if (!lawyer) return <p role="alert">{error || 'Lawyer profile is unavailable.'}</p>

  return (
    <section className="lawyer-workflow-page">
      <h1>Professional profile</h1>
      <p>Recommendations use the profile information saved here.</p>
      <p>Credential verification: {lawyer.is_verified ? 'Verified' : 'Not verified'}</p>
      {error && <p role="alert">{error}</p>}
      {message && <p role="status">{message}</p>}
      <form className="lawyer-availability-form" onSubmit={handleSave}>
        <label>Full name<input name="full_name" value={lawyer.full_name} onChange={handleChange} required maxLength={150} /></label>
        <label>Specialization<input name="specialization" value={lawyer.specialization} onChange={handleChange} required maxLength={100} /></label>
        <label>Years of experience<input type="number" name="experience_years" min="0" max="80" value={lawyer.experience_years} onChange={handleChange} required /></label>
        <label>City<input name="city" value={lawyer.city || ''} onChange={handleChange} maxLength={150} /></label>
        <label>Languages<input name="languages" value={lawyer.languages || ''} onChange={handleChange} maxLength={255} /></label>
        <label>Consultation fee<input type="number" name="consultation_fee" min="0" step="0.01" value={lawyer.consultation_fee ?? ''} onChange={handleChange} /></label>
        <label>Profile description<textarea name="biography" value={lawyer.biography || ''} onChange={handleChange} maxLength={5000} rows={5} /></label>
        <button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save profile'}</button>
      </form>
    </section>
  )
}

export default LawyerProfile