"""Queued administrative operations are audited once, with their requester and outcome."""
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest

from app.core import operations
from app.core.files import file_lock

IDS = ('a' * 32, 'b' * 32, 'c' * 32)


class OperationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'operations.json'
        self.events = []

    def audit(self, event, level, **details):
        self.events.append((event, level, details))

    def test_each_final_outcome_is_audited_once_for_its_requester(self):
        operations.track(self.path, IDS[0], 'management_https', 'renew', 'alice', 'admin', now=1000)
        operations.track(self.path, IDS[1], 'ha_setup', 'setup', 'bob', 'admin', now=1001)
        operations.track(self.path, IDS[2], 'cluster_web_preparation', 'stage', 'carol', 'admin', now=1002)
        phases = {IDS[0]: operations.COMPLETED, IDS[1]: operations.RECOVERY, IDS[2]: None}
        self.assertEqual(operations.settle(self.path, lambda _, key, __: phases[key], self.audit, now=1100), 2)
        self.assertEqual([(event, level, details['actor'], details['outcome'], details['request_id'])
                          for event, level, details in self.events],
                         [('admin_operation_finished', 'info', 'alice', 'completed', IDS[0]),
                          ('admin_operation_finished', 'warning', 'bob', 'requires-recovery', IDS[1])])
        self.assertEqual(self.events[0][2]['operation'], 'management_https')
        self.assertEqual(self.events[0][2]['actor_role'], 'admin')
        self.assertEqual(list(json.loads(self.path.read_text())), [IDS[2]])
        self.assertEqual(operations.settle(self.path, lambda _, key, __: phases[key], self.audit, now=1200), 0)
        self.assertEqual(len(self.events), 2)

    def test_an_operation_without_a_final_phase_requires_recovery_after_a_day(self):
        operations.track(self.path, IDS[0], 'ha_setup', 'setup', 'alice', 'admin', now=0)
        unknown = lambda *_: None
        self.assertEqual(operations.settle(self.path, unknown, self.audit, now=operations.ABANDONED), 0)
        self.assertEqual(operations.settle(self.path, unknown, self.audit, now=operations.ABANDONED + 1), 1)
        self.assertEqual(self.events[0][2]['outcome'], operations.RECOVERY)

    def test_unreadable_results_wait_and_a_busy_settler_is_not_awaited(self):
        operations.track(self.path, IDS[0], 'management_https', 'activate', 'alice', 'admin', now=0)
        def broken(*_):
            raise ValueError('Untrusted HTTPS control metadata.')
        self.assertEqual(operations.settle(self.path, broken, self.audit, now=10), 0)
        def slow(*_):
            raise subprocess.TimeoutExpired('systemctl', 3)
        self.assertEqual(operations.settle(self.path, slow, self.audit, now=10), 0)
        held, release = threading.Event(), threading.Event()
        def hold():
            with file_lock(str(self.path) + '.lock'):
                held.set(); release.wait(5)
        other = threading.Thread(target=hold); other.start()
        try:
            held.wait(5)
            self.assertEqual(operations.settle(self.path, lambda *_: operations.COMPLETED, self.audit, now=10), 0)
        finally:
            release.set(); other.join()
        self.assertEqual(self.events, [])
        self.assertEqual(operations.settle(self.path, lambda *_: operations.COMPLETED, self.audit, now=10), 1)

    def test_invalid_entries_are_refused_or_ignored_and_the_list_is_bounded(self):
        with self.assertRaises(ValueError):
            operations.track(self.path, 'not-an-id', 'management_https', 'renew', 'alice', 'admin')
        with self.assertRaises(ValueError):
            operations.track(self.path, IDS[0], 'shell', 'run', 'alice', 'admin')
        self.path.write_text(json.dumps({'x': {}, IDS[0]: {'operation': 'shell'}}))
        self.assertEqual(operations.read(self.path), {})
        self.path.write_text('not json')
        self.assertEqual(operations.read(self.path), {})
        for number in range(operations.LIMIT + 3):
            operations.track(self.path, f'{number:032x}', 'ha_setup', 'setup', 'alice', 'admin', now=number)
        kept = operations.read(self.path)
        self.assertEqual(len(kept), operations.LIMIT)
        self.assertNotIn(f'{0:032x}', kept)

    def test_nothing_to_settle_without_a_state_file(self):
        self.assertEqual(operations.settle(self.path, lambda *_: operations.COMPLETED, self.audit), 0)
        self.assertFalse(self.path.exists())


if __name__ == '__main__':
    unittest.main()
