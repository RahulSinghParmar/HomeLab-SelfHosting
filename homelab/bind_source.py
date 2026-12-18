"""Compare an inspected bind source to the reviewed local path."""
import ntpath
import os

from .config import ConfigError, logical_path


def matches_bind(source, path, *, windows=None):
    if not isinstance(source, str) or not source or '\x00' in source:
        return False
    expected = os.fspath(path)
    if windows is None:
        windows = os.name == 'nt'
    if not windows:
        return source == expected
    try:
        host = logical_path(expected, 'windows')
    except ConfigError:
        return False
    if expected.replace('/', '\\') != str(host):
        return False
    if source.startswith('/'):
        # These are Linux paths. Match the whole WSL or Docker Desktop path
        # exactly, including case, without resolving aliases or traversal.
        drive_path = host.drive[0].lower() + '/' + '/'.join(host.parts[1:])
        return source in ('/mnt/' + drive_path, '/run/desktop/mnt/host/' + drive_path)
    return ntpath.normcase(source) == ntpath.normcase(expected)
