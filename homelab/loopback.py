"""Direct, credential-safe HTTP for disposable application checks."""

import http.client
import re
import time
import urllib.error
import urllib.request

from .config import ConfigError, need


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_bytes(request, *, service, expected, timeout):
    """Retry dropped reads only. A write may already have reached the server."""
    method = request.get_method()
    need(request.type == "http" and re.fullmatch(r"127\.0\.0\.1:[0-9]{1,5}", request.host)
         and not request.has_proxy() and method in ("GET", "POST", "PUT"),
         "Invalid loopback request")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    action = f"{service} {method}"
    attempts = 3 if method == "GET" and request.data is None else 1
    for attempt in range(1, attempts + 1):
        try:
            try:
                response = opener.open(request, timeout=timeout)
            except urllib.error.HTTPError as error:
                response = error  # WebDAV uses a 404 to confirm an unused path.
            with response:
                status = response.status
                need(status in expected, f"{action} returned HTTP {status}")
                return status, response.read(), response.headers
        except (OSError, http.client.HTTPException) as error:
            cause = error.reason if isinstance(error, urllib.error.URLError) else error
            if isinstance(cause, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)):
                if attempt < attempts:
                    time.sleep(0.5 * attempt)
                    continue
                reason = "connection reset"
            elif isinstance(cause, ConnectionRefusedError):
                reason = "connection refused"
            elif isinstance(cause, TimeoutError):
                reason = "timeout"
            else:
                reason = "request failed"
            raise ConfigError(f"{action} loopback {reason}") from None
