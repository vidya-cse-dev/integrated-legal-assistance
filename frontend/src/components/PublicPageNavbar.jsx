import { useEffect, useState } from 'react'
import PlatformNavbar from './PlatformNavbar'
import PreferenceControls from './PreferenceControls'
import { getAccessToken, getCurrentUser } from '../user/authUtils'
import { getDashboardRoute } from '../user/dashboardRoutes'

export default function PublicPageNavbar() {
  const [homeHref, setHomeHref] = useState(() => {
    if (!getAccessToken()) {
      sessionStorage.removeItem('account_role')
      return '/dashboard.html'
    }
    return getDashboardRoute(sessionStorage.getItem('account_role')) || '/dashboard.html'
  })

  useEffect(() => {
    if (!getAccessToken()) return undefined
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
