"""Sign in with a company account through OpenID Connect.

Uses the authorization code flow with PKCE, a state and a nonce. The identity
provider decides who someone is; a claim in the ID token decides the role. This
module knows nothing about sessions: app.web.company keeps those.
"""
import base64
import hashlib
import json
import re
import secrets
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote_plus, urlencode, urlsplit

import jwt

from .accounts import ROLES
from .connection import FAILURES, explain, receive
from .tinyproxy import atomic_write

TIMEOUT, LEEWAY = 8, 120
MAX_RESPONSE = 512 * 1024
CONFIRM_AGE = 300
CLAIM, LABEL = re.compile(r'[A-Za-z0-9_.:/-]{1,128}'), re.compile(r'[^\x00-\x1f\x7f<>]{1,40}')
NAME = re.compile(r'[^\s<>"\\@]{1,64}@[^\s<>"\\@]{1,63}')
# Only signatures made with a private key of the provider; never "none" or a shared secret.
ALGORITHMS = ('RS256', 'RS384', 'RS512', 'PS256', 'PS384', 'PS512', 'ES256', 'ES384', 'ES512')


class CompanyError(ValueError):
    """The message is shown to the administrator who sets it up."""


class SignInError(CompanyError):
    """A sign-in that failed; reason is a short code for the sign-in page and the audit log."""
    def __init__(self, reason, message='', name=None):
        super().__init__(message or reason)
        self.reason, self.name = reason, name


def https_address(value, *, query=False):
    try:
        parts = urlsplit(value) if isinstance(value, str) and len(value) <= 1024 and value.isascii() else None
        return bool(parts and parts.scheme == 'https' and parts.hostname and not parts.username and not parts.password
                    and not parts.fragment and (query or not parts.query) and not re.search(r'[\s\x00-\x1f\\]', value) and parts.port != 0)
    except ValueError:
        return False


def _text(data, key, limit, error):
    value = data.get(key)
    value = value.strip() if isinstance(value, str) else ''
    if not value or len(value) > limit or not value.isprintable():
        raise CompanyError(error)
    return value


def role_values(given):
    """Which values give which role, highest role first."""
    roles, seen = {}, set()
    for role in ('admin', 'manager', 'monitor'):
        values = given.get(role) if isinstance(given, dict) else None
        if (not isinstance(values, list) or len(values) > 50
                or any(not isinstance(value, str) or not 0 < len(value) <= 256 or not value.isprintable() or value != value.strip()
                       for value in values)):
            raise CompanyError('Enter the values per role, one per line.')
        roles[role] = list(dict.fromkeys(values))
        if seen & set(values):
            raise CompanyError('Use each value for one role only.')
        seen.update(values)
    if not seen:
        raise CompanyError('Enter at least one value that gives a role.')
    return roles


def clean(data, previous=None):
    """Validated settings, or None when company sign-in is off. An empty secret keeps the saved one."""
    if not isinstance(data, dict) or type(data.get('enabled')) is not bool:
        raise CompanyError('Invalid input.')
    if not data['enabled']:
        return None
    issuer = _text(data, 'issuer', 512, 'Enter the HTTPS address of the identity provider.')
    if not https_address(issuer):
        raise CompanyError('Enter the HTTPS address of the identity provider.')
    issuer = issuer.removesuffix('/.well-known/openid-configuration')
    client = _text(data, 'clientId', 256, 'Enter the client ID.')
    secret = data.get('clientSecret')
    if not isinstance(secret, str) or len(secret) > 1024 or not secret.isprintable():
        raise CompanyError('Enter the client secret.')
    if not secret:
        # Never send a saved secret to another provider.
        if not previous or (previous['issuer'], previous['clientId']) != (issuer, client):
            raise CompanyError('Enter the client secret.')
        secret = previous['clientSecret']
    label = data.get('label') if isinstance(data.get('label'), str) else ''
    label = label.strip()
    if not LABEL.fullmatch(label):
        raise CompanyError('Enter a name for the button of at most 40 characters.')
    claim = _text(data, 'claim', 128, 'Enter the claim that contains the role.')
    if not CLAIM.fullmatch(claim):
        raise CompanyError('Enter the claim that contains the role.')
    return dict(issuer=issuer, clientId=client, clientSecret=secret, label=label, claim=claim, roles=role_values(data.get('roles')))


