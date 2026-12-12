"""Bounded HTTP transport inside one owned service's isolated namespace."""
import base64
import json
from pathlib import Path

from homelab.config import need

PROBE = r"""
import base64, json, sys, urllib.error, urllib.request
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None
row=json.load(sys.stdin)
url='http://127.0.0.1:'+str(row['port'])
headers={'Origin':url, 'Referer':url+'/', **row['headers']}
request=urllib.request.Request(url+row['route'],data=None if row['data'] is None else
    base64.b64decode(row['data']),headers=headers,method=row['method'])
try:
    response=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(request,timeout=22)
except urllib.error.HTTPError as error:
    response=error
with response:
    data=response.read(2_000_001)
    if len(data)>2_000_000:
        raise ValueError('Oversized synthetic response')
    print(json.dumps({'status':response.code,'data':base64.b64encode(data).decode(),
        'content_type':response.headers.get_content_type(),'cookie':response.headers.get('Set-Cookie')}))
"""


def probe_image(root):
    return json.loads((Path(root)/'modules/glance/collector/image.json').read_bytes())['image']


def probe(runtime, container, port, route, method, headers, data):
    need(route.startswith('/') and not route.startswith('//') and '\r' not in route and '\n' not in route,
         'Invalid local application route')
    payload = {'route':route,'port':port,'method':method,'headers':headers,
               'data':base64.b64encode(data).decode() if data is not None else None}
    args = ['docker','run','--rm','-i','--network','container:'+container,
            '--cap-drop','ALL','--security-opt','no-new-privileges:true','--read-only',
            '--memory','64m','--pids-limit','24','--user','65534:65534',runtime.probe_image,
            'python','-I','-B','-c',PROBE]
    result = runtime.run(args,data=json.dumps(payload).encode(),check=False,timeout=45)
    if result.returncode:
        raise OSError('Isolated local HTTP probe did not connect')
    value = json.loads(result.stdout)
    value['data'] = base64.b64decode(value['data'])
    return value
