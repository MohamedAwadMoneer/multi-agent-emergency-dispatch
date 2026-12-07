// Records the UI tour as a genuine live screen capture.
//   node docs/video3/record_live.js 1 2 3
// Needs: Xvfb :99, Chrome on :9222 with the app open, backend :8000, vite :5173.
const puppeteer = require('/tmp/shots/node_modules/puppeteer-core');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const OUT = '/downloads/ambulance-mas/docs/video3/live';
fs.mkdirSync(OUT, { recursive: true });
const FFMPEG = '/usr/bin/ffmpeg';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const rand = (a, b) => a + Math.random() * (b - a);

let ff = null;
let clipStart = 0;
let xdo = null;

// The X pointer is what x11grab draws; CDP mouse events do not move it, so the
// two are driven together from the same coordinates.
function startPointer() {
  xdo = spawn('xdotool', ['-'], { stdio: ['pipe', 'ignore', 'ignore'], env: { ...process.env, DISPLAY: ':99' } });
}
function pointer(x, y) {
  if (xdo && xdo.stdin.writable) xdo.stdin.write(`mousemove ${Math.round(x)} ${Math.round(y)}\n`);
}

function startCapture(file) {
  ff = spawn(FFMPEG, [
    '-y', '-loglevel', 'error',
    '-f', 'x11grab', '-draw_mouse', '1',
    '-video_size', '1920x1080', '-framerate', '25', '-i', ':99',
    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
    '-pix_fmt', 'yuv420p', '-r', '25', file,
  ], { stdio: ['ignore', 'ignore', 'inherit'] });
  clipStart = Date.now();
}

async function stopCapture() {
  await new Promise((resolve) => {
    ff.on('exit', resolve);
    ff.kill('SIGINT');
  });
  ff = null;
  return (Date.now() - clipStart) / 1000;
}

