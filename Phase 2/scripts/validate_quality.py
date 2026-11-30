"""Run the Phase 3 SQL quality suite as a standalone orchestration task."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import psycopg

DATABASE_URL = os.environ["DATABASE_URL"]
SQL_DIR = Path(os.getenv("SQL_DIR", "/app/sql"))
QUALITY_SQL = SQL_DIR / "quality_checks.sql"

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper(), format="%(levelname)s %(message)s")
logger = logging.getLogger("phase4.quality")


def main() -> int:
    if not QUALITY_SQL.is_file():
        logger.error("quality checks SQL not found: %s", QUALITY_SQL)
        return 1
    with psycopg.connect(DATABASE_URL) as conn:
        checks = conn.execute(QUALITY_SQL.read_text(encoding="utf-8"), prepare=False).fetchall()
    if not checks:
        logger.error("quality suite returned no checks")
        return 1
    failed = False
    for name, status, details in checks:
        logger.info("quality_check=%s status=%s details=%s", name, status, details)
        failed |= status != "PASS"
    if failed:
        logger.error("quality_status=failed failed_checks=%s", sum(row[1] != "PASS" for row in checks))
        return 1
    logger.info("quality_status=passed checks=%s", len(checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
