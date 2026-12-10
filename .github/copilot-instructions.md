Project: Django + DRF + PostgreSQL backend in /backend. Python 3.12, type hints everywhere.
Rules:
- Store all datetimes in UTC (USE_TZ=True), display timezone Europe/Warsaw.
- Business logic goes in services.py, not in views or serializers.
- Views are thin DRF APIViews/ViewSets. Every endpoint has an explicit permission class.
- Return proper status codes (400, 401, 403, 404, 409). Never return stack traces.
- Use transaction.atomic() for any write that can race.
- Config comes from environment variables. No secrets in the repo.
- Do not add dependencies unless the task says so.
- Format with ruff and black. Write pytest tests for every service function.
- No dead code, no unused imports, clear names.