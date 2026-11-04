import ReactMarkdown from 'react-markdown'
import { useEffect, useRef, useState } from 'react'
import {
  categoryAfterPrediction,
  classifyLegalQuestion,
} from './legalQueryClassification.js'
import {
  chooseRecommendedLawyer,
  fetchLawyerRecommendations,
} from './lawyerRecommendations.js'
import './LegalQuery.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

function LegalQuery() {
  const [question, setQuestion] = useState(
    () => sessionStorage.getItem('legalQuestion') || ''
  )
  const [category, setCategory] = useState('General')
    const [language, setLanguage] = useState('')
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const [classification, setClassification] = useState(null)
  const [classificationError, setClassificationError] = useState('')
  const [classificationLoading, setClassificationLoading] = useState(false)
  const [recommendations, setRecommendations] = useState([])
  const [recommendationCategory, setRecommendationCategory] = useState('')
  const [recommendationsLoading, setRecommendationsLoading] = useState(false)
  const [recommendationsError, setRecommendationsError] = useState('')
  const [submittedQuestion, setSubmittedQuestion] = useState('')
  const [submittedCategory, setSubmittedCategory] = useState('')
  const [retrievedDocuments, setRetrievedDocuments] = useState([])
  const [retrievalStatus, setRetrievalStatus] = useState('')
  const manualCategory = useRef(false)
  const selectedCategory = useRef(category)
  const [classifiedQuestion, setClassifiedQuestion] = useState('')
  const classificationTimer = useRef(null)
  const classificationRequest = useRef(null)
  const recommendationsRequest = useRef(null)

  useEffect(() => {
    return () => recommendationsRequest.current?.abort()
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
      try {
        const promise = classifyLegalQuestion(normalizedQuestion, {
          signal: controller.signal,
        })
        classificationRequest.current = {
          question: normalizedQuestion,
          promise,
        }
        const prediction = await promise
        if (cancelled) return
        setClassification(prediction)
        setClassifiedQuestion(normalizedQuestion)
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
        if (classificationRequest.current?.question === normalizedQuestion) {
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
      if (classificationRequest.current?.question === normalizedQuestion) {
        classificationRequest.current = null
      }
      controller.abort()
    }
  }, [question])

 async function handleSubmit(event) {
  event.preventDefault();

  if (!question.trim() || !language) {
    setError("Please select a language and enter your question.");
    return;
  }

  setLoading(true);
  setError("");
  setResult("");
  setSubmittedQuestion('')
  setSubmittedCategory('')
  setRetrievedDocuments([])
  setRetrievalStatus('')
  recommendationsRequest.current?.abort()
  recommendationsRequest.current = null
  setRecommendations([])
  setRecommendationCategory('')
  setRecommendationsError('')
  setRecommendationsLoading(false)

  try {
    const normalizedQuestion = question.trim()
    setSubmittedQuestion(normalizedQuestion)
    let finalCategory = selectedCategory.current
    let predictedCategory = (
      classifiedQuestion === normalizedQuestion
        ? classification?.predicted_category || ''
        : ''
    )
    if (classifiedQuestion !== normalizedQuestion) {
      try {
        if (classificationTimer.current !== null) {
          window.clearTimeout(classificationTimer.current)
          classificationTimer.current = null
        }
        const pending = classificationRequest.current
        const prediction = await (
          pending?.question === normalizedQuestion
            ? pending.promise
            : classifyLegalQuestion(normalizedQuestion)
        )
        setClassification(prediction)
        setClassifiedQuestion(normalizedQuestion)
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

    const response = await fetch(
  `${API_BASE}/api/v1/legal-chat`,
  {
    method: "POST",
    headers: {
  "Content-Type": "application/json",
  "Authorization": `Bearer ${sessionStorage.getItem("access_token")}`,
},
    body: JSON.stringify({
      question: question.trim(),
      language,
      category: finalCategory,
    }),
  }
);

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data.detail || "Unable to process your legal question."
      );
    }

    setResult(data.answer || "No response received from the AI.");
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
    setRecommendationsLoading(true)
    const recommendationController = new AbortController()
    recommendationsRequest.current = recommendationController
    fetchLawyerRecommendations(finalCategory, {
      signal: recommendationController.signal,
    })
      .then((recommendationData) => {
        if (recommendationController.signal.aborted) return
        setRecommendations(recommendationData.lawyers)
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

            <form onSubmit={handleSubmit}>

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
                  setClassification(null)
                  setClassificationError('')
                  setClassificationLoading(false)
                  manualCategory.current = false
                  selectedCategory.current = 'General'
                  setCategory('General')
                  setClassifiedQuestion('')
                }}
                placeholder="Example: What steps can a tenant take if a rental deposit is not returned?"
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
                {classification && classifiedQuestion === question.trim() && (
                  <>
                    AI-predicted legal category: <strong>{classification.predicted_category}</strong>
                    {classification.is_uncertain && ' — prediction is uncertain; please review it.'}
                  </>
                )}
                {classificationError && (
                  <span role="status">
                    {classificationError} You can still choose a category manually.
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

        {(result || error || loading) && (
  <section className="query-results" aria-live="polite">
    <span className="legal-eyebrow">YOUR LEGAL GUIDANCE</span>
    <h2>Guidance for your concern</h2>

    {loading && <p>Analysing your question...</p>}

    {error && <p role="alert">{error}</p>}

    {result && (
      <>
        <p><strong>Original question:</strong> {submittedQuestion}</p>
        <p>
          <strong>Predicted legal category:</strong>{' '}
          {submittedCategory || 'Unavailable'}
        </p>
        <p><strong>Language:</strong> {language}</p>
        <p><strong>Category used for guidance:</strong> {recommendationCategory}</p>
        <section className="retrieved-legal-sources" aria-live="polite">
          <h3>Retrieved legal-document records</h3>
          <p className="retrieval-provenance-note">
            These excerpts come from the KanoonGPT dataset. It does not provide
            original official source URLs, so these records are not verified
            legal citations. The semantic retrieval model is English-only, so
            non-English questions may retrieve poorly.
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
                const isKanoonDatasetUrl = document.dataset_url ===
                  'https://huggingface.co/datasets/KanoonGPT/indian-legal-documents'
                return (
                  <article className="retrieved-source-card" key={`${document.document_id || document.document_title || 'source'}-${index}`}>
                    <h4>{document.act_name || document.document_title || 'Legal document'}</h4>
                    {document.section_reference && document.source_verified === true && <p><strong>Section:</strong> {document.section_reference}</p>}
                    {document.document_type && <p><strong>Document type:</strong> {document.document_type}</p>}
                    {document.excerpt && <p>{document.excerpt}</p>}
                    {isVerifiedUrl && (
                      <a href={sourceUrl} target="_blank" rel="noreferrer">
                        View source
                      </a>
                    )}
                    {isKanoonDatasetUrl && (
                      <a href={document.dataset_url} target="_blank" rel="noreferrer">
                        View dataset provenance (not an official legal source)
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
        <h3>AI-generated response (Ollama Gemma 3)</h3>
        <div className="ai-guidance-answer">
           <ReactMarkdown>{result}</ReactMarkdown>
        </div>
        <section className="recommended-lawyers" aria-live="polite">
          <h2>Recommended Lawyers for Your Legal Issue</h2>
          <p>
            Recommendations for <strong>{recommendationCategory}</strong>,
            ranked by verification, availability, and experience.
          </p>
          {recommendationsLoading && (
            <p role="status">Loading recommended lawyers...</p>
          )}
          {recommendationsError && (
            <p role="status">
              Recommendations could not be loaded. Your legal guidance is still
              available. {recommendationsError}
            </p>
          )}
          {!recommendationsLoading && !recommendationsError &&
            recommendations.length === 0 && (
              <p>
                No matching lawyers are currently listed for this category.
              </p>
            )}
          {recommendations.length > 0 && (
            <div className="recommended-lawyer-list">
              {recommendations.map((lawyer) => (
                <article className="recommended-lawyer-card" key={lawyer.id}>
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
                    <h3>{lawyer.name}</h3>
                  </div>
                  <p><strong>Specialization:</strong> {lawyer.specialization}</p>
                  {lawyer.experience !== null &&
                    lawyer.experience !== undefined && (
                      <p><strong>Experience:</strong> {lawyer.experience} years</p>
                    )}
                  {lawyer.city && <p><strong>City:</strong> {lawyer.city}</p>}
                  <p>
                    <strong>Verification:</strong>{' '}
                    {lawyer.is_verified === null
                      ? 'Not listed'
                      : lawyer.is_verified
                        ? 'Verified'
                        : 'Not verified'}
                  </p>
                  <p>
                    <strong>Availability:</strong>{' '}
                    {lawyer.is_available === null
                      ? 'Not listed'
                      : lawyer.is_available
                        ? 'Available'
                        : 'Currently unavailable'}
                  </p>
                  <button
                    type="button"
                    className="submit-question"
                    onClick={() => chooseRecommendedLawyer(lawyer)}
                  >
                    Request Consultation
                  </button>
                </article>
              ))}
            </div>
          )}
        </section>
        <a href="/lawyers.html">Find a Lawyer →</a>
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