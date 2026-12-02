# FurCast MS4 test evidence

Use the [testing guide](../../../ms4/testing.md) to reproduce the suites. [M4 CI run 46800685503](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503) verified the application at [commit `6f1edee`](https://github.com/schen0320/AC215_FurCast/commit/6f1edee05a45640e3a8c7e9dd4ce685205eab493). The frontend, backend, application, and infrastructure jobs ran and passed. The selected jobs and planned skips are recorded in the run.

| Check | Recorded result | Evidence |
| --- | --- | --- |
| Production frontend build and lint | Vite build and ESLint passed. | [React job](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503/job/143186126209) |
| Backend lint and tests | Ruff passed. The combined runner passed 72 tests across the module API, distributed inference, Austin API, and Firebase BFF suites. | [Backend job](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503/job/143186126184) |
| Backend line coverage | **76%** across 1,950 measured statements, above the 50% minimum. | [Coverage report](coverage.txt) |
| Frontend tests | 12 Node.js unit tests and 4 Chromium tests with Mock Service Worker passed. | [React reports](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503/artifacts/15566084760) |
| Browser system test | One Chromium test passed on the six-container fixture stack. It covered staff login, photo upload, intake publication, and prediction display. | [Compose job](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503/job/143186126240) · [Application reports](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503/artifacts/15564869708) |
| Final CI gate | Passed. | [Gate job](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503/job/143187072723) |

The [backend reports artifact](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503/artifacts/15565927838) contains suite logs, JUnit output, and XML, text, and HTML coverage reports. The checked-in coverage table reproduces the CI log with timestamps removed.

## Browser test screenshot

The [six-container application reports](https://github.com/schen0320/AC215_FurCast/actions/runs/46800685503/artifacts/15564869708) contain the browser screenshot and Compose logs from this run.

The checked-in [dashboard screenshot](dashboard-predictions.png) shows the earlier fixture workflow documented in [M4 CI run 46681471385](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385).
