import { useTranslation } from 'react-i18next'
import { useAppTheme } from '../preferences/themeContext'
import './PreferenceControls.css'

export default function PreferenceControls() {
  const { t, i18n } = useTranslation()
  const { theme, setTheme } = useAppTheme()

  function handleLanguageChange(event) {
    void i18n.changeLanguage(event.target.value)
  }

  return (
    <div className="preference-controls" aria-label={t('preferences.controls')}>
      <button
        type="button"
        className="theme-toggle"
        onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
        aria-pressed={theme === 'dark'}
        aria-label={theme === 'dark' ? t('preferences.switchLight') : t('preferences.switchDark')}
        title={theme === 'dark' ? t('preferences.switchLight') : t('preferences.switchDark')}
      >
        <span aria-hidden="true">{theme === 'dark' ? '☀' : '☾'}</span>
        <span>{theme === 'dark' ? t('preferences.lightMode') : t('preferences.darkMode')}</span>
      </button>
      <label className="language-control">
        <span className="sr-only">{t('preferences.language')}</span>
        <select value={i18n.resolvedLanguage || i18n.language} onChange={handleLanguageChange}>
          <option value="en">English</option>
          <option value="kn">ಕನ್ನಡ</option>
          <option value="hi">हिन्दी</option>
        </select>
      </label>
    </div>
  )
}
