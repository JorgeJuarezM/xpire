"""
Integration tests that run well-known Intel 8080 diagnostic programs.

The ROMs are not part of the repository. Download them with:

    python scripts/fetch_test_roms.py

Environment variables:

- ``XPIRE_TEST_ROMS``: directory with the ROMs
  (default: ``tests/integration/roms``).
- ``XPIRE_REQUIRE_TEST_ROMS=1``: fail instead of skipping when a ROM is
  missing (used in CI).
- ``XPIRE_SLOW_TESTS=1``: also run CPUTEST (tens of seconds).
- ``XPIRE_EXM_TESTS=1``: also run 8080EXM (tens of minutes).

Tests marked with ``expectedFailure`` document known CPU bugs. When a fix
makes one of them pass, unittest reports an "unexpected success": remove
the decorator in that same PR.
"""

import os
import unittest
from pathlib import Path

from tests.integration.cpm import CpmHarness, CpmResult

ROMS_DIR = Path(
    os.environ.get("XPIRE_TEST_ROMS", Path(__file__).resolve().parent / "roms")
)
REQUIRE_ROMS = os.environ.get("XPIRE_REQUIRE_TEST_ROMS") == "1"
SLOW_TESTS = os.environ.get("XPIRE_SLOW_TESTS") == "1"
EXM_TESTS = os.environ.get("XPIRE_EXM_TESTS") == "1"


def required_roms() -> list:
    roms = ["TST8080.COM", "8080PRE.COM"]
    if SLOW_TESTS:
        roms.append("CPUTEST.COM")
    if EXM_TESTS:
        roms.append("8080EXM.COM")
    return roms


def run_rom(test: unittest.TestCase, name: str, max_instructions: int) -> CpmResult:
    path = ROMS_DIR / name
    if not path.exists():
        test.skipTest(f"{name} not found in {ROMS_DIR}; run scripts/fetch_test_roms.py")

    harness = CpmHarness(path.read_bytes())
    try:
        result = harness.run(max_instructions)
    except Exception as error:
        test.fail(
            f"{name} crashed at PC=0x{harness.cpu.PC:04X}: {error}\n"
            f"Output so far:\n{''.join(harness.output)}"
        )

    test.assertTrue(
        result.finished,
        f"{name} did not finish after {max_instructions} instructions.\n"
        f"Output:\n{result.output}",
    )
    return result


class TestDiagnosticRoms(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Checked here and not in each test: a failure inside a test marked
        # with expectedFailure would be silently counted as "expected".
        if REQUIRE_ROMS:
            missing = [
                name for name in required_roms() if not (ROMS_DIR / name).exists()
            ]
            if missing:
                raise FileNotFoundError(
                    f"Missing ROMs in {ROMS_DIR}: {', '.join(missing)}. "
                    "Run scripts/fetch_test_roms.py"
                )

    @unittest.expectedFailure  # CPU bugs: #44-#53
    def test_tst8080(self):
        """Microcosm Associates 8080/8085 CPU Diagnostic (Kelly Smith test)."""
        result = run_rom(self, "TST8080.COM", max_instructions=100_000)
        self.assertIn("CPU IS OPERATIONAL", result.output, result.output)

    @unittest.expectedFailure  # CPU bugs: #44-#53
    def test_8080pre(self):
        """Preliminary test for the 8080/8085 CPU Exerciser."""
        result = run_rom(self, "8080PRE.COM", max_instructions=100_000)
        self.assertIn("8080 Preliminary tests complete", result.output, result.output)

    @unittest.skipUnless(SLOW_TESTS, "set XPIRE_SLOW_TESTS=1 to run")
    @unittest.expectedFailure  # Fails on DCR B aux carry: #46
    def test_cputest(self):
        """SuperSoft Associates Diagnostics II CPU test."""
        result = run_rom(self, "CPUTEST.COM", max_instructions=200_000_000)
        self.assertIn("CPU TESTS OK", result.output, result.output)

    @unittest.skipUnless(EXM_TESTS, "set XPIRE_EXM_TESTS=1 to run (very slow)")
    def test_8080exm(self):
        """8080/8085 CPU Exerciser with the CRCs of real hardware."""
        result = run_rom(self, "8080EXM.COM", max_instructions=10_000_000_000)
        self.assertIn("Tests complete", result.output, result.output)
        self.assertNotIn("ERROR", result.output, result.output)
