import { API_BASE } from './apiBase.js'
import { getAccessToken } from './authUtils.js'

export async function fetchLawyerRecommendations(
  category,
  {
    question,
    language,
    location,
    consultationBudget,
    categoryConfirmed = false,
    signal,
  } = {}
) {
  const token = getAccessToken()
  if (!token) {
    throw new Error('Sign in to view personalized lawyer recommendations.')
  }

  const headers = { Authorization: `Bearer ${token}` }
  const profileResponse = await fetch(`${API_BASE}/api/v1/auth/profile`, {
    headers,
    signal,
  })
  if (!profileResponse.ok) {
    if (profileResponse.status === 401 || profileResponse.status === 403) {
      throw new Error(
        'Your session has expired. Sign in to view lawyer recommendations.'
      )
    }
    throw new Error(
      'Unable to load your location preference for lawyer recommendations.'
    )
  }
  const profile = await profileResponse.json().catch(() => null)

  const params = new URLSearchParams({ category })
  if (categoryConfirmed) params.set('category_confirmed', 'true')
  if (question) params.set('question', question)
  if (language) params.set('language', language)
  const preferredLocation = location || profile?.city
  if (preferredLocation) params.set('location', preferredLocation)
  if (consultationBudget) {
    params.set('consultation_budget', String(consultationBudget))
  }

  const response = await fetch(
    `${API_BASE}/api/v1/lawyers/recommendations?${params.toString()}`,
    {
      headers,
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
    if (response.status === 401 || response.status === 403) {
      throw new Error(
        'Your session has expired. Sign in to view lawyer recommendations.'
      )
    }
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
        typeof lawyer.priority_score !== 'number' ||
        !Array.isArray(lawyer.matching_reasons) ||
        lawyer.matching_reasons.some((reason) => typeof reason !== 'string') ||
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

export async function fetchAssistantLawyerRecommendations(
  category,
  { question = '', language, signal } = {}
) {
  const token = getAccessToken()
  if (!token) {
    return {
      category,
      lawyers: [],
      message: 'Sign in to view eligibility-checked lawyer recommendations.',
    }
  }
  return fetchLawyerRecommendations(category, { question, language, signal })
}

export function chooseRecommendedLawyer(lawyer) {
  if (lawyer.is_sample_data) return
  sessionStorage.setItem(
    'selectedLawyer',
    JSON.stringify({ ...lawyer, source: 'recommendation' })
  )
  window.location.href = '/consultation.html'
}

export function viewRecommendedLawyer(lawyer) {
  sessionStorage.setItem(
    'selectedLawyer',
    JSON.stringify({ ...lawyer, source: 'recommendation' })
  )
  window.location.href = `/lawyers.html?lawyer_id=${encodeURIComponent(lawyer.id)}`
}
