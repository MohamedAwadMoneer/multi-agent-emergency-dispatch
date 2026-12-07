// Renders the teaching-video slide deck to 1920x1080 PNGs.
//   node docs/video2/render.js docs/video2/deck.json
const puppeteer = require('/tmp/shots/node_modules/puppeteer-core');
const fs = require('fs');
const path = require('path');

const deckPath = process.argv[2] || '/downloads/ambulance-mas/docs/video2/deck.json';
const outDir = '/downloads/ambulance-mas/docs/video2/slides';
const deck = JSON.parse(fs.readFileSync(deckPath, 'utf8'));
fs.mkdirSync(outDir, { recursive: true });

const FONT = 'file:///downloads/ambulance-mas/frontend/public/fonts';
const css = `
@font-face { font-family: 'Plex'; src: url('${FONT}/plex-04.woff2') format('woff2'); font-weight: 400; }
@font-face { font-family: 'Plex'; src: url('${FONT}/plex-08.woff2') format('woff2'); font-weight: 500; }
@font-face { font-family: 'Plex'; src: url('${FONT}/plex-12.woff2') format('woff2'); font-weight: 600; }
@font-face { font-family: 'Plex'; src: url('${FONT}/plex-15.woff2') format('woff2'); font-weight: 700; }
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { width: 1920px; height: 1080px; }
body { font-family: 'Plex', system-ui, sans-serif; background: #F6F4EF; color: #1C1B19; }
.slide { width: 1920px; height: 1080px; padding: 64px 88px 72px; display: flex; flex-direction: column; }
.top { display: flex; align-items: baseline; justify-content: space-between; border-bottom: 1px solid #E3DED4; padding-bottom: 14px; }
.chapter { font-size: 19px; color: #6B675F; letter-spacing: .02em; }
.chapter b { color: #0E5A57; font-weight: 600; }
.slideNo { font-size: 18px; color: #6B675F; font-variant-numeric: tabular-nums; direction: ltr; }
h1 { font-size: 62px; font-weight: 600; line-height: 1.22; margin-top: 30px; }
h2 { font-size: 46px; font-weight: 600; line-height: 1.3; margin: 26px 0 8px; }
.sub { font-size: 25px; color: #6B675F; margin-top: 14px; line-height: 1.5; }
.body { flex: 1; display: flex; gap: 48px; margin-top: 30px; min-height: 0; }
.col { flex: 1; min-width: 0; }
ul { list-style: none; }
li { font-size: 29px; line-height: 1.62; margin-bottom: 18px; padding-right: 26px; position: relative; }
li::before { content: ''; position: absolute; right: 0; top: 17px; width: 9px; height: 9px; border-radius: 2px; background: #0E5A57; opacity: .55; }
li.small { font-size: 25px; margin-bottom: 12px; }
.en { direction: ltr; unicode-bidi: isolate; font-family: 'Plex', monospace; }
.k { color: #0E5A57; font-weight: 600; }
.warn { color: #A62B1F; font-weight: 600; }
.aside { width: 470px; background: #FFFFFF; border: 1px solid #E3DED4; border-radius: 6px; padding: 26px 28px; }
.aside h3 { font-size: 21px; color: #6B675F; font-weight: 500; margin-bottom: 16px; }
.aside p { font-size: 23px; line-height: 1.55; margin-bottom: 12px; }
.aside p b { color: #0E5A57; }
table { width: 100%; border-collapse: collapse; font-size: 25px; }
th { text-align: right; font-weight: 500; color: #6B675F; font-size: 20px; border-bottom: 1px solid #E3DED4; padding: 12px 14px; }
td { padding: 15px 14px; border-bottom: 1px solid #E3DED4; font-variant-numeric: tabular-nums; }
tr.win td { background: #E8F1EF; }
td.num { font-variant-numeric: tabular-nums; }
.flow { display: flex; flex-direction: column; gap: 16px; }
.row { display: flex; align-items: center; gap: 16px; flex-wrap: wrap; }
.box { background: #FFFFFF; border: 1px solid #E3DED4; border-radius: 6px; padding: 18px 22px; font-size: 24px; line-height: 1.3; }
.box b { display: block; font-size: 25px; font-weight: 600; }
.box span { font-size: 19px; color: #6B675F; }
.box.teal { border-color: #0E5A57; background: #E8F1EF; }
.box.amber { border-color: #B25E09; }
.arrow { color: #6B675F; font-size: 26px; }
.seq { display: flex; flex-direction: column; gap: 10px; }
.msg { display: flex; align-items: center; gap: 18px; background: #FFFFFF; border: 1px solid #E3DED4; border-right-width: 4px; border-radius: 4px; padding: 14px 18px; font-size: 22px; }
.msg .p { flex: 0 0 160px; }
.msg .who { flex: 0 0 360px; }
.msg .txt { flex: 1; min-width: 0; color: #6B675F; }
.msg .p { font-weight: 600; direction: ltr; text-align: left; }
.msg .who { color: #6B675F; font-size: 20px; direction: ltr; text-align: left; }
.code { background: #FFFFFF; border: 1px solid #E3DED4; border-radius: 6px; padding: 22px 24px; direction: ltr; text-align: left; font-family: 'Plex', monospace; font-size: 19px; line-height: 1.55; white-space: pre; color: #1C1B19; overflow: hidden; }
.code .file { color: #6B675F; font-size: 16px; display: block; margin-bottom: 12px; }
.shot { background: #FFFFFF; border: 1px solid #E3DED4; border-radius: 6px; overflow: hidden; }
.shot img { width: 100%; display: block; }
.caption { font-size: 20px; color: #6B675F; margin-top: 12px; }
.title-wrap { flex: 1; display: flex; flex-direction: column; justify-content: center; }
.title-num { font-size: 130px; font-weight: 600; color: #0E5A57; opacity: .18; line-height: 1; }
.title-main { font-size: 78px; font-weight: 600; margin-top: -26px; line-height: 1.2; }
.title-sub { font-size: 30px; color: #6B675F; margin-top: 24px; max-width: 1250px; line-height: 1.5; }
.chips { display: flex; gap: 12px; margin-top: 30px; flex-wrap: wrap; }
.covers { margin-top: 22px; font-size: 23px; color: #1C1B19; background: #E8F1EF; border: 1px solid #CFE0DC; border-radius: 6px; padding: 16px 22px; max-width: 1250px; line-height: 1.5; }
.chip { border: 1px solid #E3DED4; background: #FFFFFF; border-radius: 999px; padding: 10px 22px; font-size: 21px; color: #0E5A57; direction: ltr; }
.footer { border-top: 1px solid #E3DED4; margin-top: 18px; padding-top: 12px; font-size: 18px; color: #6B675F; display: flex; justify-content: space-between; direction: ltr; }
`;

