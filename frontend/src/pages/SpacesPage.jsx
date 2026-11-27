import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import SpaceCard from '../components/SpaceCard.jsx'
import SpaceForm from '../components/SpaceForm.jsx'

const REFRESH_EVERY_MS = 5000

export default function SpacesPage({ user }) {
  const [spaces, setSpaces] = useState(null)
  const [rules, setRules] = useState(null)
  const [error, setError] = useState('')
  // null (no form), 'new', or the id of the space being edited
  const [editing, setEditing] = useState(null)
  const canManage = user.role === 'supervisor'

  const load = useCallback(async () => {
    setError('')
    try {
      const [loadedSpaces, loadedRules] = await Promise.all([
        api('/spaces'),
        api('/spaces/limits'),
      ])
      setSpaces(loadedSpaces)
      setRules(loadedRules)
    } catch (problem) {
      setError(problem.message)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  // Ask for fresh data every few seconds, so the count of people inside stays
  // current. Phase 5 replaces this with live updates pushed by the server.
  const [lastUpdated, setLastUpdated] = useState(() => new Date())
  const [refreshFailed, setRefreshFailed] = useState(false)
  useEffect(() => {
    const timer = setInterval(async () => {
      try {
        setSpaces(await api('/spaces'))
        setLastUpdated(new Date())
        setRefreshFailed(false)
      } catch {
        // Keep showing the old list, but say clearly that it may be out of date
        setRefreshFailed(true)
      }
    }, REFRESH_EVERY_MS)
    return () => clearInterval(timer)
  }, [])

  // Add a new space to the list, or replace the old copy of an existing one
  function keep(saved) {
    setSpaces((current) =>
      [...current.filter((space) => space.id !== saved.id), saved].sort((a, b) =>
        a.name.localeCompare(b.name),
      ),
    )
  }

  function handleSaved(saved) {
    keep(saved)
    setEditing(null)
  }

  if (error) {
    return (
      <>
        <p className="error" role="alert">
          {error}
        </p>
        <button onClick={load}>Try again</button>
      </>
    )
  }
  if (!spaces || !rules) return <p>Loading…</p>

  return (
    <>
      <div className="page-heading">
        <h1>Confined spaces</h1>
        {canManage && editing !== 'new' && (
          <button className="primary" onClick={() => setEditing('new')}>
            New space
          </button>
        )}
      </div>

      {refreshFailed && (
        <p className="warning" role="alert">
          Cannot reach the server. This page may be out of date. Last updated at{' '}
          {lastUpdated.toLocaleTimeString()}.
        </p>
      )}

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
              canManage={canManage}
              onChanged={keep}
              onEdit={() => setEditing(space.id)}
            />
          ),
        )}
      </div>
    </>
  )
}
