import { useCallback, useEffect, useState } from 'react'
import { api, setLoggedOutHandler } from './api.js'
import SystemStatus from './components/SystemStatus.jsx'
import AuditPage from './pages/AuditPage.jsx'
import LoginPage from './pages/LoginPage.jsx'
import PasswordPage from './pages/PasswordPage.jsx'
import SpacesPage from './pages/SpacesPage.jsx'
import UsersPage from './pages/UsersPage.jsx'

export default function App() {
  const [user, setUser] = useState(null)
  // 'loading' until we know whether this browser is already logged in
  const [state, setState] = useState('loading')
  const [page, setPage] = useState('spaces')
  const [logoutError, setLogoutError] = useState('')

  const showLogin = useCallback(() => {
    setUser(null)
    setPage('spaces')
    setLogoutError('')
    setState('ready')
  }, [])

  const loadUser = useCallback(async () => {
    setState('loading')
    try {
      setUser(await api('/auth/me'))
      setState('ready')
    } catch (error) {
      // 401 just means "not logged in", so show the login page
      if (error.status === 401) showLogin()
      else setState('error')
    }
  }, [showLogin])

  useEffect(() => {
    setLoggedOutHandler(showLogin)
    loadUser()
  }, [showLogin, loadUser])

  async function logOut() {
    try {
      await api('/auth/logout', { method: 'POST' })
      showLogin()
    } catch {
      // Don't pretend to be logged out: the next person could use this account
      setLogoutError('Could not log out. You are still logged in.')
    }
  }

  return (
    <>
      <header className="topbar">
        <strong className="brand">SiteWatch</strong>
        {user && (
          <nav>
            <button
              className="link"
              aria-current={page === 'spaces' ? 'page' : undefined}
              onClick={() => setPage('spaces')}
            >
              Spaces
            </button>
            {user.role === 'supervisor' && (
              <>
                <button
                  className="link"
                  aria-current={page === 'audit' ? 'page' : undefined}
                  onClick={() => setPage('audit')}
                >
                  Audit log
                </button>
                <button
                  className="link"
                  aria-current={page === 'users' ? 'page' : undefined}
                  onClick={() => setPage('users')}
                >
                  Users
                </button>
              </>
            )}
          </nav>
        )}
        <SystemStatus />
        {user && (
          <div className="account">
            <span>
              {user.full_name} <span className="badge">{user.role}</span>
            </span>
            <button
              className="link"
              aria-current={page === 'password' ? 'page' : undefined}
              onClick={() => setPage('password')}
            >
              Change password
            </button>
            <button onClick={logOut}>Log out</button>
          </div>
        )}
      </header>
      <main>
        {logoutError && (
          <p className="error" role="alert">
            {logoutError}
          </p>
        )}
        {state === 'loading' && <p>Loading…</p>}
        {state === 'error' && (
          <>
            <p className="error" role="alert">
              Cannot reach the server.
            </p>
            <button onClick={loadUser}>Try again</button>
          </>
        )}
        {state === 'ready' && !user && <LoginPage onLogin={setUser} />}
        {state === 'ready' && user && page === 'spaces' && <SpacesPage user={user} />}
        {state === 'ready' && user?.role === 'supervisor' && page === 'audit' && <AuditPage />}
        {state === 'ready' && user?.role === 'supervisor' && page === 'users' && (
          <UsersPage currentUser={user} />
        )}
        {state === 'ready' && user && page === 'password' && <PasswordPage />}
      </main>
    </>
  )
}
