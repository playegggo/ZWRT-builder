import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZX279132_SLUGS = {"zte_g7615", "zte_g7615a", "zte_hx5_fm1pro"}


class PlanMatrixTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def plan(self, target, split_upstream):
        if split_upstream:
            target_mk = self.root / "target/linux/zte/zx279132/target.mk"
            target_mk.parent.mkdir(parents=True)
            target_mk.touch()
        output = self.root / "github_output"
        subprocess.run(
            [sys.executable, str(ROOT / "scripts/plan-matrix.py"),
             "--devices", str(ROOT / "configs/devices.json"),
             "--target", target, "--zwrt-dir", str(self.root)],
            env={**os.environ, "GITHUB_OUTPUT": str(output)},
            check=True,
            capture_output=True,
        )
        line = next(l for l in output.read_text().splitlines() if l.startswith("matrix="))
        return json.loads(line.split("=", 1)[1])["include"]

    def test_all_is_one_job_without_zx279132_subtarget(self):
        jobs = self.plan("all", split_upstream=False)
        self.assertEqual([(j["id"], j["subtarget"]) for j in jobs], [("all", "zx279133")])
        self.assertEqual(len(jobs[0]["profiles"].split(",")), 30)

    def test_all_splits_zx279132_boards(self):
        main, extra = self.plan("all", split_upstream=True)
        self.assertEqual((main["id"], main["subtarget"]), ("all", "zx279133"))
        self.assertEqual((extra["id"], extra["subtarget"]), ("all-zx279132", "zx279132"))
        self.assertEqual(set(extra["profiles"].split(",")), ZX279132_SLUGS)
        self.assertEqual(len(main["profiles"].split(",")), 27)
        self.assertTrue(main["apk_repo"])
        self.assertFalse(extra["apk_repo"])
        self.assertTrue(main["sr1010_embedded_initramfs"])
        self.assertFalse(extra["sr1010_embedded_initramfs"])

    def test_single_zx279132_board(self):
        (job,) = self.plan("zte_g7615", split_upstream=True)
        self.assertEqual((job["id"], job["subtarget"]), ("zte_g7615-mt76", "zx279132"))
        self.assertFalse(job["apk_repo"])


if __name__ == "__main__":
    unittest.main()
