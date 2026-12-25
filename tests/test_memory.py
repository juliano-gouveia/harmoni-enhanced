"""Tests for the memory limit and background priority."""

import subprocess
import sys
import unittest
from unittest import mock

from utils import memory
from utils.system import hidden_subprocess_kwargs


class TestMemoryGuard(unittest.TestCase):
    def _reason(self, used: float, limit: int, starting: int = 0, free: float = 16000):
        """Return the guard's answer for made-up measurements in MB."""
        with mock.patch.object(memory, "app_memory_mb", return_value=used), \
                mock.patch.object(memory.psutil, "virtual_memory", return_value=mock.Mock(available=free * memory.MB)):
            return memory.MemoryGuard().hold_reason(limit, starting)

    def test_waits_at_the_limit(self):
        self.assertIsNone(self._reason(1000, 2))
        self.assertIn("2 GB", self._reason(2000, 2))

    def test_downloads_that_just_started_count(self):
        self.assertIsNone(self._reason(1500, 2, starting=1))
        self.assertIn("2 GB", self._reason(1500, 2, starting=4))

    def test_no_limit_still_protects_a_full_computer(self):
        self.assertIsNone(self._reason(50000, 0))
        self.assertIn("low on memory", self._reason(500, 0, free=900))

    def test_counts_programs_it_started(self):
        before = memory.app_memory_mb()
        child = subprocess.Popen([sys.executable, "-c", "x = b'1' * 80_000_000; print(1, flush=True); input()"],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, **hidden_subprocess_kwargs())
        try:
            child.stdout.readline()
            self.assertGreater(memory.app_memory_mb() - before, 70)
        finally:
            child.communicate(b"\n", timeout=10)

    @unittest.skipUnless(sys.platform == "win32", "Windows priorities")
    def test_downloads_and_what_they_start_run_below_normal(self):
        code = ("import subprocess,sys; print(subprocess.run([sys.executable,'-c',"
                "'import psutil; print(int(psutil.Process().nice()))'],capture_output=True,text=True).stdout)")
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                             **hidden_subprocess_kwargs(background=True)).stdout
        self.assertEqual(int(out), subprocess.BELOW_NORMAL_PRIORITY_CLASS)


if __name__ == "__main__":
    unittest.main()
