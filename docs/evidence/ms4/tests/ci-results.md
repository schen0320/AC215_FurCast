# FurCast MS4 test evidence

Use the [testing guide](../../../ms4/testing.md) to reproduce the suites. [M4 CI run 46990888254](https://github.com/schen0320/AC215_FurCast/actions/runs/46990888254) verified the application at [commit `e8a908b`](https://github.com/schen0320/AC215_FurCast/commit/e8a908bc2eb909e55f47bbb9ab9c9e214b761956). The push to `milestone4` ran the full suite, and the final gate passed. The selected jobs and planned skips are recorded in the run.

| Check | Recorded result |
| --- | --- |
| Production frontend build and lint | Vite build and ESLint passed. |
| Backend lint and tests | Ruff passed. The combined runner passed 78 tests across the module API, distributed inference, Austin API, and Firebase BFF suites. |
| Backend line coverage | **78%** across 2,033 measured statements, above the 50% minimum. See the [coverage report](coverage.txt). |
| Frontend tests | 12 Node.js unit tests and 5 Chromium tests with Mock Service Worker passed. |
| Browser system test | One Chromium test passed on the six-container fixture stack. It covered staff login, photo upload, intake publication, and prediction display. |
| Final CI gate | Passed. |

Each job's log and its reports are on the [run page](https://github.com/schen0320/AC215_FurCast/actions/runs/46990888254). The `backend-reports` artifact contains suite logs, JUnit output, and XML, text, and HTML coverage reports; `react-reports` holds the frontend logs and screenshots; `application-reports` holds the six-container Compose logs and the browser screenshot. The checked-in coverage table is the `coverage.txt` from `backend-reports`.

## Browser test screenshot

The checked-in [dashboard screenshot](dashboard-predictions.png) shows the earlier fixture workflow documented in [M4 CI run 46681471385](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385). The `application-reports` artifact of the run above contains the screenshot from the current run.
