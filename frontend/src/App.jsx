

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import CourtDashboard from './court/pages/CourtDashboard'
import AdminDashboard from './admin/AdminDashboard'
import PlatformNavbar, { BrandMark } from './components/PlatformNavbar'
import PreferenceControls from './components/PreferenceControls'
import { getAuthItem } from './authStorage.js'
import { useAppTheme } from './preferences/themeContext'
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
  const routeAliases = {
    '/staff': '/staff.html',
    '/auth': '/auth.html',
    '/lawyers': '/lawyers.html',
    '/legal-query': '/legal-query.html',
    '/consultation': '/consultation.html',
    '/profile': '/profile.html',
    '/dashboard': '/dashboard.html',
    '/lawyer-dashboard': '/lawyer-dashboard.html',
  }
  const path = routeAliases[window.location.pathname] || window.location.pathname
  const [staffView, setStaffView] = useState(() => {
    if (path !== '/staff.html') return 'welcome'

    const activeDashboard = getAuthItem('activeDashboard')
    const hasCourtToken = Boolean(getAuthItem('courtToken'))
    const hasAdminToken = Boolean(getAuthItem('adminToken'))

    if (activeDashboard === 'court' && hasCourtToken) return 'court'
    if (activeDashboard === 'admin' && hasAdminToken) return 'admin'
    if (hasCourtToken && !hasAdminToken) return 'court'
    if (hasAdminToken && !hasCourtToken) return 'admin'
    return 'welcome'
  })
  const [adminInitialTab, setAdminInitialTab] = useState('overview')
  const { t } = useTranslation()
  const { theme, setTheme } = useAppTheme()

  const toggleTheme = () => setTheme(theme === 'light' ? 'dark' : 'light')
  const hasPublicPageNavbar = [
    '/legal-query.html',
    '/lawyers.html',
    '/consultation.html',
    '/profile.html',
  ].includes(path)

  const renderPage = (page) => (
    <>
      {page}
      {path !== '/' &&
        path !== '/dashboard.html' &&
        path !== '/lawyer-dashboard.html' &&
        path !== '/auth.html' &&
        path !== '/staff.html' &&
        !hasPublicPageNavbar && <PreferenceControls />}
      <button
        type="button"
        className="theme-toggle theme-toggle-floating"
        onClick={toggleTheme}
        aria-pressed={theme === 'dark'}
        aria-label={t(theme === 'light' ? 'preferences.switchDark' : 'preferences.switchLight')}
        title={t(theme === 'light' ? 'preferences.switchDark' : 'preferences.switchLight')}
      >
        {theme === 'light' ? '🌙' : '☀️'}
      </button>
    </>
  )

  const renderThemedPage = (page) => (
    renderPage(<div className="page-transition">{page}</div>)
  )

if (path === '/staff.html') {
  if (staffView === 'court' || staffView === 'admin') {
    return renderPage(
      <>
        {staffView === 'court'
          ? (
            <CourtDashboard
              onHome={() => setStaffView('welcome')}
              onOpenAdminDatasetApprovals={() => {
                setAdminInitialTab('datasets')
                setStaffView('admin')
              }}
            />
          )
          : <AdminDashboard initialTab={adminInitialTab} />}
      </>
    )
  }

  return renderPage(
    <>
      <main className="welcome-page">
        <PlatformNavbar
          className="welcome-navbar"
        >
          <PreferenceControls />
        </PlatformNavbar>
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
  return renderThemedPage(<Dashboard />)
}
if (path === '/lawyer-dashboard.html') {
  return renderThemedPage(<LawyerDashboard />)
}


  const services = [
    {
      icon: '▤',
      color: 'blue',
      title: t('home.assistant'),
      description: t('home.assistantDescription'),

    },
    {
      icon: '⌕',
      color: 'green',
      title: t('home.findLawyer'),
      description: t('home.findLawyerDescription'),

    },
    {
      icon: '▦',
      color: 'orange',
      title: t('home.consultation'),
      description: t('home.consultationDescription'),

    },
    {
      icon: '▧',
      color: 'purple',
      title: t('home.resources'),
      description: t('home.resourcesDescription'),

    }
  ]

  return renderPage(
    <div className="app">
      <header className="navbar">
        <a className="brand" href="/">
          <span className="brand-icon"><BrandMark size={40} /></span>
          <span className="brand-name">
            <span>NyayaMarga</span>
            <small>{t('brand.tagline')}</small>
          </span>
        </a>

        <nav>
          <a className="active" href="/" aria-label={t('publicNav.home')}>
            <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="m3 10 9-7 9 7" />
              <path d="M5 9v12h14V9M9 21v-7h6v7" />
            </svg>
            {t('home.home')}
          </a>
          <a href="#services">{t('home.servicesLink')}</a>
          <a href="#Work">{t('home.works')}</a>
          <a href="#contact">{t('home.contact')}</a>
          <a href="/staff.html">{t('home.staffPortal')}</a>
          <PreferenceControls />
        </nav>
      </header>

      <main>
        <section className="hero">
          <div className="hero-content">
            <span className="eyebrow">
              {t('home.eyebrow')}
            </span>
            <h1>{t('home.heroTitle')}<br /><span>{t('home.heroAccent')}</span></h1>
            <p>
              {t('home.heroDescription')}
            </p>
            <div className="hero-actions">
              <a className="primary-button" href="/auth.html">
                {t('home.getStarted')}&nbsp; →
              </a>
              <a className="secondary-button" href="#services">
                {t('home.learnMore')}
              </a>
            </div>
          </div>
        </section>

        <section className="services" id="services">
          <div className="section-heading">
            <h2>{t('home.servicesTitle')}</h2>
            <p>{t('home.servicesDescription')}</p>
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
            <h2>{t('home.howTitle')}</h2>
            <p>{t('home.howDescription')}</p>
          </div>

          <div className="steps-grid">
            <article className="step-card">
              <span>♙</span>
              <div><h3>{t('home.stepSignup')}</h3><p>{t('home.stepSignupDescription')}</p></div>
            </article>
            <article className="step-card">
              <span>▤</span>
              <div><h3>{t('home.stepAsk')}</h3><p>{t('home.stepAskDescription')}</p></div>
            </article>
            <article className="step-card">
              <span>▦</span>
              <div><h3>{t('home.stepConsult')}</h3><p>{t('home.stepConsultDescription')}</p></div>
            </article>
            <article className="step-card">
              <span>✓</span>
              <div><h3>{t('home.stepSupport')}</h3><p>{t('home.stepSupportDescription')}</p></div>
            </article>
          </div>
        </section>


<section className="Work">
  <div className="work-content">
    <span className="work-icon">⚖</span>
    <span className="work-label">{t('home.aboutLabel')}</span>

    <h2>
      {t('home.aboutTitle')}
      <span>{t('home.aboutAccent')}</span>
    </h2>

    <p>
      {t('home.aboutDescription')}
    </p>

    <a href="/auth.html" className="work-button">
      {t('home.explore')} <span>→</span>
    </a>
  </div>
</section>

      </main>


      <footer id="contact">
        <a className="footer-brand" href="/">⚖ NyayaMarga</a>
        <p>{t('home.footerDescription')}</p>
        <p className="disclaimer">
          {t('home.disclaimer')}
        </p>
        <small>{t('home.copyright')}</small>
      </footer>

      <LegalChat />
    </div>
  )
}

export default App
