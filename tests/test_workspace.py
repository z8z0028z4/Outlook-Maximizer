import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch

from outlook_maximizer import workspace


class PrivateWorkspaceTests(unittest.TestCase):
    def test_locked_workspace_does_not_discard_result(self):
        # Simulates WinError 32: a helper still holds a handle after the CLI exited.
        locked = PermissionError(32, "being used by another process")
        with patch.object(workspace.shutil, "rmtree", side_effect=locked), \
                patch.object(workspace.time, "sleep"):
            with workspace.private_workspace("outlook-test-lock-") as folder:
                path = Path(folder)
                result = "answer"
        self.assertEqual(result, "answer")
        self.assertTrue(path.is_dir())
        shutil.rmtree(path)

    def test_lock_released_during_retry_removes_workspace(self):
        real = shutil.rmtree
        calls = []

        def flaky(path):
            calls.append(path)
            if len(calls) < 3:
                raise PermissionError(32, "being used by another process")
            real(path)

        with patch.object(workspace.shutil, "rmtree", side_effect=flaky), \
                patch.object(workspace.time, "sleep"):
            with workspace.private_workspace("outlook-test-retry-") as folder:
                path = Path(folder)
        self.assertFalse(path.exists())
        self.assertEqual(len(calls), 3)

    def test_errors_inside_workspace_still_propagate(self):
        with self.assertRaises(ValueError):
            with workspace.private_workspace("outlook-test-error-") as folder:
                path = Path(folder)
                raise ValueError("boom")
        self.assertFalse(path.exists())

    def test_stale_leftovers_are_swept_and_recent_ones_kept(self):
        stale = Path(tempfile.mkdtemp(prefix="outlook-test-sweep-"))
        recent = Path(tempfile.mkdtemp(prefix="outlook-test-sweep-"))
        old = time.time() - workspace._STALE_AFTER_SECONDS - 60
        os.utime(stale, (old, old))
        try:
            workspace._sweep_stale("outlook-test-sweep-")
            self.assertFalse(stale.exists())
            self.assertTrue(recent.is_dir())
        finally:
            shutil.rmtree(recent, ignore_errors=True)
            shutil.rmtree(stale, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
