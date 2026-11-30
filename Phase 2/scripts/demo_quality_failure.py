"""Fail a Kestra demo task after SQL catches a bad row; the transaction rolls back."""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

import psycopg

DATABASE_URL = os.environ["DATABASE_URL"]
SQL_DIR = Path(os.getenv("SQL_DIR", "/app/sql"))
QUALITY_SQL = SQL_DIR / "quality_checks.sql"

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("phase4.failure_demo")


class ExpectedQualityFailure(RuntimeError):
    pass


def main() -> int:
    if not QUALITY_SQL.is_file():
        logger.error("quality checks SQL not found: %s", QUALITY_SQL)
        return 1
    try:
        with psycopg.connect(DATABASE_URL) as conn:
            run = conn.execute(
                """SELECT cleaning_run_id FROM analytics.cleaning_runs
                   WHERE status='succeeded' ORDER BY started_at DESC LIMIT 1"""
            ).fetchone()
            if run is None:
                raise RuntimeError("Run the main pipeline successfully before this demo")
            target = conn.execute(
                """SELECT entity_code, year FROM analytics.fact_energy_metrics
                   WHERE cleaning_run_id=%s AND renewables_energy_twh IS NOT NULL
                   ORDER BY entity_code, year LIMIT 1""",
                (run[0],),
            ).fetchone()
            if target is None:
                raise RuntimeError("No renewable metric is available for the failure demo")
            try:
                with conn.transaction():
                    conn.execute(
                        """UPDATE analytics.fact_energy_metrics SET renewables_energy_twh=-1
                           WHERE entity_code=%s AND year=%s AND cleaning_run_id=%s""",
                        (target[0], target[1], run[0]),
                    )
                    checks = conn.execute(QUALITY_SQL.read_text(encoding="utf-8"), prepare=False).fetchall()
                    failed = [(name, details) for name, status, details in checks if status != "PASS"]
                    for name, details in failed:
                        logger.error("quality_check=%s status=FAIL details=%s", name, details)
                    if not any(name == "numeric_ranges" for name, _ in failed):
                        raise RuntimeError("The injected negative metric was not caught by numeric_ranges")
                    logger.error("demo_bad_row_detected=true; rolling back transaction")
                    raise ExpectedQualityFailure("Intentional failure: SQL quality checks stopped the demo flow")
            except ExpectedQualityFailure:
                pass
        logger.error("demo_transaction_rolled_back=true; returning non-zero so Kestra records a failed task")
        return 1
    except Exception:
        logger.exception("quality_failure_demo=failed_before_expected_check")
        return 1


if __name__ == "__main__":
    sys.exit(main())
