"""Operational commands.

    python -m app.cli init-db                 # apply Alembic migrations (creates tables)
    python -m app.cli seed [--reset]          # load demo data (development only)
    python -m app.cli recalculate-all         # scheduled job: refresh every student's prediction
    python -m app.cli weekly-reports          # scheduled job: generate this week's reports
    python -m app.cli export-schema           # write MySQL DDL to database/schema.mysql.sql
    python -m app.cli export-training-data    # predictions + actual results -> CSV for retraining
    python -m app.cli college-sync [--full]   # pull changes from the college ERP now (normally automatic)
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateIndex, CreateTable

from app.core.config import BACKEND_ROOT, PROJECT_ROOT, get_settings
from app.core.logging import configure_logging
from app.db.base import Base
from app.db.session import SessionLocal, engine

log = logging.getLogger("kairos.cli")


def init_db(create_all: bool = False) -> None:
    import app.models  # noqa: F401  (register models)

    if create_all:
        Base.metadata.create_all(engine)
        log.info("Created tables with metadata.create_all")
        return
    from alembic import command
    from alembic.config import Config

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "database" / "migrations"))
    command.upgrade(config, "head")
    configure_logging(get_settings().log_level)  # Alembic's fileConfig lowers the root level; restore ours
    log.info("Database migrated to head")


def seed(reset: bool) -> None:
    from app.ml.registry import registry
    from app.models import User

    if get_settings().college_enabled:
        from app.integrations.college.client import CollegeUnavailable, get_client

        try:
            get_client().catalog()
        except CollegeUnavailable as exc:
            sys.exit(f"{exc.message} " "Start the college ERP first (college/: uvicorn campus.main:app --port 8100), "
                     "or unset COLLEGE_API_URL to seed standalone demo data.")
        from app.seed.college_demo import seed as run_seed
    else:
        from app.seed.demo import seed as run_seed

    if reset:
        if get_settings().environment == "production":
            sys.exit("Refusing to reset a production database.")
        import app.models  # noqa: F401  (register every table before dropping)

        Base.metadata.drop_all(engine)
        # Also forget the migration state, otherwise Alembic believes the schema is current.
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE IF EXISTS alembic_version"))
        init_db()
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)):
            sys.exit("Database already contains users. Use --reset to wipe it (development only).")
        registry.load(db)
        if not registry.is_loaded:
            sys.exit("No trained model found. Run: python -m kairos_ml.training.train (from the ml/ folder).")
        summary = run_seed(db)
    log.info("Seed complete: %s", summary)


def recalculate_all() -> None:
    from app.ml.registry import registry
    from app.models import StudentProfile
    from app.models.enums import PredictionTrigger
    from app.services.prediction_service import run_prediction

    with SessionLocal() as db:
        registry.load(db)
        students = list(db.scalars(select(StudentProfile).where(StudentProfile.onboarding_completed_at.is_not(None))))
        for student in students:
            run_prediction(db, student, PredictionTrigger.SCHEDULED, explain=False)
        log.info("Recalculated %d students", len(students))


def weekly_reports() -> None:
    from app.models import StudentProfile
    from app.reports.weekly import generate

    with SessionLocal() as db:
        count = 0
        for student in db.scalars(select(StudentProfile).where(StudentProfile.onboarding_completed_at.is_not(None))):
            try:
                generate(db, student)
                count += 1
            except Exception as exc:
                db.rollback()
                log.warning("Skipped student %s: %s", student.id, exc)
        log.info("Generated %d weekly reports", count)


def college_sync(full: bool) -> None:
    from app.integrations.college import sync
    from app.ml.registry import registry

    if not get_settings().college_enabled:
        sys.exit("No college ERP configured (set COLLEGE_API_URL and COLLEGE_API_KEY in backend/.env).")
    with SessionLocal() as db:
        registry.load(db)
        result = (sync.full_sync if full else sync.process_changes)(db, "manual")
    if result.error:
        sys.exit(f"Sync failed: {result.error}")
    log.info("College sync: %s", result.__dict__)


def export_schema(path: Path) -> None:
    import app.models  # noqa: F401

    dialect = mysql.dialect()
    lines = ["-- Kairos schema for MySQL 8 (generated from the SQLAlchemy models; Alembic is the source of truth).",
             "-- Character set: utf8mb4. Engine: InnoDB.", ""]
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect)).strip()
        lines.append(f"{ddl} ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;\n")
        for index in sorted(table.indexes, key=lambda i: i.name or ""):
            lines.append(f"{str(CreateIndex(index).compile(dialect=dialect)).strip()};")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")
    log.info("Wrote %s", path)


def export_training_data(path: Path) -> None:
    """Build training rows from real outcomes: features as predicted before each exam + actual score.

    Uses the latest prediction made BEFORE the subject's exam date, so features never contain
    information from after the exam (no leakage). Output columns match the ML training schema.
    """
    from datetime import datetime, time

    from app.models import ClassSubject, ExamResult, Prediction, StudentSubject, SubjectPrediction
    from kairos_ml.features import FEATURE_NAMES

    with SessionLocal() as db:
        rows = []
        results = db.execute(
            select(ExamResult, StudentSubject, ClassSubject)
            .join(StudentSubject, StudentSubject.id == ExamResult.student_subject_id)
            .join(ClassSubject, ClassSubject.id == StudentSubject.class_subject_id)
        ).all()
        for result, enrolment, class_subject in results:
            cutoff = datetime.combine(class_subject.exam_date, time.min) if class_subject.exam_date else None
            query = (select(SubjectPrediction).join(Prediction)
                     .where(Prediction.student_id == enrolment.student_id, SubjectPrediction.subject_id == enrolment.subject_id))
            if cutoff:
                query = query.where(Prediction.created_at < cutoff)
            sp = db.scalars(query.order_by(Prediction.created_at.desc()).limit(1)).first()
            if sp is None:
                continue
            rows.append({"student_id": f"DB{enrolment.student_id}", "subject_code": sp.subject.code,
                         **{name: sp.features.get(name) for name in FEATURE_NAMES}, "final_exam_score": result.score})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["student_id", "subject_code", *FEATURE_NAMES, "final_exam_score"])
        writer.writeheader()
        writer.writerows(rows)
    log.info("Exported %d rows to %s", len(rows), path)


def main(argv: list[str] | None = None) -> None:
    configure_logging("INFO")
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p_init = sub.add_parser("init-db")
    p_init.add_argument("--create-all", action="store_true", help="skip Alembic and create tables directly")
    p_seed = sub.add_parser("seed")
    p_seed.add_argument("--reset", action="store_true", help="drop all tables first (development only)")
    sub.add_parser("recalculate-all")
    sub.add_parser("weekly-reports")
    p_schema = sub.add_parser("export-schema")
    p_schema.add_argument("--out", type=Path, default=PROJECT_ROOT / "database" / "schema.mysql.sql")
    p_export = sub.add_parser("export-training-data")
    p_export.add_argument("--out", type=Path, default=PROJECT_ROOT / "ml" / "data" / "raw" / "institutional_export.csv")
    p_sync = sub.add_parser("college-sync")
    p_sync.add_argument("--full", action="store_true", help="re-import every linked student and faculty member")
    args = parser.parse_args(argv)

    if args.command == "init-db":
        init_db(args.create_all)
    elif args.command == "seed":
        seed(args.reset)
    elif args.command == "recalculate-all":
        recalculate_all()
    elif args.command == "weekly-reports":
        weekly_reports()
    elif args.command == "export-schema":
        export_schema(args.out)
    elif args.command == "export-training-data":
        export_training_data(args.out)
    elif args.command == "college-sync":
        college_sync(args.full)


if __name__ == "__main__":
    main()
