const configuredApiBase = import.meta.env?.VITE_API_BASE_URL

export const API_BASE = typeof configuredApiBase === 'string'
  ? configuredApiBase.replace(/\/+$/, '')
  : ''