def read(path):
    try:
        saved = json.loads(Path(path).read_text(encoding='utf-8'))
        return clean(dict(saved, enabled=True)) if isinstance(saved, dict) else None
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError):
        return None  # Fail closed: local accounts still work.


def write(path, value):
    if value is None:
        Path(path).unlink(missing_ok=True)
    else:
        atomic_write(path, json.dumps(value, indent=2), 0o600)


def public(value):
    """The settings for the browser, without the secret."""
    return None if value is None else {key: item for key, item in value.items() if key != 'clientSecret'}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_arguments, **_named):
        return None


def fetch(address, body=None, headers=None):
    """JSON from the identity provider over verified HTTPS, without following redirects."""
    if not https_address(address, query=True):
        raise CompanyError('The identity provider returned an address that is not HTTPS.')
    request = urllib.request.Request(address, data=body, headers={'Accept': 'application/json', 'User-Agent': 'ProxyPermit', **(headers or {})})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=TIMEOUT) as response:  # noqa: S310 - HTTPS only
            text = receive(response, MAX_RESPONSE, 2 * TIMEOUT)
    except urllib.error.HTTPError as error:
        raise CompanyError(f'The identity provider answered with status {error.code}.') from None
    except FAILURES as error:
        raise CompanyError('The certificate of the identity provider could not be verified.' if isinstance(getattr(error, 'reason', error), ssl.SSLCertVerificationError)
                           else explain(error, 'The identity provider could not be reached.')) from None
    try:
        value = json.loads(text) if len(text) <= MAX_RESPONSE else None
    except ValueError:
        value = None
    if not isinstance(value, dict):
        raise CompanyError('The identity provider returned an unusable answer.')
    return value


def discover(settings):
    """The provider's own description. Its issuer has to be the configured one."""
    found = fetch(settings['issuer'].rstrip('/') + '/.well-known/openid-configuration')
    issuer = found.get('issuer')
    if not isinstance(issuer, str) or issuer.rstrip('/') != settings['issuer'].rstrip('/'):
        raise CompanyError('The identity provider has another issuer address. For Microsoft Entra ID, use the address with your own tenant ID.')
    if any(not https_address(found.get(key), query=True) for key in ('authorization_endpoint', 'token_endpoint', 'jwks_uri')):
        raise CompanyError('The identity provider returned an unusable answer.')
    return found


def begin():
    """Unpredictable values of one attempt; they stay in the browser's own signed session."""
    return dict(state=secrets.token_urlsafe(32), nonce=secrets.token_urlsafe(32), verifier=secrets.token_urlsafe(48), created=int(time.time()))


def authorization_address(settings, found, flow, redirect, *, confirm=False, hint=''):
    scope = 'openid profile email'
    if settings['claim'] == 'groups' and 'groups' in _listed(found.get('scopes_supported')):
        scope += ' groups'
    challenge = base64.urlsafe_b64encode(hashlib.sha256(flow['verifier'].encode('ascii')).digest()).rstrip(b'=').decode('ascii')
    query = dict(response_type='code', client_id=settings['clientId'], redirect_uri=redirect, scope=scope, state=flow['state'],
                 nonce=flow['nonce'], code_challenge=challenge, code_challenge_method='S256')
    if confirm:
        query.update(prompt='login', max_age='0')
        if hint:
            query['login_hint'] = hint
    address = found['authorization_endpoint']
    return address + ('&' if urlsplit(address).query else '?') + urlencode(query)


