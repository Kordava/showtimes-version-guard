"""Verify durable and concurrent version guards through separate CLI processes."""

import json
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def showtimes(database, operation, *paths):
    """Invoke the installed command in a fresh process."""
    return subprocess.run(
        ["showtimes-version-guard", str(database), operation, *map(str, paths)],
        capture_output=True, text=True, timeout=8,
    )


class VersionTests(unittest.TestCase):
    """Check that the accepted version and seats remain consistent."""

    def test_restart_stale_retry_and_conflict(self):
        """Advance the watermark for unchanged seats and keep it through rejected imports."""
        with tempfile.TemporaryDirectory() as work:
            database = Path(work) / "screening.sqlite3"
            missing = showtimes(database, "show")
            self.assertNotEqual(missing.returncode, 0)
            self.assertFalse(database.exists())
            for fixture, version in (("v1.json", 1), ("v3.json", 3)):
                result = showtimes(database, "import", EXAMPLES / fixture)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads(result.stdout), dict(status="accepted", version=version, seats=90))
            cases = [("v2.json", "stale version 2"), ("v3.json", None), ("v3-conflict.json", "conflicting data")]
            for fixture, error in cases:
                with self.subTest(fixture=fixture):
                    result = showtimes(database, "import", EXAMPLES / fixture)
                    if error:
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(error, result.stderr)
                        self.assertEqual(result.stdout, "")
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(json.loads(result.stdout)["status"], "unchanged")
                    state = showtimes(database, "show")
                    self.assertEqual(json.loads(state.stdout), dict(version=3, seats=90))

    def test_parallel_imports_keep_the_newer_snapshot(self):
        """Ensure competing imports leave the highest version and its seats together."""
        with tempfile.TemporaryDirectory() as work:
            database = Path(work) / "screening.sqlite3"
            with ThreadPoolExecutor(max_workers=2) as pool:
                late = pool.submit(showtimes, database, "import", EXAMPLES / "v2.json")
                newest = pool.submit(showtimes, database, "import", EXAMPLES / "v3.json")
                latest_result = newest.result()
                older_result = late.result()
            self.assertEqual(latest_result.returncode, 0, latest_result.stderr)
            if older_result.returncode:
                self.assertIn("stale version 2", older_result.stderr)
            state = showtimes(database, "show")
            self.assertEqual(json.loads(state.stdout), dict(version=3, seats=90))
