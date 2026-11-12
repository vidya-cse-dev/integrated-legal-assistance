

import { useState } from 'react'
import { useTranslation } from 'react-i18next'

function AICaseAnalysis() {
  const { t } = useTranslation()
  const [caseDetails, setCaseDetails] = useState('')
  const [analysis, setAnalysis] = useState('')
  const [sources, setSources] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleAnalyse = async (e) => {
    e.preventDefault()

    if (!caseDetails.trim()) {
      setError(t('lawyerPages.enterCaseDetails'))
      return
    }

    setLoading(true)
    setError('')
    setAnalysis('')
    setSources([])

    try {
      const response = await fetch(
        'http://127.0.0.1:8001/lawyer/analyse-case',
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            case_details: caseDetails.trim(),
          }),
        }
      )

      const data = await response.json()

      if (!response.ok) {
        const message =
          typeof data.detail === 'string'
            ? data.detail
            : Array.isArray(data.detail)
              ? data.detail.map((item) => item.msg).join(', ')
              : 'Unable to analyse the case.'

        throw new Error(message)
      }

      if (typeof data.analysis === 'string') {
        setAnalysis(data.analysis)
      } else if (data.analysis != null) {
        setAnalysis(JSON.stringify(data.analysis, null, 2))
      } else {
        throw new Error('The server returned no analysis.')
      }

      setSources(Array.isArray(data.sources) ? data.sources : [])
    } catch (err) {
      setError(
        err.message || 'Unable to connect to the AI analysis server.'
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="lawyer-dashboard">
      <header className="lawyer-header">
        <h1>{t('lawyerPages.aiAnalysis')}</h1>
        <p>{t('lawyerPages.aiAnalysisDescription')}</p>
      </header>

      <form onSubmit={handleAnalyse} className="ai-analysis-form">
        <label htmlFor="caseDetails">
          <strong>{t('lawyerPages.caseDetails')}</strong>
        </label>

        <textarea
          id="caseDetails"
          rows={8}
          value={caseDetails}
          onChange={(e) => setCaseDetails(e.target.value)}
          placeholder={t('lawyerPages.caseDetailsPlaceholder')}
          required
          disabled={loading}
        />

        <button
          type="submit"
          disabled={loading || !caseDetails.trim()}
        >
          {loading ? t('lawyerPages.analysingCase') : t('lawyerPages.analyseWithAi')}
        </button>
      </form>

      {loading && (
        <p role="status">
          {t('lawyerPages.waitForAnalysis')}
        </p>
      )}

      {error && (
        <div role="alert" className="ai-analysis-error">
          <strong>{t('lawyerPages.analysisFailed')}:</strong> {error}
        </div>
      )}

      {analysis && (
        <section className="ai-analysis-result">
          <h2>{t('lawyerPages.analysisResults')}</h2>

          <pre
            style={{
              whiteSpace: 'pre-wrap',
              overflowWrap: 'anywhere',
              fontFamily: 'inherit',
              lineHeight: 1.6,
            }}
          >
            {analysis}
          </pre>

          <div className="ai-analysis-sources">
            <h3>{t('lawyerPages.legalSources')}</h3>

            {sources.length > 0 ? (
              <div>
                {sources.map((source, index) => (
                  <article
                    key={`${source.chunk_id ?? index}-${index}`}
                    style={{
                      border: '1px solid #ddd',
                      borderRadius: '8px',
                      padding: '12px',
                      marginBottom: '12px',
                    }}
                  >
                    <h4>
                      {source.section_title ||
                        source.section_name ||
                        source.source ||
                        `Legal Source ${index + 1}`}
                    </h4>

                    {source.section_number && (
                      <p>
                        <strong>{t('lawyerPages.section')}:</strong>{' '}
                        {source.section_number}
                      </p>
                    )}

                    {source.source && (
                      <p>
                        <strong>{t('lawyerPages.document')}:</strong> {source.source}
                      </p>
                    )}

                    {source.chunk_id != null && (
                      <p>
                        <strong>{t('lawyerPages.referenceId')}:</strong> {source.chunk_id}
                      </p>
                    )}

                    {typeof source.relevance_score === 'number' && (
                      <p>
                        <strong>{t('lawyerPages.retrievalScore')}:</strong>{' '}
                        {source.relevance_score.toFixed(4)}
                      </p>
                    )}

                    {source.text && (
                      <details>
                        <summary>{t('lawyerPages.viewLegalText')}</summary>
                        <p
                          style={{
                            whiteSpace: 'pre-wrap',
                            overflowWrap: 'anywhere',
                            lineHeight: 1.6,
                          }}
                        >
                          {source.text}
                        </p>
                      </details>
                    )}
                  </article>
                ))}
              </div>
            ) : (
              <p>
                {t('lawyerPages.noSourceDetails')}
              </p>
            )}
          </div>

          <p>
            {t('lawyerPages.aiDisclaimer')}
          </p>
        </section>
      )}
    </div>
  )
}

export default AICaseAnalysis
