# MS4 frontend tests

From `src/frontend-app/my-app`, run `npm test` with Node 22. The tests check
Austin calendar boundaries and the frontend API client's query strings,
multipart requests and error handling.

The browser smoke suite uses the React build with Mock Service Worker enabled.
It checks dashboard and animal details, navigation from monitoring to filtered
results, dashboard error and retry, and the staff intake workflow from photo
upload to a displayed photo score and breed estimate. The intake test uploads
an existing repository fixture and uses mocked API responses.

```sh
npm ci
npm run lint
npm test
VITE_USE_MOCK=true VITE_API_BASE_URL=/api/v1 npm run build
python -m pip install playwright==1.62.0
python -m playwright install chromium
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

In another terminal, from the same directory, run
`python -m unittest discover -s tests/browser -p test_mock_browser.py -v`. Set
`FURCAST_FRONTEND_URL` to target a different local preview address.

The `MS4 frontend tests` workflow runs these checks on pushes and pull requests. It also
tests the integrated application on the submission branch and pull requests
targeting it. The integrated check blocks service workers in the browser and
compares the animal detail UI with the model outputs returned by the local BFF.
It uploads the screenshot and Compose logs.

From the repository root, prepare the application's model artifacts using the
integrated application's setup, then use the same local startup path:

```sh
FRONTEND_USE_MOCK=false docker compose up --build -d
python -m unittest discover -s src/frontend-app/my-app/tests/browser -p test_live_browser.py -v
```

The local frontend defaults to port 3000 and proxies `/api/v1` to the BFF.
The seeded animal must have successful Austin adoption and remaining-stay
predictions. Set `FURCAST_E2E_ANIMAL_ID` locally and as a repository variable
if the integrated app uses an animal ID other than 4810.
