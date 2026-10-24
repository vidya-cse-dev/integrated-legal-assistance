
import { useEffect, useState } from 'react'
import '../CourtDashboard.css'

const API_BASE_URL = 'http://127.0.0.1:8000'

function CourtDashboard() {
  const [summary, setSummary] = useState(null)
  const [dailyData, setDailyData] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const [cases, setCases] = useState([])
  const [casesLoading, setCasesLoading] = useState(true)
  const [casesError, setCasesError] = useState('')
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')

  useEffect(() => {
    let cancelled = false

    async function fetchAnalytics() {
      try {
        setLoading(true)
        setError('')

        const [summaryResponse, dailyResponse] = await Promise.all([
          fetch(`${API_BASE_URL}/admin/analytics/summary`),
          fetch(`${API_BASE_URL}/admin/analytics/daily`),
        ])

        if (!summaryResponse.ok || !dailyResponse.ok) {
          throw new Error('Unable to load analytics from the server.')
        }

        const summaryResult = await summaryResponse.json()
        const dailyResult = await dailyResponse.json()

        if (!cancelled) {
          setSummary(summaryResult)
          setDailyData(
            Array.isArray(dailyResult)
              ? dailyResult
              : dailyResult.value ?? [],
          )
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : 'Something went wrong while loading analytics.',
          )
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    fetchAnalytics()

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    let cancelled = false

    async function fetchCases() {
      try {
        setCasesLoading(true)
        setCasesError('')

        const params = new URLSearchParams()

        if (search.trim()) params.set('search', search.trim())
        if (statusFilter) params.set('status_filter', statusFilter)

        const query = params.toString()
        const url = `${API_BASE_URL}/court/cases${query ? `?${query}` : ''}`

        const response = await fetch(url)

        if (!response.ok) {
          throw new Error('Unable to load court cases.')
        }

        const result = await response.json()

        if (!cancelled) {
          setCases(Array.isArray(result) ? result : [])
        }
      } catch (err) {
        if (!cancelled) {
          setCasesError(
            err instanceof Error
              ? err.message
              : 'Something went wrong while loading cases.',
          )
        }
      } finally {
        if (!cancelled) setCasesLoading(false)
      }
    }

    fetchCases()

    return () => {
      cancelled = true
    }
  }, [search, statusFilter])

  const services = [
    {
      icon: 'CM',
      title: 'Case Management',
      description: 'View and manage registered court cases.',
      action: 'View cases',
      href: '#cases',
    },
    {
      icon: 'HS',
      title: 'Hearing Schedule',
      description: 'Organize upcoming hearings and court dates.',
      action: 'View schedule',
      href: '#hearings',
    },
    {
      icon: 'CT',
      title: 'Court Access',
      description: 'Submit and track court access requests.',
      action: 'Manage access',
      href: '#access',
    },
    {
      icon: 'CA',
      title: 'Case Analytics',
      description: 'Review case activity and court statistics.',
      action: 'View analytics',
      href: '#analytics',
    },
  ]

  const metrics = summary
    ? [
        { label: 'Total Requests', value: summary.total_requests ?? 0 },
        { label: 'Pending', value: summary.pending_requests ?? 0 },
        { label: 'Approved', value: summary.approved_requests ?? 0 },
        { label: 'Rejected', value: summary.rejected_requests ?? 0 },
      ]
    : []

  const maxDailyRequests = Math.max(
    1,
    ...dailyData.map((item) => Number(item.total_requests) || 0),
  )

  return (
    <div className="court-dashboard">
      <header className="court-header">
        <a className="court-brand" href="#home">
          <span className="court-brand-icon">NM</span>
          <span>
            <strong>NyayaMarga</strong>
            <small>COURT MANAGEMENT PORTAL</small>
          </span>
        </a>

        <nav className="court-navigation">
          <a className="active" href="#home">Dashboard</a>
          <a href="#cases">Cases</a>
          <a href="#hearings">Hearings</a>
          <a href="#analytics">Analytics</a>
        </nav>

        <div className="court-profile">
          <span className="court-avatar">C</span>
          <span className="court-profile-label">Court Portal</span>
        </div>
      </header>

      <main className="court-main" id="home">
        <section className="court-welcome">
          <div>
            <p className="court-eyebrow">
              INTEGRATED LEGAL ASSISTANCE SYSTEM
            </p>
            <h1>Welcome to the Court Portal</h1>
            <p className="court-welcome-description">
              Manage court information, access requests, and case-related
              services from one centralized workspace.
            </p>
          </div>
          <div className="court-emblem" aria-hidden="true">NM</div>
        </section>

        <section className="court-section">
          <div className="court-section-heading">
            <div>
              <p className="court-eyebrow">YOUR WORKSPACE</p>
              <h2>Court Services</h2>
            </div>
            <p>Select a service to get started.</p>
          </div>

          <div className="court-service-grid">
            {services.map((service) => (
              <article className="court-service-card" key={service.title}>
                <div className="court-service-icon">{service.icon}</div>
                <h3>{service.title}</h3>
                <p>{service.description}</p>
                <a href={service.href} className="court-service-link">
                  {service.action} <span>&rarr;</span>
                </a>
              </article>
            ))}
          </div>
        </section>

        <section className="court-section" id="cases">
          <div className="court-section-heading">
            <div>
              <p className="court-eyebrow">CASE RECORDS</p>
              <h2>Case Management</h2>
            </div>
            <p>{cases.length} case(s) shown</p>
          </div>

          <div className="court-case-controls">
            <input
              type="search"
              aria-label="Search court cases"
              placeholder="Search by case number, title, or court..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />

            <select
              aria-label="Filter cases by status"
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
            >
              <option value="">All statuses</option>
              <option value="pending">Pending</option>
              <option value="approved">Approved</option>
              <option value="rejected">Rejected</option>
              <option value="closed">Closed</option>
            </select>
          </div>

          {casesLoading && <p role="status">Loading court cases...</p>}

          {!casesLoading && casesError && (
            <div className="court-notice" role="alert">
              <span className="court-notice-icon">!</span>
              <div>
                <h3>Cases unavailable</h3>
                <p>{casesError}</p>
                <p>Check that the FastAPI backend is running on port 8000.</p>
              </div>
            </div>
          )}

          {!casesLoading && !casesError && cases.length === 0 && (
            <div className="court-notice">
              <span className="court-notice-icon">i</span>
              <div>
                <h3>No cases found</h3>
                <p>Try another search term or status filter.</p>
              </div>
            </div>
          )}

          {!casesLoading && !casesError && cases.length > 0 && (
            <div className="court-case-list">
              {cases.map((courtCase) => (
                <article className="court-case-card" key={courtCase.id}>
                  <div className="court-case-heading">
                    <div>
                      <p className="court-eyebrow">
                        {courtCase.case_number}
                      </p>
                      <h3>{courtCase.title}</h3>
                    </div>
                    <span
                      className={`court-case-status status-${String(
                        courtCase.status,
                      ).toLowerCase()}`}
                    >
                      {courtCase.status}
                    </span>
                  </div>

                  <div className="court-case-details">
                    <p><strong>Case type:</strong> {courtCase.case_type}</p>
                    <p><strong>Court:</strong> {courtCase.court_name}</p>
                    <p><strong>Filing date:</strong> {courtCase.filing_date}</p>
                    <p>
                      <strong>Next hearing:</strong>{' '}
                      {courtCase.next_hearing_date || 'Not scheduled'}
                    </p>
                  </div>

                  {courtCase.description && (
                    <p className="court-case-description">
                      {courtCase.description}
                    </p>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>

        <section className="court-section" id="analytics">
          <div className="court-section-heading">
            <div>
              <p className="court-eyebrow">LIVE BACKEND DATA</p>
              <h2>Access Request Analytics</h2>
            </div>
            <p>Request status overview</p>
          </div>

          {loading && <p role="status">Loading analytics...</p>}

          {!loading && error && (
            <div className="court-notice" role="alert">
              <span className="court-notice-icon">!</span>
              <div>
                <h3>Analytics unavailable</h3>
                <p>{error}</p>
                <p>Check that the FastAPI backend is running on port 8000.</p>
              </div>
            </div>
          )}

          {!loading && !error && summary && (
            <>
              <div className="court-service-grid">
                {metrics.map((metric) => (
                  <article className="court-service-card" key={metric.label}>
                    <p>{metric.label}</p>
                    <h3>{metric.value}</h3>
                  </article>
                ))}
              </div>

              <section className="court-notice">
                <span className="court-notice-icon">i</span>
                <div>
                  <h3>Daily request activity</h3>
                  {dailyData.length === 0 ? (
                    <p>No daily activity data is available yet.</p>
                  ) : (
                    <div className="court-daily-list">
                      {dailyData.map((item) => (
                        <div className="court-daily-row" key={item.date}>
                          <span>{item.date}</span>
                          <div
                            className="court-daily-track"
                            aria-label={`${item.total_requests} requests`}
                          >
                            <div
                              className="court-daily-bar"
                              style={{
                                width: `${
                                  (Number(item.total_requests || 0) /
                                    maxDailyRequests) *
                                  100
                                }%`,
                              }}
                            />
                          </div>
                          <strong>{item.total_requests}</strong>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </section>
            </>
          )}

          <p className="court-analytics-note">
            These metrics represent access requests, not the total number of
            court cases.
          </p>
        </section>

        <section className="court-notice" id="hearings">
          <span className="court-notice-icon">i</span>
          <div>
            <h3>Hearing Schedule</h3>
            <p>
              Upcoming hearing dates are available in each case record above.
              A dedicated hearing calendar can be added next.
            </p>
          </div>
        </section>

        <section className="court-notice" id="access">
          <span className="court-notice-icon">i</span>
          <div>
            <h3>Court Access</h3>
            <p>
              Court access requests are managed through the existing access
              request API and Admin review workflow.
            </p>
          </div>
        </section>

        <section className="court-notice">
          <span className="court-notice-icon">i</span>
          <div>
            <h3>System information</h3>
            <p>
              Case Management now reads case records from the backend.
              Access request analytics remain separate from case statistics.
            </p>
          </div>
        </section>
      </main>

      <footer className="court-footer">
        <span>NyayaMarga &middot; Court Management Portal</span>
        <span>NyayaMarga — The Path to Accessible Justice</span>
      </footer>
    </div>
  )
}

export default CourtDashboard
