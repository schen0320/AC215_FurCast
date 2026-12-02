"""Preview, create, or verify FurCast's Austin alert; Python stdlib + gcloud."""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

DIR = Path(__file__).resolve().parent
PROJECT, REGION, SERVICE = "ac215-508611", "us-central1", "furcast-austin-los"
PREFIX = "projects/" + PROJECT
KINDS = (("uptimeCheckConfigs", "uptimeCheckConfigs"), ("alertPolicies", "alertPolicies"))


def gcloud(*arguments):
    executable = shutil.which("gcloud")
    if executable is None:
        raise OSError("Google Cloud CLI was not found on PATH.")
    return subprocess.check_output([executable, *arguments], text=True).strip()


def docs(host="__HOST__", check="__CHECK_ID__", channel="__CHANNEL__"):
    def render(filename, **values):
        blob = (DIR / filename).read_text(encoding="utf-8")
        for token, value in values.items():
            blob = blob.replace(token, json.dumps(value)[1:-1])
        return json.loads(blob)
    return (render("uptime.json", __HOST__=host),
            render("policy.json", __CHECK_ID__=check, __CHANNEL__=channel))


def matches(expected, actual):
    """Ignore API-generated object keys; exact lists, independent of API ordering."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(k in actual and matches(v, actual[k])
                                                for k, v in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            return False
        remaining = list(actual)
        for item in expected:
            for n, value in enumerate(remaining):
                if matches(item, value):
                    remaining.pop(n)
                    break
            else:
                return False
        return True
    return expected == actual


def managed(collection, goal):
    rows = [row for row in collection if row.get("displayName") == goal["displayName"]
            or matches(goal["userLabels"], row.get("userLabels", {}))]
    if len(rows) > 1 or (rows and not matches(goal["userLabels"], rows[0].get("userLabels", {}))):
        raise ValueError("Ambiguous or unowned resource: " + goal["displayName"])
    return rows[0] if rows else None


def verify(goal, row):
    if (not matches(goal, row) or row.get("disabled") is True
            or row.get("validity", {}).get("code", 0) != 0):
        raise ValueError("Existing resource is disabled, invalid, or differs: " + goal["displayName"]
                         + ". Review in Monitoring; nothing is overwritten.")


class Monitoring:
    def __init__(self):
        self.token = gcloud("auth", "print-access-token")

    def request(self, path, payload=None):
        # All credential-bearing requests are restricted to the Monitoring API.
        body = json.dumps(payload).encode() if payload is not None else None
        req = Request("https://monitoring.googleapis.com/v3/" + path, data=body,
                      headers={"Authorization": "Bearer " + self.token,
                               "Content-Type": "application/json", "X-Goog-User-Project": PROJECT})
        try:
            with urlopen(req, timeout=45) as resp:
                return json.load(resp)
        except HTTPError as exc:
            # Channel errors can echo the recipient; print only status and resource.
            details = ("" if "/notificationChannels" in path else
                       ": " + exc.read(1800).decode(errors="replace"))
            raise RuntimeError(f"Monitoring {exc.code} for {path.split('?')[0]}{details}") from exc

    def list(self, kind, key, **params):
        path = PREFIX + "/" + kind
        token, rows = "", []
        while True:
            data = self.request(path + "?" + urlencode({"pageSize": 100, "pageToken": token, **params}))
            rows.extend(data.get(key, []))
            token = data.get("nextPageToken", "")
            if not token:
                return rows


def live_host():
    url = gcloud("run", "services", "describe", SERVICE,
                 "--project", PROJECT, "--region", REGION, "--format=value(status.url)")
    p = urlparse(url)
    if p.scheme != "https" or not re.fullmatch(r"[a-z0-9.-]+\.run\.app", p.netloc) or p.path:
        raise ValueError("Cloud Run did not return the expected HTTPS service URL.")
    # Do not create a public uptime check against a private or incompatible endpoint.
    with urlopen(url + "/health", timeout=60) as resp:
        if (resp.status != 200 or resp.geturl() != url + "/health"
                or json.loads(resp.read(4096)).get("status") != "ready"):
            raise ValueError("Unauthenticated /health must return status=ready.")
    return p.netloc


def channel_for(api, channel_id, email, apply):
    if bool(channel_id) == bool(email):
        raise ValueError("Specify one notification channel ID or email.")
    path = PREFIX + "/notificationChannels"
    if email:
        if len(email) > 254 or not re.fullmatch(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,63}", email):
            raise ValueError("Invalid recipient email.")
        rows = api.list("notificationChannels", "notificationChannels",
                        filter='type = "email" AND labels.email_address = ' + json.dumps(email))
        if len(rows) > 1:
            raise ValueError("Multiple channels match the address; choose a channel ID explicitly.")
        if rows:
            row = rows[0]
        elif apply:
            row = api.request(path, {"type": "email", "labels": {"email_address": email},
                        "enabled": True, "displayName": "FurCast Austin incident recipient",
                        "userLabels": {"managed_by": "furcast_ms4", "service": SERVICE}})
        else:
            raise ValueError("No channel for this address; check mode does not create one.")
        channel = api.request(row["name"])
        if channel.get("type") != "email" or channel.get("labels", {}).get("email_address") != email:
            raise ValueError("Could not verify channel recipient; no uptime check or policy created.")
    else:
        if not re.fullmatch(r"[0-9]+", channel_id):
            raise ValueError("--channel-id must be the numeric ID of an existing project channel.")
        channel = api.request(path + "/" + channel_id)
    if channel.get("enabled") is not True:
        raise ValueError("Notification channel is disabled or its enabled status is unavailable.")
    if channel.get("verificationStatus") == "UNVERIFIED":
        raise ValueError("Notification channel is unverified. Complete verification in Monitoring "
                         "then re-run; this script never requests or emails a verification code.")
    return channel["name"]


def configure(api, host, channel_id=None, apply=False, email=None):
    up, pol = docs(host)
    old_up, old_pol = [managed(api.list(*kind), obj) for kind, obj in zip(KINDS, (up, pol))]
    if old_pol and not old_up:
        raise ValueError("Policy exists but its managed check is missing; inspect before creating.")
    if old_up:
        verify(up, old_up)
    channel_name = channel_for(api, channel_id, email, apply and not old_pol)
    names = []
    for kind, goal, old in ((KINDS[0][0], up, old_up), (KINDS[1][0], pol, old_pol)):
        if kind == "alertPolicies":
            _, goal = docs(host, names[0].split("/")[-1], channel_name)
        if old:
            result, action = old, "existing"
        elif not apply:
            raise ValueError("Not installed: " + goal["displayName"])
        else:
            result, action = api.request(PREFIX + "/" + kind, goal), "created"
        name = result["name"]
        verify(goal, api.request(name))
        names.append(name)
        print(f"{action}, configuration read back: {name}")
    return names


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_true", help="create only missing resources")
    modes.add_argument("--check", action="store_true", help="read back cloud configuration")
    dest = p.add_mutually_exclusive_group()
    dest.add_argument("--email", help="exact approved incident recipient; create only with --apply")
    dest.add_argument("--channel-id", help="numeric ID of an existing enabled team notification channel")
    a = p.parse_args(argv)
    if not (a.apply or a.check):
        print(json.dumps(dict(zip(("uptimeCheck", "alertPolicy"), docs())), indent=2))
        return
    if not (a.channel_id or a.email):
        p.error("specify --email or --channel-id")
    host = live_host()
    configure(Monitoring(), host, a.channel_id, a.apply, a.email)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError, URLError) as exc:
        sys.exit(str(exc))
