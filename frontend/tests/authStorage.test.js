import assert from 'node:assert/strict'
import { afterEach, beforeEach, test } from 'node:test'

import {
  getAuthItem,
  removeAuthItem,
  setAuthItem,
} from '../src/authStorage.js'
import { logout } from '../src/user/authUtils.js'

function createStorage(initialValues = {}) {
  const values = new Map(Object.entries(initialValues))
  return {
    getItem: key => values.has(key) ? values.get(key) : null,
    setItem: (key, value) => values.set(key, String(value)),
    removeItem: key => values.delete(key),
  }
}

const originalLocalStorage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
const originalSessionStorage = Object.getOwnPropertyDescriptor(globalThis, 'sessionStorage')
const originalWindow = Object.getOwnPropertyDescriptor(globalThis, 'window')
let redirectedTo

beforeEach(() => {
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    writable: true,
    value: createStorage(),
  })
  Object.defineProperty(globalThis, 'sessionStorage', {
    configurable: true,
    writable: true,
    value: createStorage(),
  })
  redirectedTo = null
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { location: { replace: path => { redirectedTo = path } } },
  })
})

afterEach(() => {
  if (originalLocalStorage) {
    Object.defineProperty(globalThis, 'localStorage', originalLocalStorage)
  } else {
    delete globalThis.localStorage
  }
  if (originalSessionStorage) {
    Object.defineProperty(globalThis, 'sessionStorage', originalSessionStorage)
  } else {
    delete globalThis.sessionStorage
  }
  if (originalWindow) {
    Object.defineProperty(globalThis, 'window', originalWindow)
  } else {
    delete globalThis.window
  }
})

test('migrates existing session auth values to persistent storage', () => {
  globalThis.sessionStorage = createStorage({ access_token: 'legacy-token' })

  assert.equal(getAuthItem('access_token'), 'legacy-token')
  assert.equal(globalThis.localStorage.getItem('access_token'), 'legacy-token')
  assert.equal(globalThis.sessionStorage.getItem('access_token'), null)
})

test('prefers persistent values and removes stale session copies', () => {
  globalThis.localStorage = createStorage({ access_token: 'persistent-token' })
  globalThis.sessionStorage = createStorage({ access_token: 'stale-token' })

  assert.equal(getAuthItem('access_token'), 'persistent-token')
  assert.equal(globalThis.sessionStorage.getItem('access_token'), null)
})

test('writes and removes auth values across both storage locations', () => {
  globalThis.sessionStorage.setItem('courtToken', 'legacy-token')

  setAuthItem('courtToken', 'new-token')
  assert.equal(globalThis.localStorage.getItem('courtToken'), 'new-token')
  assert.equal(globalThis.sessionStorage.getItem('courtToken'), null)

  globalThis.sessionStorage.setItem('courtToken', 'legacy-token')
  removeAuthItem('courtToken')
  assert.equal(globalThis.localStorage.getItem('courtToken'), null)
  assert.equal(globalThis.sessionStorage.getItem('courtToken'), null)
})

test('sign-out clears every role token from persistent and legacy storage', () => {
  const authKeys = [
    'access_token',
    'account_role',
    'activeDashboard',
    'adminToken',
    'courtToken',
  ]
  for (const key of authKeys) {
    globalThis.localStorage.setItem(key, 'persistent-value')
    globalThis.sessionStorage.setItem(key, 'legacy-value')
  }

  logout()

  for (const key of authKeys) {
    assert.equal(globalThis.localStorage.getItem(key), null)
    assert.equal(globalThis.sessionStorage.getItem(key), null)
  }
  assert.equal(redirectedTo, '/auth.html')
})
