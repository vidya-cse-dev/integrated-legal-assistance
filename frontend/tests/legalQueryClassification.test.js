import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'

import {
  categoryAfterPrediction,
  classifyLegalQuestion,
} from '../src/user/legalQueryClassification.js'
import {
  chooseRecommendedLawyer,
  fetchAssistantLawyerRecommendations,
  fetchLawyerRecommendations,
} from '../src/user/lawyerRecommendations.js'
import { submitLegalChat } from '../src/user/publicLegalChat.js'

const originalFetch = globalThis.fetch
const originalSessionStorage = globalThis.sessionStorage
const originalWindow = globalThis.window

afterEach(() => {
  globalThis.fetch = originalFetch
  globalThis.sessionStorage = originalSessionStorage
  globalThis.window = originalWindow
})

test('sends the question without requiring a session token', async () => {
  let requestUrl
  let requestOptions
  globalThis.sessionStorage = { getItem: () => 'test-token' }
  globalThis.fetch = async (url, options) => {
    requestUrl = url
    requestOptions = options
    return {
      ok: true,
      json: async () => ({
        predicted_category: 'Property Law',
        confidence: 0.87,
        is_uncertain: false,
        model_type: 'TF-IDF + Logistic Regression',
        classification_method: 'tfidf_logistic_regression',
        matched_keyword: null,
      }),
    }
  }

  const result = await classifyLegalQuestion('A landlord kept my deposit.')

  assert.match(requestUrl, /\/api\/v1\/legal-query\/classify$/)
  assert.equal(requestOptions.method, 'POST')
  assert.equal(requestOptions.headers.Authorization, undefined)
  assert.deepEqual(JSON.parse(requestOptions.body), {
    question: 'A landlord kept my deposit.',
    language: 'English',
  })
  assert.equal(result.predicted_category, 'Property Law')
})

test('sends the selected language to the classification API', async () => {
  let requestOptions
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async (_url, options) => {
    requestOptions = options
    return {
      ok: true,
      json: async () => ({
        predicted_category: 'Criminal Law',
        confidence: null,
        is_uncertain: false,
        model_type: 'Legal keyword match',
        classification_method: 'keyword_match',
        matched_keyword: 'murder',
      }),
    }
  }

  await classifyLegalQuestion('हत्या', { language: 'Hindi' })

  assert.deepEqual(JSON.parse(requestOptions.body), {
    question: 'हत्या',
    language: 'Hindi',
  })
})

test('retries public legal chat anonymously when the saved token has expired', async () => {
  const requests = []
  let savedToken = 'expired-token'
  globalThis.sessionStorage = {
    getItem: () => savedToken,
    removeItem: (key) => {
      if (key === 'access_token') savedToken = null
    },
  }
  globalThis.fetch = async (url, options) => {
    requests.push({ url, options })
    if (requests.length === 1) {
      return {
        status: 401,
        clone: () => ({
          json: async () => ({
            detail: 'Invalid or expired token. Please log in again.',
          }),
        }),
      }
    }
    return { status: 200 }
  }

  const response = await submitLegalChat('murder', {
    language: 'English',
    category: 'Criminal Law',
  })

  assert.equal(response.status, 200)
  assert.equal(requests.length, 2)
  assert.equal(requests[0].options.headers.Authorization, 'Bearer expired-token')
  assert.equal(requests[1].options.headers.Authorization, undefined)
  assert.equal(savedToken, null)
})

test('allows public legal chat as a guest when the account is ineligible', async () => {
  const requests = []
  const token = 'account-token'
  globalThis.sessionStorage = {
    getItem: () => token,
    removeItem: () => {
      throw new Error('An active account token must be preserved.')
    },
  }
  globalThis.fetch = async (url, options) => {
    requests.push({ url, options })
    return requests.length === 1
      ? {
          status: 401,
          clone: () => ({
            json: async () => ({ detail: 'User not found or inactive.' }),
          }),
        }
      : { status: 200 }
  }

  const response = await submitLegalChat('What should I do?', {
    language: 'English',
  })

  assert.equal(response.status, 200)
  assert.equal(requests.length, 2)
  assert.equal(requests[0].options.headers.Authorization, `Bearer ${token}`)
  assert.equal(requests[1].options.headers.Authorization, undefined)
  assert.deepEqual(JSON.parse(requests[1].options.body), {
    question: 'What should I do?',
    language: 'English',
    category: 'General',
  })
})

test('includes conversation history with a legal chat request', async () => {
  let requestOptions
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async (_url, options) => {
    requestOptions = options
    return { status: 200 }
  }

  await submitLegalChat('What if the landlord refuses?', {
    language: 'English',
    category: 'Property Law',
    history: [{ role: 'user', content: 'My landlord kept my deposit.' }],
  })

  assert.deepEqual(JSON.parse(requestOptions.body).history, [
    { role: 'user', content: 'My landlord kept my deposit.' },
  ])
})

