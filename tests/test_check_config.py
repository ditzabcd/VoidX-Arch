import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CHECKER = Path(__file__).resolve().parents[1] / "scripts" / "check-config.py"


class CheckConfigTests(unittest.TestCase):
    def run_check(self, resolved, fragment):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / ".config"
            requested = root / "fragment"
            config.write_text(resolved)
            requested.write_text(fragment)
            return subprocess.run(
                [sys.executable, str(CHECKER), str(config), str(requested)],
                capture_output=True,
                text=True,
            )

    def test_rejects_missing_cpu_frequency_driver(self):
        result = self.run_check(
            "CONFIG_CPU_FREQ=y\n", "CONFIG_X86_ACPI_CPUFREQ=y\n"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CONFIG_X86_ACPI_CPUFREQ", result.stderr)

    def test_rejects_driver_reenabled_by_dependency(self):
        result = self.run_check(
            "CONFIG_X86_AMD_PSTATE=y\n", "# CONFIG_X86_AMD_PSTATE is not set\n"
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("requested n, resolved y", result.stderr)

    def test_accepts_dependency_promotion_and_removed_disabled_symbols(self):
        result = self.run_check(
            "CONFIG_CRYPTO_AES=y\n",
            "CONFIG_CRYPTO_AES=m\n# CONFIG_REISERFS_FS is not set\n",
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_rejects_builtin_driver_demoted_to_module(self):
        result = self.run_check(
            "CONFIG_EXT4_FS=m\n", "CONFIG_EXT4_FS=y\n"
        )
        self.assertNotEqual(result.returncode, 0)

    def test_handles_debug_info_none_choice_without_enabling_debug_info(self):
        result = self.run_check(
            "# CONFIG_DEBUG_INFO is not set\n", "CONFIG_DEBUG_INFO_NONE=y\n"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_check(
            "CONFIG_DEBUG_INFO=y\nCONFIG_DEBUG_INFO_DWARF5=y\n",
            "CONFIG_DEBUG_INFO_NONE=y\n",
        )
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_wrong_cpu_count(self):
        result = self.run_check("CONFIG_NR_CPUS=8192\n", "CONFIG_NR_CPUS=2\n")
        self.assertNotEqual(result.returncode, 0)

    def test_rejects_new_zram_backend_even_when_lz4_is_default(self):
        fragment = "CONFIG_ZRAM_DEF_COMP_LZ4=y\nCONFIG_ZRAM_BACKEND_LZ4=y\n"
        result = self.run_check(fragment + "CONFIG_ZRAM_BACKEND_NEW=y\n", fragment)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("CONFIG_ZRAM_BACKEND_NEW", result.stderr)


if __name__ == "__main__":
    unittest.main()
