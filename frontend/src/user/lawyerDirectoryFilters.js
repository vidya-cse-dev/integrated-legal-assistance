export const LAWYER_BUDGET_FILTERS = [
  { value: 'under-500', label: 'Under ₹500' },
  { value: '500-1000', label: '₹500–₹1,000' },
  { value: '1001-1500', label: '₹1,001–₹1,500' },
  { value: '1501-2000', label: '₹1,501–₹2,000' },
  { value: 'over-2000', label: 'Over ₹2,000' },
]

export const LAWYER_EXPERIENCE_FILTERS = [
  { value: 'under-5', label: 'Under 5 years' },
  { value: '5-10', label: '5–10 years' },
  { value: '11-15', label: '11–15 years' },
  { value: 'over-15', label: 'Over 15 years' },
]

function normalized(value) {
  return String(value || '').trim().toLocaleLowerCase()
}

function matchesBudget(fee, filter) {
  if (!filter) return true
  if (!Number.isFinite(fee)) return false
  switch (filter) {
    case 'under-500':
      return fee < 500
    case '500-1000':
      return fee >= 500 && fee <= 1000
    case '1001-1500':
      return fee > 1000 && fee <= 1500
    case '1501-2000':
      return fee > 1500 && fee <= 2000
    case 'over-2000':
      return fee > 2000
    default:
      return true
  }
}

function matchesExperience(years, filter) {
  if (!filter) return true
  if (!Number.isFinite(years)) return false
  switch (filter) {
    case 'under-5':
      return years < 5
    case '5-10':
      return years >= 5 && years <= 10
    case '11-15':
      return years >= 11 && years <= 15
    case 'over-15':
      return years > 15
    default:
      return true
  }
}

export function filterLawyerDirectory(lawyers, filters) {
  const search = normalized(filters.search)
  const language = normalized(filters.language)
  const availability = normalized(filters.availability)

  return lawyers.filter((lawyer) => {
    const searchMatches = !search || [
      lawyer.name,
      lawyer.specialization,
      lawyer.location,
    ].some((value) => normalized(value).includes(search))
    const specializationMatches = !filters.specialization ||
      lawyer.specialization === filters.specialization
    const cityMatches = !filters.city || lawyer.location === filters.city
    const languageMatches = !language || String(lawyer.languages || '')
      .split(/[,;/|]/)
      .some((value) => normalized(value) === language)
    const availabilityMatches = !availability ||
      normalized(lawyer.availability) === availability
    const fee = lawyer.consultation_fee == null
      ? Number.NaN
      : Number(lawyer.consultation_fee)
    const experience = lawyer.experience == null
      ? Number.NaN
      : Number(lawyer.experience)

    return searchMatches &&
      specializationMatches &&
      cityMatches &&
      languageMatches &&
      availabilityMatches &&
      matchesBudget(fee, filters.budget) &&
      matchesExperience(experience, filters.experience)
  })
}
