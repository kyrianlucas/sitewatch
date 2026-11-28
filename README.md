# SiteWatch

Real-time confined space entry monitoring for industrial sites.

> Work in progress. This is a portfolio project, not certified safety equipment.

## Run it

1. Copy `.env.example` to `.env` and change all the passwords and the sensor key.
2. Run `docker compose up --build`.
3. Open http://localhost:5173 and log in as `supervisor` or `attendant`, with the passwords from your `.env`.

A simulator sends pretend gas readings for every space, every 2 seconds.

## Try the alarms

Open a permit, then start a danger event from a second terminal. Leave out
`--space` to affect every space. Events: `h2s`, `o2-low`, `o2-high`, `lel`, `co`.

```
docker compose exec simulator python -m app.simulator danger h2s --space "Tank 7"
docker compose exec simulator python -m app.simulator silence --space "Tank 7"
docker compose exec simulator python -m app.simulator calm
```

`silence` stops the readings, as if the gas monitor had failed. `calm` ends everything.
For an overdue check-in alarm, set a space to check in every 1 minute and record an entry.

## Run the tests

`docker compose run --rm backend pytest -v`
