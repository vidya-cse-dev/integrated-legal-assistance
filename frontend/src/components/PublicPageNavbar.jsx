import { useEffect, useState } from 'react'
import PlatformNavbar from './PlatformNavbar'
import PreferenceControls from './PreferenceControls'
import { getAccessToken, getCurrentUser } from '../user/authUtils'
import { getDashboardRoute, getSessionDashboardRoute } from '../user/dashboardRoutes'

export default function PublicPageNavbar() {
  const [homeHref, setHomeHref] = useState(() => {
    if (!getAccessToken() && !sessionStorage.getItem('adminToken') &&
        !sessionStorage.getItem('courtToken')) {
      sessionStorage.removeItem('account_role')
    }
    return getSessionDashboardRoute(sessionStorage)
  })

  useEffect(() => {
    if (!getAccessToken() || sessionStorage.getItem('adminToken') ||
        sessionStorage.getItem('courtToken')) return undefined
    if (sessionStorage.getItem('account_role')) return undefined
    let active = true
    getCurrentUser().then((user) => {
      if (active && user) {
        setHomeHref(getDashboardRoute(user.role) || '/dashboard.html')
      }
    })
    return () => {
      active = false
    }
  }, [])

  return (
    <PlatformNavbar className="public-page-navbar" homeHref={homeHref}>
      <PreferenceControls />
    </PlatformNavbar>
  )
}
