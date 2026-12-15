const storedTheme = localStorage.getItem('nyayamarga-theme')
const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches

document.documentElement.dataset.theme =
  storedTheme === 'dark' || storedTheme === 'light'
    ? storedTheme
    : prefersDark ? 'dark' : 'light'

const language = localStorage.getItem('nyayamarga-language')
document.documentElement.lang =
  ['en', 'kn', 'hi'].includes(language) ? language : 'en'
