"""Run released, single-use application exercises and read-only restart probes."""
import json
import time


# A profile's exercise verifies synthetic content through its own application API
# or browser. Never log the returned record, credentials or response body.
CASES = {
    'paperless-ngx': ('upload-open-edit-search', 'searchable_content_verified', '/'),
    'affine': ('create-edit-sync-restart-read',
               'browser_rendered independent_sessions restart_persistence', '/'),
    'nextcloud': ('webdav-upload-download-cron',
                  'marker_verified background_job_run', '/status.php'),
    'firefly-iii': ('synthetic-transaction-attachment-export-cron',
                    'integrity_report background_job_run', '/health'),
    'vaultwarden': ('register-create-encrypt-attach-restart-decrypt-download',
                    'browser_rendered decrypted_body attachment_downloaded independent_sessions restart_persistence',
                    '/alive'),
    'karakeep': ('register-key-bookmarks-search-export-restart',
                 'browser_rendered full_text_search asset_downloaded application_export_verified restart_persistence',
                 '/api/health'),
    'immich': ('upload-download-ml-isolation',
               'original_verified machine_learning_independent', '/api/server/ping'),
}


def exercise(name, cmd, get, check, mark):
    operation, flags, _ = CASES[name]
    record = cmd('exercise')
    check(record.get('status') == 'passed' and record.get('operation') == operation,
          'exercise-result')
    check(all(record.get(key) is True for key in flags.split()), 'exercise-evidence')
    if name == 'paperless-ngx':
        check(record.get('documents') == 1 and bool(record.get('tags')), 'edited-document')
    elif name == 'firefly-iii':
        check(record.get('transaction_groups') == 1 and record.get('export_files')
              and record.get('attachment', {}).get('bytes', 0) > 0, 'transaction-receipt-export')
    elif name in ('immich', 'nextcloud'):
        check(record.get('bytes', 0) > 0 and len(record.get('sha256', '')) == 64,
              'content-digest')
    mark(operation)


def _ready(name, get):
    code, body = get(CASES[name][2])
    if name in ('paperless-ngx', 'affine'):
        if code in (301, 302, 303, 307, 308):
            code, body = get('/accounts/login/' if name == 'paperless-ngx' else '/sign-in')
        return code == 200 and b'<html' in body.lower()
    if code != 200:
        return False
    if name == 'nextcloud':
        info = json.loads(body)
        return (isinstance(info, dict) and info.get('installed') is True
                and info.get('maintenance') is False and info.get('needsDbUpgrade') is False)
    if name == 'immich':
        info = json.loads(body)
        return isinstance(info, dict) and info.get('res') == 'pong'
    return True


def verify_after(name, cmd, get, check, mark):
    deadline = time.monotonic() + 60
    while True:
        try:
            if _ready(name, get):
                break
        except (OSError, ValueError):
            pass
        check(time.monotonic() < deadline, 'restart-http-unavailable')
        time.sleep(2)
    check(cmd('status').get('state') == 'running', 'restart-cli-state')
    mark('restart-http-and-cli')
