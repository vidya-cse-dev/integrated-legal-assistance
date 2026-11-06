import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import './PreferenceControls.css'

const LANGUAGES = [
  { code: 'en', symbol: 'A', label: 'English' },
  { code: 'kn', symbol: 'ಅ', label: 'ಕನ್ನಡ' },
  { code: 'hi', symbol: 'अ', label: 'हिन्दी' },
]

export default function PreferenceControls() {
  const { t, i18n } = useTranslation()
  const [languageError, setLanguageError] = useState('')

  async function handleLanguageChange(language) {
    try {
      await i18n.changeLanguage(language)
      setLanguageError('')
    } catch (error) {
      console.error('Could not change the display language:', error)
      setLanguageError(t('preferences.languageChangeFailed'))
    }
  }

  return (
    <>
      <details className="preference-controls">
        <summary
          aria-label={t('preferences.language')}
          title={t('preferences.language')}
        >
          <svg
            viewBox="0 0 24 24"
            width="21"
            height="21"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="9" />
            <path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18" />
          </svg>
        </summary>
        <div className="language-menu" role="group" aria-label={t('preferences.language')}>
          {LANGUAGES.map(({ code, symbol, label }) => (
            <button
              key={code}
              type="button"
              className="language-option"
              lang={code}
              aria-label={label}
              aria-pressed={(i18n.resolvedLanguage || i18n.language).startsWith(code)}
              title={label}
              onClick={(event) => {
                void handleLanguageChange(code)
                event.currentTarget.closest('details').open = false
              }}
            >
              {symbol}
            </button>
          ))}
        </div>
      </details>
      {languageError && <p className="language-error" role="alert">{languageError}</p>}
    </>
  )
}
