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


class SecondTryTests(unittest.TestCase):
    """On a busy server a test that measures time can fail. The installer then tries only the failed tests again."""

    def run_twice(self, case, runs=2):
        events = io.StringIO()
        result_class, _emit = test_runner.progress_result(events)
        runner = unittest.TextTestRunner(stream=io.StringIO(), resultclass=result_class)
        results = [runner.run(unittest.defaultTestLoader.loadTestsFromTestCase(case))]
        again = test_runner.second_try(results[0])
        if again:
            results.append(runner.run(again))
        self.assertEqual(len(results), runs)
        return results

    def test_only_the_failed_tests_run_again_with_a_fresh_start(self):
        ran = []

        class Slow(unittest.TestCase):
            def setUp(self):
                self.fresh = True

            def test_quick(self):
                ran.append('quick')

            def test_slow(self):
                ran.append('slow')
                self.assertTrue(self.fresh)
                self.fresh = False
                self.assertGreater(ran.count('slow'), 1)

            def test_parts(self):
                ran.append('parts')
                for part in range(3):
                    with self.subTest(part=part):
                        self.assertGreater(ran.count('parts'), 1)
        first, second = self.run_twice(Slow)
        self.assertEqual((len(first.failures), second.testsRun, second.wasSuccessful()), (4, 2, True))
        self.assertEqual(sorted(ran), ['parts', 'parts', 'quick', 'slow', 'slow'])

    def test_a_real_failure_stays_a_failure(self):
        self.assertFalse(self.run_twice(sample_case())[1].wasSuccessful())

    def test_a_class_that_cannot_be_prepared_or_many_failures_are_final(self):
        class Broken(unittest.TestCase):
            @classmethod
            def setUpClass(cls):
                raise OSError('missing')

            def test_one(self):
                pass
        self.run_twice(Broken, runs=1)
        many = type('Many', (unittest.TestCase,), {f'test_{number}': lambda self: self.fail() for number in range(test_runner.MOST_AGAIN + 1)})
        self.run_twice(many, runs=1)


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

    def test_a_second_attempt_is_shown(self):
        output = io.StringIO()
        progress = ReleaseCheckProgress(output, live=False)
        one, two = 'test_tls.T.test_time', 'test_tls.T.test_other'
        self.feed(progress, [
            event('begin', total=2), event('start', test=two), event('result', test=two, outcome='ok'),
            event('start', test=one), event('result', test=one, outcome='fail'), event('failure', test=one, outcome='fail', detail='AssertionError: 9 > 5'),
            event('again', tests=1), event('start', test=one), event('result', test=one, outcome='ok'),
        ])
        progress.finish(True)
        text = output.getvalue()
        self.assertIn('test_tls: 2 tests, 1 failed (2/2)', text)
        self.assertIn('Not passed: 1. Trying again', text)
        self.assertIn('test_tls: 1 tests, ok (2/2)', text)
        self.assertRegex(text, r'All 2 release checks passed in .*, 1 at the second attempt\.')
        self.assertNotIn('9 > 5', text)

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
