import { useState } from 'react'

const defaultProfile = {
  name: '',
  specialization: '',
  experience: '',
  location: '',
  languages: '',
  availability: 'Available',
}

function LawyerProfile() {
  const [lawyer, setLawyer] = useState(() => {
    try {
      const savedProfile = localStorage.getItem('lawyerProfile')
      return savedProfile
        ? { ...defaultProfile, ...JSON.parse(savedProfile) }
        : defaultProfile
    } catch {
      return defaultProfile
    }
  })

  const [isEditing, setIsEditing] = useState(() => {
    return localStorage.getItem('lawyerProfile') === null
  })

  const [message, setMessage] = useState('')

  function handleChange(event) {
    const { name, value } = event.target

    setLawyer((previous) => ({
      ...previous,
      [name]: value,
    }))
  }

  function handleSave(event) {
    event.preventDefault()

    try {
      localStorage.setItem('lawyerProfile', JSON.stringify(lawyer))
      setIsEditing(false)
      setMessage('Profile saved successfully!')
    } catch {
      setMessage('Unable to save the profile. Please try again.')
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

      {isEditing ? (
        <form onSubmit={handleSave}>
          <div>
            <label htmlFor="name">Full Name</label>
            <br />
            <input
              id="name"
              name="name"
              type="text"
              value={lawyer.name}
              onChange={handleChange}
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
            >
              <option value="Available">Available</option>
              <option value="Busy">Busy</option>
              <option value="Unavailable">Unavailable</option>
            </select>
          </div>

          <br />

          <button type="submit">Save Profile</button>
        </form>
      ) : (
        <div>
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