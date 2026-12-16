import { useTranslation } from 'react-i18next'
import PlatformNavbar from '../../components/PlatformNavbar'
import PreferenceControls from '../../components/PreferenceControls'

export default function CourtSidebar({ activePage, onNavigate, onSignOut }) {
  const { t } = useTranslation()
  return (
    <PlatformNavbar
      className="court-navbar court-workspace-navbar"
      homeHref="/staff.html"
    >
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
        <button
          type="button"
          className="court-logout-button"
          onClick={onSignOut}
          aria-label={t('court.signOut')}
          title={t('court.signOut')}
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M10 17l5-5-5-5M15 12H3M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" />
          </svg>
        </button>
      </div>
      <PreferenceControls />
    </PlatformNavbar>
  )
}
