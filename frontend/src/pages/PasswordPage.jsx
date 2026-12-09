import { useState } from 'react'
import { api } from '../api.js'

const EMPTY = { current_password: '', new_password: '', repeat: '' }

// Anyone can change their own password, after typing the current one
export default function PasswordPage() {
  const [form, setForm] = useState(EMPTY)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)

  function change(event) {
    setForm({ ...form, [event.target.name]: event.target.value })
  }

  async function submit(event) {
    event.preventDefault()
    setError('')
    setSuccess('')
    if (form.new_password !== form.repeat) {
      setError('The two new passwords are different')
      return
    }
    setBusy(true)
    try {
      await api('/auth/password', {
        method: 'POST',
        body: { current_password: form.current_password, new_password: form.new_password },
      })
      setForm(EMPTY)
      setSuccess('Password changed. Any other browsers logged in as you have been logged out.')
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="card narrow" onSubmit={submit}>
      <p className="eyebrow">Your account</p>
      <h1>Change password</h1>
      <p className="muted">Other browsers logged in as you will be logged out.</p>
      <label>
        Current password
        <input
          type="password"
          name="current_password"
          value={form.current_password}
          onChange={change}
          autoComplete="current-password"
          required
          autoFocus
        />
      </label>
      <label>
        New password (at least 10 characters)
        <input
          type="password"
          name="new_password"
          value={form.new_password}
          onChange={change}
          minLength={10}
          maxLength={128}
          autoComplete="new-password"
          required
        />
      </label>
      <label>
        New password again
        <input
          type="password"
          name="repeat"
          value={form.repeat}
          onChange={change}
          autoComplete="new-password"
          required
        />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {success && (
        <p className="success" role="status">
          {success}
        </p>
      )}
      <button className="primary wide" disabled={busy}>
        {busy ? 'Saving…' : 'Change password'}
      </button>
    </form>
  )
}
