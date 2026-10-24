
import { useMemo, useState } from 'react'
import '../CourtDashboard.css'

const API_BASE_URL = 'http://127.0.0.1:8000'

const historicalClusters = [
  {
    name: 'Duration Group 1',
    cases: 981788,
    median: 4,
    range: '1–11 days',
  },
  {
    name: 'Duration Group 2',
    cases: 1104787,
    median: 31,
    range: '12–80 days',
  },
  {
    name: 'Duration Group 3',
    cases: 1298832,
    median: 197,
    range: '81–1,554 days',
  },
]

const formatNumber = (value) => value.toLocaleString('en-IN')

function calculateDuration(filingDate, decisionDate) {
  if (!filingDate || !decisionDate) return null

  const start = new Date(`${filingDate}T00:00:00Z`)
  const end = new Date(`${decisionDate}T00:00:00Z`)

  return Math.round((end - start) / 86400000)
}

function CourtAnalytics() {
  const [cases, setCases] = useState([])
  const [caseNumber, setCaseNumber] = useState('')
  const [title, setTitle] = useState('')
  const [caseType, setCaseType] = useState('')
  const [courtName, setCourtName] = useState('')
  const [filingDate, setFilingDate] = useState('')
  const [decisionDate, setDecisionDate] = useState('')
  const [nextHearingDate, setNextHearingDate] = useState('')
  const [status, setStatus] = useState('pending')
  const [description, setDescription] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  const [filterStatus, setFilterStatus] = useState('all')

  const caseAnalytics = useMemo(() => {
    const pending = cases.filter(
      (item) => item.status.toLowerCase() === 'pending',
    ).length

    const disposedCases = cases.filter(
      (item) => item.status.toLowerCase() === 'disposed',
    )

    const durations = disposedCases
      .map((item) =>
        calculateDuration(item.filing_date, item.decision_date),
      )
      .filter((duration) => duration !== null && duration >= 0)

    const averageDuration = durations.length
      ? durations.reduce((sum, value) => sum + value, 0) /
        durations.length
      : null

    return {
      total: cases.length,
      pending,
      disposed: disposedCases.length,
      averageDuration,
    }
  }, [cases])

  const filteredCases = useMemo(() => {
    if (filterStatus === 'all') return cases

    return cases.filter(
      (item) => item.status.toLowerCase() === filterStatus,
    )
  }, [cases, filterStatus])

  async function handleSubmit(event) {
    event.preventDefault()
    setMessage('')
    setError('')

    if (
      !caseNumber.trim() ||
      !title.trim() ||
      !caseType ||
      !courtName.trim() ||
      !filingDate
    ) {
      setError('Please fill in all required fields.')
      return
    }

    if (decisionDate && decisionDate < filingDate) {
      setError('Decision date cannot be earlier than filing date.')
      return
    }

    if (nextHearingDate && nextHearingDate < filingDate) {
      setError('Next hearing date cannot be earlier than filing date.')
      return
    }

    if (status === 'disposed' && !decisionDate) {
      setError('Enter a decision date for a disposed case.')
      return
    }

    if (status === 'pending' && decisionDate) {
      setError('Remove the decision date for a pending case.')
      return
    }

    if (status === 'disposed' && nextHearingDate) {
      setError('A disposed case cannot have a next hearing date.')
      return
    }

    const payload = {
      case_number: caseNumber.trim(),
      title: title.trim(),
      case_type: caseType,
      court_name: courtName.trim(),
      status,
      filing_date: filingDate,
      decision_date: decisionDate || null,
      next_hearing_date: nextHearingDate || null,
      description: description.trim() || null,
    }

    setSaving(true)

    try {
      const response = await fetch(`${API_BASE_URL}/court/cases`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      })

      const result = await response.json().catch(() => null)

      if (!response.ok) {
        const detail = result?.detail
        const messageText = Array.isArray(detail)
          ? detail.map((item) => item.msg).join(', ')
          : typeof detail === 'string'
            ? detail
            : 'Unable to save the case.'

        throw new Error(messageText)
      }

      setCases((previous) => [
        {
          ...result,
          status: result.status || status,
        },
        ...previous.filter((item) => item.id !== result.id),
      ])

      setCaseNumber('')
      setTitle('')
      setCaseType('')
      setCourtName('')
      setFilingDate('')
      setDecisionDate('')
      setNextHearingDate('')
      setStatus('pending')
      setDescription('')
      setMessage(`Case ${result.case_number} saved successfully to MySQL.`)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'An unexpected error occurred while saving the case.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="court-section" id="court-analytics">
      <div className="court-section-heading">
        <div>
          <p className="court-eyebrow">COURT ADMINISTRATION</p>
          <h2>Interactive Court Analytics</h2>
        </div>
        <p>Historical insights and live case records</p>
      </div>

      <div className="court-notice">
        <div>
          <h3>Register a court case</h3>
          <p>
            Save a new case to the backend database. Saved cases remain
            available after refreshing the dashboard.
          </p>

          <form className="court-case-controls" onSubmit={handleSubmit}>
            <input
              type="text"
              aria-label="Case number"
              placeholder="Case number (e.g. NM-2026-002)"
              value={caseNumber}
              onChange={(event) => setCaseNumber(event.target.value)}
              maxLength={100}
              required
            />

            <input
              type="text"
              aria-label="Case title"
              placeholder="Case title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={250}
              minLength={2}
              required
            />

            <select
              aria-label="Case type"
              value={caseType}
              onChange={(event) => setCaseType(event.target.value)}
              required
            >
              <option value="">Select case type</option>
              <option value="Civil">Civil</option>
              <option value="Criminal">Criminal</option>
              <option value="Writ Petition">Writ Petition</option>
              <option value="Appeal">Appeal</option>
              <option value="Other">Other</option>
            </select>

            <input
              type="text"
              aria-label="Court name"
              placeholder="Enter court name"
              value={courtName}
              onChange={(event) => setCourtName(event.target.value)}
              maxLength={200}
              minLength={2}
              required
            />

            <label>
              Filing date
              <input
                type="date"
                value={filingDate}
                onChange={(event) => setFilingDate(event.target.value)}
                required
              />
            </label>

            <label>
              Decision date
              <input
                type="date"
                value={decisionDate}
                min={filingDate || undefined}
                onChange={(event) => setDecisionDate(event.target.value)}
              />
            </label>

            <label>
              Next hearing date
              <input
                type="date"
                value={nextHearingDate}
                min={filingDate || undefined}
                onChange={(event) =>
                  setNextHearingDate(event.target.value)
                }
              />
            </label>

            <select
              aria-label="Case status"
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              <option value="pending">Pending</option>
              <option value="disposed">Disposed</option>
            </select>

            <textarea
              aria-label="Case description"
              placeholder="Case description (optional)"
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              maxLength={5000}
              rows={3}
            />

            <button
              type="submit"
              className="court-analytics-button"
              disabled={saving}
            >
              {saving ? 'Saving case...' : 'Save case'}
            </button>
          </form>

          {message && (
            <p className="court-analytics-message" role="status">
              {message}
            </p>
          )}

          {error && (
            <p className="court-analytics-message" role="alert">
              {error}
            </p>
          )}
        </div>
      </div>

      <div className="court-service-grid">
        <article className="court-service-card">
          <p>Cases saved this session</p>
          <h3>{formatNumber(caseAnalytics.total)}</h3>
        </article>

        <article className="court-service-card">
          <p>Pending cases saved this session</p>
          <h3>{formatNumber(caseAnalytics.pending)}</h3>
        </article>

        <article className="court-service-card">
          <p>Disposed cases saved this session</p>
          <h3>{formatNumber(caseAnalytics.disposed)}</h3>
        </article>

        <article className="court-service-card">
          <p>Average disposal duration</p>
          <h3>
            {caseAnalytics.averageDuration === null
              ? '—'
              : `${caseAnalytics.averageDuration.toFixed(1)} days`}
          </h3>
        </article>
      </div>

      <div className="court-notice">
        <div>
          <h3>Cases saved in this session</h3>

          <div className="court-case-controls">
            <select
              aria-label="Filter new cases by status"
              value={filterStatus}
              onChange={(event) => setFilterStatus(event.target.value)}
            >
              <option value="all">All cases</option>
              <option value="pending">Pending</option>
              <option value="disposed">Disposed</option>
            </select>

            <span>{filteredCases.length} case(s) displayed</span>
          </div>

          {filteredCases.length === 0 ? (
            <p>
              No cases have been saved through this form in the current
              session yet.
            </p>
          ) : (
            <div className="court-case-list">
              {filteredCases.map((item) => (
                <article className="court-case-card" key={item.id}>
                  <div className="court-case-heading">
                    <div>
                      <p className="court-eyebrow">{item.case_number}</p>
                      <h3>{item.title}</h3>
                    </div>
                    <span
                      className={`court-case-status status-${String(
                        item.status,
                      ).toLowerCase()}`}
                    >
                      {item.status}
                    </span>
                  </div>

                  <div className="court-case-details">
                    <p>
                      <strong>Case type:</strong> {item.case_type}
                    </p>
                    <p>
                      <strong>Court:</strong> {item.court_name}
                    </p>
                    <p>
                      <strong>Filing date:</strong> {item.filing_date}
                    </p>
                    <p>
                      <strong>Decision date:</strong>{' '}
                      {item.decision_date || 'Not decided'}
                    </p>
                    <p>
                      <strong>Duration:</strong>{' '}
                      {calculateDuration(
                        item.filing_date,
                        item.decision_date,
                      ) === null
                        ? 'Not available'
                        : `${calculateDuration(
                            item.filing_date,
                            item.decision_date,
                          )} days`}
                    </p>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="court-notice">
        <div>
          <h3>Historical K-Means duration analysis</h3>
          <p>
            These groups were produced by the trained model using
            historical case durations alone. New case entries do not
            change these historical cluster counts.
          </p>

          <div className="court-daily-list">
            {historicalClusters.map((cluster) => (
              <div key={cluster.name}>
                <p>
                  <strong>{cluster.name}</strong>
                  {' · '}
                  {formatNumber(cluster.cases)} cases
                </p>
                <p>
                  Median duration: {cluster.median} days
                  {' · '}
                  Range: {cluster.range}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>

      <p className="court-analytics-note">
        Cases submitted through this form are stored in MySQL. The session
        counters show cases saved through this form during the current
        browser session; they are not totals for the entire database.
        Historical K-Means results remain separate from live case records.
      </p>
    </section>
  )
}

export default CourtAnalytics
