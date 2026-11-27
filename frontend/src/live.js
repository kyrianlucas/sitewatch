// The live feed: one WebSocket that the server pushes every change through.
import { useCallback, useEffect, useState } from 'react'
import { reportLoggedOut } from './api.js'

// Must match the backend (app/live.py)
const CLOSE_LOGGED_OUT = 4401
// Wait a little longer after each failed try, so a down server is not flooded
const RETRY_DELAYS_MS = [1000, 2000, 5000, 10000]

function byName(a, b) {
  return a.name.localeCompare(b.name)
}

// Add a space to the list, or replace the old copy of it
function withSpace(spaces, space) {
  return [...spaces.filter((old) => old.id !== space.id), space].sort(byName)
}

// Keep only the newest reading for each space
function withReading(readings, reading) {
  const current = readings[reading.space_id]
  if (current && Date.parse(current.recorded_at) > Date.parse(reading.recorded_at)) {
    return readings
  }
  return { ...readings, [reading.space_id]: reading }
}

export function useLiveFeed() {
  const [spaces, setSpaces] = useState(null)
  const [readings, setReadings] = useState({}) // space id -> newest reading
  // 'connecting' (first time), 'live', or 'lost' (trying to reconnect)
  const [connection, setConnection] = useState('connecting')
  const [lastMessageAt, setLastMessageAt] = useState(null)
  // How far the server's clock is ahead of this computer's, in milliseconds
  const [clockOffsetMs, setClockOffsetMs] = useState(0)

  useEffect(() => {
    let socket
    let retryTimer
    let failedTries = 0
    let stopped = false

    function connect() {
      const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
      socket = new WebSocket(`${scheme}://${window.location.host}/api/live`)

      socket.onmessage = (event) => {
        const message = JSON.parse(event.data)
        setLastMessageAt(new Date())
        if (message.type === 'snapshot') {
          // A full picture: replace everything we had
          failedTries = 0
          setClockOffsetMs(Date.parse(message.server_time) - Date.now())
          setSpaces([...message.spaces].sort(byName))
          setReadings(message.readings.reduce(withReading, {}))
          setConnection('live')
        } else if (message.type === 'space') {
          setSpaces((current) => current && withSpace(current, message.space))
        } else if (message.type === 'reading') {
          setReadings((current) => withReading(current, message.reading))
        }
      }

      socket.onclose = (event) => {
        if (stopped) return
        if (event.code === CLOSE_LOGGED_OUT) {
          reportLoggedOut()
          return
        }
        setConnection('lost')
        const delay = RETRY_DELAYS_MS[Math.min(failedTries, RETRY_DELAYS_MS.length - 1)]
        failedTries += 1
        retryTimer = setTimeout(connect, delay)
      }
    }

    connect()
    return () => {
      stopped = true
      clearTimeout(retryTimer)
      socket.close()
    }
  }, [])

  // For answers to our own requests, so the page updates even before the feed does
  const applySpace = useCallback((space) => {
    setSpaces((current) => withSpace(current ?? [], space))
  }, [])

  return { spaces, readings, connection, lastMessageAt, clockOffsetMs, applySpace }
}

// The server's current time, updated every second, for countdowns
export function useServerNow(clockOffsetMs) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  return now + clockOffsetMs
}
