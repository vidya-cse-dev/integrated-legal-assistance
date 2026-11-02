import { useState } from 'react'
import './Consultation.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')
const LEGAL_CATEGORIES = [
  'General',
  'Family Law',
  'Property Law',
  'Consumer Rights',
  'Cyber Law',
  'Employment Law',
  'Criminal Law',
]

async function readApiResponse(response) {
  const body = await response.text()
  let result
  try {
    result = body ? JSON.parse(body) : {}
  } catch {
    result = { detail: body }
  }
  if (!response.ok) {
    throw new Error(result.detail || 'Unable to submit consultation request.')
  }
  return result
}

function initialCategory(specialization) {
  return LEGAL_CATEGORIES.includes(specialization) ? specialization : 'General'
}

function Consultation() {
  const [selectedLawyer] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem('selectedLawyer') || 'null')
    } catch {
      return null
    }
  })

  const [form, setForm] = useState({
    name: '',
    email: '',
    phone: '',
    subject: 'Legal consultation',
    category: initialCategory(selectedLawyer?.specialization),
    date: '',
    details: '',
  })
  const [submitted, setSubmitted] = useState(false)
  const [submissionError, setSubmissionError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [submittedToBackend, setSubmittedToBackend] = useState(false)
  const today = new Date().toLocaleDateString('en-CA')

  function handleChange(event) {
    const { name, value } = event.target
    setForm((previous) => ({ ...previous, [name]: value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setSubmissionError('')

    const token = sessionStorage.getItem('access_token')
    if (selectedLawyer?.source === 'recommendation' && !token) {
      setSubmissionError('Please sign in before requesting a consultation.')
      return
    }

    const request = {
      ...form,
      lawyer_id: selectedLawyer?.id ?? null,
      lawyer_name: selectedLawyer?.name ?? null,
      status: 'submission',
      created_at: new Date().toISOString(),
    }

    if (token) {
      setSubmitting(true)
      try {
        const response = await fetch(`${API_BASE}/api/v1/consultations`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            lawyer_id: request.lawyer_id,
            subject: `${form.category}: ${form.subject.trim()}`.slice(0, 200),
            description: form.details.trim(),
            contact_name: form.name.trim(),
            contact_email: form.email.trim(),
            contact_phone: form.phone.trim(),
            requested_date: new Date(`${form.date}T12:00:00`).toISOString(),
          }),
        })
        await readApiResponse(response)
        setSubmittedToBackend(true)
      } catch (error) {
        setSubmissionError(
          error.message || 'Could not connect to the backend. Please try again.'
        )
        return
      } finally {
        setSubmitting(false)
      }
    } else {
      setSubmittedToBackend(false)
    }

    let existing
    try {
      existing = JSON.parse(sessionStorage.getItem('Consultations') || '[]')
      if (!Array.isArray(existing)) existing = []
    } catch {
      existing = []
    }
    sessionStorage.setItem(
      'Consultations',
      JSON.stringify([...existing, request])
    )
    setSubmitted(true)
  }

  function resetForm() {
    setForm({
      name: '',
      email: '',
      phone: '',
      subject: 'Legal consultation',
      category: initialCategory(selectedLawyer?.specialization),
      date: '',
      details: '',
    })
    setSubmissionError('')
    setSubmittedToBackend(false)
    setSubmitted(false)
  }

  return (
    <div className="consultation-page">
      <header className="consult-nav">
        <a className="consult-brand" href="/">NyayaMarga</a>
        <nav>
          <a
            href={
              sessionStorage.getItem('access_token')
                ? '/dashboard.html'
                : '/'
            }
          >
            Home
          </a>
          <a href="/legal-query.html">Legal Assistance</a>
          <a href="/lawyers.html">Find a Lawyer</a>
        </nav>
      </header>

      <main className="consult-main">
        <div className="consult-heading">
          <span className="consult-eyebrow">PERSONALIZED LEGAL SUPPORT</span>
          <h1>Request a Consultation</h1>
          <p>Share your requirements to prepare a consultation request.</p>
        </div>

        {submitted ? (
          <section className="consult-success" aria-live="polite">
            <div className="success-icon">✓</div>
            <h2>Request submitted!</h2>
            <p>
              {submittedToBackend
                ? 'Your consultation request has been saved to your account.'
                : 'Your form has been saved in this browser session.'}
            </p>
            {selectedLawyer && (
              <p><strong>Selected lawyer:</strong> {selectedLawyer.name}</p>
            )}
            <div className="success-actions">
              <a href="/lawyers.html">Back to Lawyers</a>
              <button type="button" onClick={resetForm}>
                Submit another request
              </button>
            </div>
          </section>
        ) : (
          <div className="consult-layout">
            <section className="consult-form-panel">
              <h2>Your consultation details</h2>
              <p className="consult-description">
                Fields marked with * are required.
              </p>

              {selectedLawyer ? (
                <div className="selected-lawyer">
                  <div className="selected-avatar">
                    {selectedLawyer.initials ||
                      selectedLawyer.name
                        .split(/\s+/)
                        .map((part) => part[0])
                        .join('')
                        .slice(0, 2)}
                  </div>
                  <div>
                    <small>CONSULTING WITH</small>
                    <strong>{selectedLawyer.name}</strong>
                    <span>{selectedLawyer.specialization}</span>
                    <span>{selectedLawyer.city || selectedLawyer.location}</span>
                  </div>
                  <a href="/lawyers.html">Change</a>
                </div>
              ) : (
                <div className="no-selected-lawyer">
                  No lawyer selected. You can submit a general consultation
                  request or <a href="/lawyers.html">choose a lawyer</a>.
                </div>
              )}

              <form onSubmit={handleSubmit}>
                {submissionError && (
                  <p className="consult-error" role="alert">
                    {submissionError}
                  </p>
                )}

                <label htmlFor="consult-name">Full name *</label>
                <input
                  id="consult-name"
                  name="name"
                  value={form.name}
                  onChange={handleChange}
                  placeholder="Enter your full name"
                  autoComplete="name"
                  required
                />

                <div className="consult-form-row">
                  <div>
                    <label htmlFor="consult-email">Email address *</label>
                    <input
                      id="consult-email"
                      type="email"
                      name="email"
                      value={form.email}
                      onChange={handleChange}
                      placeholder="you@example.com"
                      autoComplete="email"
                      required
                    />
                  </div>
                  <div>
                    <label htmlFor="consult-phone">Phone number *</label>
                    <input
                      id="consult-phone"
                      type="tel"
                      name="phone"
                      value={form.phone}
                      onChange={handleChange}
                      placeholder="Enter phone number"
                      autoComplete="tel"
                      pattern="[0-9+() -]{7,20}"
                      title="Enter a valid phone number"
                      required
                    />
                  </div>
                </div>

                <label htmlFor="consult-subject">Request subject *</label>
                <input
                  id="consult-subject"
                  name="subject"
                  value={form.subject}
                  onChange={handleChange}
                  maxLength={200}
                  required
                />

                <label htmlFor="consult-category">Legal category *</label>
                <select
                  id="consult-category"
                  name="category"
                  value={form.category}
                  onChange={handleChange}
                  required
                >
                  {LEGAL_CATEGORIES.map((category) => (
                    <option key={category}>{category}</option>
                  ))}
                </select>

                <label htmlFor="consult-date">Preferred consultation date *</label>
                <input
                  id="consult-date"
                  type="date"
                  name="date"
                  min={today}
                  value={form.date}
                  onChange={handleChange}
                  required
                />

                <label htmlFor="consult-details">
                  Briefly describe your legal concern *
                </label>
                <textarea
                  id="consult-details"
                  name="details"
                  value={form.details}
                  onChange={handleChange}
                  placeholder="Describe your concern. Avoid sharing passwords or confidential identification details."
                  rows="5"
                  maxLength={2000}
                  required
                />

                <button
                  className="consult-submit"
                  type="submit"
                  disabled={submitting}
                >
                  {submitting
                    ? 'Submitting...'
                    : 'Submit Consultation Request →'}
                </button>

                <p className="consult-privacy">
                  {selectedLawyer?.source === 'recommendation'
                    ? 'Your authenticated account will be associated with this request. Avoid sharing sensitive personal or confidential legal information.'
                    : 'Authenticated requests are saved to your account; signed-out prototype requests are saved only in this browser session.'}
                </p>
              </form>
            </section>

            <aside className="consult-info">
              <div className="consult-info-icon">⚖</div>
              <h3>What happens next?</h3>
              <div className="consult-step">
                <span>1</span>
                <div>
                  <strong>Submit your details</strong>
                  <p>Explain the legal issue and your preferred date.</p>
                </div>
              </div>
              <div className="consult-step">
                <span>2</span>
                <div>
                  <strong>Review the request</strong>
                  <p>
                    In the integrated application, the request will be routed
                    to the selected lawyer.
                  </p>
                </div>
              </div>
              <div className="consult-step">
                <span>3</span>
                <div>
                  <strong>Await confirmation</strong>
                  <p>A real appointment requires backend processing and confirmation.</p>
                </div>
              </div>
            </aside>
          </div>
        )}
      </main>

      <footer className="consult-footer">
        <strong>NyayaMarga</strong>
        <p>
          General legal information is not a substitute for advice from a
          qualified lawyer.
        </p>
      </footer>
    </div>
  )
}

export default Consultation
