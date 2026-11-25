import { useEffect, useState } from 'react'

const CHECK_EVERY_MS = 5000

const MESSAGES = {
  checking: 'Checking…',
  online: 'System online',
  offline: 'System offline: cannot reach the backend or database',
}

export default function App() {
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    async function checkHealth() {
      try {
        // Give up after a few seconds: no answer must not look like "online"
        const response = await fetch('/api/health', {
          signal: AbortSignal.timeout(4000),
        })
        setStatus(response.ok ? 'online' : 'offline')
      } catch {
        setStatus('offline')
      }
    }

    checkHealth()
    const timer = setInterval(checkHealth, CHECK_EVERY_MS)
    return () => clearInterval(timer)
  }, [])

  return (
    <main>
      <h1>SiteWatch</h1>
      <p>Confined space entry monitoring</p>
      <p className={`status status-${status}`} role="status">
        {MESSAGES[status]}
      </p>
    </main>
  )
}
