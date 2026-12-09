import { useState } from 'react'
import { api } from '../api.js'

function startingValues(space, rules) {
  const values = { name: space?.name ?? '', location: space?.location ?? '' }
  for (const [field, rule] of Object.entries(rules)) {
    values[field] = String(space ? space[field] : rule.default)
  }
  return values
}

// Used both to create a space (no `space` given) and to edit one
export default function SpaceForm({ space, rules, onSaved, onCancel }) {
  const [form, setForm] = useState(() => startingValues(space, rules))
  // The version when the form opened. Live updates may change `space` while
  // the form is open; the server uses this to spot that and refuse to overwrite.
  const [version] = useState(space?.version)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function change(event) {
    setForm({ ...form, [event.target.name]: event.target.value })
  }

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    const body = { name: form.name, location: form.location }
    // Boxes on a page always hold text, so turn the limits into numbers
    for (const field of Object.keys(rules)) body[field] = Number(form[field])
    try {
      const saved = space
        ? await api(`/spaces/${space.id}`, { method: 'PUT', body: { ...body, version } })
        : await api('/spaces', { method: 'POST', body })
      onSaved(saved)
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  return (
    <form className="card space-form" onSubmit={submit}>
      <p className="eyebrow">{space ? 'Edit space' : 'New space'}</p>
      <h2>{space ? space.name : 'Add a confined space'}</h2>
      <div className="fields">
        <label>
          Name
          <input
            name="name"
            value={form.name}
            onChange={change}
            maxLength={100}
            autoComplete="off"
            required
            autoFocus
          />
        </label>
        <label>
          Location
          <input
            name="location"
            value={form.location}
            onChange={change}
            maxLength={100}
            autoComplete="off"
            required
          />
        </label>
        {Object.entries(rules).map(([field, rule]) => (
          <label key={field}>
            {rule.label} ({rule.unit})
            <input
              type="number"
              name={field}
              value={form[field]}
              onChange={change}
              min={rule.lowest}
              max={rule.highest}
              step={rule.step}
              aria-describedby={`${field}-help`}
              required
            />
            <small id={`${field}-help`}>
              Allowed: {rule.lowest} to {rule.highest}
            </small>
          </label>
        ))}
      </div>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <div className="actions">
        <button className="primary" disabled={busy}>
          {busy ? 'Saving…' : 'Save'}
        </button>
        <button type="button" onClick={onCancel} disabled={busy}>
          Cancel
        </button>
      </div>
    </form>
  )
}
