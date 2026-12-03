/* Print an HTTP(S) page or local HTML in a fresh Playwright Chromium context. */
const fs = require('node:fs/promises');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

async function main() {
  const [input, output, ...options] = process.argv.slice(2);
  if (!input || !output || (options.length && (options.length !== 2 ||
      options[0] !== '--ready-selector' || !options[1]))) {
    throw new Error('Usage: node web_to_pdf.cjs URL-or-local-HTML output.pdf [--ready-selector CSS]');
  }
  const remote = /^https?:\/\//i.test(input);
  const target = remote ? new URL(input) : pathToFileURL(await fs.realpath(input));
  if (target.username || target.password) throw new Error('Use an input URL without embedded credentials');

  const launch = { headless: true, args: ['--disable-background-networking'] };
  if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH;
  else {
    try {
      await fs.access(chromium.executablePath());
    } catch {
      launch.channel = 'chrome';
    }
  }
  if (!remote) launch.args.push('--host-resolver-rules=MAP * ~NOTFOUND');

  const browser = await chromium.launch(launch);
  try {
    const context = await browser.newContext({ acceptDownloads: false, serviceWorkers: 'block' });
    if (!remote) {
      await context.route(/^https?:\/\//, route => route.abort());
    }
    const page = await context.newPage();
    await page.emulateMedia({ media: 'print' });
    const response = await page.goto(target.href, { waitUntil: 'load', timeout: 30000 });
    if (response && !response.ok()) throw new Error(`Navigation returned HTTP ${response.status()}`);
    if (options.length) await page.locator(options[1]).first().waitFor({ state: 'attached', timeout: 30000 });
    await page.waitForFunction(() => document.fonts.status === 'loaded', undefined, { timeout: 15000 });
    const bytes = await page.pdf({
      printBackground: true,
      preferCSSPageSize: true,
      format: 'A4',
      tagged: true,
      outline: true,
    });
    const file = await fs.open(output, 'wx');
    try {
      await file.writeFile(bytes);
    } catch (error) {
      const owned = await file.stat();
      await file.close();
      const named = await fs.lstat(output).catch(() => undefined);
      if (named?.dev === owned.dev && named.ino === owned.ino) await fs.unlink(output);
      throw error;
    }
    await file.close();
    console.log(JSON.stringify({ reader: browser.version(), bytes: bytes.length }));
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