test('reports backend network failures in a user-friendly way', async () => {
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async () => {
    throw new TypeError('Failed to fetch')
  }

  await assert.rejects(
    submitLegalChat('What can I do?', { language: 'English' }),
    /Cannot reach the legal assistance service/
  )
})

test('reports classifier API errors to the caller', async () => {
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async () => ({
    ok: false,
    json: async () => ({ detail: 'Model unavailable.' }),
  })

  await assert.rejects(
    classifyLegalQuestion('A question'),
    /Model unavailable\./
  )
})

test('rejects malformed successful responses', async () => {
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async () => ({
    ok: true,
    json: async () => ({ predicted_category: 'General' }),
  })

  await assert.rejects(
    classifyLegalQuestion('A question'),
    /invalid response/
  )
})

test('accepts a direct legal keyword match without claiming probability confidence', async () => {
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async () => ({
    ok: true,
    json: async () => ({
      predicted_category: 'Criminal Law',
      confidence: null,
      is_uncertain: false,
      model_type: 'Legal keyword match',
      classification_method: 'keyword_match',
      matched_keyword: 'murder',
    }),
  })

  const result = await classifyLegalQuestion('murder')

  assert.equal(result.predicted_category, 'Criminal Law')
  assert.equal(result.matched_keyword, 'murder')
  assert.equal(result.confidence, null)
})

test('accepts an uncertain multilingual fallback without claiming a prediction score', async () => {
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async () => ({
    ok: true,
    json: async () => ({
      predicted_category: 'General',
      confidence: null,
      is_uncertain: true,
      model_type: 'Multilingual legal-keyword matching',
      classification_method: 'multilingual_keyword_fallback',
      matched_keyword: null,
    }),
  })

  const result = await classifyLegalQuestion(
    'ಈ ಅಪರಿಚಿತ ಕಾನೂನು ಪ್ರಶ್ನೆ',
    { language: 'Kannada' }
  )

  assert.equal(result.predicted_category, 'General')
  assert.equal(result.is_uncertain, true)
  assert.equal(result.confidence, null)
})

test('uses the prediction by default and preserves a manual category correction', () => {
  const prediction = { predicted_category: 'Property Law' }

  assert.equal(
    categoryAfterPrediction('General', { ...prediction, is_uncertain: false }, false),
    'Property Law'
  )
  assert.equal(
    categoryAfterPrediction('Family Law', { ...prediction, is_uncertain: false }, true),
    'Family Law'
  )
  assert.equal(
    categoryAfterPrediction('General', { ...prediction, is_uncertain: true }, false),
    'General'
  )
})

test('fetches ranked lawyer recommendations with authenticated GET and preferences', async () => {
  let requestUrl
  let requestOptions
  globalThis.sessionStorage = { getItem: () => 'test-token' }
  globalThis.fetch = async (url, options) => {
    if (url.endsWith('/api/v1/auth/profile')) {
      return {
        ok: true,
        json: async () => ({ city: 'Bengaluru' }),
      }
    }
    requestUrl = url
    requestOptions = options
    return {
      ok: true,
      json: async () => ({
        category: 'Property Law',
        lawyers: [
          {
            id: 12,
            name: 'Listed Lawyer',
            specialization: 'Property Law',
            experience: 8,
            city: 'Bengaluru',
            languages: 'English, Kannada',
            is_verified: null,
            is_available: null,
            priority_score: 85,
            matching_reasons: ['Specialization matches Property Law'],
          },
        ],
        message: null,
      }),
    }
  }

  const result = await fetchLawyerRecommendations('Property Law', {
    question: 'Find a property lawyer in Bengaluru who speaks Kannada.',
    language: 'Kannada',
  })

  const recommendationUrl = new URL(requestUrl, 'http://localhost')
  assert.equal(
    recommendationUrl.pathname,
    '/api/v1/lawyers/recommendations'
  )
  assert.equal(requestOptions.method, undefined)
  assert.deepEqual(Object.fromEntries(recommendationUrl.searchParams), {
    category: 'Property Law',
    question: 'Find a property lawyer in Bengaluru who speaks Kannada.',
    language: 'Kannada',
    location: 'Bengaluru',
  })
  assert.equal(requestOptions.body, undefined)
  assert.equal(requestOptions.headers.Authorization, 'Bearer test-token')
  assert.equal(result.lawyers[0].id, 12)
})

test('reports recommendation API errors without fabricating lawyer data', async () => {
  globalThis.sessionStorage = { getItem: () => 'test-token' }
  globalThis.fetch = async (url) => {
    if (url.endsWith('/api/v1/auth/profile')) {
      return { ok: true, json: async () => ({ city: null }) }
    }
    return {
      ok: true,
      json: async () => ({
        category: 'Property Law',
        lawyers: [],
        message: 'No suitable Property Law lawyers are currently listed.',
      }),
    }
  }

  const result = await fetchLawyerRecommendations('Property Law')
  assert.deepEqual(result.lawyers, [])
  assert.match(result.message, /No suitable Property Law lawyers/)

  globalThis.fetch = async (url) => {
    if (url.endsWith('/api/v1/auth/profile')) {
      return { ok: true, json: async () => ({ city: null }) }
    }
    return {
      ok: false,
      status: 503,
      json: async () => ({ detail: 'Database unavailable.' }),
    }
  }
  await assert.rejects(
    fetchLawyerRecommendations('Property Law'),
    /Database unavailable/
  )
})

