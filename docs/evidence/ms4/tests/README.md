# FurCast MS4 test evidence

Use the [testing guide](../../../ms4/testing.md) to reproduce the suites. The evidence below comes from [M4 CI run 46681471385](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385) on [commit `b7deb54`](https://github.com/schen0320/AC215_FurCast/commit/b7deb541348229e39887af8ff425918e85a754e0). All 14 jobs passed, including the final CI gate.

| Check | Recorded result | Evidence |
| --- | --- | --- |
| Production frontend build and lint | Vite build and ESLint passed | [React job](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385/job/142763938438) |
| Backend lint and tests | Ruff passed. 68 tests passed across the module API, distributed inference, Austin API, and Firebase BFF suites. | [Backend job](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385/job/142763938647) |
| Backend line coverage | **76%** across 1,961 measured statements, above the 50% threshold. | [Coverage report](coverage.txt) |
| Frontend tests | 18 Node.js unit tests and 4 Chromium tests with Mock Service Worker passed. | [React reports](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385/artifacts/15504374780) |
| Browser system test | One Chromium test passed against seven Compose services with deterministic fixtures. It covered staff login, photo upload, intake publication, and prediction display. | [Compose job](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385/job/142763938842) · [Application reports](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385/artifacts/15505599197) |
| Final CI gate | Passed | [Gate job](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385/job/142765494252) |

The [backend reports artifact](https://github.com/schen0320/AC215_FurCast/actions/runs/46681471385/artifacts/15504754765) contains suite logs, JUnit output, and the XML, text, and HTML coverage reports. The checked-in coverage table records the original CI output with the log timestamps removed.

## Browser test screenshot

![FurCast staff dashboard after publishing the test intake](dashboard-predictions.png)

This screenshot shows a staff intake published in the local fixture stack. The browser called the BFF and inference gateway through the running application. The displayed predictions came from the deterministic test workers.
