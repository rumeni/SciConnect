# SciConnect v2

Clean implementation of SciConnect as a modular monolith:

- React frontend (next stage)
- FastAPI backend
- PostgreSQL database
- SQLAlchemy 2 and Alembic

The old .NET/Angular solution is not a dependency of this project.

## Domain idea

The central resource is an institution capability. An institution owns concrete
instrument units, employs researchers and offers concrete analyses. An offered
analysis can use one or more instruments belonging to the same institution, can
be performed by one or more of its researchers, and can support one or more
target microorganisms.

This lets the API answer strict combinations such as:

- institution + instrument
- institution + analysis
- analysis + instrument used for that analysis
- analysis + researcher who performs it
- institution + analysis + instrument + microorganism + researcher

## Run with Docker

Copy `.env.example` to `.env`, change the password, then run:

```bash
docker compose up --build
```

The API container runs `alembic upgrade head` and then loads demo data before
serving, so a first `up` against an empty volume already has something to
search. Seeding is a no-op once the catalog holds any data, so restarts and
rebuilds never touch what is already there.

The seed creates twelve fictional Serbian institutions — virology, analytical
chemistry, molecular genetics, veterinary, environmental, food safety, clinical
microbiology, plant protection, biomedical imaging, water microbiology, soil
microbiology and pharmacy — with thirty instruments, twenty-two researchers,
twenty-five analysis offerings, sixteen target organisms and ten instrument and
analysis types, all wired together with explicit capability links. It
deliberately leaves loose ends too: instruments nobody has linked to an
offering, an organism nothing detects yet, and offerings with no targets.

Example domains and names use `example.org`; no seed record represents a real
institution or person, and the street addresses are invented.

To load it by hand, or to reload it after changing the data:

```bash
docker compose exec api python -m app.seed            # fill an empty catalogue
docker compose exec api python -m app.seed --reset    # empty it first, then fill
```

`--reset` deletes everything in the catalogue, including records added by hand,
and loads the demo data again.

To start with an empty database instead, set `APP_SEED_ON_STARTUP=false` in
`.env` (or the environment).

To get the demo data back after changing it, `python -m app.seed --reset` is
enough; discarding the volume also works and additionally resets the schema:

```bash
docker compose down -v && docker compose up --build
```

## Health checks

Two endpoints, answering different questions:

```bash
curl https://your-deployment/api/v1/health
curl https://your-deployment/api/v1/health/database
```

`/health` is liveness: the process is answering. It deliberately never touches
the database, so it stays cheap and does not fail during a database blip.

`/health/database` is readiness. It runs a query and reports what it found:

```json
{"driver": "psycopg", "database": "ok", "migration": "20260906_05", "institutions": 5}
```

- `driver` — which PostgreSQL driver the URL resolved to. Anything other than
  `psycopg` means the scheme was not rewritten;
- `migration` — the applied Alembic revision, or `null` when the database is
  reachable but has never been migrated;
- `institutions` — how many rows the catalogue holds, so an empty database is
  told apart from a broken one.

An unreachable database answers `503` with the error type only. The full
message stays in the service logs, because this endpoint is public and
connection errors name hosts and users.

Both endpoints also accept `HEAD` requests for uptime monitors such as
UptimeRobot. `HEAD /api/v1/health/database` performs the same database checks
as `GET`, returning `200` when reachable or `503` when unreachable, with no
response body. A reachable but unmigrated database still returns `200`;
use `GET` to inspect the migration and institution fields.

For public uptime monitoring, prefer `HEAD /api/v1/health`: this cheap liveness
endpoint is exempt from rate limiting. Optionally add a separate database
readiness monitor on `HEAD /api/v1/health/database` at a five-minute interval
to detect database outages. It is limited per client IP by
`APP_RATE_LIMIT_READINESS` (default `30/minute`), with GET and HEAD sharing
the same budget. `429` and `Retry-After` indicate exhausted request budget,
**not** a database outage; `503` signals a database failure. Adjust the
readiness budget to suit your monitoring schedule, and ensure
`APP_TRUSTED_PROXY_HOPS` matches the actual proxy/CDN chain, otherwise clients
may share a rate-limit identity. Monitor the frontend separately as well.

## Hosting

For a single server with your own domain (Hetzner or any VPS), follow
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). It uses `compose.prod.yaml`: Caddy
handles automatic HTTPS, writes require `APP_ADMIN_TOKEN`, every client gets a
rate limit, and the API refuses to start in production with an unsafe
configuration.

