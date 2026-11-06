const API_BASE = import.meta.env?.VITE_API_BASE_URL ?? (import.meta.env?.DEV ? '' : 'http://127.0.0.1:8000')
const SUPPORTED_INTENTS = new Set([
  'Legal Information',
  'Lawyer Search',
  'Consultation Request',
  'General Legal Assistance',
])

export async function classifyUserIntent(utterance, { signal } = {}) {
  const response = await fetch(`${API_BASE}/api/v1/legal-query/intent`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ utterance }),
    signal,
  })

  let data
  try {
    data = await response.json()
  } catch {
    throw new Error('The intent classifier returned an unreadable response.')
  }

  if (!response.ok) {
    throw new Error(data.detail || 'Unable to detect your request intent.')
  }

  if (
    typeof data.intent !== 'string' ||
    !SUPPORTED_INTENTS.has(data.intent) ||
    typeof data.model_type !== 'string' ||
    typeof data.training_data_notice !== 'string'
  ) {
    throw new Error('The intent classifier returned an invalid response.')
  }

  return data
}
