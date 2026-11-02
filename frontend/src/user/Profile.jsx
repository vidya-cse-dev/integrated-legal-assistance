
import { useEffect, useRef, useState } from 'react'
import './Profile.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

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
  const [profile, setProfile] = useState(() => readLegacyProfile() || emptyProfile)
  const [savedProfile, setSavedProfile] = useState(emptyProfile)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState('')
  const saveTimer = useRef(null)

  useEffect(() => {
    let active = true
    const token = sessionStorage.getItem('access_token')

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
            sessionStorage.removeItem('access_token')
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
                setMessage('Your saved details were moved to your account.')
              }
            } catch (error) {
              if (active) {
                setMessage(`Existing browser-saved details could not be uploaded: ${error.message}`)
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
  }, [])

  async function saveProfile(profileToSave) {
    const token = sessionStorage.getItem('access_token')
    if (!token) {
      window.location.replace('/auth.html')
      return
    }

    setSaving(true)
    setMessage('Saving profile…')
    try {
      const saved = await saveProfileToApi(token, profileToSave)
      setSavedProfile(saved)
      sessionStorage.removeItem('NyayaMargaProfile')
      setMessage('Profile saved to your account.')
    } catch (error) {
      setMessage(error.message || 'Unable to save your profile. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  const handleChange = (e) => {
    const nextProfile = { ...profile, [e.target.name]: e.target.value }
    setProfile(nextProfile)
    setMessage('Changes will save automatically.')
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
      <nav className="profile-nav">
        <a href="/" className="profile-brand">NyayaMarga</a>
        <div className="profile-nav-links">
          <a
  href={
    sessionStorage.getItem("access_token")
      ? "/dashboard.html"
      : "/"
  }
>
  Home
</a>
          <a href="/lawyers.html">Find Lawyers</a>
          <a href="/auth.html">Account</a>
        </div>
      </nav>

      <main className="profile-container">
        <div className="profile-heading">
          <span className="profile-tag">YOUR ACCOUNT</span>
          <h1>My Profile</h1>
          <p>Manage your details to make consultation requests easier.</p>
        </div>

        <section className="profile-card">
          <div className="profile-card-heading">
            <div className="profile-avatar">
              {profile.fullName.trim()
                ? profile.fullName.trim().charAt(0).toUpperCase()
                : 'U'}
            </div>
            <div>
              <h2>Personal Information</h2>
              <p>Enter your details below.</p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="profile-form">
            <div className="profile-field">
              <label htmlFor="fullName">Full name *</label>
              <input
                id="fullName"
                name="fullName"
                value={profile.fullName}
                onChange={handleChange}
                placeholder="Enter your full name"
                autoComplete="name"
                disabled={loading || saving}
                required
              />
            </div>

            <div className="profile-field">
              <label htmlFor="email">Email address *</label>
              <input
                id="email"
                name="email"
                type="email"
                value={profile.email}
                onChange={handleChange}
                placeholder="you@example.com"
                autoComplete="email"
                disabled={loading || saving}
                required
              />
            </div>

            <div className="profile-field">
              <label htmlFor="phone">Phone number *</label>
              <input
                id="phone"
                name="phone"
                type="tel"
                value={profile.phone}
                onChange={handleChange}
                placeholder="Enter your phone number"
                autoComplete="tel"
                pattern="[0-9+\-\s()]{7,20}"
                title="Enter a valid phone number"
                disabled={loading || saving}
                required
              />
            </div>

            <div className="profile-field profile-full-width">
              <label htmlFor="address">Address</label>
              <input
                id="address"
                name="address"
                value={profile.address}
                onChange={handleChange}
                placeholder="House number, street or locality"
                autoComplete="street-address"
                disabled={loading || saving}
              />
            </div>

            <div className="profile-field">
              <label htmlFor="city">City</label>
              <input
                id="city"
                name="city"
                value={profile.city}
                onChange={handleChange}
                placeholder="Enter your city"
                autoComplete="address-level2"
                disabled={loading || saving}
              />
            </div>

            <div className="profile-field">
              <label htmlFor="state">State</label>
              <input
                id="state"
                name="state"
                value={profile.state}
                onChange={handleChange}
                placeholder="Enter your state"
                autoComplete="address-level1"
                disabled={loading || saving}
              />
            </div>

            <div className="profile-field profile-full-width">
              <label htmlFor="language">Preferred language</label>
              <select
                id="language"
                name="language"
                value={profile.language}
                onChange={handleChange}
                disabled={loading || saving}
              >
                <option>English</option>
                <option>Kannada</option>
                <option>Hindi</option>
                <option>Tamil</option>
                <option>Telugu</option>
                <option>Other</option>
              </select>
            </div>

            <div className="profile-full-width profile-actions">
              <button type="submit" className="profile-save" disabled={loading || saving}>
                {saving ? 'Saving…' : 'Save Profile'}
              </button>
              <button
                type="button"
                className="profile-cancel"
                disabled={loading || saving}
                onClick={() => {
                  if (saveTimer.current !== null) window.clearTimeout(saveTimer.current)
                  saveTimer.current = null
                  setProfile(savedProfile)
                  setMessage('Changes reset to the last saved profile.')
                }}
              >
                Reset Changes
              </button>
            </div>
          </form>

          {message && (
            <p className="profile-message" role="status">{message}</p>
          )}

          <p className="profile-note">
            Profile details are saved to your account and available whenever you sign in.
          </p>
        </section>
      </main>

      <footer className="profile-footer">
        NyayaMarga· Your Legal Companion.
      </footer>
    </div>
  )
}

export default Profile
