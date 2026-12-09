import { useEffect, useState } from 'react'
import { api } from '../api.js'
import GasPanel from './GasPanel.jsx'
import Occupants from './Occupants.jsx'
import { ClockIcon, EditIcon, LockIcon, PinIcon, UnlockIcon, UsersIcon } from './icons.jsx'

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

  const state = alarmRunning ? 'alarm' : space.is_open ? 'open' : 'closed'

  return (
    <article className={`card space space-${state}`}>
      <div className="space-heading">
        <div>
          <h2>{space.name}</h2>
          <p className="space-location">
            <PinIcon />
            {space.location}
          </p>
        </div>
        <div className="badges">
          {alarmRunning && <span className="badge badge-danger">ALARM</span>}
          <span className={`badge ${space.is_open ? 'permit-open' : 'permit-closed'}`}>
            {space.is_open ? <UnlockIcon size={13} /> : <LockIcon size={13} />}
            Permit {space.is_open ? 'open' : 'closed'}
          </span>
        </div>
      </div>
      <ul className="space-facts">
        <li>
          <UsersIcon size={14} />
          Up to {space.max_entrants} {space.max_entrants === 1 ? 'person' : 'people'}
        </li>
        <li>
          <ClockIcon />
          Check every {space.check_in_minutes} min
        </li>
      </ul>
      <GasPanel space={space} reading={reading} now={now} />
      <Occupants space={space} now={now} onChanged={onChanged} />
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {canManage && (
        <div className="actions space-actions">
          <button onClick={togglePermit} disabled={busy}>
            {space.is_open ? <LockIcon /> : <UnlockIcon />}
            {space.is_open ? 'Close permit' : 'Open permit'}
          </button>
          <button onClick={onEdit}>
            <EditIcon />
            Edit
          </button>
        </div>
      )}
    </article>
  )
}
