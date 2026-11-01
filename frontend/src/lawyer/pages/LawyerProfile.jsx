import { useEffect, useState } from 'react'

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const MAX_PHOTO_SIZE = 5 * 1024 * 1024

const defaultProfile = {
  name: '',
  specialization: '',
  experience: '',
  location: '',
  languages: '',
  availability: 'Available',
}

function LawyerProfile() {
  const [cachedLawyer] = useState(() => {
    try {
      const savedProfile = localStorage.getItem('lawyerProfile')
      return savedProfile
        ? { ...defaultProfile, ...JSON.parse(savedProfile) }
        : defaultProfile
    } catch {
      return defaultProfile
    }
  })

  const [lawyer, setLawyer] = useState(cachedLawyer)
  const [isEditing, setIsEditing] = useState(true)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [photoUrl, setPhotoUrl] = useState('')
  const [photoFile, setPhotoFile] = useState(null)
  const [photoPreview, setPhotoPreview] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    const token = sessionStorage.getItem('access_token')
    if (!token) {
      window.location.replace('/auth.html')
      return undefined
    }

    let active = true
    fetch(`${API_BASE}/lawyer/profile`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        const result = await response.json().catch(() => ({}))
        if (!response.ok) {
          throw new Error(result.detail || 'Unable to load your lawyer profile.')
        }
        return result
      })
      .then(result => {
        if (!active) return
        setLawyer({ ...defaultProfile, ...result })
        setPhotoUrl(result.photo_url ? new URL(result.photo_url, API_BASE).toString() : '')
        if (result.id) setIsEditing(false)
      })
      .catch(error => {
        if (active) setMessage(error.message || 'Unable to load your lawyer profile.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!photoFile) {
      setPhotoPreview('')
      return undefined
    }
    const previewUrl = URL.createObjectURL(photoFile)
    setPhotoPreview(previewUrl)
    return () => URL.revokeObjectURL(previewUrl)
  }, [photoFile])

  function handleChange(event) {
    const { name, value } = event.target

    setLawyer((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  function handlePhotoChange(event) {
    const file = event.target.files?.[0] || null
    if (!file) {
      setPhotoFile(null)
      return
    }
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setMessage('Choose a JPG, PNG, or WebP image.')
      event.target.value = ''
      return
    }
    if (file.size > MAX_PHOTO_SIZE) {
      setMessage('Profile photos must be 5 MB or smaller.')
      event.target.value = ''
      return
    }
    setMessage('')
    setPhotoFile(file)
  }

  async function handleSave(event) {
    event.preventDefault()
    const token = sessionStorage.getItem('access_token')
    if (!token) {
      window.location.replace('/auth.html')
      return
    }

    setSaving(true)
    setMessage('Saving profile…')
    try {
      const profileResponse = await fetch(`${API_BASE}/lawyer/profile`, {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(lawyer),
      })
      const savedProfile = await profileResponse.json().catch(() => ({}))
      if (!profileResponse.ok) {
        throw new Error(savedProfile.detail || 'Unable to save your profile.')
      }
      setLawyer({ ...defaultProfile, ...savedProfile })

      if (photoFile) {
        const formData = new FormData()
        formData.append('file', photoFile)
        const photoResponse = await fetch(`${API_BASE}/lawyer/profile/photo`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` },
          body: formData,
        })
        const photoResult = await photoResponse.json().catch(() => ({}))
        if (!photoResponse.ok) {
          throw new Error(photoResult.detail || 'Unable to upload the profile photo.')
        }
        setPhotoUrl(new URL(photoResult.photo_url, API_BASE).toString())
        setPhotoFile(null)
      } else if (savedProfile.photo_url) {
        setPhotoUrl(new URL(savedProfile.photo_url, API_BASE).toString())
      }

      localStorage.removeItem('lawyerProfile')
      setIsEditing(false)
      setMessage('Profile saved. It is now visible in lawyer search.')
    } catch (error) {
      setMessage(error.message || 'Unable to save the profile. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  function handleEdit() {
    setIsEditing(true)
    setMessage('')
  }

  return (
    <div>
      <h1>My Professional Profile</h1>
      <p>Manage your professional information.</p>

      {message && <p role="status">{message}</p>}
      {loading && <p role="status">Loading profile…</p>}

      {isEditing && !loading ? (
        <form onSubmit={handleSave}>
          <section className="lawyer-photo-editor" aria-label="Profile photo">
            <div className="lawyer-profile-photo">
              {photoPreview || photoUrl ? (
                <img src={photoPreview || photoUrl} alt="Lawyer profile" />
              ) : (
                <span aria-hidden="true">{lawyer.name.trim().charAt(0).toUpperCase() || 'L'}</span>
              )}
            </div>
            <div>
              <label htmlFor="lawyer-photo">Profile photo</label>
              <input
                id="lawyer-photo"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={handlePhotoChange}
              />
              <small>JPG, PNG, or WebP. Maximum 5 MB.</small>
            </div>
          </section>
          <div>
            <label htmlFor="name">Full Name</label>
            <br />
            <input
              id="name"
              name="name"
              type="text"
              value={lawyer.name}
              onChange={handleChange}
              disabled={saving}
              required
            />
          </div>

          <br />

          <div>
            <label htmlFor="specialization">Legal Specialization</label>
            <br />
            <input
              id="specialization"
              name="specialization"
              type="text"
              value={lawyer.specialization}
              onChange={handleChange}
              placeholder="e.g. Family Law"
              disabled={saving}
              required
            />
          </div>

          <br />

          <div>
            <label htmlFor="experience">Years of Experience</label>
            <br />
            <input
              id="experience"
              name="experience"
              type="number"
              min="0"
              value={lawyer.experience}
              onChange={handleChange}
              disabled={saving}
              required
            />
          </div>

          <br />

          <div>
            <label htmlFor="location">Location</label>
            <br />
            <input
              id="location"
              name="location"
              type="text"
              value={lawyer.location}
              onChange={handleChange}
              placeholder="e.g. Bengaluru"
              disabled={saving}
              required
            />
          </div>

          <br />

          <div>
            <label htmlFor="languages">Languages Spoken</label>
            <br />
            <input
              id="languages"
              name="languages"
              type="text"
              value={lawyer.languages}
              onChange={handleChange}
              placeholder="e.g. English, Kannada"
              disabled={saving}
              required
            />
          </div>

          <br />

          <div>
            <label htmlFor="availability">Availability</label>
            <br />
            <select
              id="availability"
              name="availability"
              value={lawyer.availability}
              onChange={handleChange}
              disabled={saving}
            >
              <option value="Available">Available</option>
              <option value="Busy">Busy</option>
              <option value="Unavailable">Unavailable</option>
            </select>
          </div>

          <br />

          <button type="submit" disabled={saving}>
            {saving ? 'Saving…' : 'Save Profile'}
          </button>
        </form>
      ) : (
        <div>
          <div className="lawyer-profile-photo lawyer-profile-photo-readonly">
            {photoUrl ? (
              <img src={photoUrl} alt={`${lawyer.name} profile`} />
            ) : (
              <span aria-hidden="true">{lawyer.name.trim().charAt(0).toUpperCase() || 'L'}</span>
            )}
          </div>
          <p><strong>Full Name:</strong> {lawyer.name}</p>
          <p><strong>Specialization:</strong> {lawyer.specialization}</p>
          <p><strong>Experience:</strong> {lawyer.experience} years</p>
          <p><strong>Location:</strong> {lawyer.location}</p>
          <p><strong>Languages:</strong> {lawyer.languages}</p>
          <p><strong>Availability:</strong> {lawyer.availability}</p>

          <button onClick={handleEdit}>Edit Profile</button>
        </div>
      )}
    </div>
  )
}

export default LawyerProfile