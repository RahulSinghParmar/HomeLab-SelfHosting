from pathlib import Path
import hashlib, os, subprocess, sys
root=Path(os.environ['RUNNER_TEMP'])/'Published Kit/HomeLab-SelfHosting-1.0.0'
patch=Path(__file__).resolve().parent/'windows-drive-mounts.patch'
assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.name=='nt'
assert hashlib.sha256(patch.read_bytes().replace(b'\r\n',b'\n')).hexdigest()=='96cb1f852e0702f20f17bfa022a88de0262ecc38b8c5e6b566448ff830a493ef'
subprocess.run(['git','apply','--no-index',str(patch)],check=True,cwd=root)
sys.path.insert(0,str(root))
from homelab.bind_source import matches_bind
target = r'D:\a\_temp\Fresh Test\glance\glance.yml'
guest = '/mnt/d/a/_temp/Fresh Test/glance/glance.yml'
for good in [target, target.lower(), target.replace('\\','/'), guest]:
    assert matches_bind(good, target, windows=True)
for bad in [None,'',guest.upper(),guest.replace('/d/','/c/'),guest+'/..',
            guest.replace('/a/', '/a/b/../'), '/custom'+guest,
            guest+'.tmp', guest.replace('Fresh Test', 'Other User'), guest.replace('a/', 'a//'),
            '\\\\server\\share\\glance.yml', 'D:glance.yml', '../glance.yml', guest+'\x00']:
    assert not matches_bind(bad,target,windows=True)
assert matches_bind('/tmp/file', '/tmp/file', windows=False)
assert not matches_bind(guest, target, windows=False)
assert not matches_bind('/tmp/File','/tmp/file',windows=False)

print('Unpublished mount candidate only. Negative and positive path tests passed.')
