import assert from 'node:assert/strict'
import test from 'node:test'

import {
  HISTORICAL_CASE_STATUSES,
  readHistoricalCasePreferences,
  writeHistoricalCasePreferences,
} from '../src/lawyer/historicalCasePreferences.js'
import { getAccountScopedStorageKey } from '../src/user/legalChatHistory.js'

function createStorage() {
  const values = new Map()
  return {
    getItem: key => values.get(key) ?? null,
    setItem: (key, value) => values.set(key, String(value)),
  }
}

function createToken(sub, accountSource = 'auth_users') {
  const payload = globalThis.btoa(JSON.stringify({ sub, account_source: accountSource }))
  return `header.${payload}.signature`
}

test('creates account-scoped keys for lawyer preferences', () => {
  const key = getAccountScopedStorageKey(
    createToken('lawyer-1'),
    'nyayamarga:lawyer-historical-cases:v1'
  )

  assert.equal(key, 'nyayamarga:lawyer-historical-cases:v1:auth_users:lawyer-1')
  assert.notEqual(
    getAccountScopedStorageKey(createToken('lawyer-2'), 'nyayamarga:lawyer-historical-cases:v1'),
    key
  )
  assert.equal(getAccountScopedStorageKey(null, 'lawyer-cases'), null)
})

test('persists hidden examples and personal status choices', () => {
  const storage = createStorage()
  const preferences = {
    hiddenCaseNumbers: ['CC0007'],
    statusByCaseNumber: { CC0020: 'ongoing' },
  }

  writeHistoricalCasePreferences(storage, 'lawyer-cases', preferences)

  assert.deepEqual(
    readHistoricalCasePreferences(storage, 'lawyer-cases'),
    preferences
  )
  assert.deepEqual(HISTORICAL_CASE_STATUSES, [
    'pending',
    'ongoing',
    'closed',
    'unverified',
  ])
})

test('rejects malformed or unsupported saved preferences', () => {
  const storage = createStorage()
  storage.setItem('lawyer-cases', '{"hiddenCaseNumbers":[],"statusByCaseNumber":{"CC0007":"disposed"}}')

  assert.throws(
    () => readHistoricalCasePreferences(storage, 'lawyer-cases'),
    /invalid status/
  )

  storage.setItem('lawyer-cases', 'not-json')
  assert.throws(
    () => readHistoricalCasePreferences(storage, 'lawyer-cases'),
    SyntaxError
  )
})