def _listed(value):
    if isinstance(value, str):
        return [value]
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def exchange(settings, found, code, redirect, verifier):
    """Trade the one-time code for an ID token."""
    form, headers = dict(grant_type='authorization_code', code=code, redirect_uri=redirect, code_verifier=verifier), {}
    if 'client_secret_post' in _listed(found.get('token_endpoint_auth_methods_supported')):
        form.update(client_id=settings['clientId'], client_secret=settings['clientSecret'])
    else:
        pair = quote_plus(settings['clientId']) + ':' + quote_plus(settings['clientSecret'])
        headers['Authorization'] = 'Basic ' + base64.b64encode(pair.encode('utf-8')).decode('ascii')
    headers['Content-Type'] = 'application/x-www-form-urlencoded'
    try:
        token = fetch(found['token_endpoint'], urlencode(form).encode('utf-8'), headers).get('id_token')
    except CompanyError as error:
        raise SignInError('provider', str(error)) from None
    if not isinstance(token, str) or len(token) > 64 * 1024:
        raise SignInError('provider', 'The identity provider returned no ID token.')
    return token


def verify(settings, found, token, nonce):
    """Check signature, issuer, audience, lifetime and nonce of the ID token."""
    try:
        header = jwt.get_unverified_header(token)
        if header.get('alg') not in ALGORITHMS:
            raise SignInError('token', 'The ID token uses an unsupported signature.')
        keys = [key for key in fetch(found['jwks_uri']).get('keys', [])
                if isinstance(key, dict) and key.get('kty') in ('RSA', 'EC') and key.get('use', 'sig') == 'sig'
                and (header.get('kid') is None or key.get('kid') == header['kid'])]
        if len(keys) != 1:
            raise SignInError('token', 'The signing key of the ID token is unknown.')
        key = jwt.PyJWK.from_dict(keys[0], algorithm=header['alg'])
        claims = jwt.decode(token, key, algorithms=[header['alg']], audience=settings['clientId'], issuer=found['issuer'],
                            leeway=LEEWAY, options=dict(require=['exp', 'iat', 'iss', 'aud', 'sub']))
    except (jwt.InvalidTokenError, jwt.PyJWKError) as error:
        raise SignInError('clock' if isinstance(error, (jwt.ExpiredSignatureError, jwt.ImmatureSignatureError)) else 'token',
                          'The ID token is not valid: ' + type(error).__name__) from None
    except SignInError:
        raise
    except (CompanyError, TypeError, AttributeError) as error:
        raise SignInError('provider', str(error)) from None
    if not isinstance(claims.get('nonce'), str) or not secrets.compare_digest(claims['nonce'].encode('utf-8'), nonce.encode('utf-8')):
        raise SignInError('token', 'The ID token belongs to another attempt.')
    if claims.get('azp', settings['clientId']) != settings['clientId'] or not claims['sub'] or len(claims['sub']) > 255:
        raise SignInError('token', 'The ID token belongs to another application.')
    return claims


def person(claims):
    """A recognizable name. It always holds an @, which local account names cannot contain."""
    host = urlsplit(claims['iss']).hostname
    preferred, email = (claims.get(key) if isinstance(claims.get(key), str) else '' for key in ('preferred_username', 'email'))
    for value in (preferred, email, f'{preferred}@{host}', f"{hashlib.sha256(claims['sub'].encode('utf-8')).hexdigest()[:12]}@{host}"):
        if NAME.fullmatch(value) and value.isprintable():
            return value.lower()
    raise SignInError('token', 'The ID token contains no usable name.')


def role_of(settings, claims):
    """The highest role that a value of the claim gives, or None."""
    claim, value = settings['claim'], claims
    if claim in claims:
        value = claims[claim]
    else:  # Keycloak nests its roles: realm_access.roles
        for part in claim.split('.'):
            value = value.get(part) if isinstance(value, dict) else None
    given = set(_listed(value))
    if value is None and claim in (claims.get('_claim_names') or {}):
        raise SignInError('groups', 'This user is in too many groups for the ID token. Use app roles instead.', person(claims))
    return next((role for role in ('admin', 'manager', 'monitor') if role in ROLES and given & set(settings['roles'][role])), None)


def recently(claims, now=None):
    """Whether the user really signed in again. Providers that do not report it are trusted to follow prompt=login."""
    moment = claims.get('auth_time')
    if moment is None:
        return True
    return type(moment) is int and (time.time() if now is None else now) - moment <= CONFIRM_AGE
