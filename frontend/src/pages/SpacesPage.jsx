import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import AlarmPanel from '../components/AlarmPanel.jsx'
import SpaceCard from '../components/SpaceCard.jsx'
import SpaceForm from '../components/SpaceForm.jsx'
import { useLiveFeed, useServerNow } from '../live.js'

export default function SpacesPage({ user }) {
  // Spaces and gas readings arrive through the live feed, as soon as they change
  const { spaces, readings, connection, lastMessageAt, clockOffsetMs, applySpace } =
    useLiveFeed()
  const now = useServerNow(clockOffsetMs)

  // The allowed limits for the form never change, so one ordinary request is enough
  const [rules, setRules] = useState(null)
  const [rulesError, setRulesError] = useState('')
  // null (no form), 'new', or the id of the space being edited
  const [editing, setEditing] = useState(null)
  const canManage = user.role === 'supervisor'

  const loadRules = useCallback(async () => {
    setRulesError('')
    try {
      setRules(await api('/spaces/limits'))
    } catch (problem) {
      setRulesError(problem.message)
    }
  }, [])

  useEffect(() => {
    loadRules()
  }, [loadRules])

  function handleSaved(saved) {
    applySpace(saved)
    setEditing(null)
  }

  if (rulesError) {
    return (
      <>
        <p className="error" role="alert">
          {rulesError}
        </p>
        <button onClick={loadRules}>Try again</button>
      </>
    )
  }
  if (!spaces || !rules) {
    return connection === 'lost' ? (
      <p className="warning" role="alert">
        Cannot reach the server. Trying again…
      </p>
    ) : (
      <p>Connecting…</p>
    )
  }

  return (
    <>
      <div className="page-heading">
        <div className="space-heading">
          <h1>Confined spaces</h1>
          <span className={`badge ${connection === 'live' ? 'feed-live' : 'feed-lost'}`}>
            {connection === 'live' ? 'Live' : 'Reconnecting…'}
          </span>
        </div>
        {canManage && editing !== 'new' && (
          <button className="primary" onClick={() => setEditing('new')}>
            New space
          </button>
        )}
      </div>

      {connection === 'lost' && (
        <p className="warning" role="alert">
          Live updates have stopped. Trying to reconnect. What you see is from{' '}
          {lastMessageAt.toLocaleTimeString()} and may be out of date.
        </p>
      )}

      <AlarmPanel spaces={spaces} connected={connection === 'live'} onChanged={applySpace} />

      {editing === 'new' && (
        <SpaceForm rules={rules} onSaved={handleSaved} onCancel={() => setEditing(null)} />
      )}

      {spaces.length === 0 && editing !== 'new' && (
        <p className="muted">
          {canManage
            ? 'No spaces yet. Add the first one with "New space".'
            : 'No spaces yet. A supervisor needs to add one.'}
        </p>
      )}

      <div className="space-grid">
        {spaces.map((space) =>
          editing === space.id ? (
            <SpaceForm
              key={space.id}
              space={space}
              rules={rules}
              onSaved={handleSaved}
              onCancel={() => setEditing(null)}
            />
          ) : (
            <SpaceCard
              key={space.id}
              space={space}
              reading={readings[space.id]}
              now={now}
              canManage={canManage}
              onChanged={applySpace}
              onEdit={() => setEditing(space.id)}
            />
          ),
        )}
      </div>
    </>
  )
}
