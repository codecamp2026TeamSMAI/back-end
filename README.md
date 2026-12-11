# Sport po dzwonku - Backend

Django REST Framework API for school and MOSiR facility reservations in Lublin.
The backend uses PostgreSQL, JWT authentication, UTC storage, and
`Europe/Warsaw` for local schedules and display.

## Run locally in 5 steps

From the repository root in PowerShell:

1. Copy the example environment, then edit `.env` and replace the local
   placeholder `SECRET_KEY`:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Create and activate a Python 3.12 virtual environment:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Install backend dependencies:

   ```powershell
   python -m pip install -r backend\requirements.txt
   ```

4. Start PostgreSQL and apply migrations:

   ```powershell
   docker compose up -d postgres
   python backend\manage.py migrate
   ```

5. Seed the demo data and run Django:

   ```powershell
   python backend\manage.py seed
   python backend\manage.py runserver
   ```

The API is available at `http://127.0.0.1:8000`; health check:
`GET /api/health/`. Run tests with `python -m pytest tests` from `backend`.

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | Local-only placeholder | Django signing key. Set a unique secret in every deployed environment. |
| `DEBUG` | `false` | Enables Django debug mode; keep `false` in deployment. |
| `DATABASE_URL` | Local PostgreSQL URL | PostgreSQL connection URL. Use the provider's internal URL in Render. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated hostnames accepted by Django. Include the deployed hostname. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000` | Comma-separated frontend origins. |
| `HOLD_MINUTES` | `15` | Duration of a pending reservation hold. |
| `CODE_GRACE_MINUTES` | `10` | Minutes before reservation start when its access code becomes valid. |
| `SEED_ON_START` | `0` | Set to `1` to run the demo seed command during container startup. Demo data resets demo passwords; do not enable for production data. |
| `PORT` | `8000` | HTTP port used by Gunicorn; Render supplies this automatically. |
| `WEB_CONCURRENCY` | `2` | Number of Gunicorn worker processes. |
| `POSTGRES_DB` | `sport_po_dzwonku` | Local Compose database name. |
| `POSTGRES_USER` | `backend` | Local Compose database user. |
| `POSTGRES_PASSWORD` | `backend` | Local Compose password; change outside local development. |
| `POSTGRES_PORT` | `5432` | Local Compose host port. |

Never use the example `SECRET_KEY` or local PostgreSQL password in deployment.

## Demo seed and test accounts

`python backend\manage.py seed` is safe to rerun. It creates three schools,
five facilities, weekday school blocks, demo users, and sample reservations.
The command prints the login credentials and access codes at the end. The
live-demo reservation is moved to start about two minutes after each run.

All seeded users have password `demo1234`:

| Role | Username |
| --- | --- |
| MOSiR admin | `mosir_admin` |
| School admins | `school_admin_1`, `school_admin_2`, `school_admin_3` |
| Residents | `resident_1`, `resident_2`, `resident_3`, `resident_4` |

These are demo-only credentials; do not expose seeded accounts in production.

## API endpoints

Authenticated endpoints use JWT access tokens from `POST /api/auth/login`.

| Area | Method and path |
| --- | --- |
| Authentication | `POST /api/auth/login`, `POST /api/auth/refresh` |
| Health | `GET /api/health/` |
| Facilities | `GET /api/facilities`, `GET /api/facilities/{id}` |
| Availability | `GET /api/facilities/{id}/availability?date=YYYY-MM-DD` |
| Reservations | `POST /api/reservations`, `GET /api/reservations/mine` |
| Reservation payment and ticket | `POST /api/reservations/{id}/pay`, `GET /api/reservations/{id}/ticket` |
| Reservation cancellation | `DELETE /api/reservations/{id}` |
| Lock simulation | `POST /api/locks/{facility_id}/open` |
| School blocks | `GET/POST /api/school/blocks`, `PUT/DELETE /api/school/blocks/{id}` |
| School closures | `GET/POST /api/school/closed-dates`, `DELETE /api/school/closed-dates/{id}` |
| School restrictions | `GET/PUT /api/school/restrictions` |
| Operator reservations | `GET /api/operator/reservations?facility={id}&status=paid&date=YYYY-MM-DD&page=1` |
| Operator access events | `GET /api/operator/access-events?facility={id}&result=denied&page=1` |
| Operator alerts | `GET /api/operator/alerts`, `POST /api/operator/alerts/{id}/resolve` |
| Operator facility settings | `PATCH /api/operator/facilities/{id}` |

School-management endpoints require a school admin and are scoped to that
admin's school. Operator endpoints require a MOSiR admin. Reservation and access
event lists are paginated; lock opening is limited to 30 requests per minute
per IP.

## Deployment on Render

The root `render.yaml` defines a Docker web service and a background worker
for expiring reservation holds. In the Render Dashboard:

1. Create a Render PostgreSQL database in the **Frankfurt** region. Copy its
   **internal** database URL into the `DATABASE_URL` environment-group prompt.
2. Set `CORS_ALLOWED_ORIGINS` to the exact origin(s) of the deployed frontend.
3. Apply the Blueprint. It generates `SECRET_KEY`; the web service runs
   migrations, collects static files, and starts Gunicorn. Render's external
   hostname is added to Django's allowed hosts automatically. If you use a
   custom domain, add it to `ALLOWED_HOSTS` in the web service environment.

The background worker uses the same image and database and expires stale
reservation holds every 30 seconds. Keep `SEED_ON_START=0` for production;
enabling it resets demo passwords and adds demo data. The worker is a separate
Render service and may incur additional charges.

To build the image locally, run from the repository root:

```powershell
docker build -f backend/Dockerfile -t sport-po-dzwonku-backend backend
```

## Design decisions

- PostgreSQL's `btree_gist` exclusion constraint prevents overlapping pending
  and paid reservations for the same facility, even under concurrent requests.
- Reservation holds expire after `HOLD_MINUTES`; payment locks the reservation
  and checks the expiry atomically. The background worker marks stale holds
  expired and revokes associated codes.
- Payment is currently mocked as succeeded. Successful payment generates a
  random eight-character access code; it is valid from the configured grace
  period until the reservation end.
- Lock attempts are audited. Five denied attempts in ten minutes create an
  unresolved alert; the lock endpoint is throttled per IP.
- Date/time values are stored in UTC. Facility schedules and API display use
  `Europe/Warsaw`.

## Skipped

There is no real payment provider, physical lock/device integration, frontend,
or email/SMS notification service. Render resources and secrets must be
configured in the deployment dashboard; this repository provides the Docker
image and worker command, not a provisioned production environment.
