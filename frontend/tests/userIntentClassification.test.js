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

test('rejects unsupported intent labels', async () => {
  globalThis.fetch = async () => ({
    ok: true,
    json: async () => ({
      intent: 'Unknown',
      model_type: 'TF-IDF + Logistic Regression',
      training_data_notice: 'Experimental seed model.',
    }),
  })

  await assert.rejects(
    classifyUserIntent('A question.'),
    /invalid response/
  )
})
