import { useState } from 'react'
import { api } from '../api.js'
import { BellIcon, LogoMark, UsersIcon, WindIcon } from '../components/icons.jsx'

export default function LoginPage({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(event) {
    event.preventDefault() // stop the browser reloading the page
    setBusy(true)
    setError('')
    try {
      onLogin(await api('/auth/login', { method: 'POST', body: { username, password } }))
    } catch (problem) {
      // 422 means the username could not exist, which is the same mistake to a person
      setError(problem.status === 422 ? 'Wrong username or password' : problem.message)
      setPassword('')
      setBusy(false)
    }
  }

  return (
    <div className="login">
      <section className="login-intro" aria-label="About SiteWatch">
        <LogoMark size={56} />
        <h1>
          Every entrant.
          <br />
          Every reading.
          <br />
          <span>Live.</span>
        </h1>
        <p>
          The safety watch's screen for confined space entry: who is inside, what the air is
          like, and an alarm the moment either goes wrong.
        </p>
        <ul>
          <li>
            <WindIcon size={20} />
            H2S, O2, LEL and CO every 2 seconds
          </li>
          <li>
            <UsersIcon size={20} />
            Entries, exits and check-in countdowns
          </li>
          <li>
            <BellIcon size={20} />
            Alarms you can't miss, and a log you can't change
          </li>
        </ul>
      </section>
      <form className="login-form" onSubmit={submit}>
        <h2>Log in</h2>
        <p className="muted">Use the account a supervisor gave you.</p>
        <label>
          Username
          <input
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            autoComplete="username"
            autoCapitalize="none"
            required
            autoFocus
          />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            required
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="primary wide" disabled={busy}>
          {busy ? 'Logging in…' : 'Log in'}
        </button>
      </form>
    </div>
  )
}