async function point(page, selector) {
  return page.evaluate((sel) => {
    const el = document.querySelector(sel);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return null;
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, selector);
}

async function pointByText(page, label) {
  return page.evaluate((text) => {
    const el = Array.from(document.querySelectorAll('button, [role=button], label, div'))
      .find((n) => (n.innerText || '').trim() === text && n.getBoundingClientRect().width > 0);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, label);
}

let cursor = { x: 960, y: 560 };

async function moveTo(page, x, y, speed = 1) {
  const steps = Math.max(10, Math.round(Math.hypot(x - cursor.x, y - cursor.y) / 28));
  for (let i = 1; i <= steps; i += 1) {
    const nx = cursor.x + ((x - cursor.x) * i) / steps;
    const ny = cursor.y + ((y - cursor.y) * i) / steps;
    await page.mouse.move(nx, ny);
    pointer(nx, ny);
    await sleep(rand(14, 26) * speed);
  }
  cursor = { x, y };
}

async function hoverPoint(page, p, dwellMs = 900) {
  await moveTo(page, p.x, p.y);
  await sleep(dwellMs);
}

async function clickPoint(page, p) {
  await moveTo(page, p.x, p.y);
  await sleep(rand(140, 220));
  await page.mouse.down();
  await sleep(rand(70, 110));
  await page.mouse.up();
  await sleep(rand(300, 450));
}

async function clickSelector(page, selector) {
  const p = await point(page, selector);
  if (!p) throw new Error(`no element: ${selector}`);
  await clickPoint(page, p);
}

async function clickText(page, label) {
  const p = await pointByText(page, label);
  if (!p) throw new Error(`no button: ${label}`);
  await clickPoint(page, p);
}

async function typeInto(page, cdp, selector, text, speed = 95) {
  const p = await point(page, selector);
  if (!p) throw new Error(`no field: ${selector}`);
  await clickPoint(page, p);
  await page.evaluate((sel) => {
    const el = document.querySelector(sel);
    el.value = '';
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }, selector);
  await sleep(250);
  for (const ch of text) {
    await cdp.send('Input.insertText', { text: ch });
    await sleep(rand(speed * 0.7, speed * 1.4));
  }
  await sleep(300);
}

async function setAge(page, cdp, value) {
  await typeInto(page, cdp, 'input[type=number]', value, 110);
}

async function bleeding(page, want) {
  const state = await page.evaluate(() => {
    const b = document.querySelector('input[type=checkbox]');
    return b ? b.checked : null;
  });
  if (state !== want) await clickSelector(page, 'input[type=checkbox]');
}

async function drift(page, ms) {
  const until = Date.now() + ms;
  while (Date.now() < until) {
    const x = Math.min(1880, Math.max(60, cursor.x + rand(-120, 120)));
    const y = Math.min(1040, Math.max(60, cursor.y + rand(-70, 70)));
    await moveTo(page, x, y, 1.4);
    await sleep(rand(220, 520));
  }
}

async function waitFor(page, predicate, timeoutMs = 25000) {
  const until = Date.now() + timeoutMs;
  while (Date.now() < until) {
    if (await page.evaluate(predicate)) return true;
    await sleep(400);
  }
  return false;
}

const CLIPS = {
  1: { name: '01_dashboard', min: 30, run: async (page, cdp) => {
    const nodes = await page.evaluate(() => Array.from(document.querySelectorAll('g.node-pick'))
      .map((g) => { const r = g.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })
      .filter((p) => p.x > 640 && p.x < 1360 && p.y > 150 && p.y < 900));
    await hoverPoint(page, nodes[8] || nodes[0], 1400);
    await hoverPoint(page, nodes[22] || nodes[1], 1400);
    await hoverPoint(page, { x: 700, y: 320 }, 1200);
    await hoverPoint(page, { x: 1230, y: 720 }, 1200);
    await hoverPoint(page, { x: 300, y: 400 }, 1200);
    await hoverPoint(page, { x: 1650, y: 520 }, 1200);
    await drift(page, 13000);
  } },
  2: { name: '02_location', min: 28, run: async (page, cdp) => {
    const nodes = await page.evaluate(() => Array.from(document.querySelectorAll('g.node-pick'))
      .map((g) => { const r = g.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })
      .filter((p) => p.x > 640 && p.x < 1360 && p.y > 150 && p.y < 900));
    await hoverPoint(page, nodes[9], 900);
    await clickPoint(page, nodes[9]);
    await sleep(2500);
    await drift(page, 6000);
    await hoverPoint(page, await point(page, 'select') || { x: 300, y: 300 }, 1200);
    await sleep(4000);
    await drift(page, 6000);
  } },
  3: { name: '03_triage', min: 24, run: async (page, cdp) => {
    await typeInto(page, cdp, 'textarea', 'مش بيتنفس وكحة شديدة');
    await bleeding(page, true);
    await sleep(700);
    await clickText(page, 'Run TriageAgent');
    await sleep(4000);
    await drift(page, 5000);
  } },
  4: { name: '04_age', min: 24, run: async (page, cdp) => {
    await typeInto(page, cdp, 'textarea', 'كدمة بسيطة');
    await bleeding(page, false);
    await setAge(page, cdp, '70');
    await sleep(900);
    await clickText(page, 'Run TriageAgent');
    await sleep(4000);
    await drift(page, 5000);
  } },
  5: { name: '05_dispatch', min: 28, run: async (page, cdp) => {
    await clickText(page, 'Dispatch ambulance');
    await sleep(5000);
    await drift(page, 8000);
    await hoverPoint(page, { x: 1700, y: 760 }, 2500);
    await hoverPoint(page, { x: 1700, y: 820 }, 2500);
    await drift(page, 4000);
  } },
  6: { name: '06_on_the_way', min: 19, run: async (page, cdp) => {
    await clickText(page, 'Step');
    await sleep(4000);
    await drift(page, 2500);
    await clickText(page, 'Step');
    await sleep(5000);
    await drift(page, 3500);
  } },
  7: { name: '07_closure', min: 27, run: async (page, cdp) => {
    await clickText(page, 'S1: Sudden Road Closure');
    await sleep(6000);
    await drift(page, 3000);
    await clickText(page, 'Step');
    await sleep(4000);
    await clickText(page, 'Step');
    await sleep(4000);
    await drift(page, 6000);
  } },
  8: { name: '08_fipa', min: 24, run: async (page, cdp) => {
    await clickText(page, 'FIPA log');
    await sleep(2500);
    await hoverPoint(page, { x: 1650, y: 600 }, 1200);
    await page.evaluate(() => {
      const el = Array.from(document.querySelectorAll('div'))
        .find((d) => d.scrollHeight > d.clientHeight + 40 && d.innerText.includes('FIPA'));
      if (el) el.scrollTop = 120;
    });
    await sleep(2500);
    await page.evaluate(() => {
      const el = Array.from(document.querySelectorAll('div'))
        .find((d) => d.scrollHeight > d.clientHeight + 40 && d.innerText.includes('FIPA'));
      if (el) el.scrollTop = 0;
    });
    await sleep(2000);
    await drift(page, 8000);
  } },
  9: { name: '09_performance', min: 27, run: async (page, cdp) => {
    await clickText(page, 'Reset');
    await sleep(1200);
    await clickText(page, 'S3: Rush Hour Traffic Spike');
    await sleep(1500);
    await clickText(page, 'Run');
    const arrived = await waitFor(page, () => /\barrived\b/.test(document.body.innerText), 25000);
    if (!arrived) console.log('warning: S3 run did not report arrived');
    await sleep(1500);
    await clickText(page, 'Performance');
    await sleep(3000);
    await drift(page, 8000);
  } },
  10: { name: '10_arrival', min: 17, run: async (page, cdp) => {
    await clickText(page, 'BDI & utility');
    await sleep(2000);
    await drift(page, 8000);
  } },
};

(async () => {
  const want = process.argv.slice(2).map(Number);
  if (!want.length) throw new Error('pass clip numbers, e.g. 1 2 3');
  startPointer();
  pointer(cursor.x, cursor.y);
  const browser = await puppeteer.connect({ browserURL: 'http://127.0.0.1:9222', defaultViewport: null });
  const pages = await browser.pages();
  let page = pages[0];
  await page.bringToFront();
  const cdp = await page.createCDPSession();
  if (want.includes(1)) {
    // a brand new tab: nothing restored from earlier takes
    page = await browser.newPage();
    await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
    await page.goto('http://127.0.0.1:5173/', { waitUntil: 'networkidle2' });
    await sleep(3500);
    await page.bringToFront();
  } else {
    await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: 1 });
  }
  const url = page.url();
  if (!url.includes('5173')) {
    await page.goto('http://127.0.0.1:5173/', { waitUntil: 'networkidle2' });
    await sleep(3000);
  }
  const header = await page.evaluate(() => document.querySelector('header') ? document.querySelector('header').innerText.replace(/\n/g, ' | ') : '(no header)');
  console.log('header:', header);

  const index = path.join(OUT, 'clips.json');
  const done = fs.existsSync(index) ? JSON.parse(fs.readFileSync(index, 'utf8')) : {};

  for (const id of want) {
    const clip = CLIPS[id];
    const file = path.join(OUT, `${clip.name}.mp4`);
    console.log(`recording ${clip.name} (min ${clip.min}s)`);
    if (id === 1) {
      // open the app fresh so the tour starts on the default scenario
      await page.goto('http://127.0.0.1:5173/?fresh=2', { waitUntil: 'networkidle2' });
      await sleep(1500);
      await sleep(3000);
    }
    startCapture(file);
    await sleep(500);
    await clip.run(page, cdp);
    const elapsed = (Date.now() - clipStart) / 1000;
    if (elapsed < clip.min + 1) await drift(page, (clip.min + 1 - elapsed) * 1000);
    const secs = await stopCapture();
    done[clip.name] = Math.round(secs * 100) / 100;
    fs.writeFileSync(index, JSON.stringify(done, null, 2));
    console.log(`  ${clip.name}: ${secs.toFixed(1)}s`);
  }
  await browser.disconnect();
  if (xdo) xdo.stdin.end();
})().catch((e) => { console.error('FAILED:', e.message); process.exit(1); });
