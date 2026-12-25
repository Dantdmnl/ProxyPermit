"""The settings page: who sees which group, and when a recommended step is done."""
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from werkzeug.security import generate_password_hash

from app.core import accounts as store
from app.web import manager as main, settings
from app.web.settings_overview import recommended_steps

HASH = generate_password_hash('correct horse battery')
COMPANY = dict(password_hash=store.COMPANY_HASH, role='admin', revision='c', company=dict(subject='ada'))


def local(role='admin', **values):
    return dict(password_hash=HASH, revision='r-' + role, role=role, **values)


class SettingsOverviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        state = str(self.folder / 'session.json')
        for item in (patch.dict(os.environ, SESSION_STATE_FILE=state, UPDATE_CHECK='false'), patch.object(main, 'SESSION_STATE_FILE', state),
                     patch.object(main, 'ENABLE_AUTH', True), patch.object(main, 'AUTH_ACCOUNTS_FILE', str(self.folder / 'accounts.json')),
                     patch.object(settings, 'read_profile', return_value=None)):
            item.start()
            self.addCleanup(item.stop)

    def page(self, user='root', secure=True, **accounts):
        accounts = accounts or dict(root=local())
        (self.folder / 'accounts.json').write_text(json.dumps(accounts))
        client = main.app.test_client()
        base = 'https://localhost' if secure else 'http://192.0.2.5'
        with client.session_transaction(base_url=base) as session:
            session.update(user=user, session_version=main._get_session_version(), account_revision=accounts[user]['revision'])
        response = client.get('/settings', base_url=base, environ_overrides={} if secure else dict(REMOTE_ADDR='192.0.2.9'))
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    @staticmethod
    def steps(html):
        return {name: done == 'true' for name, done in re.findall(r'data-step="(\w+)" data-done="(\w+)"', html)}

    def test_steps_follow_the_state_of_the_node(self):
        self.assertEqual(self.steps(self.page()), dict(https=True, factor=False, admins=False, lockout=False, backup=False, notifications=False, updates=False))
        settings.read_profile.return_value = dict(managementNetworks=['192.0.2.0/24'], webPorts=[8000], sshPorts=[22], proxyPort=3128, revision='r')
        with patch('app.web.settings_overview.backup_schedule.read', return_value=dict(every='day')), \
                patch('app.web.settings_overview.notifications.read', return_value=dict(email=None, webhook=dict(url='x'))), \
                patch.dict(os.environ, UPDATE_CHECK='true'):
            steps = self.steps(self.page(root=local(totp_secret='A' * 32), second=local()))
        self.assertEqual(set(steps.values()), {True}, steps)

    def test_a_company_administrator_is_no_spare_and_has_no_factor_here(self):
        self.assertFalse(self.steps(self.page(root=local(), ada=COMPANY))['admins'])
        self.assertFalse(self.steps(self.page(root=local(), helper=local('manager')))['admins'])
        with main.app.test_request_context(base_url='https://localhost'):
            steps = recommended_steps(main.SESSION_STATE_FILE, dict(root=local(), ada=COMPANY), 'ada', editable=True, access_safety=None)
        self.assertNotIn('factor', steps)

    def test_an_unreadable_file_leaves_the_step_open(self):
        for name in ('backup-schedule.json', 'notifications.json'):
            (self.folder / name).write_text('{')
        steps = self.steps(self.page())
        self.assertEqual([steps['backup'], steps['notifications']], [False, False])

    def test_without_a_secure_connection_only_steps_that_work_there(self):
        self.assertEqual(self.steps(self.page(secure=False)), dict(https=False, lockout=False, updates=False))

    def test_groups_belong_to_the_role(self):
        accounts = dict(root=local(), pat=local('manager'), mon=local('monitor'))
        everyone = ['account', 'console', 'availability', 'messages']
        for user, expected in (('root', ['start', 'account', 'users', 'console', 'availability', 'messages', 'maintenance']), ('pat', everyone), ('mon', everyone)):
            html = self.page(user, **accounts)
            self.assertEqual(re.findall(r'id="settings-\w+" data-group="(\w+)"', html), expected)
            menu = html.split('class="settings-menu"', 1)[1].split('</nav>', 1)[0]
            self.assertEqual(re.findall(r'href="#(\w+)"', menu), expected)
            self.assertEqual(html.count('id="confirmPassword"'), 1)
            self.assertEqual(bool(self.steps(html)), user == 'root')


if __name__ == '__main__':
    unittest.main()
