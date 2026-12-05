"""The installer reports release-check progress and failures without dumping the full report."""
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.deploy.install_terminal import TEST_EVENT_PREFIX, Phases, ReleaseCheckProgress

ROOT = Path(__file__).resolve().parents[2]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


test_runner = load('proxypermit_test_runner', 'scripts/dev/test.py')
installer = load('installer_progress', 'scripts/deploy/install.py')


def event(kind, **details):
    return TEST_EVENT_PREFIX + json.dumps(dict(event=kind, **details))


def sample_case():
    # Defined inside a function so test discovery does not run these deliberate failures.
    class Sample(unittest.TestCase):
        def test_passes(self):
            pass

        def test_fails(self):
            self.assertEqual(1, 2)

        def test_errors(self):
            raise RuntimeError('sample-error')

        @unittest.skip('not here')
        def test_skipped(self):
            pass
    return Sample


class ProgressEventTests(unittest.TestCase):
    def test_runner_emits_counts_outcomes_and_failure_details(self):
        Sample = sample_case()
        events = io.StringIO()
        result_class, emit = test_runner.progress_result(events)
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(Sample)
        emit('begin', total=suite.countTestCases())
        unittest.TextTestRunner(stream=io.StringIO(), resultclass=result_class, verbosity=2).run(suite)
        parsed = [json.loads(line[len(TEST_EVENT_PREFIX):]) for line in events.getvalue().splitlines()]
        self.assertEqual(parsed[0], {'event': 'begin', 'total': 4})
        outcomes = {item['test'].rsplit('.', 1)[-1]: item['outcome'] for item in parsed if item['event'] == 'result'}
        self.assertEqual(outcomes, {'test_passes': 'ok', 'test_fails': 'fail', 'test_errors': 'error', 'test_skipped': 'skip'})
        failures = {item['test'].rsplit('.', 1)[-1]: item['detail'] for item in parsed if item['event'] == 'failure'}
        self.assertEqual(set(failures), {'test_fails', 'test_errors'})
        self.assertIn('AssertionError', failures['test_fails'])
        self.assertIn('sample-error', failures['test_errors'])


class ProgressRenderingTests(unittest.TestCase):
    def feed(self, progress, lines):
        for line in lines:
            progress.feed(line)

    def test_plain_output_lists_each_module_and_a_summary(self):
        output = io.StringIO()
        progress = ReleaseCheckProgress(output, live=False)
        self.feed(progress, [
            event('begin', total=3),
            event('start', test='test_alpha.A.test_one'), event('result', test='test_alpha.A.test_one', outcome='ok'),
            event('start', test='test_alpha.A.test_two'), event('result', test='test_alpha.A.test_two', outcome='skip'),
            'stray output from a test',
            event('start', test='test_beta.B.test_one'), event('result', test='test_beta.B.test_one', outcome='ok'),
        ])
        progress.finish(True)
        text = output.getvalue()
        self.assertIn('test_alpha: 2 tests, ok (2/3)', text)
        self.assertIn('test_beta: 1 tests, ok (3/3)', text)
        self.assertIn('All 3 release checks passed', text)
        self.assertIn('1 skipped', text)
        self.assertNotIn('stray output', text)

    def test_failure_summary_names_tests_and_points_to_the_report(self):
        output = io.StringIO()
        progress = ReleaseCheckProgress(output, live=False)
        detail = '\n'.join(f'line {number}' for number in range(30)) + '\nAssertionError: 79 != 80'
        self.feed(progress, [
            event('begin', total=2),
            event('start', test='test_logging.L.test_rotation'),
            event('result', test='test_logging.L.test_rotation', outcome='fail'),
            event('failure', test='test_logging.L.test_rotation', outcome='fail', detail=detail),
        ])
        progress.finish(False, '/opt/proxypermit/backups/x/release-checks.log')
        text = output.getvalue()
        self.assertIn('1 of 2 release checks failed', text)
        self.assertIn('FAIL: test_logging.L.test_rotation', text)
        self.assertIn('AssertionError: 79 != 80', text)
        self.assertNotIn('line 0\n', text)  # Only the end of a long traceback.
        self.assertIn('Full test report: /opt/proxypermit/backups/x/release-checks.log', text)

    def test_live_output_rewrites_one_line_with_the_current_test(self):
        output = io.StringIO()
        progress = ReleaseCheckProgress(output, live=True)
        self.feed(progress, [event('begin', total=4), event('start', test='test_alpha.A.test_one')])
        self.assertIn('\r\033[2K', output.getvalue())
        self.assertIn('Testing 0/4', output.getvalue())
        self.assertIn('test_alpha · test_one', output.getvalue())
        self.feed(progress, [event('result', test='test_alpha.A.test_one', outcome='ok')])
        progress.finish(True)
        self.assertTrue(output.getvalue().endswith('All 1 release checks passed in 0 s.\n'))

    def test_malformed_events_are_ignored(self):
        progress = ReleaseCheckProgress(io.StringIO(), live=False)
        self.assertFalse(progress.feed(TEST_EVENT_PREFIX + '{not json'))
        self.assertFalse(progress.feed(TEST_EVENT_PREFIX + '[1, 2]'))
        self.assertFalse(progress.feed('ordinary line'))

    def test_phases_are_numbered_and_timed(self):
        output = io.StringIO()
        phases = Phases(['Build', 'Check'], output)
        phases.next('Build')
        phases.next('Check')
        phases.done()
        self.assertEqual(output.getvalue().count('Done in'), 2)
        self.assertIn('[1/2] Build', output.getvalue())
        self.assertIn('[2/2] Check', output.getvalue())
        with self.assertRaises(ValueError):
            phases.next('Unknown')


class ReleaseCheckProcessTests(unittest.TestCase):
    def release(self, body):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        script = Path(directory.name) / 'scripts/dev/test.py'
        script.parent.mkdir(parents=True)
        script.write_text(body, encoding='utf-8')
        return Path(directory.name)

    def test_passing_checks_stream_progress(self):
        release = self.release(
            'import json, sys\n'
            f'p = {TEST_EVENT_PREFIX!r}\n'
            'assert "--progress" in sys.argv and "--log" in sys.argv\n'
            'print(p + json.dumps({"event": "begin", "total": 1}))\n'
            'print(p + json.dumps({"event": "start", "test": "test_x.X.test_a"}))\n'
            'print(p + json.dumps({"event": "result", "test": "test_x.X.test_a", "outcome": "ok"}))\n')
        output = io.StringIO()
        installer.run_release_checks(sys.executable, release, None, release / 'report.log', stream=output)
        self.assertIn('All 1 release checks passed', output.getvalue())

    def test_failing_checks_show_failures_or_last_output(self):
        release = self.release('import sys\nprint("ImportError: missing dependency")\nsys.exit(1)\n')
        output = io.StringIO()
        with self.assertRaisesRegex(RuntimeError, 'release checks failed'):
            installer.run_release_checks(sys.executable, release, None, release / 'report.log', stream=output)
        self.assertIn('stopped after 0 of ? tests', output.getvalue())
        self.assertIn('ImportError: missing dependency', output.getvalue())
        self.assertIn('report.log', output.getvalue())


if __name__ == '__main__':
    unittest.main()