test('does not request lawyer recommendations without authentication', async () => {
  let fetchCalled = false
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async () => {
    fetchCalled = true
    throw new Error('Recommendations must not be fetched without a token.')
  }

  await assert.rejects(
    fetchLawyerRecommendations('Property Law'),
    /Sign in to view personalized lawyer recommendations/
  )
  assert.equal(fetchCalled, false)
})

test('floating assistant filters real public-directory profiles by specialty and city', async () => {
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async (url) => {
    assert.match(url, /\/api\/v1\/lawyers\/directory$/)
    return {
      ok: true,
      json: async () => ({
        lawyers: [
          {
            id: 21,
            name: 'Family Lawyer in Mysuru',
            specialization: 'family_law',
            experience: 8,
            location: 'Mysuru',
            languages: 'Kannada',
            availability: 'Available',
          },
          {
            id: 22,
            name: 'Family Lawyer in Bengaluru',
            specialization: 'Family Law',
            experience: 12,
            location: 'Bengaluru',
            availability: 'Available',
          },
          {
            id: 23,
            name: 'Family Lawyer without location',
            specialization: 'Family',
            experience: 4,
            location: null,
          },
          {
            id: 24,
            name: 'Cyber Lawyer',
            specialization: 'Cyber Law',
            experience: 15,
            location: 'Mysuru',
          },
        ],
      }),
    }
  }

  const result = await fetchAssistantLawyerRecommendations('Family Law', {
    question: 'Recommend a family law lawyer in Mysuru.',
    language: 'Kannada',
  })

  assert.deepEqual(
    result.lawyers.map((lawyer) => lawyer.name),
    ['Family Lawyer in Mysuru', 'Family Lawyer without location']
  )
})

test('floating assistant reuses authenticated priority recommendations when signed in', async () => {
  let recommendationRequest
  globalThis.sessionStorage = { getItem: () => 'test-token' }
  globalThis.fetch = async (url, options) => {
    if (url.endsWith('/api/v1/lawyers/directory')) {
      return {
        ok: true,
        json: async () => ({
          lawyers: [
            {
              id: 12,
              name: 'Listed Lawyer',
              specialization: 'Property Law',
              location: 'Bengaluru',
            },
          ],
        }),
      }
    }
    if (url.endsWith('/api/v1/auth/profile')) {
      return { ok: true, json: async () => ({ city: 'Bengaluru' }) }
    }
    recommendationRequest = { url, options }
    return {
      ok: true,
      json: async () => ({
        category: 'Property Law',
        lawyers: [
          {
            id: 12,
            name: 'Listed Lawyer',
            specialization: 'Property Law',
            priority_score: 100,
            matching_reasons: ['Specialization matches Property Law'],
            is_verified: null,
            is_available: null,
          },
        ],
      }),
    }
  }

  const result = await fetchAssistantLawyerRecommendations('Property Law', {
    question: 'Recommend a property lawyer in Bengaluru.',
    language: 'English',
  })

  assert.equal(result.lawyers[0].id, 12)
  const requestUrl = new URL(recommendationRequest.url, 'http://localhost')
  assert.equal(requestUrl.searchParams.get('category'), 'Property Law')
  assert.equal(requestUrl.searchParams.get('location'), 'Bengaluru')
  assert.ok(
    recommendationRequest.options.headers.Authorization.startsWith('Bearer ')
  )
})

test('enables platform-aware replies only for the floating assistant', async () => {
  let requestOptions
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async (_url, options) => {
    requestOptions = options
    return { status: 200 }
  }

  await submitLegalChat('How can I find a lawyer?', {
    language: 'English',
    applicationAssistant: true,
  })

  assert.equal(
    JSON.parse(requestOptions.body).application_assistant,
    true
  )
})

test('passes the selected recommendation ID into the consultation workflow', () => {
  let storedKey
  let storedValue
  globalThis.sessionStorage = {
    setItem: (key, value) => {
      storedKey = key
      storedValue = value
    },
  }
  globalThis.window = { location: { href: '' } }

  chooseRecommendedLawyer({
    id: 12,
    name: 'Listed Lawyer',
    specialization: 'Property Law',
  })

  assert.equal(storedKey, 'selectedLawyer')
  assert.equal(JSON.parse(storedValue).id, 12)
  assert.equal(JSON.parse(storedValue).source, 'recommendation')
  assert.equal(globalThis.window.location.href, '/consultation.html')
})
