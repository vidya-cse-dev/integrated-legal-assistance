import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { apiErrorMessage, readApiResponse } from '../apiErrors'
import PlatformNavbar from '../components/PlatformNavbar'
import PreferenceControls from '../components/PreferenceControls'
import { getAuthItem, removeAuthItem, setAuthItem } from '../authStorage.js'
import './AdminDashboard.css'

const API = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')
const NAV_ITEMS = [
  ['overview', 'overview'],
  ['requests', 'accessApprovals'],
  ['lawyerProfiles', 'lawyerProfiles'],
  ['datasets', 'datasets'],
  ['helpdesk', 'helpdesk'],
  ['documents', 'documents'],
  ['analytics', 'analytics'],
  ['mlPerformance', 'mlPerformance'],
  ['notifications', 'notifications'],
  ['audit', 'auditLogs'],
  ['settings', 'settings'],
]
const EMPTY_DATA = {
  datasets: [],
  requests: [],
  health: null,
  overview: null,
  notifications: [],
  auditLogs: [],
  documents: [],
  tickets: [],
  administrators: [],
  analytics: null,
  uploadedCaseStatuses: { cases: [] },
  mlPerformance: null,
  lawyerProfiles: { lawyers: [], lawyer_accounts: [] },
}
const REQUESTS = [
  ['/admin/datasets', 'datasets'],
  ['/admin/access-requests', 'requests'],
  ['/admin/lawyer-profiles', 'lawyerProfiles'],
  ['/admin/system/health', 'health'],
  ['/admin/overview', 'overview'],
  ['/admin/notifications', 'notifications'],
  ['/admin/audit-logs', 'auditLogs'],
  ['/admin/documents', 'documents'],
  ['/helpdesk/tickets', 'tickets'],
  ['/admin/users', 'administrators'],
  ['/admin/analytics/cases', 'analytics'],
  ['/admin/datasets/case-statuses', 'uploadedCaseStatuses'],
  ['/api/v1/legal-query/evaluation-report', 'mlPerformance'],
]

async function fetchAdminData(token, t) {
  const results = await Promise.all(
    REQUESTS.map(async ([path, key]) => {
      const controller = new AbortController()
      const timeout = window.setTimeout(() => controller.abort(), 10000)
      try {
        const response = await fetch(`${API}${path}`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        })
        const payload = await response.json().catch(() => null)
        if (!response.ok) {
          const error = new Error(
            payload?.detail || t('admin.requestFailedWithStatus', { status: response.status })
          )
          error.status = response.status
          throw error
        }
        return { key, payload }
      } catch (error) {
        const detail = error.name === 'AbortError'
          ? t('admin.requestTimeout')
          : error.message
        return {
          key,
          error: `${path}: ${detail}`,
          unauthorized: error.status === 401,
        }
      } finally {
        window.clearTimeout(timeout)
      }
    })
  )

  const data = { ...EMPTY_DATA }
  const errors = {}
  let unauthorized = false
  for (const result of results) {
    if (result.error) {
      errors[result.key] = result.error
      unauthorized ||= result.unauthorized
    }
    else data[result.key] = result.payload
  }
  return { data, errors, unauthorized }
}

function formatDate(value) {
  return value ? new Date(value).toLocaleString(document.documentElement.lang || undefined) : '—'
}

function formatMetric(value) {
  return typeof value === 'number' && Number.isFinite(value)
    ? `${(value * 100).toFixed(1)}%`
    : '—'
}

function getCountsBy(items) {
  return selectLabel => {
    const counts = new Map()
    items.forEach(item => {
      const label = selectLabel(item)
      counts.set(label, (counts.get(label) || 0) + 1)
    })
    return counts
  }
}

function toChartEntries(counts) {
  return [...counts.entries()]
    .map(([label, count]) => ({ label, count }))
    .sort((left, right) => right.count - left.count || left.label.localeCompare(right.label))
}

function parseIsoDate(value) {
  const dateString = String(value || '').trim()
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateString)
  if (!match) return null
  const [, year, month, day] = match
  const timestamp = Date.UTC(Number(year), Number(month) - 1, Number(day))
  if (new Date(timestamp).toISOString().slice(0, 10) !== dateString) return null
  return { timestamp, month: `${year}-${month}` }
}

function getHistoricalMonthlyCounts(cases) {
  const monthly = new Map()
  cases.forEach(caseRecord => {
    const filing = parseIsoDate(caseRecord.filing_date)
    const disposal = parseIsoDate(caseRecord.disposal_date)
    if (filing) {
      const row = monthly.get(filing.month) || { month: filing.month, filed: 0, disposed: 0 }
      row.filed += 1
      monthly.set(filing.month, row)
    }
    if (disposal) {
      const row = monthly.get(disposal.month) || { month: disposal.month, filed: 0, disposed: 0 }
      row.disposed += 1
      monthly.set(disposal.month, row)
    }
  })
  return [...monthly.values()].sort((left, right) => left.month.localeCompare(right.month))
}

function getHistoricalDurationCounts(cases) {
  const durationCounts = {
    '0-30 days': 0,
    '31-90 days': 0,
    '91-365 days': 0,
    'Over 365 days': 0,
  }
  cases.forEach(caseRecord => {
    const filing = parseIsoDate(caseRecord.filing_date)
    const disposal = parseIsoDate(caseRecord.disposal_date)
    if (!filing || !disposal || disposal.timestamp < filing.timestamp) return
    const durationDays = Math.floor((disposal.timestamp - filing.timestamp) / 86400000)
    const bucket = durationDays <= 30
      ? '0-30 days'
      : durationDays <= 90
        ? '31-90 days'
        : durationDays <= 365
          ? '91-365 days'
          : 'Over 365 days'
    durationCounts[bucket] += 1
  })
  return durationCounts
}

