
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { apiErrorMessage, readApiResponse } from '../../apiErrors'
import PlatformNavbar from '../../components/PlatformNavbar'
import '../CourtDashboard.css'
import CourtStaffServices from '../components/CourtStaffServices'
import CourtSidebar from '../components/CourtSidebar'
import DatasetAnalyticsPage from './DatasetAnalyticsPage'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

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

function CourtFilingTrend({
  months,
  t,
  locale = 'en',
  seriesName,
  ariaLabel,
  emptyMessage,
}) {
  const chartSeries = seriesName || t('court.monthlyFilings')
  if (!months.length) return <p>{emptyMessage || t('court.noFilingDates')}</p>

  const chart = { left: 48, right: 652, top: 18, bottom: 204 }
  const maximum = Math.max(1, ...months.map(([, count]) => count))
  const axisTicks = maximum <= 4
    ? Array.from({ length: maximum + 1 }, (_, tick) => tick)
    : Array.from({ length: 5 }, (_, tick) => Math.round(maximum * tick / 4))
  const xForIndex = index => (
    months.length === 1
      ? (chart.left + chart.right) / 2
      : chart.left + index * ((chart.right - chart.left) / (months.length - 1))
  )
  const yForValue = value => chart.bottom - (value / maximum) * (chart.bottom - chart.top)
  const points = months.map(([, count], index) => `${xForIndex(index)},${yForValue(count)}`).join(' ')
  const monthLabel = month => new Date(`${month}-01T00:00:00`).toLocaleDateString(
    locale,
    { month: 'short', year: '2-digit' },
  )

  return (
    <div className="court-trend-chart">
      <svg viewBox="0 0 700 250" role="img" aria-label={ariaLabel || t('court.monthlyCaseFilings')}>
        {axisTicks.map(value => {
          const y = yForValue(value)
          return (
            <g key={value}>
              <line x1={chart.left} y1={y} x2={chart.right} y2={y} className="court-trend-gridline" />
              <text x="38" y={y + 4} textAnchor="end" className="court-trend-axis-label">{value}</text>
            </g>
          )
        })}
        <polyline points={points} className="court-trend-line" />
        {months.map(([month, count], index) => {
          const x = xForIndex(index)
          const y = yForValue(count)
          return (
            <g key={month}>
              <circle cx={x} cy={y} r="4" className="court-trend-point">
                <title>{monthLabel(month)}: {count} filings</title>
              </circle>
              {index % 2 === 0 && (
                <text x={x} y="226" textAnchor="middle" className="court-trend-axis-label">
                  {monthLabel(month)}
                </text>
              )}
            </g>
          )
        })}
        <text x="14" y="112" textAnchor="middle" transform="rotate(-90 14 112)" className="court-trend-axis-label">
          {t('court.casesFiled')}
        </text>
      </svg>
      <div className="court-trend-legend">
        <span><i /> {chartSeries}</span>
      </div>
    </div>
  )
}

