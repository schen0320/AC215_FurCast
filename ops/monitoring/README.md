# Austin service failure alerts

Target: `ac215-508611` / `us-central1` / `furcast-austin-los`. The [service verification](../../src/deploy/cloud-run/austin/deployment-verification.md) records the service as public. The installer discovers its current canonical Cloud Run URL and requires an anonymous HTTPS `GET /health` to return 200 with JSON `status=ready`. It does not change IAM, service revisions, model artifacts or traffic.

| Signal | When Monitoring opens an incident |
|---|---|
| Requests reaching the Cloud Run service | At least one HTTP 5xx in an aligned 5-minute window, across all revisions, with no additional retest. A low-traffic demo can therefore surface a single server error. Client 4xx responses do not trigger this condition. |
| HTTPS availability even without user traffic | A probe requests `/health` every five minutes from Iowa, Europe and Asia-Pacific. It allows 60 seconds per probe: an MS4 frontend smoke check recorded a valid 30.62-second cold start. Sixty seconds is the [Monitoring API maximum](https://cloud.google.com/monitoring/api/ref_v3/rest/v3/projects.uptimeCheckConfigs#UptimeCheckConfig); cold starts longer than that count as failed probes. The probe expects a valid TLS certificate, HTTP 200 and the ready status. At least two checkers must report failure for five minutes. The policy targets the exact uptime check ID. |

The policy notifies one approved channel when either condition triggers. A health check only tests readiness, not prediction accuracy. The request counter does not count requests that never reach a container; the health probe covers reachability but does not test every prediction route. Checks incur periodic requests and can incur Google Cloud charges.

## Installed configuration

On 2 December 2026 at 03:47 UTC, the installer created and read back these resources in `ac215-508611`. A separate `--check` completed successfully and verified the enabled notification channel and both policy conditions.

- Alert policy `projects/ac215-508611/alertPolicies/13353932198008003621`.
- HTTPS check `projects/ac215-508611/uptimeCheckConfigs/furcast-austin-https-readiness-zFaPh6slpD8`.
- Target `https://furcast-austin-los-kfdpaun62a-uc.a.run.app/health`, verified to return `{"status": "ready"}`.

The notification recipient was explicitly approved by the operator. The recipient address is stored in the Monitoring notification channel. An authorized delivery rehearsal on 2 December 2026 used a separate uptime check with a deliberately mismatched response marker. The probe interval, regions, two-checker quorum and five-minute retest window matched production. The production health endpoint remained ready throughout the checks. Monitoring opened rehearsal incident `projects/ac215-508611/alerts/0.ofq9l1xxay3l` at `2026-12-02T04:13:08Z`. The rehearsal policy and check were removed after the incident opened, and the production configuration passed `--check` again. The recipient supplied screenshots confirming receipt of both the firing notification and the subsequent closed/recovered notification. The email reports an incident duration of 2 minutes 36 seconds. The recovered notification follows cleanup of the rehearsal resources.

![Rehearsal alert firing email](evidence/alert-rehearsal-firing.png)

![Rehearsal alert closed email](evidence/alert-rehearsal-closed.png)

## Install on GCP

Run one operator at a time, with Python 3 and the team's signed-in gcloud CLI available on PATH. The installer resolves the executable path, including `gcloud.cmd` on Windows. Choose the approved incident recipient or an existing channel ID. The operator needs Cloud Run service read, Monitoring notification channel list/get (also create if adding a new email channel), alert policy and uptime check create/list/get, and quota project use. The Monitoring and Cloud Run APIs must already be enabled.

From the repository root:

```sh
cd ops/monitoring
python3 configure.py                      # offline JSON preview; no credentials required
gcloud auth list --filter=status:ACTIVE --format='value(account)'
read -r -p 'Approved incident recipient email: ' ALERT_EMAIL
python3 configure.py --apply --email "$ALERT_EMAIL"
python3 configure.py --check --email "$ALERT_EMAIL"
```

The address is looked up by exact match and is not inserted in the alert policy or printed by the script. Apply creates an enabled email channel only if none matches; check never creates one. If Google marks a channel unverified, complete verification in Monitoring, then rerun. The script never sends a separate message or requests a verification code. Google's unspecified verification status is valid for channel types that do not need verification; a channel must still be explicitly enabled in readback. Alternatively, use `--channel-id NUMERIC_ID` instead of `--email` to select an existing channel.

Both cloud modes check the channel and service. Apply only creates missing resources; check does not write configuration. Both read back the configured resources, matching required fields and counting both conditions. Existing conflicting names, duplicate owned objects, changed settings and disabled/unverified channels stop the run; nothing is patched. If the probe was created but policy creation failed, correct the reported cause and rerun serially. For private ingress, use the team's authenticated uptime-check design instead of opening this service to the public.

## Verify and hand off

1. Save the two resource names printed by `--check` and observation time in UTC. In [Uptime checks](https://console.cloud.google.com/monitoring/uptime?project=ac215-508611), wait for multi-location data and capture the status. In [Alerting](https://console.cloud.google.com/monitoring/alerting?project=ac215-508611), capture the enabled policy, both conditions and team channel. These show deployment; they do not prove a message was delivered.
2. For delivery evidence, use an actual incident or an authorized **staging** rehearsal with equivalent settings and a test recipient. Record incident time and recipient acknowledgement separately, and distinguish a staging test from a production incident. Do not break the live service for a screenshot. Without such evidence, report “configured; incident delivery not yet observed.”
3. On an alert, compare the affected revision, route and status in Logs Explorer using `resource.type="cloud_run_revision" AND resource.labels.service_name="furcast-austin-los" AND resource.labels.location="us-central1" AND httpRequest.status>=500`. For readiness, inspect the failing probe locations, then service state/revisions. If needed follow the [service rollback runbook](../../src/deploy/cloud-run/austin/README.md).
4. To stop notifications and probe traffic, disable the specific managed policy and uptime check under their respective Console pages. For permanent removal, delete the named policy first, then the check; keep the shared notification channel.

Run local tests with `python3 -m unittest -v test_configure` from this directory. These use a simulated Monitoring API and never contact GCP.

Google references: [Cloud Run request metric](https://cloud.google.com/monitoring/api/metrics_gcp_p_z#run/request_count), [public uptime checks](https://cloud.google.com/monitoring/uptime-checks), [uptime alert policy example](https://cloud.google.com/monitoring/alerts/policies-in-json), [notification-channel verification](https://cloud.google.com/monitoring/api/ref_v3/rest/v3/projects.notificationChannels#VerificationStatus).
