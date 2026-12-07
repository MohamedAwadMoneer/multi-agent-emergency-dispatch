// Records the v2 control room at 1920x1080 through CDP screencast and writes a
// frame list with real timestamps, so the video can be cut into sections and
// narration can be timed against it.
//   node docs/record_video.js        (backend :8000 and Vite :5173 must be up)
const puppeteer = require('/tmp/shots/node_modules/puppeteer-core');
const fs = require('fs');
const path = require('path');

const OUT = '/downloads/ambulance-mas/docs/video';
const FRAMES = path.join(OUT, 'frames');
fs.rmSync(FRAMES, { recursive: true, force: true });
fs.mkdirSync(FRAMES, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const t0 = Date.now();
const now = () => (Date.now() - t0) / 1000;

async function clickText(page, text, tag = 'button') {
  const ok = await page.evaluate((text, tag) => {
    const el = Array.from(document.querySelectorAll(tag))
      .find((n) => (n.innerText || '').includes(text));
    if (!el) return false;
    el.click();
    return true;
  }, text, tag);
  if (!ok) throw new Error(`not found: ${text}`);
}

async function softClick(page, text, tag = 'button') {
  try { await clickText(page, text, tag); } catch (e) { console.log('skip:', text); }
}

async function setField(page, selector, value, kind = 'input') {
  await page.evaluate((selector, value, kind) => {
    const el = document.querySelector(selector);
    const proto = kind === 'textarea' ? window.HTMLTextAreaElement.prototype
      : window.HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, value);
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }, selector, value, kind);
  await sleep(150);
}

