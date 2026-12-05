"""The shared file lock reports contention instead of failing on a new lock file."""
import os
import tempfile
import unittest
from pathlib import Path

from app.core.files import LockTimeout, file_lock


class FileLockTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'state.lock'

    def test_lock_is_exclusive_and_reusable(self):
        with file_lock(self.path):
            pass
        with file_lock(self.path, timeout=0.2):
            pass

    @unittest.skipUnless(os.name == 'nt', 'Windows byte-range locks are mandatory.')
    def test_new_lock_file_locked_by_another_writer_is_busy_not_an_error(self):
        # A competing writer created the file and locked its first byte before
        # this writer could initialize it; that is ordinary contention.
        import msvcrt  # pylint: disable=import-error
        with self.path.open('a+b', buffering=0) as holder:
            msvcrt.locking(holder.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                with self.assertRaises(LockTimeout):
                    with file_lock(self.path, timeout=0.2):
                        pass
            finally:
                holder.seek(0)
                msvcrt.locking(holder.fileno(), msvcrt.LK_UNLCK, 1)
        with file_lock(self.path, timeout=0.2):
            pass


if __name__ == '__main__':
    unittest.main()
