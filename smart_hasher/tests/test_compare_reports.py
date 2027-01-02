import json
import os
import tempfile
import unittest
from pathlib import Path

import compare_reports


class CompareReportsTestCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.before = self.root / "before.json"
        self.after = self.root / "after.json"

    def write(self, path, entries, algorithm=None):
        report = {"data": [{"file_name": name, "hash": value} for name, value in entries]}
        if algorithm:
            report["_comment"] = ["Hash algorithm: " + algorithm]
        path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")

    def compare(self):
        return compare_reports.compare(self.before, self.after)

    def test_all_changes(self):
        self.write(self.before, [("gone", "11"), ("old", "22"), ("edit", "33"), ("same", "ab")])
        self.write(self.after, [("same", "AB"), ("edit", "44"), ("new name", "22"), ("added", "55")])
        self.assertEqual(self.compare(), {
            "moved": [{"from": "old", "to": "new name"}],
            "new": ["added"], "deleted": ["gone"], "modified": ["edit"],
        })

    def test_paths_are_relative_to_each_report(self):
        self.after = self.root / "nested" / "after.json"
        self.after.parent.mkdir()
        self.write(self.before, [("a.txt", "11"), (str(self.root / "файл"), "22")])
        self.write(self.after, [("../a.txt", "33"), ("../файл", "22")])
        self.assertEqual(self.compare(), {
            "moved": [], "new": [], "deleted": [], "modified": ["../a.txt"],
        })

    @unittest.skipUnless(os.name == "nt", "Windows path comparison")
    def test_windows_path_case(self):
        self.write(self.before, [("Folder/File", "11")])
        self.write(self.after, [(r"folder\file", "11")])
        self.assertFalse(any(self.compare().values()))

    def test_ambiguous_moves_are_not_paired(self):
        self.write(self.before, [("b", "11"), ("a", "11"), ("kept", "22")])
        self.write(self.after, [("c", "11"), ("kept", "22"), ("copy", "22")])
        self.assertEqual(self.compare(), {
            "moved": [], "new": ["c", "copy"], "deleted": ["a", "b"], "modified": [],
        })

    def test_conflicting_records(self):
        self.write(self.before, [("file", "11"), ("./file", "22")])
        self.write(self.after, [])
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.compare()

    def test_different_algorithms(self):
        self.write(self.before, [], "sha1")
        self.write(self.after, [], "sha256")
        with self.assertRaisesRegex(ValueError, "algorithm"):
            self.compare()

    def test_comment_free_reports_with_different_hash_lengths(self):
        self.write(self.before, [("file", "a" * 40)])
        self.write(self.after, [("file", "b" * 64)])
        with self.assertRaisesRegex(ValueError, "different lengths"):
            self.compare()

    def test_invalid_record(self):
        self.before.write_text('{"data": [{}]}', encoding="utf-8")
        self.write(self.after, [])
        with self.assertRaisesRegex(ValueError, "record 1"):
            self.compare()

    def test_existing_reports(self):
        reports = list((Path(__file__).parent / "data").glob("*/*.json"))
        self.assertTrue(reports)
        for path in reports:
            with self.subTest(path=path):
                self.assertFalse(any(compare_reports.compare(path, path).values()))


if __name__ == "__main__":
    unittest.main()
