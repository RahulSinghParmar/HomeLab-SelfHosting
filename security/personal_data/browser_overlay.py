"""Observe synthetic helper failures without changing application/default browser files."""
import hashlib
import json
import re
from pathlib import Path
from homelab.config import need
from homelab.privatefs import create_private_directory


def compatible_program(name,program):
    if name=='affine':
        # Playwright isVisible() ignores its timeout argument. The original
        # fallback can reject a cold form before it renders. Wait for either
        # supported control instead; do not skip authentication or its results.
        start="  let email = page.getByPlaceholder('Enter your email address');"
        end="  await email.waitFor({ state: 'visible', timeout: 60_000 });"
        need(program.count(start)==program.count(end)==1,'AFFiNE sign-in helper contract changed')
        begin=program.index(start);finish=program.index(end,begin)+len(end)
        replacement='''  const email = page.locator('input[placeholder="Enter your email address"], form input[name="username"][type="email"]').first();
  await email.waitFor({ state: 'visible', timeout: 60_000 });'''
        program=program[:begin]+replacement+program[finish:]
    if name=='karakeep':
        # 0.36 adds an accessible password-visibility control. A partial
        # label matches both controls; keep real password login with an exact
        # input label and accept the publisher's changed button capitalization.
        old="page.getByLabel('Password').fill(credentials.fixture_password)"
        need(program.count(old)==1,'Karakeep password helper contract changed')
        program=program.replace(old,"page.getByLabel('Password', {exact:true}).fill(credentials.fixture_password)")
        old="{name: 'Sign In', exact: true}"
        need(program.count(old)==1,'Karakeep sign-in helper contract changed')
        program=program.replace(old,"{name: /^Sign in$/i}")
        for old,new in (("{ name: 'New API Key', exact: true }","{ name: /^New API key$/i }"),
                        ("{ name: 'Create', exact: true }","{ name: /^(Create|Create API key)$/i }")):
            need(program.count(old)==1,'Karakeep key-creation helper contract changed')
            program=program.replace(old,new)
        # These unauthenticated forms have no streaming requests. Waiting for
        # their scripts to finish avoids typing into pre-hydration React DOM,
        # whose first render otherwise clears an already filled email field.
        for route in ('signup','signin'):
            # Preserve the original source spacing while checking its exact
            # navigation contract rather than changing all page navigations.
            pattern=r"(baseUrl \+ '/"+route+r"', \{\s*waitUntil: )'domcontentloaded'(, timeout: 60_000\s*\})"
            program,count=re.subn(pattern,r"\1'networkidle'\2",program)
            need(count==1,'Karakeep authentication navigation contract changed')
    return program


def install(runtime,module,name):
    root=runtime.work/(name+'-browser-context')
    source=Path(__file__).resolve().parents[2]/'modules'
    assets=source/(name if name=='affine' else 'vaultwarden')/'browser'
    original=source/name/'browser'
    if not root.exists():
        create_private_directory(root)
        for filename in ('package.json','package-lock.json'):(root/filename).write_bytes((assets/filename).read_bytes())
        program=compatible_program(name,(original/'validate.mjs').read_text(encoding='utf-8'))
        (root/'validate.mjs').write_text("import './personal-diagnostics.mjs';\n"+program,encoding='utf-8')
        recipe=(original/'Dockerfile').read_text(encoding='utf-8')
        if name=='karakeep':
            need('COPY vaultwarden/browser/package.json vaultwarden/browser/package-lock.json ./' in recipe
                 and 'COPY karakeep/browser/validate.mjs ./validate.mjs' in recipe, 'Karakeep browser source contract changed')
            recipe=recipe.replace('COPY vaultwarden/browser/package.json vaultwarden/browser/package-lock.json ./','COPY package.json package-lock.json ./')
            recipe=recipe.replace('COPY karakeep/browser/validate.mjs ./validate.mjs','COPY validate.mjs ./validate.mjs')
        recipe+='\nCOPY personal-diagnostics.mjs ./personal-diagnostics.mjs\n'
        (root/'Dockerfile').write_text(recipe,encoding='utf-8')
        (root/'personal-diagnostics.mjs').write_bytes(Path(__file__).with_name('browser-diagnostics.mjs').read_bytes())
    identity=hashlib.sha256(json.dumps({path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in sorted(root.iterdir())},sort_keys=True).encode()).hexdigest()
    tag='hl-personal-'+name+'-browser:'+identity[:16]
    def build(plan):
        runtime.text(['docker','build','--pull=false','--tag',tag,root],timeout=900)
        return tag
    module.browser_source_id=lambda:identity
    module.browser_image_tag=lambda:tag
    module.build_browser_image=build
    original_validate=module.browser_validate
    def validate(plan,action,expected,evidence_name):
        original_docker=module.docker;failed=False
        def observed(arguments,**kwargs):
            nonlocal failed
            if len(arguments)==4 and arguments[:3]==['rm','-f','-v'] and failed:
                folder=Path(plan['root'])/'browser-evidence'
                target=folder/('error-'+action+'-'+evidence_name+'.png')
                if not target.exists():
                    try:
                        copier=module.copy_browser_evidence if name=='affine' else module.copy_container_file
                        copier(plan,arguments[3],'/evidence/'+action+'-'+evidence_name+'.png',target)
                    except Exception:pass
            result=original_docker(arguments,**kwargs)
            if arguments and arguments[0]=='wait':failed=result.strip()!='0'
            if arguments and arguments[0]=='logs':
                for line in result.splitlines():
                    try:value=json.loads(line)
                    except ValueError:continue
                    if isinstance(value,dict) and value.get('kind')=='personal-safe-browser-state':
                        print(json.dumps({'profile':name,'safe_browser_state':value}),flush=True)
            return result
        module.docker=observed
        try:return original_validate(plan,action,expected,evidence_name)
        finally:module.docker=original_docker
    module.browser_validate=validate
