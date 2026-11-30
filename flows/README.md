# Kestra flows

Kestra loads the YAML flows in this folder at startup from the read-only `/app/flows` mount configured in the root Compose file. To import or update a flow immediately without restarting Kestra, use the UI at `http://localhost:8085` (Flows → Create → Import). The main flow runs ingestion, cleaning/loading, then the standalone SQL quality suite in order. Each task runs in the project Python image on `phase1_energy_net` and mounts the shared `phase1_energy_raw_data` volume.

Build that image once from the repository root with `docker compose build pipeline`. After the first import, use Execute in Kestra for a manual run; the flow also runs daily at 02:00 UTC. Since the data source is content-addressed by SHA-256, repeat runs reuse the existing successful raw ingestion when the downloaded CSV has not changed.
