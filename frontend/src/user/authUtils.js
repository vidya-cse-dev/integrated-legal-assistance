
import { API_BASE } from './apiBase.js'

export function getAccessToken() {
  return sessionStorage.getItem('access_token')
}

export async function getCurrentUser() {
  const token = getAccessToken()

  if (!token) {
    return null
  }

  try {
    const response = await fetch(`${API_BASE}/api/v1/auth/me`, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    })

    if (!response.ok) {
      sessionStorage.removeItem('access_token')
      sessionStorage.removeItem('account_role')
      return null
    }

    const user = await response.json()
    if (user?.role) sessionStorage.setItem('account_role', user.role)
    return user
  } catch (error) {
    console.error('Could not verify the current user:', error)
    return null
  }
}

export async function requireAuth(allowedRoles = []) {
  const user = await getCurrentUser()

  if (!user) {
    window.location.replace('/auth.html')
    return null
  }

  if (allowedRoles.length && !allowedRoles.includes(user.role)) {
    window.location.replace('/unauthorized.html')
    return null
  }

  return user
}

export function logout() {
  sessionStorage.removeItem('access_token')
  sessionStorage.removeItem('account_role')
  window.location.replace('/auth.html')
}
