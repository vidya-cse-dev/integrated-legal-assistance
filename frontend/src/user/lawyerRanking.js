function normalized(value) {
  return String(value || '').trim().toLocaleLowerCase()
}

export function rankLawyerProfiles(lawyers, { specialization = '', location = '' } = {}) {
  const requestedSpecialization = normalized(specialization)
  const requestedLocation = normalized(location)
  if (!requestedSpecialization && !requestedLocation) return []

  const specializationWeight = requestedSpecialization && requestedLocation ? 70 : 100
  const locationWeight = requestedSpecialization && requestedLocation ? 30 : 100

  return lawyers
    .map(lawyer => {
      const reasons = []
      let score = 0
      if (requestedSpecialization) {
        if (normalized(lawyer.specialization) === requestedSpecialization) {
          score += specializationWeight
          reasons.push('Specialization match')
        } else {
          reasons.push('Specialization does not match')
        }
      }
      if (requestedLocation) {
        if (normalized(lawyer.location) === requestedLocation) {
          score += locationWeight
          reasons.push('Location match')
        } else {
          reasons.push('Location does not match')
        }
      }
      return {
        ...lawyer,
        rankingScore: score,
        rankingReasons: reasons,
      }
    })
    .sort((first, second) =>
      second.rankingScore - first.rankingScore ||
      String(first.name || '').localeCompare(String(second.name || '')),
    )
}
