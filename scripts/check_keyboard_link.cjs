/* Exercise a link in Chromium's PDF viewer without opening a desktop window. */
const path = require('node:path');
const fs = require('node:fs');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright');

const timeout = 10000;
const pluginSelector = 'embed[type="application/x-google-chrome-pdf"]';

async function focusPdf(page, source) {
  const isPdfFrame = frame => frame.url() === source &&
    frame.parentFrame()?.url().startsWith('chrome-extension://');
  // Begin watching before navigation so a fast viewer cannot race frame discovery.
  const [frame] = await Promise.all([
    page.waitForEvent('framenavigated', { predicate: isPdfFrame, timeout }),
    page.goto(source, { waitUntil: 'domcontentloaded', timeout }),
  ]);
  const state = await frame.parentFrame().waitForFunction(() => {
    const viewer = document.querySelector('pdf-viewer');
    return viewer?.initialLoadComplete_ && viewer.loadState_;
  }, undefined, { timeout });
  if (await state.jsonValue() !== 'success') throw new Error('Chromium did not load the PDF');
  const plugin = frame.locator(pluginSelector);
  await plugin.focus({ timeout });
  // One initial Tab transfers focus from the DOM element into the native PDF viewer.
  await page.keyboard.press('Tab');
  if (!await plugin.evaluate(element => element === element.ownerDocument.activeElement, undefined, { timeout })) {
    throw new Error('Keyboard focus did not enter the native PDF viewer');
  }
}

async function main() {
  const [file, target, ...options] = process.argv.slice(2);
  const legacy = options.length === 2 || options.length === 3;
  const tabs = Number((legacy ? options[2] : options[0]) ?? '1');
  if (!file || !target || !Number.isSafeInteger(tabs) || tabs < 1 || options.length > 3 ||
      (legacy && !options.slice(0, 2).every(value => Number.isFinite(Number(value))))) {
    throw new Error('Usage: node check_keyboard_link.cjs file.pdf expected-URL [tab-count]');
  }
  if (legacy) console.error('Blank-point coordinates are deprecated. The test focuses the PDF without a click.');
  const expected = new URL(target);
  if (!/^https?:$/.test(expected.protocol)) throw new Error('Expected an HTTP(S) link');
  const source = pathToFileURL(fs.realpathSync(file)).href;
  const launch = { headless: true, args: ['--disable-background-networking', '--host-resolver-rules=MAP * ~NOTFOUND'] };
  if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH;
  else launch.channel = 'chrome';
  const browser = await chromium.launch(launch);
  try {
    const context = await browser.newContext({ offline: true, viewport: { width: 1280, height: 720 } });
    const page = await context.newPage();
    const isExternalNavigation = request => request.isNavigationRequest() &&
      /^https?:/.test(request.url()) && request.frame() === page.mainFrame();
    let prematureNavigation = false;
    const detectPrematureNavigation = request => {
      if (isExternalNavigation(request)) prematureNavigation = true;
    };
    page.on('request', detectPrematureNavigation);
    try {
      await focusPdf(page, source);
    } catch (error) {
      throw new Error(`Could not focus a ready Chromium PDF viewer: ${error.message}`);
    }
    for (let index = 0; index < tabs; index++) await page.keyboard.press('Tab');
    if (prematureNavigation || page.url() !== source) throw new Error('Navigation occurred before Enter');
    page.off('request', detectPrematureNavigation);
    await Promise.all([
      page.waitForRequest(isExternalNavigation, { timeout }),
      page.waitForEvent('framenavigated', {
        predicate: frame => frame === page.mainFrame() && frame.url() !== source, timeout,
      }),
      page.keyboard.press('Enter'),
    ]);
    // The attempted destination, including any fragment, survives in offline history.
    // The viewer process may detach during navigation to the offline destination.
    const cdp = await context.newCDPSession(page);
    const history = await cdp.send('Page.getNavigationHistory');
    const entry = history.entries[history.currentIndex];
    if (entry?.transitionType !== 'link') throw new Error('Chromium did not record a link transition');
    if (entry.url !== expected.href) {
      throw new Error(`Enter requested ${entry.url}, expected ${expected.href}`);
    }
    console.log(JSON.stringify({ reader: browser.version(), file: path.basename(file), tabs,
      key: 'Enter', requested: entry.url, offline: true }));
  } finally {
    await browser.close();
  }
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
