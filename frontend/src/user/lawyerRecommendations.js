const API_BASE = import.meta.env?.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

export async function fetchLawyerRecommendations(category, { signal } = {}) {
  const token = sessionStorage.getItem('access_token')
  const params = new URLSearchParams({ category })
  const response = await fetch(
    `${API_BASE}/api/v1/lawyers/recommendations?${params}`,
    {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      signal,
    }
  )

  let data
  try {
    data = await response.json()
  } catch {
    throw new Error('The lawyer recommendation service returned an unreadable response.')
  }

  if (!response.ok) {
    throw new Error(data.detail || 'Unable to load lawyer recommendations.')
  }

  if (
    data.category !== category ||
    !Array.isArray(data.lawyers) ||
    data.lawyers.some(
      (lawyer) =>
        !Number.isInteger(lawyer.id) ||
        typeof lawyer.name !== 'string' ||
        typeof lawyer.specialization !== 'string' ||
        (lawyer.is_verified !== null &&
          typeof lawyer.is_verified !== 'boolean') ||
        (lawyer.is_available !== null &&
          typeof lawyer.is_available !== 'boolean')
    )
  ) {
    throw new Error('The lawyer recommendation service returned an invalid response.')
  }

  return data
}

export function chooseRecommendedLawyer(lawyer, legalQueryId = null) {
  sessionStorage.setItem(
    'selectedLawyer',
    JSON.stringify({ ...lawyer, legalQueryId, source: 'recommendation' })
  )
  window.location.href = '/consultation.html'
}
