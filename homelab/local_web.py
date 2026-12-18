"""Allow one loopback port without giving the private application an external route."""
from .config import need
from .sandbox import digest

# Use Node from the browser runtime already pinned, inspected and pulled for these
# two profiles. A fixed TCP destination supports HTTP upgrades and WebSockets.
_RELAY = """const net = require('node:net');
const server = net.createServer(client => {
  const upstream = net.createConnection({host: 'app', port: PORT, family: 4});
  const close = () => { client.destroy(); upstream.destroy(); };
  for (const socket of [client, upstream]) {
    socket.on('error', close);
    socket.on('close', close);
    socket.setTimeout(300000, close);
  }
  client.pipe(upstream).pipe(client);
});
server.maxConnections = 128;
server.listen(8080, '0.0.0.0');
"""


def profile(image, target):
    need(target in (80, 3000), 'Unexpected private application port')
    return {'image': image, 'target': target, 'relay': digest(_RELAY), 'memory_mib': 96}


def roles(plan, services):
    return set(services) | ({'web'} if 'web' in plan else set())


def configure(plan, spec, labels):
    if 'web' not in plan:
        return spec
    settings = plan['web']
    ports = spec['services']['app'].pop('ports')
    need(len(ports) == 1 and ports[0]['target'] == settings['target']
         and ports[0]['host_ip'] == '127.0.0.1', 'Unexpected app port mapping')
    spec['networks']['entry'] = {'driver': 'bridge', 'labels': labels}
    spec['services']['web'] = {
        'image': settings['image'], 'pull_policy': 'never', 'labels': labels,
        'entrypoint': ['node', '-e', _RELAY.replace('PORT', str(settings['target']))],
        'command': [], 'user': '65534:65534', 'read_only': True,
        'ports': [{**ports[0], 'target': 8080}], 'networks': ['entry', 'default'],
        'depends_on': ['app'], 'restart': 'unless-stopped',
        'cap_drop': ['ALL'], 'security_opt': ['no-new-privileges:true'],
        'mem_limit': str(settings['memory_mib']) + 'm', 'pids_limit': 32, 'cpus': 0.5,
        'logging': {'driver': 'json-file', 'options': {'max-size': '2m', 'max-file': '2'}},
    }
    return spec


def check_network(plan, project, row):
    allowed = {project + '_default': True}
    if 'web' in plan:
        allowed[project + '_entry'] = False
    need(row['Name'] in allowed and row['Driver'] == 'bridge'
         and row['Internal'] is allowed[row['Name']], 'Private application network drift')


def inspect(plan, project, row, expected):
    host = row['HostConfig']
    config = row['Config']
    need(config['Image'] == expected['image'] and config['User'] == expected['user']
         and config['Entrypoint'] == expected['entrypoint'] and not config.get('Cmd')
         and not row['Mounts'] and host['ReadonlyRootfs'] and not host['Privileged']
         and host.get('CapDrop') == ['ALL'] and not host.get('CapAdd')
         and not host.get('Devices') and not host.get('DeviceRequests')
         and 'no-new-privileges:true' in host['SecurityOpt']
         and not host.get('ExtraHosts') and not host.get('Links')
         and host['NanoCpus'] == 500000000 and host['PidsLimit'] == 32
         and host['Memory'] == plan['web']['memory_mib'] * 1024**2
         and host['RestartPolicy']['Name'] == 'unless-stopped'
         and host['LogConfig'] == {'Type': 'json-file', 'Config': expected['logging']['options']},
         'Loopback listener configuration drift')
    ports = {'8080/tcp': [{'HostIp': '127.0.0.1', 'HostPort': str(plan['port'])}]}
    settings = row['NetworkSettings']
    need(host.get('PortBindings') == ports and
         set(settings['Networks']) == {project + '_default', project + '_entry'},
         'Loopback listener port or network drift')
    if row['State']['Running']:
        active = {key: value for key, value in (settings.get('Ports') or {}).items() if value}
        need(active == ports, 'Missing or unexpected active loopback port')
