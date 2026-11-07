import { API_BASE } from './apiBase.js'
const SUPPORTED_INTENTS = new Set([
  'Legal Information',
  'Lawyer Search',
  'Consultation Request',
  'General Legal Assistance',
])

export async function classifyUserIntent(
  utterance,
  { signal, language = 'English' } = {}
) {
  const response = await fetch(`${API_BASE}/api/v1/legal-query/intent`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ utterance, language }),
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
    typeof data.is_uncertain !== 'boolean' ||
    typeof data.model_type !== 'string' ||
    typeof data.training_data_notice !== 'string'
  ) {
    throw new Error('The intent classifier returned an invalid response.')
  }

  return data
}
