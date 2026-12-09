import { useEffect, useState } from 'react'

const CHECK_EVERY_MS = 5000

const MESSAGES = {
  checking: 'Checking…',
  online: 'System online',
  offline: 'System offline',
}

export default function SystemStatus() {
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
    <span className={`status status-${status}`} role="status">
      <span className="status-dot" aria-hidden="true" />
      {MESSAGES[status]}
    </span>
  )
}
