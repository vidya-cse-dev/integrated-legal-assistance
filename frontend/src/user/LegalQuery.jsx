import ReactMarkdown from 'react-markdown'
import { useEffect, useRef, useState } from 'react'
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
        selectedCategory.current = categoryAfterPrediction(
          selectedCategory.current,
          prediction,
          manualCategory.current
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
        finalCategory = categoryAfterPrediction(
          selectedCategory.current,
          prediction,
          manualCategory.current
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
      manualCategory.current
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
      <header className="legal-nav">
        <a className="legal-brand" href="/">NyayaMarga</a>
        <nav>
          <a
  href={
    sessionStorage.getItem("access_token")
      ? "/dashboard.html"
      : "/"
  }
>
  Home
</a>
          <a className="selected" href="/legal-query.html">Legal Assistance</a>
          <a href="/lawyers.html">Find a Lawyer</a>
        </nav>
      </header>

      <main className="legal-main">
        <div className="legal-heading">
          <span className="legal-eyebrow">LEGAL INFORMATION ASSISTANT</span>
          <h1>How can we help you?</h1>
          <p>Describe your legal concern to explore relevant general information and resources.</p>
        </div>

        <div className="legal-layout">
          <section className="query-panel">
            <h2>Ask a Legal Question</h2>
            <p className="panel-description">Share your question below. Please avoid entering sensitive personal information.</p>

            <form ref={queryForm} onSubmit={handleSubmit}>

<label htmlFor="legal-language">
  Select your preferred language
</label>

<select
  id="legal-language"
  value={language}
  onChange={(event) => setLanguage(event.target.value)}
  disabled={loading}
  required
>
  <option value="">-- Choose a language --</option>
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
  Your question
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
                  selectedCategory.current = 'General'
                  setCategory('General')
                  setClassifiedQuestion('')
                  setClassifiedLanguage('')
                }}
                placeholder="What steps can a tenant take if a rental deposit is not returned?"
                rows="6"
                required
              />

              <label htmlFor="legal-category">Legal category</label>
              <select
                id="legal-category"
                value={category}
                disabled={loading}
                onChange={(event) => {
                  manualCategory.current = true
                  selectedCategory.current = event.target.value
                  setCategory(selectedCategory.current)
                }}
              >
                <option>General</option>
                <option>Family Law</option>
                <option>Property Law</option>
                <option>Consumer Rights</option>
                <option>Employment Law</option>
                <option>Cyber Law</option>
                <option>Criminal Law</option>
              </select>
              <p className="category-prediction" aria-live="polite">
                {classificationLoading && 'Classifying your question...'}
                {classification &&
                  classifiedQuestion === question.trim() &&
                  classifiedLanguage === (language || 'English') && (
                  <>
                    {classification.classification_method === 'multilingual_keyword_fallback'
                      ? <>No matching {language} legal keywords were recognized. Please select the closest category manually.</>
                      : classification.classification_method === 'keyword_match'
                      ? <>Matched legal keyword <strong>{classification.matched_keyword}</strong>: </>
                      : 'AI-predicted legal category: '}
                    {classification.classification_method !== 'multilingual_keyword_fallback' && (
                      <>
                        <strong>{classification.predicted_category}</strong>
                        {classification.is_uncertain && ' — prediction is uncertain; please review it.'}
                      </>
                    )}
                  </>
                )}
                {classificationError && (
                  <span role="status">
                    {cleanDisplayText(classificationError)} You can still choose a category manually.
                  </span>
                )}
              </p>

              <button className="submit-question" type="submit" disabled={loading}>
                Explore Legal Information →
              </button>
            </form>
          </section>

          <aside className="guidance-panel">
            <div className="guidance-icon">⚖</div>
            <h3>Before you begin</h3>
            <ul>
              <li>Describe your question clearly.</li>
              <li>Do not include passwords, ID numbers, or confidential documents.</li>
              <li>For urgent matters, contact a qualified lawyer.</li>
            </ul>
            <div className="privacy-note">
              <strong>Privacy matters</strong>
              <p>Use only the information necessary to explain your question.</p>
            </div>
          </aside>
        </div>

        {(result || error || loading || intentAction || intentError || historyWarning) && (
  <section className="query-results" aria-live="polite">
    <span className="legal-eyebrow">YOUR LEGAL GUIDANCE</span>
    <h2>Guidance for your concern</h2>

    {loading && <p>Analysing your question...</p>}

    {error && <p role="alert">{cleanDisplayText(error)}</p>}
    {historyWarning && <p role="status">{cleanDisplayText(historyWarning)}</p>}
    {historySaved && (
      <p role="status">Your legal answer was saved to your account history.</p>
    )}
    {intentError && (
      <p role="status">
        Request intent could not be detected. You can continue with legal
        information. {cleanDisplayText(intentError)}
      </p>
    )}

    {intentAction && (
      <div className="intent-routing" role="status">
        <p><strong>Original submitted question:</strong> {submittedQuestion}</p>
        <p><strong>Suggested user intent:</strong> {detectedIntent || intentAction}</p>
        <h3>
          {intentUncertain
            ? 'Please review the suggested request type.'
            : intentAction === 'Lawyer Search'
            ? 'It sounds like you want to find a lawyer.'
            : 'It sounds like you want to request a consultation.'}
        </h3>
        <p>
          {intentUncertain
            ? 'This model is experimental and its scores are not calibrated. Choose the option that best matches what you want.'
            : 'This suggestion is based on manually labeled generated requests, not real user requests.'}
        </p>
        <label htmlFor="intent-review">Choose what you want to do</label>
        <select
          id="intent-review"
          value={intentSelection}
          onChange={event => setIntentSelection(event.target.value)}
        >
          <option value="Legal Information">Legal information</option>
          <option value="Lawyer Search">Search for a lawyer</option>
          <option value="Consultation Request">Request a consultation</option>
          <option value="General Legal Assistance">General legal assistance</option>
        </select>
        <div className="intent-routing-actions">
          {intentSelection === 'Lawyer Search' && (
            <a className="submit-question" href="/lawyers.html">
              Continue to lawyer search
            </a>
          )}
          {intentSelection === 'Consultation Request' && (
            <a className="submit-question" href="/consultation.html">
              Continue to consultation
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
              Continue with legal information
            </button>
          )}
        </div>
      </div>
    )}

    {result && (
      <>
        <p><strong>Original question:</strong> {submittedQuestion}</p>
        <p><strong>Detected user intent:</strong> {detectedIntent || 'Unavailable'}</p>
        <p>
          <strong>Predicted legal category:</strong>{' '}
          {submittedCategory || 'Unavailable'}
        </p>
        <p><strong>Language:</strong> {language}</p>
        <p><strong>Category used for guidance:</strong> {recommendationCategory}</p>
        <h3>AI-generated response</h3>
        <div className="ai-guidance-answer">
           <ReactMarkdown>{result}</ReactMarkdown>
        </div>
        <section className="recommended-lawyers" aria-live="polite">
          <h2>Recommended Lawyers for Your Legal Issue</h2>
          <p>
            Recommendations for <strong>{recommendationCategory}</strong>,
            ranked by task fit and your preferences.
          </p>
          {recommendationDetails?.task && (
            <p className="recommendation-task-summary">
              <strong>Task understood:</strong>{' '}
              {recommendationDetails.task.replaceAll('_', ' ')}
              {recommendationDetails.complexity && (
                <> · <strong>Estimated complexity:</strong>{' '}
                  {recommendationDetails.complexity}</>
              )}
              {typeof recommendationDetails.classification?.confidence === 'number' && (
                <> · Category confidence:{' '}
                  {(recommendationDetails.classification.confidence * 100).toFixed(0)}%</>
              )}
            </p>
          )}
          {recommendationDetails?.eligibility_notice && (
            <p className="recommendation-eligibility-notice" role="note">
              {cleanDisplayText(recommendationDetails.eligibility_notice)}
            </p>
          )}
          <label className="recommendation-budget">
            Maximum consultation budget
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
              <option value="">Any budget</option>
              {[500, 750, 1000, 1250, 1500, 1750, 2000, 2250].map((fee) => (
                <option key={fee} value={fee}>Up to ₹{fee.toLocaleString('en-IN')}</option>
              ))}
            </select>
          </label>
          {recommendationsLoading && (
            <p role="status">Loading recommended lawyers...</p>
          )}
          {recommendationsError && (
            <p role="status">
              {cleanDisplayText(recommendationsError)}
              {(recommendationsError.startsWith('Sign in') ||
                recommendationsError.startsWith('Your session has expired')) && (
                <> <a href="/auth.html">Sign in</a></>
              )}
            </p>
          )}
          {!recommendationsLoading && !recommendationsError &&
            recommendations.length === 0 && (
              <p role="status">
                {cleanDisplayText(recommendationsMessage) ||
                  `No suitable ${recommendationCategory} lawyers are currently listed.`}
                {recommendationDetails?.needs_clarification &&
                  ' Please update your question with the requested details and try again.'}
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
                            alt={`${lawyer.name} profile`}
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
                      </div>
                      <div className="recommended-lawyer-summary">
                        <p><strong>Specialization:</strong> {lawyer.specialization || 'Not listed'}</p>
                        <p><strong>Match:</strong> {lawyer.priority_score}%</p>
                        <p>
                          <strong>Experience:</strong>{' '}
                          {lawyer.experience === null || lawyer.experience === undefined
                            ? 'Not listed'
                            : `${lawyer.experience} years`}
                        </p>
                        <p><strong>City:</strong> {lawyer.city || 'Not listed'}</p>
                      </div>
                    </div>
                    <div className="recommended-lawyer-actions">
                      <button
                        type="button"
                        className="recommended-view-profile"
                        onClick={() => viewRecommendedLawyer(lawyer)}
                      >
                        View Profile
                      </button>
                      <button
                        type="button"
                        className="submit-question"
                        onClick={() => chooseRecommendedLawyer(lawyer)}
                      >
                        Request Consultation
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
                      <p><strong>Languages:</strong> {lawyer.languages || 'Not listed'}</p>
                      <p>
                        <strong>Profile verification:</strong>{' '}
                        {lawyer.is_sample_data
                          ? 'Imported profile; not verified'
                          : lawyer.is_verified === null
                          ? 'Not listed'
                          : lawyer.is_verified
                            ? 'Verified'
                            : 'Not verified'}
                      </p>
                      <p>
                        <strong>Qualification verification:</strong>{' '}
                        {lawyer.is_qualification_verified === true
                          ? 'Verified'
                          : lawyer.is_qualification_verified === false
                            ? 'Not verified'
                            : 'Not recorded'}
                      </p>
                      <p>
                        <strong>Legal authorization verification:</strong>{' '}
                        {lawyer.is_legal_authorization_verified === true
                          ? 'Verified'
                          : lawyer.is_legal_authorization_verified === false
                            ? 'Not verified'
                            : 'Not recorded'}
                      </p>
                      <p>
                        <strong>Availability:</strong>{' '}
                        {lawyer.availability ||
                        (lawyer.is_available === null
                          ? 'Not listed'
                          : lawyer.is_available
                            ? 'Available'
                            : 'Currently unavailable')}
                      </p>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          )}
          {recommendations.some((lawyer) => lawyer.photo_attribution) && (
            <p className="generated-photo-attribution" role="note">
              AI-generated demo portraits do not identify the listed lawyers.
              {' '}Photo by{' '}
              <a href="https://generated.photos" target="_blank" rel="noreferrer">
                Generated Photos
              </a>.
            </p>
          )}
        </section>
        <section className="retrieved-legal-sources" aria-live="polite">
          <h3>Retrieved legal-document records</h3>
          <p className="retrieval-provenance-note">
            These excerpts come from the KanoonGPT dataset. It does not provide
            original official source URLs, so these records are not verified
            legal citations. Questions in other supported languages are translated
            to English for retrieval; legal terms may not translate precisely.
            Generated guidance follows your selected language.
          </p>
          {retrievalStatus === 'insufficient_information' && (
            <p className="retrieval-provenance-note" role="status">
              The local dataset did not return relevant excerpts. Verify legal
              information with an official source or qualified lawyer.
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
                    <h4>{document.act_name || document.document_title || 'Legal document'}</h4>
                    <p>
                      <strong>Source status:</strong>{' '}
                      {isVerifiedUrl
                        ? 'Verified official source.'
                        : 'Unverified dataset record; not an official legal citation.'}
                    </p>
                    {document.section_reference && (
                      <p>
                        <strong>
                          {isVerifiedUrl
                            ? 'Section:'
                            : 'Dataset section reference (unverified):'}
                        </strong>{' '}
                        {document.section_reference}
                      </p>
                    )}
                    {document.excerpt && (
                      <details>
                        <summary>View retrieved excerpt (unverified)</summary>
                        <p>{document.excerpt}</p>
                      </details>
                    )}
                    {isVerifiedUrl && (
                      <a href={sourceUrl} target="_blank" rel="noreferrer">
                        View source
                      </a>
                    )}
                  </article>
                )
              })}
            </div>
          ) : (
            <p role="status">
              No relevant dataset excerpts were retrieved. Legal information may
              be insufficient for this question.
            </p>
          )}
        </section>
      </>
    )}
  </section>
)}

        {historyLoaded && (
          <section className="saved-query-history" aria-live="polite">
            <h2>Saved Legal Question History</h2>
            <p>Select a question to view its saved legal guidance.</p>
            {savedQueries.length === 0 ? (
              !historyLoadFailed && <p>No saved legal questions yet.</p>
            ) : (
              <>
                <div className="saved-query-cards" aria-label="Saved legal questions">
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
                        {savedQuery.matched_keyword && (
                          <span>
                            <strong>Keyword:</strong> {savedQuery.matched_keyword}
                          </span>
                        )}
                        <span>
                          <strong>Law:</strong> {savedQuery.category}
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
                      <span className="legal-eyebrow">YOUR SAVED LEGAL GUIDANCE</span>
                      <h3>{savedQuery.question}</h3>
                      <p>
                        <strong>Legal category:</strong> {savedQuery.category}
                        {savedQuery.matched_keyword && (
                          <> · <strong>Matched keyword:</strong> {savedQuery.matched_keyword}</>
                        )}
                        {savedQuery.created_at && (
                          <> · {new Date(savedQuery.created_at).toLocaleString()}</>
                        )}
                      </p>
                      {savedQuery.answer ? (
                        <>
                          <h4>AI-generated response</h4>
                          <div className="ai-guidance-answer">
                            <ReactMarkdown>{savedQuery.answer}</ReactMarkdown>
                          </div>
                        </>
                      ) : (
                        <p>The answer is unavailable for this older history record.</p>
                      )}
                      <p className="saved-query-disclaimer">
                        <strong>Disclaimer:</strong> This is general legal
                        information, not legal advice. Consult a qualified legal
                        professional about your specific situation.
                      </p>
                    </article>
                  ))}
              </>
            )}
          </section>
        )}

        <p className="legal-disclaimer">
          <strong>Disclaimer:</strong> This page provides a demonstration of a legal
          information interface, not legal advice. Laws and procedures vary by
          jurisdiction. Please consult a qualified legal professional for advice
          about your specific situation.
        </p>
      </main>
    </div>
  )
}

export default LegalQuery