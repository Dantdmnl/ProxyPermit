"""Presentation for the installer wizard, using only the Python standard library."""
import json
import os
import select
import shutil
import sys
import time

TEST_EVENT_PREFIX = '@@proxypermit-test '


def _duration(seconds):
    seconds = int(round(seconds))
    return f'{seconds // 60} min {seconds % 60:02d} s' if seconds >= 60 else f'{seconds} s'


class Phases:
    """Numbered apply phases with the duration of each completed phase."""
    def __init__(self, titles, stream=None):
        self.titles = list(titles)
        self.stream = stream or sys.stdout
        self.index = 0
        self.started = None

    def next(self, title):
        if title not in self.titles:
            raise ValueError(f'Unknown installation phase: {title}')
        self.done()
        self.index = self.titles.index(title) + 1
        self.started = time.monotonic()
        self.stream.write(f'\n[{self.index}/{len(self.titles)}] {title}\n')
        self.stream.flush()

    def done(self):
        if self.started is not None:
            self.stream.write(f'      Done in {_duration(time.monotonic() - self.started)}.\n')
            self.stream.flush()
            self.started = None


class ReleaseCheckProgress:
    """Render test events: a live line on a terminal, one line per module otherwise."""
    def __init__(self, stream=None, live=None):
        self.stream = stream or sys.stdout
        self.live = (self.stream.isatty() and os.getenv('TERM', 'dumb') != 'dumb') if live is None else live
        self.total = self.done = self.skipped = self.failed = self.again = 0
        self.failures = []
        self.module = None
        self.module_counts = [0, 0]  # finished, not passed
        self.started = time.monotonic()
        self.summary = None
        self.drawn = False

    @staticmethod
    def _module(test_id):
        return test_id.split('.', 1)[0]

    @staticmethod
    def _name(test_id):
        return test_id.rsplit('.', 1)[-1]

    def feed(self, line):
        """Handle one output line; return True when it was a progress event."""
        _, marker, payload = line.partition(TEST_EVENT_PREFIX)
        if not marker:
            return False
        try:
            event = json.loads(payload)
        except ValueError:
            return False
        if not isinstance(event, dict):
            return False
        kind = event.get('event')
        if kind == 'begin':
            self.total = int(event.get('total') or 0)
        elif kind == 'start':
            module = self._module(str(event.get('test', '')))
            if module != self.module:
                self._close_module()
                self.module = module
            if self.live:
                self._draw(self._name(str(event.get('test', ''))))
        elif kind == 'result':
            self.done += 1
            self.module_counts[0] += 1
            if event.get('outcome') == 'skip':
                self.skipped += 1
            elif event.get('outcome') != 'ok':
                self.module_counts[1] += 1
                self.failed += 1
        elif kind == 'failure':
            self.failures.append((str(event.get('test', '')), str(event.get('outcome', 'fail')), str(event.get('detail', ''))))
        elif kind == 'again':
            self._close_module()
            self._clear()
            self.module = None
            self.again = int(event.get('tests') or 0)
            self.done -= self.failed  # They count when they pass.
            self.failed = 0
            self.failures = []
            self.stream.write(f'      Not passed: {self.again}. Trying again without the other checks, because a busy server can be too slow for them.\n')
            self.stream.flush()
        elif kind == 'end':
            self.summary = event
        return True

    def _draw(self, name):
        width = max(40, shutil.get_terminal_size().columns)
        count = f'{self.done}/{self.total}' if self.total else str(self.done)
        percent = f' {self.done * 100 // self.total:3d}%' if self.total else ''
        problems = f' · {len(self.failures)} failed' if self.failures else ''
        text = f'      Testing {count}{percent}{problems} · {self.module} · {name}'
        if len(text) > width - 1:
            text = text[:width - 2] + '…'
        self.stream.write('\r\033[2K' + text)
        self.stream.flush()
        self.drawn = True

    def _clear(self):
        if self.drawn:
            self.stream.write('\r\033[2K')
            self.stream.flush()
            self.drawn = False

    def _close_module(self):
        if self.module is None or self.live:
            return
        finished, bad = self.module_counts
        state = f'{bad} failed' if bad else 'ok'
        self.stream.write(f'      {self.module}: {finished} tests, {state} ({self.done}/{self.total or "?"})\n')
        self.stream.flush()
        self.module_counts = [0, 0]

    def finish(self, passed, log_path=None):
        self._close_module()
        self._clear()
        elapsed = _duration(time.monotonic() - self.started)
        skipped = f', {self.skipped} skipped' if self.skipped else ''
        if passed:
            again = f', {self.again} at the second attempt' if self.again else ''
            self.stream.write(f'      All {self.done} release checks passed in {elapsed}{again}{skipped}.\n')
        else:
            if self.failures:
                self.stream.write(f'      {len(self.failures)} of {self.total or self.done} release checks failed:\n')
                for test, outcome, detail in self.failures:
                    self.stream.write(f'\n      {outcome.upper()}: {test}\n')
                    for line in detail.rstrip().splitlines()[-12:]:
                        self.stream.write(f'        {line}\n')
            else:
                self.stream.write(f'      The release checks stopped after {self.done} of {self.total or "?"} tests.\n')
            if log_path:
                self.stream.write(f'\n      Full test report: {log_path}\n')
        self.stream.flush()


