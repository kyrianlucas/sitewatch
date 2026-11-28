import { useEffect, useState } from 'react'
import { api } from '../api.js'
import GasPanel from './GasPanel.jsx'
import Occupants from './Occupants.jsx'

export default function SpaceCard({ space, reading, now, canManage, onChanged, onEdit }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  // A message like "2 people are still inside" is out of date once the count changes
  const peopleInside = space.active_entries.length
  useEffect(() => {
    setError('')
  }, [peopleInside])

  async function togglePermit() {
    setBusy(true)
    setError('')
    try {
      const action = space.is_open ? 'close' : 'open'
      onChanged(await api(`/spaces/${space.id}/${action}`, { method: 'POST' }))
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  const alarmRunning = space.open_alarms.some((alarm) => alarm.cleared_at === null)

  return (
    <article className={`card space ${alarmRunning ? 'space-alarm' : ''}`}>
      <div className="space-heading">
        <h2>{space.name}</h2>
        <div className="badges">
          {alarmRunning && <span className="badge badge-danger">ALARM</span>}
          <span className={`badge ${space.is_open ? 'permit-open' : 'permit-closed'}`}>
            Permit {space.is_open ? 'open' : 'closed'}
          </span>
        </div>
      </div>
      <p className="muted">{space.location}</p>
      <dl>
        <div>
          <dt>Max entrants</dt>
          <dd>{space.max_entrants}</dd>
        </div>
        <div>
          <dt>Check in every</dt>
          <dd>{space.check_in_minutes} min</dd>
        </div>
      </dl>
      <GasPanel space={space} reading={reading} now={now} />
      <Occupants space={space} now={now} onChanged={onChanged} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {canManage && (
        <div className="actions">
          <button onClick={togglePermit} disabled={busy}>
            {space.is_open ? 'Close permit' : 'Open permit'}
          </button>
          <button onClick={onEdit}>Edit</button>
        </div>
      )}
    </article>
  )
}
