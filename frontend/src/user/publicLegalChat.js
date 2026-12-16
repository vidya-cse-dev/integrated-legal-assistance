import { API_BASE } from './apiBase.js'
import { getAccessToken } from './authUtils.js'
import { removeAuthItem } from '../authStorage.js'

export async function submitLegalChat(
  question,
  {
    language,
    category = 'General',
    history,
    applicationAssistant = false,
    signal,
  }
) {
  const request = async includeToken => {
    const token = includeToken ? getAccessToken() : null
    const body = { question, language, category }
    if (Array.isArray(history) && history.length) body.history = history
    if (applicationAssistant) body.application_assistant = true

    try {
      return await fetch(`${API_BASE}/api/v1/legal-chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: 'Bearer ' + token } : {}),
        },
        body: JSON.stringify(body),
        signal,
      })
    } catch (error) {
      if (error?.name === 'AbortError') throw error
      throw new TypeError(
        'Cannot reach the legal assistance service. Check the FastAPI connection and try again.',
        { cause: error }
      )
    }
  }

  let response = await request(true)
  if (response.status === 401 && getAccessToken()) {
    const authError = await response.clone().json().catch(() => null)
    if (authError?.detail === 'Invalid or expired token. Please log in again.') {
      removeAuthItem('access_token')
      removeAuthItem('account_role')
    }
    response = await request(false)
  }
  return response
}
