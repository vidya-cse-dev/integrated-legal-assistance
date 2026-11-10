import assert from 'node:assert/strict'
import test from 'node:test'

import { filterLawyerDirectory } from '../src/user/lawyerDirectoryFilters.js'

const profiles = [
  {
    name: 'Ananya Rao',
    specialization: 'Criminal Law',
    location: 'Bengaluru',
    consultation_fee: 500,
    experience: 2,
    languages: 'Kannada, English, Hindi',
    availability: 'Available',
  },
  {
    name: 'Kiran Kumar',
    specialization: 'Family Law',
    location: 'Mysuru',
    consultation_fee: 750,
    experience: 9,
    languages: 'Kannada, English',
    availability: 'Accepting Requests',
  },
  {
    name: 'Pooja Joshi',
    specialization: 'Property Law',
    location: 'Hubballi',
    consultation_fee: 1000,
    experience: 16,
    languages: 'Kannada, English, Hindi',
    availability: 'Limited Slots',
  },
  {
    name: 'Siddharth Kulkarni',
    specialization: 'Cyber Law',
    location: 'Mangaluru',
    consultation_fee: 1250,
    experience: 4,
    languages: 'Kannada, English, Tulu',
    availability: 'Accepting Requests',
  },
  {
    name: 'Deepa Iyer',
    specialization: 'Consumer Law',
    location: 'Belagavi',
    consultation_fee: 2250,
    experience: 11,
    languages: 'Kannada, English, Marathi',
    availability: 'Limited Slots',
  },
]

test('directory returns all source profiles when no filters are selected', () => {
  assert.equal(filterLawyerDirectory(profiles, {}).length, 5)
})

test('directory filters search, specialization and city', () => {
  assert.deepEqual(
    filterLawyerDirectory(profiles, {
      search: 'ANANYA',
      specialization: 'Criminal Law',
      city: 'Bengaluru',
    }).map((lawyer) => lawyer.name),
    ['Ananya Rao'],
  )
})

test('directory filters consultation budget ranges and experience', () => {
  assert.deepEqual(
    filterLawyerDirectory(profiles, { budget: '500-1000' })
      .map((lawyer) => lawyer.name),
    ['Ananya Rao', 'Kiran Kumar', 'Pooja Joshi'],
  )
  assert.deepEqual(
    filterLawyerDirectory(profiles, { experience: 'over-15' })
      .map((lawyer) => lawyer.name),
    ['Pooja Joshi'],
  )
})

test('directory filters languages and availability and clear filters restore all', () => {
  assert.deepEqual(
    filterLawyerDirectory(profiles, {
      language: 'tulu',
      availability: 'Accepting Requests',
    }).map((lawyer) => lawyer.name),
    ['Siddharth Kulkarni'],
  )
  assert.equal(filterLawyerDirectory(profiles, {}).length, profiles.length)
})
