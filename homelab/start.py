"""Guided, loopback-only launch using the existing per-app deployment contracts."""
from importlib import import_module
import http.client
import time
from pathlib import Path
import re

from . import glance
from .config import ConfigError, need
from .privatefs import atomic_json, create_private_directory, read_private, safe_path, verify_private

# Catalog ID, reviewed CLI adapter and a distinct suggested loopback port.
APPS = {
    'glance': ('glance', 18081),
    'uptime-kuma': ('kuma', 13001),
    'beszel': ('beszel', 18090),
    'stirling-pdf': ('stirling', 19000),
    'paperless-ngx': ('paperless', 18010),
    'affine': ('affine', 18020),
    'nextcloud': ('nextcloud', 18030),
    'firefly-iii': ('firefly', 18040),
    'vaultwarden': ('vaultwarden', 18050),
    'karakeep': ('karakeep', 18060),
    'immich': ('immich', 18070),
}


PROBES = {
    'glance': '/home', 'uptime-kuma': '/dashboard', 'beszel': '/api/beszel/first-run',
    'stirling-pdf': '/api/v1/info/status', 'paperless-ngx': '/', 'affine': '/',
    'nextcloud': '/status.php', 'firefly-iii': '/health', 'vaultwarden': '/alive',
    'karakeep': '/api/health', 'immich': '/api/server/ping',
}


def wait_for_service(name, port, timeout=240):
    """Check the published endpoint directly. Never follow redirects or use system proxies."""
    deadline = time.monotonic() + timeout
    detail = 'not ready'
    while time.monotonic() < deadline:
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        try:
            connection.request('GET', PROBES[name])
            response = connection.getresponse()
            if response.status == 200:
                return
            if name in ('paperless-ngx', 'affine') and response.status in (301, 302, 303, 307, 308):
                location = response.getheader('Location', '')
                if location.startswith('/') and not location.startswith('//'):
                    return
                if location.startswith(f'http://127.0.0.1:{port}/'):
                    return
            detail = f'HTTP {response.status}'
        except (http.client.HTTPException, OSError) as error:
            detail = type(error).__name__
        finally:
            connection.close()
        time.sleep(2)
    raise ConfigError(f'{name} started but http://127.0.0.1:{port} did not pass its local check '
                      f'({detail}). Retain the project. Check port forwarding and service health. '
                      'See docs/local-install.md before retrying.')


def select(value):
    choices = {alias: name for i, (name, (adapter, _)) in enumerate(APPS.items(), 1)
               for alias in (str(i), name, adapter)}
    result = []
    for raw in value.split(','):
        name = choices.get(raw.strip().lower())
        need(name and name not in result, 'Select listed applications once each, separated by commas.')
        result.append(name)
    return result


def ports(selected, overrides):
    result = {name: APPS[name][1] for name in selected}
    seen = set()
    for item in overrides:
        alias, _, text = item.partition('=')
        need(',' not in alias, 'Specify one app per port override.')
        name, = select(alias)
        need(name in result and name not in seen and text.isascii() and text.isdecimal()
             and len(text) <= 5 and 1024 <= int(text) <= 65535,
             'Use --port APP=NUMBER once per selected app, between 1024 and 65535.')
        result[name] = int(text)
        seen.add(name)
    need(len(set(result.values())) == len(result), 'Each app needs a different local port.')
    return result


def images(name, module, plan):
    refs = [plan['image']] if 'image' in plan else list(plan['images'].values())
    if name in ('vaultwarden', 'karakeep'):
        refs.append(module.browser_specification()['image'])
    need(refs and all(re.fullmatch(r'[a-z0-9][a-zA-Z0-9_./:-]*@sha256:[0-9a-f]{64}', ref)
                      for ref in refs), 'Expected digest-pinned images.')
    return sorted(set(refs))


