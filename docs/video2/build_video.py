"""Assemble the silent teaching video from the rendered slides.

Duration per slide comes from its narration length at ~2.3 Arabic words per
second (the rate measured on the earlier Arabic recordings), plus a short
pause.  Chapter boundaries and per-chapter totals go to sections.json so the
narration can be recorded chapter by chapter and muxed afterwards.
"""
import json, subprocess, os, math

HERE = os.path.dirname(os.path.abspath(__file__))
RATE = 2.3          # Arabic words per second
PAD = 0.6           # breath between slides
MIN_S = 4.0

manifest = json.load(open(os.path.join(HERE, 'manifest.json'), encoding='utf-8'))
lines, sections, t = [], [], 0.0
cur = None
for row in manifest:
    words = len(row['narration'].split())
    dur = max(MIN_S, words / RATE + PAD)
    # snap to a whole number of 25 fps frames so the concat demuxer cannot drift
    dur = round(dur * 10) / 10
    lines.append(f"file '{row['file']}'")
    lines.append(f"duration {dur}")
    ch = row['chapter']
    if cur is None or ch != cur['chapter']:
        if cur: cur['end'] = round(t, 2)
        cur = {'chapter': ch, 'start': round(t, 2), 'end': None, 'slides': []}
        sections.append(cur)
    cur['slides'].append({'index': row['index'], 'start': round(t, 2), 'duration': dur,
                          'words': words, 'narration': row['narration']})
    t += dur
if cur: cur['end'] = round(t, 2)
for s in sections:
    s['duration'] = round(s['end'] - s['start'], 2)

lines.append(f"file '{manifest[-1]['file']}'")
open(os.path.join(HERE, 'list.txt'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')

out = os.path.join(HERE, 'ambulance_v2_teaching_silent.mp4')
subprocess.run(['ffmpeg', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(HERE, 'list.txt'),
                '-fps_mode', 'cfr', '-r', '10', '-pix_fmt', 'yuv420p', '-c:v', 'libx264',
                '-preset', 'ultrafast', '-crf', '20', '-movflags', '+faststart', out],
               check=True, capture_output=True)

json.dump({'total_seconds': round(t, 2), 'rate_words_per_sec': RATE,
           'sections': sections}, open(os.path.join(HERE, 'sections.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
print('total', round(t, 2), 's =', round(t / 60, 1), 'min')
for s in sections:
    print(f"{s['chapter']:<28} {s['start']:>7.1f} → {s['end']:>7.1f}  ({s['duration']/60:.1f} min, {len(s['slides'])} slides)")
