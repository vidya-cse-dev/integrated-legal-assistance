

import { useState, useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import CourtDashboard from './court/pages/CourtDashboard'
import AdminDashboard from './admin/AdminDashboard'
import PlatformNavbar from './components/PlatformNavbar'
import LegalQuery from './user/LegalQuery.jsx'
import Lawyers from './user/Lawyers.jsx'
import Consultation from './user/Consultation.jsx'
import Profile from './user/Profile.jsx'
import LegalChat from './user/LegalChat.jsx'
import Auth from './user/Auth.jsx'
import './App.css'
import Dashboard from './user/Dashboard.jsx'
import LawyerDashboard from './lawyer/pages/LawyerDashboard.jsx'
import './theme.css'


function App() {
  const path = window.location.pathname
  const [staffView, setStaffView] = useState(() => {
    if (window.location.pathname !== '/staff.html') return 'welcome'

    const activeDashboard = sessionStorage.getItem('activeDashboard')
    const hasCourtToken = Boolean(sessionStorage.getItem('courtToken'))
    const hasAdminToken = Boolean(sessionStorage.getItem('adminToken'))

    if (activeDashboard === 'court' && hasCourtToken) return 'court'
    if (activeDashboard === 'admin' && hasAdminToken) return 'admin'
    if (hasCourtToken && !hasAdminToken) return 'court'
    if (hasAdminToken && !hasCourtToken) return 'admin'
    return 'welcome'
  })
  const { t } = useTranslation()
const [theme, setTheme] = useState(() => {
  const storedTheme = localStorage.getItem('nyayamarga-theme')
  if (storedTheme === 'light' || storedTheme === 'dark') return storedTheme
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
})

useEffect(() => {
  document.documentElement.setAttribute('data-theme', theme)
  localStorage.setItem('nyayamarga-theme', theme)
}, [theme])

const toggleTheme = () => {
  setTheme((current) => (current === 'light' ? 'dark' : 'light'))
}

const renderThemedPage = (page, showFloatingTheme = true) => (
  <>
    <div className="page-transition">{page}</div>
    {showFloatingTheme && (
      <button
        type="button"
        className="theme-toggle theme-toggle-floating"
        onClick={toggleTheme}
        aria-label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
        title={theme === 'light' ? 'Dark mode' : 'Light mode'}
      >
        {theme === 'light' ? '🌙' : '☀️'}
      </button>
    )}
  </>
)

if (path === '/staff.html') {
  if (staffView === 'court' || staffView === 'admin') {
    return (
      <>
        {staffView === 'court'
          ? <CourtDashboard onHome={() => setStaffView('welcome')} />
          : <AdminDashboard onHome={() => setStaffView('welcome')} />}
      </>
    )
  }

  return (
    <>
      <main className="welcome-page">
        <PlatformNavbar
          className="welcome-navbar"
          leadingAction={
            <a className="welcome-home-button" href="/" aria-label="Home" title="Home">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m3 10 9-7 9 7" />
                <path d="M5 9v12h14V9M9 21v-7h6v7" />
              </svg>
            </a>
          }
        />
        <section className="welcome-card">
          <p className="welcome-eyebrow">{t('welcome.eyebrow')}</p>
          <h1>{t('welcome.title')}</h1>
          <p className="welcome-description">{t('welcome.description')}</p>
          <div className="welcome-actions">
            <button className="welcome-primary" onClick={() => setStaffView('court')}>
              {t('welcome.courtSignIn')}
            </button>
            <button className="welcome-secondary" onClick={() => setStaffView('admin')}>
              {t('welcome.adminSignIn')}
            </button>
          </div>
          <p className="welcome-footnote">{t('welcome.newStaff')}</p>
        </section>
        <footer className="welcome-footer">{t('welcome.footer')}</footer>
      </main>
    </>
  )
}

if (path === '/legal-query.html') {
  return renderThemedPage(<LegalQuery />)
}

if (path === '/lawyers.html') {
  return renderThemedPage(<Lawyers />)
}

if (path === '/consultation.html') {
  return renderThemedPage(<Consultation />)
}

if (path === '/auth.html') {
  return renderThemedPage(<Auth />)
}

if (path === '/profile.html') {
  return renderThemedPage(<Profile />)
}
if (path === '/dashboard.html') {
  return renderThemedPage(<Dashboard />, false)
}
if (path === '/lawyer-dashboard.html') {
  return renderThemedPage(<LawyerDashboard />, false)
}


  const services = [
    {
      icon: '▤',
      color: 'blue',
      title: 'AI Legal Assistant',
      description: 'Get instant, easy-to-understand answers to your legal questions using AI.',

    },
    {
      icon: '⌕',
      color: 'green',
      title: 'Find a Lawyer',
      description: 'Search and connect with verified legal professionals based on your needs.',

    },
    {
      icon: '▦',
      color: 'orange',
      title: 'Request Consultation',
      description: 'Schedule and manage consultations with lawyers online.',

    },
    {
      icon: '▧',
      color: 'purple',
      title: 'Legal Resources',
      description: 'Access legal information, guides and resources to better understand your rights.',

    }
  ]

  return (
    <div className="app">
      <header className="navbar">
        <a className="brand" href="/">
          <span className="brand-icon">⚖</span>
          <span className="brand-name">
            <span>NyayaMarga</span>
            <small>Your Legal Companion</small>
          </span>
        </a>

        <nav>
          <a className="active" href="/">Home</a>
          <a href="#services">Services</a>
          <a href="#Work">Works</a>
          <a href="#contact">Contact</a>
          <a href="/staff.html">Staff Portal</a>
        </nav>
        <button
  type="button"
  className="theme-toggle"
  onClick={toggleTheme}
  aria-label={theme === 'light' ? 'Switch to dark mode' : 'Switch to light mode'}
  title={theme === 'light' ? 'Dark mode' : 'Light mode'}
>
  {theme === 'light' ? '🌙' : '☀️'}
</button>
      </header>

      <main>
        <section className="hero">
          <div className="hero-content">
            <span className="eyebrow">
              ACCESSIBLE · RELIABLE · PEOPLE-FIRST
            </span>
            <h1>Legal Guidance<br />Made <span>Simple</span></h1>
            <p>
              NyayaMarga helps you understand your rights, get instant
              AI-powered guidance, find trusted lawyers and request
              consultations — all in one place.
            </p>
            <div className="hero-actions">
              <a className="primary-button" href="/auth.html">
                Get Started&nbsp; →
              </a>
              <a className="secondary-button" href="#services">
                Learn More
              </a>
            </div>
          </div>
        </section>

        <section className="services" id="services">
          <div className="section-heading">
            <h2>Our Services</h2>
            <p>Comprehensive legal support designed for everyone</p>
          </div>

          <div className="service-grid">
            {services.map(service => (
              <article className="service-card" key={service.title}>
                <div className={`service-icon ${service.color}`}>
                  {service.icon}
                </div>
                <h3>{service.title}</h3>
                <p>{service.description}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="how-section" id="Work">
          <div className="section-heading">
            <h2>How NyayaMarga Works</h2>
            <p>Get the legal support you need in just a few simple steps</p>
          </div>

          <div className="steps-grid">
            <article className="step-card">
              <span>♙</span>
              <div><h3>1. Sign Up</h3><p>Create your account</p></div>
            </article>
            <article className="step-card">
              <span>▤</span>
              <div><h3>2. Ask or Search</h3><p>Get AI guidance or find a lawyer</p></div>
            </article>
            <article className="step-card">
              <span>▦</span>
              <div><h3>3. Request Consultation</h3><p>Schedule a consultation</p></div>
            </article>
            <article className="step-card">
              <span>✓</span>
              <div><h3>4. Get Support</h3><p>Continue your legal journey</p></div>
            </article>
          </div>
        </section>


<section className="Work">
  <div className="work-content">
    <span className="work-icon">⚖</span>
    <span className="work-label">ABOUT NYAYAMARGA</span>

    <h2>
      Making legal information
      <span> easier to access.</span>
    </h2>

    <p>
      NyayaMarga brings legal information, AI-powered guidance,
      lawyer discovery and consultation requests together in one
      accessible platform — helping people take their next step
      with greater clarity and confidence.
    </p>

    <a href="/auth.html" className="work-button">
      Explore NyayaMarga <span>→</span>
    </a>
  </div>
</section>

      </main>


      <footer id="contact">
        <a className="footer-brand" href="/">⚖ NyayaMarga</a>
        <p>Your legal companion for accessible legal information.</p>
        <p className="disclaimer">
          Disclaimer: NyayaMarga provides general legal information, not
          professional legal advice. Consult a qualified lawyer about your
          specific situation.
        </p>
        <small>© 2026 NyayaMarga · Academic project </small>
      </footer>

      <LegalChat />
    </div>
  )
}

export default App
