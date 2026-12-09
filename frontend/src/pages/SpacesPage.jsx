import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import AlarmPanel from '../components/AlarmPanel.jsx'
import SpaceCard from '../components/SpaceCard.jsx'
import SpaceForm from '../components/SpaceForm.jsx'
import { BellIcon, GridIcon, PlusIcon, UnlockIcon, UsersIcon } from '../components/icons.jsx'
import { useLiveFeed, useServerNow } from '../live.js'

// Four numbers across the top, so the whole site can be read at a glance
function SiteSummary({ spaces }) {
  const openPermits = spaces.filter((space) => space.is_open).length
  const peopleInside = spaces.reduce((total, space) => total + space.active_entries.length, 0)
  const alarms = spaces.reduce((total, space) => total + space.open_alarms.length, 0)
  const stats = [
    { label: 'Spaces', value: spaces.length, icon: <GridIcon /> },
    { label: 'Permits open', value: openPermits, icon: <UnlockIcon size={18} /> },
    { label: 'People inside', value: peopleInside, icon: <UsersIcon /> },
    { label: 'Alarms', value: alarms, icon: <BellIcon />, danger: alarms > 0 },
  ]
  return (
    <dl className="summary">
      {stats.map((stat) => (
        <div key={stat.label} className={`summary-item ${stat.danger ? 'summary-danger' : ''}`}>
          <span className="summary-icon">{stat.icon}</span>
          <dt>{stat.label}</dt>
          <dd>{stat.value}</dd>
        </div>
      ))}
    </dl>
  )
}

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
        <div>
          <p className="eyebrow">Site overview</p>
          <div className="title-row">
            <h1>Confined spaces</h1>
            <span className={`badge ${connection === 'live' ? 'feed-live' : 'feed-lost'}`}>
              <span className="status-dot" aria-hidden="true" />
              {connection === 'live' ? 'Live' : 'Reconnecting…'}
            </span>
          </div>
        </div>
        {canManage && editing !== 'new' && (
          <button className="primary" onClick={() => setEditing('new')}>
            <PlusIcon />
            New space
          </button>
        )}
      </div>

      <SiteSummary spaces={spaces} />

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
