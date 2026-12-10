import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { useAlarmSound } from '../alarmSound.js'
import { CheckIcon, SirenIcon } from './icons.jsx'

function clock(isoTime) {
  return new Date(isoTime).toLocaleTimeString()
}

function AlarmRow({ alarm, spaceName, onChanged }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const running = alarm.cleared_at === null

  async function acknowledge() {
    setBusy(true)
    setError('')
    try {
      onChanged(await api(`/alarms/${alarm.id}/acknowledge`, { method: 'POST' }))
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  let state = `Started ${clock(alarm.started_at)}`
  if (!running) state += ` · ended ${clock(alarm.cleared_at)}`
  if (alarm.acknowledged_at) state += ` · acknowledged by ${alarm.acknowledged_by_name}`

  return (
    <li className={running ? 'alarm-running' : 'alarm-ended'}>
      <div>
        <span className="alarm-state">{running ? 'Active' : 'Ended'}</span>
        <strong>{spaceName}</strong>: {alarm.message}
        {alarm.worst_level !== null && alarm.worst_level !== alarm.start_level && (
          <span>
            {' '}
            (worst so far {alarm.worst_level}
            {['h2s_high', 'co_high'].includes(alarm.kind) ? ' ppm' : '%'})
          </span>
        )}
        <div className="small">{state}</div>
        {error && <div className="small">{error}</div>}
      </div>
      {!alarm.acknowledged_at && (
        <button className="acknowledge" onClick={acknowledge} disabled={busy}>
          <CheckIcon />
          Acknowledge
        </button>
      )}
    </li>
  )
}

// Every alarm that needs attention, from every space, at the top of the page
export default function AlarmPanel({ spaces, connected, onChanged }) {
  const alarms = spaces
    .flatMap((space) => space.open_alarms.map((alarm) => ({ alarm, spaceName: space.name })))
    .sort((a, b) => a.alarm.started_at.localeCompare(b.alarm.started_at))
  const needsAcknowledging = alarms.some(({ alarm }) => !alarm.acknowledged_at)

  // Without the server, nobody can acknowledge, so the sound would never stop.
  // Allow muting it here, until the connection comes back.
  const [mutedOffline, setMutedOffline] = useState(false)
  useEffect(() => {
    if (connected) setMutedOffline(false)
  }, [connected])

  const { blocked, allowSound } = useAlarmSound(needsAcknowledging && !mutedOffline)

  // Show it in the browser tab too, in case the page is hidden behind another one
  useEffect(() => {
    if (!needsAcknowledging) return undefined
    const normalTitle = document.title
    document.title = 'ALARM · SiteWatch'
    return () => {
      document.title = normalTitle
    }
  }, [needsAcknowledging])

  if (alarms.length === 0) return null

  return (
    <>
      {/* Red flashes around the edge of the whole screen, in time with the beeps,
          so the alarm is seen even while scrolled down to another space */}
      {needsAcknowledging && <div className="alarm-screen" aria-hidden="true" />}
      <section
        className={`alarm-panel ${needsAcknowledging ? 'alarm-flashing' : ''}`}
        aria-label="Alarms"
      >
        <div className="alarm-heading">
          <span className="alarm-icon">
            <SirenIcon />
          </span>
          <h2>
            {alarms.length} alarm{alarms.length === 1 ? '' : 's'}
            {needsAcknowledging ? ': acknowledge to silence' : ''}
          </h2>
        </div>
        {!connected && (
          <div className="alarm-offline" role="alert">
            <p>
              <strong>Cannot reach the server.</strong> These alarms may be out of date, new
              alarms will not show, and Acknowledge will not work until it reconnects. Check the
              space in person.
            </p>
            {needsAcknowledging && !mutedOffline && (
              <button onClick={() => setMutedOffline(true)}>Mute until reconnected</button>
            )}
            {mutedOffline && <p className="small">Sound muted. It comes back when the server does.</p>}
          </div>
        )}
        {blocked && !mutedOffline && (
          <button className="primary" onClick={allowSound}>
            Turn on alarm sound
          </button>
        )}
        {/* role="alert" makes screen readers announce new alarms straight away */}
        <ul role="alert">
          {alarms.map(({ alarm, spaceName }) => (
            <AlarmRow key={alarm.id} alarm={alarm} spaceName={spaceName} onChanged={onChanged} />
          ))}
        </ul>
        <p className="small">
          An alarm stays here until the danger has ended and someone has acknowledged it. No one
          can enter a space while it has an alarm here, but people can always come out.
        </p>
      </section>
    </>
  )
}
