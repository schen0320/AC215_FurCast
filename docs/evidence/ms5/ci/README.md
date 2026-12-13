# M5 GitHub Actions evidence

Verified on 2026-12-11. These results come from GitHub-hosted runners.

- [M5 CI: successful PR run, attempt 2](https://github.com/schen0320/AC215_FurCast/actions/runs/48202680970)
- Source branch commit: `52a1d89c906b62849f894710fa298c1b8729f6cd`.
- Tested PR merge commit: `ae8673bd97fade23d3ae930465e2c3ac7ac755b3`.
- All 15 CI jobs passed, including **M5 CI Gate**, all four runtime images,
  BFF/collector container units, frontend checks, API/TCP integration,
  six-service Compose workflow, Austin/Breed/Pawpularity component regressions,
  coverage and GKE release/topology tests.
- Combined API/backend line coverage: **1980 / 2767 = 71.56%**; enforced minimum: **70%**.
- [Measured module/function gaps from that run](test-gaps-ae8673b.md).
  Future runs generate their own inventory in the `backend-reports` artifact.
- Real-data Austin tests intentionally skip in credential-free PR CI if the DVC
  dataset is absent. Synthetic processing/training/deployment tests still run;
  every PR exercises the exposed API. The previously completed local data check
  is historical and is not presented as a GitHub result.

## Requirement status

| Requirement | Evidence/status |
| --- | --- |
| Container unit tests | Passed in the linked run |
| API integration on every PR | Full-suite selection on every PR; passed |
| API/backend coverage >=70%, document gaps | 71.56%, full measured gap list linked above |
| Automatic main-to-Kubernetes deployment | Configured for `main`; first automatic release succeeded from `milestone5` on 2026-12-12 ([run 49011516784](https://github.com/schen0320/AC215_FurCast/actions/runs/49011516784)) |

See [CD setup](../../../M5_CD_SETUP.md) for the exact operator and repository-owner
steps.
