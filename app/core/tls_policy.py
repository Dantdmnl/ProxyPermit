"""Minimum TLS versions for the management console and HA replication.

TLS 1.3 is required so OpenSSL 3.5 and later can negotiate hybrid post-quantum key
exchange (X25519MLKEM768). The management console may fall back to TLS 1.2 for
older reverse proxies or monitoring through MANAGER_TLS_MIN_VERSION; HA replication
always requires TLS 1.3 because both ends run ProxyPermit.
"""
import ssl

MANAGEMENT_SETTING = 'MANAGER_TLS_MIN_VERSION'
VERSIONS = {'1.3': ssl.TLSVersion.TLSv1_3, '1.2': ssl.TLSVersion.TLSv1_2}
HA_MINIMUM = ssl.TLSVersion.TLSv1_3


def management_minimum(values):
    """The configured management minimum as '1.3' or '1.2'; anything else is refused."""
    value = (values.get(MANAGEMENT_SETTING) or '1.3').strip()
    if value not in VERSIONS:
        raise ValueError(f'{MANAGEMENT_SETTING} must be 1.3 or 1.2.')
    return value


def management_version(values):
    return VERSIONS[management_minimum(values)]