def run(args, ask=input, tell=print):
    tell('HomeLab  |  New local installation')
    tell('Use sample data. Each app has its own project and storage. Only this computer can connect.')
    if not args.apps:
        for i, (name, (_, port)) in enumerate(APPS.items(), 1):
            tell(f'  {i:2}  {name:<18}  127.0.0.1:{port}')
    selected = select(args.apps or ask('Apps by name or number, separated by commas [glance] ').strip() or 'glance')
    need(not args.resume or (args.root and args.apps and not args.port and not args.plan_only),
         'Resume requires --root and --apps and uses the saved ports.')
    bindings = ports(selected, args.port)
    if not args.apps:
        changes = []
        for name, port in bindings.items():
            value = ask(f'Local port for {name} [{port}] ').strip()
            changes.append(f'{name}={value or port}')
        bindings = ports(selected, changes)
    default = Path.home() / 'HomeLabLocal'
    folder = safe_path(args.root or Path(ask(f'New private directory [{default}] ').strip() or default))
    if args.resume:
        verify_private(folder, directory=True)
        bindings = ports(selected, [f'{name}={read_private(folder / (name + ".json"))["port"]}'
                                    for name in selected])
    else:
        need(not folder.exists() and folder.parent.is_dir(),
             'Choose a new folder under an existing directory. Keep existing plans for status or restart.')
    for name, port in bindings.items():
        try:
            glance.port_free(port)
        except ConfigError as exc:
            raise ConfigError(f'{name} port {port} is busy. Select another port.') from exc
    tell('Checking local Docker and Compose...')
    runtime = glance.local_runtime()
    glance.docker(['compose', 'version'], context=runtime['context'])
    if {'vaultwarden', 'karakeep'} & set(selected):
        limits = glance.docker(['info', '--format', '{{.MemoryLimit}} {{.SwapLimit}}'],
                               context=runtime['context'])
        need(limits == 'true true',
             'Vaultwarden and Karakeep require enforced memory and swap limits. '
             'Select a compatible local engine or use Start-HomeLab-WSL.cmd with a dedicated '
             'Ubuntu engine. See docs/windows-wsl.md. No downloads or project changes.')
    if not args.resume:
        create_private_directory(folder)
    tell(f'Keep these private plans and this toolkit version for maintenance. Folder {folder}')
    prepared = []
    for name, port in bindings.items():
        key = APPS[name][0]
        module = import_module('.' + key, __package__)
        options = {'web': True} if name in ('vaultwarden', 'karakeep') else {}
        plan = module.make_plan(folder / name, port, runtime, **options)
        need(plan['access'] == 'loopback' and plan['docker_socket'] is False
             and plan['root'] == str(folder / name) and plan['port'] == port,
             'Unexpected access or storage in application plan.')
        module.validate_plan(plan)
        path = folder / (name + '.json')
        if args.resume:
            need(not (folder / name).exists() and read_private(path) == plan,
                 'Expected an unused plan for this directory, toolkit and Docker engine.')
        else:
            atomic_json(path, plan)
        prepared.append((name, module, path, plan, images(name, module, plan)))
        tell(f'  {name}  http://127.0.0.1:{port}  {path.name}')
    if args.plan_only:
        tell('Plans saved. No applications started. See docs/local-install.md to continue.')
        return 0
    tell('Review each private JSON before confirming. Press Enter to skip an app.')
    for name, module, path, plan, refs in prepared:
        key = APPS[name][0]
        tell(f'\n{name}  |  {path}')
        tell(f'Local URL  http://127.0.0.1:{plan["port"]}')
        for ref in refs:
            tell(f'  Image  {ref}')
        tell(f'Plan ID  {plan["plan_id"]}')
        confirm = ask('Paste the full plan ID to start this app, or Enter to skip ').strip()
        if not confirm:
            tell(f'Skipped {name}.')
            continue
        need(confirm == plan['plan_id'], f'Confirmation did not match. Stopped before starting {name}.')
        need(glance.local_runtime() == runtime and read_private(path) == plan,
             'Saved plan or Docker engine changed during review.')
        tell(f'After startup use python -I -B homelab_cli.py {key} status --plan "{path}"')
        for ref in refs:
            tell(f'Fetching {ref.split("@")[0]} by digest. Large downloads can take several minutes.')
            glance.docker(['pull', '--platform', 'linux/amd64', ref], context=runtime['context'], timeout=1800)
        tell(f'Starting {name}...')
        result = module.operate(plan, 'up', confirm)
        tell('Checking the local application endpoint...')
        wait_for_service(name, plan['port'])
        tell(f'{name}  {result["state"]}  {result["url"]}')
        tell('Open the local URL and complete the first-login checks in the module guide.')
    return 0
