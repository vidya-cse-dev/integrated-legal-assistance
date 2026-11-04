import { useTranslation } from 'react-i18next'
import PlatformNavbar from '../../components/PlatformNavbar'

export default function CourtSidebar({ activePage, onNavigate, onSignOut }) {
  const { t } = useTranslation()
  return (
    <PlatformNavbar className="court-navbar">
      <nav className="court-sidebar-nav" aria-label={t('court.workspace')}>
        <button type="button" aria-label="Home" title="Home" onClick={() => window.location.assign('/')}>
          <span aria-hidden="true">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="m3 10 9-7 9 7" />
              <path d="M5 9v12h14V9M9 21v-7h6v7" />
            </svg>
          </span>
        </button>
        <button
          type="button"
          className={activePage === 'dashboard' ? 'active' : ''}
          aria-current={activePage === 'dashboard' ? 'page' : undefined}
          onClick={() => onNavigate('dashboard')}
        >
          <span aria-hidden="true">▦</span>
          {t('court.dashboard')}
        </button>
        <button
          type="button"
          className={activePage === 'dataset-analytics' ? 'active' : ''}
          aria-current={activePage === 'dataset-analytics' ? 'page' : undefined}
          onClick={() => onNavigate('dataset-analytics')}
        >
          <span aria-hidden="true">◫</span>
          {t('court.datasetAnalytics')}
        </button>
      </nav>
      <div className="court-sidebar-footer">
        <p>{t('court.secureAdministration')}</p>
        <button type="button" onClick={onSignOut}>{t('court.signOut')}</button>
      </div>
    </PlatformNavbar>
  )
}
