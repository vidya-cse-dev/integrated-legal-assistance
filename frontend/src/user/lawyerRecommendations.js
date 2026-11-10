import { API_BASE } from './apiBase.js'

export async function fetchLawyerRecommendations(
  category,
  { question, language, location, consultationBudget, signal } = {}
) {
  const token = sessionStorage.getItem('access_token')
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

const SPECIALIZATION_ALIASES = {
  'Property Law': ['property law', 'property', 'real estate law', 'land law'],
  'Family Law': ['family law', 'family', 'matrimonial law'],
  'Criminal Law': ['criminal law', 'criminal', 'penal law'],
  'Employment Law': ['employment law', 'employment', 'labour law', 'labor law'],
  'Consumer Rights': ['consumer rights', 'consumer law', 'consumer protection'],
  'Cyber Law': ['cyber law', 'cyber', 'information technology law', 'digital law'],
  General: ['general', 'general law'],
}

function normalizeDirectoryValue(value) {
  return String(value || '')
    .toLowerCase()
    .replace(/[_-]+/g, ' ')
    .trim()
    .replace(/\s+/g, ' ')
}

export async function fetchAssistantLawyerRecommendations(
  category,
  { question = '', language, signal } = {}
) {
  const directoryResponse = await fetch(`${API_BASE}/api/v1/lawyers/directory`, {
    signal,
  })
  const directory = await directoryResponse.json().catch(() => null)
  if (!directoryResponse.ok) {
    throw new Error(
      directory?.detail || 'Unable to load the NyayaMarga lawyer directory.'
    )
  }
  if (
    !Array.isArray(directory?.lawyers) ||
    directory.lawyers.some(
      (lawyer) =>
        !Number.isInteger(lawyer.id) ||
        typeof lawyer.name !== 'string' ||
        typeof lawyer.specialization !== 'string'
    )
  ) {
    throw new Error('The NyayaMarga lawyer directory returned invalid profiles.')
  }

  const normalizedQuestion = normalizeDirectoryValue(question)
  const requestedLocation = directory.lawyers.find((lawyer) => {
    const city = normalizeDirectoryValue(lawyer.location)
    return city && normalizedQuestion.includes(city)
  })?.location
  const token = sessionStorage.getItem('access_token')
  if (token) {
    return fetchLawyerRecommendations(category, {
      question,
      language,
      location: requestedLocation,
      signal,
    })
  }

  const specializationAliases = (
    SPECIALIZATION_ALIASES[category] || [category]
  ).map(normalizeDirectoryValue)
  const normalizedLocation = normalizeDirectoryValue(requestedLocation)
  const normalizedLanguage = normalizeDirectoryValue(language)
  const lawyers = directory.lawyers
    .filter((lawyer) =>
      specializationAliases.includes(
        normalizeDirectoryValue(lawyer.specialization)
      )
    )
    .filter((lawyer) => {
      const location = normalizeDirectoryValue(lawyer.location)
      return !normalizedLocation || !location || location === normalizedLocation
    })
    .sort((left, right) => {
      const locationPreference = (lawyer) =>
        normalizedLocation &&
        normalizeDirectoryValue(lawyer.location) === normalizedLocation
          ? 1
          : 0
      const languagePreference = (lawyer) =>
        normalizedLanguage &&
        normalizeDirectoryValue(lawyer.languages).includes(normalizedLanguage)
          ? 1
          : 0
      const availabilityPreference = (lawyer) =>
        normalizeDirectoryValue(lawyer.availability) === 'available' ? 1 : 0

      return (
        locationPreference(right) - locationPreference(left) ||
        languagePreference(right) - languagePreference(left) ||
        availabilityPreference(right) - availabilityPreference(left) ||
        (Number(right.experience) || 0) - (Number(left.experience) || 0)
      )
    })
    .slice(0, 5)

  return {
    category,
    lawyers,
    message: lawyers.length
      ? null
      : `No listed ${category} lawyer profiles match this request.`,
  }
}

export function chooseRecommendedLawyer(lawyer) {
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
