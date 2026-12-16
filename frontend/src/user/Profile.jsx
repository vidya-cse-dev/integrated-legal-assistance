
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { API_BASE } from './apiBase.js'
import { getAccessToken } from './authUtils.js'
import { removeAuthItem } from '../authStorage.js'
import PublicPageNavbar from '../components/PublicPageNavbar'
import './Profile.css'

const emptyProfile = {
  fullName: '',
  email: '',
  phone: '',
  address: '',
  city: '',
  state: '',
  language: 'English',
}

function fromApiProfile(data) {
  return {
    fullName: data.full_name || '',
    email: data.email || '',
    phone: data.phone || '',
    address: data.address || '',
    city: data.city || '',
    state: data.state || '',
    language: data.preferred_language || 'English',
  }
}

function readLegacyProfile() {
  try {
    const saved = sessionStorage.getItem('NyayaMargaProfile')
    return saved ? { ...emptyProfile, ...JSON.parse(saved) } : null
  } catch {
    return null
  }
}

async function saveProfileToApi(token, profile) {
  const response = await fetch(`${API_BASE}/api/v1/auth/profile`, {
    method: 'PUT',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({
      full_name: profile.fullName,
      email: profile.email,
      phone: profile.phone,
      address: profile.address,
      city: profile.city,
      state: profile.state,
      preferred_language: profile.language,
    }),
  })
  const result = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(result.detail || 'Unable to save your profile.')
  }
  return fromApiProfile(result)
}