The API reads `DATABASE_URL`. Managed hosts inject a driverless URL such as
`postgresql://user:pass@host/db`. SQLAlchemy 2.0 reads that as psycopg2, which
this project does not install (it uses psycopg 3); 2.1 already picks psycopg.
The scheme is therefore rewritten to `postgresql+psycopg://` on startup, so a
host-supplied URL works unchanged whichever version is installed. The legacy
`postgres://` form is handled the same way, and any URL that already names a
driver is left alone.

Two things a host needs beyond the database:

- **outbound internet**, for address lookups when institutions are created. Set
  `APP_GEOCODING_ENABLED=false` if the host has no egress;
- **`APP_CORS_ORIGINS`** set to the deployed frontend's origin, otherwise the
  browser blocks every API call.

The container listens on port 8000. If the host expects the service to bind a
port it chooses, give it that port explicitly rather than relying on `$PORT`,
which the image's start command does not read.

### Deploying the frontend

`frontend/Dockerfile` has two stages. Compose builds `--target development`,
which runs the Vite dev server with hot reload. The default stage builds the
bundle and serves it with nginx, and that is what a host builds. The dev server
must never be the hosted entrypoint: it serves unminified sources and rejects
requests whose `Host` header it does not recognise, which is every request
behind a hosting provider's domain.

The hosted container needs one environment variable:

```
VITE_API_URL=https://your-api.onrender.com
```

It is applied at container start rather than baked into the bundle, so pointing
the frontend at a different API is a restart, not a rebuild. A trailing slash is
trimmed. The container listens on `$PORT` when the host sets one, and on 8080
otherwise.

Set `APP_CORS_ORIGINS` on the API service to this frontend's origin at the same
time, or the browser blocks every call.

## Removing data

Open any record and each connected record beside it carries a `Remove` button,
which asks what it is about to do before doing it. What "remove" means depends
on the relationship:

- a **connection** is severed and both records stay — an offering stops using an
  instrument, detecting an organism, or being performed by a researcher;
- an **owned record** is deleted, because its institution is part of the record
  rather than a link. Removing a researcher or an instrument from an institution
  deletes it, and the confirmation says so.

The **Add & connect** tab can also take things apart.

An analysis offering's panel lists its current connections, each with a
`Remove` button. Disconnecting removes only the relationship: the instrument
is still owned, the organism still in the catalogue, the researcher still
employed.

`Delete` beside a record's name in its panel removes the record outright. A
catalogue entry that something still depends on is refused, saying how many
records hold it. Deleting an
institution takes its instruments, offerings and researchers with it, so it is
refused first and then offers to cascade, reporting what went.

A researcher's institution is part of the researcher rather than a connection,
so someone who has left is removed by deleting them, or by giving them a status
other than `active` to keep the record of their past work.

## After changing dependencies

`node_modules` is a named volume, so it shadows whatever the image installed and
survives a rebuild. The frontend container therefore runs `npm install` on start,
which picks up anything added to `package.json`. After changing dependencies,
rebuild and recreate the container so that runs:

```bash
docker compose up -d --build frontend
```

Open:

- API documentation: http://localhost:8000/docs
- Health check: http://localhost:8000/api/v1/health
- React application: http://localhost:5173

Example strict combination search:

```text
GET /api/v1/capabilities/search?analysis_type_ids=1&instrument_type_ids=1&microorganism_ids=1&researcher_ids=1
```

Filters from different categories use `AND`. Multiple IDs inside one category
currently use `OR`.

Each filter only lists values that still match the other choices, so a
combination cannot be assembled that returns nothing. Selecting a researcher,
for example, narrows the institution list to the one that employs them and the
target organism list to the organisms their analyses detect. A filter with
nothing left to offer is disabled rather than silently empty.

## Look and feel

The interface follows the SciConnect stand branding: a deep navy ground with a
lit centre, connection blue for accents, and the psi mark beside the wordmark.

Every colour is a CSS custom property in `frontend/src/styles.css`, so the light
variant under `prefers-color-scheme: light` only restates the tokens. The mark
in `frontend/src/Logo.tsx` is drawn inline rather than shipped as two image
files: the psi paints itself with `currentColor`, so it is white on the dark
theme and navy on the light one, while the three heads always take the accent
blue.

## Searching by name

A search bar sits under the navigation on every tab. Type two or more
characters and it lists every record whose name contains them — institutions,
instrument and analysis types, individual instruments and offerings, target
organisms and researchers — each labelled with its kind and enough context to
tell near-identical names apart. Choosing one opens its detail view.

The list is keyboard navigable: arrows move, Enter opens, Escape closes.

## Exploring the results

