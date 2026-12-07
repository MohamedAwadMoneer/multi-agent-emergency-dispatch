// Screenshots of the redesigned UI (light clinical palette). Run with both
// servers up: node docs/capture_ui.js
const puppeteer = require('/tmp/shots/node_modules/puppeteer-core');
const fs = require('fs');
const OUT = '/downloads/ambulance-mas/docs/screenshots_ui';
fs.mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function clickExact(page, text, tag = 'button') {
  const ok = await page.evaluate((text, tag) => {
    const el = Array.from(document.querySelectorAll(tag))
      .find((n) => (n.innerText || '').trim() === text);
    if (!el) return false;
    el.click();
    return true;
  }, text, tag);
  if (!ok) throw new Error(`not found exactly: ${text}`);
  await sleep(900);
}

async function clickText(page, text, tag = 'button') {
  const ok = await page.evaluate((text, tag) => {
    const el = Array.from(document.querySelectorAll(tag))
      .find((n) => (n.innerText || '').includes(text));
    if (!el) return false;
    el.click();
    return true;
  }, text, tag);
  if (!ok) throw new Error(`not found: ${text}`);
  await sleep(900);
}

(async () => {
  const browser = await puppeteer.launch({
    executablePath: '/usr/bin/google-chrome',
    headless: 'new',
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--font-render-hinting=none', '--hide-scrollbars'],
    defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: 1 },
  });
  const page = await browser.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(String(e)));

  await page.goto('http://127.0.0.1:5173', { waitUntil: 'networkidle2', timeout: 60000 });
  await page.waitForSelector('svg path', { timeout: 30000 });
  await page.evaluate(() => document.fonts.ready);
  await sleep(1200);

  // Clean slate: the backend keeps its state between page loads.
  await clickExact(page, 'Reset');
  await sleep(600);
  await clickText(page, 'Run TriageAgent');
  await sleep(1200);
  await clickText(page, 'Dispatch ambulance');
  await sleep(1400);
  for (let i = 0; i < 3; i += 1) await clickExact(page, 'Step');
  await sleep(700);
  await page.screenshot({ path: `${OUT}/01_main.png` });

  await sleep(200);
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 2 });
  await sleep(500);
  const triageCard = await page.$('section.panel');
  if (triageCard) await triageCard.screenshot({ path: `${OUT}/02_triage.png` });
  else await page.screenshot({ path: `${OUT}/02_triage.png` });
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
  await sleep(500);

  await clickText(page, 'FIPA log');
  await sleep(800);
  await page.screenshot({ path: `${OUT}/03_fipa.png` });

  // Run to arrival so the performance tab has real numbers on screen.
  await clickExact(page, 'Run');
  for (let i = 0; i < 45; i += 1) {
    const done = await page.evaluate(() => !document.body.innerText.includes('running'));
    if (done) break;
    await sleep(700);
  }
  await clickText(page, 'Performance');
  await sleep(900);
  await page.screenshot({ path: `${OUT}/04_performance.png` });

  const font = await page.evaluate(() => {
    const el = document.querySelector('h1');
    return getComputedStyle(el).fontFamily;
  });
  console.log('font on h1:', font);
  await browser.close();
  if (errors.length) {
    console.log('CONSOLE ERRORS:', JSON.stringify(errors, null, 2));
    process.exitCode = 1;
  }
})();
