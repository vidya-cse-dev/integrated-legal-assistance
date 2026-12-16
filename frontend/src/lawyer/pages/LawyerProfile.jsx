import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getAccessToken } from '../../user/authUtils.js'
import './LawyerProfile.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

const emptyProfile = {
  name: '',
  specialization: '',
  experience: 0,
  location: '',
  languages: '',
  availability: 'Available',
  consultation_fee: '0.00',
  practice_level: 'licensed',
  supervisor_name: '',
}

async function readResponse(response) {
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    throw new Error(body?.detail || 'Unable to save your profile.')
  }
  return body
}

function LawyerProfile() {
  const { t } = useTranslation()
  const token = getAccessToken()
  const [lawyer, setLawyer] = useState(emptyProfile)
  const [photoUrl, setPhotoUrl] = useState('')
  const [photoAttribution, setPhotoAttribution] = useState('')
  const [photoFile, setPhotoFile] = useState(null)
  const [previewUrl, setPreviewUrl] = useState('')
  const previewUrlRef = useRef('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    fetch(`${API_BASE}/api/v1/lawyer/profile`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(readResponse)
      .then((profile) => {
        if (!active) return
        setLawyer({
          name: profile.name || '',
          specialization: profile.specialization || '',
          experience: profile.experience ?? 0,
          location: profile.location || '',
          languages: profile.languages || '',
          availability: profile.availability || 'Available',
          consultation_fee: String(profile.consultation_fee ?? 0),
          practice_level: profile.practice_level || 'licensed',
          supervisor_name: profile.supervisor_name || '',
        })
        setPhotoUrl(profile.photo_url || '')
        setPhotoAttribution(profile.photo_attribution || '')
      })
      .catch((failure) => {
        if (active) setError(failure.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [token])

  useEffect(() => () => {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
  }, [])

  function handleChange(event) {
    const { name, value } = event.target
    setLawyer((previous) => ({
      ...previous,
      [name]: value,
      ...(name === 'practice_level' && value === 'licensed'
        ? { supervisor_name: '' }
        : {}),
    }))
  }

  function handlePhotoChange(event) {
    const file = event.target.files?.[0] || null
    setError('')
    setMessage('')
    if (file && file.size > 5 * 1024 * 1024) {
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = ''
      setPreviewUrl('')
      setPhotoFile(null)
      setError(t('lawyerPages.photoTooLarge'))
      event.target.value = ''
      return
    }
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
    previewUrlRef.current = file ? URL.createObjectURL(file) : ''
    setPreviewUrl(previewUrlRef.current)
    setPhotoFile(file)
  }

  async function handleSave(event) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setMessage('')
    try {
      await readResponse(await fetch(`${API_BASE}/api/v1/lawyer/profile`, {
        method: 'PUT',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          ...lawyer,
          experience: Number(lawyer.experience),
          consultation_fee: Number(lawyer.consultation_fee),
        }),
      }))

      if (photoFile) {
        const formData = new FormData()
        formData.append('file', photoFile)
        const result = await readResponse(await fetch(`${API_BASE}/api/v1/lawyer/profile/photo`, {
          method: 'PUT',
          headers: { Authorization: `Bearer ${token}` },
          body: formData,
        }))
        setPhotoUrl(result.photo_url)
        setPhotoAttribution(result.photo_attribution || '')
        setPhotoFile(null)
        if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
        previewUrlRef.current = ''
        setPreviewUrl('')
      }
      setMessage(t('lawyerPages.profileSaved'))
    } catch (failure) {
      setError(failure.message)
    } finally {
      setSaving(false)
    }
  }

  async function removePhoto() {
    setError('')
    setMessage('')
    try {
      await readResponse(await fetch(`${API_BASE}/api/v1/lawyer/profile/photo`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      }))
      setPhotoUrl('')
      setPhotoAttribution('')
      setPhotoFile(null)
      if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
      previewUrlRef.current = ''
      setPreviewUrl('')
      setMessage(t('lawyerPages.photoRemoved'))
    } catch (failure) {
      setError(failure.message)
    }
  }

  const displayedPhoto = previewUrl || (photoUrl ? `${API_BASE}${photoUrl}` : '')
  const initials = lawyer.name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase()

  if (loading) {
    return <p className="lawyer-profile-status" role="status">{t('lawyerPages.loadingProfile')}</p>
  }

  return (
    <section className="lawyer-profile">
      <header className="lawyer-profile-heading">
        <div>
          <span className="lawyer-profile-eyebrow">{t('lawyerPages.publicDirectory')}</span>
          <h1>{t('lawyerPages.professionalProfile')}</h1>
          <p>{t('lawyerPages.updateDirectoryDetails')}</p>
          <p className="lawyer-profile-note">{t('lawyerPages.juniorProfileNotice')}</p>
        </div>
      </header>

      {message && <p className="lawyer-profile-message" role="status">{message}</p>}
      {error && <p className="lawyer-profile-error" role="alert">{error}</p>}

      <form className="lawyer-profile-form" onSubmit={handleSave}>
        <section className="lawyer-photo-section" aria-labelledby="lawyer-photo-title">
          <div className="lawyer-profile-photo">
            {displayedPhoto
              ? <img src={displayedPhoto} alt={t('lawyerPages.profilePhotoAlt', { name: lawyer.name || t('auth.lawyer') })} />
              : <span aria-hidden="true">{initials || 'LP'}</span>}
          </div>
          <div className="lawyer-photo-controls">
            <h2 id="lawyer-photo-title">{t('lawyerPages.profilePhoto')}</h2>
            <p>{t('lawyerPages.photoRequirements')}</p>
            {photoUrl && photoAttribution && !previewUrl && (
              <p className="generated-photo-attribution" role="note">
                {t('lawyerPages.generatedPortraitNotice')}{' '}
                {t('lawyerPages.photoBy')}{' '}
                <a href="https://generated.photos" target="_blank" rel="noreferrer">
                  Generated Photos
                </a>.
              </p>
            )}
            <label className="lawyer-photo-upload">
              {t('lawyerPages.choosePhoto')}
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={handlePhotoChange}
              />
            </label>
            {(photoUrl || photoFile) && (
              <button type="button" className="lawyer-photo-remove" onClick={removePhoto}>
                {t('lawyerPages.removePhoto')}
              </button>
            )}
          </div>
        </section>

        <div className="lawyer-profile-fields">
          <label>
            {t('profilePage.fullName')}
            <input name="name" value={lawyer.name} onChange={handleChange} required minLength="2" maxLength="150" />
          </label>
          <label>
            {t('lawyerPages.legalSpecialization')}
            <input name="specialization" value={lawyer.specialization} onChange={handleChange} required minLength="2" maxLength="100" />
          </label>
          <label>
            {t('directory.experience')}
            <input name="experience" type="number" min="0" max="80" value={lawyer.experience} onChange={handleChange} required />
          </label>
          <label>
            {t('lawyerPages.consultationFee')}
            <input
              name="consultation_fee"
              type="number"
              min="0"
              max="99999999.99"
              step="0.01"
              value={lawyer.consultation_fee}
              onChange={handleChange}
              required
            />
          </label>
          <label>
            {t('lawyerPages.practiceLevel')}
            <select name="practice_level" value={lawyer.practice_level} onChange={handleChange}>
              <option value="licensed">{t('lawyerPages.practiceLicensed')}</option>
              <option value="junior">{t('lawyerPages.practiceJunior')}</option>
              <option value="intern">{t('lawyerPages.practiceIntern')}</option>
            </select>
          </label>
          {lawyer.practice_level !== 'licensed' && (
            <label>
              {t('lawyerPages.supervisorName')}
              <input
                name="supervisor_name"
                value={lawyer.supervisor_name}
                onChange={handleChange}
                required
                minLength="2"
                maxLength="150"
              />
            </label>
          )}
          <label>
            {t('profilePage.city')}
            <input name="location" value={lawyer.location} onChange={handleChange} required minLength="2" maxLength="100" />
          </label>
          <label className="lawyer-profile-languages">
            {t('lawyerPages.languagesSpoken')}
            <input name="languages" value={lawyer.languages} onChange={handleChange} required minLength="2" maxLength="255" placeholder={t('lawyerPages.languagesPlaceholder')} />
          </label>
          <label>
            Availability
            <select name="availability" value={lawyer.availability} onChange={handleChange}>
              <option value="Available">{t('lawyerPages.available')}</option>
              <option value="Busy">{t('lawyerPages.busy')}</option>
              <option value="Unavailable">{t('lawyerPages.unavailable')}</option>
            </select>
          </label>
        </div>

        <div className="lawyer-profile-actions">
          <button type="submit" disabled={saving}>
            {saving ? t('profilePage.saving') : t('lawyerPages.saveProfile')}
          </button>
        </div>
      </form>
    </section>
  )
}

export default LawyerProfile