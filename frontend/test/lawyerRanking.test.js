import test from 'node:test'
import assert from 'node:assert/strict'

import { rankLawyerProfiles } from '../src/user/lawyerRanking.js'

test('ranks specialization and location matches first', () => {
  const ranked = rankLawyerProfiles([
    { id: 1, name: 'Other', specialization: 'Criminal Law', location: 'Mysuru' },
    { id: 2, name: 'Best', specialization: 'Family Law', location: 'Bengaluru' },
    { id: 3, name: 'Specialization only', specialization: 'Family Law', location: 'Mysuru' },
  ], {
    specialization: 'Family Law',
    location: 'Bengaluru',
  })

  assert.equal(ranked[0].id, 2)
  assert.equal(ranked[0].rankingScore, 100)
  assert.equal(ranked[1].rankingScore, 70)
})

test('requires a specialization or location filter', () => {
  assert.deepEqual(rankLawyerProfiles([{ id: 1 }]), [])
})
