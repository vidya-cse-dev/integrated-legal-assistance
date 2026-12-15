import test from 'node:test'
import assert from 'node:assert/strict'

import { countOngoingCases } from '../src/user/dashboardStats.js'

test('counts ongoing court cases and accepted consultations', () => {
  assert.equal(countOngoingCases([
    { status: 'ongoing' },
    { status: 'in_progress' },
    { status: 'pending' },
    { status: 'closed' },
  ], [
    { status: 'Accepted' },
    { status: 'Pending' },
    { status: 'Completed' },
    { status: 'Rejected' },
  ]), 3)
})

test('handles missing or malformed case lists', () => {
  assert.equal(countOngoingCases(null, null), 0)
  assert.equal(countOngoingCases({ cases: [] }, { consultations: [] }), 0)
})
