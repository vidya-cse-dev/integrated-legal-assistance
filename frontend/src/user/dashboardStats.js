export function countOngoingCases(cases, consultations) {
  const ongoingCourtCases = Array.isArray(cases)
    ? cases.filter(caseItem =>
        ['ongoing', 'in_progress'].includes(
          String(caseItem?.status || '').trim().toLowerCase(),
        ),
      ).length
    : 0
  const acceptedConsultations = Array.isArray(consultations)
    ? consultations.filter(consultation =>
        String(consultation?.status || '').trim().toLowerCase() === 'accepted',
      ).length
    : 0
  return ongoingCourtCases + acceptedConsultations
}
