"""Disposable, synthetic v1.0.0 application checks. Never print API responses."""
import json
import time


def _wait(probe, seconds, check, reason, interval=4):
    deadline = time.monotonic() + seconds
    while True:
        try:
            value = probe()
            if value:
                return value
        except (RuntimeError, OSError, ValueError):
            pass
        check(time.monotonic() < deadline, reason)
        time.sleep(interval)


def _page(get, path, *markers):
    status, body = get(path)
    return status == 200 and bool(body) and all(m in body.lower() for m in markers)


def _monitors(cmd, get):
    data = cmd('inspect-monitors')
    rows = data['monitors']
    if not (data['monitor_count'] == len(rows) == 2 and data['selected_public_monitor_count'] == 1
            and {m['name'] for m in rows} == {'Blueprint fixture', 'Blueprint self-check'}
            and all(m['latest_status'] == 1 and m['heartbeat_count'] > 0 for m in rows)):
        return False
    code, raw = get('/api/status-page/blueprint')
    return code == 200 and json.loads(raw)['config']['title'] == 'Blueprint synthetic status'


def _metrics(cmd):
    result = cmd('inspect-metrics')
    return (result['system_count'] == 1 and result['status'] == 'up'
            and result['history_count'] > 0 and bool(result['metric_fields']))


def _verify(name, cmd, get, check, mark, initial):
    if name == 'glance':
        _wait(lambda: _page(get, '/home', b'glance'), 90, check, 'glance-shell')
        _wait(lambda: _page(get, '/api/pages/home/content/', b'visibility starts here',
                            b'dashboard self-check'), 90, check, 'glance-home')
        _wait(lambda: _page(get, '/api/pages/operations/content/', b'deliberate operations'),
              60, check, 'glance-operations')
        mark('glance-home-and-operations')
    elif name == 'uptime-kuma':
        _wait(lambda: _page(get, '/dashboard', b'uptime kuma'), 150, check, 'kuma-dashboard')
        if initial:
            _wait(lambda: cmd('seed')['monitor_count'] == 2, 120, check, 'kuma-seed')
        _wait(lambda: _monitors(cmd, get), 150, check, 'kuma-heartbeats', 8)
        mark('kuma-two-live-monitors-and-status-page')
    elif name == 'beszel':
        _wait(lambda: _page(get, '/api/beszel/first-run', b'firstrun'), 120, check, 'beszel-api')
        if initial:
            _wait(lambda: cmd('seed')['paired'], 90, check, 'beszel-pairing')
        _wait(lambda: _metrics(cmd), 240, check, 'beszel-metrics', 10)
        mark('beszel-paired-and-metrics-recorded')
    elif name == 'stirling-pdf':
        _wait(lambda: _page(get, '/api/v1/info/status'), 210, check, 'stirling-api')
        _wait(lambda: cmd('status')['health'] == 'healthy', 160, check, 'stirling-health', 8)
        if initial:
            result = cmd('exercise')
            check(result['status'] == 'passed' and result['rotation_degrees'] == 90
                  and result['output_bytes'] > 0, 'stirling-rotation')
            mark('stirling-rotated-synthetic-pdf')
        else:
            mark('stirling-api-and-health')
    else:
        check(False, 'unknown-utility')


def exercise(name, cmd, get, check, mark):
    _verify(name, cmd, get, check, mark, True)


def verify_after(name, cmd, get, check, mark):
    _verify(name, cmd, get, check, mark, False)