function esc(s) { return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }

function render(slide, index, total) {
  const chapter = slide.chapter ?? '';
  const head = `<div class="top"><div class="chapter">${esc(chapter)}</div><div class="slideNo">${index + 1} / ${total}</div></div>`;
  const footer = `<div class="footer"><span>Multi-Agent Emergency Dispatch System</span><span>${esc(slide.tag ?? '')}</span></div>`;

  if (slide.type === 'title') {
    return `<div class="slide">${head}
      <div class="title-wrap">
        <div class="title-num">${esc(slide.num ?? '')}</div>
        <div class="title-main">${esc(slide.title)}</div>
        <div class="title-sub">${esc(slide.subtitle ?? '')}</div>
        <div class="chips">${(slide.chips ?? []).map((c) => `<span class="chip">${esc(c)}</span>`).join('')}</div>
        ${slide.covers ? `<div class="covers">${esc(slide.covers)}</div>` : ''}
      </div>${footer}</div>`;
  }

  if (slide.type === 'bullets') {
    const aside = slide.aside ? `<div class="aside"><h3>${esc(slide.aside.title)}</h3>${slide.aside.lines.map((l) => `<p>${l}</p>`).join('')}</div>` : '';
    return `<div class="slide">${head}
      <h2>${esc(slide.title)}</h2>
      <div class="body" style="align-items:center"><div class="col"><ul>${slide.bullets.map((b) => `<li class="${slide.small ? 'small' : ''}">${b}</li>`).join('')}</ul></div>${aside}</div>${footer}</div>`;
  }

  if (slide.type === 'table') {
    const head2 = slide.headers.map((h) => `<th>${esc(h)}</th>`).join('');
    const rows = slide.rows.map((r) => `<tr class="${r.win ? 'win' : ''}">${r.cells.map((c, i) => `<td class="${i ? 'num' : ''}">${esc(c)}</td>`).join('')}</tr>`).join('');
    return `<div class="slide">${head}
      <h2>${esc(slide.title)}</h2>
      <div class="body" style="display:block">
        <table><thead><tr>${head2}</tr></thead><tbody>${rows}</tbody></table>
        ${slide.note ? `<div class="caption" style="margin-top:22px">${esc(slide.note)}</div>` : ''}
      </div>${footer}</div>`;
  }

  if (slide.type === 'flow') {
    const rows = slide.rows.map((r) => `<div class="row">${r.map((b, i) => `${i ? '<span class="arrow">←</span>' : ''}<div class="box ${b.tone ?? ''}"><b>${esc(b.label)}</b>${b.sub ? `<span>${esc(b.sub)}</span>` : ''}</div>`).join('')}</div>`).join('');
    return `<div class="slide">${head}
      <h2>${esc(slide.title)}</h2>
      <div class="body" style="display:block"><div class="flow">${rows}</div>
      ${slide.note ? `<div class="caption" style="margin-top:26px">${esc(slide.note)}</div>` : ''}</div>${footer}</div>`;
  }

  if (slide.type === 'seq') {
    const rows = slide.messages.map((m) => `<div class="msg" style="border-right-color:${m.color ?? '#0E5A57'}">
      <span class="p" style="color:${m.color ?? '#0E5A57'}">${esc(m.performative)}</span>
      <span class="who">${esc(m.from)} → ${esc(m.to)}</span>
      <span class="txt">${esc(m.text ?? '')}</span></div>`).join('');
    return `<div class="slide">${head}
      <h2>${esc(slide.title)}</h2>
      <div class="body" style="display:block"><div class="seq">${rows}</div>
      ${slide.note ? `<div class="caption" style="margin-top:22px">${esc(slide.note)}</div>` : ''}</div>${footer}</div>`;
  }

  if (slide.type === 'code') {
    return `<div class="slide">${head}
      <h2>${esc(slide.title)}</h2>
      <div class="body" style="display:block">
        <div class="code"><span class="file">${esc(slide.file)}</span>${esc(slide.code)}</div>
        ${slide.note ? `<div class="caption" style="margin-top:18px">${esc(slide.note)}</div>` : ''}
      </div>${footer}</div>`;
  }

  if (slide.type === 'image') {
    return `<div class="slide">${head}
      <h2>${esc(slide.title)}</h2>
      <div class="body" style="display:block">
        <div class="shot"><img src="file://${slide.image}"></div>
        ${slide.caption ? `<div class="caption">${esc(slide.caption)}</div>` : ''}
      </div>${footer}</div>`;
  }
  throw new Error('unknown slide type: ' + slide.type);
}

(async () => {
  const browser = await puppeteer.launch({
    executablePath: '/usr/bin/google-chrome', headless: 'new',
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--font-render-hinting=none', '--hide-scrollbars'],
    defaultViewport: { width: 1920, height: 1080, deviceScaleFactor: 1 },
  });
  const page = await browser.newPage();
  await page.setContent(`<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>${css}</style></head><body></body></html>`, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready);
  const total = deck.slides.length;
  const manifest = [];
  for (let i = 0; i < total; i += 1) {
    const slide = deck.slides[i];
    const html = render(slide, i, total);
    await page.evaluate((h) => { document.body.innerHTML = h; }, html);
    await page.evaluate(() => document.fonts.ready);
    await new Promise((r) => setTimeout(r, 90));
    const file = path.join(outDir, `slide-${String(i + 1).padStart(3, '0')}.png`);
    await page.screenshot({ path: file });
    manifest.push({ index: i + 1, file, chapter: slide.chapter ?? '', narration: slide.narration ?? '', type: slide.type });
  }
  fs.writeFileSync('/downloads/ambulance-mas/docs/video2/manifest.json', JSON.stringify(manifest, null, 2));
  console.log(`rendered ${total} slides`);
  await browser.close();
})();
