# Database

* `migrations/` — Alembic environment and versioned migrations (source of truth for the schema). Run from `backend/`:
  `python -m app.cli init-db` (equivalent to `alembic upgrade head`). Works on SQLite and MySQL 8.
  `20261101_7c1e2a9d4b10_college_erp_integration` adds data provenance (`source`), PRN / staff links, and the
  `integration_state` / `sync_runs` tables used by the college sync.
* `schema.mysql.sql` — generated MySQL 8 DDL for reference/review (`python -m app.cli export-schema`).
* `seed/` — fictional demo institution, curriculum (classes, subjects, units with exam weightage, exam-date offsets,
  prerequisites, faculty assignments) and name parts. Used by `python -m app.cli seed` in **stand-alone mode** only; when a
  college ERP is connected, the curriculum, students and their records are imported from the college instead
  (`college/campus/seed_data/` holds the college's own demo data).

The college ERP keeps its own database (`college/campus.db` by default) — Kairos never reads it directly.

The data model is described in [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md#5-data-model).
