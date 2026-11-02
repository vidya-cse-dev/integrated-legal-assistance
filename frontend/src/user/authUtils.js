
const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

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
      return null
    }

    return await response.json()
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
  window.location.replace('/auth.html')
}
