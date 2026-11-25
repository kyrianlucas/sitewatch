import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import SpaceCard from '../components/SpaceCard.jsx'
import SpaceForm from '../components/SpaceForm.jsx'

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
