import { useEffect, useState } from 'react'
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

function ChartCard({ title, children, note }) {
  return (
    <section className="lawyer-analytics-card">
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
        <h2>Historical case examples analysis</h2>
        <p>Dashboard summaries use all historical sample records matched to your profile specialization.</p>
      </header>

      <p className="lawyer-analytics-provenance">
        These shared sample records are not verified as cases you handled. Personal ML predictions remain
        separate and use only approved Court cases actually linked to your lawyer login.
      </p>
      {loadErrors.length > 0 && (
        <div className="lawyer-analytics-error" role="alert">
          {loadErrors.map((message, index) => <p key={`${index}:${message}`}>{message}</p>)}
        </div>
      )}
      {overview?.source && (
        <p className="lawyer-analytics-provenance">
          Historical sample rows analyzed: {number(overview.source.case_count)}
          {overview.source.matched_category && ` · matched category: ${overview.source.matched_category}`}.
          {' '}{overview.source.notice}
        </p>
      )}

      <div className="lawyer-analytics-stats">
        <article className="lawyer-analytics-stat"><span>Total cases</span><strong>{number(overview?.total_cases)}</strong></article>
        <article className="lawyer-analytics-stat"><span>Pending</span><strong>{number(overview?.pending_cases)}</strong></article>
        <article className="lawyer-analytics-stat"><span>Ongoing</span><strong>{number(overview?.ongoing_cases)}</strong></article>
        <article className="lawyer-analytics-stat"><span>Completed</span><strong>{number(overview?.completed_cases)}</strong></article>
        <article className="lawyer-analytics-stat"><span>Average duration</span><strong>{overview?.average_duration_days == null ? '—' : `${number(overview.average_duration_days)} days`}</strong><small>{number(overview?.duration_case_count)} date-valid resolved cases</small></article>
      </div>

      <div className="lawyer-analytics-grid">
        <ChartCard title="Case status">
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

        <ChartCard title="Monthly filings and disposals" note="Future disposal dates and impossible date ranges are excluded.">
          {trends.length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart">
              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={trends}>
                  <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
                  <XAxis dataKey="month" tick={{ fill: 'var(--chart-text)', fontSize: 10 }} />
                  <YAxis allowDecimals={false} tick={{ fill: 'var(--chart-text)' }} />
                  <Tooltip />
                  <Legend />
                  <Line type="monotone" dataKey="filed" name="Filed" stroke="#244c78" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="disposed" name="Disposed" stroke="#66836f" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard title="Case categories">
          {categories.length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart lawyer-analytics-chart-tall">
              <ResponsiveContainer width="100%" height={Math.max(260, categories.length * 34)}>
                <BarChart data={categories} layout="vertical" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="label" width={130} tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Cases" fill="#244c78" radius={[0, 5, 5, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard
          title="Court type distribution"
          note="Counts use the court type recorded in your specialization-matched historical examples."
        >
          {(overview?.court_distribution || []).length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart lawyer-analytics-chart-tall">
              <ResponsiveContainer width="100%" height={Math.max(240, overview.court_distribution.length * 48)}>
                <BarChart data={overview.court_distribution} layout="vertical" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} />
                  <YAxis type="category" dataKey="label" width={130} tick={{ fill: 'var(--chart-text)', fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Cases" fill="#66836f" radius={[0, 5, 5, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>

        <ChartCard
          title="Hearing trends"
          note={hearingData?.note}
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
                  <Line type="monotone" dataKey="reported_hearings" name="Reported cumulative hearings" stroke="#c39a4a" strokeWidth={2} />
                  <Line type="monotone" dataKey="cases_with_last_hearing" name="Cases with last-hearing date" stroke="#7794b2" strokeWidth={2} />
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
          title="Estimate duration from matching historical examples"
          note="Uses only specialization-matched historical samples; these are not verified cases handled by you."
        >
          <form
            className="lawyer-analytics-form"
            onSubmit={event => submitPrediction(event, '/api/v1/lawyer/predict/case-duration', durationInput, setDurationResult)}
          >
            <label>Filing date <input required type="date" value={durationInput.filing_date} onChange={event => setDurationInput({ ...durationInput, filing_date: event.target.value })} /></label>
            <label>Case type <input value={durationInput.case_type} onChange={event => setDurationInput({ ...durationInput, case_type: event.target.value })} /></label>
            <label>Court type <input value={durationInput.court_type} onChange={event => setDurationInput({ ...durationInput, court_type: event.target.value })} /></label>
            {models && !durationMetrics?.supported && (
              <p className="lawyer-analytics-note lawyer-analytics-form-message">
                {durationMetrics?.reason || 'Duration prediction is unavailable until sufficient resolved historical examples exist.'}
              </p>
            )}
            <button type="submit" disabled={predictionBusy || !models}>{predictionBusy ? 'Estimating…' : 'Estimate duration'}</button>
          </form>
          {durationResult && (
            <div className="lawyer-prediction-result" role="status">
              <strong>{number(Math.round(durationResult.estimated_duration_days))} days estimated</strong>
              <p>{durationResult.notice}</p>
            </div>
          )}
        </ChartCard>

        <ChartCard
          title="Predict case subcategory"
          note="The specialization filter selects one broad category. This model predicts a more specific subcategory from the real labels in those examples."
        >
          <form
            className="lawyer-analytics-form"
            onSubmit={event => submitPrediction(event, '/api/v1/lawyer/predict/case-category', categoryInput, setCategoryResult)}
          >
            <label>Filing date <input required type="date" value={categoryInput.filing_date} onChange={event => setCategoryInput({ ...categoryInput, filing_date: event.target.value })} /></label>
            <label>Court type <input value={categoryInput.court_type} onChange={event => setCategoryInput({ ...categoryInput, court_type: event.target.value })} /></label>
            {models && !categoryMetrics?.supported && (
              <p className="lawyer-analytics-note lawyer-analytics-form-message">
                {categoryMetrics?.reason || 'Subcategory prediction is unavailable for the current historical examples.'}
              </p>
            )}
            <button type="submit" disabled={predictionBusy || !models}>{predictionBusy ? 'Predicting…' : 'Predict subcategory'}</button>
          </form>
          {categoryResult && (
            <div className="lawyer-prediction-result" role="status">
              <strong>{categoryResult.predicted_subcategory}</strong>
              <p>Model confidence: {categoryResult.confidence == null ? 'unavailable' : `${(categoryResult.confidence * 100).toFixed(1)}%`}</p>
              <p>{categoryResult.notice}</p>
              {categoryResult.evaluation_warning && <p>{categoryResult.evaluation_warning}</p>}
            </div>
          )}
        </ChartCard>
      </div>
      {predictionError && <p className="lawyer-analytics-error" role="alert">{predictionError}</p>}

      <div className="lawyer-analytics-grid">
        <ChartCard title="Historical example model evaluation">
          {!models ? <EmptyChart>Personal case-history model report is not available.</EmptyChart> : (
            <div className="lawyer-model-metrics">
              <p>
                Training scope: specialization-matched historical examples.
                Sample rows: {number(models.source?.case_count)}.
              </p>
              {!models.source?.available && (
                <p>{models.source?.reason || models.source?.notice || 'Historical examples are unavailable.'}</p>
              )}
              {Object.keys(models.case_status_counts || {}).length > 0 && (
                <p>
                  Example statuses: {Object.entries(models.case_status_counts)
                    .map(([status, count]) => `${status}: ${number(count)}`).join(', ')}
                </p>
              )}
              <section>
                <h3>Duration model · Random Forest Regressor</h3>
                {durationMetrics?.supported ? (
                  <>
                    <p>Eligible resolved examples: {number(durationMetrics.case_count)}</p>
                    <p>MAE: {durationMetrics.mae_days == null ? '—' : `${number(durationMetrics.mae_days)} days`}</p>
                    <p>RMSE: {durationMetrics.rmse_days == null ? '—' : `${number(durationMetrics.rmse_days)} days`}</p>
                    <p>R²: {durationMetrics.r2 == null ? '—' : Number(durationMetrics.r2).toFixed(3)}</p>
                    <p>{durationMetrics.evaluation_note}</p>
                  </>
                ) : <p>{durationMetrics?.reason || 'Insufficient resolved historical examples to evaluate a duration model.'}</p>}
              </section>
              <section>
                <h3>Subcategory model · Random Forest Classifier</h3>
                {categoryMetrics?.supported ? (
                  <>
                    <p>Accuracy: {(Number(categoryMetrics.accuracy) * 100).toFixed(1)}%</p>
                    <p>Macro precision: {(Number(categoryMetrics.precision_macro) * 100).toFixed(1)}%</p>
                    <p>Macro recall: {(Number(categoryMetrics.recall_macro) * 100).toFixed(1)}%</p>
                    <p>Macro F1: {(Number(categoryMetrics.f1_macro) * 100).toFixed(1)}%</p>
                    <p>{categoryMetrics.evaluation_note}</p>
                    <details>
                      <summary>Confusion matrix</summary>
                      <div className="lawyer-confusion-wrap">
                        <table>
                          <thead><tr><th>Actual \ Predicted</th>{categoryMetrics.labels.map(label => <th key={label}>{label}</th>)}</tr></thead>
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
                ) : <p>{categoryMetrics?.reason || 'Insufficient historical category labels to evaluate a classifier.'}</p>}
              </section>
              <section>
                <h3>Outcome prediction</h3>
                <p>Outcome prediction is not enabled. This sample dataset cannot reliably predict a lawyer's case success or outcome.</p>
              </section>
            </div>
          )}
        </ChartCard>

        <ChartCard title="Duration feature importance">
          {durationFeatures.length === 0 ? <EmptyChart /> : (
            <div className="lawyer-analytics-chart lawyer-analytics-chart-tall">
              <ResponsiveContainer width="100%" height={Math.max(240, durationFeatures.length * 40)}>
                <BarChart data={durationFeatures} layout="vertical" margin={{ left: 8, right: 16 }}>
                  <CartesianGrid stroke="var(--chart-grid)" horizontal={false} />
                  <XAxis type="number" />
                  <YAxis type="category" dataKey="feature" width={165} tick={{ fill: 'var(--chart-text)', fontSize: 10 }} />
                  <Tooltip />
                  <Bar dataKey="importance" name="Importance" fill="#c39a4a" radius={[0, 5, 5, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </ChartCard>
      </div>

      <ChartCard
        title="Lawyer ranking"
        note="Scores are based only on the requested specialization and/or location."
      >
        <form className="lawyer-ranking-form" onSubmit={submitRanking}>
          <label>Specialization <input value={rankingInput.specialization} onChange={event => setRankingInput({ ...rankingInput, specialization: event.target.value })} /></label>
          <label>Location <input value={rankingInput.location} onChange={event => setRankingInput({ ...rankingInput, location: event.target.value })} /></label>
          <button type="submit" disabled={rankingBusy}>{rankingBusy ? 'Ranking…' : 'Rank lawyers'}</button>
        </form>
        {rankingError && <p className="lawyer-analytics-error" role="alert">{rankingError}</p>}
        {ranking?.limitations?.map(item => <p className="lawyer-analytics-note" key={item}>{item}</p>)}
        {ranking?.lawyers?.length > 0 && (
          <ol className="lawyer-ranking-results">
            {ranking.lawyers.map((lawyer, index) => (
              <li key={lawyer.lawyer_id}>
                <span className="lawyer-ranking-position">{index + 1}</span>
                <div>
                  <strong>{lawyer.name}</strong>
                  <span>{lawyer.specialization} · {lawyer.location}</span>
                  <small>{lawyer.reasons.join(' · ')}{lawyer.is_demo_profile ? ' · Sample/demo profile' : ''}</small>
                </div>
                <b>{number(lawyer.score)}/100</b>
              </li>
            ))}
          </ol>
        )}
      </ChartCard>

      {overview?.limitations?.map(item => (
        <p className="lawyer-analytics-note" key={item}>{item}</p>
      ))}
    </section>
  )
}

export default LawyerAnalytics
