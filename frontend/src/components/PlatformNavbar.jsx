import { useTranslation } from 'react-i18next'

export function BrandMark({ size = 36 }) {
  return (
    <svg
      viewBox="0 0 48 48"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth="2.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d="M24 5V41" />
      <path d="M10 12H38" />
      <path d="M24 5L10 12M24 5L38 12" />
      <path d="M10 12L3 27H17L10 12Z" />
      <path d="M38 12L31 27H45L38 12Z" />
      <path d="M3 27Q10 34 17 27" />
      <path d="M31 27Q38 34 45 27" />
      <path d="M16 41H32" />
    </svg>
  )
}

export function NyayaMargaBrand({ homeHref = '/' }) {
  const { t } = useTranslation()

  return (
    <a className="platform-navbar-brand" href={homeHref} aria-label={t('brand.home')}>
      <span className="platform-navbar-mark"><BrandMark /></span>
      <span className="platform-navbar-brand-copy">
        <strong>NyayaMarga</strong>
        <small>{t('brand.tagline')}</small>
      </span>
    </a>
  )
}

export default function PlatformNavbar({
  className = '',
  leadingAction,
  children,
  homeHref = '/',
  showHomeLink = true,
}) {
  const { t } = useTranslation()

  return (
    <header className={`platform-navbar ${className}`.trim()}>
      <NyayaMargaBrand homeHref={homeHref} />
      <div className="platform-navbar-actions">
        {showHomeLink && (
          <a
            className="platform-navbar-home"
            href={homeHref}
            aria-label={t('publicNav.home')}
            title={t('publicNav.home')}
          >
            <svg
              viewBox="0 0 24 24"
              width="18"
              height="18"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.8"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="m3 10 9-7 9 7" />
              <path d="M5 9v12h14V9M9 21v-7h6v7" />
            </svg>
          </a>
        )}
        {leadingAction}
        {children}
      </div>
    </header>
  )
}