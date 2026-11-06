import { useEffect, useMemo, useState } from 'react'
import { ThemeContext } from './themeContext'

function readInitialTheme() {
  const stored = localStorage.getItem('nyayamarga-theme')
  if (stored === 'light' || stored === 'dark') return stored
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function PreferencesProvider({ children }) {
  const [theme, setTheme] = useState(readInitialTheme)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])

  function updateTheme(nextTheme) {
    setTheme(nextTheme)
    localStorage.setItem('nyayamarga-theme', nextTheme)
    document.documentElement.dataset.theme = nextTheme
  }

  const value = useMemo(() => ({ theme, setTheme: updateTheme }), [theme])
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}
