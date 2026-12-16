
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { BrandMark } from '../components/PlatformNavbar'
import PreferenceControls from '../components/PreferenceControls'
import './Auth.css'

import { API_BASE } from './apiBase.js'

const roles = [
  { value: 'public_user', title: 'publicUser', description: 'publicUserDescription', icon: '♙' },
  { value: 'lawyer', title: 'lawyer', description: 'lawyerDescription', icon: '⚖' },
]

function Auth() {
  const { t } = useTranslation()
  const [mode, setMode] = useState(() => (
    new URLSearchParams(window.location.search).get('mode') === 'signup'
      ? 'signup'
      : 'login'
  ))
  const [role, setRole] = useState('public_user')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')

    if (!email.trim() || !password) {
      setError(t('auth.enterCredentials'))
      return
    }

    if (mode === 'signup' && !name.trim()) {
      setError(t('auth.enterName'))
      return
    }

    // Only public-user and lawyer accounts can register here.
    if (mode === 'signup' && !['public_user', 'lawyer'].includes(role)) {
      setError(t('auth.signupRoles'))
      return
    }

    setLoading(true)

    try {
      const endpoint =
        mode === 'login'
          ? '/api/v1/auth/login'
          : '/api/v1/auth/register'

      const payload =
        mode === 'login'
          ? { email: email.trim(), password, role }
          : {
              full_name: name.trim(),
              email: email.trim(),
              password,
              role,
            }

      const response = await fetch(`${API_BASE}${endpoint}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      })

      const data = await response.json().catch(() => ({}))

      if (!response.ok) {
        throw new Error(data.detail || t('auth.authenticationFailed'))
      }

      if (mode === 'signup') {
        setMode('login')
        setPassword('')
        setError(t('auth.accountCreated'))
        return
      }

      // Always use the role returned by the backend.
      if (!data.access_token || !data.user?.role) {
        throw new Error(
          t('auth.incompleteResponse')
        )
      }

      const verifiedRole = data.user.role

      const dashboardRoutes = {
        public_user: '/dashboard.html',
        lawyer: '/lawyer-dashboard.html',
        court: '/staff.html',
        court_staff: '/staff.html',
        admin: '/staff.html'
      }

      const dashboard = dashboardRoutes[verifiedRole]

      if (!dashboard) {
        throw new Error(t('auth.unsupportedRole'))
      }
      const requestedDestination = new URLSearchParams(
        window.location.search
      ).get('next')
      const destination = verifiedRole === 'public_user' &&
        requestedDestination === '/consultation.html'
        ? requestedDestination
        : dashboard

      sessionStorage.removeItem('activeDashboard')
      sessionStorage.removeItem('adminToken')
      sessionStorage.removeItem('courtToken')
      sessionStorage.setItem('access_token', data.access_token)
      if (verifiedRole === 'admin') {
        sessionStorage.setItem('adminToken', data.access_token)
        sessionStorage.setItem('activeDashboard', 'admin')
      } else if (verifiedRole === 'court' || verifiedRole === 'court_staff') {
        sessionStorage.setItem('courtToken', data.access_token)
        sessionStorage.setItem('activeDashboard', 'court')
      }
      window.location.assign(destination)
    } catch (err) {
      setError(err.message || t('auth.authenticationFailed'))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <header className="auth-navbar">
        <a className="auth-brand" href="/">
          <span className="auth-brand-icon"><BrandMark size={36} /></span>
          <span>
            <span>NyayaMarga</span>
            <small>{t('brand.tagline')}</small>
          </span>
        </a>

        <nav>
          <a href="/" aria-label={t('publicNav.home')}>
            <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="m3 10 9-7 9 7" />
              <path d="M5 9v12h14V9M9 21v-7h6v7" />
            </svg>
            {t('auth.home')}
          </a>
          <a href="/staff.html">{t('auth.staffPortal')}</a>
          <PreferenceControls />
        </nav>
      </header>

      <main className="auth-layout">
        <section className="auth-intro">
          <span className="auth-eyebrow">
            {t('auth.eyebrow')}
          </span>

          <h1>
            {t('auth.welcome')}<br />
            <span>NyayaMarga</span>
          </h1>

          <h2>{t('auth.tagline')}</h2>

          <p className="auth-intro-copy">
            {t('auth.intro')}
          </p>

          <div className="auth-features">
            <div className="auth-feature">
              <span className="feature-icon blue">▤</span>
              <div>
                <strong>{t('auth.assistant')}</strong>
                <p>{t('auth.assistantDescription')}</p>
              </div>
            </div>

            <div className="auth-feature">
              <span className="feature-icon green">⌕</span>
              <div>
                <strong>{t('auth.findLawyer')}</strong>
                <p>{t('auth.findLawyerDescription')}</p>
              </div>
            </div>

            <div className="auth-feature">
              <span className="feature-icon orange">▦</span>
              <div>
                <strong>{t('auth.consultation')}</strong>
                <p>{t('auth.consultationDescription')}</p>
              </div>
            </div>

            <div className="auth-feature">
              <span className="feature-icon purple">▧</span>
              <div>
                <strong>{t('auth.resources')}</strong>
                <p>{t('auth.resourcesDescription')}</p>
              </div>
            </div>
          </div>

          <div className="auth-quote">
            <span>“</span>
            <p>{t('auth.quote')}</p>
          </div>
        </section>

        <section className="auth-card" id="auth-form">
          <div className="auth-form-content">
            <h2>
              {mode === 'login' ? `${t('auth.loginTo')} ` : `${t('auth.createYour')} `}
              <span>NyayaMarga</span>
            </h2>

            <p className="auth-subtitle">
              {t('auth.selectAccount', {
                action: t(mode === 'login' ? 'auth.loginAction' : 'auth.registerAction'),
              })}
            </p>

            <div className="role-grid">
              {roles.map(item => (
                <button
                  type="button"
                  key={item.value}
                  className={`role-card ${role === item.value ? 'active' : ''}`}
                  onClick={() => {
                    setRole(item.value)
                    setError('')
                  }}
                  aria-pressed={role === item.value}
                  disabled={mode === 'signup' && !['public_user', 'lawyer'].includes(item.value)}
                >
                  <span className="role-icon">{item.icon}</span>
                  <strong>{t(`auth.${item.title}`)}</strong>
                  <small>{t(`auth.${item.description}`)}</small>
                  <span className="role-radio">
                    {role === item.value ? '●' : '○'}
                  </span>
                </button>
              ))}
            </div>

            <form onSubmit={handleSubmit} className="auth-form">
              {mode === 'signup' && (
                <label className="auth-input">
                  <span>{t('auth.fullName')}</span>
                  <input
                    value={name}
                    onChange={e => setName(e.target.value)}
                    placeholder={t('auth.enterFullName')}
                    autoComplete="name"
                    required
                  />
                </label>
              )}

              <label className="auth-input">
                <span>{t('auth.email')}</span>
                <input
                  type="email"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  placeholder={t('auth.enterEmail')}
                  autoComplete="email"
                  required
                />
              </label>

              <label className="auth-input">
                <span>{t('auth.password')}</span>
                <div className="password-field">
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={e => setPassword(e.target.value)}
                    placeholder={t('auth.enterPassword')}
                    autoComplete={
                      mode === 'login' ? 'current-password' : 'new-password'
                    }
                    required
                    minLength={8}
                  />
                  <button
                    type="button"
                    className="password-toggle"
                    onClick={() => setShowPassword(v => !v)}
                    aria-label={showPassword ? t('auth.hidePassword') : t('auth.showPassword')}
                  >
                    {showPassword ? t('auth.hidePassword') : t('auth.showPassword')}
                  </button>
                </div>
              </label>

              {mode === 'login' && (
                <div className="forgot-row">
                  <a href="mailto:support@NyayaMarga.example?subject=Password%20Reset">
                    {t('auth.forgotPassword')}
                  </a>
                </div>
              )}

              {error && (
                <p className="auth-message" role="status">
                  {error}
                </p>
              )}

              <button
                className="auth-submit"
                type="submit"
                disabled={loading}
              >
                {loading
                  ? t('auth.pleaseWait')
                  : mode === 'login'
                    ? t('auth.login')
                    : t('auth.createAccount')}
              </button>
            </form>

            <div className="auth-or">
              <span>{t('auth.or')}</span>
            </div>

            <p className="auth-switch">
              {mode === 'login'
                ? t('auth.noAccount')
                : t('auth.hasAccount')}{' '}
              <button
                type="button"
                onClick={() => {
                  setMode(mode === 'login' ? 'signup' : 'login')
                  setError('')
                }}
              >
                {mode === 'login' ? t('auth.signUp') : t('auth.login')}
              </button>
            </p>

            <p className="auth-disclaimer">
              {t('auth.disclaimer')}
            </p>
          </div>
        </section>
      </main>
      <footer className="welcome-footer auth-footer">{t('welcome.footer')}</footer>
    </div>
  )
}

export default Auth
