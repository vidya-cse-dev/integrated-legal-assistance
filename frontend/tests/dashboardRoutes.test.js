import assert from 'node:assert/strict'
import test from 'node:test'

import {
  getDashboardRoute,
  getDashboardRouteFromReferrer,
  getSessionDashboardRoute,
} from '../src/user/dashboardRoutes.js'

test('returns the correct home page for each account role', () => {
  assert.equal(getDashboardRoute('public_user'), '/dashboard.html')
  assert.equal(getDashboardRoute('lawyer'), '/lawyer-dashboard.html')
  assert.equal(getDashboardRoute('court_staff'), '/staff.html')
  assert.equal(getDashboardRoute('admin'), '/staff.html')
})

test('returns no dashboard route for unknown roles', () => {
  assert.equal(getDashboardRoute('unknown'), null)
})

test('returns the active court or admin workspace when its session is present', () => {
  const makeStorage = (values) => ({
    getItem: (key) => values[key] || null,
  })

  assert.equal(
    getSessionDashboardRoute(makeStorage({
      activeDashboard: 'court',
      courtToken: 'court-token',
    })),
    '/staff.html',
  )
  assert.equal(
    getSessionDashboardRoute(makeStorage({
      activeDashboard: 'admin',
      adminToken: 'admin-token',
    })),
    '/staff.html',
  )
})

test('does not use a stale role when no account token is present', () => {
  assert.equal(
    getSessionDashboardRoute({
      getItem: (key) => (key === 'account_role' ? 'lawyer' : null),
    }),
    '/dashboard.html',
  )
})

test('keeps the previous same-origin dashboard as the return destination', () => {
  const origin = 'http://127.0.0.1:5173'

  assert.equal(
    getDashboardRouteFromReferrer(`${origin}/lawyer-dashboard.html`, origin),
    '/lawyer-dashboard.html',
  )
  assert.equal(
    getDashboardRouteFromReferrer(`${origin}/staff.html`, origin),
    '/staff.html',
  )
  assert.equal(
    getDashboardRouteFromReferrer('https://example.com/dashboard.html', origin),
    null,
  )
  assert.equal(
    getDashboardRouteFromReferrer(`${origin}/legal-query.html`, origin),
    null,
  )
})
