# Sport po dzwonku - Backend

Backend scaffold for the MOSiR school-facility booking prototype. This repository
currently initializes Django, DRF, PostgreSQL configuration, CORS, and a health
check. Domain features have not been implemented yet.

## Prerequisites

- Python 3.13
- Docker with Compose

## Run locally

```bash
cp .env.example .env
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r backend\requirements.txt
docker compose up -d postgres
python backend\manage.py migrate
python backend\manage.py runserver
```

Health check: `http://127.0.0.1:8000/api/health/`

Admin: `http://127.0.0.1:8000/admin/`

## Architecture

- `backend/config/`: Django project settings and root routing
- `backend/manage.py`: Django command entry point
- PostgreSQL: `django.contrib.postgres` enabled for future range constraints
- Django timezone: UTC storage with `Europe/Warsaw` display timezone

The 15-minute hold is exposed as `HOLD_MINUTES`.

## Not implemented

Authentication endpoints, domain models, calendar collision rules, payments,
access codes, lock simulation, school/operator panels, seed data, and tests are
intentionally left for the handoff.
