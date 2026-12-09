import { useState } from 'react'
import { api } from '../api.js'
import Avatar from './Avatar.jsx'
import { CheckIcon, ExitIcon, PlusIcon } from './icons.jsx'

function clock(isoTime) {
  return new Date(isoTime).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

// 125000 milliseconds -> "2:05"
function minutesAndSeconds(milliseconds) {
  const totalSeconds = Math.floor(milliseconds / 1000)
  const seconds = String(totalSeconds % 60).padStart(2, '0')
  return `${Math.floor(totalSeconds / 60)}:${seconds}`
}

// Who is inside one space, and the buttons to record entries, exits and checks
export default function Occupants({ space, now, onChanged }) {
  const [workerName, setWorkerName] = useState('')
  const [error, setError] = useState('')
  // What is being saved right now: 'entry', or the id of an entry being changed
  const [busy, setBusy] = useState(null)

  const people = space.active_entries
  const full = people.length >= space.max_entrants
  const alarmBlocks = space.open_alarms.length > 0

  async function send(busyKey, path) {
    setBusy(busyKey)
    setError('')
    try {
      onChanged(await api(path.url, { method: 'POST', body: path.body }))
      return true
    } catch (problem) {
      setError(problem.message)
      return false
    } finally {
      setBusy(null)
    }
  }

  async function recordEntry(event) {
    event.preventDefault()
    const saved = await send('entry', {
      url: `/spaces/${space.id}/entries`,
      body: { worker_name: workerName },
    })
    if (saved) setWorkerName('')
  }

  const intervalMs = space.check_in_minutes * 60 * 1000

  return (
    <section className="occupants" aria-label={`People inside ${space.name}`}>
      <div className="occupants-heading">
        <h3>People inside</h3>
        <span className="occupancy">
          <span className="occupancy-slots" aria-hidden="true">
            {Array.from({ length: space.max_entrants }, (_, index) => (
              <span key={index} className={index < people.length ? 'taken' : undefined} />
            ))}
          </span>
          <strong>{people.length}</strong> / {space.max_entrants}
        </span>
      </div>

      {people.length > 0 && (
        <ul>
          {people.map((entry) => {
            // Worked out here, every second, so the countdown moves without the server
            const timeLeft = Date.parse(entry.check_due_at) - now
            const overdue = timeLeft <= 0
            const left = Math.min(100, Math.max(0, (timeLeft / intervalMs) * 100))
            const soon = !overdue && left < 25
            return (
              <li
                key={entry.id}
                className={`person ${overdue ? 'overdue' : soon ? 'due-soon' : ''}`}
              >
                <div className="person-main">
                  <Avatar name={entry.worker_name} />
                  <div className="person-text">
                    <strong>{entry.worker_name}</strong>
                    <span className="muted small">
                      In since {clock(entry.entered_at)} · check due {clock(entry.check_due_at)}
                    </span>
                  </div>
                  <div className="countdown">
                    <span className="countdown-label">{overdue ? 'Late by' : 'Next check'}</span>
                    <span className="countdown-time">
                      {minutesAndSeconds(overdue ? -timeLeft : timeLeft)}
                    </span>
                  </div>
                </div>
                <div className="countdown-bar" aria-hidden="true">
                  <span style={{ width: `${overdue ? 100 : left}%` }} />
                </div>
                {overdue && <span className="badge badge-danger">Check overdue</span>}
                <div className="actions">
                  <button
                    onClick={() => send(entry.id, { url: `/entries/${entry.id}/check-in` })}
                    disabled={busy !== null}
                  >
                    <CheckIcon />
                    Confirm OK
                  </button>
                  <button
                    onClick={() => send(entry.id, { url: `/entries/${entry.id}/exit` })}
                    disabled={busy !== null}
                  >
                    <ExitIcon />
                    Record exit
                  </button>
                </div>
              </li>
            )
          })}
        </ul>
      )}

      {!space.is_open && <p className="entry-note">Permit closed: no entry allowed.</p>}
      {space.is_open && alarmBlocks && (
        <p className="entry-note entry-blocked">Entry blocked until the alarms are dealt with.</p>
      )}
      {space.is_open && !alarmBlocks && full && (
        <p className="entry-note">Full: no more entries until someone exits.</p>
      )}
      {space.is_open && !alarmBlocks && !full && (
        <form className="entry-form" onSubmit={recordEntry}>
          <label>
            Worker name
            <input
              value={workerName}
              onChange={(event) => setWorkerName(event.target.value)}
              maxLength={100}
              autoComplete="off"
              required
            />
          </label>
          <button className="primary" disabled={busy !== null}>
            <PlusIcon />
            {busy === 'entry' ? 'Saving…' : 'Record entry'}
          </button>
        </form>
      )}

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  )
}
