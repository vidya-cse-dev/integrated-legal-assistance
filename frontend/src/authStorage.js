function removeFromStorage(storage, key) {
  if (typeof storage?.removeItem === 'function') {
    storage.removeItem(key)
  }
}

export function getAuthItem(key) {
  const persistentStorage = globalThis.localStorage
  const sessionStorage = globalThis.sessionStorage
  const persistentValue = persistentStorage?.getItem(key)
  if (persistentValue !== null && persistentValue !== undefined) {
    removeFromStorage(sessionStorage, key)
    return persistentValue
  }

  const sessionValue = sessionStorage?.getItem(key)
  if (sessionValue !== null && sessionValue !== undefined) {
    if (persistentStorage) {
      persistentStorage.setItem(key, sessionValue)
      removeFromStorage(sessionStorage, key)
    }
  }
  return sessionValue
}

export function setAuthItem(key, value) {
  const persistentStorage = globalThis.localStorage
  if (!persistentStorage) {
    throw new Error('Persistent browser storage is unavailable.')
  }
  persistentStorage.setItem(key, value)
  removeFromStorage(globalThis.sessionStorage, key)
}

export function removeAuthItem(key) {
  removeFromStorage(globalThis.localStorage, key)
  removeFromStorage(globalThis.sessionStorage, key)
}
