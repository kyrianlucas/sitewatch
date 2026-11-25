import { useEffect, useState } from 'react'
import { api } from '../api.js'

const EMPTY_FORM = { full_name: '', username: '', password: '', role: 'attendant' }

export default function UsersPage() {
  const [users, setUsers] = useState(null)
  const [form, setForm] = useState(EMPTY_FORM)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    api('/users')
      .then(setUsers)
      .catch((problem) => setError(problem.message))
  }, [])

  function change(event) {
    setForm({ ...form, [event.target.name]: event.target.value })
  }

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setSuccess('')
    try {
      const created = await api('/users', { method: 'POST', body: form })
      setUsers((current) =>
        [...(current ?? []), created].sort((a, b) => a.username.localeCompare(b.username)),
      )
      setForm(EMPTY_FORM)
      setSuccess(`Added ${created.full_name}.`)
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <section className="card">
        <h1>Users</h1>
        {users === null && !error && <p>Loading…</p>}
        {users && (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Username</th>
                <th>Role</th>
              </tr>
            </thead>
            <tbody>
              {users.map((user) => (
                <tr key={user.id}>
                  <td>{user.full_name}</td>
                  <td>{user.username}</td>
                  <td>
                    <span className="badge">{user.role}</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <form className="card" onSubmit={submit}>
        <h2>Add a user</h2>
        <label>
          Full name
          <input
            name="full_name"
            value={form.full_name}
            onChange={change}
            maxLength={100}
            autoComplete="off"
            required
          />
        </label>
        <label>
          Username
          <input
            name="username"
            value={form.username}
            onChange={change}
            minLength={3}
            maxLength={30}
            autoComplete="off"
            autoCapitalize="none"
            required
          />
        </label>
        <label>
          Password (at least 10 characters)
          <input
            type="password"
            name="password"
            value={form.password}
            onChange={change}
            minLength={10}
            maxLength={128}
            autoComplete="new-password"
            required
          />
        </label>
        <label>
          Role
          <select name="role" value={form.role} onChange={change}>
            <option value="attendant">Attendant</option>
            <option value="supervisor">Supervisor</option>
          </select>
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
        <button className="primary" disabled={busy}>
          {busy ? 'Adding…' : 'Add user'}
        </button>
      </form>
    </>
  )
}
