import ReactMarkdown from 'react-markdown'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import {
  categoryAfterPrediction,
  classifyLegalQuestion,
} from './legalQueryClassification.js'
import { submitLegalChat } from './publicLegalChat.js'
import {
  chooseRecommendedLawyer,
  fetchLawyerRecommendations,
  viewRecommendedLawyer,
} from './lawyerRecommendations.js'
import { classifyUserIntent } from './userIntentClassification.js'
import { API_BASE } from './apiBase.js'
import PublicPageNavbar from '../components/PublicPageNavbar'
import './LegalQuery.css'
import { cleanDisplayText } from '../displayText'

async function fetchLegalQueryHistory(token, signal) {
  const response = await fetch(`${API_BASE}/api/v1/legal-queries/my`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  })
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    throw new Error(data?.detail || 'Unable to load saved legal questions.')
  }
  if (!Array.isArray(data?.queries)) {
    throw new Error('The saved legal question history returned an invalid response.')
  }
  return data.queries
}

function LegalQuery() {
  const { t } = useTranslation()
  const [question, setQuestion] = useState(
    () => sessionStorage.getItem('legalQuestion') || ''
  )
  const [category, setCategory] = useState('General')
    const [language, setLanguage] = useState('')
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const [historyWarning, setHistoryWarning] = useState('')
  const [historySaved, setHistorySaved] = useState(false)
  const [savedQueries, setSavedQueries] = useState([])
  const [selectedSavedQueryId, setSelectedSavedQueryId] = useState(null)
  const [historyLoaded, setHistoryLoaded] = useState(false)
  const [historyLoadFailed, setHistoryLoadFailed] = useState(false)
  const [classification, setClassification] = useState(null)
  const [classificationError, setClassificationError] = useState('')
  const [classificationLoading, setClassificationLoading] = useState(false)
  const [recommendations, setRecommendations] = useState([])
  const [expandedRecommendationId, setExpandedRecommendationId] = useState(null)
  const [recommendationsMessage, setRecommendationsMessage] = useState('')
  const [recommendationDetails, setRecommendationDetails] = useState(null)
  const [recommendationCategory, setRecommendationCategory] = useState('')
  const [recommendationsLoading, setRecommendationsLoading] = useState(false)
  const [recommendationsError, setRecommendationsError] = useState('')
  const [consultationBudget, setConsultationBudget] = useState('')
  const [submittedQuestion, setSubmittedQuestion] = useState('')
  const [submittedCategory, setSubmittedCategory] = useState('')
  const [detectedIntent, setDetectedIntent] = useState('')
  const [intentAction, setIntentAction] = useState('')
  const [intentSelection, setIntentSelection] = useState('')
  const [intentUncertain, setIntentUncertain] = useState(false)
  const [intentError, setIntentError] = useState('')
  const [retrievedDocuments, setRetrievedDocuments] = useState([])
  const [retrievalStatus, setRetrievalStatus] = useState('')
  const manualCategory = useRef(false)
  const manualCategoryQuestion = useRef('')
  const selectedCategory = useRef(category)
  const [classifiedQuestion, setClassifiedQuestion] = useState('')
  const [classifiedLanguage, setClassifiedLanguage] = useState('')
  const classificationTimer = useRef(null)
  const classificationRequest = useRef(null)
  const recommendationsRequest = useRef(null)
  const intentBypass = useRef(false)
  const queryForm = useRef(null)

  function loadRecommendations(
    finalCategory,
    legalQuestion,
    answerLanguage,
    budget,
    categoryConfirmed = false
  ) {
    recommendationsRequest.current?.abort()
    setRecommendationsLoading(true)
    setRecommendationsError('')
    setRecommendations([])
    setRecommendationsMessage('')
    setRecommendationDetails(null)
    const recommendationController = new AbortController()
    recommendationsRequest.current = recommendationController
    fetchLawyerRecommendations(finalCategory, {
      question: legalQuestion,
      language: answerLanguage,
      consultationBudget: budget || undefined,
      categoryConfirmed,
      signal: recommendationController.signal,
    })
      .then((recommendationData) => {
        if (recommendationController.signal.aborted) return
        setRecommendations(recommendationData.lawyers)
        setRecommendationsMessage(recommendationData.message || '')
        setRecommendationDetails(recommendationData)
      })
      .catch((recommendationFailure) => {
        if (recommendationController.signal.aborted) return
        setRecommendationsError(
          recommendationFailure.message ||
            'Unable to load lawyer recommendations.'
        )
      })
      .finally(() => {
        if (recommendationsRequest.current === recommendationController) {
          recommendationsRequest.current = null
          setRecommendationsLoading(false)
        }
      })
  }

  useEffect(() => {
    return () => recommendationsRequest.current?.abort()
  }, [])

  useEffect(() => {
    const token = sessionStorage.getItem('access_token')
    if (!token) return undefined

    let cancelled = false
    const controller = new AbortController()
    fetchLegalQueryHistory(token, controller.signal)
      .then((queries) => {
        if (!cancelled) {
          setSelectedSavedQueryId(null)
          setSavedQueries(queries)
        }
      })
      .catch((historyFailure) => {
        if (!cancelled) {
          console.warn(
            'Unable to load saved legal question history.',
            historyFailure
          )
          setHistoryLoadFailed(true)
        }
      })
      .finally(() => {
        if (!cancelled) setHistoryLoaded(true)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [])

  useEffect(() => {
    const normalizedQuestion = question.trim()
    if (!normalizedQuestion) {
      return undefined
    }

    let cancelled = false
    const controller = new AbortController()
    classificationTimer.current = window.setTimeout(async () => {
      classificationTimer.current = null
      setClassificationLoading(true)
      setClassificationError('')
      const classificationLanguage = language || 'English'
      try {
        const promise = classifyLegalQuestion(normalizedQuestion, {
          signal: controller.signal,
          language: classificationLanguage,
        })
        classificationRequest.current = {
          question: normalizedQuestion,
          language: classificationLanguage,
          promise,
        }
        const prediction = await promise
        if (cancelled) return
        setClassification(prediction)
        setClassifiedQuestion(normalizedQuestion)
        setClassifiedLanguage(classificationLanguage)
        const categoryWasManuallyChosenForQuestion =
          manualCategory.current &&
          manualCategoryQuestion.current === normalizedQuestion
        selectedCategory.current = categoryAfterPrediction(
          selectedCategory.current,
          prediction,
          categoryWasManuallyChosenForQuestion
        )
        setCategory(selectedCategory.current)
      } catch (classificationFailure) {
        if (cancelled || controller.signal.aborted) return
        setClassification(null)
        setClassificationError(
          classificationFailure.message || 'Unable to classify this question.'
        )
      } finally {
        if (
          classificationRequest.current?.question === normalizedQuestion &&
          classificationRequest.current?.language === classificationLanguage
        ) {
          classificationRequest.current = null
        }
        if (!cancelled) setClassificationLoading(false)
      }
    }, 650)

    return () => {
      cancelled = true
      if (classificationTimer.current !== null) {
        window.clearTimeout(classificationTimer.current)
        classificationTimer.current = null
      }
      if (
        classificationRequest.current?.question === normalizedQuestion &&
        classificationRequest.current?.language === (language || 'English')
      ) {
        classificationRequest.current = null
      }
      controller.abort()
    }
  }, [question, language])

 async function handleSubmit(event) {
  event.preventDefault();

  if (!question.trim() || !language) {
    setError("Please select a language and enter your question.");
    return;
  }

  setLoading(true);
  setError("");
  setResult("");
  setHistoryWarning('')
  setHistorySaved(false)
  setSubmittedQuestion('')
  setSubmittedCategory('')
  setDetectedIntent('')
  setIntentAction('')
  setIntentSelection('')
  setIntentUncertain(false)
  setIntentError('')
  setRetrievedDocuments([])
  setRetrievalStatus('')
  recommendationsRequest.current?.abort()
  recommendationsRequest.current = null
  setRecommendations([])
  setRecommendationsMessage('')
  setRecommendationCategory('')
  setRecommendationsError('')
  setRecommendationsLoading(false)

  try {
    const normalizedQuestion = question.trim()
    setSubmittedQuestion(normalizedQuestion)
    if (!intentBypass.current) {
      try {
        const intentPrediction = await classifyUserIntent(normalizedQuestion, {
          language,
        })
        setDetectedIntent(intentPrediction.intent)
        setIntentSelection(intentPrediction.intent)
        setIntentUncertain(intentPrediction.is_uncertain)
        setIntentError('')
        if (
          !intentPrediction.is_uncertain &&
          (intentPrediction.intent === 'Lawyer Search' ||
            intentPrediction.intent === 'Consultation Request')
        ) {
          setIntentAction(intentPrediction.intent)
          return
        }
      } catch (intentFailure) {
        setIntentError(
          intentFailure.message || 'Unable to detect your request intent.'
        )
      }
    }
    intentBypass.current = false
    let finalCategory = selectedCategory.current
    const classificationLanguage = language || 'English'
    let predictedCategory = (
      classifiedQuestion === normalizedQuestion &&
      classifiedLanguage === classificationLanguage
        ? classification?.predicted_category || ''
        : ''
    )
    if (
      classifiedQuestion !== normalizedQuestion ||
      classifiedLanguage !== classificationLanguage
    ) {
      try {
        if (classificationTimer.current !== null) {
          window.clearTimeout(classificationTimer.current)
          classificationTimer.current = null
        }
        const pending = classificationRequest.current
        const prediction = await (
          pending?.question === normalizedQuestion &&
          pending?.language === classificationLanguage
            ? pending.promise
            : classifyLegalQuestion(normalizedQuestion, {
                language: classificationLanguage,
              })
        )
        setClassification(prediction)
        setClassifiedQuestion(normalizedQuestion)
        setClassifiedLanguage(classificationLanguage)
        predictedCategory = prediction.predicted_category
        const categoryWasManuallyChosenForQuestion =
          manualCategory.current &&
          manualCategoryQuestion.current === normalizedQuestion
        finalCategory = categoryAfterPrediction(
          selectedCategory.current,
          prediction,
          categoryWasManuallyChosenForQuestion
        )
        selectedCategory.current = finalCategory
        setCategory(finalCategory)
      } catch (classificationFailure) {
        setClassification(null)
        setClassificationError(
          classificationFailure.message || 'Unable to classify this question.'
        )
      }
    }
    setSubmittedCategory(predictedCategory)

    const response = await submitLegalChat(normalizedQuestion, {
      language,
      category: finalCategory,
    })
    const data = await response.json().catch(() => null);

    if (!response.ok) {
      throw new Error(
        data?.detail || "Unable to process your legal question."
      );
    }

    if (typeof data?.answer !== 'string' || !data.answer.trim()) {
      throw new Error('The legal assistance service returned an invalid response.')
    }

    setResult(data.answer);
    const historyWasSaved = data.authenticated === true &&
      data.history_saved === true
    setHistorySaved(historyWasSaved)
    if (data.authenticated && data.history_saved === false) {
      setHistoryWarning(
        data.history_message ||
          'Your answer is ready, but it could not be saved to your account history.'
      )
    }
    if (historyWasSaved) {
      const token = sessionStorage.getItem('access_token')
      if (token) {
        fetchLegalQueryHistory(token)
        .then((queries) => {
          setSelectedSavedQueryId(null)
          setSavedQueries(queries)
          setHistoryLoadFailed(false)
        })
        .catch((historyFailure) => {
          console.warn(
            'Unable to refresh saved legal question history.',
            historyFailure
          )
        })
      }
    }
    const returnedDocuments = Array.isArray(data.retrieved_documents)
      ? data.retrieved_documents.filter(
        document => document && typeof document === 'object'
      )
      : []
    setRetrievedDocuments(returnedDocuments)
    setRetrievalStatus(
      data.retrieval_status ||
        (returnedDocuments.length ? 'results_found' : 'insufficient_information')
    )
    setRecommendationCategory(finalCategory)
    loadRecommendations(
      finalCategory,
      normalizedQuestion,
      language,
      consultationBudget,
      manualCategory.current &&
        manualCategoryQuestion.current === normalizedQuestion
    )
  } catch (err) {
    setError(
      err.message ||
        "Could not connect to the backend. Check that the server is running."
    );
  } finally {
    setLoading(false);
  }
}
  return (
    <div className="legal-page">
      <PublicPageNavbar activePage="legal-assistance" />

      <main className="legal-main">
        <div className="legal-heading">
          <span className="legal-eyebrow">{t('legalQueryPage.eyebrow')}</span>
          <h1>{t('legalQueryPage.title')}</h1>
          <p>{t('legalQueryPage.description')}</p>
        </div>

        <div className="legal-layout">
          <section className="query-panel">
            <h2>{t('legalQueryPage.formTitle')}</h2>
            <p className="panel-description">{t('legalQueryPage.privacyPrompt')}</p>

            <form ref={queryForm} onSubmit={handleSubmit}>

<label htmlFor="legal-language">
  {t('legalQueryPage.questionLanguage')}
</label>

<select
  id="legal-language"
  value={language}
  onChange={(event) => setLanguage(event.target.value)}
  disabled={loading}
  required
>
  <option value="">{t('legalQueryPage.chooseLanguage')}</option>
  <option value="English">English</option>
  <option value="Kannada">ಕನ್ನಡ (Kannada)</option>
  <option value="Hindi">हिन्दी (Hindi)</option>
  <option value="Tamil">தமிழ் (Tamil)</option>
  <option value="Telugu">తెలుగు (Telugu)</option>
  <option value="Malayalam">മലയാളം (Malayalam)</option>
  <option value="Marathi">मराठी (Marathi)</option>
  <option value="Bengali">বাংলা (Bengali)</option>
</select>

<label htmlFor="legal-question">
  {t('legalQueryPage.question')}
</label>

              <textarea
                id="legal-question"
                value={question}
                disabled={loading}
                onChange={(event) => {
                  setQuestion(event.target.value)
                  intentBypass.current = false
                  setDetectedIntent('')
                  setIntentAction('')
                  setIntentSelection('')
                  setIntentUncertain(false)
                  setIntentError('')
                  setClassification(null)
                  setClassificationError('')
                  setClassificationLoading(false)
                  manualCategory.current = false
                  manualCategoryQuestion.current = ''
                  selectedCategory.current = 'General'
                  setCategory('General')
                  setClassifiedQuestion('')
                  setClassifiedLanguage('')
                }}
                placeholder={t('legalQueryPage.questionPlaceholder')}
                rows="6"
                required
              />

              <label htmlFor="legal-category">{t('legalQueryPage.category')}</label>
              <select
                id="legal-category"
                value={category}
                disabled={loading}
                onChange={(event) => {
                  manualCategory.current = true
                  manualCategoryQuestion.current = question.trim()
                  selectedCategory.current = event.target.value
                  setCategory(selectedCategory.current)
                }}
              >
                <option value="General">{t('consultationPage.categories.General')}</option>
                <option value="Family Law">{t('consultationPage.categories.Family Law')}</option>
                <option value="Property Law">{t('consultationPage.categories.Property Law')}</option>
                <option value="Consumer Rights">{t('consultationPage.categories.Consumer Rights')}</option>
                <option value="Employment Law">{t('consultationPage.categories.Employment Law')}</option>
                <option value="Cyber Law">{t('consultationPage.categories.Cyber Law')}</option>
                <option value="Criminal Law">{t('consultationPage.categories.Criminal Law')}</option>
              </select>
              <p className="category-prediction" aria-live="polite">
                {classificationLoading && t('legalQueryPage.classifying')}
                {classification &&
                  classifiedQuestion === question.trim() &&
                  classifiedLanguage === (language || 'English') && (
                  <>
                    {classification.classification_method === 'multilingual_keyword_fallback'
                      ? t('legalQueryPage.noKeywords', { language })
                      : classification.classification_method === 'keyword_match'
                      ? <>{t('legalQueryPage.matchedKeyword')} <strong>{classification.matched_keyword}</strong>: </>
                      : t('legalQueryPage.predictedCategory')}
                    {classification.classification_method !== 'multilingual_keyword_fallback' && (
                      <>
                        <strong>{classification.predicted_category}</strong>
                        {classification.is_uncertain && ` — ${t('legalQueryPage.uncertainPrediction')}`}
                      </>
                    )}
                  </>
                )}
                {classificationError && (
                  <span role="status">
                    {cleanDisplayText(classificationError)} {t('legalQueryPage.manualCategoryHint')}
                  </span>
                )}
              </p>

              <button className="submit-question" type="submit" disabled={loading}>
                {t('legalQueryPage.explore')} →
              </button>
            </form>
          </section>

          <aside className="guidance-panel">
            <div className="guidance-icon">⚖</div>
            <h3>{t('legalQueryPage.beforeYouBegin')}</h3>
            <ul>
              <li>{t('legalQueryPage.tipClear')}</li>
              <li>{t('legalQueryPage.tipPrivate')}</li>
              <li>{t('legalQueryPage.tipUrgent')}</li>
            </ul>
            <div className="privacy-note">
              <strong>{t('legalQueryPage.privacyTitle')}</strong>
              <p>{t('legalQueryPage.privacyDetails')}</p>
            </div>
          </aside>
        </div>

        {(result || error || loading || intentAction || intentError || historyWarning) && (
  <section className="query-results" aria-live="polite">
    <span className="legal-eyebrow">{t('legalQueryPage.guidanceEyebrow')}</span>
    <h2>{t('legalQueryPage.guidanceTitle')}</h2>

    {loading && <p>{t('legalQueryPage.analysing')}</p>}

    {error && <p role="alert">{cleanDisplayText(error)}</p>}
    {historyWarning && <p role="status">{cleanDisplayText(historyWarning)}</p>}
    {historySaved && (
      <p role="status">{t('legalQueryPage.answerSaved')}</p>
    )}
    {intentError && (
      <p role="status">
        {t('legalQueryPage.intentUnavailable')} {cleanDisplayText(intentError)}
      </p>
    )}

    {intentAction && (
      <div className="intent-routing" role="status">
        <p><strong>{t('legalQueryPage.originalQuestion')}:</strong> {submittedQuestion}</p>
        <p><strong>{t('legalQueryPage.suggestedIntent')}:</strong> {detectedIntent || intentAction}</p>
        <h3>
          {intentUncertain
            ? t('legalQueryPage.reviewRequestType')
            : intentAction === 'Lawyer Search'
            ? t('legalQueryPage.intentLawyerSearch')
            : t('legalQueryPage.intentConsultation')}
        </h3>
        <p>
          {intentUncertain
            ? t('legalQueryPage.experimentalIntent')
            : t('legalQueryPage.intentProvenance')}
        </p>
        <label htmlFor="intent-review">{t('legalQueryPage.chooseAction')}</label>
        <select
          id="intent-review"
          value={intentSelection}
          onChange={event => setIntentSelection(event.target.value)}
        >
          <option value="Legal Information">{t('legalQueryPage.legalInformation')}</option>
          <option value="Lawyer Search">{t('legalQueryPage.searchLawyer')}</option>
          <option value="Consultation Request">{t('legalQueryPage.requestConsultation')}</option>
          <option value="General Legal Assistance">{t('legalQueryPage.generalAssistance')}</option>
        </select>
        <div className="intent-routing-actions">
          {intentSelection === 'Lawyer Search' && (
            <a className="submit-question" href="/lawyers.html">
              {t('legalQueryPage.continueLawyerSearch')}
            </a>
          )}
          {intentSelection === 'Consultation Request' && (
            <a className="submit-question" href="/consultation.html">
              {t('legalQueryPage.continueConsultation')}
            </a>
          )}
          {(intentSelection === 'Legal Information' ||
            intentSelection === 'General Legal Assistance') && (
            <button
              type="button"
              className="intent-continue-button"
              onClick={() => {
                intentBypass.current = true
                setIntentAction('')
                queryForm.current?.requestSubmit()
              }}
            >
              {t('legalQueryPage.continueLegalInfo')}
            </button>
          )}
        </div>
      </div>
    )}

    {result && (
      <>
        <p><strong>{t('legalQueryPage.originalQuestion')}:</strong> {submittedQuestion}</p>
        <p><strong>{t('legalQueryPage.detectedIntent')}:</strong> {detectedIntent || t('legalQueryPage.unavailable')}</p>
        <p>
          <strong>{t('legalQueryPage.predictedCategory')}:</strong>{' '}
          {submittedCategory || t('legalQueryPage.unavailable')}
        </p>
        <p><strong>{t('legalQueryPage.language')}:</strong> {language}</p>
        <p><strong>{t('legalQueryPage.guidanceCategory')}:</strong> {recommendationCategory}</p>
        <h3>{t('legalQueryPage.aiResponse')}</h3>
        <div className="ai-guidance-answer">
           <ReactMarkdown>{result}</ReactMarkdown>
        </div>
        <section className="recommended-lawyers" aria-live="polite">
          <h2>{t('legalQueryPage.recommendedLawyers')}</h2>
          <p>
            {t('legalQueryPage.recommendationsFor')} <strong>{recommendationCategory}</strong>,
            {` ${t('legalQueryPage.recommendationsRanking')}`}
          </p>
          {recommendationDetails?.task && (
            <p className="recommendation-task-summary">
              <strong>{t('legalQueryPage.taskUnderstood')}:</strong>{' '}
              {recommendationDetails.task.replaceAll('_', ' ')}
              {recommendationDetails.complexity && (
                <> · <strong>{t('legalQueryPage.estimatedComplexity')}:</strong>{' '}
                  {recommendationDetails.complexity}</>
              )}
              {typeof recommendationDetails.classification?.confidence === 'number' && (
                <> · {t('legalQueryPage.categoryConfidence')}{' '}
                  {(recommendationDetails.classification.confidence * 100).toFixed(0)}%</>
              )}
            </p>
          )}
          {recommendationDetails?.eligibility_notice && (
            <p className="recommendation-eligibility-notice" role="note">
              {cleanDisplayText(recommendationDetails.eligibility_notice)}
            </p>
          )}
          {recommendationDetails?.junior_suggestion_notice && (
            <p className="recommendation-eligibility-notice" role="note">
              {cleanDisplayText(recommendationDetails.junior_suggestion_notice)}
            </p>
          )}
          <label className="recommendation-budget">
            {t('legalQueryPage.maxBudget')}
            <select
              value={consultationBudget}
              onChange={(event) => {
                const nextBudget = event.target.value
                setConsultationBudget(nextBudget)
                if (submittedQuestion && recommendationCategory) {
                  loadRecommendations(
                    recommendationCategory,
                    submittedQuestion,
                    language,
                    nextBudget,
                    manualCategory.current
                  )
                }
              }}
            >
              <option value="">{t('legalQueryPage.anyBudget')}</option>
              {[500, 750, 1000, 1250, 1500, 1750, 2000, 2250].map((fee) => (
                <option key={fee} value={fee}>Up to ₹{fee.toLocaleString('en-IN')}</option>
              ))}
            </select>
          </label>
          {recommendationsLoading && (
            <p role="status">{t('legalQueryPage.loadingRecommendations')}</p>
          )}
          {recommendationsError && (
            <p role="status">
              {cleanDisplayText(recommendationsError)}
              {(recommendationsError.startsWith('Sign in') ||
                recommendationsError.startsWith('Your session has expired')) && (
                <> <a href="/auth.html">{t('publicNav.signIn')}</a></>
              )}
            </p>
          )}
          {!recommendationsLoading && !recommendationsError &&
            recommendations.length === 0 && (
              <p role="status">
                {cleanDisplayText(recommendationsMessage) ||
                  t('legalQueryPage.noSuitableLawyers', { category: recommendationCategory })}
                {recommendationDetails?.needs_clarification &&
                  ` ${t('legalQueryPage.clarificationHint')}`}
              </p>
            )}
          {recommendations.length > 0 && (
            <div className="recommended-lawyer-list">
              {recommendations.map((lawyer) => (
                <article
                  className={`recommended-lawyer-card${expandedRecommendationId === lawyer.id ? ' recommended-lawyer-card-expanded' : ''}`}
                  key={lawyer.id}
                  onMouseLeave={() => setExpandedRecommendationId(null)}
                  onBlur={(event) => {
                    if (!event.currentTarget.contains(event.relatedTarget)) {
                      setExpandedRecommendationId(null)
                    }
                  }}
                >
                  <div className="recommended-lawyer-main">
                    <div className="recommended-lawyer-profile">
                      <div className="recommended-lawyer-identity">
                        {lawyer.photo_url ? (
                          <img
                            src={`${API_BASE}${lawyer.photo_url}`}
                            alt={t('directory.profilePhotoAlt', { name: lawyer.name })}
                            onError={(event) => { event.currentTarget.hidden = true }}
                          />
                        ) : (
                          <span aria-hidden="true">
                            {lawyer.name.split(/\s+/).map((part) => part[0]).slice(0, 2).join('').toUpperCase()}
                          </span>
                        )}
                        <h3>
                          <button
                            type="button"
                            className="recommended-lawyer-name"
                            aria-expanded={expandedRecommendationId === lawyer.id}
                            aria-controls={`recommended-lawyer-details-${lawyer.id}`}
                            onMouseEnter={() => setExpandedRecommendationId(lawyer.id)}
                            onFocus={() => setExpandedRecommendationId(lawyer.id)}
                            onClick={() => setExpandedRecommendationId(lawyer.id)}
                          >
                            {lawyer.name}
                          </button>
                        </h3>
                        {lawyer.is_sample_data && (
                          <p className="recommendation-eligibility-notice" role="note">
                            {t('directory.sampleProfileNotice')}
                          </p>
                        )}
                        {lawyer.requires_supervision && (
                          <>
                            <span className="junior-practice-level-label">
                              {t('directory.juniorProfile')}
                            </span>
                            <p className="recommendation-eligibility-notice" role="note">
                              {t('directory.supervisedJuniorNotice', {
                                supervisor: lawyer.supervisor_name || t('legalQueryPage.notListed'),
                              })}
                            </p>
                          </>
                        )}
                      </div>
                      <div className="recommended-lawyer-summary">
                        <p><strong>{t('directory.specialization')}:</strong> {lawyer.specialization || t('legalQueryPage.notListed')}</p>
                        <p><strong>{t('legalQueryPage.match')}:</strong> {lawyer.priority_score}%</p>
                        <p>
                          <strong>{t('directory.experience')}:</strong>{' '}
                          {lawyer.experience === null || lawyer.experience === undefined
                            ? t('legalQueryPage.notListed')
                            : t('legalQueryPage.yearsExperience', { count: lawyer.experience })}
                        </p>
                        <p><strong>{t('directory.location')}:</strong> {lawyer.city || t('legalQueryPage.notListed')}</p>
                      </div>
                    </div>
                    <div className="recommended-lawyer-actions">
                      <button
                        type="button"
                        className="recommended-view-profile"
                        onClick={() => viewRecommendedLawyer(lawyer)}
                      >
                        {t('directory.viewProfile')}
                      </button>
                      <button
                        type="button"
                        className="submit-question"
                        disabled={lawyer.is_sample_data}
                        onClick={() => chooseRecommendedLawyer(lawyer)}
                      >
                        {lawyer.is_sample_data
                          ? t('directory.sampleConsultationDisabled')
                          : t('directory.requestConsultation')}
                      </button>
                    </div>
                  </div>
                  <div
                    className="recommended-lawyer-details"
                    id={`recommended-lawyer-details-${lawyer.id}`}
                    aria-hidden={expandedRecommendationId !== lawyer.id}
                    inert={expandedRecommendationId !== lawyer.id}
                  >
                    <div className="recommended-lawyer-detail-info">
                      <p><strong>{t('directory.languages')}:</strong> {lawyer.languages || t('legalQueryPage.notListed')}</p>
                      <p>
                        <strong>{t('legalQueryPage.profileVerification')}:</strong>{' '}
                        {lawyer.is_verified === null
                          ? t('legalQueryPage.notListed')
                          : lawyer.is_verified
                            ? t('legalQueryPage.verified')
                            : t('legalQueryPage.notVerified')}
                      </p>
                      <p>
                        <strong>{t('legalQueryPage.qualificationVerification')}:</strong>{' '}
                        {lawyer.is_qualification_verified === true
                          ? t('legalQueryPage.verified')
                          : lawyer.is_qualification_verified === false
                            ? t('legalQueryPage.notVerified')
                            : t('legalQueryPage.notRecorded')}
                      </p>
                      <p>
                        <strong>{t('legalQueryPage.authorizationVerification')}:</strong>{' '}
                        {lawyer.is_legal_authorization_verified === true
                          ? t('legalQueryPage.verified')
                          : lawyer.is_legal_authorization_verified === false
                            ? t('legalQueryPage.notVerified')
                            : t('legalQueryPage.notRecorded')}
                      </p>
                      <p>
                        <strong>{t('directory.availability')}:</strong>{' '}
                        {lawyer.availability ||
                        (lawyer.is_available === null
                          ? t('legalQueryPage.notListed')
                          : lawyer.is_available
                            ? t('legalQueryPage.available')
                            : t('legalQueryPage.currentlyUnavailable'))}
                      </p>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
          {recommendations.some((lawyer) => lawyer.photo_attribution) && (
            <p className="generated-photo-attribution" role="note">
              {t('directory.photoBy')}{' '}
              <a href="https://generated.photos" target="_blank" rel="noreferrer">
                Generated Photos
              </a>.
            </p>
          )}
        </section>
        <section className="retrieved-legal-sources" aria-live="polite">
          <h3>{t('legalQueryPage.retrievedRecords')}</h3>
          <p className="retrieval-provenance-note">
            {t('legalQueryPage.retrievalProvenance')}
          </p>
          {retrievalStatus === 'insufficient_information' && (
            <p className="retrieval-provenance-note" role="status">
              {t('legalQueryPage.noRetrievedExcerpts')}
            </p>
          )}
          {retrievedDocuments.length ? (
            <div className="retrieved-source-list">
              {retrievedDocuments.map((document, index) => {
                const sourceUrl = document.source_url
                const isVerifiedUrl = document.source_verified === true &&
                  typeof sourceUrl === 'string' &&
                  /^https?:\/\//i.test(sourceUrl)
                return (
                  <article className="retrieved-source-card" key={`${document.document_id || document.document_title || 'source'}-${index}`}>
                    <h4>{document.act_name || document.document_title || t('legalQueryPage.legalDocument')}</h4>
                    <p>
                      <strong>{t('legalQueryPage.sourceStatus')}:</strong>{' '}
                      {isVerifiedUrl
                        ? t('legalQueryPage.verifiedOfficialSource')
                        : t('legalQueryPage.unverifiedSource')}
                    </p>
                    {document.section_reference && (
                      <p>
                        <strong>
                          {isVerifiedUrl
                            ? `${t('legalQueryPage.section')}:`
                            : `${t('legalQueryPage.datasetSectionReference')}:`}
                        </strong>{' '}
                        {document.section_reference}
                      </p>
                    )}
                    {document.excerpt && (
                      <details>
                        <summary>{t('legalQueryPage.viewExcerpt')}</summary>
                        <p>{document.excerpt}</p>
                      </details>
                    )}
                    {isVerifiedUrl && (
                      <a href={sourceUrl} target="_blank" rel="noreferrer">
                        {t('legalQueryPage.viewSource')}
                      </a>
                    )}
                  </article>
                )
              })}
            </div>
          ) : (
            <p role="status">
              {t('legalQueryPage.noRelevantRecords')}
            </p>
          )}
        </section>
      </>
    )}
  </section>
)}

        {historyLoaded && (
          <section className="saved-query-history" aria-live="polite">
            <h2>{t('legalQueryPage.historyTitle')}</h2>
            <p>{t('legalQueryPage.historyDescription')}</p>
            {savedQueries.length === 0 ? (
              !historyLoadFailed && <p>{t('legalQueryPage.historyEmpty')}</p>
            ) : (
              <>
                <div className="saved-query-cards" aria-label={t('legalQueryPage.savedQuestions')}>
                  {savedQueries.map((savedQuery) => (
                    <button
                      type="button"
                      key={savedQuery.id}
                      className={`saved-query-card${selectedSavedQueryId === savedQuery.id ? ' selected' : ''}`}
                      aria-expanded={selectedSavedQueryId === savedQuery.id}
                      aria-controls="selected-saved-query"
                      onClick={() => setSelectedSavedQueryId(
                        selectedSavedQueryId === savedQuery.id
                          ? null
                          : savedQuery.id
                      )}
                    >
                      <span>{savedQuery.question}</span>
                      <span className="saved-query-card-meta">
                        <span>
                          <strong>{t('legalQueryPage.category')}:</strong> {savedQuery.category}
                        </span>
                      </span>
                    </button>
                  ))}
                </div>
                {savedQueries
                  .filter(savedQuery => savedQuery.id === selectedSavedQueryId)
                  .map(savedQuery => (
                    <article
                      className="selected-saved-query"
                      id="selected-saved-query"
                      key={savedQuery.id}
                    >
                      <span className="legal-eyebrow">{t('legalQueryPage.savedGuidanceEyebrow')}</span>
                      <h3>{savedQuery.question}</h3>
                      <p>
                        <strong>{t('legalQueryPage.category')}:</strong> {savedQuery.category}
                        {savedQuery.matched_keyword && (
                          <> · <strong>{t('legalQueryPage.matchedKeywordLabel')}:</strong> {savedQuery.matched_keyword}</>
                        )}
                        {savedQuery.created_at && (
                          <> · {new Date(savedQuery.created_at).toLocaleString()}</>
                        )}
                      </p>
                      {savedQuery.answer ? (
                        <>
                          <h4>{t('legalQueryPage.aiResponse')}</h4>
                          <div className="ai-guidance-answer">
                            <ReactMarkdown>{savedQuery.answer}</ReactMarkdown>
                          </div>
                        </>
                      ) : (
                        <p>{t('legalQueryPage.oldAnswerUnavailable')}</p>
                      )}
                      <p className="saved-query-disclaimer">
                        <strong>{t('legalQueryPage.disclaimer')}:</strong> {t('legalQueryPage.savedDisclaimer')}
                      </p>
                    </article>
                  ))}
              </>
            )}
          </section>
        )}

        <p className="legal-disclaimer">
          <strong>{t('legalQueryPage.disclaimer')}:</strong> {t('legalQueryPage.pageDisclaimer')}
        </p>
      </main>
    </div>
  )
}

export default LegalQuery