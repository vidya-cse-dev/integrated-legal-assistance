
import { useEffect, useState } from 'react'
import CaseRequests from './CaseRequests'
import MyCases from './MyCases'
import Consultations from './Consultations'
import LawyerProfile from './LawyerProfile'
import AICaseAnalysis from './AICaseAnalysis'
import LawyerAnalytics from './LawyerAnalytics'
import PlatformNavbar from '../../components/PlatformNavbar'
import { logout, requireAuth } from '../../user/authUtils'
import '../LawyerDashboard.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

function LawyerDashboard() {
  const [activePage, setActivePage] = useState('dashboard')
  const [pendingRequests, setPendingRequests] = useState([])
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [user, setUser] = useState(null)
  const [notificationError, setNotificationError] = useState('')

  useEffect(() => {
    let active = true
    async function refreshRequests() {
      const token = sessionStorage.getItem('access_token')
      if (!token) {
        window.location.replace('/auth.html')
        return
      }
      try {
        const response = await fetch(`${API_BASE}/api/v1/lawyer/consultations`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        const body = await response.json().catch(() => null)
        if (response.status === 401) {
          logout()
          return
        }
        if (!response.ok) {
          throw new Error(body?.detail || 'Unable to load notifications.')
        }
        if (active) {
          setPendingRequests(
            (body.consultations || []).filter((request) => request.status === 'Pending')
          )
          setNotificationError('')
        }
      } catch (failure) {
        if (active) setNotificationError(failure.message)
      }
    }

    async function initialize() {
      const currentUser = await requireAuth(['lawyer'])
      if (!active || !currentUser) return
      setUser(currentUser)
      await refreshRequests()
    }

    initialize()
    const intervalId = window.setInterval(refreshRequests, 15000)
    return () => {
      active = false
      window.clearInterval(intervalId)
    }
  }, [])

  const name = user?.full_name || user?.name || 'Lawyer'
  const firstName = name.split(' ')[0]

  const pages = {
    requests: <CaseRequests />,
    cases: <MyCases />,
    consultations: <Consultations />,
    profile: <LawyerProfile />,
    aiAnalysis: <AICaseAnalysis />,
  }

  return (
    <div className="lawyer-app">
      <PlatformNavbar
        className="lawyer-navbar"
        leadingAction={activePage !== 'dashboard' && (
          <button
            type="button"
            className="lawyer-navbar-home"
            onClick={() => setActivePage('dashboard')}
          >
            Home
          </button>
        )}
      >
        <div className="lawyer-navbar-controls">
          <div className="lawyer-notification-wrap">
            <button
              type="button"
              className="lawyer-navbar-icon"
              aria-label="Notifications"
              aria-expanded={notificationsOpen}
              onClick={() => {
                setNotificationsOpen((open) => !open)
                setProfileOpen(false)
              }}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" />
              </svg>
              {pendingRequests.length > 0 && (
                <span className="lawyer-notification-badge">
                  {pendingRequests.length > 99 ? '99+' : pendingRequests.length}
                </span>
              )}
            </button>
            {notificationsOpen && (
              <section className="lawyer-notification-popover" aria-label="Notifications">
                <h2>Notifications</h2>
                {notificationError ? (
                  <p className="lawyer-notification-error" role="alert">{notificationError}</p>
                ) : pendingRequests.length === 0 ? (
                  <p className="lawyer-notification-empty">You have no new consultation requests.</p>
                ) : (
                  <>
                    <p>{pendingRequests.length} consultation {pendingRequests.length === 1 ? 'request needs' : 'requests need'} your attention.</p>
                    <ul>
                      {pendingRequests.slice(0, 5).map((request) => (
                        <li key={request.id}>
                          <strong>New client request</strong>
                          <span>Request #{request.id}</span>
                        </li>
                      ))}
                    </ul>
                    <button
                      type="button"
                      className="lawyer-notification-link"
                      onClick={() => {
                        setNotificationsOpen(false)
                        setActivePage('requests')
                      }}
                    >
                      View requests
                    </button>
                  </>
                )}
              </section>
            )}
          </div>
          <div className="lawyer-profile-wrap">
            <button
              type="button"
              className="lawyer-profile-trigger"
              aria-label="Open profile menu"
              aria-expanded={profileOpen}
              onClick={() => {
                setProfileOpen((open) => !open)
                setNotificationsOpen(false)
              }}
            >
              {firstName[0]?.toUpperCase()}
            </button>
            {profileOpen && (
              <div className="lawyer-profile-dropdown">
                <div className="lawyer-dropdown-user">
                  <span className="lawyer-profile-avatar">
                    {firstName[0]?.toUpperCase()}
                  </span>
                  <div>
                    <strong>{name}</strong>
                    <small>{user?.email}</small>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => {
                    setProfileOpen(false)
                    setActivePage('profile')
                  }}
                >
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <circle cx="12" cy="7" r="4" />
                    <path d="M4 21v-2a8 8 0 0 1 16 0v2" />
                  </svg>
                  My Profile
                </button>
                <button type="button" onClick={logout}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M10 17l5-5-5-5M15 12H3M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
                  </svg>
                  Logout
                </button>
              </div>
            )}
          </div>
          <button
            type="button"
            className="lawyer-navbar-logout"
            aria-label="Log out"
            title="Log out"
            onClick={logout}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M10 17l5-5-5-5M15 12H3M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
            </svg>
          </button>
        </div>
      </PlatformNavbar>
      <div className="lawyer-dashboard">
        {activePage !== 'dashboard' ? (
          <>
            {pages[activePage]}
          </>
        ) : (
          <>
            <header className="lawyer-header">
              <h1>Lawyer Dashboard</h1>
              <p>Welcome to the Integrated Legal Assistance Platform.</p>
            </header>

            <div className="lawyer-cards">
              <div className="lawyer-card">
                <h2>Case Requests</h2>
                <p>View and respond to incoming case requests.</p>
                <button onClick={() => setActivePage('requests')}>
                  View Requests
                </button>
              </div>

              <div className="lawyer-card">
                <h2>Consultations</h2>
                <p>Manage your client consultations.</p>
                <button onClick={() => setActivePage('consultations')}>
                  View Consultations
                </button>
              </div>

              <div className="lawyer-card">
                <h2>My Cases</h2>
                <p>Manage your ongoing and pending cases.</p>
                <button onClick={() => setActivePage('cases')}>
                  View Cases
                </button>
              </div>
            </div>

            <LawyerAnalytics />

            <div className="ai-analysis-button-container">
              <button
                className="ai-analysis-button"
                onClick={() => setActivePage('aiAnalysis')}
              >
                ✨ Open AI Case Analysis
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

export default LawyerDashboard
