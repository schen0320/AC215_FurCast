import contextlib
import copy
import io
import json
import unittest
from unittest.mock import patch

import configure as cfg


class MonitoringStub:
    def __init__(self):
        self.channel = {"enabled": True, "name": cfg.PREFIX + "/notificationChannels/7"}
        self.rows, self.writes = {}, []

    def request(self, name, payload=None):
        if name.endswith("/notificationChannels/7"):
            return self.channel
        if payload is not None and name.endswith("/notificationChannels"):
            name += "/88"
            self.rows[name] = dict(copy.deepcopy(payload), name=name)
            self.writes.append(name)
            return self.rows[name]
        if payload is not None:
            name += "/" + ("test-check-123" if name.endswith("uptimeCheckConfigs") else "45")
            self.rows[name] = dict(copy.deepcopy(payload), name=name)
            self.writes.append(name)
            return self.rows[name]
        return self.rows[name]

    def list(self, kind, key, **params):
        rows = [r for n, r in self.rows.items() if "/" + kind + "/" in n]
        if kind == "notificationChannels":
            addr = json.loads(params["filter"].split(" = ")[-1])
            return [r for r in rows if r.get("labels", {}).get("email_address") == addr]
        return rows


class DeploymentTest(unittest.TestCase):
    def setUp(self):
        self.api = MonitoringStub()

    def test_gcloud_uses_the_resolved_cli_path(self):
        executable = "C:/Google Cloud SDK/bin/gcloud.cmd"
        with patch.object(cfg.shutil, "which", return_value=executable), \
             patch.object(cfg.subprocess, "check_output", return_value="result\n") as command:
            self.assertEqual(cfg.gcloud("run", "services", "list"), "result")
        command.assert_called_once_with([executable, "run", "services", "list"], text=True)

    def test_gcloud_reports_a_missing_cli_before_running_a_command(self):
        with patch.object(cfg.shutil, "which", return_value=None), \
             patch.object(cfg.subprocess, "check_output") as command:
            with self.assertRaisesRegex(OSError, "not found on PATH"):
                cfg.gcloud("auth", "print-access-token")
        command.assert_not_called()

    def run_mode(self, apply):
        with contextlib.redirect_stdout(io.StringIO()):
            return cfg.configure(self.api, "demo.run.app", "7", apply)

    def test_default_preview_never_authenticates_or_contacts_service(self):
        with patch.object(cfg, "Monitoring", side_effect=AssertionError), \
             patch.object(cfg, "live_host", side_effect=AssertionError), \
             contextlib.redirect_stdout(io.StringIO()) as buf:
            cfg.main([])
        preview = json.loads(buf.getvalue())
        self.assertEqual(len(preview["alertPolicy"]["conditions"]), 2)
        self.assertEqual(preview["uptimeCheck"]["httpCheck"]["path"], "/health")

    def test_checked_absence_does_not_write(self):
        with self.assertRaisesRegex(ValueError, "Not installed"):
            self.run_mode(False)
        self.assertFalse(self.api.writes)

    def test_installs_exact_scope_and_reuses_resources_on_second_apply(self):
        up, pol = self.run_mode(True)
        self.assertEqual(self.api.rows[pol]["notificationChannels"], [self.api.channel["name"]])
        conditions = self.api.rows[pol]["conditions"]
        c, h = [x["conditionThreshold"] for x in conditions]
        self.assertIn('"5xx"', c["filter"])
        self.assertIn('"furcast-austin-los"', c["filter"])
        self.assertIn(up.split("/")[-1], h["filter"])
        conditions.reverse()  # healthy API readbacks may include extra fields/reorder lists
        self.api.rows[up]["selectedRegions"].reverse()
        self.api.rows[pol]["validity"] = {"code": 0}
        self.run_mode(False)
        self.run_mode(True)
        self.assertEqual(self.api.writes, [up, pol])

    def test_channel_must_be_usable(self):
        for fields in ({"enabled": False}, {"verificationStatus": "UNVERIFIED"}):
            self.api = MonitoringStub()
            self.api.channel.update(fields)
            with self.assertRaisesRegex(ValueError, "channel"):
                self.run_mode(True)
            self.assertFalse(self.api.writes)

    def test_name_collision_stops_before_first_creation(self):
        _, p = cfg.docs()
        self.api.rows["projects/test/alertPolicies/123"] = {"displayName": p["displayName"]}
        with self.assertRaisesRegex(ValueError, "unowned"):
            self.run_mode(True)
        self.assertFalse(self.api.writes)

    def test_duplicate_owned_checks_and_existing_drift_fail_closed(self):
        up, pol = self.run_mode(True)
        self.api.rows[up + "b"] = dict(self.api.rows[up])
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.run_mode(True)
        del self.api.rows[up + "b"]
        self.api.rows[pol]["enabled"] = False
        with self.assertRaisesRegex(ValueError, "differs"):
            self.run_mode(True)
        self.assertEqual(self.api.writes, [up, pol])

    def test_email_creates_exact_recipient_once_and_check_never_writes(self):
        addr = "owner@example.org"
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            with self.assertRaisesRegex(ValueError, "No channel"):
                cfg.configure(self.api, "demo.run.app", email=addr)
            self.assertFalse(self.api.writes)
            for apply in (True, False, True):
                cfg.configure(self.api, "demo.run.app", email=addr, apply=apply)
        self.assertNotIn(addr, buf.getvalue())
        self.assertEqual(len(self.api.writes), 3)
        channel, _, policy = self.api.writes
        self.assertEqual(self.api.rows[channel]["labels"]["email_address"], addr)
        self.assertEqual(self.api.rows[policy]["notificationChannels"], [channel])
        self.assertNotIn(addr, json.dumps(self.api.rows[policy]))

    def test_unverified_and_duplicate_email_channels_are_not_recreated(self):
        addr = "owner@example.org"
        path = cfg.PREFIX + "/notificationChannels/9"
        self.api.rows[path] = {"type": "email", "enabled": True, "verificationStatus": "UNVERIFIED",
                               "name": path, "labels": {"email_address": addr}}
        with self.assertRaisesRegex(ValueError, "unverified"):
            cfg.configure(self.api, "demo.run.app", email=addr, apply=True)
        self.api.rows[path + "1"] = self.api.rows[path]
        with self.assertRaisesRegex(ValueError, "Multiple"):
            cfg.configure(self.api, "demo.run.app", email=addr, apply=True)
        self.assertFalse(self.api.writes)


if __name__ == "__main__":
    unittest.main()
