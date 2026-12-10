// Bright colours by default, with a dark mode for night shifts or dim rooms.
// The choice is saved in this browser, so it stays after a reload.
import { useCallback, useEffect, useState } from 'react'

const STORAGE_KEY = 'sitewatch-theme'

// The colour phone browsers use for their address bar, to match the top bar
const BAR_COLOURS = { vibrant: '#6d28d9', dark: '#090d12' }

function savedTheme() {
  try {
    return localStorage.getItem(STORAGE_KEY) === 'dark' ? 'dark' : 'vibrant'
  } catch {
    return 'vibrant' // some browsers block storage; just use the default
  }
}

export function useTheme() {
  const [theme, setTheme] = useState(savedTheme)

  useEffect(() => {
    // The stylesheet switches colours on <html data-theme="dark">
    if (theme === 'dark') document.documentElement.dataset.theme = 'dark'
    else delete document.documentElement.dataset.theme
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', BAR_COLOURS[theme])
    try {
      localStorage.setItem(STORAGE_KEY, theme)
    } catch {
      // Not saved, but the page still changes colour
    }
  }, [theme])

  const toggleTheme = useCallback(() => {
    setTheme((current) => (current === 'dark' ? 'vibrant' : 'dark'))
  }, [])

  return { theme, toggleTheme }
}
