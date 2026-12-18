"""Exercise the applications with synthetic settings and protected content."""
import copy
import json
import re

from homelab.config import need
from security.media_images import trial as mt
from security.personal_data.functional import Functional, SERVICE_KEYS
from security.personal_data.package_patch import inspect_image, TARGET_PATCHES, SHARP_SMOKE
from security.media_updates.layers import pins

CHECK_BUNDLE = """context = ssl.create_default_context(cafile=certifi.where())
if not (context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
        and context.cert_store_stats()['x509_ca'] > 20):
    raise ValueError('CA bundle failed validation')
"""
TRUST = '\nimport certifi, ssl\n' + CHECK_BUNDLE

# In-memory ONNX Identity graph with a single float input, no model downloads.
ML = TRUST + """
import anyio, numpy, onnxruntime as ort
from importlib.metadata import version
from urllib.request import urlopen
import json
if urlopen('http://127.0.0.1:3003/ping', timeout=5).read().strip(b'"\\n ') != b'pong':
    raise ValueError('Unhealthy ML service')
async def check():
    async with anyio.create_task_group() as group:
        group.start_soon(anyio.sleep, 0)
anyio.run(check)
def field(n, data):
    return bytes([n*8+2, len(data)]) + data
def value(name):
    shape = field(1, bytes([8,1]))
    tensor = bytes([8,1]) + field(2,shape)
    return field(1,name) + field(2,field(1,tensor))
node = field(1,b'x') + field(2,b'y') + field(4,b'Identity')
graph = field(1,node) + field(2,b'check') + field(11,value(b'x')) + field(12,value(b'y'))
model = bytes([8,8]) + field(7,graph) + field(8,bytes([16,13]))
options = ort.SessionOptions()
options.intra_op_num_threads = options.inter_op_num_threads = 1
session = ort.InferenceSession(model, options, providers=['CPUExecutionProvider'])
result = session.run(['y'], {'x':numpy.array([17.5],dtype=numpy.float32)})
if result[0].tolist() != [17.5] or not anyio.__file__.startswith('/opt/venv/'):
    raise ValueError('Inference or dependency path mismatch')
print(json.dumps(dict(anyio=version('anyio'), certifi=certifi.__version__, inference='cpu-identity')))
"""


class Media(mt.MediaLifecycle):
    reviewed_baseline = True

    def content(self, plan, pair, cred, phase, label, shared, *, seed=False):
        result = super().content(plan, pair, cred, phase, label, shared, seed=seed)
        name = self.runtime.profile
        rows = self.runtime.bind_images(pair)
        row = rows[name]
        observed = {'image':row['Image']}
        if name == 'lidarr':
            status = mt.fixtures.value(plan['ports'][name], '/api/v1/system/status', key=cred[name])
            version = status.get('runtimeVersion')
            need(version == ('8.0.27' if phase == 'before' else '8.0.34'), 'Unexpected live .NET version')
            observed['dotnet'] = version
        else:
            observed['companion'] = rows['radarr']['Image']
            script = ("import sys\nsys.path.insert(0, '/app/bazarr/bin/libs')\n"+TRUST+
                      "\nprint(certifi.__version__, certifi.where())")
            version, path = self.runtime.text(['docker','exec',row['Id'],'python3','-I','-B','-c',script]).split()
            need(path == '/app/bazarr/bin/libs/certifi/cacert.pem' and re.fullmatch(r'\d{4}\.\d+\.\d+',version),
                 'Unexpected CA bundle')
            need(phase == 'before' or version=='2026.10.23', 'Unexpected updated Certifi')
            observed.update(certifi=version, tls_verification=True)
        self.details.setdefault('runtime',{})[label] = observed
        return result


def upgrade(original, actual):
    result = copy.deepcopy(original)
    mapping = SERVICE_KEYS['immich']
    need(set(mapping) == set(result['services']), 'Unexpected Immich roles')
    for role,key in mapping.items():
        service = result['services'][role]
        need(service['image'] == actual['before'][key], 'Unexpected starting image')
        if key in ('server','machine_learning'):
            need(service['image'] != actual['after'][key], 'Incomplete matched release')
            service['image'] = actual['after'][key]
        else:
            need(service['image'] == actual['after'][key], 'Infrastructure image drift')
    return result


class Immich(Functional):
    def upgrade_spec(self, original):
        return upgrade(original, self.r.actual)

    def versions(self, module, plan, pair, phase):
        version = super().versions(module, plan, pair, phase)
        rows = self.r.rows(pair)
        observation = self.details['version_observations'][-1]
        images = {key:rows[service]['Image'] for service,key in SERVICE_KEYS['immich'].items()}
        need(images == {k:inspect_image(self.r,v)['Id'] for k,v in self.r.actual[phase].items()},
             'Unexpected Immich runtime identities')
        patch = TARGET_PATCHES['immich']
        app = rows['immich-server']['Id']
        need(self.execute(app,'dpkg-query','-W','-f=${Version}',patch['package']) == patch['after'],
             'OpenEXR regression')
        need(self.execute(app,'sh','-ec','cd /usr/src/app/server && exec node -e "$1"','smoke',SHARP_SMOKE)
             == 'sharp-roundtrip-ok','Sharp regression')
        ml = rows['immich-machine-learning']['Id']
        live = json.loads(self.execute(ml,'/opt/venv/bin/python','-I','-B','-c',ML))
        need(live['anyio'] == ('4.2.0' if phase=='before' else pins()['anyio']['version']), 'Unexpected AnyIO')
        check = ("from pip._vendor import certifi\nimport pip,ssl\n" + CHECK_BUNDLE +
                 "\nprint(pip.__version__,certifi.__version__)")
        pip, vendored = self.execute(ml,'/usr/local/bin/python3','-I','-B','-c',check).split()
        # The runtime string retains a zero-padded month, unlike wheel metadata.
        need((pip,vendored)==(('26.2.1','2026.06.17') if phase=='before' else ('26.3.1','2026.10.23')),
             'Unexpected system pip trust bundle')
        live.update(pip=pip, pip_certifi=vendored)
        observation.update(images=images, ml=live, openexr=patch['after'], sharp_roundtrip=True)
        return version
