
import { useState } from 'react'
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

function Profile() {
  const [profile, setProfile] = useState(() => {
    try {
      const saved = sessionStorage.getItem('NyayaMargaProfile')
      return saved ? { ...emptyProfile, ...JSON.parse(saved) } : emptyProfile
    } catch {
      return emptyProfile
    }
  })

  const [message, setMessage] = useState('')

  const handleChange = (e) => {
    setProfile({ ...profile, [e.target.name]: e.target.value })
    setMessage('')
  }

  const handleSubmit = (e) => {
    e.preventDefault()

    try {
      sessionStorage.setItem('NyayaMargaProfile', JSON.stringify(profile))
      setMessage('Profile saved for this browser session.')
    } catch {
      setMessage('Unable to save the profile. Please try again.')
    }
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
              />
            </div>

            <div className="profile-field profile-full-width">
              <label htmlFor="language">Preferred language</label>
              <select
                id="language"
                name="language"
                value={profile.language}
                onChange={handleChange}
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
              <button type="submit" className="profile-save">
                Save Profile
              </button>
              <button
                type="button"
                className="profile-cancel"
                onClick={() => {
                  try {
                    const saved = sessionStorage.getItem('NyayaMargaProfile')
                    setProfile(
                      saved
                        ? { ...emptyProfile, ...JSON.parse(saved) }
                        : emptyProfile
                    )
                    setMessage('')
                  } catch {
                    setMessage('Unable to reload the saved profile.')
                  }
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
            Prototype only: profile details are stored in session storage
            for this browser session. Backend storage and account linking
            will be added later.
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