// Move the real mouse so the recording shows what is being pointed at.
async function point(page, selector) {
  const box = await page.evaluate((selector) => {
    const el = document.querySelector(selector);
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, selector);
  if (box) await page.mouse.move(box.x, box.y, { steps: 12 });
}

async function pointText(page, text) {
  const box = await page.evaluate((text) => {
    const el = Array.from(document.querySelectorAll('button, section, div'))
      .find((n) => (n.innerText || '').trim().startsWith(text));
    if (!el) return null;
    const r = el.getBoundingClientRect();
    return { x: Math.min(r.x + r.width / 2, window.innerWidth - 20), y: r.y + 20 };
  }, text);
  if (box) await page.mouse.move(box.x, box.y, { steps: 12 });
}

// A hold keeps the picture moving a little (small mouse moves) so the
// screencast keeps producing frames while a section is on screen.
// Real capture time is compressed; the editor stretches the result back out to
// the planned section lengths (see build_video.sh), which keeps the static
// holds looking identical and turns the few moving moments into slow motion.
const TIME_SCALE = 0.25;

async function hold(page, ms) {
  ms = Math.round(ms * TIME_SCALE);
  const chunks = Math.max(1, Math.round(ms / 500));
  for (let i = 0; i < chunks; i += 1) {
    await page.mouse.move(960 + (i % 5) * 6, 540 + (i % 3) * 4);
    await sleep(500);
  }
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
  await page.goto('http://127.0.0.1:5173', { waitUntil: 'networkidle2', timeout: 60000 });
  await page.waitForSelector('svg path', { timeout: 30000 });
  await sleep(1200);

  const client = await page.target().createCDPSession();
  const frames = [];
  client.on('Page.screencastFrame', async ({ data, sessionId, metadata }) => {
    const index = frames.length;
    const file = path.join(FRAMES, `f${String(index).padStart(5, '0')}.jpg`);
    fs.writeFileSync(file, Buffer.from(data, 'base64'));
    frames.push({ file, ts: metadata.timestamp ?? now() });
    try { await client.send('Page.screencastFrameAck', { sessionId }); } catch (e) { /* closed */ }
  });
  await client.send('Page.startScreencast',
    { format: 'jpeg', quality: 85, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 });

  const sections = [];
  const mark = (id, title, onScreen) => sections.push({ id, title, onScreen, start: now() });

  // 1. The map
  mark('1', 'الخريطة واللوحة', 'اللوحة كاملة على خريطة المنصورة، سيناريو قفل طريق')
  await hold(page, 22000);

  // 2. Patient intake
  mark('2', 'إدخال الحالة', 'كارت Patient intake: المكان، وصف الحالة، السن، العلامات')
  await point(page, 'select');
  await hold(page, 8000);
  await point(page, 'textarea');
  await hold(page, 8000);
  await setField(page, 'textarea', 'حادث دراجة، نزيف شديد ومش قادر يتحرك', 'textarea');
  await setField(page, 'input[type=number]', '24');
  await page.evaluate(() => {
    const boxes = Array.from(document.querySelectorAll('input[type=checkbox]'));
    if (boxes[0] && !boxes[0].checked) boxes[0].click();
  });
  await hold(page, 6000);

  // 3. Triage
  mark('3', 'وكيل التصنيف', 'كارت التصنيف: التخصص والأولوية والسبب، ولوحة BDI على اليمين')
  await pointText(page, 'Run TriageAgent');
  await clickText(page, 'Run TriageAgent');
  await hold(page, 12000);
  await pointText(page, 'Specialty');
  await hold(page, 10000);
  await pointText(page, 'TRIAGE (Simple Reflex Agent)');
  await hold(page, 14000);

  // 4. Age escalation
  mark('4', 'تصعيد السن', 'كدمة بسيطة لسن ٧٠: MEDIUM اتحولت HIGH وصف السن ظاهر')
  await setField(page, 'textarea', 'كدمة بسيطة', 'textarea');
  await setField(page, 'input[type=number]', '70');
  await clickText(page, 'Run TriageAgent');
  await hold(page, 20000);

  // 5. Dispatch + contract net + utility
  mark('5', 'الإرسال و Contract Net', 'الخريطة بمسار الإسعاف، وجدول مقارنة المستشفيات')
  await setField(page, 'textarea', 'مش بيتنفس وكحة شديدة', 'textarea');
  await setField(page, 'input[type=number]', '72');
  await clickText(page, 'Run TriageAgent');
  await hold(page, 8000);
  await pointText(page, 'Dispatch ambulance');
  await clickText(page, 'Dispatch ambulance');
  await hold(page, 14000);
  await pointText(page, 'UTILITY COMPARISON');
  await hold(page, 18000);

  // 6. ACO routing + obstacles + reroute
  mark('6', 'ACO والعوائق', 'خطوات التشغيل، مسار ACO، ثم قفل طريق وإعادة تخطيط')
  await pointText(page, 'Step');
  for (let i = 0; i < 4; i += 1) {
    await clickText(page, 'Step');
    await hold(page, 5000);
  }
  await pointText(page, 'Run');
  await clickText(page, 'Run');
  await hold(page, 24000);
  await softClick(page, 'Pause');
  await hold(page, 4000);

  // 7. FIPA log
  mark('7', 'سجل FIPA', 'الرسائل بالترتيب: request، cfp، propose، agree، inform')
  await pointText(page, 'FIPA ACL Log');
  await clickText(page, 'FIPA ACL Log');
  await hold(page, 30000);

  // 8. Numbers
  mark('8', 'الأرقام', 'تبويب الأداء: ACO و Dijkstra على نفس الطريق')
  await pointText(page, 'Performance');
  await clickText(page, 'Performance');
  await hold(page, 30000);

  mark('9', 'الخاتمة', 'اللوحة النهائية')
  await pointText(page, 'BDI & Utility');
  await clickText(page, 'BDI & Utility');
  await hold(page, 14000);

  await client.send('Page.stopScreencast');
  await browser.close();

  const end = now();
  for (let i = 0; i < sections.length; i += 1) {
    sections[i].end = i + 1 < sections.length ? sections[i + 1].start : end;
    sections[i].duration = Number((sections[i].end - sections[i].start).toFixed(1));
  }
  fs.writeFileSync(path.join(OUT, 'frames.json'), JSON.stringify({ frames, sections }, null, 2));
  console.log(JSON.stringify(sections.map((s) => ({ id: s.id, start: s.start.toFixed(1), duration: s.duration })), null, 1));
  console.log('frames:', frames.length, 'total seconds:', end.toFixed(1));
})();
