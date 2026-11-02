
import { useState } from 'react'
import './Auth.css'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? (import.meta.env.DEV ? '' : 'http://127.0.0.1:8000')

const roles = [
  {
    value: 'public_user',
    title: 'Public User',
    icon: '♙',
    description: 'Get legal guidance, find lawyers and manage your queries.'
  },
  {
    value: 'lawyer',
    title: 'Lawyer',
    icon: '⚖',
    description: 'Manage your profile, consultations and client requests.'
  }
]

function Auth() {
  const [mode, setMode] = useState('login')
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
      setError('Please enter your email and password.')
      return
    }

    if (mode === 'signup' && !name.trim()) {
      setError('Please enter your full name.')
      return
    }

    // Only public users can register through public signup.
    if (mode === 'signup' && !['public_user', 'lawyer'].includes(role)) {
      setError('Only Public User and Lawyer accounts can sign up here.')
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
        throw new Error(data.detail || 'Authentication failed.')
      }

      if (mode === 'signup') {
        setMode('login')
        setPassword('')
        setError('Account created. Please log in.')
        return
      }

      // Always use the role returned by the backend.
      if (!data.access_token || !data.user?.role) {
        throw new Error(
          'The authentication response is incomplete. Check the backend contract.'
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
        throw new Error('Your account has an unsupported role.')
      }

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
      window.location.assign(dashboard)
    } catch (err) {
      setError(err.message || 'Could not connect to the server.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <header className="auth-navbar">
        <a className="auth-brand" href="/">
          <span className="auth-brand-icon">⚖</span>
          <span>
            <span>NyayaMarga</span>
            <small>Your Legal Companion</small>
          </span>
        </a>

        <nav>
          <a href="/">Home</a>
          <a href="/staff.html">Staff Portal</a>
        </nav>
      </header>

      <main className="auth-layout">
        <section className="auth-intro">
          <span className="auth-eyebrow">
            ACCESSIBLE · RELIABLE · PEOPLE-FIRST
          </span>

          <h1>
            Welcome to<br />
            <span>NyayaMarga</span>
          </h1>

          <h2>Your Legal Companion</h2>

          <p className="auth-intro-copy">
            Access reliable legal information, connect with verified
            lawyers and get guidance — all in one place.
          </p>

          <div className="auth-features">
            <div className="auth-feature">
              <span className="feature-icon blue">▤</span>
              <div>
                <strong>AI Legal Assistant</strong>
                <p>Get general information for your legal questions.</p>
              </div>
            </div>

            <div className="auth-feature">
              <span className="feature-icon green">⌕</span>
              <div>
                <strong>Find a Lawyer</strong>
                <p>Explore legal professionals for your needs.</p>
              </div>
            </div>

            <div className="auth-feature">
              <span className="feature-icon orange">▦</span>
              <div>
                <strong>Request Consultation</strong>
                <p>Send consultation requests to lawyers.</p>
              </div>
            </div>

            <div className="auth-feature">
              <span className="feature-icon purple">▧</span>
              <div>
                <strong>Legal Resources</strong>
                <p>Explore useful legal information and guides.</p>
              </div>
            </div>
          </div>

          <div className="auth-quote">
            <span>“</span>
            <p>Justice made accessible for everyone.</p>
          </div>
        </section>

        <section className="auth-card" id="auth-form">
          <div className="auth-form-content">
            <h2>
              {mode === 'login' ? 'Login to ' : 'Create your '}
              <span>NyayaMarga</span>
            </h2>

            <p className="auth-subtitle">
              Select your account type and{' '}
              {mode === 'login' ? 'login' : 'register'} to continue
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
                  <strong>{item.title}</strong>
                  <small>{item.description}</small>
                  <span className="role-radio">
                    {role === item.value ? '●' : '○'}
                  </span>
                </button>
              ))}
            </div>

            <form onSubmit={handleSubmit} className="auth-form">
              {mode === 'signup' && (
                <label className="auth-input">
                  <span>Full Name</span>
                  <input
                    value={name}
                    onChange={e => setName(e.target.value)}
                    placeholder="Enter your full name"
                    autoComplete="name"
                    required
                  />
                </label>
              )}

              <label className="auth-input">
                <span>Email Address</span>
                <input
                  type="email"
                  value={email}
                  onChange={e => setEmail(e.target.value)}
                  placeholder="Enter your email address"
                  autoComplete="email"
                  required
                />
              </label>

              <label className="auth-input">
                <span>Password</span>
                <div className="password-field">
                  <input
                    type={showPassword ? 'text' : 'password'}
                    value={password}
                    onChange={e => setPassword(e.target.value)}
                    placeholder="Enter your password"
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
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? 'Hide' : 'Show'}
                  </button>
                </div>
              </label>

              {mode === 'login' && (
                <div className="forgot-row">
                  <a href="mailto:support@NyayaMarga.example?subject=Password%20Reset">
                    Forgot Password?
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
                  ? 'Please wait...'
                  : mode === 'login'
                    ? 'Login'
                    : 'Create Account'}
              </button>
            </form>

            <div className="auth-or">
              <span>OR</span>
            </div>

            <p className="auth-switch">
              {mode === 'login'
                ? "Don't have an account?"
                : 'Already have an account?'}{' '}
              <button
                type="button"
                onClick={() => {
                  setMode(mode === 'login' ? 'signup' : 'login')
                  setError('')
                }}
              >
                {mode === 'login' ? 'Sign Up' : 'Login'}
              </button>
            </p>

            <p className="auth-disclaimer">
              General legal information only. For advice about your situation,
              consult a qualified lawyer.
            </p>
          </div>
        </section>
      </main>
    </div>
  )
}

export default Auth
