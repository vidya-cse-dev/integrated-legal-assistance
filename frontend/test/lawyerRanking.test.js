import test from 'node:test'
import assert from 'node:assert/strict'

import { rankLawyerProfiles } from '../src/user/lawyerRanking.js'

test('uses the directory performance rank regardless of profile matching', () => {
  const ranked = rankLawyerProfiles([
    {
      id: 1,
      name: 'Earlier alphabetically',
      specialization: 'Family Law',
      location: 'Bengaluru',
      performance_rank: 2,
      performance_score: 72.5,
    },
    {
      id: 2,
      name: 'Top performer',
      specialization: 'Criminal Law',
      location: 'Mysuru',
      performance_rank: 1,
      performance_score: 81,
    },
  ])

  assert.equal(ranked[0].id, 2)
  assert.equal(ranked[0].rankingScore, 81)
  assert.equal(ranked[1].rankingScore, 72.5)
})
