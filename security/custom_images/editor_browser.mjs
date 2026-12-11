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
try {
  const context = await browser.newContext({ viewport: { width: 1360, height: 900 }, serviceWorkers: 'block' });
  await context.route('**/*', route => new URL(route.request().url()).origin === origin ? route.continue() : route.abort());
  const page = await context.newPage();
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
  try { await trust.first().waitFor({ timeout: 5000 }); await trust.first().click(); }
  catch (error) { if (!(error?.constructor?.name || '').startsWith('TimeoutError')) throw error; }
  stage = 'editor';
  await page.keyboard.press('Control+KeyP');
  await page.keyboard.type('main.c');
  await page.keyboard.press('Enter');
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
  console.log(JSON.stringify({ kind: 'custom-code-server-browser', stage, error_class: error?.constructor?.name || 'Error', passed: false }));
  process.exitCode = 2;
} finally { await browser.close(); }
