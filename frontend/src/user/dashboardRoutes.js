const dashboardRoutes = {
  public_user: '/dashboard.html',
  lawyer: '/lawyer-dashboard.html',
  court: '/staff.html',
  court_staff: '/staff.html',
  admin: '/staff.html',
}
const dashboardPaths = new Set([
  '/dashboard.html',
  '/lawyer-dashboard.html',
  '/staff.html',
])

export function getDashboardRoute(role) {
  return dashboardRoutes[role] || null
}

export function getSessionDashboardRoute(storage) {
  const activeDashboard = storage.getItem('activeDashboard')
  if (activeDashboard === 'admin' && storage.getItem('adminToken')) {
    return '/staff.html'
  }
  if (activeDashboard === 'court' && storage.getItem('courtToken')) {
    return '/staff.html'
  }
  if (!storage.getItem('access_token')) return '/dashboard.html'
  return getDashboardRoute(storage.getItem('account_role')) || '/dashboard.html'
}

export function getDashboardRouteFromReferrer(referrer, origin) {
  if (!referrer || !origin) return null
  try {
    const previousPage = new URL(referrer)
    if (previousPage.origin === origin && dashboardPaths.has(previousPage.pathname)) {
      return previousPage.pathname
    }
  } catch {
    return null
  }
  return null
}
