"""Snapshot and publication contracts without public API or GCS access."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from austin_los import legacy_cli as cli
from austin_los import fetch_public


class CollectorTests(unittest.TestCase):
    def test_complete_snapshot_records_content_hash_and_preserves_existing_output(self):
        data = b'[{"animal_id":"A1"}]'
        replies = [b'{"rowsUpdatedAt":1}', b'[{"count":"1"}]', data,
                   b'{"rowsUpdatedAt":1}', b'[{"count":"1"}]']
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "snapshot"
            with patch.object(fetch_public, "get", side_effect=replies):
                fetch_public.main(["--out", str(out), "--datasets", "pyqf-r2dc"])
            manifest = json.loads((out / "manifest.json").read_text())
            self.assertTrue(manifest["complete"])
            self.assertEqual(manifest["tables"][0]["sha256"], hashlib.sha256(data).hexdigest())
            with self.assertRaises(SystemExit), patch.object(fetch_public, "get") as get:
                fetch_public.main(["--out", str(out)])
            get.assert_not_called()
            self.assertEqual((out / "pyqf-r2dc.json").read_bytes(), data)

    def test_changed_snapshot_is_marked_incomplete(self):
        replies = [b'{"rowsUpdatedAt":1}', b'[{"count":"1"}]', b'[{}]',
                   b'{"rowsUpdatedAt":2}', b'[{"count":"1"}]']
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "snapshot"
            with patch.object(fetch_public, "get", side_effect=replies), self.assertRaises(RuntimeError):
                fetch_public.main(["--out", str(out), "--datasets", "pyqf-r2dc"])
            self.assertFalse(json.loads((out / "manifest.json").read_text())["complete"])

    def test_collector_publishes_v2_manifest_and_cleans_temporary_files(self):
        roots = []

        def fetch(arguments):
            root = Path(arguments[1])
            root.mkdir()
            (root / "manifest.json").write_text('{"complete":true}')
            roots.append(root)
            self.assertEqual(set(arguments[3:]), {"pyqf-r2dc", "gsvs-ypi7", "wter-evkm", "9t4d-g238"})

        def publish(client, root, uri):
            self.assertEqual(json.loads((root / "manifest.json").read_text())["data_version"], "v2")
            self.assertEqual(uri, "gs://fixture/raw.zip")

        with patch.object(cli, "fetch_public", side_effect=fetch), patch.object(cli, "publish_zip", side_effect=publish):
            self.assertEqual(cli.collect("fixture", "gs://fixture/raw.zip", client=object()), "gs://fixture/raw.zip")
        self.assertFalse(roots[0].exists())

    def test_failed_collection_never_publishes(self):
        with patch.object(cli, "fetch_public", side_effect=RuntimeError("failed")), patch.object(cli, "publish_zip") as publish:
            with self.assertRaises(RuntimeError):
                cli.collect("fixture", "gs://fixture/raw.zip", client=object())
        publish.assert_not_called()