function DoughnutChart({ entries, t }) {
  const total = entries.reduce((sum, [, count]) => sum + count, 0)
  const colors = ['#3159a6', '#2a9d75', '#d4772c', '#8a62b2', '#698096']
  return (
    <div className="doughnut-chart" role="img" aria-label={t('admin.caseStatusDistribution', { total })}>
      {total ? (
        <svg viewBox="0 0 42 42" aria-hidden="true">
          <circle cx="21" cy="21" r="15.915" fill="transparent" stroke="#edf1f7" strokeWidth="7" />
          {entries.map(([label, count], index) => {
            const percentage = (count / total) * 100
            const offset = entries
              .slice(0, index)
              .reduce((sum, [, previousCount]) => sum + (previousCount / total) * 100, 0)
            return (
              <circle
                key={label}
                cx="21"
                cy="21"
                r="15.915"
                fill="transparent"
                stroke={colors[index % colors.length]}
                strokeWidth="7"
                strokeDasharray={`${percentage} ${100 - percentage}`}
                strokeDashoffset={-offset}
                transform="rotate(-90 21 21)"
              >
                <title>{label}: {count}</title>
              </circle>
            )
          })}
          <text x="21" y="21" textAnchor="middle" dominantBaseline="central">{total}</text>
        </svg>
      ) : <p className="empty-state">{t('admin.noCasesToChart')}</p>}
      <ul>
        {entries.map(([label, count], index) => (
          <li key={label}>
            <i style={{ background: colors[index % colors.length] }} />
            <span>{label}</span><strong>{count}</strong>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function AdminDashboard({ initialTab = 'overview' }) {
  const { t } = useTranslation()
  const [token, setToken] = useState(() => getAuthItem('adminToken') || '')
  const [tab, setTab] = useState(initialTab)
  const [data, setData] = useState(EMPTY_DATA)
  const [dataErrors, setDataErrors] = useState({})
  const [loading, setLoading] = useState(Boolean(token))
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [authBusy, setAuthBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [filter, setFilter] = useState('all')
  const [ticketFilter, setTicketFilter] = useState('all')
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [ticketDetails, setTicketDetails] = useState(null)
  const [datasetSearch, setDatasetSearch] = useState('')
  const [datasetPreview, setDatasetPreview] = useState(null)
  const [datasetPreviewLoading, setDatasetPreviewLoading] = useState(false)
  const [analyticsFilters, setAnalyticsFilters] = useState({
    start_date: '',
    end_date: '',
    case_type: '',
    court_name: '',
  })
  const [lawyerCaseFilter, setLawyerCaseFilter] = useState('all')
  const [historicalLawyerFilter, setHistoricalLawyerFilter] = useState('all')
  const [lawyerAccountSelections, setLawyerAccountSelections] = useState({})
  const statusLabel = status => t(`admin.${status === 'in_progress' ? 'inProgress' : status}`)

  const pendingRequests = data.requests.filter(request => request.status === 'pending')
  const pendingDatasets = data.datasets.filter(dataset => dataset.approval_status === 'pending')
  const pendingCount = pendingRequests.length + pendingDatasets.length
  const visibleRequests = data.requests.filter(
    request => filter === 'all' || request.status === filter
  )
  const visibleDatasets = data.datasets.filter(
    dataset => (filter === 'all' ||
      (filter === 'archived'
        ? Boolean(dataset.validation_report?.archived_at)
        : !dataset.validation_report?.archived_at &&
          (dataset.validation_status === filter || dataset.approval_status === filter))) &&
      dataset.filename.toLowerCase().includes(datasetSearch.trim().toLowerCase())
  )
  const visibleTickets = data.tickets.filter(
    ticket => ticketFilter === 'all' || ticket.status === ticketFilter
  )
  const monthly = data.analytics?.monthly || []
  const uploadedLinkedCases = data.uploadedCaseStatuses?.cases || []
  const maximum = Math.max(1, ...monthly.flatMap(item => [item.filed, item.disposed]))

  useEffect(() => {
    if (!token) return undefined
    let active = true
    fetchAdminData(token, t)
      .then(result => {
        if (active) {
          if (result.unauthorized) {
            removeAuthItem('adminToken')
            removeAuthItem('activeDashboard')
            setToken('')
            setData(EMPTY_DATA)
            setDataErrors({})
            setMessage(t('admin.sessionExpired'))
            return
          }
          setData(result.data)
          setDataErrors(result.errors)
          setMessage(Object.values(result.errors).join(' '))
        }
      })
      .catch(error => {
        if (active) setMessage(error.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [token, t])

  async function api(path, options = {}) {
    const response = await fetch(`${API}${path}`, {
      ...options,
      headers: {
        Authorization: `Bearer ${token}`,
        ...options.headers,
      },
    })
    const body = await response.json().catch(() => null)
    if (!response.ok) throw new Error(body?.detail || t('admin.requestFailedWithStatus', { status: response.status }))
    return body
  }

  async function refresh() {
    setLoading(true)
    try {
      const result = await fetchAdminData(token, t)
      if (result.unauthorized) {
        signOut()
        setMessage(t('admin.sessionExpired'))
        return
      }
      setData(result.data)
      setDataErrors(result.errors)
      setMessage(Object.values(result.errors).join(' '))
    } catch (error) {
      setMessage(error.message)
    } finally {
      setLoading(false)
    }
  }

  async function signIn(event) {
    event.preventDefault()
    if (authBusy) return
    setMessage('')
    setAuthBusy(true)
    try {
      const response = await fetch(`${API}/auth/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
      })
      const result = await readApiResponse(response)
      if (!response.ok) throw new Error(result?.detail || `Sign in failed (${response.status}).`)
      if (result?.role !== 'admin') throw new Error(t('admin.adminAccountRequired'))
      removeAuthItem('access_token')
      removeAuthItem('account_role')
      removeAuthItem('courtToken')
      setAuthItem('adminToken', result.access_token)
      setAuthItem('activeDashboard', 'admin')
      setLoading(true)
      setToken(result.access_token)
      setPassword('')
    } catch (error) {
      setMessage(apiErrorMessage(error, t('admin.signInFailed')))
    } finally {
      setAuthBusy(false)
    }
  }

  function signOut() {
    removeAuthItem('adminToken')
    removeAuthItem('activeDashboard')
    removeAuthItem('access_token')
    removeAuthItem('account_role')
    removeAuthItem('courtToken')
    setToken('')
    setData(EMPTY_DATA)
    setDataErrors({})
    setMessage('')
  }

  async function reviewDataset(id, status) {
    if (!window.confirm(`${status === 'approved' ? t('admin.approve') : t('admin.reject')} ${t('admin.thisDataset')}`)) return
    const review_notes = window.prompt(t('admin.reviewNotesOptional')) || ''
    try {
      await api(`/admin/datasets/${id}/review`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams({ status, review_notes }),
      })
      setMessage(t('admin.datasetReviewSuccess', { id, status: t(`admin.${status}`) }))
      await refresh()
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function showDatasetPreview(id) {
    setDatasetPreviewLoading(true)
    try {
      const result = await api(`/admin/datasets/${id}/preview`)
      setDatasetPreview(result)
    } catch (error) {
      setMessage(error.message)
    } finally {
      setDatasetPreviewLoading(false)
    }
  }

  async function archiveDataset(id) {
    if (!window.confirm(t('admin.archiveDatasetConfirm'))) return
    try {
      await api(`/admin/datasets/${id}/archive`, { method: 'PATCH' })
      setMessage(t('admin.datasetArchived', { id }))
      await refresh()
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function deleteDataset(dataset) {
    if (!window.confirm(t('admin.deleteDatasetConfirm', { filename: dataset.filename }))) return
    try {
      await api(`/admin/datasets/${dataset.id}`, { method: 'DELETE' })
      setMessage(t('admin.datasetDeleted', { filename: dataset.filename }))
      await refresh()
    } catch (error) {
      setMessage(apiErrorMessage(error, t('admin.datasetDeleteFailed')))
    }
  }

  async function downloadDatasetReport(dataset) {
    try {
      const response = await fetch(`${API}/admin/datasets/${dataset.id}/report`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (!response.ok) {
        const result = await response.json().catch(() => null)
        throw new Error(result?.detail || t('admin.datasetReportDownloadFailed'))
      }
      const url = URL.createObjectURL(await response.blob())
      const link = window.document.createElement('a')
      link.href = url
      link.download = `dataset-${dataset.id}-ingestion-report.json`
      link.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function reviewRequest(id, status) {
    if (!window.confirm(`${status === 'approved' ? t('admin.approve') : t('admin.reject')} ${t('admin.thisRegistration')}`)) return
    const review_notes = window.prompt(t('admin.reviewNotesOptional')) || null
    try {
      await api(`/admin/access-requests/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ status, review_notes }),
      })
      setMessage(t('admin.registrationReviewSuccess', { id, status: t(`admin.${status}`) }))
      await refresh()
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function issueInvite(id) {
    try {
      const result = await api(`/auth/admin/access-requests/${id}/invite`, { method: 'POST' })
      setMessage(
        result.invitation_token
          ? t('admin.manualInvitationTransfer', { token: result.invitation_token })
          : result.message
      )
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function updateTicket(event, ticket) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const assignee = values.get('assigned_admin_id')
    try {
      await api(`/helpdesk/tickets/${ticket.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          status: values.get('status'),
          assigned_admin_id: assignee ? Number(assignee) : null,
          resolution_notes: values.get('resolution_notes'),
        }),
      })
      setMessage(t('admin.ticketUpdated', { key: ticket.ticket_key }))
      await refresh()
      if (ticketDetails?.id === ticket.id) await showTicketDetails(ticket.id)
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function saveLawyerLink(event, lawyer) {
    event.preventDefault()
    const selectedAccount = lawyerAccountSelections[lawyer.id] ?? lawyer.auth_user_id ?? ''
    try {
      await api(`/admin/lawyer-profiles/${lawyer.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          auth_user_id: selectedAccount ? Number(selectedAccount) : null,
        }),
      })
      await refresh()
      setMessage(t('admin.lawyerLinkSaved'))
    } catch (error) {
      setMessage(error.message)
    }
  }

  function renderLawyerProfiles() {
    const profiles = data.lawyerProfiles.lawyers
    if (profiles.length === 0) {
      return <p className="empty-state">{t('admin.noLawyerProfiles')}</p>
    }
    return (
      <div className="approval-list">
        {profiles.map(lawyer => (
          <article className="approval-card" key={lawyer.id}>
            <div className="approval-card-top">
              <div className="approval-title">
                <h3>{lawyer.name}</h3>
                <p>
                  {lawyer.specialization} · {t('admin.id')} {lawyer.id}
                  {lawyer.source_lawyer_id && ` · ${lawyer.source_lawyer_id}`}
                </p>
              </div>
              <span className={`status-pill ${lawyer.auth_user_id && lawyer.auth_is_active ? 'status-approved' : 'status-pending'}`}>
                {lawyer.auth_email || t('admin.unlinked')}
              </span>
            </div>
            <p className="lawyer-account-status">
              {t('admin.lawyerAccount')}: {lawyer.auth_email || t('admin.unlinked')}
              {' · '}
              {lawyer.auth_user_id
                ? (lawyer.auth_is_active ? t('admin.accountActive') : t('admin.accountInactive'))
                : t('admin.unlinked')}
              {lawyer.auth_created_at && ` · ${formatDate(lawyer.auth_created_at)}`}
            </p>
            {!lawyer.is_demo && (
              <form className="ticket-edit-form lawyer-link-form" onSubmit={event => saveLawyerLink(event, lawyer)}>
                <label>{t('admin.lawyerAccount')}
                  <select
                    value={lawyerAccountSelections[lawyer.id] ?? lawyer.auth_user_id ?? ''}
                    onChange={event => setLawyerAccountSelections(previous => ({
                      ...previous,
                      [lawyer.id]: event.target.value,
                    }))}
                  >
                    <option value="">{t('admin.unlinked')}</option>
                    {data.lawyerProfiles.lawyer_accounts.map(account => (
                      <option
                        key={account.id}
                        value={account.id}
                        disabled={account.linked_lawyer_id && account.linked_lawyer_id !== lawyer.id}
                      >
                        {account.full_name || account.email} · {account.email}
                      </option>
                    ))}
                  </select>
                </label>
                <button type="submit" className="primary-button">{t('admin.saveLink')}</button>
              </form>
            )}
          </article>
        ))}
      </div>
    )
  }

  async function showTicketDetails(id) {
    try {
      setTicketDetails(await api(`/helpdesk/tickets/${id}`))
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function addInternalNote(id) {
    const body = window.prompt(t('admin.internalNotePrompt'))
    if (!body?.trim()) return
    try {
      await api(`/helpdesk/tickets/${id}/internal-notes`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ body: body.trim() }),
      })
      await showTicketDetails(id)
      setMessage(t('admin.internalNoteAdded'))
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function downloadDocument(document) {
    try {
      const response = await fetch(`${API}/court/documents/${document.id}/download`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (!response.ok) {
        const result = await response.json().catch(() => null)
        throw new Error(result?.detail || t('admin.documentDownloadFailed'))
      }
      const url = URL.createObjectURL(await response.blob())
      const link = window.document.createElement('a')
      link.href = url
      link.download = document.filename
      link.click()
      URL.revokeObjectURL(url)
    } catch (error) {
      setMessage(error.message)
    }
  }

  async function applyAnalyticsFilters(event) {
    event.preventDefault()
    const query = new URLSearchParams(
      Object.entries(analyticsFilters).filter(([, value]) => value)
    )
    try {
      const result = await api(`/admin/analytics/cases?${query}`)
      setData(current => ({ ...current, analytics: result }))
    } catch (error) {
      setMessage(error.message)
    }
  }

  function renderOverview() {
    const overview = data.overview
    return (
      <>
        <div className="overview-summary-grid">
          <article><span>{t('admin.approvedRegistrations')}</span><strong>{overview?.court_registrations.approved ?? 0}</strong></article>
          <article><span>{t('admin.rejectedRegistrations')}</span><strong>{overview?.court_registrations.rejected ?? 0}</strong></article>
          <article><span>{t('admin.pendingDatasetApprovals')}</span><strong>{overview?.datasets.pending ?? 0}</strong></article>
          <article><span>{t('admin.openTickets')}</span><strong>{(overview?.helpdesk.open || 0) + (overview?.helpdesk.in_progress || 0)}</strong></article>
        </div>
        <section className="admin-subsection">
          <h3>{t('admin.recentActivity')}</h3>
          {overview?.recent_activity.length ? (
            <ul className="activity-list">
              {overview.recent_activity.map(item => (
                <li key={item.id}>
                  <strong>{item.action.replaceAll('_', ' ')}</strong>
                  <span>{item.record_type} #{item.record_id}</span>
                  <small>{item.actor_email || t('admin.system')} · {formatDate(item.created_at)}</small>
                </li>
              ))}
            </ul>
          ) : <p className="empty-state">{t('admin.noActivity')}</p>}
        </section>
      </>
    )
  }

  function renderRequests() {
    return (
      <>
        <label className="admin-filter">
          {t('admin.filterRegistrations')}
          <select value={filter} onChange={event => setFilter(event.target.value)}>
            <option value="all">{t('admin.allStatuses')}</option>
            <option value="pending">{t('admin.pending')}</option>
            <option value="approved">{t('admin.approved')}</option>
            <option value="rejected">{t('admin.rejected')}</option>
            <option value="archived">{t('admin.archived')}</option>
          </select>
        </label>
        {visibleRequests.length === 0 ? <p className="empty-state">{t('admin.noRegistrations')}</p> : (
          <div className="approval-list">
            {visibleRequests.map(item => (
              <article className="approval-card" key={item.id}>
                <div className="approval-card-top">
                  <div className="approval-icon staff-icon">CT</div>
                  <div className="approval-title">
                    <h3>{item.court_name}</h3>
                    <p>{item.court_type} · {item.contact_person}{item.designation ? ` · ${item.designation}` : ''}</p>
                  </div>
                  <span className={`status-pill status-${item.status}`}>{t(`admin.${item.status}`)}</span>
                </div>
                <div className="approval-meta">
                  <span>{t('admin.email')}: <strong>{item.email}</strong></span>
                  <span>{t('admin.address')}: <strong>{item.address}</strong></span>
                  <span>{t('admin.submitted')}: <strong>{formatDate(item.created_at)}</strong></span>
                </div>
                {item.review_notes && <p className="review-note">{t('admin.reviewNote')}: {item.review_notes}</p>}
                {item.status === 'pending' && (
                  <div className="approval-actions">
                    <button className="primary-button" onClick={() => reviewRequest(item.id, 'approved')}>{t('admin.approve')}</button>
                    <button className="danger-button" onClick={() => reviewRequest(item.id, 'rejected')}>{t('admin.reject')}</button>
                  </div>
                )}
                {item.status === 'approved' && (
                  <div className="approval-actions">
                    {item.has_account ? (
                      <p>{t('admin.staffAccountReady')}</p>
                    ) : (
                      <button className="secondary-button" onClick={() => issueInvite(item.id)}>{t('admin.issueInvitation')}</button>
                    )}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </>
    )
  }

  function renderDatasets() {
    return (
      <>
        <div className="dataset-filter-row">
          <label className="admin-filter">
            {t('admin.filterDatasets')}
            <select value={filter} onChange={event => setFilter(event.target.value)}>
              <option value="all">{t('admin.allStatuses')}</option>
              <option value="pending">{t('admin.pendingApproval')}</option>
              <option value="valid">{t('admin.valid')}</option>
              <option value="invalid">{t('admin.invalid')}</option>
              <option value="approved">{t('admin.approved')}</option>
              <option value="rejected">{t('admin.rejected')}</option>
              <option value="archived">{t('admin.archived')}</option>
            </select>
          </label>
          <label className="admin-filter">
            {t('admin.searchFilename')}
            <input value={datasetSearch} onChange={event => setDatasetSearch(event.target.value)} placeholder={t('admin.searchDatasets')} />
          </label>
        </div>
        {visibleDatasets.length === 0 ? <p className="empty-state">{t('admin.noDatasets')}</p> : (
          <div className="approval-list">
            {visibleDatasets.map(item => (
              <article className="approval-card" key={item.id}>
                <div className="approval-card-top">
                  <div className="approval-icon">{item.validation_report?.detected_format?.toUpperCase() || 'DATA'}</div>
                  <div className="approval-title">
                    <h3>{item.filename}</h3>
                    <p>{t('admin.uploadedBy')} {item.uploaded_by} · {t('admin.id')} {item.id}</p>
                  </div>
                  <span className={`status-pill status-${item.approval_status}`}>{t(`admin.${item.approval_status}`)}</span>
                  {item.validation_report?.archived_at && (
                    <span className="status-pill">{t('admin.archived')}</span>
                  )}
                </div>
                <div className="approval-meta">
                  <span>{t('admin.validation')}: <strong className={`status-text-${item.validation_status}`}>{t(`admin.${item.validation_status}`)}</strong></span>
                  <span>{t('admin.rows')}: <strong>{item.validation_report?.total_rows ?? item.validation_report?.row_count ?? '—'}</strong></span>
                  <span>{t('admin.validRows')}: <strong>{item.validation_report?.valid_rows ?? '—'}</strong></span>
                  <span>{t('admin.invalidRows')}: <strong>{item.validation_report?.invalid_rows ?? '—'}</strong></span>
                  <span>{t('admin.uploaded')}: <strong>{formatDate(item.created_at)}</strong></span>
                  <span>{t('admin.columns')}: <strong>{item.validation_report?.columns?.join(', ') || '—'}</strong></span>
                </div>
                <button className="secondary-button" onClick={() => showDatasetPreview(item.id)} disabled={datasetPreviewLoading}>
                  {datasetPreviewLoading && datasetPreview?.id === item.id ? t('admin.loadingPreview') : t('admin.validationDetails')}
                </button>
                <div className="approval-actions">
                  <button className="secondary-button" onClick={() => downloadDatasetReport(item)}>
                    {t('admin.downloadIngestionReport')}
                  </button>
                  {item.approval_status !== 'pending' && !item.validation_report?.archived_at && (
                    <button className="danger-button" onClick={() => archiveDataset(item.id)}>
                      {t('admin.archiveDataset')}
                    </button>
                  )}
                  <button className="danger-button" onClick={() => deleteDataset(item)}>
                    {t('admin.deleteDataset')}
                  </button>
                </div>
                {datasetPreview?.id === item.id && (
                  <div className="dataset-preview-panel">
                    <div className="dataset-preview-heading">
                      <h4>{t('admin.validationReportPreview')}</h4>
                      <button className="secondary-button" onClick={() => setDatasetPreview(null)}>{t('admin.close')}</button>
                    </div>
                    <p>{datasetPreview.validation_report?.warnings?.length || 0} {t('admin.warnings')} · {datasetPreview.validation_report?.errors?.length || 0} {t('admin.validationSummaries')}</p>
                    {datasetPreview.validation_report?.warnings?.map((warning, index) => <p key={`warning-${index}`} role="status">{warning}</p>)}
                    {datasetPreview.validation_report?.errors?.map((error, index) => <p key={`error-${index}`} role="alert">{error}</p>)}
                    {datasetPreview.validation_report?.row_errors?.length > 0 && (
                      <ul className="validation-errors">
                        {datasetPreview.validation_report.row_errors.map(row => (
                          <li key={row.row}>{t('admin.row')} {row.row}: {row.errors.join(' ')}</li>
                        ))}
                      </ul>
                    )}
                    <div className="audit-table-wrap">
                      <table className="audit-table dataset-preview-table">
                        <thead><tr>{(datasetPreview.validation_report?.columns || []).map(column => <th key={column}>{column}</th>)}</tr></thead>
                        <tbody>{datasetPreview.preview_rows?.map((row, index) => (
                          <tr key={index}>
                            {(datasetPreview.validation_report?.columns || []).map(column => <td key={column}>{row[column] == null ? '—' : String(row[column])}</td>)}
                          </tr>
                        ))}</tbody>
                      </table>
                    </div>
                    <small>{t('admin.previewLimited', { count: datasetPreview.preview_limit })}</small>
                  </div>
                )}
                {item.validation_report?.errors?.length > 0 && (
                  <ul className="validation-errors">
                    {item.validation_report.errors.map(error => <li key={error}>{error}</li>)}
                  </ul>
                )}
                {item.validation_report?.warnings?.length > 0 && (
                  <ul className="validation-warnings">
                    {item.validation_report.warnings.map((warning, index) => <li key={`${warning}-${index}`}>{warning}</li>)}
                  </ul>
                )}
                {item.review_notes && <p className="review-note">{t('admin.reviewNote')}: {item.review_notes}</p>}
                {item.approval_status === 'pending' && (
                  <div className="approval-actions">
                    <button
                      className="primary-button"
                      disabled={item.validation_status !== 'valid'}
                      onClick={() => reviewDataset(item.id, 'approved')}
                    >{t('admin.approveDataset')}</button>
                    <button className="danger-button" onClick={() => reviewDataset(item.id, 'rejected')}>{t('admin.rejectDataset')}</button>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </>
    )
  }

  function renderHelpdesk() {
    return (
      <>
        <label className="admin-filter">
          {t('admin.filterTickets')}
          <select value={ticketFilter} onChange={event => setTicketFilter(event.target.value)}>
            <option value="all">{t('admin.allStatuses')}</option>
            <option value="open">{t('admin.open')}</option>
            <option value="in_progress">{t('admin.inProgress')}</option>
            <option value="resolved">{t('admin.resolved')}</option>
            <option value="closed">{t('admin.closed')}</option>
          </select>
        </label>
        {visibleTickets.length === 0 ? <p className="empty-state">{t('admin.noTicketsMatch')}</p> : (
        <div className="approval-list">
        {visibleTickets.map(ticket => (
          <article className="approval-card" key={ticket.id}>
            <div className="approval-card-top">
              <div className="approval-title">
                <h3>{ticket.ticket_key} · {ticket.subject}</h3>
                <p>{ticket.category} · {t(`court.priority${ticket.priority}`)} {t('admin.priority')} · {ticket.requester_email}</p>
              </div>
              <span className={`status-pill status-${ticket.status}`}>{statusLabel(ticket.status)}</span>
            </div>
            <p>{ticket.description}</p>
            <div className="approval-meta">
              <span>{t('admin.assigned')}: <strong>{ticket.assigned_admin_email || t('admin.unassigned')}</strong></span>
              <span>{t('admin.created')}: <strong>{formatDate(ticket.created_at)}</strong></span>
              <span>{t('admin.updated')}: <strong>{formatDate(ticket.updated_at)}</strong></span>
            </div>
            <form className="ticket-edit-form" onSubmit={event => updateTicket(event, ticket)}>
              <label>{t('admin.status')}
                <select name="status" defaultValue={ticket.status}>
                  <option value="open">{t('admin.open')}</option>
                  <option value="in_progress">{t('admin.inProgress')}</option>
                  <option value="resolved">{t('admin.resolved')}</option>
                  <option value="closed">{t('admin.closed')}</option>
                </select>
              </label>
              <label>{t('admin.assignedAdministrator')}
                <select name="assigned_admin_id" defaultValue={ticket.assigned_admin_id || ''}>
                  <option value="">{t('admin.unassigned')}</option>
                  {data.administrators.map(admin => <option key={admin.id} value={admin.id}>{admin.email}</option>)}
                </select>
              </label>
              <label>{t('admin.resolutionNotes')}
                <textarea name="resolution_notes" defaultValue={ticket.resolution_notes || ''} maxLength={5000} />
              </label>
              <button type="submit" className="primary-button">{t('admin.saveTicket')}</button>
              <button type="button" className="secondary-button" onClick={() => showTicketDetails(ticket.id)}>{t('admin.viewStatusHistory')}</button>
              <button type="button" className="secondary-button" onClick={() => addInternalNote(ticket.id)}>{t('admin.addInternalNote')}</button>
            </form>
            {ticketDetails?.id === ticket.id && (
              <div className="ticket-history">
                <h4>{t('admin.statusHistory')}</h4>
                {ticketDetails.status_history?.map((entry, index) => (
                  <p key={`${entry.created_at}-${index}`}>
                    {entry.previous_status ? statusLabel(entry.previous_status) : t('admin.created')} → {statusLabel(entry.new_status)} · {entry.changed_by_email} · {formatDate(entry.created_at)}
                  </p>
                ))}
                <h4>{t('admin.administratorOnlyNotes')}</h4>
                {ticketDetails.internal_notes?.length
                  ? ticketDetails.internal_notes.map((note, index) => (
                    <p key={`${note.created_at}-${index}`}>{note.body} · {note.author_email}</p>
                  ))
                  : <p>{t('admin.noInternalNotes')}</p>}
              </div>
            )}
          </article>
        ))}
        </div>
        )}
      </>
    )
  }

  function renderAnalytics() {
    const durations = Object.entries(data.analytics?.duration_distribution || {})
    const statuses = Object.entries(data.analytics?.status_distribution || {})
    const typeCounts = data.analytics?.by_case_type || []
    const courtCounts = data.analytics?.by_court || []
    const datasetStats = data.analytics?.datasets
    const lawyerCaseloads = data.analytics?.lawyer_caseloads
    const lawyerRows = lawyerCaseloads?.lawyers || []
    const lawyerCases = lawyerCaseloads?.cases || []
    const historicalSampleCases = lawyerCaseloads?.historical_sample_cases || []
    const visibleLawyerCases = lawyerCases.filter(caseRecord => (
      lawyerCaseFilter === 'all' || caseRecord.status === 'pending'
    ))
    const visibleHistoricalSampleCases = historicalSampleCases.filter(caseRecord => (
      (lawyerCaseFilter === 'all' || String(caseRecord.status).toLowerCase() === 'pending')
      && (
        historicalLawyerFilter === 'all'
        || caseRecord.matched_lawyer_ids?.includes(Number(historicalLawyerFilter))
      )
    ))
    const historicalCountBy = getCountsBy(visibleHistoricalSampleCases)
    const historicalStatuses = [
      ...historicalCountBy(caseRecord => (
        String(caseRecord.status || '').trim() || t('admin.unknown')
      )).entries(),
    ]
    const historicalTypes = toChartEntries(
      historicalCountBy(caseRecord => (
        String(caseRecord.case_type || '').trim() || t('admin.unknown')
      )),
    )
    const historicalCourts = toChartEntries(
      historicalCountBy(caseRecord => (
        String(caseRecord.court_type || '').trim() || t('admin.unknown')
      )),
    )
    const historicalMonthly = getHistoricalMonthlyCounts(visibleHistoricalSampleCases)
    const historicalDurationDistribution = getHistoricalDurationCounts(
      visibleHistoricalSampleCases,
    )
    const historicalDurations = Object.entries(historicalDurationDistribution)
    const durationMaximum = Math.max(1, ...durations.map(([, count]) => count))
    const typeMaximum = Math.max(1, ...typeCounts.map(item => item.count))
    const courtMaximum = Math.max(1, ...courtCounts.map(item => item.count))
    const historicalTypeMaximum = Math.max(1, ...historicalTypes.map(item => item.count))
    const historicalCourtMaximum = Math.max(1, ...historicalCourts.map(item => item.count))
    const historicalDurationMaximum = Math.max(
      1,
      ...historicalDurations.map(([, count]) => count),
    )
    const historicalMonthlyMaximum = Math.max(
      1,
      ...historicalMonthly.flatMap(item => [item.filed, item.disposed]),
    )
    const historicalMonthlyPoints = key => historicalMonthly.map((item, index) => {
      const x = historicalMonthly.length === 1
        ? 350
        : 48 + index * (604 / (historicalMonthly.length - 1))
      const y = 205 - (item[key] / historicalMonthlyMaximum) * 170
      return `${x},${y}`
    }).join(' ')
    const points = key => monthly.map((item, index) => {
      const x = monthly.length === 1 ? 350 : 48 + index * (604 / (monthly.length - 1))
      const y = 205 - (item[key] / maximum) * 170
      return `${x},${y}`
    }).join(' ')
    return (
      <div className="admin-analytics">
        <form className="analytics-filter-form" onSubmit={applyAnalyticsFilters}>
          <label>{t('admin.from')}<input type="date" value={analyticsFilters.start_date} onChange={event => setAnalyticsFilters(current => ({ ...current, start_date: event.target.value }))} /></label>
          <label>{t('admin.to')}<input type="date" value={analyticsFilters.end_date} onChange={event => setAnalyticsFilters(current => ({ ...current, end_date: event.target.value }))} /></label>
          <label>{t('admin.caseType')}<input value={analyticsFilters.case_type} onChange={event => setAnalyticsFilters(current => ({ ...current, case_type: event.target.value }))} placeholder={t('admin.allTypes')} /></label>
          <label>{t('admin.court')}<input value={analyticsFilters.court_name} onChange={event => setAnalyticsFilters(current => ({ ...current, court_name: event.target.value }))} placeholder={t('admin.allCourts')} /></label>
          <button type="submit" className="primary-button">{t('admin.applyFilters')}</button>
        </form>
        <section className="analytics-summary-grid" aria-label={t('admin.liveCaseRecords')}>
          <article><span>{t('admin.totalCases')}</span><strong>{data.analytics?.total_cases ?? 0}</strong><small>{t('admin.liveCaseRecords')}</small></article>
          <article><span>{t('admin.pending')}</span><strong>{data.analytics?.pending_cases ?? 0}</strong><small>{t('admin.currentCaseStatus')}</small></article>
          <article><span>{t('admin.disposed')}</span><strong>{data.analytics?.disposed_cases ?? 0}</strong><small>{t('admin.currentCaseStatus')}</small></article>
          <article><span>{t('admin.reliableDurations')}</span><strong>{data.analytics?.duration_case_count ?? 0}</strong><small>{t('admin.disposedValidDates')}</small></article>
        </section>
        <section className="admin-subsection">
          <h3>{t('admin.lawyerCaseloadTitle')}</h3>
          <p>{lawyerCaseloads?.note || t('admin.lawyerCaseloadNote')}</p>
          <p>{t('admin.lawyerCaseloadFilters')}</p>
          <div className="dataset-analytics-summary">
            <article><span>{t('admin.activeLawyerAccounts')}</span><strong>{lawyerCaseloads?.lawyer_count ?? 0}</strong></article>
            <article><span>{t('admin.lawyersWithCases')}</span><strong>{lawyerCaseloads?.lawyers_with_cases ?? 0}</strong></article>
            <article><span>{t('admin.lawyerLinkedCases')}</span><strong>{lawyerCaseloads?.total_cases ?? 0}</strong></article>
            <article><span>{t('admin.pendingCases')}</span><strong>{lawyerCaseloads?.pending_cases ?? 0}</strong></article>
            <article><span>{t('admin.inProgress')}</span><strong>{lawyerCaseloads?.in_progress_cases ?? 0}</strong></article>
            <article><span>{t('admin.disposed')}</span><strong>{lawyerCaseloads?.closed_cases ?? 0}</strong></article>
            <article><span>{t('admin.acceptedCompletedConsultations')}</span><strong>{lawyerCaseloads?.consultation_count ?? 0}</strong></article>
          </div>
          <p>{t('admin.historicalSampleNotice')}</p>
          {lawyerRows.length ? (
            <div className="dataset-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('admin.lawyer')}</th>
                    <th>{t('admin.email')}</th>
                    <th>{t('admin.specialization')}</th>
                    <th>{t('admin.totalMatters')}</th>
                    <th>{t('admin.lawyerLinkedCases')}</th>
                    <th>{t('admin.historicalSampleCount')}</th>
                    <th>{t('admin.historicalSamplePendingCount')}</th>
                    <th>{t('admin.pending')}</th>
                    <th>{t('admin.inProgress')}</th>
                    <th>{t('admin.disposed')}</th>
                    <th>{t('admin.acceptedConsultations')}</th>
                    <th>{t('admin.completedConsultations')}</th>
                  </tr>
                </thead>
                <tbody>
                  {lawyerRows.map(lawyer => (
                    <tr key={lawyer.lawyer_id}>
                      <td>
                        {lawyer.lawyer_name}
                        {lawyer.source_lawyer_id && <small> · {lawyer.source_lawyer_id}</small>}
                      </td>
                      <td>{lawyer.email}</td>
                      <td>{lawyer.specialization || '—'}</td>
                      <td>{lawyer.total_matters}</td>
                      <td>{lawyer.court_linked_cases}</td>
                      <td>{lawyer.historical_sample_count}</td>
                      <td>{lawyer.historical_sample_pending_count}</td>
                      <td>{lawyer.pending_cases}</td>
                      <td>{lawyer.in_progress_cases}</td>
                      <td>{lawyer.closed_cases}</td>
                      <td>{lawyer.accepted_consultations}</td>
                      <td>{lawyer.completed_consultations}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="empty-state">{t('admin.noLawyerCaseloads')}</p>}
          <div className="lawyer-case-list-heading">
            <h4>{t('admin.allLawyerLinkedCases')}</h4>
            <label>
              {t('admin.filterCases')}
              <select
                value={lawyerCaseFilter}
                onChange={event => setLawyerCaseFilter(event.target.value)}
              >
                <option value="all">{t('admin.allCases')}</option>
                <option value="pending">{t('admin.pendingCasesOnly')}</option>
              </select>
            </label>
          </div>
          {visibleLawyerCases.length ? (
            <div className="dataset-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('admin.lawyer')}</th>
                    <th>{t('court.caseNumber')}</th>
                    <th>{t('court.caseTitle')}</th>
                    <th>{t('admin.caseType')}</th>
                    <th>{t('admin.court')}</th>
                    <th>{t('admin.filingDate')}</th>
                    <th>{t('admin.status')}</th>
                    <th>{t('admin.decisionDate')}</th>
                    <th>{t('admin.datasetFile')}</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleLawyerCases.map(caseRecord => (
                    <tr key={`${caseRecord.lawyer_id}:${caseRecord.case_number}`}>
                      <td>{caseRecord.lawyer_name}<br /><small>{caseRecord.lawyer_email}</small></td>
                      <td>{caseRecord.case_number}</td>
                      <td>{caseRecord.title}</td>
                      <td>{caseRecord.case_type}</td>
                      <td>{caseRecord.court_name}</td>
                      <td>{caseRecord.filing_date || '—'}</td>
                      <td>{t(`court.${caseRecord.status}`, { defaultValue: caseRecord.status })}</td>
                      <td>{caseRecord.decision_date || '—'}</td>
                      <td>{caseRecord.dataset_filename}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="empty-state">{t('admin.noLawyerLinkedCases')}</p>}
        </section>
        <section className="admin-subsection">
          <div className="lawyer-case-list-heading">
            <div>
              <h3>{t('admin.historicalSampleCasesTitle')}</h3>
              <p>{t('admin.historicalSampleNotice')}</p>
            </div>
            <label>
              {t('admin.lawyer')}
              <select
                value={historicalLawyerFilter}
                onChange={event => setHistoricalLawyerFilter(event.target.value)}
              >
                <option value="all">{t('admin.allMatchingLawyers')}</option>
                {lawyerRows.map(lawyer => (
                  <option key={lawyer.lawyer_id} value={lawyer.lawyer_id}>
                    {lawyer.lawyer_name} · {lawyer.source_lawyer_id || lawyer.lawyer_id} · {lawyer.specialization || t('admin.unsupportedSpecialization')}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <p>{t('admin.historicalSampleRecordsCount', { count: lawyerCaseloads?.historical_sample_case_count ?? 0 })}</p>
          {visibleHistoricalSampleCases.length ? (
            <div className="dataset-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('admin.matchedLawyerProfiles')}</th>
                    <th>{t('court.caseNumber')}</th>
                    <th>{t('court.caseTitle')}</th>
                    <th>{t('admin.caseType')}</th>
                    <th>{t('admin.stage')}</th>
                    <th>{t('admin.status')}</th>
                    <th>{t('admin.filingDate')}</th>
                    <th>{t('admin.decisionDate')}</th>
                    <th>{t('admin.court')}</th>
                  </tr>
                </thead>
                <tbody>
                  {visibleHistoricalSampleCases.map(caseRecord => (
                    <tr key={`${caseRecord.matched_category}:${caseRecord.case_number}`}>
                      <td>{caseRecord.matched_lawyer_names?.join(', ') || '—'}</td>
                      <td>{caseRecord.case_number}</td>
                      <td>{caseRecord.title}</td>
                      <td>{caseRecord.matched_category}</td>
                      <td>{caseRecord.stage || '—'}</td>
                      <td>{t(`court.${String(caseRecord.status).toLowerCase()}`, { defaultValue: caseRecord.status || '—' })}</td>
                      <td>{caseRecord.filing_date || '—'}</td>
                      <td>{caseRecord.disposal_date || '—'}</td>
                      <td>{[caseRecord.court_level, caseRecord.court_type].filter(Boolean).join(' · ') || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="empty-state">{t('admin.noHistoricalSampleCases')}</p>}
        </section>
        <section className="admin-subsection">
          <h3>{t('admin.historicalSampleAnalyticsTitle')}</h3>
          <p>
            {t('admin.historicalSampleAnalyticsNote', {
              count: visibleHistoricalSampleCases.length,
            })}
          </p>
          {visibleHistoricalSampleCases.length ? (
            <>
              <section className="admin-subsection">
                <h4>{t('admin.historicalSampleMonthlyTitle')}</h4>
                <div className="chart-legend">
                  <span className="filed-legend">{t('admin.filed')}</span>
                  <span className="disposed-legend">{t('admin.disposed')}</span>
                </div>
                <svg
                  className="monthly-chart"
                  viewBox="0 0 700 250"
                  role="img"
                  aria-label={t('admin.historicalSampleMonthlyTitle')}
                >
                  {[0, 1, 2, 3, 4].map(tick => {
                    const y = 205 - tick * 42.5
                    return (
                      <g key={tick}>
                        <line x1="48" y1={y} x2="652" y2={y} />
                        <text x="5" y={y + 4}>
                          {Math.round(historicalMonthlyMaximum * tick / 4)}
                        </text>
                      </g>
                    )
                  })}
                  <polyline
                    points={historicalMonthlyPoints('filed')}
                    className="chart-filed-line"
                  />
                  <polyline
                    points={historicalMonthlyPoints('disposed')}
                    className="chart-disposed-line"
                  />
                  {historicalMonthly.map((item, index) => {
                    const x = historicalMonthly.length === 1
                      ? 350
                      : 48 + index * (604 / (historicalMonthly.length - 1))
                    const filedY = 205 - (item.filed / historicalMonthlyMaximum) * 170
                    const disposedY = 205 - (item.disposed / historicalMonthlyMaximum) * 170
                    const labelInterval = Math.ceil(historicalMonthly.length / 12)
                    return (
                      <g key={item.month}>
                        <circle cx={x} cy={filedY} r="4" className="chart-filed-point">
                          <title>{item.month}: {item.filed} {t('admin.filed').toLowerCase()}</title>
                        </circle>
                        <circle cx={x} cy={disposedY} r="4" className="chart-disposed-point">
                          <title>{item.month}: {item.disposed} {t('admin.disposed').toLowerCase()}</title>
                        </circle>
                        {(index % labelInterval === 0 || index === historicalMonthly.length - 1) && (
                          <text x={x} y="232" textAnchor="middle">{item.month}</text>
                        )}
                      </g>
                    )
                  })}
                  <text x="14" y="120" textAnchor="middle" transform="rotate(-90 14 120)">
                    {t('admin.cases')}
                  </text>
                  <text x="350" y="249" textAnchor="middle">{t('admin.month')}</text>
                </svg>
              </section>
              <div className="analytics-chart-grid">
                <section className="admin-subsection">
                  <h4>{t('admin.historicalSampleCasesByCategory')}</h4>
                  <div className="analytics-bars">
                    {historicalTypes.map(item => (
                      <div className="analytics-bar-row" key={item.label}>
                        <span>{item.label}</span>
                        <div className="analytics-bar-track" role="img" aria-label={`${item.label}: ${item.count} cases`}>
                          <i style={{ width: `${(item.count / historicalTypeMaximum) * 100}%` }} />
                        </div>
                        <strong>{item.count}</strong>
                      </div>
                    ))}
                  </div>
                </section>
                <section className="admin-subsection">
                  <h4>{t('admin.historicalSampleCasesByCourtType')}</h4>
                  <div className="analytics-bars">
                    {historicalCourts.map(item => (
                      <div className="analytics-bar-row" key={item.label}>
                        <span>{item.label}</span>
                        <div className="analytics-bar-track" role="img" aria-label={`${item.label}: ${item.count} cases`}>
                          <i style={{ width: `${(item.count / historicalCourtMaximum) * 100}%` }} />
                        </div>
                        <strong>{item.count}</strong>
                      </div>
                    ))}
                  </div>
                </section>
              </div>
              <div className="analytics-chart-grid">
                <section className="admin-subsection">
                  <h4>{t('admin.historicalSampleStatusDistribution')}</h4>
                  <DoughnutChart entries={historicalStatuses} t={t} />
                </section>
                <section className="admin-subsection">
                  <h4>{t('admin.historicalSampleDurationDistribution')}</h4>
                  <p>{t('admin.historicalSampleDurationNote')}</p>
                  {historicalDurations.some(([, count]) => count > 0) ? (
                    <div className="analytics-bars">
                      {historicalDurations.map(([label, count]) => (
                        <div className="analytics-bar-row" key={label}>
                          <span>{label}</span>
                          <div className="analytics-bar-track" role="img" aria-label={`${label}: ${count} cases`}>
                            <i style={{ width: `${(count / historicalDurationMaximum) * 100}%` }} />
                          </div>
                          <strong>{count}</strong>
                        </div>
                      ))}
                    </div>
                  ) : <p className="empty-state">{t('admin.noDurationData')}</p>}
                </section>
              </div>
            </>
          ) : <p className="empty-state">{t('admin.noHistoricalSampleCases')}</p>}
        </section>
        <section className="admin-subsection">
          <h3>{t('admin.monthlyLiveCases')}</h3>
          <p>{data.analytics?.date_range_definition || t('admin.sourceLiveCases')}</p>
          {monthly.length === 0 ? <p className="empty-state">{t('admin.noLiveCases')}</p> : (
            <>
              <div className="chart-legend"><span className="filed-legend">{t('admin.filed')}</span><span className="disposed-legend">{t('admin.disposed')}</span></div>
              <svg className="monthly-chart" viewBox="0 0 700 250" role="img" aria-label={t('admin.monthlyCasesLabel')}>
                {[0, 1, 2, 3, 4].map(tick => {
                  const y = 205 - tick * 42.5
                  return <g key={tick}><line x1="48" y1={y} x2="652" y2={y} /><text x="5" y={y + 4}>{Math.round(maximum * tick / 4)}</text></g>
                })}
                <polyline points={points('filed')} className="chart-filed-line" />
                <polyline points={points('disposed')} className="chart-disposed-line" />
                {monthly.map((item, index) => {
                  const x = monthly.length === 1 ? 350 : 48 + index * (604 / (monthly.length - 1))
                  const filedY = 205 - (item.filed / maximum) * 170
                  const disposedY = 205 - (item.disposed / maximum) * 170
                  return (
                    <g key={item.month}>
                      <circle cx={x} cy={filedY} r="4" className="chart-filed-point">
                        <title>{item.month}: {item.filed} {t('admin.filed').toLowerCase()}</title>
                      </circle>
                      <circle cx={x} cy={disposedY} r="4" className="chart-disposed-point">
                        <title>{item.month}: {item.disposed} {t('admin.disposed').toLowerCase()}</title>
                      </circle>
                      <text x={x} y="232" textAnchor="middle">{item.month}</text>
                    </g>
                  )
                })}
                <text x="14" y="120" textAnchor="middle" transform="rotate(-90 14 120)">{t('admin.cases')}</text>
                <text x="350" y="249" textAnchor="middle">{t('admin.month')}</text>
              </svg>
            </>
          )}
        </section>
        <div className="analytics-chart-grid">
          <section className="admin-subsection">
            <h3>{t('admin.casesByType')}</h3>
            {typeCounts.length ? (
              <div className="analytics-bars" aria-label={t('admin.liveCaseCountsByType')}>
                {typeCounts.map(item => (
                  <div className="analytics-bar-row" key={item.label}>
                    <span>{item.label}</span>
                    <div className="analytics-bar-track" role="img" aria-label={`${item.label}: ${item.count} cases`}>
                      <i style={{ width: `${(item.count / typeMaximum) * 100}%` }} />
                    </div>
                    <strong>{item.count}</strong>
                  </div>
                ))}
              </div>
            ) : <p className="empty-state">{t('admin.noLiveTypeData')}</p>}
          </section>
          <section className="admin-subsection">
            <h3>{t('admin.casesByCourt')}</h3>
            {courtCounts.length ? (
              <div className="analytics-bars" aria-label={t('admin.liveCaseCountsByCourt')}>
                {courtCounts.map(item => (
                  <div className="analytics-bar-row" key={item.label}>
                    <span>{item.label}</span>
                    <div className="analytics-bar-track" role="img" aria-label={`${item.label}: ${item.count} cases`}>
                      <i style={{ width: `${(item.count / courtMaximum) * 100}%` }} />
                    </div>
                    <strong>{item.count}</strong>
                  </div>
                ))}
              </div>
            ) : <p className="empty-state">{t('admin.noLiveCourtDistribution')}</p>}
          </section>
        </div>
        <section className="admin-subsection">
          <h3>{t('admin.liveCaseStatusDistribution')}</h3>
          {statuses.length ? <DoughnutChart entries={statuses} t={t} /> : <p className="empty-state">{t('admin.noLiveStatus')}</p>}
        </section>
        <section className="admin-subsection">
          <h3>{t('admin.uploadedLinkedCaseStatuses')}</h3>
          {uploadedLinkedCases.length ? (
            <div className="dataset-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>{t('court.caseNumber')}</th>
                    <th>{t('court.caseTitle')}</th>
                    <th>{t('admin.court')}</th>
                    <th>{t('admin.status')}</th>
                    <th>{t('admin.uploadedCaseUser')}</th>
                    <th>{t('admin.uploadedCaseLawyer')}</th>
                    <th>{t('admin.datasetFile')}</th>
                  </tr>
                </thead>
                <tbody>
                  {uploadedLinkedCases.map(item => (
                    <tr key={`${item.dataset_filename}:${item.case_number}`}>
                      <td>{item.case_number}</td>
                      <td>{item.title}</td>
                      <td>{item.court_name}</td>
                      <td>{t(`court.${item.status === 'closed' ? 'closed' : item.status}`, { defaultValue: item.status })}</td>
                      <td>{item.public_user_email || '—'}</td>
                      <td>{item.lawyer_email || '—'}</td>
                      <td>{item.dataset_filename}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="empty-state">{t('admin.noUploadedLinkedCases')}</p>}
        </section>
        <section className="admin-subsection">
          <h3>{t('admin.durationDistribution')}</h3>
          <p>{t('admin.durationDaysDescription')}</p>
          {durations.length ? (
            <div className="analytics-bars" aria-label={t('admin.durationChart')}>
              {durations.map(([label, count]) => (
                <div className="analytics-bar-row" key={label}>
                  <span>{label}</span>
                  <div className="analytics-bar-track" role="img" aria-label={`${label}: ${count} cases`}>
                    <i style={{ width: `${(count / durationMaximum) * 100}%` }} />
                  </div>
                  <strong>{count}</strong>
                </div>
              ))}
            </div>
          ) : <p className="empty-state">{t('admin.noDurationData')}</p>}
        </section>
        <section className="admin-subsection">
          <h3>{t('admin.datasetUploadsApprovals')}</h3>
          {datasetStats ? (
            <>
              <div className="dataset-analytics-summary">
                {Object.entries(datasetStats).map(([label, count]) => (
                  <article key={label}><span>{label.replaceAll('_', ' ')}</span><strong>{count}</strong></article>
                ))}
              </div>
              {data.analytics?.validation_error_summary?.length ? (
                <div>
                  <h4>{t('admin.validationIssueSummary')}</h4>
                  <ul className="validation-errors">
                    {data.analytics.validation_error_summary.map(item => (
                      <li key={item.message}>{item.message} · {item.count}</li>
                    ))}
                  </ul>
                </div>
              ) : <p className="empty-state">{t('admin.noValidationWarnings')}</p>}
              <p>{t('admin.datasetAnalyticsSeparate')}</p>
            </>
          ) : <p className="empty-state">{t('admin.datasetStatsUnavailable')}</p>}
        </section>
      </div>
    )
  }

  function renderMlPerformance() {
    const report = data.mlPerformance
    const model = report?.models?.[0]
    if (!report || !model) {
      return <p className="empty-state">{t('admin.mlNoEvaluation')}</p>
    }

    const categories = model.confusion_matrix.labels
    const matrix = model.confusion_matrix.values
    const maxCell = Math.max(1, ...matrix.flat())
    const classMetrics = Object.entries(model.classification_report)
      .filter(([name, value]) => categories.includes(name) && value)

    return (
      <div className="ml-performance">
        <div className="workspace-heading">
          <div>
            <h2>{t('admin.mlTitle')}</h2>
            <p>{t('admin.mlDescription')}</p>
          </div>
          <span className="ml-evaluation-date">
            {t('admin.mlLastEvaluated')}: {formatDate(report.evaluation_date)}
          </span>
        </div>
        <section className="analytics-summary-grid" aria-label={t('admin.mlSummary')}>
          <article><span>{t('admin.mlAccuracy')}</span><strong>{formatMetric(model.accuracy)}</strong></article>
          <article><span>{t('admin.mlPrecision')}</span><strong>{formatMetric(model.macro_precision)}</strong></article>
          <article><span>{t('admin.mlRecall')}</span><strong>{formatMetric(model.macro_recall)}</strong></article>
          <article><span>{t('admin.mlF1')}</span><strong>{formatMetric(model.macro_f1)}</strong></article>
        </section>

        <section className="admin-subsection">
          <h3>{t('admin.mlDatasetAndModel')}</h3>
          <dl className="ml-version-details">
            <div><dt>{t('admin.mlModel')}</dt><dd>{model.name}</dd></div>
            <div><dt>{t('admin.mlModelVersion')}</dt><dd>{model.version}</dd></div>
            <div><dt>{t('admin.mlDatasetVersion')}</dt><dd>{report.dataset.version}</dd></div>
            <div><dt>{t('admin.mlDatasetSize')}</dt><dd>{report.dataset.size}</dd></div>
            <div><dt>{t('admin.mlTrainingSize')}</dt><dd>{report.dataset.training_size}</dd></div>
            <div><dt>{t('admin.mlTestingSize')}</dt><dd>{report.dataset.testing_size}</dd></div>
            <div><dt>{t('admin.mlMethod')}</dt><dd>{report.evaluation.method}</dd></div>
          </dl>
          <p className="ml-limitation">{report.dataset.provenance}</p>
        </section>

        <div className="analytics-chart-grid">
          <section className="admin-subsection">
            <h3>{t('admin.mlConfusionMatrix')}</h3>
            <p>{t('admin.mlConfusionAxes')}</p>
            <div className="ml-confusion-wrap">
              <table className="ml-confusion-table">
                <caption>{t('admin.mlConfusionMatrix')}</caption>
                <thead>
                  <tr>
                    <th scope="col">{t('admin.mlActualPredicted')}</th>
                    {categories.map(category => <th scope="col" key={category}>{category}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {matrix.map((row, rowIndex) => (
                    <tr key={categories[rowIndex]}>
                      <th scope="row">{categories[rowIndex]}</th>
                      {row.map((count, columnIndex) => (
                        <td
                          key={categories[columnIndex]}
                          style={{ '--heat-intensity': `${Math.round((count / maxCell) * 70)}%` }}
                          title={`${categories[rowIndex]} / ${categories[columnIndex]}: ${count}`}
                        >
                          {count}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <section className="admin-subsection">
            <h3>{t('admin.mlModelComparison')}</h3>
            <p>{t('admin.mlComparisonNote')}</p>
            <div className="ml-model-chart">
              {[[t('admin.mlAccuracy'), model.accuracy], [t('admin.mlPrecision'), model.macro_precision], [t('admin.mlRecall'), model.macro_recall], [t('admin.mlF1'), model.macro_f1]].map(([label, value]) => (
                <div className="ml-model-chart-row" key={label}>
                  <span>{label}</span>
                  <div className="ml-model-chart-track" role="img" aria-label={`${label}: ${formatMetric(value)}`}>
                    <i style={{ width: formatMetric(value) }} />
                  </div>
                  <strong>{formatMetric(value)}</strong>
                </div>
              ))}
            </div>
            <p className="ml-limitation">{report.evaluation.intent_classifier_status}</p>
          </section>
        </div>

        <section className="admin-subsection">
          <h3>{t('admin.mlCategoryMetrics')}</h3>
          <div className="audit-table-wrap">
            <table className="audit-table">
              <thead>
                <tr>
                  <th>{t('admin.mlCategory')}</th>
                  <th>{t('admin.mlPrecision')}</th>
                  <th>{t('admin.mlRecall')}</th>
                  <th>{t('admin.mlF1')}</th>
                  <th>{t('admin.mlSupport')}</th>
                </tr>
              </thead>
              <tbody>
                {classMetrics.map(([category, metrics]) => (
                  <tr key={category}>
                    <td>{category}</td>
                    <td>{formatMetric(metrics.precision)}</td>
                    <td>{formatMetric(metrics.recall)}</td>
                    <td>{formatMetric(metrics['f1-score'])}</td>
                    <td>{metrics.support}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="admin-subsection">
          <h3>{t('admin.mlPendingEvaluations')}</h3>
          <ul className="ml-pending-list">
            {Object.entries(report.pending_evaluations).map(([name, reason]) => (
              <li key={name}><strong>{name.replaceAll('_', ' ')}:</strong> {reason}</li>
            ))}
          </ul>
        </section>
      </div>
    )
  }

  function renderTab() {
    if (loading) return <p className="empty-state"><span className="loading-dot" />{t('admin.loadingAdminData')}</p>
    if (dataErrors[tab]) {
      return (
        <div className="admin-message" role="alert">
          {dataErrors[tab]} {t('admin.refreshToRetry')}
        </div>
      )
    }
    if (tab === 'overview') return renderOverview()
    if (tab === 'requests') return renderRequests()
    if (tab === 'lawyerProfiles') return renderLawyerProfiles()
    if (tab === 'datasets') return renderDatasets()
    if (tab === 'helpdesk') return renderHelpdesk()
    if (tab === 'analytics') return renderAnalytics()
    if (tab === 'mlPerformance') return renderMlPerformance()
    if (tab === 'documents') {
      return data.documents.length ? (
        <div className="approval-list">
          {data.documents.map(document => (
            <article className="approval-card" key={document.id}>
              <h3>{document.filename} · {document.document_type.replaceAll('_', ' ')}</h3>
              <div className="approval-meta">
                <span>{t('admin.case')}: <strong>{document.case_number}</strong></span>
                <span>{t('admin.court')}: <strong>{document.court_name}</strong></span>
                <span>{t('admin.uploadedBy')}: <strong>{document.uploaded_by}</strong></span>
                <span>{t('admin.uploaded')}: <strong>{formatDate(document.uploaded_at)}</strong></span>
              </div>
              <button className="secondary-button" onClick={() => downloadDocument(document)}>{t('admin.securePdfDownload')}</button>
            </article>
          ))}
        </div>
      ) : <p className="empty-state">{t('admin.noDocuments')}</p>
    }
    if (tab === 'notifications') {
      return data.notifications.length ? (
        <div className="approval-list">
          {data.notifications.map(item => (
            <article className="approval-card" key={item.id}>
              <h3>{item.title}</h3><p>{item.detail}</p><small>{formatDate(item.created_at)}</small>
            </article>
          ))}
        </div>
      ) : <p className="empty-state">{t('admin.noNotifications')}</p>
    }
    if (tab === 'audit') {
      return data.auditLogs.length ? (
        <div className="audit-table-wrap">
          <table className="audit-table">
            <thead><tr><th>{t('admin.when')}</th><th>{t('admin.actor')}</th><th>{t('admin.action')}</th><th>{t('admin.record')}</th><th>{t('admin.details')}</th></tr></thead>
            <tbody>{data.auditLogs.map(entry => (
              <tr key={entry.id}>
                <td>{formatDate(entry.created_at)}</td>
                <td>{entry.actor_email || t('admin.system')}</td>
                <td>{entry.action.replaceAll('_', ' ')}</td>
                <td>{entry.record_type} #{entry.record_id}</td>
                <td>{entry.details ? JSON.stringify(entry.details) : '—'}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      ) : <p className="empty-state">{t('admin.noAuditEvents')}</p>
    }
    return (
      <div className="admin-settings">
        <h3>{t('admin.systemHealth')}</h3>
        <p>{t('admin.api')}: <strong>{data.health?.api || t('admin.unknown')}</strong></p>
        <p>{t('admin.database')}: <strong>{data.health?.database || t('admin.unknown')}</strong></p>
        <p>{t('admin.emailNotifications')}: <strong>{data.health?.email_notifications_configured ? t('admin.configured') : t('admin.notConfigured')}</strong></p>
        <p className="settings-note">{t('admin.secretsHidden')}</p>
      </div>
    )
  }

  if (!token) {
    return (
      <div className="admin-shell admin-login-shell">
        <PlatformNavbar className="admin-navbar" homeHref="/staff.html">
          <PreferenceControls />
        </PlatformNavbar>
        <main className="admin-page">
          <section className="admin-workspace admin-login">
            <h1>{t('admin.signIn')}</h1>
            <p>{t('admin.loginDescription')}</p>
            <form onSubmit={signIn} className="admin-login-form">
              <label htmlFor="admin-email">{t('court.email')}</label>
              <input id="admin-email" type="email" autoComplete="username" value={email} onChange={event => setEmail(event.target.value)} required />
              <label htmlFor="admin-password">{t('court.password')}</label>
              <input id="admin-password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} required />
              <button type="button" className="secondary-button" aria-pressed={showPassword} onClick={() => setShowPassword(value => !value)}>
                {showPassword ? t('court.hidePassword') : t('court.showPassword')}
              </button>
              <button className="primary-button" type="submit" disabled={authBusy}>
                {authBusy ? t('court.signingIn') : t('court.login')}
              </button>
            </form>
            {message && <div className="admin-message" role="alert">{message}</div>}
          </section>
        </main>
        <footer className="welcome-footer admin-login-footer">{t('welcome.footer')}</footer>
      </div>
    )
  }

  return (
    <div className="admin-shell">
      <PlatformNavbar className="admin-navbar" homeHref="/staff.html">
        <div className="notification-wrap">
          <button className="secondary-button" onClick={signOut}>{t('admin.signOut')}</button>
          <button
            className={`notification-button ${data.notifications.length ? 'has-pending' : ''}`}
            onClick={() => setNotificationsOpen(open => !open)}
            aria-expanded={notificationsOpen}
          >
            {t('admin.notifications')} <span className="notification-count">{data.notifications.length}</span>
          </button>
          {notificationsOpen && (
            <div className="notification-menu">
              <h3>{t('admin.pendingItems')}</h3>
              {data.notifications.length ? data.notifications.slice(0, 8).map(item => (
                <button className="notification-item" key={item.id} onClick={() => {
                  setTab({ court_registration: 'requests', dataset_upload: 'datasets', support_ticket: 'helpdesk' }[item.type] || 'notifications')
                  setNotificationsOpen(false)
                }}>
                  <strong>{item.title}</strong><span>{item.detail}</span><small>{formatDate(item.created_at)}</small>
                </button>
              )) : <p className="empty-state">{t('admin.noPendingItems')}</p>}
              <button className="secondary-button" onClick={refresh}>{t('admin.refresh')}</button>
            </div>
          )}
        </div>
        <PreferenceControls />
      </PlatformNavbar>

      <main className="admin-page">
        <header className="admin-header">
          <div>
            <span className="admin-eyebrow">{t('admin.administration')}</span>
            <h1>{t('admin.title')}</h1>
            <p>{t('admin.manageDescription')}</p>
          </div>
        </header>

      <section className="admin-stats">
        <article className="stat-card"><span className="stat-label">{t('admin.uploadedDatasets')}</span><strong>{data.overview?.datasets.total ?? 0}</strong><small>{data.overview?.datasets.pending ?? 0} {t('admin.awaitingApproval')}</small></article>
        <article className="stat-card"><span className="stat-label">{t('admin.courtRegistrations')}</span><strong>{data.overview?.court_registrations.total ?? 0}</strong><small>{data.overview?.court_registrations.pending ?? 0} {t('admin.pending')}</small></article>
        <article className="stat-card stat-highlight"><span className="stat-label">{t('admin.pendingApprovals')}</span><strong>{pendingCount}</strong><small>{t('admin.registrationDatasetReviews')}</small></article>
        <article className="stat-card"><span className="stat-label">{t('admin.systemHealth')}</span><strong>{data.health?.status || '—'}</strong>        <small>API {data.health?.api || t('admin.unknown')} · DB {data.health?.database || t('admin.unknown')}</small></article>
      </section>

      {message && <div className="admin-message" role="status">{message}</div>}
      <section className="admin-workspace">
        <div className="workspace-heading">
          <div><h2>{t('admin.administrationCentre')}</h2><p>{t('admin.centreDescription')}</p></div>
          <button className="secondary-button" onClick={refresh}>{t('admin.refreshData')}</button>
        </div>
        <nav className="admin-tabs" aria-label={t('admin.sections')}>
          {NAV_ITEMS.map(([key, labelKey]) => (
            <button
              key={key}
              type="button"
              className={tab === key ? 'active' : ''}
              aria-current={tab === key ? 'page' : undefined}
              onClick={() => { setTab(key); setFilter('all') }}
            >
              {t(`admin.${labelKey}`)}
              {key === 'requests' && <span>{pendingRequests.length}</span>}
              {key === 'datasets' && <span>{data.datasets.length}</span>}
              {key === 'helpdesk' && <span>{data.tickets.length}</span>}
            </button>
          ))}
        </nav>
        {renderTab()}
      </section>
      <footer className="admin-footer">{t('admin.footer')}</footer>
      </main>
    </div>
  )
}
