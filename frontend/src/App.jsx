import { useCallback, useEffect, useState } from 'react'
import { api, setLoggedOutHandler } from './api.js'
import Avatar from './components/Avatar.jsx'
import {
  GridIcon,
  KeyIcon,
  ListIcon,
  LogOutIcon,
  LogoMark,
  MoonIcon,
  SunIcon,
  UsersIcon,
} from './components/icons.jsx'
import SystemStatus from './components/SystemStatus.jsx'
import { useTheme } from './theme.js'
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
  const { theme, toggleTheme } = useTheme()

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

  // One nav button. Supervisors see every page; attendants only see Spaces.
  function navButton(name, label, icon) {
    return (
      <button
        className="nav-link"
        aria-current={page === name ? 'page' : undefined}
        onClick={() => setPage(name)}
      >
        {icon}
        <span>{label}</span>
      </button>
    )
  }

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <LogoMark />
          <div>
            <strong>SiteWatch</strong>
            <span>Confined space monitor</span>
          </div>
        </div>
        {user && (
          <nav aria-label="Pages">
            {navButton('spaces', 'Spaces', <GridIcon />)}
            {user.role === 'supervisor' && (
              <>
                {navButton('audit', 'Audit log', <ListIcon />)}
                {navButton('users', 'Users', <UsersIcon />)}
              </>
            )}
          </nav>
        )}
        <SystemStatus />
        <button
          className="icon-button"
          onClick={toggleTheme}
          aria-pressed={theme === 'dark'}
          title={theme === 'dark' ? 'Switch to bright colours' : 'Switch to dark mode'}
        >
          {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
          <span className="visually-hidden">Dark mode</span>
        </button>
        {user && (
          <div className="account">
            <div className="who">
              <Avatar name={user.full_name} size="small" />
              <div>
                <strong>{user.full_name}</strong>
                <span className={`role role-${user.role}`}>{user.role}</span>
              </div>
            </div>
            <button
              className="icon-button"
              aria-current={page === 'password' ? 'page' : undefined}
              onClick={() => setPage('password')}
              title="Change password"
            >
              <KeyIcon />
              <span className="visually-hidden">Change password</span>
            </button>
            <button className="icon-button" onClick={logOut} title="Log out">
              <LogOutIcon />
              <span className="visually-hidden">Log out</span>
            </button>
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
