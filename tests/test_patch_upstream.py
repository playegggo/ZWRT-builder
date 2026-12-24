import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "patch-upstream.py"
spec = importlib.util.spec_from_file_location("patch_upstream", SCRIPT)
patch_upstream = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch_upstream)

DTS = """\
/dts-v1/;
/ {
    other {
        read-only;
    };
    partitions {
        partition@0 {
            label = "boot";
            read-only;
        };
        partition@100 {
            label = "factory";
            read-only; // calibration
        };
        partition@200 {
            label = "kernel";
        };
    };
};
"""
RECIPE = """\
define Device/zte_g7615av5
  $(Device/zte-xgpon-onu-nand-ubi)
  DEVICE_DTS := zx279133-zte-g7615av5
endef
"""


class G7615RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        dts_dir = self.root / "target/linux/zte/files/arch/arm64/boot/dts/zte"
        dts_dir.mkdir(parents=True)
        self.source = dts_dir / f"{patch_upstream.G7615_DTS}.dts"
        self.recovery = dts_dir / f"{patch_upstream.G7615_RECOVERY_DTS}.dts"
        self.recipe = self.root / "target/linux/zte/image/boards/community/zte_g7615av5.mk"
        self.recipe.parent.mkdir(parents=True)
        self.source.write_text(DTS)
        self.recipe.write_text(RECIPE)

    def test_only_recovery_partitions_become_writable_and_patch_is_idempotent(self):
        patch_upstream.patch_g7615av5_recovery(self.root)
        self.assertEqual(self.source.read_text(), DTS)
        result = self.recovery.read_text()
        self.assertEqual(result.count("read-only;"), 1)
        self.assertIn('label = "boot";', result)
        self.assertIn('label = "factory";', result)
        self.assertIn("other {\n        read-only;", result)
        self.assertIn(patch_upstream.G7615_RECOVERY_RECIPE, self.recipe.read_text())
        self.assertNotIn("  KERNEL =", self.recipe.read_text())
        recipe = self.recipe.read_text()
        patch_upstream.patch_g7615av5_recovery(self.root)
        self.assertEqual(self.recovery.read_text(), result)
        self.assertEqual(self.recipe.read_text(), recipe)

    def test_unexpected_recipe_fails_before_writing(self):
        self.recipe.write_text("DEVICE_DTS := another-board\n")
        with self.assertRaises(ValueError):
            patch_upstream.patch_g7615av5_recovery(self.root)
        self.assertFalse(self.recovery.exists())

    def test_upstream_initramfs_override_fails_before_writing(self):
        self.recipe.write_text(RECIPE.replace("endef", "  KERNEL_INITRAMFS := custom\nendef"))
        with self.assertRaises(ValueError):
            patch_upstream.patch_g7615av5_recovery(self.root)
        self.assertFalse(self.recovery.exists())

    def test_nested_partition_fails_instead_of_leaving_it_read_only(self):
        self.source.write_text(DTS.replace('label = "boot";', 'child { };\n            label = "boot";'))
        with self.assertRaises(ValueError):
            patch_upstream.patch_g7615av5_recovery(self.root)
        self.assertFalse(self.recovery.exists())

    def test_other_profiles_do_not_require_this_board(self):
        with mock.patch.object(patch_upstream, "patch_ubinize_image"), mock.patch.object(
            patch_upstream, "patch_g7615av5_recovery"
        ) as patch_recovery, mock.patch.object(
            patch_upstream.sys, "argv", ["patch-upstream.py", str(self.root), "zte_other"]
        ):
            self.assertEqual(patch_upstream.main(), 0)
            patch_recovery.assert_not_called()


if __name__ == "__main__":
    unittest.main()
