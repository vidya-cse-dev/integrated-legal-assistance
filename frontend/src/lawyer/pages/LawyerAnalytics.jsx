import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { logout } from '../../user/authUtils'
import { cleanDisplayText as cleanLawyerDisplayText } from '../../displayText'
import './LawyerAnalytics.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')
const CHART_COLORS = ['#244c78', '#66836f', '#c39a4a', '#b8795d', '#7794b2', '#536b88']
const number = value => Number(value || 0).toLocaleString('en-IN')
async function request(path, options = {}) {
  const token = sessionStorage.getItem('access_token')
  if (!token) {
    logout()
    throw new Error('Your session has expired. Please sign in again.')
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
    },
  })
  const body = await response.json().catch(() => null)
  if (response.status === 401) {
    logout()
    throw new Error('Your session has expired. Please sign in again.')
  }
  if (!response.ok) throw new Error(body?.detail || 'The Lawyer analytics request failed.')
  return body
}

function ChartCard({ title, children, note, className = '' }) {
  return (
    <section className={`lawyer-analytics-card ${className}`.trim()}>
      <h2>{title}</h2>
      {note && <p className="lawyer-analytics-note">{note}</p>}
      {children}
    </section>
  )
}

function EmptyChart({ children = 'No supported records are available for this chart.' }) {
  return <p className="lawyer-analytics-empty">{children}</p>
}

