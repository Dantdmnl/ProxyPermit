"""The shared file lock reports contention instead of failing on a new lock file."""
import os
import tempfile
import unittest
from pathlib import Path

from app.core.files import LockTimeout, file_lock

if os.name == 'nt':
    import msvcrt  # pylint: disable=import-error

    def hold(handle):
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)

    def release(handle):
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl  # pylint: disable=import-error

    def hold(handle):
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def release(handle):
        fcntl.flock(handle, fcntl.LOCK_UN)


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

    def test_new_lock_file_locked_by_another_writer_is_busy_not_an_error(self):
        # A competing writer created the file and holds its lock before this
        # writer could initialize it; that is ordinary contention. On Windows the
        # byte-range lock is mandatory, so the initializing write is refused.
        with self.path.open('a+b', buffering=0) as holder:
            hold(holder)
            try:
                with self.assertRaises(LockTimeout):
                    with file_lock(self.path, timeout=0.2):
                        pass
            finally:
                release(holder)
        with file_lock(self.path, timeout=0.2):
            pass


if __name__ == '__main__':
    unittest.main()
