import fs from 'node:fs/promises';
import { chromium } from 'playwright';

// Only disposable synthetic browser helpers import this file. No page text,
// URLs, cookies, typed values or request headers enter the diagnostic record.
const originalLaunch = chromium.launch.bind(chromium);
chromium.launch = async (...args) => {
  const browser = await originalLaunch(...args);
  const originalClose = browser.close.bind(browser);
  browser.close = async (...closeArgs) => {
    const pages = browser.contexts().flatMap(context => context.pages()).filter(page => !page.isClosed());
    const page = pages.at(-1);
    const target = process.env.AFFINE_BROWSER_SCREENSHOT || process.env.KARAKEEP_BROWSER_SCREENSHOT;
    if (page && target?.startsWith('/evidence/') && target.endsWith('.png')) {
      const counts = {};
      for (const [name, selector] of Object.entries({ email:'input[type="email"]', password:'input[type="password"]',
            inputs:'input', buttons:'button', dialogs:'[role="dialog"]', editors:'[contenteditable="true"]' })) {
        counts[name] = await page.locator(selector).count().catch(() => -1);
      }
      const pathname = new URL(page.url()).pathname;
      const screen = /auth|sign-in|login/.test(pathname) ? 'authentication' :
                     /workspace/.test(pathname) ? 'workspace' : 'application';
      await fs.mkdir('/evidence', { recursive:true });
      // Also hide disposable account/key fields if a key-creation step fails.
      await page.screenshot({ path:target, fullPage:false, mask:[page.locator('input,textarea')] }).catch(() => {});
      console.log(JSON.stringify({ kind:'personal-safe-browser-state', screen, counts }));
    }
    return originalClose(...closeArgs);
  };
  return browser;
};
