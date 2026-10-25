
import { useMemo, useState } from 'react'
import '../CourtDashboard.css'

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

const formatNumber = (value) =>
  value.toLocaleString('en-IN')

function CourtAnalytics() {
  const [cases, setCases] = useState([])
  const [caseType, setCaseType] = useState('')
  const [courtName, setCourtName] = useState('')
  const [filingDate, setFilingDate] = useState('')
  const [decisionDate, setDecisionDate] = useState('')
  const [status, setStatus] = useState('Pending')
  const [message, setMessage] = useState('')
  const [filterStatus, setFilterStatus] = useState('All')

  const caseAnalytics = useMemo(() => {
    const pending = cases.filter(
      (item) => item.status === 'Pending',
    ).length

    const disposedCases = cases.filter(
      (item) => item.status === 'Disposed',
    )

    const durations = disposedCases
      .map((item) => item.durationDays)
      .filter((duration) => duration !== null)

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
    if (filterStatus === 'All') return cases

    return cases.filter((item) => item.status === filterStatus)
  }, [cases, filterStatus])

  function handleSubmit(event) {
    event.preventDefault()
    setMessage('')

    if (!caseType || !courtName.trim() || !filingDate) {
      setMessage(
        'Please enter the case type, court name, and filing date.',
      )
      return
    }

    if (decisionDate && decisionDate < filingDate) {
      setMessage(
        'Decision date cannot be earlier than the filing date.',
      )
      return
    }

    if (status === 'Disposed' && !decisionDate) {
      setMessage(
        'Enter a decision date for a disposed case.',
      )
      return
    }

    if (status === 'Pending' && decisionDate) {
      setMessage(
        'Remove the decision date for a pending case.',
      )
      return
    }

    const start = new Date(`${filingDate}T00:00:00Z`)
    const end = decisionDate
      ? new Date(`${decisionDate}T00:00:00Z`)
      : null

    const durationDays = end
      ? Math.round((end - start) / 86400000)
      : null

    const newCase = {
      id: `${Date.now()}-${Math.random()}`,
      caseType,
      courtName: courtName.trim(),
      filingDate,
      decisionDate: decisionDate || null,
      status,
      durationDays,
    }

    setCases((previous) => [...previous, newCase])

    setCaseType('')
    setCourtName('')
    setFilingDate('')
    setDecisionDate('')
    setStatus('Pending')
    setMessage(
      'Case added successfully to this session’s analytics.',
    )
  }

  return (
    <section className="court-section" id="court-analytics">
      <div className="court-section-heading">
        <div>
          <p className="court-eyebrow">
            COURT ADMINISTRATION
          </p>
          <h2>Interactive Court Analytics</h2>
        </div>

        <p>Historical insights and new case entries</p>
      </div>

      <div className="court-notice">
        <div>
          <h3>Enter court case details</h3>
          <p>
            Add a case to see how new entries affect the session
            statistics. These entries are separate from the historical
            training dataset.
          </p>

          <form
            className="court-case-controls"
            onSubmit={handleSubmit}
          >
            <select
              aria-label="Case type"
              value={caseType}
              onChange={(event) =>
                setCaseType(event.target.value)
              }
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
              onChange={(event) =>
                setCourtName(event.target.value)
              }
              required
            />

            <label>
              Filing date
              <input
                type="date"
                value={filingDate}
                onChange={(event) =>
                  setFilingDate(event.target.value)
                }
                required
              />
            </label>

            <label>
              Decision date
              <input
                type="date"
                value={decisionDate}
                onChange={(event) =>
                  setDecisionDate(event.target.value)
                }
              />
            </label>

            <select
              aria-label="Case status"
              value={status}
              onChange={(event) =>
                setStatus(event.target.value)
              }
            >
              <option value="Pending">Pending</option>
              <option value="Disposed">Disposed</option>
            </select>

            <button
              type="submit"
              className="court-analytics-button"
            >
              Add case
            </button>
          </form>

          {message && (
            <p className="court-analytics-message" role="status">
              {message}
            </p>
          )}
        </div>
      </div>

      <div className="court-service-grid">
        <article className="court-service-card">
          <p>Cases entered this session</p>
          <h3>{formatNumber(caseAnalytics.total)}</h3>
        </article>

        <article className="court-service-card">
          <p>Pending cases</p>
          <h3>{formatNumber(caseAnalytics.pending)}</h3>
        </article>

        <article className="court-service-card">
          <p>Disposed cases</p>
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
          <h3>Newly entered cases</h3>

          <div className="court-case-controls">
            <select
              aria-label="Filter new cases by status"
              value={filterStatus}
              onChange={(event) =>
                setFilterStatus(event.target.value)
              }
            >
              <option value="All">All cases</option>
              <option value="Pending">Pending</option>
              <option value="Disposed">Disposed</option>
            </select>

            <span>
              {filteredCases.length} case(s) displayed
            </span>
          </div>

          {filteredCases.length === 0 ? (
            <p>No matching cases have been entered in this session.</p>
          ) : (
            <div className="court-case-list">
              {filteredCases.map((item) => (
                <article
                  className="court-case-card"
                  key={item.id}
                >
                  <div className="court-case-heading">
                    <h3>{item.caseType}</h3>
                    <span
                      className={`court-case-status ${
                        item.status === 'Disposed'
                          ? 'status-closed'
                          : ''
                      }`}
                    >
                      {item.status}
                    </span>
                  </div>

                  <div className="court-case-details">
                    <p>
                      <strong>Court:</strong> {item.courtName}
                    </p>
                    <p>
                      <strong>Filing date:</strong> {item.filingDate}
                    </p>
                    <p>
                      <strong>Decision date:</strong>{' '}
                      {item.decisionDate || 'Not decided'}
                    </p>
                    <p>
                      <strong>Duration:</strong>{' '}
                      {item.durationDays === null
                        ? 'Not available'
                        : `${item.durationDays} days`}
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
            historical case durations alone.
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
        New case entries are currently stored only in browser memory
        and disappear on refresh. They are not saved to MySQL or sent
        to the trained model. Historical cluster counts remain unchanged.
      </p>
    </section>
  )
}

export default CourtAnalytics
