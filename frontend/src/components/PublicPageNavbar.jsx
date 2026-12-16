import { useEffect, useState } from 'react'
import PlatformNavbar from './PlatformNavbar'
import PreferenceControls from './PreferenceControls'
import { getAccessToken, getCurrentUser } from '../user/authUtils.js'
import { getAuthItem, removeAuthItem } from '../authStorage.js'
import {
  getDashboardRoute,
  getDashboardRouteFromReferrer,
  getSessionDashboardRoute,
} from '../user/dashboardRoutes'

export default function PublicPageNavbar() {
  const [homeHref, setHomeHref] = useState(() => {
    const previousDashboard = getDashboardRouteFromReferrer(
      document.referrer,
      window.location.origin,
    )
    if (previousDashboard) return previousDashboard
    if (!getAccessToken() && !getAuthItem('adminToken') &&
        !getAuthItem('courtToken')) {
      removeAuthItem('account_role')
    }
    return getSessionDashboardRoute({ getItem: getAuthItem })
  })

  useEffect(() => {
    if (getDashboardRouteFromReferrer(document.referrer, window.location.origin)) {
      return undefined
    }
    if (!getAccessToken() || getAuthItem('adminToken') ||
        getAuthItem('courtToken')) return undefined
    if (getAuthItem('account_role')) return undefined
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
