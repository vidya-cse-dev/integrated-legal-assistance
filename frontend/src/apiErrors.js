export async function readApiResponse(response) {
  try {
    return await response.json()
  } catch {
    return null
  }
}

export function apiErrorMessage(error, fallback) {
  if (error instanceof TypeError) {
    return 'Cannot reach the NyayaMarga API. Check that the backend is running and VITE_API_BASE_URL is correct.'
  }
  return error instanceof Error ? error.message : fallback
}
