// Drives the running dashboard with Chrome and captures the screenshots used in
// the Arabic walkthrough. Run from the repo root with both servers up:
//   node docs/capture.js
const puppeteer = require('/tmp/shots/node_modules/puppeteer-core');
const fs = require('fs');
const OUT = '/downloads/ambulance-mas/docs/screenshots';
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise(r => setTimeout(r, ms));

async function clickText(page, text, tag = 'button') {
  const ok = await page.evaluate((text, tag) => {
    const nodes = Array.from(document.querySelectorAll(tag));
    const el = nodes.find(n => (n.innerText || '').includes(text));
    if (!el) return false;
    el.click();
    return true;
  }, text, tag);
  if (!ok) throw new Error(`not found: ${text}`);
  await sleep(800);
}

async function shot(page, name) {
  await page.screenshot({ path: `${OUT}/${name}.png` });
  console.log('shot', name);
}

(async () => {
  const browser = await puppeteer.launch({
    executablePath: '/usr/bin/google-chrome',
    headless: 'new',
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--font-render-hinting=none'],
    defaultViewport: { width: 1680, height: 1020, deviceScaleFactor: 2 },
  });
  const page = await browser.newPage();
  const errors = [];
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', e => errors.push(String(e)));

  await page.goto('http://127.0.0.1:5173', { waitUntil: 'networkidle2', timeout: 60000 });
  await page.waitForSelector('svg polyline', { timeout: 30000 });
  await sleep(1500);
  await shot(page, '01_control_room_initial');

  await clickText(page, 'Scenario 1');
  await sleep(1200);
  await shot(page, '02_scenario1_start');
  await clickText(page, 'Step');
  await clickText(page, 'Step');
  await clickText(page, 'Step');
  await sleep(900);
  await shot(page, '03_scenario1_reroute');

  await clickText(page, 'BDI & Utility');
  await shot(page, '04_bdi_utility_tab');

  await clickText(page, 'FIPA ACL Log');
  await page.evaluate(() => {
    const btn = document.querySelector('div.space-y-2 > div button');
    if (btn) btn.click();
  });
  await sleep(700);
  await shot(page, '05_fipa_acl_log');

  await clickText(page, 'Performance');
  await sleep(700);
  await shot(page, '06_metrics_chart');

  await clickText(page, 'Scenario 2');
  await sleep(1200);
  await clickText(page, 'Step');
  await clickText(page, 'Step');
  await clickText(page, 'Step');
  await sleep(800);
  await clickText(page, 'BDI & Utility');
  await shot(page, '07_scenario2_hospital_full');

  await clickText(page, 'Scenario 3');
  await sleep(1200);
  await clickText(page, 'Step');
  await clickText(page, 'Step');
  await sleep(700);
  await shot(page, '08_scenario3_rush_hour');

  await page.evaluate(() => {
    const boxes = document.querySelectorAll('input[type=checkbox]');
    if (boxes[0]) boxes[0].click();
  });
  await sleep(1200);
  await shot(page, '09_pheromone_heatmap');
  await page.evaluate(() => {
    const boxes = document.querySelectorAll('input[type=checkbox]');
    if (boxes[0]) boxes[0].click();
  });
  await sleep(500);

  // Run the scenario to completion so the metrics panel has real totals.
  for (let i = 0; i < 12; i++) {
    const done = await page.evaluate(() => document.body.innerText.includes('status arrived'));
    if (done) break;
    await clickText(page, 'Step');
  }
  await clickText(page, 'Performance');
  await sleep(600);
  await shot(page, '10_metrics_rush_hour');

  const status = await page.evaluate(() => document.body.innerText.slice(0, 500));
  console.log('PAGE TEXT:', status.replace(/\n/g, ' | '));
  console.log('CONSOLE ERRORS:', errors.length ? errors.join(' || ') : 'none');
  await browser.close();
})().catch(e => { console.error('FAILED', e); process.exit(1); });
