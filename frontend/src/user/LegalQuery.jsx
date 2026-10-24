import ReactMarkdown from 'react-markdown'
import { useState } from 'react'
import './LegalQuery.css'

function LegalQuery() {
  const [question, setQuestion] = useState(
    () => sessionStorage.getItem('legalQuestion') || ''
  )
  const [category, setCategory] = useState('General')
    const [language, setLanguage] = useState('')
  const [submitted, setSubmitted] = useState(false)
  const [loading, setLoading] = useState(false);
const [result, setResult] = useState("");
const [error, setError] = useState("");

 async function handleSubmit(event) {
  event.preventDefault();

  if (!question.trim() || !language) {
    setError("Please select a language and enter your question.");
    return;
  }

  setLoading(true);
  setError("");
  setResult("");

  try {
    const response = await fetch(
  "http://127.0.0.1:8001/api/v1/legal-chat",
  {
    method: "POST",
    headers: {
  "Content-Type": "application/json",
  "Authorization": `Bearer ${sessionStorage.getItem("access_token")}`,
},
    body: JSON.stringify({
      question: question.trim(),
      language,
      category,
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
                onChange={(event) => {
                  setQuestion(event.target.value)
                  setSubmitted(false)
                }}
                placeholder="Example: What steps can a tenant take if a rental deposit is not returned?"
                rows="6"
                required
              />

              <label htmlFor="legal-category">Legal category (optional)</label>
              <select
                id="legal-category"
                value={category}
                onChange={(event) => setCategory(event.target.value)}
              >
                <option>General</option>
                <option>Family Law</option>
                <option>Property Law</option>
                <option>Consumer Rights</option>
                <option>Employment Law</option>
                <option>Cyber Law</option>
                <option>Criminal Law</option>
              </select>

              <button className="submit-question" type="submit">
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
        <p><strong>Language:</strong> {language}</p>
        <p><strong>Category:</strong> {category}</p>
        <div className="ai-guidance-answer">
           <ReactMarkdown>{result}</ReactMarkdown>
        </div>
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