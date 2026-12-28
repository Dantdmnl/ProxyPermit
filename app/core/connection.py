"""Read answers of other servers within limits, and say in the same words why one cannot be reached."""
import http.client
import socket
import time

NAME = 'The name of the server could not be resolved. Check the name and the DNS server of this node.'
SILENT = 'The server did not answer. Check the address and the port, and whether every firewall allows this connection, also outgoing on this node.'
REFUSED = 'The server refused the connection. Check the port and whether the service runs there.'
BLOCKED = 'The firewall of this node blocks this outgoing connection.'
UNUSABLE = 'The server did not give a usable answer. Check the address and the port.'
CAUSES = ((socket.gaierror, NAME), (TimeoutError, SILENT), (ConnectionRefusedError, REFUSED), (PermissionError, BLOCKED),
          (http.client.HTTPException, UNUSABLE))
# Everything that urllib raises for a server that is away, or that does not speak HTTP properly.
FAILURES = (OSError, ValueError, http.client.HTTPException)


def explain(error, fallback):
    """The cause of a failed connection, or the general message of the function."""
    for item in (error, getattr(error, 'reason', None)):  # urllib wraps the cause.
        for kind, message in CAUSES:
            if isinstance(item, kind):
                return message
    return fallback


def receive(response, limit, seconds):
    """The body of an HTTP answer, or one byte more than the limit when it is larger.

    A timeout of the connection starts again with every byte, so a slow server needs a limit for the whole answer.
    """
    deadline, parts, size = time.monotonic() + seconds, [], 0
    while size <= limit and (part := response.read1(min(65536, limit + 1 - size))):
        parts.append(part)
        size += len(part)
        if time.monotonic() > deadline:
            raise TimeoutError
    if size <= limit and getattr(response, 'length', None):  # read1 does not report an answer that ends too early.
        raise http.client.IncompleteRead(b'', response.length)
    return b''.join(parts)


def probe(host, port, fallback, timeout=5):
    """Why a program that gives no reason itself could not connect."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return fallback
    except (OSError, UnicodeError) as error:
        return explain(error, fallback)
