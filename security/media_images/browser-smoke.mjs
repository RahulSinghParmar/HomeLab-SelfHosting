import assert from 'node:assert/strict';
import { createHash, randomBytes } from 'node:crypto';
import { createServer } from 'node:http';
import { chromium } from 'playwright';

const marker = 'Synthetic recovery helper attachment';
const session = randomBytes(24).toString('hex');
const password = randomBytes(24).toString('hex');
const fixture = Buffer.from('HomeLab browser helper fixture\n');
const server = createServer(async (request, response) => {
  const signedIn = request.headers.cookie === `session=${session}`;
  if (request.url === '/session' && request.method === 'POST') {
    let body = '';
    for await (const chunk of request) body += chunk.toString();
    if (body.length <= 100 && new URLSearchParams(body).get('password') === password) {
      response.writeHead(303, { 'Set-Cookie': `session=${session}; HttpOnly; SameSite=Strict; Path=/`, Location: '/' });
    } else {
      response.writeHead(403);
    }
    return response.end();
  }
  if (request.url === '/artifact') {
    if (!signedIn) {
      response.writeHead(401);
      return response.end();
    }
    response.writeHead(200, { 'Content-Type': 'application/octet-stream', 'Content-Disposition': 'attachment; filename=fixture.bin' });
    return response.end(fixture);
  }
  response.setHeader('Content-Type', 'text/html; charset=utf-8');
  response.end(signedIn ? `<h1>${marker}</h1><a href="/artifact">Download fixture</a>` :
    '<form action="/session" method="post"><label>Password <input type="password" name="password"></label><button>Sign in</button></form>');
});

await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
const url = `http://127.0.0.1:${server.address().port}`;
let browser;
let stage = 'launch';
try {
  assert.notEqual(process.getuid(), 0);
  browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ acceptDownloads: true });
  const page = await context.newPage();
  stage = 'anonymous';
  assert.equal((await context.request.get(url + '/artifact')).status(), 401);
  stage = 'signin';
  await page.goto(url);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByRole('heading', { name: marker }).waitFor();
  stage = 'download';
  const [download] = await Promise.all([
    page.waitForEvent('download'), page.getByRole('link', { name: 'Download fixture' }).click(),
  ]);
  const digest = createHash('sha256');
  for await (const part of await download.createReadStream()) digest.update(part);
  assert.equal(digest.digest('hex'), createHash('sha256').update(fixture).digest('hex'));
  stage = 'separate';
  const separate = await browser.newContext();
  assert.equal((await separate.request.get(url + '/artifact')).status(), 401);
  console.log(JSON.stringify({ chromium: browser.version(), authenticated_download_exact: true, separate_session_denied: true }));
} catch (error) {
  console.error(`fixture-failure:${stage}:${error.name}`);
  process.exitCode = 1;
} finally {
  await browser?.close();
  await new Promise(resolve => server.close(resolve));
}
