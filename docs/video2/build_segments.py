"""Encode one segment per slide at an exact frame count, then concat without re-encoding.
Frame-exact durations keep the audio mux timeline identical to sections.json."""
import json, os, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
RATE, PAD, MIN_S, FPS = 2.3, 0.6, 4.0, 25
m = json.load(open(os.path.join(HERE, 'manifest.json'), encoding='utf-8'))
seg_dir = os.path.join(HERE, 'segs'); os.makedirs(seg_dir, exist_ok=True)
lines, sections, frames_total, cur = [], [], 0, None
t = 0.0
for row in m:
    words = len(row['narration'].split())
    dur = max(MIN_S, words / RATE + PAD)
    frames = max(1, round(dur * FPS))
    seg = os.path.join(seg_dir, f"seg-{row['index']:03d}.mp4")
    if not os.path.exists(seg):
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-i', row['file'],
                        '-frames:v', str(frames), '-r', str(FPS), '-c:v', 'libx264',
                        '-preset', 'ultrafast', '-crf', '22',
                        '-pix_fmt', 'yuv420p', seg], check=True)
    lines.append(f"file '{seg}'")
    d = frames / FPS
    if cur is None or row['chapter'] != cur['chapter']:
        if cur: cur['end'] = round(t, 3)
        cur = {'chapter': row['chapter'], 'start': round(t, 3), 'end': None, 'slides': []}
        sections.append(cur)
    cur['slides'].append({'index': row['index'], 'start': round(t, 3), 'duration': round(d, 3),
                          'words': words, 'narration': row['narration']})
    t += d
    frames_total += frames
if cur: cur['end'] = round(t, 3)
for s in sections: s['duration'] = round(s['end'] - s['start'], 3)
open(os.path.join(HERE, 'seglist.txt'), 'w').write('\n'.join(lines) + '\n')
out = os.path.join(HERE, 'ambulance_v2_teaching_silent.mp4')
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0',
                '-i', os.path.join(HERE, 'seglist.txt'), '-c', 'copy', '-movflags', '+faststart', out], check=True)
json.dump({'total_seconds': round(t, 3), 'rate_words_per_sec': RATE, 'sections': sections},
          open(os.path.join(HERE, 'sections.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('frames', frames_total, 'total', round(t, 3), 's =', round(t / 60, 2), 'min')
