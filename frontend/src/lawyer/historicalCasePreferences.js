export const HISTORICAL_CASE_STATUSES = [
  'pending',
  'ongoing',
  'closed',
  'unverified',
]

export function readHistoricalCasePreferences(storage, key) {
  const saved = storage.getItem(key)
  if (!saved) {
    return { hiddenCaseNumbers: [], statusByCaseNumber: {} }
  }

  const parsed = JSON.parse(saved)
  if (
    !parsed ||
    !Array.isArray(parsed.hiddenCaseNumbers) ||
    !parsed.statusByCaseNumber ||
    typeof parsed.statusByCaseNumber !== 'object' ||
    Array.isArray(parsed.statusByCaseNumber)
  ) {
    throw new TypeError('Saved historical case preferences are invalid.')
  }

  const statusByCaseNumber = {}
  for (const [caseNumber, status] of Object.entries(parsed.statusByCaseNumber)) {
    if (!HISTORICAL_CASE_STATUSES.includes(status)) {
      throw new TypeError('Saved historical case preferences contain an invalid status.')
    }
    statusByCaseNumber[caseNumber] = status
  }

  return {
    hiddenCaseNumbers: parsed.hiddenCaseNumbers.filter(
      caseNumber => typeof caseNumber === 'string'
    ),
    statusByCaseNumber,
  }
}

export function writeHistoricalCasePreferences(storage, key, preferences) {
  storage.setItem(key, JSON.stringify(preferences))
}
