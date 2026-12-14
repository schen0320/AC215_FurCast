# CI/CD release evidence

On December 14, 2026, [PR #25](https://github.com/schen0320/AC215_FurCast/pull/25) merged into [main at `1143dd8`](https://github.com/schen0320/AC215_FurCast/commit/1143dd821732d55037348fc5d186d6e379fc5a8d). The push triggered [GitHub Actions run 49225998236](https://github.com/schen0320/AC215_FurCast/actions/runs/49225998236).

| Check | Observed result |
| --- | --- |
| [Pull request](https://github.com/schen0320/AC215_FurCast/actions/runs/49225485243) | All 15 CI jobs passed, including the container suites and API integration tests. |
| [Backend coverage](https://github.com/schen0320/AC215_FurCast/actions/runs/49225998236/job/151438500672) | 2,116 of 2,941 lines covered (71.95%). [Module and function report](../../../ms5/test-gaps.md) |
| [Merge commit](https://github.com/schen0320/AC215_FurCast/actions/runs/49225998236/job/151439830646) | All 15 CI jobs passed again on `main`. |
| [GKE deployment](https://github.com/schen0320/AC215_FurCast/actions/runs/49225998236/job/151439888208) | Six deployments ready. The public health check passed on the first attempt. |

## Deployment log excerpt (UTC)

```
2026-12-14T06:27:28.9218356Z deployment "austin" successfully rolled out
2026-12-14T06:27:29.1491271Z deployment "breed" successfully rolled out
2026-12-14T06:27:29.3817579Z deployment "firebase-bff" successfully rolled out
2026-12-14T06:27:29.5952919Z deployment "frontend" successfully rolled out
2026-12-14T06:27:29.8218247Z deployment "gateway" successfully rolled out
2026-12-14T06:27:30.1188223Z deployment "pawpularity" successfully rolled out
2026-12-14T06:27:30.5391520Z deployment.apps/austin         1/1     1            1           5d4h
2026-12-14T06:27:30.5392185Z deployment.apps/breed          1/1     1            1           5d4h
2026-12-14T06:27:30.5392818Z deployment.apps/firebase-bff   1/1     1            1           5d4h
2026-12-14T06:27:30.5393812Z deployment.apps/frontend       1/1     1            1           5d4h
2026-12-14T06:27:30.5394421Z deployment.apps/gateway        1/1     1            1           5d4h
2026-12-14T06:27:30.5394936Z deployment.apps/pawpularity    1/1     1            1           5d4h
2026-12-14T06:27:31.1332409Z Public health passed on attempt 1/12
2026-12-14T06:27:31.1432741Z {"status": "deployed_and_healthy", "rehearsal": false, "deployments": ["austin", "breed", "firebase-bff", "frontend", "gateway", "pawpularity"], "rollback": "not_needed"}
```

## Recovery history

In [run 49193779199](https://github.com/schen0320/AC215_FurCast/actions/runs/49193779199), the public endpoint returned HTTP 503 after rollout. The previous deployment was restored and the run failed. [PR #25](https://github.com/schen0320/AC215_FurCast/pull/25) added retries and [seven regression tests](../../../../scripts/gke/tests/test_public_health.py).

[CI/CD pipeline](../../../ms5/ci-cd.md) · [Earlier coverage baseline](test-gaps-ae8673b.md)
