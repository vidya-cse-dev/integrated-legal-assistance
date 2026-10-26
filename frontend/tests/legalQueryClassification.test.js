import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'

import {
  categoryAfterPrediction,
  classifyLegalQuestion,
} from '../src/user/legalQueryClassification.js'
import {
  chooseRecommendedLawyer,
  fetchLawyerRecommendations,
} from '../src/user/lawyerRecommendations.js'

const originalFetch = globalThis.fetch
const originalSessionStorage = globalThis.sessionStorage
const originalWindow = globalThis.window

afterEach(() => {
  globalThis.fetch = originalFetch
  globalThis.sessionStorage = originalSessionStorage
  globalThis.window = originalWindow
})

test('sends the question and bearer token to the classification API', async () => {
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
      }),
    }
  }

  const result = await classifyLegalQuestion('A landlord kept my deposit.')

  assert.match(requestUrl, /\/api\/v1\/legal-query\/classify$/)
  assert.equal(requestOptions.method, 'POST')
  assert.equal(requestOptions.headers.Authorization, 'Bearer test-token')
  assert.deepEqual(JSON.parse(requestOptions.body), {
    question: 'A landlord kept my deposit.',
  })
  assert.equal(result.predicted_category, 'Property Law')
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

test('uses the prediction by default and preserves a manual category correction', () => {
  const prediction = { predicted_category: 'Property Law' }

  assert.equal(
    categoryAfterPrediction('General', prediction, false),
    'Property Law'
  )
  assert.equal(
    categoryAfterPrediction('Family Law', prediction, true),
    'Family Law'
  )
})

test('fetches category-matched lawyer recommendations with authentication', async () => {
  let requestUrl
  let requestOptions
  globalThis.sessionStorage = { getItem: () => 'test-token' }
  globalThis.fetch = async (url, options) => {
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
            is_verified: null,
            is_available: null,
          },
        ],
        message: null,
      }),
    }
  }

  const result = await fetchLawyerRecommendations('Property Law')

  assert.match(requestUrl, /\/api\/v1\/lawyers\/recommendations\?category=Property\+Law$/)
  assert.equal(requestOptions.headers.Authorization, 'Bearer test-token')
  assert.equal(result.lawyers[0].id, 12)
})

test('reports recommendation API errors without fabricating lawyer data', async () => {
  globalThis.sessionStorage = { getItem: () => null }
  globalThis.fetch = async () => ({
    ok: true,
    json: async () => ({
      category: 'Property Law',
      lawyers: [],
      message: 'No lawyers specializing in Property Law are currently listed.',
    }),
  })

  const result = await fetchLawyerRecommendations('Property Law')
  assert.deepEqual(result.lawyers, [])

  globalThis.fetch = async () => ({
    ok: false,
    json: async () => ({ detail: 'Database unavailable.' }),
  })
  await assert.rejects(
    fetchLawyerRecommendations('Property Law'),
    /Database unavailable/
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
