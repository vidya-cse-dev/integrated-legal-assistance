
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import CaseRequests from './CaseRequests'
import MyCases from './MyCases'
import Consultations from './Consultations'
import LawyerProfile from './LawyerProfile'
import LawyerAnalytics from './LawyerAnalytics'
import PlatformNavbar from '../../components/PlatformNavbar'
import PreferenceControls from '../../components/PreferenceControls'
import { cleanDisplayText } from '../../displayText'
import { getAccessToken, logout, requireAuth } from '../../user/authUtils.js'
import '../LawyerDashboard.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')
const RANK_STATUS_KEYS = {
  loading: 'rankLoading',
  profile: 'rankProfile',
  not_listed: 'rankNotListed',
  error: 'rankError',
}

async function readJsonResponse(response, fallback) {
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    throw new Error(typeof body?.detail === 'string' ? body.detail : fallback)
  }
  return body
}

function LawyerDashboard() {
  const { t } = useTranslation()
  const [activePage, setActivePage] = useState('dashboard')
  const [pendingRequests, setPendingRequests] = useState([])
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [user, setUser] = useState(null)
  const [notificationError, setNotificationError] = useState('')
  const [lawyerRank, setLawyerRank] = useState(null)
  const [lawyerRankStatus, setLawyerRankStatus] = useState('loading')
  const [lawyerRankError, setLawyerRankError] = useState('')

  useEffect(() => {
    let active = true
    async function refreshRequests() {
      const token = getAccessToken()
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

    async function refreshLawyerRank() {
      const token = getAccessToken()
      if (!token) return
      try {
        const profileResponse = await fetch(`${API_BASE}/api/v1/lawyer/profile`, {
          headers: { Authorization: `Bearer ${token}` },
        })
        if (profileResponse.status === 401) {
          logout()
          return
        }
        const profile = await readJsonResponse(
          profileResponse,
          'Unable to load your lawyer profile.',
        )
        if (!profile.id) {
          if (active) setLawyerRankStatus('profile')
          return
        }

        const directoryResponse = await fetch(`${API_BASE}/api/v1/lawyers/directory`)
        const directory = await readJsonResponse(
          directoryResponse,
          'Unable to load the lawyer directory.',
        )
        if (!Array.isArray(directory.lawyers)) {
          throw new Error('The lawyer directory returned invalid profiles.')
        }
        const lawyer = directory.lawyers.find(
          (item) => String(item.id) === String(profile.id)
        )
        if (!active) return
        if (!lawyer || !Number.isInteger(lawyer.performance_rank)) {
          setLawyerRankStatus('not_listed')
          return
        }
        setLawyerRank({
          position: lawyer.performance_rank,
        })
        setLawyerRankStatus('ready')
      } catch (failure) {
        if (active) {
          setLawyerRankError(failure.message || 'Your directory rank is currently unavailable.')
          setLawyerRankStatus('error')
        }
      }
    }

    async function initialize() {
      const currentUser = await requireAuth(['lawyer'])
      if (!active || !currentUser) return
      setUser(currentUser)
      await Promise.all([refreshRequests(), refreshLawyerRank()])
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
  }
  const navigationItems = [
    { id: 'dashboard', label: t('lawyerDashboard.home') },
    { id: 'requests', label: t('lawyerDashboard.caseRequests') },
    { id: 'consultations', label: t('lawyerDashboard.viewConsultations') },
    { id: 'cases', label: t('lawyerDashboard.myCases') },
    { id: 'profile', label: t('profilePage.title') },
  ]

  return (
    <div className="lawyer-app">
      <PlatformNavbar
        className="lawyer-navbar"
        homeHref="/lawyer-dashboard.html"
      >
        <div className="lawyer-navbar-controls">
          <div className="lawyer-notification-wrap">
            <button
              type="button"
              className="lawyer-navbar-icon"
              aria-label={t('userDashboard.notifications')}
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
              <section className="lawyer-notification-popover" aria-label={t('userDashboard.notifications')}>
                <h2>{t('userDashboard.notifications')}</h2>
                {notificationError ? (
                  <p className="lawyer-notification-error" role="alert">{notificationError}</p>
                ) : pendingRequests.length === 0 ? (
                  <p className="lawyer-notification-empty">{t('lawyerDashboard.noRequests')}</p>
                ) : (
                  <>
                    <p>{t(pendingRequests.length === 1 ? 'lawyerDashboard.requestAttentionOne' : 'lawyerDashboard.requestAttentionMany', { count: pendingRequests.length })}</p>
                    <ul>
                      {pendingRequests.slice(0, 5).map((request) => (
                        <li key={request.id}>
                          <strong>{t('lawyerDashboard.newClientRequest')}</strong>
                          <span>{t('lawyerDashboard.requestNumber', { id: request.id })}</span>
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
                      {t('lawyerDashboard.viewRequests')}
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
              aria-label={t('userDashboard.openProfile')}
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
                  {t('profilePage.title')}
                </button>
                <button type="button" onClick={logout}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    <path d="M10 17l5-5-5-5M15 12H3M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
                  </svg>
                  {t('userDashboard.logout')}
                </button>
              </div>
            )}
          </div>
          <button
            type="button"
            className="lawyer-navbar-logout"
            aria-label={t('userDashboard.logout')}
            title={t('userDashboard.logout')}
            onClick={logout}
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M10 17l5-5-5-5M15 12H3M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
            </svg>
          </button>
        </div>
        <PreferenceControls />
      </PlatformNavbar>
      <nav
        className="lawyer-workspace-nav"
        aria-label={t('lawyerDashboard.title', { name })}
      >
        {navigationItems.map((item) => (
          <button
            type="button"
            key={item.id}
            className={activePage === item.id ? 'active' : ''}
            aria-current={activePage === item.id ? 'page' : undefined}
            onClick={() => {
              setActivePage(item.id)
              setNotificationsOpen(false)
              setProfileOpen(false)
            }}
          >
            {item.label}
          </button>
        ))}
      </nav>
      <div className="lawyer-dashboard">
        {activePage !== 'dashboard' ? (
          <>
            {pages[activePage]}
          </>
        ) : (
          <>
            <header className="lawyer-header">
              <h1>{t('lawyerDashboard.title', { name })}</h1>
              <p>{t('lawyerDashboard.welcome')}</p>
            </header>

            <section
              className="lawyer-rank-summary"
              aria-label={t('lawyerDashboard.rankTitle')}
            >
              {lawyerRankStatus === 'ready' ? (
                <div className="lawyer-rank-summary-metric">
                  <strong>{t('lawyerDashboard.rankPosition', {
                    position: lawyerRank.position,
                  })}</strong>
                </div>
              ) : (
                <p className="lawyer-rank-summary-status" role="status">
                  {lawyerRankStatus === 'error'
                    ? cleanDisplayText(lawyerRankError) || t('lawyerDashboard.rankError')
                    : t(`lawyerDashboard.${RANK_STATUS_KEYS[lawyerRankStatus] || RANK_STATUS_KEYS.error}`)}
                </p>
              )}
            </section>

            <div className="lawyer-cards">
              <div className="lawyer-card">
                <h2>{t('lawyerDashboard.caseRequests')}</h2>
                <p>{t('lawyerDashboard.caseRequestsDescription')}</p>
                <button onClick={() => setActivePage('requests')}>
                  {t('lawyerDashboard.viewRequests')}
                </button>
              </div>

              <div className="lawyer-card">
                <h2>{t('userDashboard.consultations')}</h2>
                <p>{t('lawyerDashboard.consultationsDescription')}</p>
                <button onClick={() => setActivePage('consultations')}>
                  {t('lawyerDashboard.viewConsultations')}
                </button>
              </div>

              <div className="lawyer-card">
                <h2>{t('lawyerDashboard.myCases')}</h2>
                <p>{t('lawyerDashboard.myCasesDescription')}</p>
                <button onClick={() => setActivePage('cases')}>
                  {t('lawyerDashboard.viewCases')}
                </button>
              </div>
            </div>

            <LawyerAnalytics />

          </>
        )}
      </div>
      <footer className="welcome-footer lawyer-footer">{t('welcome.footer')}</footer>
    </div>
  )
}

export default LawyerDashboard
