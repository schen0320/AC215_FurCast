# Austin MS4 evidence handoff

This is the historical validation-only handoff. See the [subsequent full Cox refit and
completed final-test evidence](../austin_final/README.md) for current status.

Start with the [two-table results report](../../../austin_ms4_training.md) and
[reproduction commands](reproduce.md).

- [LightGBM baseline/IPCW](lightgbm_ipcw/README.md): combined v1, legacy >=2020,
  63,065 train / 5,755 validation; keep baseline.
- [Cox reference and temporal recalibration](cox_recalibration/README.md): current-only v1,
  86-column pairing; retain recalibration as an offline candidate.

Only aggregate CSV/JSON evidence and source/test code are committed. Summaries retain
source commits, data versions, input/artifact hashes and successful execution records.
The original local logs, failed attempts, model/preprocessor binaries, data copies and
episode-level prediction files remain local. No credentials or row-level records are included.

The archived results are historical observations, not CI results from a fresh run. The
handoff reused them and checked the tables, links, file types and outgoing commit contents;
it did not train, predict, load final test targets, deploy or change production pointers.
