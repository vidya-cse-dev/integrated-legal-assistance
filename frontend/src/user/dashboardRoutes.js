const dashboardRoutes = {
  public_user: '/dashboard.html',
  lawyer: '/lawyer-dashboard.html',
  court: '/staff.html',
  court_staff: '/staff.html',
  admin: '/staff.html',
}

export function getDashboardRoute(role) {
  return dashboardRoutes[role] || null
}
