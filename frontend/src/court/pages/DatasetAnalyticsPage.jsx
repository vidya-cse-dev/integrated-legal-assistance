import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  LabelList,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiErrorMessage, readApiResponse } from '../../apiErrors'
import { cleanDisplayText } from '../../displayText'
import { getAuthItem } from '../../authStorage.js'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')
const CHART_COLORS = ['#244c78', '#c39a4a', '#7794b2', '#536b88', '#91a8bf', '#66836f', '#b8795d']
const formatNumber = value => Number(value || 0).toLocaleString('en-IN')

function DatasetDonut({ title, items, emptyMessage, description }) {
  const chartItems = items.filter(item => Number(item.count) > 0)
  const total = chartItems.reduce((sum, item) => sum + Number(item.count), 0)
  return (
    <section className="dataset-analytics-card">
      <h2>{title}</h2>
      {description && <p className="dataset-chart-description">{description}</p>}
      {total === 0 ? (
        <p className="dataset-analytics-empty">{emptyMessage}</p>
      ) : (
        <div className="dataset-rechart-donut">
          <ResponsiveContainer width="100%" height={270}>
            <PieChart>
              <Pie
                data={chartItems}
                dataKey="count"
                nameKey="label"
                innerRadius={66}
                outerRadius={96}
                paddingAngle={2}
                stroke="#fff"
                strokeWidth={2}
              >
                {chartItems.map((item, index) => (
                  <Cell key={item.label} fill={CHART_COLORS[index % CHART_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip formatter={(value, name) => [formatNumber(value), name]} />
              <Legend verticalAlign="bottom" height={40} />
            </PieChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  )
}

function DatasetBarChart({ items, dataKey = 'count', nameKey = 'label', emptyMessage, color = '#244c78', recordsLabel }) {
  if (!items.length) {
    return <p className="dataset-analytics-empty">{emptyMessage}</p>
  }
  return (
    <div className="dataset-rechart-bars" style={{ height: Math.max(240, Math.min(items.length * 38, 360)) }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={items} layout="vertical" margin={{ top: 4, right: 20, bottom: 4, left: 8 }}>
          <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
          <XAxis type="number" allowDecimals={false} />
          <YAxis
            type="category"
            dataKey={nameKey}
            width={125}
            tick={{ fill: 'var(--chart-text)', fontSize: 11 }}
          />
          <Tooltip formatter={(value, name) => [formatNumber(value), name]} />
          <Bar dataKey={dataKey} name={recordsLabel} fill={color} radius={[0, 5, 5, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function CourtCaseStatusChart({ state, t }) {
  const statuses = ['pending', 'ongoing', 'closed']
  const counts = Object.fromEntries(
    (state.data?.statuses || []).map(item => [item.status, Number(item.count) || 0]),
  )
  const items = statuses.map(status => ({
    status: t(`court.${status}`),
    count: counts[status] || 0,
    color: {
      pending: '#c39a4a',
      ongoing: '#4b83b6',
      closed: '#66836f',
    }[status],
  }))

  return (
    <section className="dataset-analytics-card dataset-case-status-chart">
      <h2>{t('court.caseStatusDistribution')}</h2>
      <p className="dataset-chart-description">{t('court.caseStatusDistributionDescription')}</p>
      {state.loading ? (
        <p role="status">{t('analytics.loadingHistory')}</p>
      ) : state.error ? (
        <div className="dataset-analytics-alert" role="alert">{cleanDisplayText(state.error)}</div>
      ) : (
        <>
          <div className="dataset-rechart-bars dataset-status-distribution-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={items} margin={{ top: 24, right: 18, bottom: 8, left: 8 }}>
                <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                <XAxis dataKey="status" tick={{ fill: 'var(--chart-text)', fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
                <Tooltip formatter={value => [formatNumber(value), t('analytics.records')]} />
                <Bar dataKey="count" name={t('analytics.records')} radius={[5, 5, 0, 0]}>
                  {items.map(item => <Cell key={item.status} fill={item.color} />)}
                  <LabelList dataKey="count" position="top" formatter={formatNumber} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="dataset-chart-description" role="status">
            {t('court.unverifiedCaseCount', {
              count: formatNumber(state.data?.unverified_cases),
            })}
          </p>
        </>
      )}
    </section>
  )
}

function MonthlyFilingsChart({ items, available, t }) {
  if (!available) {
    return <p className="dataset-analytics-empty">{t('analytics.missingFilingDate')}</p>
  }
  if (!items.length) {
    return <p className="dataset-analytics-empty">{t('analytics.noValidFilingDates')}</p>
  }
  const chartItems = items.map(item => ({
    ...item,
    month_label: new Date(`${item.month}-01T00:00:00`).toLocaleDateString(document.documentElement.lang || undefined, {
      month: 'short',
      year: '2-digit',
    }),
  }))
  return (
    <div className="dataset-rechart-bars dataset-monthly-rechart">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartItems} margin={{ top: 10, right: 16, bottom: 5, left: 0 }}>
          <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
          <XAxis dataKey="month_label" tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
          <YAxis allowDecimals={false} tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
          <Tooltip formatter={(value) => [formatNumber(value), t('analytics.filingsOverTime')]} />
          <Legend />
          <Bar dataKey="count" name={t('analytics.filedCases')} fill="#244c78" radius={[5, 5, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function MonthlyActivityChart({ items, t }) {
  if (!items.length) {
    return <p className="dataset-analytics-empty">{t('analytics.noValidFilingDates')}</p>
  }
  const chartItems = items.map(item => ({
    ...item,
    month_label: new Date(`${item.month}-01T00:00:00`).toLocaleDateString(document.documentElement.lang || undefined, {
      month: 'short',
      year: '2-digit',
    }),
  }))
  return (
    <div className="dataset-rechart-bars dataset-monthly-rechart">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={chartItems} margin={{ top: 10, right: 16, bottom: 5, left: 0 }}>
          <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
          <XAxis dataKey="month_label" tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
          <YAxis allowDecimals={false} tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
          <Tooltip formatter={value => [formatNumber(value), t('analytics.records')]} />
          <Legend />
          <Line type="monotone" dataKey="filed" name={t('analytics.filedCases')} stroke="#244c78" strokeWidth={2} dot={{ r: 3 }} />
          <Line type="monotone" dataKey="disposed" name={t('analytics.disposedCases')} stroke="#66836f" strokeWidth={2} dot={{ r: 3 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

function DataQualityChart({ validRows, invalidRows, t }) {
  const qualityItems = [
    { label: t('analytics.validRows'), count: Number(validRows || 0) },
    { label: t('analytics.invalidRows'), count: Number(invalidRows || 0) },
  ]
  return (
    <DatasetDonut
      title={t('analytics.dataQuality')}
      items={qualityItems}
      emptyMessage={t('analytics.countsUnavailable')}
      description={t('analytics.validationCounts')}
    />
  )
}

function ColumnProfile({ profile, totalRows, t }) {
  if (!profile.length) {
    return <p className="dataset-analytics-empty">{t('analytics.noHeaders')}</p>
  }
  const chartItems = profile.map(item => ({
    ...item,
    completeness: totalRows ? Math.round(item.non_empty * 100 / totalRows) : 0,
  }))
  return (
    <>
      <div className="dataset-column-chart">
        <ResponsiveContainer width="100%" height={Math.max(220, Math.min(profile.length * 34, 360))}>
          <BarChart data={chartItems} layout="vertical" margin={{ top: 4, right: 20, bottom: 4, left: 8 }}>
            <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
            <XAxis type="number" domain={[0, 100]} unit="%" />
            <YAxis type="category" dataKey="column" width={130} tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
            <Tooltip formatter={(value, name) => [`${formatNumber(value)}%`, name]} />
            <Bar dataKey="completeness" name={t('analytics.complete')} fill="#66836f" radius={[0, 5, 5, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="dataset-table-wrap">
        <table>
          <thead><tr><th>{t('analytics.column')}</th><th>{t('analytics.nonEmpty')}</th><th>{t('analytics.empty')}</th><th>{t('analytics.complete')}</th></tr></thead>
          <tbody>{chartItems.map(item => (
            <tr key={item.column}>
              <td>{item.column}</td>
              <td>{formatNumber(item.non_empty)}</td>
              <td>{formatNumber(item.empty)}</td>
              <td>{item.completeness}%</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </>
  )
}

function DatasetStatus({ value, t }) {
  const normalized = String(value || 'unknown').toLowerCase()
  return (
    <span className={`dataset-status-badge status-${normalized}`}>
      {t(`court.${normalized}`, { defaultValue: normalized.replaceAll('_', ' ') })}
    </span>
  )
}

export default function DatasetAnalyticsPage({ token, onUploadDataset }) {
  const { t } = useTranslation()
  const [datasets, setDatasets] = useState([])
  const [selectedDatasetId, setSelectedDatasetId] = useState('all')
  const [filters, setFilters] = useState({
    caseType: '',
    status: '',
    court: '',
    dateFrom: '',
    dateTo: '',
    dataSource: 'all',
  })
  const [datasetListState, setDatasetListState] = useState({ loading: true, error: '' })
  const [listRefresh, setListRefresh] = useState(0)
  const [analyticsRefresh, setAnalyticsRefresh] = useState(0)
  const [analyticsState, setAnalyticsState] = useState({ loading: false, data: null, error: '' })
  const [statusDistributionState, setStatusDistributionState] = useState({
    loading: true,
    data: null,
    error: '',
  })
  const [modelMode, setModelMode] = useState('demo')
  const [modelDatasetId, setModelDatasetId] = useState('')
  const [modelRunState, setModelRunState] = useState({
    loading: false,
    data: null,
    error: '',
  })
  const [uploadedCasesState, setUploadedCasesState] = useState({
    requestKey: '',
    cases: [],
    total: 0,
    error: '',
  })
  const [caseAccounts, setCaseAccounts] = useState({ public_users: [], lawyers: [] })
  const [caseAccountsError, setCaseAccountsError] = useState('')
  const [caseAssignments, setCaseAssignments] = useState({})
  const [caseStatuses, setCaseStatuses] = useState({})
  const [caseDisposals, setCaseDisposals] = useState({})
  const [caseAction, setCaseAction] = useState({
    rowIndex: null,
    error: '',
    success: '',
    busy: false,
  })
  const [uploadedCaseOffset, setUploadedCaseOffset] = useState(0)

  useEffect(() => {
    let active = true
    fetch(`${API_BASE_URL}/admin/datasets/mine`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        const result = await readApiResponse(response)
        if (!response.ok) throw new Error(result?.detail || `Could not load datasets (${response.status}).`)
        if (!Array.isArray(result)) throw new Error('Dataset history returned an unexpected response.')
        if (!active) return
        setDatasets(result)
        setSelectedDatasetId(current => (
          current === 'all' || result.some(dataset => String(dataset.id) === current)
            ? current
            : 'all'
        ))
        setDatasetListState({ loading: false, error: '' })
      })
      .catch(error => {
        if (active) {
          setDatasetListState({
            loading: false,
            error: apiErrorMessage(error, 'Could not load your datasets.'),
          })
        }
      })
    return () => { active = false }
  }, [token, listRefresh])

  useEffect(() => {
    if (!token) return undefined
    let active = true
    fetch(`${API_BASE_URL}/admin/datasets/analytics/status-distribution/mine`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        const result = await readApiResponse(response)
        if (!response.ok) throw new Error(result?.detail || 'Could not load case status counts.')
        if (active) setStatusDistributionState({ loading: false, data: result, error: '' })
      })
      .catch(error => {
        if (active) {
          setStatusDistributionState({
            loading: false,
            data: null,
            error: apiErrorMessage(error, 'Could not load case status counts.'),
          })
        }
      })
    return () => { active = false }
  }, [token, analyticsRefresh, listRefresh])

  useEffect(() => {
    if (!token) return undefined
    let active = true
    fetch(`${API_BASE_URL}/admin/datasets/case-accounts`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        const result = await readApiResponse(response)
        if (!response.ok) throw new Error(result?.detail || 'Could not load User and Lawyer accounts.')
        if (active) {
          setCaseAccounts(result)
          setCaseAccountsError('')
        }
      })
      .catch(error => {
        if (active) setCaseAccountsError(apiErrorMessage(error, 'Could not load account links.'))
      })
    return () => { active = false }
  }, [token])

  const selectedDataset = datasets.find(item => String(item.id) === selectedDatasetId) || null
  const modelDatasets = datasets.filter(dataset => (
    dataset.approval_status === 'approved' &&
    dataset.validation_status === 'valid' &&
    Number(dataset.validation_report?.invalid_rows || 0) === 0 &&
    !dataset.validation_report?.archived_at &&
    ['court_cases', 'historical_cases'].includes(
      dataset.validation_report?.dataset_type || dataset.source_type || 'court_cases'
    )
  ))
  const modelDatasetOptions = datasets.filter(dataset => (
    !dataset.validation_report?.archived_at &&
    ['court_cases', 'historical_cases'].includes(
      dataset.validation_report?.dataset_type || dataset.source_type || 'court_cases'
    )
  ))
  const pendingModelDatasets = modelDatasetOptions.filter(
    dataset => dataset.approval_status === 'pending'
  )
  const allSourcesSelected = selectedDatasetId === 'all'
  const validationReport = selectedDataset?.validation_report || {}
  const analyticsAllowed = allSourcesSelected || (selectedDataset?.approval_status === 'approved' &&
    selectedDataset?.validation_status === 'valid' &&
    Number(validationReport.invalid_rows || 0) === 0)
  const uploadedCasesRequestKey = token && modelMode === 'upload' && modelDatasetId
    ? `${modelDatasetId}:${uploadedCaseOffset}`
    : ''
  const uploadedCasesLoading = Boolean(
    uploadedCasesRequestKey && uploadedCasesState.requestKey !== uploadedCasesRequestKey
  )

  useEffect(() => {
    if (!token || modelMode !== 'upload' || !modelDatasetId) {
      return undefined
    }
    let active = true
    const requestKey = `${modelDatasetId}:${uploadedCaseOffset}`
    fetch(
      `${API_BASE_URL}/admin/datasets/${modelDatasetId}/cases?offset=${uploadedCaseOffset}&limit=50`,
      { headers: { Authorization: `Bearer ${token}` } },
    )
      .then(async response => {
        const result = await readApiResponse(response)
        if (!response.ok) throw new Error(result?.detail || 'Could not load uploaded cases.')
        if (!active) return
        setUploadedCasesState({
          requestKey,
          cases: result.cases || [],
          total: Number(result.total) || 0,
          error: '',
        })
        setCaseAssignments(Object.fromEntries(
          (result.cases || []).map(item => [item.row_index, {
            public_user_id: item.public_user_id ? String(item.public_user_id) : '',
            lawyer_user_id: item.lawyer_user_id ? String(item.lawyer_user_id) : '',
          }]),
        ))
        setCaseStatuses(Object.fromEntries(
          (result.cases || []).map(item => [item.row_index, item.status]),
        ))
        setCaseDisposals(Object.fromEntries(
          (result.cases || []).map(item => [item.row_index, {
            decision_date: item.decision_date || '',
            status_remarks: item.status_remarks || '',
          }]),
        ))
      })
      .catch(error => {
        if (active) {
          setUploadedCasesState(current => ({
            ...current,
            requestKey,
            error: apiErrorMessage(error, 'Could not load uploaded cases.'),
          }))
        }
      })
    return () => { active = false }
  }, [token, modelMode, modelDatasetId, uploadedCaseOffset])

  const queryKey = useMemo(() => {
    const params = new URLSearchParams()
    if (allSourcesSelected) {
      params.set('scope', 'all')
      params.set('data_source', filters.dataSource)
    } else {
      params.set('dataset_id', selectedDatasetId)
    }
    if (filters.caseType) params.set('case_type', filters.caseType)
    if (filters.status) params.set('status', filters.status)
    if (filters.court) params.set('court_name', filters.court)
    if (filters.dateFrom) params.set('date_from', filters.dateFrom)
    if (filters.dateTo) params.set('date_to', filters.dateTo)
    return params.toString()
  }, [selectedDatasetId, filters, allSourcesSelected])

  useEffect(() => {
    if (!token || (!allSourcesSelected && !selectedDatasetId) || !analyticsAllowed) {
      return undefined
    }
    let active = true
    fetch(`${API_BASE_URL}/admin/datasets/analytics/mine?${queryKey}`, {
      headers: { Authorization: `Bearer ${token}` },
    })
      .then(async response => {
        const result = await readApiResponse(response)
        if (!response.ok) throw new Error(result?.detail || `Could not analyze dataset (${response.status}).`)
        if (!result || typeof result !== 'object') throw new Error('Dataset analytics returned an unexpected response.')
        return result
      })
      .then(result => {
        if (active) setAnalyticsState({ loading: false, data: result, error: '' })
      })
      .catch(error => {
        if (active) {
          setAnalyticsState({
            loading: false,
            data: null,
            error: apiErrorMessage(error, 'Could not analyze this dataset.'),
          })
        }
      })
    return () => { active = false }
  }, [token, selectedDatasetId, queryKey, analyticsAllowed, analyticsRefresh, allSourcesSelected])

  function updateFilter(name, value) {
    setFilters(current => ({ ...current, [name]: value }))
    setAnalyticsState({ loading: true, data: null, error: '' })
  }

  function clearFilters() {
    setFilters({ caseType: '', status: '', court: '', dateFrom: '', dateTo: '', dataSource: 'all' })
    setAnalyticsState({ loading: true, data: null, error: '' })
  }

  async function runCourtModels() {
    setModelRunState({ loading: true, data: null, error: '' })
    try {
      const activeToken = (
        getAuthItem('courtToken') ||
        getAuthItem('access_token') ||
        token ||
        ''
      ).replace(/^Bearer\s+/i, '').trim()
      if (!activeToken) {
        throw new Error('Your Court Staff session is missing. Please sign in again.')
      }
      const response = await fetch(`${API_BASE_URL}/admin/datasets/analytics/models/run`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${activeToken}`,
        },
        body: JSON.stringify({
          mode: modelMode,
          dataset_id: modelMode === 'upload' ? Number(modelDatasetId) : null,
        }),
      })
      const result = await readApiResponse(response)
      if (!response.ok) {
        throw new Error(result?.detail || `Could not run Court analyses (${response.status}).`)
      }
      setModelRunState({ loading: false, data: result, error: '' })
    } catch (error) {
      setModelRunState({
        loading: false,
        data: null,
        error: apiErrorMessage(error, t('analytics.modelRunFailed')),
      })
    }
  }

  async function saveUploadedCase(item, status) {
    const assignment = caseAssignments[item.row_index] || {}
    const disposal = caseDisposals[item.row_index] || {}
    const closing = status === 'closed' && item.status !== 'closed'
    if (closing && (!disposal.decision_date || !disposal.status_remarks?.trim())) {
      setCaseAction({
        rowIndex: item.row_index,
        error: t('court.closureDetailsRequired'),
        success: '',
        busy: false,
      })
      return
    }
    if (closing && !window.confirm(
      t('court.confirmCloseUploadedCase', { caseNumber: item.case_number }),
    )) return
    setCaseAction({ rowIndex: item.row_index, error: '', success: '', busy: true })
    try {
      const response = await fetch(
        `${API_BASE_URL}/admin/datasets/${modelDatasetId}/case-status`,
        {
          method: 'PATCH',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            row_index: item.row_index,
            case_number: item.case_number,
            status,
            public_user_id: assignment.public_user_id ? Number(assignment.public_user_id) : null,
            lawyer_user_id: assignment.lawyer_user_id ? Number(assignment.lawyer_user_id) : null,
            decision_date: disposal.decision_date || null,
            status_remarks: disposal.status_remarks?.trim() || null,
          }),
        },
      )
      const result = await readApiResponse(response)
      if (!response.ok) throw new Error(result?.detail || t('court.closeCaseFailed'))
      setUploadedCasesState(current => ({
        ...current,
        cases: current.cases.map(row => row.row_index === item.row_index ? result : row),
      }))
      setCaseStatuses(current => ({ ...current, [item.row_index]: result.status }))
      setCaseDisposals(current => ({
        ...current,
        [item.row_index]: {
          decision_date: result.decision_date || '',
          status_remarks: result.status_remarks || '',
        },
      }))
      setCaseAction({
        rowIndex: null,
        error: '',
        success: t('court.caseStatusSaved'),
        busy: false,
      })
      setAnalyticsRefresh(value => value + 1)
    } catch (error) {
      setCaseAction({
        rowIndex: item.row_index,
        error: apiErrorMessage(error, t('court.closeCaseFailed')),
        success: '',
        busy: false,
      })
    }
  }

  const data = analyticsState.data
  const analyticsLoading = analyticsAllowed &&
    (analyticsState.loading || (!analyticsState.data && !analyticsState.error))
  const datasetAnalytics = data?.dataset_wide
  const courtAnalytics = data?.court_specific
  const statusItems = datasetAnalytics?.by_status || []
  const caseTypeItems = datasetAnalytics?.by_type || []
  const courtItems = datasetAnalytics?.by_court || []
  const columnProfile = data?.column_profile || []
  const meta = data?.selected_dataset?.validation_report || validationReport
  const sourceItems = data?.source_breakdown || []
  const datasetSourceItems = data?.dataset_breakdown || []
  const durationItems = Object.entries(datasetAnalytics?.duration_distribution || {}).map(([label, count]) => ({
    label,
    count,
  }))
  const sourceChartItems = sourceItems.map(item => ({
    label: item.source === 'manual'
      ? t('analytics.manualCases')
      : t('analytics.uploadedCases'),
    count: item.count,
  }))
  const localizedStatus = value => ({
    pending: t('court.pending'),
    ongoing: t('court.ongoing'),
    disposed: t('court.disposed'),
    closed: t('court.closed'),
    unverified: t('court.unverified'),
  }[String(value || '').toLowerCase()] || value)

  return (
    <div className="dataset-analytics-page">
      <header className="dataset-analytics-header">
        <div>
          <p className="court-eyebrow">{t('analytics.eyebrow')}</p>
          <h1>{t('analytics.title')}</h1>
          <p>{t('analytics.description')}</p>
        </div>
        <div className="dataset-analytics-actions">
          <button
            type="button"
            onClick={() => {
              setDatasetListState({ loading: true, error: '' })
              setListRefresh(value => value + 1)
            }}
          >
            {t('analytics.refreshStatus')}
          </button>
          <button type="button" className="court-analytics-button" onClick={onUploadDataset}>
            {t('analytics.uploadDataset')}
          </button>
        </div>
      </header>

      {datasetListState.error && (
        <div className="dataset-analytics-alert" role="alert">
          {cleanDisplayText(datasetListState.error)}
          <button type="button" onClick={() => {
            setDatasetListState({ loading: true, error: '' })
            setListRefresh(value => value + 1)
          }}>
            {t('analytics.retry')}
          </button>
        </div>
      )}

      {datasetListState.loading ? (
        <section className="dataset-analytics-card" role="status">{t('analytics.loadingHistory')}</section>
      ) : (
        <>
          <section className="dataset-selection-panel">
            <label htmlFor="dataset-analytics-select">{t('analytics.selectDataset')}</label>
            <select
              id="dataset-analytics-select"
              value={selectedDatasetId}
              onChange={event => {
                setSelectedDatasetId(event.target.value)
                setFilters({ caseType: '', status: '', court: '', dateFrom: '', dateTo: '', dataSource: 'all' })
                setAnalyticsState({ loading: true, data: null, error: '' })
              }}
            >
              <option value="all">{t('analytics.allDataSources')}</option>
              {datasets.map(dataset => (
                <option key={dataset.id} value={dataset.id}>
                  {dataset.filename} · {t(`court.${dataset.approval_status}`, { defaultValue: dataset.approval_status })} · {t(`court.${dataset.validation_status}`, { defaultValue: dataset.validation_status })}
                </option>
              ))}
            </select>
          </section>

          <CourtCaseStatusChart state={statusDistributionState} t={t} />

          {allSourcesSelected && datasets.length === 0 && (
            <section className="dataset-analytics-card dataset-analytics-empty-state">
              <h2>{t('analytics.noDatasets')}</h2>
              <p>{t('analytics.manualCasesStillIncluded')}</p>
              <button type="button" className="court-analytics-button" onClick={onUploadDataset}>{t('analytics.goToUpload')}</button>
            </section>
          )}

          {selectedDataset && (
            <section className="dataset-information-card" aria-labelledby="dataset-information-heading">
              <div className="dataset-information-heading">
                <div>
                  <p className="court-eyebrow">{t('analytics.selectedFile')}</p>
                  <h2 id="dataset-information-heading">{selectedDataset.filename}</h2>
                  <p>{t('analytics.uploaded')} {selectedDataset.created_at ? new Date(selectedDataset.created_at).toLocaleString(document.documentElement.lang || undefined) : t('analytics.dateUnavailable')}</p>
                </div>
                <div className="dataset-status-group">
                  <span>{t('analytics.approval')} <DatasetStatus value={selectedDataset.approval_status} t={t} /></span>
                  <span>{t('analytics.validation')} <DatasetStatus value={selectedDataset.validation_status} t={t} /></span>
                </div>
              </div>
              <dl className="dataset-information-grid">
                <div><dt>{t('analytics.totalRows')}</dt><dd>{formatNumber(meta.total_rows ?? meta.row_count)}</dd></div>
                <div><dt>{t('analytics.validRows')}</dt><dd>{formatNumber(meta.valid_rows)}</dd></div>
                <div><dt>{t('analytics.invalidRows')}</dt><dd>{formatNumber(meta.invalid_rows)}</dd></div>
                <div><dt>{t('analytics.reviewNotes')}</dt><dd>{selectedDataset.review_notes || t('analytics.noReviewNotes')}</dd></div>
              </dl>
            </section>
          )}

          {!analyticsAllowed && selectedDataset && (
            <section className="dataset-analytics-alert" role="status">
              {selectedDataset.validation_status !== 'valid' || Number(validationReport.invalid_rows || 0) > 0
                ? t('analytics.validationBlocked')
                : t('analytics.pendingReview', { status: localizedStatus(selectedDataset.approval_status) })}
            </section>
          )}

          {analyticsAllowed && (
            <>
              <section className="dataset-filters" aria-label={t('analytics.filters')}>
                {allSourcesSelected && (
                  <label>{t('analytics.dataSource')}
                    <select value={filters.dataSource} onChange={event => updateFilter('dataSource', event.target.value)}>
                      <option value="all">{t('analytics.allDataSources')}</option>
                      <option value="manual">{t('analytics.manualCases')}</option>
                      <option value="uploaded">{t('analytics.uploadedCases')}</option>
                    </select>
                  </label>
                )}
                <label>{t('analytics.caseType')}
                  <select value={filters.caseType} onChange={event => updateFilter('caseType', event.target.value)} disabled={!data?.filters?.case_type_available}>
                    <option value="">{t('analytics.allTypes')}</option>
                    {(data?.filters?.case_types || []).map(value => <option key={value}>{value}</option>)}
                  </select>
                </label>
                <label>{t('analytics.status')}
                  <select value={filters.status} onChange={event => updateFilter('status', event.target.value)} disabled={!datasetAnalytics?.status_available}>
                    <option value="">{t('analytics.allStatuses')}</option>
                    {(data?.filters?.statuses || []).map(value => <option key={value} value={value}>{localizedStatus(value)}</option>)}
                  </select>
                </label>
                <label>{t('analytics.court')}
                  <select value={filters.court} onChange={event => updateFilter('court', event.target.value)} disabled={!data?.filters?.court_available}>
                    <option value="">{t('analytics.allCourts')}</option>
                    {(data?.filters?.courts || []).map(value => <option key={value}>{value}</option>)}
                  </select>
                </label>
                <label>{t('analytics.filingDateFrom')}
                  <input type="date" value={filters.dateFrom} max={filters.dateTo || undefined} onChange={event => updateFilter('dateFrom', event.target.value)} disabled={!data?.filters?.filing_date_available} />
                </label>
                <label>{t('analytics.filingDateTo')}
                  <input type="date" value={filters.dateTo} min={filters.dateFrom || undefined} onChange={event => updateFilter('dateTo', event.target.value)} disabled={!data?.filters?.filing_date_available} />
                </label>
                <button type="button" onClick={clearFilters}>{t('analytics.clearFilters')}</button>
              </section>

              {analyticsState.error && (
                <div className="dataset-analytics-alert" role="alert">
                  {cleanDisplayText(analyticsState.error)}
                  <button type="button" onClick={() => {
                    setAnalyticsState({ loading: true, data: null, error: '' })
                    setAnalyticsRefresh(value => value + 1)
                  }}>{t('analytics.retry')}</button>
                </div>
              )}
              {analyticsLoading && !data ? (
                <section className="dataset-analytics-card" role="status">{t('analytics.analyzing')}</section>
              ) : data ? (
                <>
                  <div className="dataset-scope-heading">
                    <div>
                      <p className="court-eyebrow">{t('analytics.datasetWide')}</p>
                      <h2>{allSourcesSelected ? t('analytics.centralAnalytics') : t('analytics.selectedFileAnalytics')}</h2>
                    </div>
                    <span>{allSourcesSelected ? t('analytics.deduplicatedSourceNote') : t('analytics.independentFromLive')}</span>
                  </div>
                  {allSourcesSelected ? (
                    <div className="dataset-kpi-grid">
                      <article><span>{t('analytics.uniqueCases')}</span><strong>{formatNumber(datasetAnalytics?.total_cases)}</strong></article>
                      <article><span>{t('analytics.manualCases')}</span><strong>{formatNumber(sourceItems.find(item => item.source === 'manual')?.count)}</strong></article>
                      <article><span>{t('analytics.uploadedCases')}</span><strong>{formatNumber(sourceItems.find(item => item.source === 'uploaded')?.count)}</strong></article>
                      <article><span>{t('analytics.duplicatesRemoved')}</span><strong>{formatNumber(data.duplicate_records_removed)}</strong></article>
                    </div>
                  ) : (
                    <div className="dataset-kpi-grid">
                      <article><span>{t('analytics.totalUploadedRows')}</span><strong>{formatNumber(data.total_rows)}</strong></article>
                      <article><span>{t('analytics.validRows')}</span><strong>{formatNumber(data.valid_rows)}</strong></article>
                      <article><span>{t('analytics.invalidRows')}</span><strong>{formatNumber(data.invalid_rows)}</strong></article>
                      <article><span>{t('analytics.casesInFilters')}</span><strong>{formatNumber(datasetAnalytics?.total_cases)}</strong></article>
                    </div>
                  )}

                  <div className="dataset-analytics-grid">
                    <DatasetDonut
                      title={t('analytics.caseTypeDistribution')}
                      items={caseTypeItems}
                      emptyMessage={data.filters.case_type_available
                        ? t('analytics.noCaseTypes')
                        : t('analytics.missingCaseType')}
                      description={t('analytics.actualCaseTypes')}
                    />
                    <DatasetDonut
                      title={t('analytics.caseStatus')}
                      items={statusItems.map(item => ({ ...item, label: localizedStatus(item.label.toLowerCase()) }))}
                      emptyMessage={datasetAnalytics?.status_available
                        ? t('analytics.noStatus')
                        : t('analytics.missingStatus')}
                      description={t('analytics.pendingDisposed')}
                    />
                    <section className="dataset-analytics-card dataset-filings-card">
                      <h2>{allSourcesSelected ? t('analytics.filingsAndDisposals') : t('analytics.filingsOverTime')}</h2>
                      {allSourcesSelected ? (
                        <MonthlyActivityChart items={datasetAnalytics?.by_month || []} t={t} />
                      ) : (
                        <MonthlyFilingsChart
                          items={datasetAnalytics?.by_month || []}
                          available={datasetAnalytics?.filing_dates_available || data.filters.filing_date_available}
                          t={t}
                        />
                      )}
                    </section>
                    {allSourcesSelected && (
                      <>
                        <section className="dataset-analytics-card">
                          <h2>{t('analytics.durationDistribution')}</h2>
                          <DatasetBarChart
                            items={durationItems}
                            emptyMessage={t('analytics.noDurationRecords')}
                            recordsLabel={t('analytics.records')}
                            color="#66836f"
                          />
                        </section>
                        <section className="dataset-analytics-card">
                          <h2>{t('analytics.recordsBySource')}</h2>
                          <DatasetBarChart
                            items={sourceChartItems}
                            emptyMessage={t('analytics.noSourceRecords')}
                            recordsLabel={t('analytics.records')}
                          />
                        </section>
                        <section className="dataset-analytics-card">
                          <h2>{t('analytics.recordsByDataset')}</h2>
                          <DatasetBarChart
                            items={datasetSourceItems.map(item => ({ label: item.label, count: item.count }))}
                            emptyMessage={t('analytics.noDatasetRecords')}
                            recordsLabel={t('analytics.records')}
                          />
                        </section>
                      </>
                    )}
                    <section className="dataset-analytics-card">
                      <h2>{t('analytics.courtDistribution')}</h2>
                      {data.filters.court_available ? (
                        <DatasetBarChart
                          items={courtItems}
                          emptyMessage={t('analytics.noCourts')}
                          recordsLabel={t('analytics.records')}
                        />
                      ) : (
                        <p className="dataset-analytics-empty">{t('analytics.missingCourt')}</p>
                      )}
                    </section>
                    <section className="dataset-analytics-card">
                      <h2>{t('analytics.caseTypeSummary')}</h2>
                      <div className="dataset-table-wrap">
                        <table>
                          <thead><tr><th>{t('analytics.caseType')}</th><th>{t('analytics.count')}</th><th>{t('analytics.share')}</th></tr></thead>
                          <tbody>{caseTypeItems.length ? caseTypeItems.map(item => (
                            <tr key={item.label}><td>{item.label}</td><td>{formatNumber(item.count)}</td><td>{item.percentage}%</td></tr>
                          )) : <tr><td colSpan="3">{t('analytics.noCaseTypeRecords')}</td></tr>}</tbody>
                        </table>
                      </div>
                    </section>
                    {!allSourcesSelected && (
                      <>
                        <DataQualityChart validRows={data.valid_rows} invalidRows={data.invalid_rows} t={t} />
                        <section className="dataset-analytics-card dataset-column-profile-card">
                          <h2>{t('analytics.columnProfile')}</h2>
                          <p className="dataset-chart-description">{t('analytics.profileDescription')}</p>
                          <ColumnProfile profile={columnProfile} totalRows={data.total_rows} t={t} />
                        </section>
                      </>
                    )}
                  </div>

                  <section className="dataset-court-summary" aria-label={t('analytics.approvedCourtAnalytics')}>
                    <div className="dataset-scope-heading">
                      <div>
                        <p className="court-eyebrow">{t('analytics.courtScope')}</p>
                        <h2>{data.approved_court_name || t('analytics.yourApprovedCourt')}</h2>
                      </div>
                      <span>{t('analytics.approvedCourtRecordsOnly')}</span>
                    </div>
                    <div className="dataset-court-kpis">
                      <div><span>{t('analytics.matchingCases')}</span><strong>{formatNumber(courtAnalytics?.total_cases)}</strong></div>
                      <div><span>{t('analytics.pending')}</span><strong>{courtAnalytics?.status_available ? formatNumber(courtAnalytics.pending_cases) : t('analytics.unavailable')}</strong></div>
                      <div><span>{t('analytics.disposed')}</span><strong>{courtAnalytics?.status_available ? formatNumber(courtAnalytics.disposed_cases) : t('analytics.unavailable')}</strong></div>
                      <div><span>{t('analytics.upcomingHearings')}</span><strong>{courtAnalytics?.hearing_dates_available ? formatNumber(courtAnalytics.upcoming_hearings) : t('analytics.unavailable')}</strong></div>
                      <div><span>{t('court.averageDuration')}</span><strong>{courtAnalytics?.average_duration_days == null ? t('analytics.unavailable') : `${formatNumber(courtAnalytics.average_duration_days)} ${t('court.days')}`}</strong></div>
                    </div>
                  </section>
                  <section className="dataset-analytics-card dataset-model-inventory">
                      <h2>{t('analytics.modelStatusTitle')}</h2>
                      <p className="dataset-chart-description">{t('analytics.modelStatusNote')}</p>
                      <div className="dataset-model-controls">
                        <label>{t('analytics.modelDataSource')}
                          <select
                            value={modelMode}
                            onChange={event => {
                              setModelMode(event.target.value)
                              setModelDatasetId('')
                              setUploadedCaseOffset(0)
                              setModelRunState({ loading: false, data: null, error: '' })
                            }}
                          >
                            <option value="demo">{t('analytics.modelHistoricalDemo')}</option>
                            <option value="upload" disabled={!modelDatasetOptions.length}>
                              {t('analytics.modelApprovedUpload')}
                            </option>
                          </select>
                        </label>
                        {modelMode === 'upload' && (
                          <label>{t('analytics.modelSelectDataset')}
                            <select
                              value={modelDatasetId}
                              onChange={event => {
                                setModelDatasetId(event.target.value)
                                setUploadedCaseOffset(0)
                                setModelRunState({ loading: false, data: null, error: '' })
                              }}
                            >
                              <option value="">{t('analytics.modelChooseDataset')}</option>
                              {modelDatasetOptions.map(dataset => (
                                <option
                                  key={dataset.id}
                                  value={dataset.id}
                                  disabled={dataset.approval_status !== 'approved'}
                                >
                                  {dataset.filename} · {t(`court.${dataset.approval_status}`, {
                                    defaultValue: dataset.approval_status,
                                  })}
                                </option>
                              ))}
                            </select>
                          </label>
                        )}
                        <button
                          type="button"
                          className="court-analytics-button"
                          onClick={runCourtModels}
                          disabled={modelRunState.loading || (modelMode === 'upload' && !modelDatasetId)}
                        >
                          {modelRunState.loading ? t('analytics.modelRunning') : t('analytics.modelRun')}
                        </button>
                      </div>
                      {modelMode === 'upload' && modelDatasets.length === 0 && (
                        <p className="dataset-analytics-empty">{t('analytics.modelNoApprovedUploads')}</p>
                      )}
                      {modelMode === 'upload' && pendingModelDatasets.length > 0 && (
                        <p className="dataset-analytics-empty">
                          {t('analytics.modelPendingApproval', {
                            count: pendingModelDatasets.length,
                          })}
                        </p>
                      )}
                      {modelMode === 'upload' && modelDatasetId && (
                        <section className="dataset-uploaded-case-management">
                          <h3>{t('court.uploadedCaseManagement')}</h3>
                          <p className="dataset-chart-description">
                            {t('court.uploadedCaseLinkPrivacy')}
                          </p>
                          {caseAccountsError && (
                            <p className="dataset-analytics-alert" role="alert">{caseAccountsError}</p>
                          )}
                          {uploadedCasesState.error && (
                            <p className="dataset-analytics-alert" role="alert">{cleanDisplayText(uploadedCasesState.error)}</p>
                          )}
                          {caseAction.error && (
                            <p className="dataset-analytics-alert" role="alert">{cleanDisplayText(caseAction.error)}</p>
                          )}
                          {caseAction.success && (
                            <p className="dataset-analytics-success" role="status">{caseAction.success}</p>
                          )}
                          {uploadedCasesLoading ? (
                            <p role="status">{t('court.loadingCourtCases')}</p>
                          ) : uploadedCasesState.cases.length === 0 ? (
                            <p className="dataset-analytics-empty">{t('court.noCourtCases')}</p>
                          ) : (
                            <div className="dataset-uploaded-case-list">
                              {uploadedCasesState.cases.map(item => {
                                const assignment = caseAssignments[item.row_index] || {}
                                const selectedStatus = caseStatuses[item.row_index] || item.status
                                const disposal = caseDisposals[item.row_index] || {}
                                const closing = selectedStatus === 'closed' && item.status !== 'closed'
                                const verifying = item.status === 'unverified' && selectedStatus !== 'unverified'
                                return (
                                  <article key={`${item.row_index}:${item.case_number}`}>
                                    <div className="dataset-uploaded-case-heading">
                                      <div>
                                        <strong>{item.case_number} · {item.title}</strong>
                                        <small>{item.court_name} · {item.case_type}</small>
                                      </div>
                                      <span className={`dataset-status-badge status-${item.status}`}>
                                        {t(item.status === 'closed' ? 'court.closed' : `court.${item.status}`, { defaultValue: item.status })}
                                      </span>
                                    </div>
                                    <div className="dataset-uploaded-case-links">
                                      <label>{t('court.caseStatus')}
                                        <select
                                          value={selectedStatus}
                                          disabled={item.status === 'closed'}
                                          onChange={event => setCaseStatuses(current => ({
                                            ...current,
                                            [item.row_index]: event.target.value,
                                          }))}
                                        >
                                          <option value="pending">{t('court.pending')}</option>
                                          <option value="ongoing">{t('court.ongoing')}</option>
                                          <option value="closed">{t('court.closed')}</option>
                                          {item.status === 'unverified' && (
                                            <option value="unverified" disabled>{t('court.unverified')}</option>
                                          )}
                                        </select>
                                      </label>
                                      {closing && (
                                        <label>{t('court.disposalDate')}
                                          <input
                                            type="date"
                                            max={new Date().toISOString().slice(0, 10)}
                                            value={disposal.decision_date || ''}
                                            onChange={event => setCaseDisposals(current => ({
                                              ...current,
                                              [item.row_index]: {
                                                ...current[item.row_index],
                                                decision_date: event.target.value,
                                              },
                                            }))}
                                          />
                                        </label>
                                      )}
                                      {(closing || verifying) && (
                                        <label>{t('court.disposalRemarks')}
                                          <textarea
                                            value={disposal.status_remarks || ''}
                                            maxLength={2000}
                                            onChange={event => setCaseDisposals(current => ({
                                              ...current,
                                              [item.row_index]: {
                                                ...current[item.row_index],
                                                status_remarks: event.target.value,
                                              },
                                            }))}
                                          />
                                        </label>
                                      )}
                                      <label>{t('court.linkPublicUser')}
                                        <select
                                          value={assignment.public_user_id || ''}
                                          onChange={event => setCaseAssignments(current => ({
                                            ...current,
                                            [item.row_index]: {
                                              ...current[item.row_index],
                                              public_user_id: event.target.value,
                                            },
                                          }))}
                                        >
                                          <option value="">{t('court.noLinkedAccount')}</option>
                                          {caseAccounts.public_users.map(account => (
                                            <option key={account.id} value={account.id}>
                                              {account.name || account.email} · {account.email}
                                            </option>
                                          ))}
                                        </select>
                                      </label>
                                      <label>{t('court.linkLawyer')}
                                        <select
                                          value={assignment.lawyer_user_id || ''}
                                          onChange={event => setCaseAssignments(current => ({
                                            ...current,
                                            [item.row_index]: {
                                              ...current[item.row_index],
                                              lawyer_user_id: event.target.value,
                                            },
                                          }))}
                                        >
                                          <option value="">{t('court.noLinkedAccount')}</option>
                                          {caseAccounts.lawyers.map(account => (
                                            <option key={account.id} value={account.id}>
                                              {account.name || account.email} · {account.email}
                                            </option>
                                          ))}
                                        </select>
                                      </label>
                                      <button
                                        type="button"
                                        className="court-analytics-button"
                                        disabled={caseAction.busy}
                                        onClick={() => saveUploadedCase(item, selectedStatus)}
                                      >
                                        {caseAction.busy && caseAction.rowIndex === item.row_index
                                          ? t('court.savingCaseStatus')
                                          : t('court.saveCaseStatus')}
                                      </button>
                                    </div>
                                    {item.decision_date && (
                                      <small>{t('court.decisionDate')}: {item.decision_date}</small>
                                    )}
                                    {item.status_source && (
                                      <small>
                                        {t('court.statusProvenanceLabel')}: {
                                          t(`court.statusProvenance.${item.status_source}`, {
                                            defaultValue: item.status_source,
                                          })
                                        }
                                      </small>
                                    )}
                                    {item.status_remarks && (
                                      <small>{t('court.disposalRemarks')}: {item.status_remarks}</small>
                                    )}
                                  </article>
                                )
                              })}
                            </div>
                          )}
                          {uploadedCasesState.total > 50 && (
                            <div className="dataset-uploaded-case-pagination">
                              <button
                                type="button"
                                disabled={uploadedCaseOffset === 0 || uploadedCasesLoading}
                                onClick={() => setUploadedCaseOffset(value => Math.max(0, value - 50))}
                              >
                                {t('court.previousPage')}
                              </button>
                              <span>
                                {uploadedCaseOffset + 1}–{Math.min(uploadedCaseOffset + 50, uploadedCasesState.total)}
                                {' / '}{uploadedCasesState.total}
                              </span>
                              <button
                                type="button"
                                disabled={uploadedCaseOffset + 50 >= uploadedCasesState.total || uploadedCasesLoading}
                                onClick={() => setUploadedCaseOffset(value => value + 50)}
                              >
                                {t('court.nextPage')}
                              </button>
                            </div>
                          )}
                        </section>
                      )}
                      {modelRunState.error && (
                        <div className="dataset-analytics-alert" role="alert">{cleanDisplayText(modelRunState.error)}</div>
                      )}
                      {modelRunState.data && (
                        <>
                          <p className="dataset-chart-description">
                            {t('analytics.modelResultsFor', {
                              filename: modelRunState.data.source.filename,
                            })}
                          </p>
                          <div className="dataset-model-grid">
                            {modelRunState.data.results.map(result => (
                              <article key={result.key}>
                                <div>
                                  <h3>{t(`analytics.models.${result.key}`)}</h3>
                                  <span className={`dataset-status-badge status-${result.status}`}>
                                    {t(`analytics.modelStates.${result.status}`)}
                                  </span>
                                </div>
                                <p>{cleanDisplayText(result.message)}</p>
                                {Object.keys(result.metrics).length > 0 && (
                                  <dl className="dataset-model-metrics">
                                    {Object.entries(result.metrics).map(([name, value]) => (
                                      <div key={name}>
                                        <dt>{name.replaceAll('_', ' ')}</dt>
                                        <dd>{typeof value === 'number' ? value.toLocaleString(document.documentElement.lang || undefined) : value}</dd>
                                      </div>
                                    ))}
                                  </dl>
                                )}
                                {result.data.length > 0 && (
                                  <details>
                                    <summary>{t('analytics.modelViewResults')}</summary>
                                    <pre className="dataset-model-output">
                                      {JSON.stringify(result.data, null, 2)}
                                    </pre>
                                  </details>
                                )}
                                <small>{t('analytics.modelRecordsUsed', { count: result.records })}</small>
                              </article>
                            ))}
                          </div>
                          <ul className="dataset-model-limitations">
                            {modelRunState.data.limitations.map(item => <li key={item}>{cleanDisplayText(item)}</li>)}
                          </ul>
                        </>
                      )}
                    </section>
                  {allSourcesSelected && data.document_analytics?.available === false && (
                    <section className="dataset-analytics-card dataset-document-status">
                      <h2>{t('analytics.documentAnalytics')}</h2>
                      <p>{t('analytics.documentMetadataOnly')}</p>
                    </section>
                  )}
                  <p className="dataset-analytics-note">
                    {t('analytics.chartNote')}
                  </p>
                </>
              ) : null}
            </>
          )}
        </>
      )}
    </div>
  )
}
