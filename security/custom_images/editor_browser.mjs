import { createRequire } from 'node:module';
const require = createRequire('/validation/package.json');
const { chromium } = require('playwright');
let stage = 'input';
const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const input = JSON.parse(Buffer.concat(chunks).toString());
const address = new URL(input.origin);
if (address.protocol !== 'http:' || address.hostname !== '127.0.0.1' || !/^\d+$/.test(address.port)) throw new Error('synthetic-loopback-only');
const origin = address.origin;
const browser = await chromium.launch({ headless: true });
let page;
try {
  const context = await browser.newContext({ viewport: { width: 1360, height: 900 }, serviceWorkers: 'block' });
  await context.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  page = await context.newPage();
  stage = 'anonymous-boundary';
  await page.goto(origin+'/?folder=/home/coder/project');
  await page.waitForURL(/\/login(?:\?|$)/);
  stage = 'password-field';
  await page.locator('input[type="password"]').fill(input.password);
  stage = 'submit-login';
  await page.getByRole('button', { name: /Submit|Log in|Sign in/i }).first().click();
  stage = 'workbench';
  await page.locator('.monaco-workbench').waitFor({ timeout: 90000 });
  const trust = page.getByRole('button', { name: /Yes, I trust/i });
  try { await trust.first().waitFor({ timeout: 15000 }); await trust.first().click(); }
  catch (error) { if (!(error?.constructor?.name || '').startsWith('TimeoutError')) throw error; }
  stage = 'quick-open';
  await page.keyboard.press('Control+KeyP');
  const quick = page.locator('.quick-input-widget:visible input').first();
  await quick.waitFor({ timeout: 30000 });
  stage = 'quick-query';
  await quick.fill('main.c');
  stage = 'quick-result';
  const file = page.locator('.quick-input-list .monaco-list-row').filter({ hasText: /main\.c/ }).first();
  await file.waitFor({ timeout: 60000 });
  await file.click();
  stage = 'editor';
  await page.locator('.monaco-editor .view-lines').filter({ hasText: 'HOMELAB_ISOLATED_COMPILER_FIXTURE' }).first().waitFor({ timeout: 60000 });
  if (!(await context.cookies()).some(cookie => cookie.httpOnly)) throw new Error('cookie-boundary');
  stage = 'reload';
  await page.reload();
  await page.locator('.monaco-workbench').waitFor({ timeout: 90000 });
  stage = 'logout';
  await page.goto(origin+'/logout');
  await page.goto(origin+'/?folder=/home/coder/project');
  await page.waitForURL(/\/login(?:\?|$)/);
  console.log(JSON.stringify({ kind: 'custom-code-server-browser', anonymous_login_required: true,
    authenticated_workbench: true, synthetic_source_rendered: true, http_only_cookie: true,
    reload_passed: true, logout_protected: true, private_content_used: false }));
} catch (error) {
  const state = {};
  if (page) {
    for (const [name, selector] of Object.entries({login:'input[type="password"]', workbench:'.monaco-workbench', quick:'.quick-input-widget:visible', editor:'.monaco-editor'}))
      state[name] = await page.locator(selector).count().catch(() => 0);
    await page.screenshot({path:'/evidence/browser.png',fullPage:false}).catch(() => {});
  }
  console.log(JSON.stringify({ kind: 'custom-code-server-browser', stage, state, error_class: error?.constructor?.name || 'Error', passed: false }));
  process.exitCode = 2;
} finally { await browser.close(); }
