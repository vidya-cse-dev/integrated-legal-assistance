
import { useState } from 'react'
import './Consultation.css'

const LEGAL_CATEGORIES = [
  'General',
  'Family Law',
  'Property Law',
  'Consumer Rights',
  'Cyber Law',
  'Employment Law',
  'Criminal Law',
]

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

    const request = {
      ...form,
      lawyer_id: selectedLawyer?.id ?? null,
      lawyer_name: selectedLawyer?.name ?? null,
      status: 'submission',
      created_at: new Date().toISOString(),
    }

    if (selectedLawyer?.source === 'recommendation') {
      const token = sessionStorage.getItem('access_token')
      if (!token) {
        setSubmissionError('Please sign in before requesting a consultation.')
        return
      }

      setSubmitting(true)
      try {
        const response = await fetch(
          'http://127.0.0.1:8001/api/v1/consultations',
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
              Authorization: `Bearer ${token}`,
            },
            body: JSON.stringify({
              lawyer_id: Number(selectedLawyer.id),
              subject: `${form.category}: ${form.subject.trim()}`.slice(0, 200),
              description: form.details.trim(),
              requested_date: `${form.date}T00:00:00`,
            }),
          }
        )
        const data = await response.json()
        if (!response.ok) {
          throw new Error(data.detail || 'Unable to submit the consultation request.')
        }
        setSubmittedToBackend(true)
        setSubmitted(true)
      } catch (error) {
        setSubmissionError(
          error.message || 'Could not connect to the consultation service.'
        )
      } finally {
        setSubmitting(false)
      }
      return
    }

    let existing
    try {
      existing = JSON.parse(sessionStorage.getItem('Consultations') || '[]')
      if (!Array.isArray(existing)) existing = []
    } catch {
      existing = []
    }
    sessionStorage.setItem('Consultations', JSON.stringify([...existing, request]))

    setSubmittedToBackend(false)
    setSubmitted(true)
  }

  return (
    <div className="consultation-page">
      <header className="consult-nav">
        <a className="consult-brand" href="/">NyayaMarga</a>
        <nav>
          <a
  href={
    sessionStorage.getItem("access_token")
      ? "/dashboard.html"
      : "/"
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
            <h2>Request submitted !</h2>
            <p>
              {submittedToBackend
                ? 'Your consultation request was submitted successfully and is pending review.'
                : 'Your form has been saved in this browser session.'}
            </p>
            {selectedLawyer && (
              <p><strong>Selected lawyer:</strong> {selectedLawyer.name}</p>
            )}
            <div className="success-actions">
              <a href="/lawyers.html">Back to Lawyers</a>
              <button onClick={() => {
                setForm({
                  subject: 'Legal consultation',
                  category: initialCategory(selectedLawyer?.specialization),
                  date: '',
                  details: '',
                })
                setSubmissionError('')
                setSubmitted(false)
              }}>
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
                  <option>General</option>
                  <option>Family Law</option>
                  <option>Property Law</option>
                  <option>Consumer Rights</option>
                  <option>Cyber Law</option>
                  <option>Employment Law</option>
                  <option>Criminal Law</option>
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

                <label htmlFor="consult-details">Briefly describe your legal concern *</label>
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

                {submissionError && <p role="alert">{submissionError}</p>}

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
                    : 'This prototype request is saved only in this browser session. Do not enter sensitive personal or confidential legal information.'}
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
                  <p>In the integrated application, the request will be routed to the selected lawyer.</p>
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
        <p>General legal information is not a substitute for advice from a qualified lawyer.</p>
      </footer>
    </div>
  )
}

export default Consultation
