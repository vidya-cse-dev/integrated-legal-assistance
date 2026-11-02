import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { apiErrorMessage, readApiResponse } from '../../apiErrors'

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
  const [selectedDatasetId, setSelectedDatasetId] = useState('')
  const [filters, setFilters] = useState({
    caseType: '',
    status: '',
    court: '',
    dateFrom: '',
    dateTo: '',
  })
  const [datasetListState, setDatasetListState] = useState({ loading: true, error: '' })
  const [listRefresh, setListRefresh] = useState(0)
  const [analyticsRefresh, setAnalyticsRefresh] = useState(0)
  const [analyticsState, setAnalyticsState] = useState({ loading: false, data: null, error: '' })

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
          result.some(dataset => String(dataset.id) === current)
            ? current
            : result[0] ? String(result[0].id) : ''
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

  const selectedDataset = datasets.find(item => String(item.id) === selectedDatasetId) || null
  const validationReport = selectedDataset?.validation_report || {}
  const analyticsAllowed = selectedDataset?.approval_status === 'approved' &&
    selectedDataset?.validation_status === 'valid' &&
    Number(validationReport.invalid_rows || 0) === 0

  const queryKey = useMemo(() => {
    const params = new URLSearchParams({ dataset_id: selectedDatasetId })
    if (filters.caseType) params.set('case_type', filters.caseType)
    if (filters.status) params.set('status', filters.status)
    if (filters.court) params.set('court_name', filters.court)
    if (filters.dateFrom) params.set('date_from', filters.dateFrom)
    if (filters.dateTo) params.set('date_to', filters.dateTo)
    return params.toString()
  }, [selectedDatasetId, filters])

  useEffect(() => {
    if (!token || !selectedDatasetId || !analyticsAllowed) {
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
  }, [token, selectedDatasetId, queryKey, analyticsAllowed, analyticsRefresh])

  function updateFilter(name, value) {
    setFilters(current => ({ ...current, [name]: value }))
    setAnalyticsState({ loading: true, data: null, error: '' })
  }

  function clearFilters() {
    setFilters({ caseType: '', status: '', court: '', dateFrom: '', dateTo: '' })
    setAnalyticsState({ loading: true, data: null, error: '' })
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
  const localizedStatus = value => value === 'pending'
    ? t('court.pending')
    : value === 'disposed'
      ? t('court.disposed')
      : value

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
          {datasetListState.error}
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
      ) : datasets.length === 0 ? (
        <section className="dataset-analytics-card dataset-analytics-empty-state">
          <h2>{t('analytics.noDatasets')}</h2>
          <p>{t('analytics.uploadPrompt')}</p>
          <button type="button" className="court-analytics-button" onClick={onUploadDataset}>{t('analytics.goToUpload')}</button>
        </section>
      ) : (
        <>
          <section className="dataset-selection-panel">
            <label htmlFor="dataset-analytics-select">{t('analytics.selectDataset')}</label>
            <select
              id="dataset-analytics-select"
              value={selectedDatasetId}
              onChange={event => {
                setSelectedDatasetId(event.target.value)
                setFilters({ caseType: '', status: '', court: '', dateFrom: '', dateTo: '' })
                setAnalyticsState({ loading: true, data: null, error: '' })
              }}
            >
              {datasets.map(dataset => (
                <option key={dataset.id} value={dataset.id}>
                  {dataset.filename} · {t(`court.${dataset.approval_status}`, { defaultValue: dataset.approval_status })} · {t(`court.${dataset.validation_status}`, { defaultValue: dataset.validation_status })}
                </option>
              ))}
            </select>
          </section>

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
                <label>{t('analytics.caseType')}
                  <select value={filters.caseType} onChange={event => updateFilter('caseType', event.target.value)} disabled={!data?.filters?.case_type_available}>
                    <option value="">{t('analytics.allTypes')}</option>
                    {(data?.filters?.case_types || []).map(value => <option key={value}>{value}</option>)}
                  </select>
                </label>
                <label>{t('analytics.status')}
                  <select value={filters.status} onChange={event => updateFilter('status', event.target.value)} disabled={!datasetAnalytics?.status_available}>
                    <option value="">{t('analytics.allStatuses')}</option>
                    {(data?.filters?.statuses || []).map(value => <option key={value} value={value}>{value}</option>)}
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
                  {analyticsState.error}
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
                      <h2>{t('analytics.selectedFileAnalytics')}</h2>
                    </div>
                    <span>{t('analytics.independentFromLive')}</span>
                  </div>
                  <div className="dataset-kpi-grid">
                    <article><span>{t('analytics.totalUploadedRows')}</span><strong>{formatNumber(data.total_rows)}</strong></article>
                    <article><span>{t('analytics.validRows')}</span><strong>{formatNumber(data.valid_rows)}</strong></article>
                    <article><span>{t('analytics.invalidRows')}</span><strong>{formatNumber(data.invalid_rows)}</strong></article>
                    <article><span>{t('analytics.casesInFilters')}</span><strong>{formatNumber(datasetAnalytics?.total_cases)}</strong></article>
                  </div>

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
                      <h2>{t('analytics.filingsOverTime')}</h2>
                      <MonthlyFilingsChart
                        items={datasetAnalytics?.by_month || []}
                        available={datasetAnalytics?.filing_dates_available || data.filters.filing_date_available}
                        t={t}
                      />
                    </section>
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
                    <DataQualityChart validRows={data.valid_rows} invalidRows={data.invalid_rows} t={t} />
                    <section className="dataset-analytics-card dataset-column-profile-card">
                      <h2>{t('analytics.columnProfile')}</h2>
                      <p className="dataset-chart-description">{t('analytics.profileDescription')}</p>
                      <ColumnProfile profile={columnProfile} totalRows={data.total_rows} t={t} />
                    </section>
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
                    </div>
                  </section>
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
