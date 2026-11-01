import { useTranslation } from 'react-i18next'
import PlatformNavbar from '../../components/PlatformNavbar'

export default function CourtSidebar({ activePage, onNavigate, onSignOut }) {
  const { t } = useTranslation()
  return (
    <PlatformNavbar className="court-navbar">
      <nav className="court-sidebar-nav" aria-label={t('court.workspace')}>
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
