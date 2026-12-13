# Austin collection task

Implementation lives here; `../cli.py` and `../fetch_public.py` are compatibility wrappers only.

- `fetch_public.py`: ordered Socrata pagination, retry transient errors, before/after count and modification checks.
- `snapshots.py`: full current snapshots and hash-checked legacy cache. This is not incremental API ingestion.
- `ms5_task.py`: independent local/KFP task, optional verified offline snapshot input.
- `simulate.py`: seed-42 fictional fixtures; isolated from real data and prohibited from production promotion.
- `legacy_cli.py`: historical v2 single-ZIP GCS interface. Do not use it for MS5 immutable archives.

From repository root:

```bash
PYTHONPATH=src/data-collector uv run --locked --project src/model-training/austin_los \
  python -m austin_los.ms5_task --mode real --out outputs/austin-task-demo/raw
```

The output is local: four JSON tables, Socrata metadata and a complete source manifest with counts,
retrieval timestamps and SHA256. The workflow publishes it only when `--gcs-prefix` is supplied.
Never overwrite an old snapshot. An offline `--raw-dir` requires a complete, checksum-valid manifest.
The source API has no cross-table transaction guarantee; unknown statuses are checked by preprocessing.

Local full workflow caches legacy in `<workdir>/real/legacy/`. Independent KFP tasks can download legacy again.
No credentials are copied to data artifacts. Optional `SOCRATA_APP_TOKEN` is read from the environment.
