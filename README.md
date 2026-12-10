# SiteWatch

[![Tests](https://github.com/kyrianlucas/sitewatch/actions/workflows/tests.yml/badge.svg)](https://github.com/kyrianlucas/sitewatch/actions/workflows/tests.yml)

Real-time confined space entry monitoring for oil and gas sites: who is inside,
what the air is like, and an alarm the moment either one goes wrong.

> **Portfolio project, not certified safety equipment.** The gas limits are based on
> OSHA rules (see [Gas limits](#gas-limits)), but nothing here has been tested or
> approved for real work. Never use it to decide whether a space is safe to enter.

<!-- SCREENSHOT: replace this line with a GIF of an H2S alarm starting, flashing and
     being acknowledged. Save it as docs/demo.gif and use: ![Demo](docs/demo.gif) -->
> **Demo GIF goes here:** an H2S alarm starting, flashing, and being acknowledged.

## The problem

Tanks, vessels and pits on an oil and gas site are *confined spaces*. Gases such as
hydrogen sulphide (H2S) build up in them, and too little oxygen can knock someone out
in seconds. So nobody goes in without a permit, and a **safety watch** (attendant)
stays at the entrance the whole time. The attendant:

- keeps count of who is inside and since when,
- checks on each person at a set interval,
- watches a gas monitor, and orders everyone out if a reading goes bad.

Much of this is still done with a clipboard and a handheld monitor. I have worked as a
safety watch, and SiteWatch is the tool I wanted: one screen showing every space, the
live gas levels, the people inside, and loud, unmissable alarms.

## Features

**Permits and people**
- Supervisors create confined spaces, each with its own permit, maximum number of
  entrants, check-in interval and gas limits.
- Attendants record each worker going in and coming out, with times and a live count.
- Entry is refused when the permit is closed, the space is full, the person is already
  inside another space, or the space has an alarm. **Exits are always allowed.**
- A countdown shows when each worker's next check is due. "Confirm OK" restarts it.

**Live gas monitoring**
- H2S, O2, LEL and CO readings every 2 seconds, from a simulator that stands in for
  real gas monitors.
- Every open page updates instantly over a WebSocket: readings, permits and people
  inside. No refreshing.

**Alarms**
- Gas alarms use each space's own limits: H2S, LEL and CO at or above the limit, and
  O2 below the minimum or above the maximum.
- **Overdue check-in** alarm when a worker's check is late.
- **Lost sensor** alarm when no reading has arrived for 10 seconds.
- Alarms flash, sound a two-tone beep, change the browser tab title, and are logged.
- While an alarm waits to be acknowledged, the edges of the whole screen flash red in
  time with the beep, so it is seen even when scrolled down to another space.
- **One alarm per event**, with a start, an end and the worst level reached, rather
  than one alarm per reading.
- **Acknowledge** silences the sound but does not end the alarm. An alarm stays on
  screen until it has ended *and* someone has acknowledged it.
- If the server cannot be reached, the page says so plainly and lets the attendant
  mute the sound until it reconnects.

**Audit log**
- Every change is recorded: permits, entries, check-ins, exits, alarms, accounts.
- Supervisors can filter it by space, event and date, and download it as a CSV file.
- **Append-only:** the database itself refuses to change or delete a log entry.

**Look and feel**
- Bright colours by default, and a dark mode for night shifts or dim rooms, switched
  with the moon/sun button. The browser remembers the choice.
- Works on phones: the layout narrows to one column and the header scrolls away.
- People who turn off animations in their computer's settings get steady colours
  instead of flashing.

**Accounts**
- Two roles: *attendant* (record entries, acknowledge alarms) and *supervisor*
  (everything, plus spaces, users and the audit log).
- Supervisors can add accounts, reset passwords and turn accounts off.
- Anyone can change their own password.

<!-- SCREENSHOTS: add these images to docs/screenshots/ and replace the list below with
     ![Spaces page](docs/screenshots/spaces.png) and so on. -->
> **Screenshots go here:**
> 1. Spaces page with live gas readings and a worker inside (`docs/screenshots/spaces.png`)
> 2. An H2S alarm, flashing (`docs/screenshots/alarm.png`)
> 3. The audit log with filters (`docs/screenshots/audit.png`)

## How it works

```mermaid
flowchart TB
    browser["Browser<br/>React + Vite"]
    sim["Gas monitor simulator<br/>Python"]

    subgraph backend["Backend: FastAPI"]
        api["REST API<br/>login, permits, entries, alarms, audit"]
        sensors["Sensor API<br/>X-Sensor-Key"]
        watcher["Alarm watcher<br/>checks every second"]
        rules["Safety rules<br/>permits, entries, alarms"]
        hub["Live hub"]
    end

    db[("PostgreSQL")]

    browser -- "HTTPS requests" --> api
    sim -- "reading every 2 s" --> sensors
    api --> rules
    sensors --> rules
    watcher --> rules
    rules -- "save" --> db
    rules -- "after each save" --> hub
    hub -- "WebSocket: every change, live" --> browser
```

1. **A reading arrives.** The simulator posts H2S, O2, LEL and CO levels with a secret
   sensor key. The backend saves the reading and checks it against that space's
   limits, starting or ending gas alarms, all in one database transaction.
2. **The clock is watched.** "No reading for 10 seconds" and "this worker's check is
   late" can't be spotted when something arrives, because nothing arrives. So a
   background thread checks every open permit once a second.
3. **Changes are pushed.** After each save, the live hub loads the newest copy of the
   space and sends it to every open page over a WebSocket. One worker handles these
   in order, so a page never ends up showing older data than what is saved.
4. **Two threads, one space.** A new reading and the watcher could try to change the
   same space's alarms at once. Both lock the space's database row first
   (`SELECT ... FOR UPDATE`), so they take turns. As a backup, a unique index means
   the database refuses two running alarms of the same kind.

### Built with

| Part | Tools |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, Pydantic, Argon2 |
| Database | PostgreSQL 17 |
| Frontend | React 19, Vite |
| Live updates | WebSockets |
| Tests | pytest (300+ tests, run against a real PostgreSQL) |
| Running it | Docker Compose |
| CI | GitHub Actions: backend tests and frontend build on every push |

### Project layout

```
backend/
  app/
    main.py          the FastAPI app, and the watcher starting with it
    models.py        database tables
    schemas.py       the shape of data going in and out, with validation
    limits.py        default gas limits, and how far they may be changed
    alarms.py        the alarm rules
    watcher.py       the background thread for clock-based alarms
    live.py          the hub that pushes changes over WebSockets
    simulator.py     the pretend gas monitors
    routers/         one file per group of API routes
  alembic/versions/  database migrations, one per change to the tables
  tests/             pytest tests
frontend/src/
  pages/             one file per page
  components/        pieces of the page: space cards, gas tiles, alarm panel
  live.js            the WebSocket connection, reconnecting by itself
  alarmSound.js      the alarm beep, made in the browser
  theme.js           bright or dark mode, remembered in the browser
  index.css          every style; all colours are named once per theme at the top
```

## Run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) and Git.

1. Get the code and make your settings file:

   ```
   git clone https://github.com/kyrianlucas/sitewatch.git
   cd sitewatch
   cp .env.example .env
   ```

2. Open `.env` and change **every** `change-me`: the database password, the two
   starting account passwords (at least 10 characters) and the sensor key (at least
   20 characters). One way to make a random value:
   `python -c "import secrets; print(secrets.token_urlsafe(32))"`

3. Start everything: the database, backend, frontend and simulator.

   ```
   docker compose up --build
   ```

4. Open http://localhost:5173 and log in as `supervisor` or `attendant`, using the
   passwords you put in `.env`.

The two starting accounts are only created when the database has no users. To start
completely fresh, run `docker compose down -v`, which **deletes all data**.

### Try the alarms

Create a space and open its permit. Then, in a second terminal, start a danger event.
Leave out `--space` to affect every space. Events: `h2s`, `o2-low`, `o2-high`,
`lel`, `co`.

```
docker compose exec simulator python -m app.simulator danger h2s --space "Tank 7"
docker compose exec simulator python -m app.simulator silence --space "Tank 7"
docker compose exec simulator python -m app.simulator calm
```

`silence` stops the readings, as if the monitor had failed. `calm` ends everything.
For an overdue check-in alarm, set a space to check in every 1 minute and record an
entry. If the browser shows **Turn on alarm sound**, click it: browsers only allow
sound after you have clicked something on the page.

### Run the tests

```
docker compose run --rm backend pytest
```

The tests use their own database (the normal name plus `_test`), so they never touch
your data. API documentation is at http://localhost:8000/api/docs while the app runs.

## Gas limits

Each space has its own limits. A supervisor can make them stricter, but never looser
than these outer values, so a typing mistake (100 instead of 10) cannot quietly turn
an alarm off.

| Gas | Default alarm | Strictest allowed | Loosest allowed | Where the loosest value comes from |
|---|---|---|---|---|
| H2S | at or above 10 ppm | 1 ppm | 20 ppm | OSHA ceiling limit (29 CFR 1910.1000) |
| O2, too little | below 19.5% | 20.5% | 19.5% | OSHA "hazardous atmosphere" (29 CFR 1910.146) |
| O2, too much | above 23.5% | 21.5% | 23.5% | OSHA "hazardous atmosphere" (29 CFR 1910.146) |
| LEL (flammable gas) | at or above 10% | 1% | 10% | OSHA "hazardous atmosphere" (29 CFR 1910.146) |
| CO | at or above 35 ppm | 1 ppm | 50 ppm | OSHA exposure limit (29 CFR 1910.1000) |

Your own site, company or country may set stricter limits. Check before relying on these.

## Security

- **Passwords** are hashed with Argon2 and never logged. A wrong username takes as
  long to reject as a wrong password, so timing doesn't reveal which accounts exist.
- **Login sessions** use a random token in an `HttpOnly`, `Secure`, `SameSite=Strict`
  cookie. Only a SHA-256 hash of the token is stored, so a leaked database can't be
  used to log in.
- **Too many wrong passwords:** after 5 for one username, it must wait 5 minutes.
- **Every route needs a login**, except a short public list. A test checks this for
  every route the API has.
- **The live feed** checks the login and the website that opened it, and closes as soon
  as the user logs out or their account is turned off.
- **Gas monitors** use a separate key, compared in constant time.
- **CSV downloads** escape cells that a spreadsheet would run as a formula.
- **Secrets** live in `.env`, which is never committed. Containers run as non-root
  users, and ports are only open to this computer.

## What I'd build next

- **Several backend servers.** Live updates and login limits are kept in one
  process's memory. Running more than one server would need something shared, such as
  PostgreSQL `LISTEN/NOTIFY` or Redis.
- **Real gas monitors.** Read from actual devices (Bluetooth or Modbus) instead of the
  simulator, with one key per monitor rather than one shared key.
- **Tidying old readings.** About 43,000 readings a day per space are kept forever.
  Keep a summary and delete the details after 30 days, or use a time-series database.
- **A safer database account.** Give the app an account that may only add and read
  audit rows, so even a stolen app password cannot rewrite history.
- **Notifications** by text message or radio when an alarm goes unacknowledged.
- **Known workers**, with their training records, so a name is picked from a list rather
  than typed, and people without valid training can't be entered.
- **Production deployment** with HTTPS, a built frontend served by a web server, and
  backups.
- **Frontend tests** with Vitest and Playwright. Today only the backend has tests.

## Licence

No licence yet: all rights reserved. Please ask before reusing the code.
