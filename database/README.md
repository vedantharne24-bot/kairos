# Database

* `migrations/` — Alembic environment and versioned migrations (source of truth for the schema). Run from `backend/`:
  `python -m app.cli init-db` (equivalent to `alembic upgrade head`). Works on SQLite and MySQL 8.
* `schema.mysql.sql` — generated MySQL 8 DDL for reference/review (`python -m app.cli export-schema`).
* `seed/` — fictional demo institution, curriculum (classes, subjects, units with exam weightage, exam-date offsets,
  prerequisites, faculty assignments) and name parts used by `python -m app.cli seed`.

The data model is described in [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md#5-data-model).
