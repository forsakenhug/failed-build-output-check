import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

CLI = Path(__file__).with_name("failed_build_output_check.py")


class Contract(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.out = self.root / "out"
        self.before = self.root / "before.json"

    def run_cli(self, mode, *args):
        return subprocess.run([sys.executable, str(CLI), mode, str(self.out), *args],
                              capture_output=True, text=True, timeout=5)

    def save_snapshot(self):
        result = self.run_cli("snapshot")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.before.write_text(result.stdout, encoding="utf-8")

    def run_build_fixture(self, code):
        return subprocess.run([sys.executable, "-c", code], cwd=self.root, timeout=5).returncode

    def check(self, exit_code):
        result = self.run_cli("check", str(self.before), "--exit-code", str(exit_code))
        return result.returncode, json.loads(result.stdout)

    def test_failed_build_reports_added_changed_and_removed(self):
        self.out.mkdir()
        (self.out / "old.txt").write_text("old")
        (self.out / "deleted.txt").write_text("keep")
        self.save_snapshot()
        exit_code = self.run_build_fixture("from pathlib import Path; "
            "Path('out/old.txt').write_text('new'); Path('out/new.txt').write_text('new'); "
            "Path('out/deleted.txt').unlink(); raise SystemExit(1)")
        rc, data = self.check(exit_code)
        self.assertEqual((exit_code, rc), (1, 1))
        self.assertEqual(data, {"added": ["new.txt"], "removed": ["deleted.txt"],
                                "changed": ["old.txt"], "buildExitCode": 1,
                                "failedBuildChangedOutput": True})

    def test_failed_build_leaves_previous_output(self):
        self.out.mkdir()
        (self.out / "old.txt").write_text("previous")
        self.save_snapshot()
        self.assertEqual(self.check(self.run_build_fixture("raise SystemExit(1)"))[0], 0)

    def test_successful_build_may_create_output(self):
        self.save_snapshot()
        exit_code = self.run_build_fixture("from pathlib import Path; Path('out').mkdir(); Path('out/new.txt').write_text('new')")
        rc, data = self.check(exit_code)
        self.assertEqual((exit_code, rc, data["added"]), (0, 0, ["new.txt"]))

    def test_invalid_snapshot_is_not_a_clean_check(self):
        self.before.write_text("{}", encoding="utf-8")
        result = self.run_cli("check", str(self.before), "--exit-code", "1")
        self.assertEqual(result.returncode, 2)
        self.assertIn("version 1 snapshot", result.stderr)
