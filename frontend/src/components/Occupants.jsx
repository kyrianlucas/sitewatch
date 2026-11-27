import { useState } from 'react'
import { api } from '../api.js'

function clock(isoTime) {
  return new Date(isoTime).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

// Who is inside one space, and the buttons to record entries, exits and checks
export default function Occupants({ space, onChanged }) {
  const [workerName, setWorkerName] = useState('')
  const [error, setError] = useState('')
  // What is being saved right now: 'entry', or the id of an entry being changed
  const [busy, setBusy] = useState(null)

  const people = space.active_entries
  const full = people.length >= space.max_entrants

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

  return (
    <section className="occupants" aria-label={`People inside ${space.name}`}>
      <h3>
        Inside: {people.length} / {space.max_entrants}
      </h3>

      {people.length > 0 && (
        <ul>
          {people.map((entry) => (
            <li key={entry.id} className={entry.overdue ? 'overdue' : undefined}>
              <div>
                <strong>{entry.worker_name}</strong>
                {entry.overdue && <span className="badge badge-danger">Check overdue</span>}
                <div className="muted small">
                  In since {clock(entry.entered_at)} · next check due{' '}
                  {clock(entry.check_due_at)}
                </div>
              </div>
              <div className="actions">
                <button
                  onClick={() => send(entry.id, { url: `/entries/${entry.id}/check-in` })}
                  disabled={busy !== null}
                >
                  Confirm OK
                </button>
                <button
                  onClick={() => send(entry.id, { url: `/entries/${entry.id}/exit` })}
                  disabled={busy !== null}
                >
                  Record exit
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {!space.is_open && <p className="muted">Permit closed: no entry allowed.</p>}
      {space.is_open && full && <p className="muted">Full: no more entries until someone exits.</p>}
      {space.is_open && !full && (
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
