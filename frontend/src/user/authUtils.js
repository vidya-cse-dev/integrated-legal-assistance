
import { API_BASE } from './apiBase.js'
import { getAuthItem, removeAuthItem, setAuthItem } from '../authStorage.js'

export function getAccessToken() {
  return getAuthItem('access_token')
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
      removeAuthItem('access_token')
      removeAuthItem('account_role')
      return null
    }

    const user = await response.json()
    if (user?.role) setAuthItem('account_role', user.role)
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
  removeAuthItem('access_token')
  removeAuthItem('account_role')
  removeAuthItem('activeDashboard')
  removeAuthItem('adminToken')
  removeAuthItem('courtToken')
  window.location.replace('/auth.html')
}
