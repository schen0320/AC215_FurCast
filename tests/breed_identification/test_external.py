"""Frozen external collection guard tests (no model or network needed)."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from breed_identification.external_evaluate import load_collection


class ExternalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.photo = self.root / "a.jpg"
        self.photo.write_bytes(b"fixture-bytes; decoding belongs to inference")
        self.row = {"id": 1, "path": "a.jpg", "sha256": hashlib.sha256(self.photo.read_bytes()).hexdigest(),
                    "eligible": True, "exclusion_reasons": []}
        self.manifest = self.root / "manifest.json"

    def save(self, rows):
        self.manifest.write_text(json.dumps(rows), encoding="utf-8")
        (self.root / "dataset_version.json").write_text(json.dumps({
            "manifest_sha256": hashlib.sha256(self.manifest.read_bytes()).hexdigest(),
            "downloaded": len(rows), "scored": sum(r["eligible"] for r in rows)}), encoding="utf-8")

    def test_good_snapshot(self):
        self.save([self.row])
        self.assertEqual(len(load_collection(self.manifest)[0]), 1)

    def test_modified_photo_rejected(self):
        self.save([self.row])
        self.photo.write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "Photo hash mismatch"):
            load_collection(self.manifest)

    def test_modified_manifest_rejected(self):
        self.save([self.row])
        self.manifest.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "frozen dataset version"):
            load_collection(self.manifest)

    def test_internal_duplicate_rejected(self):
        self.save([self.row, {**self.row, "id": 2}])
        with self.assertRaisesRegex(ValueError, "internal duplicate"):
            load_collection(self.manifest)