function LawyerAnalytics() {
  const { t } = useTranslation()
  const [overview, setOverview] = useState(null)
  const [trends, setTrends] = useState([])
  const [categories, setCategories] = useState([])
  const [hearingData, setHearingData] = useState(null)
  const [models, setModels] = useState(null)
  const [loadErrors, setLoadErrors] = useState([])
  const [durationInput, setDurationInput] = useState({
    filing_date: '',
    case_type: '',
    court_type: '',
  })
  const [categoryInput, setCategoryInput] = useState({
    filing_date: '',
    court_type: '',
  })
  const [durationResult, setDurationResult] = useState(null)
  const [categoryResult, setCategoryResult] = useState(null)
  const [predictionError, setPredictionError] = useState('')
  const [predictionBusy, setPredictionBusy] = useState(false)
  const [rankingInput, setRankingInput] = useState({ specialization: '', location: '' })
  const [ranking, setRanking] = useState(null)
  const [rankingError, setRankingError] = useState('')
  const [rankingBusy, setRankingBusy] = useState(false)

  useEffect(() => {
    let active = true
    const sources = [
      ['/api/v1/lawyer/analytics/overview', setOverview],
      ['/api/v1/lawyer/analytics/case-trends', body => setTrends(body.trends || [])],
      ['/api/v1/lawyer/analytics/case-categories', body => setCategories(body.categories || [])],
      ['/api/v1/lawyer/analytics/hearing-trends', setHearingData],
      ['/api/v1/lawyer/ml/my-case-history', setModels],
    ]

    async function load() {
      const results = await Promise.allSettled(
        sources.map(([path]) => request(path))
      )
      if (!active) return
      const errors = []
      results.forEach((result, index) => {
        if (result.status === 'fulfilled') {
          sources[index][1](result.value)
        } else {
          errors.push(result.reason?.message || 'Unable to load an analytics resource.')
        }
      })
      setLoadErrors(errors)
    }

    load()
    return () => {
      active = false
    }
  }, [])

  async function submitPrediction(event, endpoint, input, setResult) {
    event.preventDefault()
    setPredictionError('')
    setPredictionBusy(true)
    setResult(null)
    try {
      const body = Object.fromEntries(
        Object.entries(input).filter(([, value]) => value !== '')
      )
      const result = await request(endpoint, {
        method: 'POST',
        body: JSON.stringify(body),
      })
      setResult(result)
    } catch (failure) {
      setPredictionError(failure.message || 'Prediction failed.')
    } finally {
      setPredictionBusy(false)
    }
  }

  async function submitRanking(event) {
    event.preventDefault()
    setRankingError('')
    setRankingBusy(true)
    try {
      const query = new URLSearchParams(
        Object.entries(rankingInput).filter(([, value]) => value.trim())
      )
      setRanking(await request(`/api/v1/lawyer/ranking?${query.toString()}`))
    } catch (failure) {
      setRankingError(failure.message || 'Could not rank lawyers.')
    } finally {
      setRankingBusy(false)
    }
  }

  const statusItems = (overview?.status_distribution || []).map(item => ({
    ...item,
    label: item.label,
  }))
  const durationMetrics = models?.duration_model
  const categoryMetrics = models?.category_model
  const durationFeatures = durationMetrics?.feature_importance?.slice(0, 8) || []

  return (
    <section className="lawyer-analytics">
      <header className="lawyer-analytics-header">
        <h2>{t('lawyerAnalytics.title')}</h2>
      </header>

      {overview?.source?.notice && (
        <p className="lawyer-analytics-note">
          {cleanLawyerDisplayText(overview.source.notice)}
          {' '}Analysis includes {number(overview.source.case_count)} historical records.
        </p>
      )}

      {loadErrors.length > 0 && (
        <div className="lawyer-analytics-error" role="alert">
          {loadErrors.map((message, index) => <p key={`${index}:${message}`}>{cleanLawyerDisplayText(message)}</p>)}
        </div>
      )}

      <div className="lawyer-analytics-stats">
        <article className="lawyer-analytics-stat"><span>{t('lawyerAnalytics.totalCases')}</span><strong>{number(overview?.total_cases)}</strong></article>
        <article className="lawyer-analytics-stat"><span>{t('court.pending')}</span><strong>{number(overview?.pending_cases)}</strong></article>
        <article className="lawyer-analytics-stat"><span>{t('lawyerAnalytics.ongoing')}</span><strong>{number(overview?.ongoing_cases)}</strong></article>
        <article className="lawyer-analytics-stat"><span>{t('lawyerAnalytics.completed')}</span><strong>{number(overview?.completed_cases)}</strong></article>
        <article className="lawyer-analytics-stat"><span>{t('lawyerAnalytics.averageDuration')}</span><strong>{overview?.average_duration_days == null ? '—' : t('lawyerAnalytics.days', { count: number(overview.average_duration_days) })}</strong><small>{t('lawyerAnalytics.resolvedCases', { count: number(overview?.duration_case_count) })}</small></article>
      </div>

      <div className="lawyer-analytics-grid">
        <ChartCard title={t('lawyerAnalytics.caseStatus')}>
          {statusItems.length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart">
              <ResponsiveContainer width="100%" height={280}>
                <PieChart>
                  <Pie data={statusItems} dataKey="count" nameKey="label" innerRadius={62} outerRadius={98} paddingAngle={2}>
                    {statusItems.map((item, index) => <Cell key={item.label} fill={CHART_COLORS[index % CHART_COLORS.length]} />)}
                  </Pie>
                  <Tooltip formatter={value => number(value)} />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard title={t('lawyerAnalytics.monthlyFilings')} note={t('lawyerAnalytics.invalidDatesExcluded')}>
          {trends.length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart">
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={trends}>
                  <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                  <XAxis dataKey="month" tick={{ fill: 'var(--chart-text)', fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fill: 'var(--chart-text)' }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="filed" name={t('lawyerAnalytics.filed')} stroke="#244c78" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="disposed" name={t('lawyerAnalytics.disposed')} stroke="#66836f" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard title={t('lawyerAnalytics.caseCategories')}>
          {categories.length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart lawyer-analytics-chart-tall">
              <ResponsiveContainer width="100%" height={Math.max(260, categories.length * 34)}>
                <BarChart data={categories} layout="vertical" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="label" width={130} tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name={t('lawyerAnalytics.cases')} fill="#244c78" radius={[0, 5, 5, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard
          title={t('lawyerAnalytics.courtTypeDistribution')}
          note={t('lawyerAnalytics.courtTypeNote')}
        >
          {(overview?.court_distribution || []).length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart lawyer-analytics-chart-tall">
              <ResponsiveContainer width="100%" height={Math.max(240, overview.court_distribution.length * 48)}>
                <BarChart data={overview.court_distribution} layout="vertical" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="label" width={130} tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name={t('lawyerAnalytics.cases')} fill="#66836f" radius={[0, 5, 5, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard
          title={t('lawyerAnalytics.hearingTrends')}
          note={cleanLawyerDisplayText(hearingData?.note)}
          className="lawyer-analytics-card-wide"
        >
          {!hearingData?.available || hearingData.monthly_trends.length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart">
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={hearingData.monthly_trends}>
                  <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                  <XAxis dataKey="month" tick={{ fill: 'var(--chart-text)', fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fill: 'var(--chart-text)' }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="reported_hearings" name={t('lawyerAnalytics.reportedHearings')} stroke="#c39a4a" strokeWidth={2} />
                  <Line type="monotone" dataKey="cases_with_last_hearing" name={t('lawyerAnalytics.lastHearingCases')} stroke="#7794b2" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
          {hearingData?.available && (
            <p className="lawyer-analytics-note">
              {number(hearingData.total_reported_hearings)} reported hearings total; average {hearingData.average_reported_hearings_per_case ?? '—'} per case.
            </p>
          )}
        </ChartCard>
      </div>

      <div className="lawyer-analytics-grid lawyer-analytics-tools">
        <ChartCard
          title={t('lawyerAnalytics.estimateDuration')}
          note={t('lawyerAnalytics.durationNote')}
        >
          <form
            className="lawyer-analytics-form"
            onSubmit={event => submitPrediction(event, '/api/v1/lawyer/predict/case-duration', durationInput, setDurationResult)}
          >
            <label>{t('lawyerPages.filingDate')} <input required type="date" value={durationInput.filing_date} onChange={event => setDurationInput({ ...durationInput, filing_date: event.target.value })} /></label>
            <label>{t('lawyerPages.caseType')} <input value={durationInput.case_type} onChange={event => setDurationInput({ ...durationInput, case_type: event.target.value })} /></label>
            <label>{t('lawyerAnalytics.courtType')} <input value={durationInput.court_type} onChange={event => setDurationInput({ ...durationInput, court_type: event.target.value })} /></label>
            {models && !durationMetrics?.supported && (
              <p className="lawyer-analytics-note lawyer-analytics-form-message">
                {cleanLawyerDisplayText(durationMetrics?.reason) || t('lawyerAnalytics.durationUnavailable')}
              </p>
            )}
            <button type="submit" disabled={predictionBusy || !models}>{predictionBusy ? t('lawyerAnalytics.estimating') : t('lawyerAnalytics.estimate')}</button>
          </form>
          {durationResult && (
            <div className="lawyer-prediction-result" role="status">
              <strong>{number(Math.round(durationResult.estimated_duration_days))} days estimated</strong>
              <p>{cleanLawyerDisplayText(durationResult.notice)}</p>
            </div>
          )}
        </ChartCard>

        <ChartCard
          title={t('lawyerAnalytics.predictSubcategory')}
          note={t('lawyerAnalytics.subcategoryNote')}
        >
          <form
            className="lawyer-analytics-form"
            onSubmit={event => submitPrediction(event, '/api/v1/lawyer/predict/case-category', categoryInput, setCategoryResult)}
          >
            <label>{t('lawyerPages.filingDate')} <input required type="date" value={categoryInput.filing_date} onChange={event => setCategoryInput({ ...categoryInput, filing_date: event.target.value })} /></label>
            <label>{t('lawyerAnalytics.courtType')} <input value={categoryInput.court_type} onChange={event => setCategoryInput({ ...categoryInput, court_type: event.target.value })} /></label>
            {models && !categoryMetrics?.supported && (
              <p className="lawyer-analytics-note lawyer-analytics-form-message">
                {cleanLawyerDisplayText(categoryMetrics?.reason) || t('lawyerAnalytics.subcategoryUnavailable')}
              </p>
            )}
            <button type="submit" disabled={predictionBusy || !models}>{predictionBusy ? t('lawyerAnalytics.predicting') : t('lawyerAnalytics.predictSubcategory')}</button>
          </form>
          {categoryResult && (
            <div className="lawyer-prediction-result" role="status">
              <strong>{categoryResult.predicted_subcategory}</strong>
              <p>{t('lawyerAnalytics.modelConfidence')}: {categoryResult.confidence == null ? t('lawyerPages.unavailable') : `${(categoryResult.confidence * 100).toFixed(1)}%`}</p>
              <p>{cleanLawyerDisplayText(categoryResult.notice)}</p>
              {categoryResult.evaluation_warning && <p>{cleanLawyerDisplayText(categoryResult.evaluation_warning)}</p>}
            </div>
          )}
        </ChartCard>
      </div>
      {predictionError && <p className="lawyer-analytics-error" role="alert">{cleanLawyerDisplayText(predictionError)}</p>}

      <div className="lawyer-analytics-grid">
        <ChartCard title={t('lawyerAnalytics.modelEvaluation')}>
          {!models ? <EmptyChart>{t('lawyerAnalytics.noModelReport')}</EmptyChart> : (
            <div className="lawyer-model-metrics">
              <p>
                Training scope: historical cases matched to your specialization.
                Records reviewed: {number(models.source?.case_count)}.
              </p>
              {!models.source?.available && (
                <p>{cleanLawyerDisplayText(models.source?.reason || models.source?.notice) || t('lawyerAnalytics.historicalUnavailable')}</p>
              )}
              {Object.keys(models.case_status_counts || {}).length > 0 && (
                <p>
                  Case statuses: {Object.entries(models.case_status_counts)
                    .map(([status, count]) => `${status}: ${number(count)}`).join(', ')}
                </p>
              )}
              <section>
                <h3>{t('lawyerAnalytics.durationModel')}</h3>
                {durationMetrics?.supported ? (
                  <>
                    <p>{t('lawyerAnalytics.eligibleCases')}: {number(durationMetrics.case_count)}</p>
                    <p>MAE: {durationMetrics.mae_days == null ? '—' : t('lawyerAnalytics.days', { count: number(durationMetrics.mae_days) })}</p>
                    <p>RMSE: {durationMetrics.rmse_days == null ? '—' : t('lawyerAnalytics.days', { count: number(durationMetrics.rmse_days) })}</p>
                    <p>R²: {durationMetrics.r2 == null ? '—' : Number(durationMetrics.r2).toFixed(3)}</p>
                    <p>{cleanLawyerDisplayText(durationMetrics.evaluation_note)}</p>
                  </>
                ) : <p>{cleanLawyerDisplayText(durationMetrics?.reason) || t('lawyerAnalytics.insufficientDurationRecords')}</p>}
              </section>
              <section>
                <h3>{t('lawyerAnalytics.subcategoryModel')}</h3>
                {categoryMetrics?.supported ? (
                  <>
                    <p>{t('lawyerAnalytics.accuracy')}: {(Number(categoryMetrics.accuracy) * 100).toFixed(1)}%</p>
                    <p>{t('lawyerAnalytics.macroPrecision')}: {(Number(categoryMetrics.precision_macro) * 100).toFixed(1)}%</p>
                    <p>{t('lawyerAnalytics.macroRecall')}: {(Number(categoryMetrics.recall_macro) * 100).toFixed(1)}%</p>
                    <p>{t('lawyerAnalytics.macroF1')}: {(Number(categoryMetrics.f1_macro) * 100).toFixed(1)}%</p>
                    <p>{cleanLawyerDisplayText(categoryMetrics.evaluation_note)}</p>
                    <details>
                      <summary>{t('lawyerAnalytics.confusionMatrix')}</summary>
                      <div className="lawyer-confusion-wrap">
                        <table>
                          <thead><tr><th>{t('lawyerAnalytics.actualPredicted')}</th>{categoryMetrics.labels.map(label => <th key={label}>{label}</th>)}</tr></thead>
                          <tbody>{categoryMetrics.confusion_matrix.map((row, index) => (
                            <tr key={categoryMetrics.labels[index]}>
                              <th>{categoryMetrics.labels[index]}</th>
                              {row.map((count, cellIndex) => <td key={`${index}:${cellIndex}`}>{number(count)}</td>)}
                            </tr>
                          ))}</tbody>
                        </table>
                      </div>
                    </details>
                  </>
                ) : <p>{cleanLawyerDisplayText(categoryMetrics?.reason) || t('lawyerAnalytics.insufficientCategoryRecords')}</p>}
              </section>
              <section>
                <h3>{t('lawyerAnalytics.outcomePrediction')}</h3>
                <p>{t('lawyerAnalytics.outcomePredictionDisabled')}</p>
              </section>
            </div>
          )}
        </ChartCard>

        <ChartCard title={t('lawyerAnalytics.featureImportance')}>
          {durationFeatures.length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart lawyer-analytics-chart-tall">
              <ResponsiveContainer width="100%" height={Math.max(240, durationFeatures.length * 40)}>
                <BarChart data={durationFeatures} layout="vertical" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                  <XAxis type="number" />
                  <YAxis type="category" dataKey="feature" width={165} tick={{ fill: 'var(--chart-text)', fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="importance" name={t('lawyerAnalytics.importance')} fill="#c39a4a" radius={[0, 5, 5, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>
      </div>

      <ChartCard
        title={t('lawyerAnalytics.lawyerRanking')}
        note={t('lawyerAnalytics.rankingNote')}
      >
        <form className="lawyer-ranking-form" onSubmit={submitRanking}>
          <label>{t('directory.specialization')} <input value={rankingInput.specialization} onChange={event => setRankingInput({ ...rankingInput, specialization: event.target.value })} /></label>
          <label>{t('directory.location')} <input value={rankingInput.location} onChange={event => setRankingInput({ ...rankingInput, location: event.target.value })} /></label>
          <button type="submit" disabled={rankingBusy}>{rankingBusy ? t('lawyerAnalytics.ranking') : t('lawyerAnalytics.rankLawyers')}</button>
        </form>
        {rankingError && <p className="lawyer-analytics-error" role="alert">{cleanLawyerDisplayText(rankingError)}</p>}
          {ranking?.limitations?.map(item => <p className="lawyer-analytics-note" key={item}>{cleanLawyerDisplayText(item)}</p>)}
        {ranking?.lawyers?.length > 0 && (
          <ol className="lawyer-ranking-results">
            {ranking.lawyers.map((lawyer, index) => (
              <li key={lawyer.lawyer_id}>
                <span className="lawyer-ranking-position">{index + 1}</span>
                <div>
                  <strong>{lawyer.name}</strong>
                  <span>{lawyer.specialization} · {lawyer.location}</span>
                  <small>{cleanLawyerDisplayText(lawyer.reasons.join(' · '))}{lawyer.is_demo_profile ? ' · Unverified profile' : ''}</small>
                </div>
                <b>{number(lawyer.score)}/100</b>
              </li>
            ))}
          </ol>
        )}
      </ChartCard>

    </section>
  )
}

export default LawyerAnalytics
