// Captures the current build as full 1920x1080 stills, one per tour beat.
//   node docs/capture_stills.js   (backend :8000 and Vite :5173 must be up)
const puppeteer = require('/tmp/shots/node_modules/puppeteer-core');
const fs = require('fs');
const path = require('path');

const OUT = '/downloads/ambulance-mas/docs/video3/shots';
fs.rmSync(OUT, { recursive: true, force: true });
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
  await sleep(400);
}

async function softClick(page, text, tag = 'button') {
  try { await clickText(page, text, tag); } catch (e) { console.log('skip:', text); }
}

async function clickExact(page, text) {
  const ok = await page.evaluate((label) => {
    const el = Array.from(document.querySelectorAll('button'))
      .find((b) => b.innerText.trim() === label && !b.disabled);
    if (!el) return false;
    el.click();
    return true;
  }, text);
  if (!ok) console.log('miss (exact):', text);
  return ok;
}

async function setField(page, selector, value, kind = 'input') {
  await page.evaluate((selector, value, kind) => {
    const el = document.querySelector(selector);
    const proto = kind === 'textarea' ? window.HTMLTextAreaElement.prototype
      : window.HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }, selector, value, kind);
  await sleep(250);
}

(async () => {
  const browser = await puppeteer.launch({
    executablePath: '/usr/bin/google-chrome',
    headless: 'new',
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--font-render-hinting=none',
           '--force-device-scale-factor=1', '--hide-scrollbars'],
    defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: 1 },
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
  await page.goto('http://127.0.0.1:5173', { waitUntil: 'networkidle2', timeout: 60000 });
  await page.waitForSelector('svg path', { timeout: 30000 });
  await sleep(1500);

  const shots = [];
  const shot = async (id, note) => {
    const file = path.join(OUT, `${id}.png`);
    await page.screenshot({ path: file });
    shots.push({ id, note, file });
    console.log('shot', id, note);
  };

  // 0. start from a clean state
  await clickExact(page, 'Reset');
  await sleep(1000);

  // 1. dashboard
  await shot('01', 'full dashboard');

  // 2. click a node on the map to set the emergency location
  const node = await page.evaluate(() => {
    const els = Array.from(document.querySelectorAll('g.node-pick'));
    const el = els[9] || els[0];
    const r = el.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2, count: els.length };
  });
  console.log('node targets:', node.count, 'clicking', node.x.toFixed(0), node.y.toFixed(0));
  await page.mouse.move(node.x, node.y, { steps: 14 });
  await page.mouse.click(node.x, node.y);
  await sleep(800);
  const readout = await page.evaluate(() => {
    const el = Array.from(document.querySelectorAll('*'))
      .find((n) => /node [NH]\d+/.test(n.textContent || '') && n.children.length === 0);
    return el ? el.textContent.trim() : '(no readout found)';
  });
  console.log('form readout:', readout);
  await shot('02', 'node clicked, location readout in the form');

  // 3. triage a critical case
  await setField(page, 'textarea', 'مش بيتنفس وكحة شديدة', 'textarea');
  await setField(page, 'input[type=number]', '72');
  await page.evaluate(() => {
    const b = Array.from(document.querySelectorAll('input[type=checkbox]'))[0];
    if (b && !b.checked) b.click();
  });
  await sleep(300);
  await clickText(page, 'Run TriageAgent');
  await sleep(900);
  await shot('03', 'triage result: ICU / CRITICAL with matched keywords');

  // 4. age escalation on a minor case (no bleeding, no critical keyword)
  await page.evaluate(() => {
    Array.from(document.querySelectorAll('input[type=checkbox]')).forEach((b) => {
      if (b.checked) b.click();
    });
  });
  await setField(page, 'textarea', 'كدمة بسيطة', 'textarea');
  await setField(page, 'input[type=number]', '70');
  await sleep(400);
  await clickText(page, 'Run TriageAgent');
  await sleep(1000);
  const prio4 = await page.evaluate(() => document.body.innerText.match(/Priority\s+\w+/g));
  console.log('shot 04 priority:', prio4);
  await shot('04', 'age escalation: minor case at 70 -> HIGH');

  // 5. dispatch: contract net and the utility table
  await page.evaluate(() => {
    const b = Array.from(document.querySelectorAll('input[type=checkbox]'))[0];
    if (b && !b.checked) b.click();
  });
  await setField(page, 'textarea', 'مش بيتنفس وكحة شديدة', 'textarea');
  await setField(page, 'input[type=number]', '72');
  await sleep(300);
  await clickText(page, 'Run TriageAgent');
  await sleep(800);
  await clickText(page, 'Dispatch ambulance');
  await sleep(1200);
  await shot('05', 'dispatch: contract net, utility table, planned leg');

  // 6. a couple of steps: the current leg shrinks, the planned leg stays dashed
  for (let i = 0; i < 2; i += 1) { await clickExact(page, 'Step'); await sleep(600); }
  await shot('06', 'in transit: current leg solid, planned leg dashed');

  // 7. close a road mid-route and let the ambulance replan around it
  await softClick(page, 'S1: Sudden Road Closure');
  await sleep(1200);
  for (let i = 0; i < 2; i += 1) { await clickExact(page, 'Step'); await sleep(600); }
  const closure = await page.evaluate(() => {
    const t = document.body.innerText;
    const m = t.match(/closed[^\n]*/i);
    return m ? m[0].slice(0, 90) : '(no closure text)';
  });
  console.log('closure:', closure);
  await shot('07', 'road closure fired mid-route, replanned dashed leg');

  // 7b. the closure run is left as captured; the metrics beat uses a clean S3 run
  await clickExact(page, 'Pause');
  await sleep(400);

  // 8. FIPA log
  await softClick(page, 'FIPA log');
  await sleep(900);
  await shot('08', 'FIPA log with ordinals');

  // 9. a clean run to completion on S3, then the performance tab
  await clickExact(page, 'Reset');
  await sleep(800);
  await softClick(page, 'S3: Rush Hour Traffic Spike');
  await sleep(900);
  await clickExact(page, 'Run');
  await sleep(600);
  console.log('controls:', await page.evaluate(() => Array.from(document.querySelectorAll('button')).map((b) => b.innerText.trim()).filter(Boolean).join(' | ')));
  let finished = false;
  for (let i = 0; i < 40; i += 1) {
    await sleep(500);
    const t = await page.evaluate(() => document.body.innerText);
    if (/\barrived\b/.test(t)) { finished = true; console.log('S3 arrived after', (i + 1) * 0.5, 's'); break; }
  }
  if (!finished) console.log('S3 still running after 20s');
  await softClick(page, 'Performance');
  await sleep(1000);
  console.log('perf panel:', await page.evaluate(() => {
    const el = Array.from(document.querySelectorAll('div')).find((d) => /ACO total/.test(d.innerText || ''));
    return el ? el.innerText.replace(/\n+/g, ' / ').slice(0, 260) : '(none)';
  }));
  await shot('09', 'performance tab against the Dijkstra baseline');

  // 10. back to the BDI panel
  await softClick(page, 'BDI & utility');
  await sleep(700);
  await shot('10', 'final dashboard');

  await browser.close();
  fs.writeFileSync(path.join(OUT, 'shots.json'), JSON.stringify(shots, null, 2));
  console.log('shots:', shots.length);
})();
