"""Accounts that node B takes over from node A. B only reads them; its own accounts always win."""
import json
import secrets
from pathlib import Path

from .accounts import account_role, is_company, is_shared
from .backup import account as portable
from .tinyproxy import atomic_write

SETTINGS, STATE = 'account-sharing.json', 'account-sharing-state.json'
MAX_ACCOUNTS = 500
EVERY = 60  # Seconds between two requests to node A.


class SharedAccountsError(ValueError):
    pass


def enabled(folder):
    return (Path(folder) / SETTINGS).is_file()


def read_state(folder):
    try:
        value = json.loads((Path(folder) / STATE).read_text(encoding='utf-8'))
        return value if isinstance(value, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def write_state(folder, **values):
    atomic_write(Path(folder) / STATE, json.dumps(values), 0o600)


def outgoing(accounts):
    """What node A sends: local accounts only. The company directory answers for its own users on each node."""
    return {name: portable(name, value) for name, value in accounts.items() if not is_company(value)}


def received(reply):
    """Check the reply of node A. None means that A does not share its accounts."""
    if not isinstance(reply, dict) or type(reply.get('shared')) is not bool:
        raise SharedAccountsError('Node A sent an invalid list of accounts.')
    if not reply['shared']:
        return None
    accounts = reply.get('accounts')
    if not isinstance(accounts, dict) or not 0 < len(accounts) <= MAX_ACCOUNTS:
        raise SharedAccountsError('Node A sent an invalid list of accounts.')
    try:
        return {name: portable(name, value) for name, value in accounts.items()}
    except ValueError:
        raise SharedAccountsError('Node A sent an invalid list of accounts.') from None


def merge(current, offered):
    """Replace the shared accounts by the offered ones. Returns the accounts and the names that B keeps for itself."""
    own = {name: value for name, value in current.items() if not is_shared(value)}
    taken = {name.lower() for name in own}
    result = dict(own)
    for name, value in (offered or {}).items():
        if name.lower() in taken:
            continue
        present = current.get(name)
        same = present is not None and all(present.get(key) == value.get(key) for key in ('password_hash', 'totp_secret')) \
            and account_role(present) == value['role']
        # A new revision ends the sessions of an account that changed on A.
        result[name] = present if same else dict(value, shared=True, revision=secrets.token_hex(16))
    return result, sorted(name for name in offered or {} if name.lower() in taken)


def keep(current):
    """Turn the shared accounts into accounts of this node, for example when node A will not return."""
    return {name: {key: item for key, item in value.items() if key != 'shared'} if is_shared(value) else value
            for name, value in current.items()}
