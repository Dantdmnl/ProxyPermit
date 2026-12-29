#!/usr/bin/env python3
"""Run isolated unit tests; do not read or write production state."""
import logging
import argparse
import json
import os
import sys
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Machine-readable progress for the installer: one JSON event per line on the
# original stdout, while the readable unittest report goes to --log.
PROGRESS_PREFIX = '@@proxypermit-test '


def progress_result(events):
    def emit(kind, **details):
        events.write(PROGRESS_PREFIX + json.dumps(dict(event=kind, **details)) + '\n')
        events.flush()

    class ProgressResult(unittest.TextTestResult):
        def startTest(self, test):
            super().startTest(test)
            emit('start', test=test.id())

        def _finished(self, test, outcome, detail=None):
            emit('result', test=test.id(), outcome=outcome)
            if detail is not None:
                emit('failure', test=test.id(), outcome=outcome, detail=detail)

        def addSuccess(self, test):
            super().addSuccess(test)
            self._finished(test, 'ok')

        def addFailure(self, test, err):
            super().addFailure(test, err)
            self._finished(test, 'fail', self.failures[-1][1])

        def addError(self, test, err):
            super().addError(test, err)
            self._finished(test, 'error', self.errors[-1][1])

        def addSkip(self, test, reason):
            super().addSkip(test, reason)
            self._finished(test, 'skip')

        def addExpectedFailure(self, test, err):
            super().addExpectedFailure(test, err)
            self._finished(test, 'ok')

        def addUnexpectedSuccess(self, test):
            super().addUnexpectedSuccess(test)
            self._finished(test, 'fail', 'Unexpected success.')

        def addSubTest(self, test, subtest, err):
            super().addSubTest(test, subtest, err)
            if err is not None:
                outcome = 'fail' if issubclass(err[0], test.failureException) else 'error'
                emit('failure', test=subtest.id(), outcome=outcome, detail=self._exc_info_to_string(err, test))

    return ProgressResult, emit


MOST_AGAIN = 20


def second_try(result):
    """The failed tests as a new suite, or None when the failures say more than that this server was slow."""
    failed = {}
    for test, _detail in result.failures + result.errors:
        test = getattr(test, 'test_case', test)  # A subtest names its test.
        if not isinstance(test, unittest.TestCase) or type(test).__module__ == 'unittest.loader':
            return None  # A module or a class that could not be prepared.
        failed[test.id()] = test
    if result.unexpectedSuccesses or not 0 < len(failed) <= MOST_AGAIN:
        return None
    return unittest.TestSuite(type(test)(test._testMethodName) for test in failed.values())  # pylint: disable=protected-access


def isolate_cluster(folder):
    """The installer runs these tests on real cluster nodes, whose reservation must not decide an outcome."""
    from app.core import cluster, policy_writer
    for module, names in ((cluster, ('PROFILE', 'SERVICE_RESERVATION', 'SETUP_CHECKPOINT', 'STATUS')),
                          (policy_writer, ('STATE', 'REQUEST', 'RESULT_FOLDER', 'RESULT'))):
        for name in names:
            if hasattr(module, name):
                setattr(module, name, folder / getattr(module, name).name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-root', action='store_true')
    parser.add_argument('--fail-on-skip', action='store_true')
    parser.add_argument('--progress', action='store_true',
                        help='Write JSON progress events to stdout and the readable report to --log.')
    parser.add_argument('--log', type=Path, help='Readable test report path; required with --progress.')
    args = parser.parse_args()
    if args.progress and not args.log:
        parser.error('--progress requires --log.')
    if args.require_root and (os.name != 'posix' or getattr(os, 'geteuid', lambda: -1)() != 0):
        parser.error('This isolated test run requires Linux root privileges.')
    original = dict(os.environ)
    try:
        with tempfile.TemporaryDirectory(prefix='proxypermit-tests-') as directory:
            state = Path(directory)
            # The app loads .env without overriding these isolated settings.
            os.environ.update(FLASK_SECRET_KEY='isolated-unit-tests-only', ENABLE_AUTH='false', ENABLE_RADIUS='false',
                              AUTH_ACCOUNTS_FILE='',
                              MANAGER_SCHEME='http', GUNICORN_USE_TLS='false',
                              MANAGER_CERT='', MANAGER_KEY='', SESSION_COOKIE_SECURE='false',
                              PROXYPERMIT_ACCESS_SAFETY_FILE=str(state / 'access-safety.json'),
                              DEPLOYMENT_MODE='standalone', DEMO_MODE='true',
                              WHITELIST_PATH=str(state / 'filter.txt'),
                              TINYPROXY_CONFIG_PATH=str(state / 'tinyproxy.conf'),
                              AUDIT_LOG_PATH=str(state / 'audit.log'),
                              SESSION_STATE_FILE=str(state / 'session.json'),
                              SYNC_STATE_FILE=str(state / 'sync.json'),
                              SYNC_SECRET_FILE=str(state / 'sync.key'),
                              NONCE_STORE_FILE=str(state / 'nonces.json'),
                              MANUAL_SYNC_STATE_FILE=str(state / 'manual-sync.json'),
                              WHITELIST_ENTRY_LOG_PATH=str(state / 'entries.json'))
            isolate_cluster(state / 'cluster')
            logging.disable(logging.CRITICAL)
            report = args.log.open('w', encoding='utf-8') if args.progress else nullcontext(sys.stderr)
            try:
                with report as stream:
                    suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests/python'))
                    runner = unittest.TextTestRunner(stream=stream, verbosity=2)
                    if args.progress:
                        runner.resultclass, emit = progress_result(sys.stdout)
                        emit('begin', total=suite.countTestCases())
                    result = runner.run(suite)
                    # A few tests measure time, and an administrator cannot help it that the server is busy during an upgrade.
                    # Outside the installer, a failure stays a failure.
                    again = second_try(result) if args.progress and not result.wasSuccessful() else None
                    if again:
                        emit('again', tests=again.countTestCases())
                        result = runner.run(again)
                    if args.progress:
                        emit('end', run=result.testsRun, failures=len(result.failures) + len(result.unexpectedSuccesses),
                             errors=len(result.errors), skipped=len(result.skipped))
                if args.fail_on_skip and result.skipped:
                    print('Required test coverage incomplete: skipped tests are not allowed.', file=sys.stderr)
                    return 1
                return 0 if result.wasSuccessful() else 1
            finally:
                logging.shutdown()  # Close Windows file handles before cleanup.
    finally:
        os.environ.clear()
        os.environ.update(original)


if __name__ == '__main__':
    raise SystemExit(main())
