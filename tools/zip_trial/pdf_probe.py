"""Exercise a group-membership candidate in a disposable, already verified extraction."""
import hashlib,json,os
from pathlib import Path

assert os.getenv("RUNNER_ENVIRONMENT")=="github-hosted" and os.name=='nt'
src=Path(os.environ['RUNNER_TEMP'])/'Published Kit/HomeLab-SelfHosting-1.0.0'
file=src/'homelab/stirling.py'
manifest=json.loads((src/'RELEASE-MANIFEST.json').read_bytes())
assert hashlib.sha256(file.read_bytes()).hexdigest()==manifest['files']['homelab/stirling.py']
data=file.read_text(encoding='utf8')
a="""        'cap_add': plan['capabilities'],"""
b="""                need(host.get('Tmpfs') == expected_tmpfs(), 'Temporary-filesystem drift')"""
assert data.count(a)==data.count(b)==1
data=data.replace(a,a+"""
        'group_add': ['1001'],""")
data=data.replace(b,"""                need(host.get('GroupAdd') == ['1001'], 'Startup group drift')
"""+b)
file.write_text(data,encoding='utf8',newline='\n')
print('Unpublished PDF candidate with one supplementary group. No extra capabilities.')
