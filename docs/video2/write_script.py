import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
RATE, PAD, MIN_S = 2.3, 0.6, 4.0
m = json.load(open(os.path.join(HERE, 'manifest.json'), encoding='utf-8'))

t, sections, cur = 0.0, [], None
for row in m:
    dur = max(MIN_S, round(len(row['narration'].split()) / RATE + PAD, 2))
    if cur is None or row['chapter'] != cur['chapter']:
        if cur: cur['end'] = round(t, 2)
        cur = {'chapter': row['chapter'], 'start': round(t, 2), 'end': None, 'slides': []}
        sections.append(cur)
    cur['slides'].append({'index': row['index'], 'start': round(t, 2), 'duration': dur,
                          'words': len(row['narration'].split()), 'narration': row['narration']})
    t += dur
if cur: cur['end'] = round(t, 2)
for s in sections: s['duration'] = round(s['end'] - s['start'], 2)

if not os.path.exists(os.path.join(HERE, 'sections.json')):
    json.dump({'total_seconds': round(t, 2), 'rate_words_per_sec': RATE, 'sections': sections},
              open(os.path.join(HERE, 'sections.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

def ts(x):
    return f"{int(x // 60):02d}:{x % 60:05.2f}"

lines = ["# سكربت التعليق — الفيديو التعليمي",
         "",
         f"إجمالي المدة المقدّرة: **{t/60:.1f} دقيقة** ({len(m)} شريحة، {len(sections)} فصول).",
         "معدل القراءة المفترض ٢.٣ كلمة/ثانية (نفس معدل التسجيلات العربية السابقة) + ٠.٦ ثانية سكون بين الشرائح.",
         "",
         "| الفصل | من | إلى | المدة | شرائح | كلمات |",
         "|---|---|---|---|---|---|"]
for s in sections:
    w = sum(x['words'] for x in s['slides'])
    lines.append(f"| {s['chapter']} | {ts(s['start'])} | {ts(s['end'])} | {s['duration']/60:.1f} د | {len(s['slides'])} | {w} |")
lines += ["", "---", ""]
for s in sections:
    lines += [f"## {s['chapter']}", f"`{ts(s['start'])} → {ts(s['end'])}` · {s['duration']/60:.1f} دقيقة", ""]
    for sl in s['slides']:
        lines += [f"**[{sl['index']:02d}] {ts(sl['start'])} ({sl['duration']:.1f}s)**", "", sl['narration'], ""]
open(os.path.join(HERE, 'narration_ar.md'), 'w', encoding='utf-8').write("\n".join(lines))
print('script written:', round(t/60, 1), 'min;', len(sections), 'chapters')
