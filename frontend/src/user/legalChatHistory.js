const STORAGE_PREFIX = 'nyayamarga:legal-chat:v1'

const DOCUMENT_FIELDS = [
  'document_id',
  'document_title',
  'act_name',
  'section_reference',
  'source_url',
  'source_verified',
  'document_type',
  'excerpt',
]

function decodeTokenIdentity(token) {
  if (!token) return null

  try {
    const encodedPayload = token.split('.')[1]
    if (!encodedPayload) return null
    const base64 = encodedPayload.replace(/-/g, '+').replace(/_/g, '/')
    const payload = JSON.parse(
      atob(base64.padEnd(Math.ceil(base64.length / 4) * 4, '='))
    )
    if (typeof payload.sub !== 'string' || !payload.sub) return null
    return `${payload.account_source || 'users'}:${payload.sub}`
  } catch {
    return null
  }
}

export function getAccountScopedStorageKey(token, namespace) {
  const identity = decodeTokenIdentity(token)
  if (!identity || !namespace) return null
  return `${namespace}:${identity}`
}

export function getLegalChatStorageKey(token, sessionStorage) {
  const accountKey = getAccountScopedStorageKey(token, `${STORAGE_PREFIX}:user`)
  if (accountKey) return accountKey
  if (!token) return `${STORAGE_PREFIX}:guest`

  let sessionId
  try {
    sessionId = sessionStorage?.getItem(`${STORAGE_PREFIX}:session`)
    if (!sessionId) {
      sessionId = globalThis.crypto?.randomUUID?.() ||
        `${Date.now()}-${Math.random().toString(36).slice(2)}`
      sessionStorage?.setItem(`${STORAGE_PREFIX}:session`, sessionId)
    }
  } catch {
    sessionId = `${Date.now()}-${Math.random().toString(36).slice(2)}`
  }
  return `${STORAGE_PREFIX}:session:${sessionId}`
}

function sanitizeMessage(message) {
  if (
    !message ||
    !['user', 'assistant'].includes(message.sender) ||
    typeof message.text !== 'string' ||
    message.isError
  ) {
    return null
  }

  const sanitized = { sender: message.sender, text: message.text }
  if (typeof message.textKey === 'string') sanitized.textKey = message.textKey
  if (typeof message.retrievalStatus === 'string') {
    sanitized.retrievalStatus = message.retrievalStatus
  }
  if (Array.isArray(message.documents)) {
    sanitized.documents = message.documents.map((document) => {
      const safeDocument = {}
      for (const field of DOCUMENT_FIELDS) {
        if (document && Object.hasOwn(document, field)) {
          safeDocument[field] = document[field]
        }
      }
      return safeDocument
    })
  }
  return sanitized
}

export function readLegalChatHistory(storage, storageKey, welcomeMessage) {
  try {
    const stored = storage.getItem(storageKey)
    if (!stored) return { messages: [welcomeMessage], failed: false }
    const parsed = JSON.parse(stored)
    if (!Array.isArray(parsed)) throw new TypeError('Invalid chat history.')
    const messages = parsed.map(sanitizeMessage).filter(Boolean)
    return {
      messages: messages.length ? messages : [welcomeMessage],
      failed: false,
    }
  } catch {
    return { messages: [welcomeMessage], failed: true }
  }
}

export function writeLegalChatHistory(storage, storageKey, messages) {
  const sanitized = messages.map(sanitizeMessage).filter(Boolean)
  storage.setItem(storageKey, JSON.stringify(sanitized))
}
