"""Local administrator accounts and one-time authenticator code verification."""
import hmac
import json
import re
import secrets
import time
from pathlib import Path

import pyotp
from werkzeug.security import check_password_hash

from .files import file_lock
from .tinyproxy import atomic_write

ROLES = frozenset({'admin', 'manager', 'monitor'})
ROLE_PERMISSIONS = {
    'admin': frozenset({'read', 'proxy', 'admin', 'self'}),
    'manager': frozenset({'read', 'proxy', 'self'}),
    'monitor': frozenset({'read', 'self'}),
}


def account_role(account):
    """Existing accounts retain admin rights; malformed explicit roles fail closed."""
    role = account.get('role', 'admin') if isinstance(account, dict) else None
    return role if isinstance(role, str) and role in ROLES else None


def permits(role, permission):
    return permission in ROLE_PERMISSIONS.get(role, ())


COMPANY_HASH = '!company'  # Not a password hash: no password ever matches it.
COMPANY_KEEP = 90 * 86400


def is_company(account):
    """Whether the identity provider signs this account in, instead of a local password."""
    return isinstance(account, dict) and isinstance(account.get('company'), dict)


def is_radius(account):
    """Whether a RADIUS server checks the password of this account."""
    return is_company(account) and account['company'].get('radius') is True


def is_shared(account):
    """Whether node B received this account from node A, which manages its password, 2FA and role."""
    return isinstance(account, dict) and account.get('shared') is True


def admin_count(accounts):
    """Administrators of this node itself: they get in when the identity provider or the other node does not answer."""
    return sum(account_role(account) == 'admin' and not is_company(account) and not is_shared(account) and isinstance(account.get('revision'), str)
               and bool(account['revision']) and isinstance(account.get('password_hash'), str)
               and bool(account['password_hash']) for account in accounts.values())


def load_accounts(path):
    with Path(path).open(encoding='utf-8') as handle:
        accounts = json.load(handle)
    if not isinstance(accounts, dict):
        raise ValueError('Invalid account file.')
    return accounts


def account_for(path, username):
    if not isinstance(username, str):
        return None
    account = load_accounts(path).get(username)
    if (isinstance(account, dict) and isinstance(account.get('revision'), str)
            and account['revision'] and isinstance(account.get('password_hash'), str) and account_role(account)):
        return account
    return None


def verify_password(account, password):
    return bool(account and not is_company(account) and check_password_hash(account['password_hash'], password))


def matching_totp_step(secret, code, now=None):
    if not isinstance(code, str) or not re.fullmatch(r'[0-9]{6}', code):
        return None
    if not isinstance(secret, str) or not re.fullmatch(r'[A-Z2-7]{32}', secret):
        return None
    totp = pyotp.TOTP(secret)
    current = int(time.time() if now is None else now) // totp.interval
    for step in (current, current - 1, current + 1):
        if hmac.compare_digest(totp.generate_otp(step), code):
            return step
    return None


def consume_totp(path, username, revision, step):
    if step is None:
        return False
    path = Path(path)
    with file_lock(str(path) + '.lock'):
        try:
            entries = json.loads(path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            entries = {}
        key = f'{username}:{revision}'
        if step <= entries.get(key, -1):
            return False
        entries[key] = step
        atomic_write(path, json.dumps(entries))
        return True


def save_company(path, name, identity, role, now=None):
    """Record a company account with its current role; without a role, remove it and end its sessions."""
    now = int(time.time() if now is None else now)
    path = Path(path)
    with file_lock(str(path) + '.lock'):
        accounts = load_accounts(path)
        if name in accounts and not is_company(accounts[name]):
            raise ValueError('A local account already has this name.')
        previous = next((item for item in accounts.values() if is_company(item) and item['company'] == identity), None)
        # The same person under a new name, a name that went to someone else, and accounts nobody used for months.
        result = {key: item for key, item in accounts.items() if not is_company(item) or (
            key != name and item['company'] != identity and now - item.get('seen', 0) < COMPANY_KEEP)}
        if role in ROLES:
            same = previous is not None and previous is accounts.get(name) and account_role(previous) == role
            result[name] = dict(password_hash=COMPANY_HASH, role=role, company=identity, seen=now,
                                revision=previous['revision'] if same else secrets.token_hex(16))
        if result != accounts:
            atomic_write(path, json.dumps(result, indent=2))
        return result.get(name)


def remove_company(path, *, radius=False):
    """Remove every account of this directory, which ends their sessions. Returns how many there were."""
    path = Path(path)
    with file_lock(str(path) + '.lock'):
        accounts = load_accounts(path)
        kept = {name: item for name, item in accounts.items() if not is_company(item) or is_radius(item) != radius}
        if len(kept) != len(accounts):
            atomic_write(path, json.dumps(kept, indent=2))
        return len(accounts) - len(kept)