Every name shown in a search result opens a detail view: the institution, each
instrument, each analysis offering, each target organism and each researcher.
The panel lists what that record is connected to, and those connections are
themselves clickable, so an instrument leads to the analyses that use it, an
analysis to its institution, organisms and researchers, and a researcher back
to their institution. `Back` walks the trail in reverse. A selected filter has
a `View details` link that opens the same view for the filtered entity.

An institution shows a zoomable map of its location, drawn with
[Leaflet](https://leafletjs.com) over OpenStreetMap tiles.

The position comes from the institution's street address. The address is looked
up once, when the institution is created, using OpenStreetMap's
[Nominatim](https://nominatim.openstreetmap.org) service, and the resulting
coordinates are stored on the record. Nothing is geocoded when the catalog is
browsed. An address that cannot be found still creates the institution; the form
says so, and the detail view shows a note instead of an empty map.

This means two outbound dependencies at runtime: map tiles from
`tile.openstreetmap.org` in the browser, and address lookups to
`nominatim.openstreetmap.org` from the API when an institution is created.
Everything else works offline against the local API. Set
`APP_GEOCODING_ENABLED=false` to skip lookups entirely.

Nominatim's [usage policy](https://operations.osmfoundation.org/policies/nominatim/)
allows at most one request per second and asks for an identifying
`User-Agent`. All lookups (the visitor's "search near an address" and
institution writes) share one budget: requests to the service start at least
`APP_GEOCODING_MIN_INTERVAL_SECONDS` apart (1 s), a lookup that would queue
longer than `APP_GEOCODING_MAX_WAIT_SECONDS` is turned away (503 on search, no
coordinates on a write), and a 429 or 503 from the service pauses lookups for
its `Retry-After`. Results are cached in memory: found places for a week, "no
match" for an hour. The per-visitor `APP_RATE_LIMIT_GEOCODE` still applies on
top.

The budget and cache live in the API process, which is why production runs
one worker. More workers or containers would each get their own budget; at
that point use a shared store, or point `APP_GEOCODING_URL` at a self-hosted
or commercial geocoder and set `APP_GEOCODING_USER_AGENT` for your deployment.

Seeded institutions carry invented street addresses and hardcoded coordinates,
so seeding never needs the network.

## Institutions near you

The **Near me** tab draws the catalogue on a map around a location the visitor
chooses, nearest first. Opening the site asks nothing; the question comes the
first time that tab is opened, because it is the only view that needs an answer.
It offers two ways to reply:

- **the device location**, requested through the browser's own permission
  prompt. It stays in the browser: distances are computed locally from the map
  list, and the position is never sent to the API;
- **a typed address**, which is sent to the API to be looked up, exactly as an
  institution address is.

Declining is remembered, so the question is asked once and not repeated; the
tab keeps offering to opt in. A shared location is kept in the browser's local
storage so the view survives a reload, and `Forget my location` clears it.

## Adding data

The React application's **Add & connect** tab has a button for each record an
administrator creates: institution, instrument, microorganism, researcher and
analysis. Each opens its form in the same side panel that shows a record's
details. Once saved, the panel turns into the new record and offers what it
needs next: an institution offers to add its instruments, researchers and
analyses, already tied to it, and an analysis offers to connect the
instruments it uses, the organisms it detects and who performs it. A missing
instrument or analysis type can be added from inside the form that needs it.

Signed in as an administrator, every institution, instrument, researcher,
analysis and microorganism panel has an `Edit` button that turns the panel
into that record's form. A record is found to edit the same way it is found to
read: through the search box or a search result.

The API exposes the same operations: `POST` endpoints create institutions,
instrument types, analysis types, target organisms, researchers, institution
instruments and institution analysis offerings, and three link endpoints
connect an analysis offering to an instrument, a target organism or a
researcher. `PATCH` on an institution, target organism, researcher, institution
instrument or analysis offering changes only the fields sent; what a record
belongs to cannot be changed, and an institution keeps its slug when renamed.
A changed address is looked up again, and an institution whose new address
cannot be placed loses its old map position rather than keeping a wrong one.
When the lookup service is unavailable the old position is kept and the answer
carries `location_stale: true`. Sending `latitude` and `longitude` places the pin
by hand (`location_manual`), and later address changes leave such a pin alone;
`relocate: true` looks the current address up again. In the panel, the edit form
of an institution has a map to click for this.

Relationships are never inferred. An analysis offering only becomes searchable
through an instrument, organism or researcher after the corresponding link is
created, and an offering can only be linked to instruments and researchers of
its own institution. See [docs/domain-model.md](docs/domain-model.md) for the
full endpoint list and error semantics.

These endpoints are currently unauthenticated, which is fine for local
development but must be placed behind administrator authentication before any
public deployment.
