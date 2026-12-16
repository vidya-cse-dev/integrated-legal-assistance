import assert from 'node:assert/strict'
import { test } from 'node:test'

import {
  getAccountScopedStorageKey,
  getLegalChatStorageKey,
  readLegalChatHistory,
  writeLegalChatHistory,
} from '../src/user/legalChatHistory.js'

function createStorage() {
  const values = new Map()
  return {
    getItem: key => values.get(key) || null,
    setItem: (key, value) => values.set(key, value),
    removeItem: key => values.delete(key),
  }
}

function createToken(sub, accountSource = 'users') {
  const payload = globalThis.btoa(JSON.stringify({
    sub: String(sub),
    account_source: accountSource,
  }))
  return `header.${payload}.signature`
}

test('uses separate conversation keys for guests and authenticated users', () => {
  const guestKey = getLegalChatStorageKey(null)
  const firstUserKey = getLegalChatStorageKey(createToken(1))
  const secondUserKey = getLegalChatStorageKey(createToken(2))
  const separateAccountKey = getLegalChatStorageKey(
    createToken(1, 'auth_users')
  )

  assert.notEqual(guestKey, firstUserKey)
  assert.notEqual(firstUserKey, secondUserKey)
  assert.notEqual(firstUserKey, separateAccountKey)
})

test('builds a namespaced account key from authenticated token claims', () => {
  assert.equal(
    getAccountScopedStorageKey(createToken(42), 'preferences'),
    'preferences:users:42'
  )
})

test('round-trips chat messages without persisting lawyer profiles', () => {
  const storage = createStorage()
  const key = getLegalChatStorageKey(null)
  const welcome = { sender: 'assistant', textKey: 'chat.welcome' }
  const messages = [
    { sender: 'user', text: 'How do I find a lawyer?' },
    {
      sender: 'assistant',
      text: '[Find a Lawyer](/lawyers.html)',
      lawyers: [{ id: 8, name: 'Private profile' }],
      recommendationMessage: 'Loaded',
    },
  ]

  writeLegalChatHistory(storage, key, messages)
  const restored = readLegalChatHistory(storage, key, welcome)

  assert.equal(restored.failed, false)
  assert.deepEqual(
    restored.messages.map(message => ({
      sender: message.sender,
      text: message.text,
    })),
    messages.map(message => ({ sender: message.sender, text: message.text }))
  )
  assert.equal('lawyers' in restored.messages[1], false)
})

test('reports malformed stored history instead of silently accepting it', () => {
  const storage = createStorage()
  const key = getLegalChatStorageKey(null)
  const welcome = { sender: 'assistant', textKey: 'chat.welcome' }
  storage.setItem(key, '{invalid')

  const restored = readLegalChatHistory(storage, key, welcome)

  assert.deepEqual(restored.messages, [welcome])
  assert.equal(restored.failed, true)
})
