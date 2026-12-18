"""Offline, single-distribution replacement inside the disposable ML build."""
import hashlib
from importlib import metadata
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
import zipfile


def install():
    wheel = Path('/patch/anyio.whl')
    if sys.prefix != '/opt/venv' or hashlib.sha256(wheel.read_bytes()).hexdigest() != (
            '9f505dda5ac9f0c8309b5e8bd445a8c2bf7246f3ce950121e45ea15bc41d1494'):
        raise ValueError('Unexpected environment or wheel')
    dist = metadata.distribution('anyio')
    root = Path(dist.locate_file('')).resolve()
    if dist.version != '4.2.0' or root != Path('/opt/venv/lib/python3.13/site-packages'):
        raise ValueError('Unexpected baseline distribution')
    old = [root/'anyio', root/'anyio-4.2.0.dist-info']
    if any(not p.is_dir() or p.is_symlink() for p in old) or (root/'anyio-4.14.2.dist-info').exists():
        raise ValueError('Unexpected layout')
    entries = {}
    with zipfile.ZipFile(wheel) as archive:
        for info in archive.infolist():
            path = PurePosixPath(info.filename)
            if (path.is_absolute() or '..' in path.parts or len(path.parts) < 2
                    or path.parts[0] not in ('anyio', 'anyio-4.14.2.dist-info')
                    or path in entries or not stat.S_ISREG(info.external_attr >> 16)):
                raise ValueError('Unexpected wheel entry')
            entries[path] = archive.read(info)
    for directory in old:
        shutil.rmtree(directory)
    for path, data in entries.items():
        dest = root/path
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as stream:
            stream.write(data)
        dest.chmod(0o644)
    if metadata.version('anyio') != '4.14.2':
        raise ValueError('Installation failed')


if __name__ == '__main__':
    install()
