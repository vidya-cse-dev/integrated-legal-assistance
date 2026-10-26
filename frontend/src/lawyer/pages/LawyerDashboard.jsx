
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import CaseRequests from './CaseRequests'
import MyCases from './MyCases'
import Consultations from './Consultations'
import LawyerProfile from './LawyerProfile'
import AICaseAnalysis from './AICaseAnalysis'
import { logout, requireAuth } from '../../user/authUtils'
import '../LawyerDashboard.css'

function LawyerDashboard() {
  const { t } = useTranslation()
  const [activePage, setActivePage] = useState('dashboard')
  const [authorized, setAuthorized] = useState(false)

  useEffect(() => {
    let active = true
    requireAuth(['lawyer']).then((user) => {
      if (active && user) setAuthorized(true)
    })
    return () => { active = false }
  }, [])

  if (!authorized) {
    return <main className="lawyer-dashboard"><p role="status">Checking account…</p></main>
  }

  const pages = {
    requests: <CaseRequests />,
    cases: <MyCases />,
    consultations: <Consultations />,
    profile: <LawyerProfile />,
    aiAnalysis: <AICaseAnalysis />,
  }

  if (activePage !== 'dashboard') {
    return (
      <div className="lawyer-dashboard">
        <button onClick={() => setActivePage('dashboard')}>
          ← {t('legalWorkflow.backDashboard')}
        </button>

        {pages[activePage]}
      </div>
    )
  }

  return (
    <div className="lawyer-dashboard">
      <header className="lawyer-header">
        <h1>{t('legalWorkflow.dashboardTitle')}</h1>
        <p>{t('legalWorkflow.dashboardWelcome')}</p>
        <button type="button" onClick={logout}>{t('legalWorkflow.signOut')}</button>
      </header>

      <div className="lawyer-cards">
        <div className="lawyer-card">
          <h2>{t('legalWorkflow.requestTitle')}</h2>
          <p>{t('legalWorkflow.assignedRequests')}</p>
          <button onClick={() => setActivePage('requests')}>
            {t('legalWorkflow.viewRequests')}
          </button>
        </div>

        <div className="lawyer-card">
          <h2>{t('legalWorkflow.cases')}</h2>
          <p>{t('legalWorkflow.casesDescription')}</p>
          <button onClick={() => setActivePage('cases')}>
            {t('legalWorkflow.viewCases')}
          </button>
        </div>

        <div className="lawyer-card">
          <h2>{t('legalWorkflow.appointmentRequests')}</h2>
          <p>{t('legalWorkflow.consultationsDescription')}</p>
          <button onClick={() => setActivePage('consultations')}>
            {t('legalWorkflow.viewConsultations')}
          </button>
        </div>

        <div className="lawyer-card">
          <h2>{t('legalWorkflow.profile')}</h2>
          <p>{t('legalWorkflow.profileDescription')}</p>
          <button onClick={() => setActivePage('profile')}>
            {t('legalWorkflow.viewProfileAction')}
          </button>
        </div>
      </div>

      <div className="ai-analysis-button-container">
        <button
          className="ai-analysis-button"
          onClick={() => setActivePage('aiAnalysis')}
        >
          ✨ {t('legalWorkflow.aiCaseAnalysis')}
        </button>
      </div>
    </div>
  )
}

export default LawyerDashboard
