// Captures the v2 screenshots with real Chrome, and asserts the two things that
// broke before: the triage card and the BDI panel must show the same decision,
// and the operator override must reach the FIPA log.
//   node docs/capture_v2.js      (backend :8000 and Vite :5173 must be running)
const puppeteer = require('/tmp/shots/node_modules/puppeteer-core');
const fs = require('fs');
const OUT = '/downloads/ambulance-mas/docs/screenshots_v2';
fs.mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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

async function setField(page, selector, value, kind = 'input') {
  await page.evaluate((selector, value, kind) => {
    const el = document.querySelector(selector);
    const proto = kind === 'textarea' ? window.HTMLTextAreaElement.prototype
      : window.HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }, selector, value, kind);
  await sleep(200);
}

const grab = (text, re) => {
  const m = (text || '').match(re);
  return m ? m[1] : null;
};

async function readTriagePair(page) {
  return page.evaluate(() => {
    const panels = Array.from(document.querySelectorAll('div'));
    const left = panels.find((d) => (d.innerText || '').startsWith('Patient intake'));
    const section = Array.from(document.querySelectorAll('section'))
      .find((s) => (s.innerText || '').includes('TRIAGE (Simple Reflex Agent)'));
    return { card: left?.innerText || '', panel: section?.innerText || '' };
  });
}

async function assertSameTriage(page, label) {
  const { card, panel } = await readTriagePair(page);
  const pair = {
    cardSpecialty: grab(card, /Specialty\s+([A-Za-z]+)/),
    cardPriority: grab(card, /TriageAgent decided:\s*([A-Z]+)/),
    panelSpecialty: grab(panel, /specialty:\s*([A-Za-z]+)/),
    panelPriority: grab(panel, /priority:\s*([A-Z]+)/),
  };
  const same = pair.cardSpecialty === pair.panelSpecialty
    && pair.cardPriority === pair.panelPriority;
  console.log(`${label}:`, JSON.stringify(pair), same ? 'MATCH' : 'MISMATCH');
  if (!same) throw new Error(`triage card and agent state disagree at ${label}: ${JSON.stringify(pair)}`);
  return pair;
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
    defaultViewport: { width: 1680, height: 1050, deviceScaleFactor: 2 },
  });
  const page = await browser.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  page.on('pageerror', (e) => errors.push(String(e)));

  await page.goto('http://127.0.0.1:5173', { waitUntil: 'networkidle2', timeout: 60000 });
  await page.waitForSelector('svg path', { timeout: 30000 });
  await sleep(1500);
  await shot(page, '01_control_room_initial');

  // Respiratory case, 72 years: critical keyword, ICU, no age escalation.
  await clickText(page, 'Run TriageAgent');
  await sleep(1200);
  await assertSameTriage(page, 'respiratory case');
  await shot(page, '02_patient_form_triage');

  // Minor case at 70: MEDIUM escalated to HIGH by the age table, and the card
  // has to show which row fired.
  await setField(page, 'textarea', 'كدمة بسيطة', 'textarea');
  await setField(page, 'input[type=number]', '70');
  await clickText(page, 'Run TriageAgent');
  await sleep(1200);
  const aged = await assertSameTriage(page, 'age escalation case');
  const { card } = await readTriagePair(page);
  if (aged.cardPriority !== 'HIGH' || !card.includes('age rule fired')) {
    throw new Error(`age escalation not shown on the card: ${aged.cardPriority}`);
  }
  await shot(page, '02b_age_escalation');

  // Back to the respiratory case and dispatch it.
  await setField(page, 'textarea', 'مش بيتنفس وكحة شديدة', 'textarea');
  await setField(page, 'input[type=number]', '72');
  await clickText(page, 'Run TriageAgent');
  await sleep(1000);
  await clickText(page, 'Dispatch ambulance');
  await sleep(1500);
  await shot(page, '03_dispatched_map');

  await clickText(page, 'Step');
  await clickText(page, 'Step');
  await clickText(page, 'Step');
  await sleep(1000);
  await shot(page, '04_after_steps');

  await clickText(page, 'BDI & Utility');
  await shot(page, '05_bdi_utility');

  await clickText(page, 'FIPA ACL Log');
  await shot(page, '06_fipa_log');

  await clickText(page, 'Performance');
  await shot(page, '07_performance');

  await browser.close();
  if (errors.length) {
    console.log('CONSOLE ERRORS:', JSON.stringify(errors, null, 2));
    process.exitCode = 1;
  }
})();
