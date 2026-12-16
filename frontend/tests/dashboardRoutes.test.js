import assert from 'node:assert/strict'
import test from 'node:test'

import { getDashboardRoute } from '../src/user/dashboardRoutes.js'

test('returns the correct home page for each account role', () => {
  assert.equal(getDashboardRoute('public_user'), '/dashboard.html')
  assert.equal(getDashboardRoute('lawyer'), '/lawyer-dashboard.html')
  assert.equal(getDashboardRoute('court_staff'), '/staff.html')
  assert.equal(getDashboardRoute('admin'), '/staff.html')
})

test('returns no dashboard route for unknown roles', () => {
  assert.equal(getDashboardRoute('unknown'), null)
})
