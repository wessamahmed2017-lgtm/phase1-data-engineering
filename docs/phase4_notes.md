# Phase 4 — Kestra workflow orchestration

## Architecture and task order

```mermaid
flowchart LR
    S[Daily schedule or manual Execute] --> K[Kestra]
    K --> I[Ingestion: download, hash, land raw rows]
    I --> C[Cleaning and PostgreSQL loading]
    C --> Q[SQL quality checks]
    I -. shared network and raw volume .- P[(PostgreSQL)]
    C -. shared network and raw volume .- P
    Q -. shared network .- P
```

`flows/energy_pipeline.yml` runs the required sequence. Every task is a separate Docker task-runner container built from `Phase 2/Dockerfile`. Containers join `phase1_energy_net`, resolve PostgreSQL as `postgres:5432`, and share the named `phase1_energy_raw_data` volume. Kestra's H2 metadata is persisted in the `kestra_db` volume and its internal files in `kestra_data`. Kestra UI is published at `http://localhost:8085`; pgAdmin remains at `http://localhost:5050`.

## Setup and run

From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env
# Edit .env and replace both sample passwords.
docker compose up -d postgres pgadmin kestra
docker compose build pipeline
```

Open Kestra at `http://localhost:8085` and create a local admin account on its first-run setup page. The root Compose service mounts `flows/` and starts Kestra with `--flow-path /app/flows`, so both versioned YAML files load at startup. For an immediate edit/import, use **Flows → Create → Import**. Execute the main flow from its page. The schedule is `0 2 * * *` (02:00 UTC daily). The exact expected local time depends on the machine/Kestra timezone setting; show the cron expression in the flow for the defense.

To inspect startup and execution logs:

```powershell
docker compose ps
docker compose logs --tail 100 kestra postgres
```

In Kestra, open **Executions**, select the latest run, and show the topology and task logs. Green tasks should appear in this order: `ingestion`, `clean_transform_load`, `sql_quality_checks`.

## Database evidence and re-run check

Run in pgAdmin Query Tool (or `psql`):

```sql
SELECT COUNT(*) AS raw_rows FROM raw.energy_observations;
SELECT COUNT(*) AS clean_rows FROM analytics.fact_energy_metrics;
SELECT run_id, source_sha256, rows_fetched, status, started_at
FROM raw.ingestion_runs ORDER BY started_at DESC LIMIT 5;
SELECT check_name, status, details, checked_at
FROM analytics.data_quality_log ORDER BY checked_at DESC LIMIT 20;
```

Capture both counts, execute the flow again while the pinned OWID snapshot is unchanged, then repeat the first two queries. Both counts should remain stable. The second ingestion task log should include `ingestion_status=skipped_unchanged` and the reused `run_id`; the cleaning run and quality log still record the new pipeline execution.

Confirm primary and foreign keys in pgAdmin by expanding **Schemas → analytics → Tables → dim_country/fact_energy_metrics → Constraints**. The fact table primary key is `(entity_code, year)`, `entity_code` references `dim_country`, and source run/row references preserve lineage to `raw.energy_observations`.

## Failure demonstration

Import `flows/energy_quality_failure_demo.yml` and execute only after a successful main flow. Its Python task changes one metric to `-1` inside a transaction, runs the real `quality_checks.sql`, logs the `numeric_ranges` failure, and deliberately exits non-zero. PostgreSQL rolls the transaction back, so no invalid value persists. Kestra must mark `demonstrate_quality_failure` failed and leave `this_task_must_not_run` skipped. Use this execution’s topology and task log for the required failure screenshot.

## Idempotency and failure behavior

`ingest.py` downloads the snapshot and computes SHA-256 before creating a new ingestion run. If a successful run with the same digest exists and its observation count agrees with the run log, it reuses that `run_id` and does not insert duplicate raw observations. A changed snapshot receives a new run. The Phase 3 loader replaces the current dimension/fact set inside a transaction, checks data quality before commit, and rolls back on validation failures. The third Kestra task reruns the SQL suite independently and returns a failing exit status if any check is not `PASS`.

## Troubleshooting

- `docker compose` cannot connect to the daemon: start Docker Desktop and wait until its Linux engine is running.
- Kestra can't reach the database: use host `postgres` inside containers (never `localhost`); check `docker compose ps` and `docker compose logs postgres kestra`.
- Docker task runner cannot launch a container: rebuild with `docker compose build pipeline`, ensure `/var/run/docker.sock` is mounted into Kestra, and verify the `phase1_energy_net` network exists.
- Volume mount validation fails: the Docker task-runner volume feature is enabled in `docker-compose.yml`; make sure the named volume is declared and created by Compose.
- Quality task fails: inspect its Kestra logs and `analytics.data_quality_log`; it is designed to fail the workflow on `FAIL` rather than hide bad data.
- Port conflict: set `POSTGRES_PORT`, `PGADMIN_PORT`, or `KESTRA_PORT` in `.env` before startup.

## In-person lab checklist

1. Explain the difference between flow, task, trigger, execution, and topology.
2. Show the successful task order and the per-task Kestra logs.
3. Show raw and clean row counts before/after a repeat run.
4. Show PK/FK constraints and one analytical SQL JOIN.
5. Show all passing quality checks, then the failed demo task and the skipped downstream task.
6. Identify each teammate’s assigned responsibility and have every member explain the pipeline and the idempotency rule.

## Screenshot evidence

Save screenshots after running the live demo under `docs/phase4-screenshots/`: (1) successful execution topology with all three tasks green; (2) repeated run log containing `skipped_unchanged` plus the stable counts; (3) failure-demo topology and task log showing `numeric_ranges` FAIL and the downstream task skipped. Screenshots must be captured from the actual Kestra UI, not recreated.
