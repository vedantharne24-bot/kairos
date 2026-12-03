"""Command line (run from ``college/``)::

    python -m campus.cli init-db          # create tables
    python -m campus.cli seed [--reset]   # demo semester (development only)
    python -m campus.cli roster           # list students and PRNs
"""

from __future__ import annotations

import argparse
import logging
import sys

from sqlalchemy import select

from campus.config import get_settings
from campus.db import Base, SessionLocal, engine, init_db

log = logging.getLogger("campus.cli")


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(prog="python -m campus.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db")
    p_seed = sub.add_parser("seed")
    p_seed.add_argument("--reset", action="store_true", help="drop all tables first")
    sub.add_parser("roster")
    args = parser.parse_args(argv)

    if args.command == "init-db":
        init_db()
        log.info("Tables created.")
    elif args.command == "seed":
        if get_settings().is_production:
            sys.exit("Refusing to seed demo data in production.")
        from campus import models  # noqa: F401
        from campus.seed import seed

        if args.reset:
            Base.metadata.drop_all(engine)
        init_db()
        with SessionLocal() as db:
            if db.scalar(select(models.User.id).limit(1)) is not None:
                sys.exit("The database already has data. Use --reset to rebuild the demo semester.")
            log.info("Seed complete: %s", seed(db))
    elif args.command == "roster":
        from campus.models import Student

        with SessionLocal() as db:
            for s in db.scalars(select(Student).order_by(Student.class_id, Student.roll_no)):
                print(f"{s.class_section.code:10} {s.roll_no:6} {s.prn:10} {s.user.full_name}")


if __name__ == "__main__":
    main()
