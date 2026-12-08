import tempfile
from pathlib import Path
import unittest

from coverage_gaps import inventory, render


class GapReportTests(unittest.TestCase):
    def test_imported_definition_does_not_count_as_tested_function_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "service.py").write_text("def called():\n    return 1\n\ndef untouched():\n    return 2\n")
            detail = {
                "executed_lines": [1, 2, 4],
                "missing_lines": [5],
                "summary": {"covered_lines": 3, "num_statements": 4, "percent_covered": 75},
            }
            data = {"files": {"service.py": detail}, "totals": {"percent_covered": 75}}
            rows = inventory(data, root)
            self.assertEqual(rows[0][2], [("untouched", "untested", [5])])
            report = render(data, root, "fixture-sha")
            self.assertIn("fixture-sha", report)
            self.assertIn("75.00%", report)
            self.assertIn("`untouched` | untested", report)

    def test_async_methods_preserve_class_names_and_partial_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "service.py").write_text(
                "class Store:\n    async def get(self):\n        if True:\n            return 1\n        return 2\n"
            )
            data = {"files": {"service.py": {"executed_lines": [1, 2, 3, 4], "missing_lines": [5], "summary": {}}}}
            self.assertEqual(inventory(data, root)[0][2], [("Store.get", "partial", [5])])
