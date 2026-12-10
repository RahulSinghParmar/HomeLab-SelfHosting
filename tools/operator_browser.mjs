// Only synthetic Glance pages on the selected disposable Docker network.
import { createRequire } from 'node:module';
const require = createRequire('/validation/package.json');
const { chromium } = require('playwright');
const browser = await chromium.launch({headless:true});
try {
  const context = await browser.newContext({viewport:{width:1280,height:900},serviceWorkers:'block'});
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    return url.origin === 'http://dashboard:8080' ? route.continue() : route.abort();
  });
  const page = await context.newPage();
  await page.goto('http://dashboard:8080/home', {waitUntil:'networkidle'});
  await page.getByText('Visibility starts here', {exact:true}).waitFor({state:'visible'});
  const good = page.locator('.monitor-site').filter({hasText:'Dashboard self-check'});
  const bad = page.locator('.monitor-site').filter({hasText:'Expected unavailable fixture'});
  if (!(await good.innerText()).includes('OK') || !(await bad.innerText()).includes('ERROR'))
    throw new Error('Synthetic monitor status mismatch');
  await page.screenshot({path:'/evidence/screenshot.png',fullPage:true});
  await page.getByRole('link', {name:'Operations',exact:true}).first().click();
  await page.getByText('Deliberate operations', {exact:true}).waitFor({state:'visible'});
  await page.reload({waitUntil:'networkidle'});
  await page.getByText('Deliberate operations', {exact:true}).waitFor({state:'visible'});
  console.log(JSON.stringify({kind:'homelab-glance-rendered-proof',home:true,operations:true,
                            monitor_ok:true,expected_error:true,reload:true}));
} finally { await browser.close(); }
