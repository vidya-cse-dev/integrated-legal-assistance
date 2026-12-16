import { useEffect, useState } from 'react'
import { getAccessToken } from '../user/authUtils.js'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

export default function useConsultationRequests() {
  const [requests, setRequests] = useState([])
  const [loading, setLoading] = useState(true)
  const [updatingId, setUpdatingId] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    async function loadRequests() {
      try {
        const response = await fetch(`${API_BASE}/api/v1/lawyer/consultations`, {
          headers: { Authorization: `Bearer ${getAccessToken()}` },
        })
        const body = await response.json().catch(() => null)
        if (!response.ok) {
          throw new Error(body?.detail || 'Unable to load consultation requests.')
        }
        if (active) {
          setRequests(body.consultations || [])
          setError('')
        }
      } catch (failure) {
        if (active) setError(failure.message)
      } finally {
        if (active) setLoading(false)
      }
    }

    loadRequests()
    const intervalId = window.setInterval(loadRequests, 15000)
    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [])

  async function updateStatus(requestId, status) {
    setUpdatingId(requestId)
    setError('')
    try {
      const response = await fetch(`${API_BASE}/api/v1/lawyer/consultations/${requestId}`, {
        method: 'PATCH',
        headers: {
          Authorization: `Bearer ${getAccessToken()}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ status }),
      })
      const result = await response.json().catch(() => null)
      if (!response.ok) {
        throw new Error(result?.detail || 'Unable to update this consultation.')
      }
      setRequests((previous) => previous.map((request) => (
        request.id === requestId ? { ...request, status: result.status } : request
      )))
      return true
    } catch (failure) {
      setError(failure.message)
      return false
    } finally {
      setUpdatingId(null)
    }
  }

  return { requests, loading, updatingId, error, updateStatus }
}