import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'

import { classifyUserIntent } from '../src/user/userIntentClassification.js'

const originalFetch = globalThis.fetch

afterEach(() => {
  globalThis.fetch = originalFetch
})

test('posts a request to the public intent endpoint without requiring a token', async () => {
  let requestUrl
  let requestOptions
  globalThis.fetch = async (url, options) => {
    requestUrl = url
    requestOptions = options
    return {
      ok: true,
      json: async () => ({
        intent: 'Lawyer Search',
        is_uncertain: false,
        model_type: 'TF-IDF + Logistic Regression',
        training_data_notice: 'Experimental seed model.',
      }),
    }
  }

  const result = await classifyUserIntent('Find a lawyer near me.')

  assert.match(requestUrl, /\/api\/v1\/legal-query\/intent$/)
  assert.equal(requestOptions.method, 'POST')
  assert.deepEqual(JSON.parse(requestOptions.body), {
    utterance: 'Find a lawyer near me.',
    language: 'English',
  })
  assert.equal('Authorization' in requestOptions.headers, false)
  assert.equal(result.intent, 'Lawyer Search')
})

test('reports intent endpoint errors to the caller', async () => {
  globalThis.fetch = async () => ({
    ok: false,
    json: async () => ({ detail: 'Intent model unavailable.' }),
  })

  await assert.rejects(
    classifyUserIntent('Find a lawyer.'),
    /Intent model unavailable\./
  )
})

test('sends the selected language to the intent endpoint', async () => {
  let requestOptions
  globalThis.fetch = async (_url, options) => {
    requestOptions = options
    return {
      ok: true,
      json: async () => ({
        intent: 'Legal Information',
        is_uncertain: true,
        model_type: 'TF-IDF + Logistic Regression',
        training_data_notice: 'Experimental seed model.',
      }),
    }
  }

  await classifyUserIntent('ನನ್ನ ಮನೆ ಮಾಲೀಕರ ಬಗ್ಗೆ ಏನು ಮಾಡಲಿ?', {
    language: 'Kannada',
  })

  assert.deepEqual(JSON.parse(requestOptions.body), {
    utterance: 'ನನ್ನ ಮನೆ ಮಾಲೀಕರ ಬಗ್ಗೆ ಏನು ಮಾಡಲಿ?',
    language: 'Kannada',
  })
})

test('rejects unsupported intent labels', async () => {
  globalThis.fetch = async () => ({
    ok: true,
    json: async () => ({
      intent: 'Unknown',
      is_uncertain: false,
      model_type: 'TF-IDF + Logistic Regression',
      training_data_notice: 'Experimental seed model.',
    }),
  })

  await assert.rejects(
    classifyUserIntent('A question.'),
    /invalid response/
  )
})
