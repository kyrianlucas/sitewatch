import { useEffect, useState } from 'react'
import { api } from '../api.js'
import Occupants from './Occupants.jsx'

export default function SpaceCard({ space, canManage, onChanged, onEdit }) {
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

  return (
    <article className="card space">
      <div className="space-heading">
        <h2>{space.name}</h2>
        <span className={`badge ${space.is_open ? 'permit-open' : 'permit-closed'}`}>
          Permit {space.is_open ? 'open' : 'closed'}
        </span>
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
        <div>
          <dt>H2S alarm</dt>
          <dd>≥ {space.h2s_max} ppm</dd>
        </div>
        <div>
          <dt>O2 alarm</dt>
          <dd>
            &lt; {space.o2_min}% or &gt; {space.o2_max}%
          </dd>
        </div>
        <div>
          <dt>LEL alarm</dt>
          <dd>≥ {space.lel_max}%</dd>
        </div>
        <div>
          <dt>CO alarm</dt>
          <dd>≥ {space.co_max} ppm</dd>
        </div>
      </dl>
      <Occupants space={space} onChanged={onChanged} />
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