function Profile() {
  const { t, i18n } = useTranslation()
  const [profile, setProfile] = useState(() => readLegacyProfile() || emptyProfile)
  const [savedProfile, setSavedProfile] = useState(emptyProfile)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const saveTimer = useRef(null)

  useEffect(() => {
    let active = true
    const token = getAccessToken()

    if (!token) {
      window.location.replace('/auth.html')
      return undefined
    }

    fetch(`${API_BASE}/api/v1/auth/profile`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        const result = await response.json().catch(() => ({}))
        if (!response.ok) {
          if (response.status === 401) {
            removeAuthItem('access_token')
            removeAuthItem('account_role')
            window.location.replace('/auth.html')
          }
          throw new Error(result.detail || 'Unable to load your profile.')
        }
        return fromApiProfile(result)
      })
      .then(async result => {
        if (active) {
          const legacyProfile = readLegacyProfile()
          const hasBackendDetails = Boolean(
            result.phone || result.address || result.city || result.state
          )
          if (legacyProfile && !hasBackendDetails) {
            const restored = {
              ...result,
              ...Object.fromEntries(
                Object.entries(legacyProfile).filter(([, value]) => value !== '')
              ),
            }
            setProfile(restored)
            setSavedProfile(restored)
            try {
              const saved = await saveProfileToApi(token, restored)
              if (active) {
                setProfile(saved)
                setSavedProfile(saved)
                sessionStorage.removeItem('NyayaMargaProfile')
                setMessage(i18n.t('profilePage.migrated'))
              }
            } catch (error) {
              if (active) {
                setMessage(i18n.t('profilePage.migrationFailed', { error: error.message }))
              }
            }
            return
          }
          setProfile(result)
          setSavedProfile(result)
        }
      })
      .catch(error => {
        if (active) setMessage(error.message || 'Unable to load your profile.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => {
      active = false
      if (saveTimer.current !== null) window.clearTimeout(saveTimer.current)
    }
  }, [i18n])

  async function saveProfile(profileToSave) {
    const token = getAccessToken()
    if (!token) {
      window.location.replace('/auth.html')
      return
    }

    setSaving(true)
    setMessage(t('profilePage.saving'))
    try {
      const saved = await saveProfileToApi(token, profileToSave)
      setSavedProfile(saved)
      sessionStorage.removeItem('NyayaMargaProfile')
      setMessage(t('profilePage.saved'))
    } catch (error) {
      setMessage(error.message || 'Unable to save your profile. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  const handleChange = (e) => {
    const nextProfile = { ...profile, [e.target.name]: e.target.value }
    setProfile(nextProfile)
    setMessage(t('profilePage.autoSave'))
    if (saveTimer.current !== null) window.clearTimeout(saveTimer.current)
    saveTimer.current = window.setTimeout(() => {
      saveTimer.current = null
      void saveProfile(nextProfile)
    }, 700)
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    if (saveTimer.current !== null) window.clearTimeout(saveTimer.current)
    saveTimer.current = null
    void saveProfile(profile)
  }

  return (
    <div className="profile-page">
      <PublicPageNavbar activePage="profile" />

      <main className="profile-container">
        <div className="profile-heading">
          <span className="profile-tag">{t('profilePage.eyebrow')}</span>
          <h1>{t('profilePage.title')}</h1>
          <p>{t('profilePage.description')}</p>
        </div>

        <section className="profile-card">
          <div className="profile-card-heading">
            <div className="profile-avatar">
              {profile.fullName.trim()
                ? profile.fullName.trim().charAt(0).toUpperCase()
                : 'U'}
            </div>
            <div>
              <h2>{t('profilePage.personalInformation')}</h2>
              <p>{t('profilePage.enterDetails')}</p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="profile-form">
            <div className="profile-field">
              <label htmlFor="fullName">{t('profilePage.fullName')} *</label>
              <input
                id="fullName"
                name="fullName"
                value={profile.fullName}
                onChange={handleChange}
                placeholder={t('profilePage.enterFullName')}
                autoComplete="name"
                disabled={loading || saving}
                required
              />
            </div>

            <div className="profile-field">
              <label htmlFor="email">{t('profilePage.email')} *</label>
              <input
                id="email"
                name="email"
                type="email"
                value={profile.email}
                onChange={handleChange}
                placeholder={t('profilePage.emailPlaceholder')}
                autoComplete="email"
                disabled={loading || saving}
                required
              />
            </div>

            <div className="profile-field">
              <label htmlFor="phone">{t('profilePage.phone')} *</label>
              <input
                id="phone"
                name="phone"
                type="tel"
                value={profile.phone}
                onChange={handleChange}
                placeholder={t('profilePage.enterPhone')}
                autoComplete="tel"
                pattern="[0-9+\-\s()]{7,20}"
                title={t('profilePage.validPhone')}
                disabled={loading || saving}
                required
              />
            </div>

            <div className="profile-field profile-full-width">
              <label htmlFor="address">{t('profilePage.address')}</label>
              <input
                id="address"
                name="address"
                value={profile.address}
                onChange={handleChange}
                placeholder={t('profilePage.addressPlaceholder')}
                autoComplete="street-address"
                disabled={loading || saving}
              />
            </div>

            <div className="profile-field">
              <label htmlFor="city">{t('profilePage.city')}</label>
              <input
                id="city"
                name="city"
                value={profile.city}
                onChange={handleChange}
                placeholder={t('profilePage.enterCity')}
                autoComplete="address-level2"
                disabled={loading || saving}
              />
            </div>

            <div className="profile-field">
              <label htmlFor="state">{t('profilePage.state')}</label>
              <input
                id="state"
                name="state"
                value={profile.state}
                onChange={handleChange}
                placeholder={t('profilePage.enterState')}
                autoComplete="address-level1"
                disabled={loading || saving}
              />
            </div>

            <div className="profile-field profile-full-width">
              <label htmlFor="language">{t('profilePage.preferredLanguage')}</label>
              <select
                id="language"
                name="language"
                value={profile.language}
                onChange={handleChange}
                disabled={loading || saving}
              >
                <option value="English">{t('profilePage.english')}</option>
                <option value="Kannada">{t('profilePage.kannada')}</option>
                <option value="Hindi">{t('profilePage.hindi')}</option>
                <option value="Tamil">{t('profilePage.tamil')}</option>
                <option value="Telugu">{t('profilePage.telugu')}</option>
                <option value="Other">{t('profilePage.other')}</option>
              </select>
            </div>

            <div className="profile-full-width profile-actions">
              <button type="submit" className="profile-save" disabled={loading || saving}>
                {saving ? t('profilePage.saving') : t('profilePage.save')}
              </button>
              <button
                type="button"
                className="profile-cancel"
                disabled={loading || saving}
                onClick={() => {
                  if (saveTimer.current !== null) window.clearTimeout(saveTimer.current)
                  saveTimer.current = null
                  setProfile(savedProfile)
                  setMessage(t('profilePage.resetDone'))
                }}
              >
                {t('profilePage.reset')}
              </button>
            </div>
          </form>

          {message && (
            <p className="profile-message" role="status">{message}</p>
          )}

          <p className="profile-note">
            {t('profilePage.note')}
          </p>
        </section>
      </main>

      <footer className="profile-footer">
        NyayaMarga · {t('brand.tagline')}.
      </footer>
    </div>
  )
}

export default Profile