class InstallTerminal:
    def __init__(self):
        self.color = sys.stdout.isatty() and os.getenv('TERM', 'dumb') != 'dumb' and 'NO_COLOR' not in os.environ

    def accent(self, text):
        return f'\033[1;36m{text}\033[0m' if self.color else text

    def heading(self, text):
        print(f'\n{self.accent(text)}')

    def ask(self, label, default=None, validate=None, *, help_text=None):
        if help_text:
            print(f'    {help_text}')
        hint = f' [{default}]' if default is not None else ''
        while True:
            value = input(f'  {self.accent(">")} {label}{hint}: ').strip()
            if not value and default is not None:
                value = default
            if not value:
                print('    Enter a value.')
                continue
            try:
                return validate(value) if validate else value
            except ValueError as exc:
                print(f'    {exc}')

    def choose(self, label, options, default=0) -> int:
        self.heading(label)
        if (os.name == 'posix' and sys.stdin.isatty() and sys.stdout.isatty()
                and os.getenv('TERM', 'dumb') != 'dumb' and shutil.get_terminal_size().columns >= 76):
            return self.choose_with_arrows(options, default)
        for index, option in enumerate(options):
            marker = self.accent('*') if index == default else ' '
            print(f'  {marker} {index + 1}. {option}')

        def selection(value):
            if value not in {str(index) for index in range(1, len(options) + 1)}:
                raise ValueError(f'Choose a number from 1 to {len(options)}.')
            return value

        return int(self.ask('Choice', str(default + 1), selection)) - 1

    def choose_with_arrows(self, options, selected) -> int:
        import termios  # pylint: disable=import-error
        import tty  # pylint: disable=import-error

        fd = sys.stdin.fileno()
        previous = termios.tcgetattr(fd)

        def draw():
            for index, option in enumerate(options):
                label = f'{index + 1}. {option}'
                print(f'\033[2K  {self.accent("> " + label) if index == selected else "  " + label}')
            print('\x1b[2K  ↑/↓ or number · Enter to confirm', flush=True)

        draw()
        try:
            tty.setcbreak(fd, termios.TCSANOW)
            while True:
                key = os.read(fd, 1)
                if key in (b'', b'\x04'):
                    raise EOFError
                if key in (b'\r', b'\n'):
                    return selected
                if key == b'\x1b':
                    key = b''
                    for _ in range(2):
                        if not select.select([fd], [], [], 0.05)[0]:
                            break
                        key += os.read(fd, 1)
                if key in (b'[A', b'OA'):
                    selected = (selected - 1) % len(options)
                elif key in (b'[B', b'OB', b'\t'):
                    selected = (selected + 1) % len(options)
                elif key.isdigit() and 1 <= int(key) <= len(options):
                    selected = int(key) - 1
                else:
                    continue
                print(f'\033[{len(options) + 1}A\r', end='')
                draw()
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, previous)

    def review(self, plan, args):
        self.heading('Review your installation plan')
        print(f"  Action          {('Upgrade' if plan['action'] == 'upgrade' else 'Fresh installation')}")
        print(f"  Topology        {('Two-node HA' if plan['mode'] == 'ha' else 'Standalone node')}")
        print(f"  Web server      {plan['server']}")
        print(f"  Release path    {plan['installDir']}")
        if plan['action'] == 'install':
            console = plan['management']
            print(f"  Console         {console['scheme']}://{console['bind']}:{console['port']}/")
            if console['certificate'] == 'local-ca':
                print('  Certificate     Local CA · automatic renewal')
                print(f"  Names           {', '.join(console['certificateNames'])}")
            elif console['certificate'] == 'custom':
                print(f'  Certificate     Own certificate ({args.manager_cert})')
            print(f'  Administrator   {args.admin_user}')
        if getattr(args, 'management_cidr', None):
            print(f"  Protected IPs   {', '.join(args.management_cidr)}")
            print(f"  SSH ports       {', '.join(map(str, args.management_ssh_port or []))}")
            print(f"  Web ports       {', '.join(map(str, args.management_web_port or []))}")
        print(f"  UFW             {('Enable after adding rules' if args.enable_ufw else 'Keep current status')}")
        if plan.get('ha'):
            ha = plan['ha']
            print(f"  Local node      {ha['node'].upper()} · {ha['local']} · {ha['interface']}")
            print(f"  Peer node       {ha['peer']}")
            print(f"  Virtual IP      {ha['vip']}")
            print(f"  Client network  {ha['clients']}")
            print(f"  VRRP-ID         {ha['vrid']}")
        self.heading('Installation steps')
        for step in plan['steps']:
            print(f'  - {step}')
        print()
        for note in plan['notes']:
            print(f'  - {note}')
