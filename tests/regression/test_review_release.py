# SPDX-License-Identifier: MIT
"""Offline regression tests for the AI-assisted results checker."""
import contextlib
import csv
import importlib.util
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("review", ROOT / "scripts/review_release.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)
compact_spec = importlib.util.spec_from_file_location("compact", ROOT / "scripts/check_compact.py")
compact = importlib.util.module_from_spec(compact_spec)
compact_spec.loader.exec_module(compact)


class ReleaseTests(unittest.TestCase):
    def test_rc1_requires_all_five_patches(self):
        source = ROOT / "kernel/patches/stage4-scoped"
        missing = "0004-task-spin.patch"
        covered = {p.name for p in source.glob("*.patch")}
        compact.check_rc1(source, covered)
        with self.assertRaisesRegex(SystemExit, r"missing from compact.*0004-task-spin"):
            compact.check_rc1(source, covered - {missing})
        with TemporaryDirectory() as temp:
            copy = Path(temp)
            for name in (covered - {missing}) | {"series.sha256"}:
                (copy / name).write_bytes((source / name).read_bytes())
            with self.assertRaisesRegex(SystemExit, r"Missing RC1 patch: 0004-task-spin"):
                compact.check_rc1(copy, covered)
            (copy / missing).write_bytes(b"incomplete patch")
            with self.assertRaisesRegex(SystemExit, r"hash mismatch: 0004-task-spin"):
                compact.check_rc1(copy, covered)

    def test_archive(self):
        with contextlib.redirect_stdout(io.StringIO()):
            review.main()

    def test_reject_incomplete_pairs(self):
        with self.assertRaises(ValueError):
            review.changes({n: (2, 1) for n in range(1, 12)})

    def test_direction(self):
        with self.assertRaises(ValueError):
            review.compare("direction", [13.83] * 12, -13.83)

    def test_bad_windows(self):
        original = review.read_csv(ROOT / "docs/data/q-windows.csv")
        for field, value in (("window", "1"), ("arm", "Q"), ("w2_service", "-1"),
                             ("w2_pending", "3"), ("serial_sha256", "0" * 64)):
            with self.subTest(field=field), TemporaryDirectory() as temp:
                changed = [dict(original[0], **{field: value}), *original[1:]]
                target = Path(temp) / "changed.csv"
                with target.open("w", newline="", encoding="utf-8") as f:
                    out = csv.DictWriter(f, fieldnames=list(original[0]))
                    out.writeheader()
                    out.writerows(changed)
                with self.assertRaises(ValueError):
                    review.review_windows(target)


if __name__ == "__main__":
    unittest.main()
