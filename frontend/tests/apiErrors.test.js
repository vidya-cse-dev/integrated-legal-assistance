import assert from 'node:assert/strict'
import test from 'node:test'

import { apiErrorMessage, readApiResponse } from '../src/apiErrors.js'

test('reads valid API JSON responses', async () => {
  const response = new Response(JSON.stringify({ detail: 'Invalid credentials.' }))

  assert.deepEqual(await readApiResponse(response), {
    detail: 'Invalid credentials.',
  })
})

test('returns null for a non-JSON API error response', async () => {
  const response = new Response('Service unavailable', {
    headers: { 'Content-Type': 'text/plain' },
  })

  assert.equal(await readApiResponse(response), null)
})

test('reports an unavailable backend clearly', () => {
  assert.match(
    apiErrorMessage(new TypeError('Failed to fetch'), 'Request failed.'),
    /Cannot reach the NyayaMarga API/,
  )
})

test('preserves useful API errors and uses a fallback otherwise', () => {
  assert.equal(apiErrorMessage(new Error('Invalid credentials.'), 'Sign in failed.'), 'Invalid credentials.')
  assert.equal(apiErrorMessage(null, 'Sign in failed.'), 'Sign in failed.')
})
