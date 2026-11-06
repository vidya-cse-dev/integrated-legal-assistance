import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import en from './locales/en/translation.json'
import kn from './locales/kn/translation.json'
import hi from './locales/hi/translation.json'

const supportedLanguages = ['en', 'kn', 'hi']
const savedLanguage = localStorage.getItem('nyayamarga-language')
const initialLanguage = supportedLanguages.includes(savedLanguage) ? savedLanguage : 'en'

void i18n
  .use(initReactI18next)
  .init({
    resources: {
      en: { translation: en },
      kn: { translation: kn },
      hi: { translation: hi },
    },
    lng: initialLanguage,
    fallbackLng: 'en',
    interpolation: { escapeValue: false },
    returnNull: false,
  })

document.documentElement.lang = initialLanguage

i18n.on('languageChanged', language => {
  if (supportedLanguages.includes(language)) {
    localStorage.setItem('nyayamarga-language', language)
    document.documentElement.lang = language
  }
})

export default i18n
