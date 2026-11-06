const API_BASE = import.meta.env?.VITE_API_BASE_URL ?? (import.meta.env?.DEV ? '' : 'http://127.0.0.1:8000')

export function categoryAfterPrediction(currentCategory, prediction, manuallyChanged) {
  return manuallyChanged || prediction.is_uncertain
    ? currentCategory
    : prediction.predicted_category
}

export async function classifyLegalQuestion(
  question,
  { signal, language = 'English' } = {}
) {
  const response = await fetch(`${API_BASE}/api/v1/legal-query/classify`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ question, language }),
    signal,
  })

  let data
  try {
    data = await response.json()
  } catch {
    throw new Error('The classifier returned an unreadable response.')
  }

  if (!response.ok) {
    throw new Error(data.detail || 'Unable to classify this legal question.')
  }

  if (
    typeof data.predicted_category !== 'string' ||
    (data.confidence !== null && typeof data.confidence !== 'number') ||
    typeof data.is_uncertain !== 'boolean' ||
    typeof data.model_type !== 'string' ||
    ![
      'keyword_match',
      'tfidf_logistic_regression',
      'multilingual_keyword_fallback',
    ].includes(data.classification_method) ||
    (data.matched_keyword !== null && typeof data.matched_keyword !== 'string')
  ) {
    throw new Error('The classifier returned an invalid response.')
  }

  return data
}
