import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { DownloadIcon } from '../components/icons.jsx'

// Plain words for each kind of event. The keys match ACTIONS in backend/app/audit.py.
const ACTION_NAMES = {
  user_created: 'Account created',
  user_deactivated: 'Account turned off',
  user_reactivated: 'Account turned on',
  password_changed: 'Password changed',
  password_reset: 'Password reset',
  space_created: 'Space created',
  space_updated: 'Space edited',
  permit_opened: 'Permit opened',
  permit_closed: 'Permit closed',
  worker_entered: 'Worker went in',
  worker_checked_in: 'Worker confirmed OK',
  worker_exited: 'Worker came out',
  alarm_started: 'Alarm started',
  alarm_acknowledged: 'Alarm acknowledged',
  alarm_cleared: 'Alarm ended',
}

// A colour for each group of events, so alarms and entries stand out in a long list
function category(action) {
  if (action.startsWith('alarm_')) return 'alarm'
  if (action.startsWith('worker_')) return 'worker'
  if (action.startsWith('permit_') || action.startsWith('space_')) return 'permit'
  return 'account'
}

// A short sentence from an event's details
function describe(event) {
  const details = event.details
  switch (event.action) {
    case 'user_created':
      return `${details.full_name} (${details.username}), ${details.role}`
    case 'user_deactivated':
    case 'user_reactivated':
    case 'password_reset':
      return details.username
    case 'space_created':
      return `${details.location}. Up to ${details.max_entrants} people, check every ${details.check_in_minutes} min`
    case 'space_updated':
      return Object.entries(details)
        .map(([field, { from, to }]) => `${field.replaceAll('_', ' ')}: ${from} → ${to}`)
        .join(', ')
    case 'worker_entered':
    case 'worker_checked_in':
      return details.worker_name
    case 'worker_exited':
      return `${details.worker_name}, inside ${details.minutes_inside} min`
    case 'alarm_started':
    case 'alarm_acknowledged':
      return details.message
    case 'alarm_cleared': {
      let text = `${details.message}. Ended: ${details.reason}, after ${details.seconds}s`
      if (details.worst_level !== undefined) text += `. Worst level ${details.worst_level}`
      return text
    }
    default:
      return ''
  }
}

// The filters, as the query string the backend expects. Dates from the date
// boxes are whole days in this computer's time zone.
function toQuery({ spaceId, action, fromDate, toDate }) {
  const query = new URLSearchParams()
  if (spaceId) query.set('space_id', spaceId)
  if (action) query.set('action', action)
  if (fromDate) query.set('since', new Date(`${fromDate}T00:00`).toISOString())
  if (toDate) {
    const dayAfter = new Date(`${toDate}T00:00`)
    dayAfter.setDate(dayAfter.getDate() + 1) // "until" is not included, so use the next midnight
    query.set('until', dayAfter.toISOString())
  }
  return query
}

const NO_FILTERS = { spaceId: '', action: '', fromDate: '', toDate: '' }

export default function AuditPage() {
  const [filters, setFilters] = useState(NO_FILTERS)
  const [spaces, setSpaces] = useState([])
  const [events, setEvents] = useState(null)
  const [nextBeforeId, setNextBeforeId] = useState(null)
  const [error, setError] = useState('')
  const [loadingMore, setLoadingMore] = useState(false)

  useEffect(() => {
    api('/spaces')
      .then(setSpaces)
      .catch(() => {}) // the space filter is optional; the log itself still works
  }, [])

  // Load the first page again whenever a filter changes
  useEffect(() => {
    let stillWanted = true // ignore answers that arrive after the filters changed again
    setEvents(null)
    setError('')
    api(`/audit?${toQuery(filters)}`)
      .then((page) => {
        if (!stillWanted) return
        setEvents(page.events)
        setNextBeforeId(page.next_before_id)
      })
      .catch((problem) => stillWanted && setError(problem.message))
    return () => {
      stillWanted = false
    }
  }, [filters])

  async function loadMore() {
    setLoadingMore(true)
    try {
      const query = toQuery(filters)
      query.set('before_id', nextBeforeId)
      const page = await api(`/audit?${query}`)
      setEvents((current) => [...current, ...page.events])
      setNextBeforeId(page.next_before_id)
    } catch (problem) {
      setError(problem.message)
    } finally {
      setLoadingMore(false)
    }
  }

  function change(event) {
    setFilters({ ...filters, [event.target.name]: event.target.value })
  }

  return (
    <section className="card">
      <div className="page-heading">
        <div>
          <p className="eyebrow">Supervisor</p>
          <h1>Audit log</h1>
        </div>
        {/* An ordinary link: the browser downloads the file, sending the login cookie */}
        <a className="button-link" href={`/api/audit/export.csv?${toQuery(filters)}`} download>
          <DownloadIcon />
          Download CSV
        </a>
      </div>
      <p className="muted">
        Everything that happened, newest first. Entries can never be changed or deleted.
      </p>

      <div className="filters">
        <label>
          Space
          <select name="spaceId" value={filters.spaceId} onChange={change}>
            <option value="">All spaces</option>
            {spaces.map((space) => (
              <option key={space.id} value={space.id}>
                {space.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Event
          <select name="action" value={filters.action} onChange={change}>
            <option value="">All events</option>
            {Object.entries(ACTION_NAMES).map(([action, name]) => (
              <option key={action} value={action}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          From
          <input type="date" name="fromDate" value={filters.fromDate} onChange={change} />
        </label>
        <label>
          To
          <input type="date" name="toDate" value={filters.toDate} onChange={change} />
        </label>
        <button onClick={() => setFilters(NO_FILTERS)} disabled={filters === NO_FILTERS}>
          Clear filters
        </button>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {events === null && !error && <p>Loading…</p>}
      {events?.length === 0 && <p className="muted">No events match these filters.</p>}

      {events?.length > 0 && (
        <div className="table-scroll">
          <table className="audit-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Event</th>
                <th>By</th>
                <th>Space</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id} className={event.action === 'alarm_started' ? 'audit-alarm' : ''}>
                  <td className="nowrap audit-time">
                    {new Date(event.created_at).toLocaleString()}
                  </td>
                  <td>
                    <span className={`event event-${category(event.action)}`}>
                      {ACTION_NAMES[event.action] ?? event.action}
                    </span>
                  </td>
                  <td>{event.actor_name}</td>
                  <td>{event.space_name ?? ''}</td>
                  <td>{describe(event)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {nextBeforeId && (
        <button onClick={loadMore} disabled={loadingMore}>
          {loadingMore ? 'Loading…' : 'Load older events'}
        </button>
      )}
    </section>
  )
}