function CourtAnalytics({ onHome }) {
  const { t, i18n } = useTranslation()
  const [cases, setCases] = useState([])
  const [caseRefresh, setCaseRefresh] = useState(0)
  const [caseResult, setCaseResult] = useState({ key: '', error: '' })
  const [caseLastUpdated, setCaseLastUpdated] = useState(null)
  const [datasetAnalyticsResult, setDatasetAnalyticsResult] = useState({
    key: '',
    data: null,
    error: '',
  })
  const [selectedDatasetId, setSelectedDatasetId] = useState('')
  const [selectedCaseId, setSelectedCaseId] = useState(null)
  const [token, setToken] = useState(() => sessionStorage.getItem('courtToken') || '')
  const [accountEmail, setAccountEmail] = useState('')
  const [accountPassword, setAccountPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [authBusy, setAuthBusy] = useState(false)
  const [registrationOpen, setRegistrationOpen] = useState(false)
  const [registrationResult, setRegistrationResult] = useState(null)
  const [registrationConfirmation, setRegistrationConfirmation] = useState('')
  const [pendingApproval, setPendingApproval] = useState(false)
  const [inviteToken, setInviteToken] = useState('')
  const [invitePassword, setInvitePassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [registration, setRegistration] = useState({
    court_name: '',
    court_type: '',
    designation: '',
    contact_person: '',
    email: '',
    address: '',
    password: '',
  })
  const [accountMessage, setAccountMessage] = useState('')
  const [accountError, setAccountError] = useState('')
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
  const [caseSearch, setCaseSearch] = useState('')
  const [filterCaseType, setFilterCaseType] = useState('all')
  const [activePage, setActivePage] = useState('dashboard')
  const caseRequestKey = `${token}:${caseRefresh}`
  const datasetRequestKey = `${caseRequestKey}:${selectedDatasetId}`
  const casesLoading = Boolean(token) && caseResult.key !== caseRequestKey
  const caseLoadError = caseResult.key === caseRequestKey ? caseResult.error : ''

  useEffect(() => {
    if (!token || activePage !== 'dashboard') return undefined
    let active = true
    fetch(`${API_BASE_URL}/court/cases`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        const result = await response.json()
        if (!response.ok) {
          if (response.status === 401 || response.status === 403) {
            sessionStorage.removeItem('courtToken')
            sessionStorage.removeItem('activeDashboard')
            if (active) {
              setToken('')
              setCases([])
              setSelectedCaseId(null)
              setDatasetAnalyticsResult({ key: '', data: null, error: '' })
              setSelectedDatasetId('')
              setCaseResult({ key: caseRequestKey, error: '' })
              setAccountError(result.detail || 'Your session has expired or is no longer approved. Please sign in again.')
            }
            return
          }
          throw new Error(result.detail || 'Could not load cases.')
        }
        if (active) {
          setCases(result)
          setCaseResult({ key: caseRequestKey, error: '' })
          setCaseLastUpdated(new Date())
          setSelectedCaseId(current => current ?? result[0]?.id ?? null)
        }
      })
      .catch(err => {
        if (active) {
          setCaseResult({ key: caseRequestKey, error: apiErrorMessage(err, 'Could not load cases.') })
        }
      })
    return () => { active = false }
  }, [token, caseRefresh, caseRequestKey, activePage])

  useEffect(() => {
    if (!token || activePage !== 'dashboard') return undefined
    let active = true
    const query = selectedDatasetId
      ? `?dataset_id=${encodeURIComponent(selectedDatasetId)}`
      : ''
    fetch(`${API_BASE_URL}/admin/datasets/analytics/mine${query}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        const result = await response.json()
        if (!response.ok) throw new Error(result.detail || 'Could not load approved dataset statistics.')
        if (active) {
          setDatasetAnalyticsResult({
            key: datasetRequestKey,
            data: result,
            error: '',
          })
        }
      })
      .catch(err => {
        if (active) {
          setDatasetAnalyticsResult(current => ({
            ...current,
            key: datasetRequestKey,
            error: apiErrorMessage(err, 'Could not load approved dataset statistics.'),
          }))
        }
      })
    return () => { active = false }
  }, [token, caseRefresh, selectedDatasetId, datasetRequestKey, activePage])

  useEffect(() => {
    if (!token || activePage !== 'dashboard') return undefined
    const interval = window.setInterval(() => {
      setCaseRefresh(value => value + 1)
    }, 60_000)
    return () => window.clearInterval(interval)
  }, [token, activePage])

  const caseAnalytics = useMemo(() => {
    const currentDate = new Date()
    const today = [
      currentDate.getFullYear(),
      String(currentDate.getMonth() + 1).padStart(2, '0'),
      String(currentDate.getDate()).padStart(2, '0'),
    ].join('-')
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

    const upcomingHearings = cases.filter(
      item => item.next_hearing_date && item.next_hearing_date >= today,
    ).length
    const byType = Object.entries(cases.reduce((counts, item) => {
      counts[item.case_type] = (counts[item.case_type] || 0) + 1
      return counts
    }, {})).sort((left, right) => right[1] - left[1])
    const filingCounts = cases.reduce((counts, item) => {
      const month = item.filing_date?.slice(0, 7)
      if (month) counts[month] = (counts[month] || 0) + 1
      return counts
    }, {})
    const hasFilingDates = Object.keys(filingCounts).length > 0
    const byMonth = []
    if (hasFilingDates) {
      for (let offset = 11; offset >= 0; offset -= 1) {
        const month = new Date(currentDate.getFullYear(), currentDate.getMonth() - offset, 1)
        const key = `${month.getFullYear()}-${String(month.getMonth() + 1).padStart(2, '0')}`
        byMonth.push([key, filingCounts[key] || 0])
      }
    }

    return {
      total: cases.length,
      pending,
      disposed: disposedCases.length,
      averageDuration,
      upcomingHearings,
      byType,
      byMonth,
      hasFilingDates,
    }
  }, [cases])

  const filteredCases = useMemo(() => {
    const query = caseSearch.trim().toLowerCase()
    return cases.filter(item => {
      const matchesStatus = filterStatus === 'all' ||
        item.status.toLowerCase() === filterStatus
      const matchesType = filterCaseType === 'all' ||
        item.case_type === filterCaseType
      const matchesQuery = !query ||
        [item.case_number, item.title, item.court_name, item.description]
          .some(value => value?.toLowerCase().includes(query))
      return matchesStatus && matchesType && matchesQuery
    })
  }, [cases, caseSearch, filterCaseType, filterStatus])

  const selectedCase = cases.find(item => item.id === selectedCaseId) || null

  async function handleSignIn(event) {
    event.preventDefault()
    if (authBusy) return
    setAccountMessage('')
    setAccountError('')
    setPendingApproval(false)
    setAuthBusy(true)
    try {
      const response = await fetch(`${API_BASE_URL}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: accountEmail.trim().toLowerCase(), password: accountPassword }),
      })
      const result = await readApiResponse(response)
      if (!response.ok) {
        if (
          response.status === 403 &&
          result?.detail?.toLowerCase().includes('awaiting administrator approval')
        ) {
          setPendingApproval(true)
          return
        }
        throw new Error(result?.detail || `Sign in failed (${response.status}).`)
      }
      if (result.role !== 'court_staff') {
        throw new Error('An approved court staff account is required.')
      }
      sessionStorage.setItem('courtToken', result.access_token)
      sessionStorage.setItem('activeDashboard', 'court')
      setToken(result.access_token)
      setAccountPassword('')
    } catch (err) {
      setAccountError(apiErrorMessage(err, 'Sign in failed.'))
    } finally {
      setAuthBusy(false)
    }
  }

  async function handleInviteCompletion(event) {
    event.preventDefault()
    if (authBusy) return
    setAccountMessage('')
    setAccountError('')
    setAuthBusy(true)
    try {
      const response = await fetch(`${API_BASE_URL}/auth/complete-staff-invite`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token: inviteToken, password: invitePassword }),
      })
      const result = await readApiResponse(response)
      if (!response.ok) throw new Error(result?.detail || `Could not create account (${response.status}).`)
      setAccountMessage(result.message)
      setInvitePassword('')
      setInviteToken('')
    } catch (err) {
      setAccountError(apiErrorMessage(err, 'Could not create account.'))
    } finally {
      setAuthBusy(false)
    }
  }

  async function submitRegistration(event) {
    event.preventDefault()
    if (authBusy) return
    setAccountMessage('')
    setAccountError('')
    setRegistrationConfirmation('')
    if (registration.password !== confirmPassword) {
      setAccountError('Passwords do not match.')
      return
    }
    setAuthBusy(true)
    try {
      const response = await fetch(`${API_BASE_URL}/court/access-requests`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(registration),
      })
      const result = await readApiResponse(response)
      if (!response.ok) throw new Error(result?.detail || `Registration request failed (${response.status}).`)
      setRegistrationResult(result)
      setRegistrationConfirmation(`Your request number is ${result.id}.`)
      setRegistration({
        court_name: '',
        court_type: '',
        designation: '',
        contact_person: '',
        email: '',
        address: '',
        password: '',
      })
      setConfirmPassword('')
    } catch (err) {
      setAccountError(apiErrorMessage(err, 'Registration request failed.'))
    } finally {
      setAuthBusy(false)
    }
  }

  function handleSignOut() {
    sessionStorage.removeItem('courtToken')
    sessionStorage.removeItem('activeDashboard')
    setToken('')
    setCases([])
    setDatasetAnalyticsResult({ key: '', data: null, error: '' })
    setSelectedDatasetId('')
    setAccountError('')
    setAccountMessage('')
  }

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
      setError(t('court.requiredFields'))
      return
    }

    if (decisionDate && decisionDate < filingDate) {
      setError(t('court.decisionDateInvalid'))
      return
    }

    if (nextHearingDate && nextHearingDate < filingDate) {
      setError(t('court.hearingDateInvalid'))
      return
    }

    if (status === 'disposed' && !decisionDate) {
      setError(t('court.disposedNeedsDecision'))
      return
    }

    if (status === 'pending' && decisionDate) {
      setError(t('court.pendingNoDecisionDate'))
      return
    }

    if (status === 'disposed' && nextHearingDate) {
      setError(t('court.disposedNoHearing'))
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
          Authorization: `Bearer ${token}`,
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
      setSelectedCaseId(result.id)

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

  if (token && activePage === 'dataset-analytics') {
    return (
      <div className="court-app-shell">
        <CourtSidebar
          activePage={activePage}
          onNavigate={setActivePage}
          onSignOut={handleSignOut}
        />
        <main className="court-app-main">
          <DatasetAnalyticsPage
            token={token}
            onUploadDataset={() => {
              setActivePage('dashboard')
              window.setTimeout(() => {
                document.getElementById('court-dataset-upload')?.scrollIntoView({
                  behavior: 'smooth',
                  block: 'start',
                })
              }, 0)
            }}
          />
        </main>
      </div>
    )
  }

  return (
    <div className={token ? 'court-app-shell' : 'court-portal-shell'}>
      {token ? (
        <CourtSidebar
          activePage="dashboard"
          onNavigate={setActivePage}
          onSignOut={handleSignOut}
        />
      ) : <PlatformNavbar className="court-navbar" />}
      <main className={token ? 'court-app-main' : 'court-portal-main'}>
    <section className="court-section" id="court-analytics">
      <div className={`court-section-heading${token ? ' court-dashboard-heading' : ''}`}>
        <div>
          {!token && <p className="court-eyebrow">{t('court.secureAccess')}</p>}
          <h2 className={token ? 'court-dashboard-title' : undefined}>
            {token ? t('court.staffDashboard') : t('court.courtPortal')}
          </h2>
        </div>
        {!token && <p>{t('court.requestAccess')}</p>}
      </div>

      {token && datasetAnalyticsResult.data?.selected_dataset && (
        <div className="dataset-dashboard-shortcut">
          <span>
            {t('court.latestDataset')} <strong>{datasetAnalyticsResult.data.selected_dataset.filename}</strong>
          </span>
          <button type="button" onClick={() => setActivePage('dataset-analytics')}>
            {t('court.openAnalytics')}
          </button>
        </div>
      )}

      <div className={`court-notice${token ? '' : ' court-auth-card'}`}>
        <div>
          {token ? (
            <>
              <div className="court-section-heading">
                <h3>{t('court.registerCase')}</h3>
                <button type="button" onClick={handleSignOut}>{t('court.signOut')}</button>
              </div>
              <p>
                {t('court.authorizedCaseSubmission')}
              </p>

              <form className="court-case-controls" onSubmit={handleSubmit}>
            <input
              type="text"
              aria-label={t('court.caseNumber')}
              placeholder={t('court.caseNumberExample')}
              value={caseNumber}
              onChange={(event) => setCaseNumber(event.target.value)}
              maxLength={100}
              required
            />

            <input
              type="text"
              aria-label={t('court.caseTitle')}
              placeholder={t('court.caseTitle')}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              maxLength={250}
              minLength={2}
              required
            />

            <select
              aria-label={t('court.caseType')}
              value={caseType}
              onChange={(event) => setCaseType(event.target.value)}
              required
            >
              <option value="">{t('court.selectCaseType')}</option>
              <option value="Civil">{t('court.typeCivil')}</option>
              <option value="Criminal">{t('court.typeCriminal')}</option>
              <option value="Writ Petition">{t('court.typeWrit')}</option>
              <option value="Appeal">{t('court.typeAppeal')}</option>
              <option value="Other">{t('court.other')}</option>
            </select>

            <input
              type="text"
              aria-label={t('court.courtName')}
              placeholder={t('court.enterCourtName')}
              value={courtName}
              onChange={(event) => setCourtName(event.target.value)}
              maxLength={200}
              minLength={2}
              required
            />

            <label>
              {t('court.filingDate')}
              <input
                type="date"
                value={filingDate}
                onChange={(event) => setFilingDate(event.target.value)}
                required
              />
            </label>

            <label>
              {t('court.decisionDate')}
              <input
                type="date"
                value={decisionDate}
                min={filingDate || undefined}
                onChange={(event) => setDecisionDate(event.target.value)}
              />
            </label>

            <label>
              {t('court.nextHearingDate')}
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
              aria-label={t('court.caseStatus')}
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              <option value="pending">{t('court.pending')}</option>
              <option value="disposed">{t('court.disposed')}</option>
            </select>

            <textarea
              aria-label={t('court.caseDescription')}
              placeholder={t('court.caseDescription')}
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
              {saving ? t('court.savingCase') : t('court.saveCase')}
            </button>
              </form>
            </>
          ) : (
            <>
              <div className="court-auth-heading">
                <p className="court-eyebrow">{t('court.portal')}</p>
                <h3>{registrationResult ? t('court.registrationSubmitted') : pendingApproval ? t('court.approvalPending') : registrationOpen ? t('court.register') : t('court.signIn')}</h3>
                <p>
                  {registrationResult
                    ? t('court.registrationAwaiting')
                    : pendingApproval
                      ? t('court.credentialsPending')
                      : registrationOpen
                        ? t('court.registrationInstructions')
                        : t('court.signInInstructions')}
                </p>
              </div>
              {registrationResult ? (
                <div className="court-auth-outcome" role="status">
                  <strong>{t('court.requestReceived')}</strong>
                  <p>{registrationConfirmation}</p>
                  <p>
                    {t('court.approvalRequired')}
                  </p>
                  <button type="button" className="court-analytics-button" onClick={() => {
                    setRegistrationResult(null)
                    setRegistrationOpen(false)
                    setAccountEmail(registrationResult.email)
                  }}>
                    {t('court.returnToSignIn')}
                  </button>
                </div>
              ) : pendingApproval ? (
                <div className="court-auth-outcome" role="status">
                  <strong>{t('court.pendingAdministrator')}</strong>
                  <p>{t('court.dashboardUnavailableUntilApproved')}</p>
                  <button type="button" className="court-analytics-button" onClick={() => setPendingApproval(false)}>
                    {t('court.backToSignIn')}
                  </button>
                </div>
              ) : registrationOpen ? (
                <form className="court-auth-form" onSubmit={submitRegistration}>
                  <label htmlFor="registration-name">{t('court.fullName')}
                    <input id="registration-name" value={registration.contact_person} onChange={event => setRegistration({ ...registration, contact_person: event.target.value })} minLength={2} maxLength={150} autoComplete="name" required />
                  </label>
                  <label htmlFor="registration-designation">{t('court.designation')}
                    <input id="registration-designation" value={registration.designation} onChange={event => setRegistration({ ...registration, designation: event.target.value })} minLength={2} maxLength={150} required />
                  </label>
                  <label htmlFor="registration-court">{t('court.courtName')}
                    <input id="registration-court" value={registration.court_name} onChange={event => setRegistration({ ...registration, court_name: event.target.value })} minLength={2} maxLength={200} required />
                  </label>
                  <label htmlFor="registration-court-type">{t('court.courtType')}
                    <select id="registration-court-type" value={registration.court_type} onChange={event => setRegistration({ ...registration, court_type: event.target.value })} required>
                      <option value="">{t('court.selectCourtType')}</option>
                      <option value="District">{t('court.district')}</option><option value="High">{t('court.high')}</option><option value="Supreme">{t('court.supreme')}</option><option value="Other">{t('court.other')}</option>
                    </select>
                  </label>
                  <label htmlFor="registration-location">{t('court.courtLocation')}
                    <textarea id="registration-location" value={registration.address} onChange={event => setRegistration({ ...registration, address: event.target.value })} minLength={5} autoComplete="street-address" required />
                  </label>
                  <label htmlFor="registration-email">{t('court.email')}
                    <input id="registration-email" type="email" value={registration.email} onChange={event => setRegistration({ ...registration, email: event.target.value })} maxLength={255} autoComplete="email" required />
                  </label>
                  <label htmlFor="registration-password">{t('court.password')}
                    <input id="registration-password" type="password" autoComplete="new-password" minLength={12} maxLength={256} value={registration.password} onChange={event => setRegistration({ ...registration, password: event.target.value })} required />
                    <span>{t('court.passwordRequirement')}</span>
                  </label>
                  <label htmlFor="registration-confirm-password">{t('court.confirmPassword')}
                    <input id="registration-confirm-password" type="password" autoComplete="new-password" minLength={12} maxLength={256} value={confirmPassword} onChange={event => setConfirmPassword(event.target.value)} required />
                  </label>
                  {accountError && <p className="court-analytics-message" role="alert">{accountError}</p>}
                  <button type="submit" className="court-analytics-button" disabled={authBusy}>
                    {authBusy ? t('court.submitting') : t('court.submitApproval')}
                  </button>
                  <button type="button" onClick={() => { setRegistrationOpen(false); setAccountError('') }}>{t('court.backToSignIn')}</button>
                </form>
              ) : (
                <>
                  <form className="court-auth-form" onSubmit={handleSignIn}>
                    <label htmlFor="court-login-email">{t('court.email')}
                      <input
                        id="court-login-email"
                        type="email"
                        autoComplete="username"
                        value={accountEmail}
                        onChange={event => setAccountEmail(event.target.value)}
                        required
                      />
                    </label>
                    <label htmlFor="court-login-password">{t('court.password')}
                      <input
                        id="court-login-password"
                        type={showPassword ? 'text' : 'password'}
                        autoComplete="current-password"
                        value={accountPassword}
                        onChange={event => setAccountPassword(event.target.value)}
                        required
                      />
                    </label>
                    <button
                      type="button"
                      className="court-analytics-button"
                      aria-pressed={showPassword}
                      onClick={() => setShowPassword(value => !value)}
                    >
                      {showPassword ? t('court.hidePassword') : t('court.showPassword')}
                    </button>
                    <button type="submit" className="court-analytics-button" disabled={authBusy}>
                      {authBusy ? t('court.signingIn') : t('court.login')}
                    </button>
                  </form>
                  {accountError && <p className="court-analytics-message" role="alert">{accountError}</p>}
                  <button type="button" className="court-analytics-button" onClick={() => { setRegistrationOpen(true); setAccountError('') }}>
                    {t('court.register')}
                  </button>
                  <details>
                <summary>{t('court.haveInvitation')}</summary>
                <p>{t('court.invitationHelp')}</p>
                <form className="court-case-controls" onSubmit={handleInviteCompletion}>
                  <label htmlFor="court-invite-token">{t('court.invitationToken')}</label>
                  <input
                    id="court-invite-token"
                    value={inviteToken}
                    onChange={event => setInviteToken(event.target.value)}
                    required
                  />
                  <label htmlFor="court-invite-password">{t('court.createPassword')}</label>
                  <input
                    id="court-invite-password"
                    type="password"
                    autoComplete="new-password"
                    minLength={12}
                    value={invitePassword}
                    onChange={event => setInvitePassword(event.target.value)}
                    required
                  />
                  <button type="submit" className="court-analytics-button" disabled={authBusy}>
                    {authBusy ? t('court.creatingAccount') : t('court.createAccount')}
                  </button>
                </form>
              </details>
                  {onHome && <button type="button" onClick={onHome}>{t('admin.backToWelcome')}</button>}
                </>
              )}
              {accountMessage && <p className="court-analytics-message" role="status">{accountMessage}</p>}
            </>
          )}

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

      {token && (
      <>
      <div className="court-service-grid">
        <article className="court-service-card">
          <p>{t('court.totalCases')}</p>
          <h3>{formatNumber(caseAnalytics.total)}</h3>
          <small>{t('court.liveCourtRecords')}</small>
        </article>

        <article className="court-service-card">
          <p>{t('court.pendingCases')}</p>
          <h3>{formatNumber(caseAnalytics.pending)}</h3>
          <small>{caseAnalytics.total ? t('court.casePercentage', { percent: Math.round((caseAnalytics.pending / caseAnalytics.total) * 100) }) : t('court.noCaseRecords')}</small>
        </article>

        <article className="court-service-card">
          <p>{t('court.disposedCases')}</p>
          <h3>{formatNumber(caseAnalytics.disposed)}</h3>
          <small>{caseAnalytics.total ? t('court.casePercentage', { percent: Math.round((caseAnalytics.disposed / caseAnalytics.total) * 100) }) : t('court.noCaseRecords')}</small>
        </article>

        <article className="court-service-card">
          <p>{t('court.upcomingHearings')}</p>
          <h3>{formatNumber(caseAnalytics.upcomingHearings)}</h3>
          <small>{t('court.futureHearingCases')}</small>
        </article>

        <article className="court-service-card">
          <p>{t('court.averageDuration')}</p>
          <h3>
            {caseAnalytics.averageDuration === null
              ? '—'
              : `${caseAnalytics.averageDuration.toFixed(1)} ${t('court.days')}`}
          </h3>
          <small>{t('court.disposedValidDates')}</small>
        </article>
      </div>

      <div className="court-notice">
        <div>
          <div className="court-section-heading">
            <div>
              <h3>{t('court.caseRecords')}</h3>
              <p>{t('court.searchFilterCases')}</p>
            </div>
            {token && (
              <button type="button" onClick={() => setCaseRefresh(value => value + 1)} disabled={casesLoading}>
                {casesLoading ? t('court.refreshing') : t('court.refreshCases')}
              </button>
            )}
          </div>

          <div className="court-case-controls">
            <label>
              {t('court.searchCases')}
              <input
                type="search"
                value={caseSearch}
                onChange={event => setCaseSearch(event.target.value)}
                placeholder={t('court.searchPlaceholder')}
              />
            </label>
            <select
              aria-label={t('court.filterByStatus')}
              value={filterStatus}
              onChange={(event) => setFilterStatus(event.target.value)}
            >
              <option value="all">{t('court.allCases')}</option>
              <option value="pending">{t('court.pending')}</option>
              <option value="disposed">{t('court.disposed')}</option>
            </select>
            <select
              aria-label={t('court.filterByType')}
              value={filterCaseType}
              onChange={event => setFilterCaseType(event.target.value)}
            >
              <option value="all">{t('court.allCaseTypes')}</option>
              {[...new Set(cases.map(item => item.case_type))].sort().map(type => (
                <option key={type} value={type}>{type}</option>
              ))}
            </select>

            <span>{t('court.showingCases', { shown: filteredCases.length, total: cases.length })}</span>
          </div>

          {caseLoadError ? (
            <div className="court-analytics-message" role="alert">
              <p>{caseLoadError}</p>
              <button type="button" onClick={() => setCaseRefresh(value => value + 1)}>{t('court.retryCases')}</button>
            </div>
          ) : casesLoading ? (
            <p role="status">{t('court.loadingCourtCases')}</p>
          ) : filteredCases.length === 0 ? (
            <p>
              {cases.length ? t('court.noSearchMatches') : t('court.noCourtCases')}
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
                    <p><strong>{t('court.courtName')}:</strong> {item.court_name || t('court.notAvailable')}</p>
                    <p><strong>{t('court.caseType')}:</strong> {item.case_type}</p>
                    <p><strong>{t('court.filed')}:</strong> {item.filing_date}</p>
                    <p><strong>{t('court.nextHearing')}:</strong> {item.next_hearing_date || t('court.notScheduled')}</p>
                    <button type="button" onClick={() => setSelectedCaseId(item.id)}>
                      {selectedCaseId === item.id ? t('court.selected') : t('court.viewCaseDetails')}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}

          {selectedCase && (
            <section className="court-case-detail-panel" aria-label={`${t('court.caseDetails')} ${selectedCase.case_number}`}>
              <div className="court-case-heading">
                <div>
                  <p className="court-eyebrow">{t('court.caseDetails')} · ID {selectedCase.id}</p>
                  <h3>{selectedCase.title}</h3>
                  <p>{selectedCase.case_number} · {selectedCase.case_type}</p>
                </div>
                <span className={`court-case-status status-${selectedCase.status.toLowerCase()}`}>
                  {selectedCase.status}
                </span>
              </div>
              <dl className="court-case-detail-grid">
                <div><dt>{t('court.courtName')}</dt><dd>{selectedCase.court_name}</dd></div>
                <div><dt>{t('court.filingDate')}</dt><dd>{selectedCase.filing_date}</dd></div>
                <div><dt>{t('court.caseStatus')}</dt><dd>{selectedCase.status}</dd></div>
                <div><dt>{t('court.nextHearing')}</dt><dd>{selectedCase.next_hearing_date || t('court.notScheduled')}</dd></div>
                <div><dt>{t('court.decisionDate')}</dt><dd>{selectedCase.decision_date || t('court.notDecided')}</dd></div>
                <div><dt>{t('court.recordedDuration')}</dt><dd>
                  {calculateDuration(selectedCase.filing_date, selectedCase.decision_date) === null
                    ? t('court.durationNeedsDecision')
                    : `${calculateDuration(selectedCase.filing_date, selectedCase.decision_date)} ${t('court.days')}`}
                </dd></div>
                <div><dt>{t('court.created')}</dt><dd>{selectedCase.created_at ? new Date(selectedCase.created_at).toLocaleString(i18n.language) : t('court.notAvailable')}</dd></div>
              </dl>
              <div className="court-case-description">
                <strong>{t('court.description')}</strong>
                <p>{selectedCase.description || t('court.noDescription')}</p>
              </div>
            </section>
          )}
        </div>
      </div>

      <div className="court-case-chart-grid">
        <section className="court-notice">
          <div>
            <h3>{t('court.casesByType')}</h3>
            {caseAnalytics.byType.length ? (
              <div className="court-live-chart">
                {caseAnalytics.byType.map(([type, count]) => (
                  <div className="court-live-chart-row" key={type}>
                    <span>{type}</span>
                    <div className="court-live-chart-track" role="img" aria-label={`${type}: ${count} cases`}>
                      <i style={{ width: `${(count / Math.max(...caseAnalytics.byType.map(([, value]) => value))) * 100}%` }} />
                    </div>
                    <strong>{count}</strong>
                  </div>
                ))}
              </div>
            ) : <p>{t('court.noLiveTypes')}</p>}
          </div>
        </section>
        <section className="court-notice">
          <div>
            <h3>{t('court.filingsOverTime')}</h3>
            <p>{t('court.monthlyFilingExplanation')}</p>
            <p className="court-chart-updated">
              {caseLastUpdated
                ? t('court.lastRefreshed', { date: caseLastUpdated.toLocaleString(i18n.language) })
                : casesLoading
                  ? t('court.liveStatsLoading')
                  : t('court.liveStatsNotLoaded')}
            </p>
            {caseLoadError && !caseLastUpdated
              ? <p role="alert">{t('court.liveRefreshFailed')}</p>
              : <CourtFilingTrend months={caseAnalytics.byMonth} t={t} locale={i18n.language} />}
          </div>
        </section>
      </div>

      <div className="court-notice">
        <div>
          <h3>{t('court.historicalAnalysis')}</h3>
          <p>
            Offline baseline from datasets/court/cleaned/justice_2018_training_candidate.csv,
            summarized in datasets/court/kmeans_results/cluster_summary.csv.
            It uses duration alone; source-data provenance is not independently
            verified. New operational records do not update these counts.
          </p>

          <div className="court-daily-list">
            {historicalClusters.map((cluster) => (
              <div key={cluster.name}>
                <p>
                  <strong>{cluster.name}</strong>
                  {' · '}
                  {formatNumber(cluster.cases)} {t('court.cases')}
                </p>
                <p>
                  {t('court.medianDuration')} {cluster.median} {t('court.days')}
                  {' · '}
                  {t('court.range')} {cluster.range}
                </p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {token && <CourtStaffServices token={token} cases={cases} onDatasetUploaded={() => setCaseRefresh(value => value + 1)} />}

      <p className="court-analytics-note">
        {t('court.historicalSeparate')}
      </p>
      </>
      )}
    </section>
      </main>
    </div>
  )
}

export default CourtAnalytics
