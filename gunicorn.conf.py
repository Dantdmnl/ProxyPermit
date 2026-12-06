"""Default Gunicorn settings for commands started in the release directory without --config.

The internal HA TLS endpoint (proxypermit-ha-tls.service) runs Gunicorn this way,
so this file gives it TLS 1.3 without rewriting its systemd unit. A rollback to an
older release, which lacks this file, keeps that release's behaviour. The management
console always passes --config deploy/gunicorn.conf.py and is not affected.
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.core import tls_policy  # noqa: E402


def ssl_context(conf, default_ssl_context_factory):
    context = default_ssl_context_factory()
    context.minimum_version = tls_policy.HA_MINIMUM
    return context
