import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import CourtDashboard from './court/pages/CourtDashboard'
import AdminDashboard from './admin/AdminDashboard'
import PreferenceControls from './components/PreferenceControls'

function getInitialView() {
  const activeDashboard = sessionStorage.getItem('activeDashboard')
  const hasCourtToken = Boolean(sessionStorage.getItem('courtToken'))
  const hasAdminToken = Boolean(sessionStorage.getItem('adminToken'))

  if (activeDashboard === 'court' && hasCourtToken) return 'court'
  if (activeDashboard === 'admin' && hasAdminToken) return 'admin'
  if (hasCourtToken && !hasAdminToken) return 'court'
  if (hasAdminToken && !hasCourtToken) return 'admin'
  return 'welcome'
}

function App() {
  const [view, setView] = useState(getInitialView)
  const { t } = useTranslation()

  if (view === 'welcome') {
    return (
      <>
        <PreferenceControls />
        <main className="welcome-page">
          <div className="welcome-brand"><span>NM</span><div><strong>NyayaMarga</strong><small>{t('welcome.brand')}</small></div></div>
          <section className="welcome-card">
            <p className="welcome-eyebrow">{t('welcome.eyebrow')}</p>
            <h1>{t('welcome.title')}</h1>
            <p className="welcome-description">{t('welcome.description')}</p>
            <div className="welcome-actions">
              <button className="welcome-primary" onClick={() => setView('court')}>
                {t('welcome.courtSignIn')}
              </button>
              <button className="welcome-secondary" onClick={() => setView('admin')}>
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

  return (
    <>
      <PreferenceControls />
      {view === 'court'
        ? <CourtDashboard onHome={() => setView('welcome')} />
        : <AdminDashboard onHome={() => setView('welcome')} />}
    </>
  )
}

export default App