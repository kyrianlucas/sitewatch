# SiteWatch

Real-time confined space entry monitoring for industrial sites.

> Work in progress. This is a portfolio project, not certified safety equipment.

## Run it

1. Copy `.env.example` to `.env` and change all the passwords and the sensor key.
2. Run `docker compose up --build`.
3. Open http://localhost:5173 and log in as `supervisor` or `attendant`, with the passwords from your `.env`.

A simulator sends pretend gas readings for every space, every 2 seconds.
To see what a lost sensor looks like, run `docker compose stop simulator`,
and `docker compose start simulator` to bring it back.

## Run the tests

`docker compose run --rm backend pytest -v`
