"""Observe synthetic helper failures without changing application/default browser files."""
import hashlib
import json
import re
from pathlib import Path
from homelab.config import need
from homelab.privatefs import create_private_directory


def affine_editor(program):
    # A visible editor can still belong to the page that was open before the click.
    start = '      await newPage.click();'
    end = "      const parts = new URL(page.url()).pathname.split('/').filter(Boolean);"
    need(program.count(start) == program.count(end) == 1, 'AFFiNE editor helper contract changed')
    replacement = """      const previous = new URL(page.url()).pathname;
      await newPage.click();
      await page.waitForURL(url => url.pathname !== previous && url.pathname.startsWith('/workspace/'),
                            { timeout: 60_000 });
      const title = page.locator('doc-title .inline-editor:visible').first();
      await title.waitFor({ state: 'visible', timeout: 60_000 });
      await title.fill(TITLE);
      await title.filter({hasText: TITLE}).waitFor({state: 'visible', timeout: 30_000});
      await title.press('Enter');
      await page.waitForFunction(() => document.activeElement?.closest('affine-paragraph') ||
        window.getSelection()?.anchorNode?.parentElement?.closest('affine-paragraph'),
        undefined, { timeout: 30_000 });
      await page.keyboard.type(BODY, { delay: 20 });
      await page.locator('affine-note affine-paragraph').filter({hasText: BODY}).waitFor({
        state: 'visible', timeout: 30_000,
      });
"""
    program = program[:program.index(start)] + replacement + program[program.index(end):]
    # Local-to-cloud conversion can navigate to a new workspace ID. Establish
    # the server workspace first, before capturing a document ID or writing.
    before = '      const createdSyncedWorkspace = await createInitialSyncedWorkspace(page);'
    after = '      if (!createdSyncedWorkspace) await enableCloudWorkspace(page);'
    need(program.count(before) == program.count(after) == 1, 'Workspace bootstrap changed')
    program = program.replace(before, """      await createInitialSyncedWorkspace(page);
      const remoteIds = async () => {
        const reply = await page.request.post(BASE + '/graphql', {
          data: {query: 'query getWorkspaces { workspaces { id } }'},
          headers: {origin: BASE, referer: BASE + '/'},
          timeout: 15_000,
        });
        const body = await reply.json();
        if (!reply.ok() || body.errors || !Array.isArray(body.data?.workspaces)) {
          throw new Error('Workspace lookup failed');
        }
        return body.data.workspaces.map(row => row.id);
      };
      let ids = await remoteIds();
      if (!ids.length) {
        await enableCloudWorkspace(page);
        for (let i = 0; i < 30 && !ids.length; ++i) {
          await page.waitForTimeout(1000);
          ids = await remoteIds();
        }
      }
      if (ids.length !== 1 || !/^[a-zA-Z0-9_-]+$/.test(ids[0])) throw new Error('Expected one server workspace');
      const active = ids[0];
      await page.goto(BASE + '/workspace/' + active + '/all', {waitUntil:'domcontentloaded'});
      await dismissOpenInApp(page);
      await page.locator('[data-testid="sidebar-new-page-button"]:visible, [data-testid="new-page-button-trigger"]:visible')
        .first().waitFor({state:'visible', timeout:60_000});""")
    program = program.replace(after, """      if (workspaceId !== active || docId === 'all')
        throw new Error('Editor is outside the server workspace');""")
    # Only fixed stage labels are exported, never editor contents or error messages.
    for label, instruction in (
        ('new-page', 'await newPage.click();'), ('write-title','await title.fill(TITLE);'),
        ('focus-body', "await title.press('Enter');"), ('write-body', 'await page.keyboard.type(BODY,'),
        ('workspace', 'let ids = await remoteIds();'),
        ('cloud', 'await enableCloudWorkspace(page);'),
        ('open-cloud', "await page.goto(BASE + '/workspace/' + active"),
        ('sync', 'await workspace.engine.doc.waitForSynced('),
        ('read-title', "await page.locator('doc-title .inline-editor').first().filter("),
        ('read-body', "await page.locator('affine-note affine-paragraph').filter({ hasText: BODY })"),
        ('independent', 'await verifyIndependentSession(browser, workspaceId, docId);'),
    ):
        need(program.count(instruction) == 1, 'AFFiNE browser stage changed')
        # page.evaluate runs inside Chromium, so emit sync stage in the caller.
        if label == 'sync':
            instruction = 'await page.evaluate(async id => {'
            need(program.count(instruction) == 1, 'AFFiNE sync helper changed')
        program = program.replace(instruction, "console.log('affine-check-" + label + "'); " + instruction)
    return program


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
        program=affine_editor(program)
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
                    if failed and name == 'affine' and re.fullmatch(
                            r'affine-check-(new-page|write-title|focus-body|write-body|workspace|cloud|open-cloud|sync|read-title|read-body|independent)', line):
                        print(json.dumps({'failed_browser_trace':line}),flush=True)
                    try:value=json.loads(line)
                    except ValueError:continue
                    if isinstance(value,dict) and value.get('kind')=='personal-safe-browser-state':
                        print(json.dumps({'profile':name,'safe_browser_state':value}),flush=True)
            return result
        module.docker=observed
        try:return original_validate(plan,action,expected,evidence_name)
        finally:module.docker=original_docker
    module.browser_validate=validate
