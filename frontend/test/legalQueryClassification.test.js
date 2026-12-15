import test from 'node:test'
import assert from 'node:assert/strict'

import { categoryAfterPrediction } from '../src/user/legalQueryClassification.js'

test('uses the current prediction when a manual category belongs to an earlier question', () => {
  assert.equal(
    categoryAfterPrediction(
      'Criminal Law',
      { predicted_category: 'Property Law', is_uncertain: false },
      false,
    ),
    'Property Law',
  )
})

test('preserves a manual category for the current question', () => {
  assert.equal(
    categoryAfterPrediction(
      'Criminal Law',
      { predicted_category: 'Property Law', is_uncertain: false },
      true,
    ),
    'Criminal Law',
  )
})
