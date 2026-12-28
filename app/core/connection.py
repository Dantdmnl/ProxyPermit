"""Say why another server cannot be reached, in the same words for every function."""
import socket

NAME = 'The name of the server could not be resolved. Check the name and the DNS server of this node.'
SILENT = 'The server did not answer. Check the address and the port, and whether every firewall allows this connection, also outgoing on this node.'
REFUSED = 'The server refused the connection. Check the port and whether the service runs there.'
BLOCKED = 'The firewall of this node blocks this outgoing connection.'
CAUSES = ((socket.gaierror, NAME), (TimeoutError, SILENT), (ConnectionRefusedError, REFUSED), (PermissionError, BLOCKED))


def explain(error, fallback):
    """The cause of a failed connection, or the general message of the function."""
    for item in (error, getattr(error, 'reason', None)):  # urllib wraps the cause.
        for kind, message in CAUSES:
            if isinstance(item, kind):
                return message
    return fallback


def probe(host, port, fallback, timeout=5):
    """Why a program that gives no reason itself could not connect."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return fallback
    except (OSError, UnicodeError) as error:
        return explain(error, fallback)
