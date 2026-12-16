export function rankLawyerProfiles(lawyers) {
  return [...lawyers].sort((first, second) =>
    Number(first.performance_rank || Number.MAX_SAFE_INTEGER)
      - Number(second.performance_rank || Number.MAX_SAFE_INTEGER)
    || String(first.name || '').localeCompare(String(second.name || '')),
  ).map((lawyer) => ({
    ...lawyer,
    rankingScore: Number(lawyer.performance_score) || 0,
  }))
}
