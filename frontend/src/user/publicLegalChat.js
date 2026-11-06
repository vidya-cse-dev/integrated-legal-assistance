const API_BASE = import.meta.env?.VITE_API_BASE_URL ?? (import.meta.env?.DEV ? '' : 'http://127.0.0.1:8000')

export async function submitLegalChat(question, { language, category }) {
  const request = (includeToken) => {
    const token = includeToken
      ? sessionStorage.getItem('access_token')
      : null
    return fetch(`${API_BASE}/api/v1/legal-chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ question, language, category }),
    })
  }

  let response = await request(true)
  if (response.status === 401 && sessionStorage.getItem('access_token')) {
    const authError = await response.clone().json().catch(() => null)
    if (authError?.detail === 'Invalid or expired token. Please log in again.') {
      sessionStorage.removeItem('access_token')
      response = await request(false)
    }
  }
  return response
}
