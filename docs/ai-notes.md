# AI handoff notes

- **Generated:** initial Django/DRF/PostgreSQL backend scaffold, local Postgres compose
  service, environment template, health endpoint, and run commands.
- **Left for the next teammate:** domain models, migrations, role model/permissions,
  reservation calendar logic, mock payments, access codes, seed command, tests, and
  the first production-ready API endpoints.
- **Verified:** dependencies installed, Django system checks pass, and Ruff passes.
  PostgreSQL migration/runtime verification was blocked because Docker Desktop
  was not running in this environment.
- **Open decision:** authentication method and resident registration flow remain TBD;
  the scaffold currently enables DRF session authentication only.

