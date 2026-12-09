import { useEffect, useState } from 'react'
import { api } from '../api.js'
import Avatar from '../components/Avatar.jsx'

const EMPTY_FORM = { full_name: '', username: '', password: '', role: 'attendant' }

function byUsername(a, b) {
  return a.username.localeCompare(b.username)
}

// The buttons on one row: reset a forgotten password, or turn the account off/on
function UserActions({ user, onChanged }) {
  const [resetting, setResetting] = useState(false)
  const [newPassword, setNewPassword] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  async function run(action, done) {
    setBusy(true)
    setMessage('')
    try {
      await action()
      done()
    } catch (problem) {
      setMessage(problem.message)
    } finally {
      setBusy(false)
    }
  }

  function resetPassword(event) {
    event.preventDefault()
    run(
      () => api(`/users/${user.id}/password`, { method: 'POST', body: { new_password: newPassword } }),
      () => {
        setResetting(false)
        setNewPassword('')
        setMessage(`Password reset. Give it to ${user.full_name} in person.`)
      },
    )
  }

  function toggleActive() {
    const action = user.is_active ? 'deactivate' : 'reactivate'
    if (user.is_active && !window.confirm(`Turn off ${user.full_name}'s account? They will be logged out.`)) {
      return
    }
    run(
      async () => onChanged(await api(`/users/${user.id}/${action}`, { method: 'POST' })),
      () => {},
    )
  }

  return (
    <div className="user-actions">
      <div className="actions">
        <button onClick={() => setResetting(!resetting)} disabled={busy}>
          Reset password
        </button>
        <button
          className={user.is_active ? 'danger' : undefined}
          onClick={toggleActive}
          disabled={busy}
        >
          {user.is_active ? 'Turn off' : 'Turn on'}
        </button>
      </div>
      {resetting && (
        <form className="entry-form" onSubmit={resetPassword}>
          <label>
            New password for {user.full_name}
            <input
              type="password"
              value={newPassword}
              onChange={(event) => setNewPassword(event.target.value)}
              minLength={10}
              maxLength={128}
              autoComplete="new-password"
              required
              autoFocus
            />
          </label>
          <button className="primary" disabled={busy}>
            Save
          </button>
        </form>
      )}
      {message && (
        <p className="small" role="status">
          {message}
        </p>
      )}
    </div>
  )
}

export default function UsersPage({ currentUser }) {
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

  function keep(changed) {
    setUsers((current) =>
      [...(current ?? []).filter((user) => user.id !== changed.id), changed].sort(byUsername),
    )
  }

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
      keep(created)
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
        <p className="eyebrow">Supervisor</p>
        <h1>Users</h1>
        <p className="muted">
          Accounts are turned off rather than deleted, so the audit log still shows who did what.
        </p>
        {users === null && !error && <p>Loading…</p>}
        {users && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Username</th>
                  <th>Role</th>
                  <th>Account</th>
                  <th>
                    <span className="visually-hidden">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {users.map((user) => (
                  <tr key={user.id} className={user.is_active ? undefined : 'muted'}>
                    <td>
                      <span className="user-name">
                        <Avatar name={user.full_name} size="small" />
                        {user.full_name}
                      </span>
                    </td>
                    <td>{user.username}</td>
                    <td>
                      <span className={`role role-${user.role}`}>{user.role}</span>
                    </td>
                    <td>
                      <span className={`account-state ${user.is_active ? 'on' : 'off'}`}>
                        <span className="status-dot" aria-hidden="true" />
                        {user.is_active ? 'On' : 'Turned off'}
                      </span>
                    </td>
                    <td>
                      {user.id === currentUser.id ? (
                        <span className="small">This is you</span>
                      ) : (
                        <UserActions user={user} onChanged={keep} />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <form className="card user-form" onSubmit={submit}>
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
