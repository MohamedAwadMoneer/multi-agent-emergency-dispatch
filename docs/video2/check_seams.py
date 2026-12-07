"""Check every slide seam in the finished video.

1. Slack: every clip must end at least 0.4 s before its slot ends, so no word is
   ever cut by the slide change.
2. Tail: the last 80 ms of each source clip must be quiet (a hard cut leaves a
   loud sample right at the end).
3. Seam: the 0.3 s before and after each transition in the finished file must be
   at or below -45 dBFS RMS (silence), proving the speech finished before the
   change.
"""
import json, os, subprocess, re

HERE = os.path.dirname(os.path.abspath(__file__))
AUD = os.path.join(HERE, 'audio')
final = os.path.join(HERE, 'ambulance_v2_teaching_narrated.mp4')
secs = json.load(open(os.path.join(HERE, 'sections.json'), encoding='utf-8'))

def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', path], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())

def rms_db(path, ss=None, t=None):
    cmd = ['ffmpeg', '-hide_banner']
    if ss is not None: cmd += ['-ss', f'{ss:.3f}']
    if t is not None: cmd += ['-t', f'{t:.3f}']
    cmd += ['-i', path, '-af', 'astats=metadata=1:reset=0', '-f', 'null', '-']
    r = subprocess.run(cmd, capture_output=True, text=True)
    m = re.findall(r'RMS level dB:\s*(-?\d+\.?\d*|-inf)', r.stderr)
    return float(m[-1]) if m else float('nan')

rows = [s for sec in secs['sections'] for s in sec['slides']]
problems = []
min_slack = 9e9
for row in rows:
    n = row['index']
    clip = os.path.join(AUD, f'slide-{n:02d}.mp3')
    c = probe(clip)
    slack = row['duration'] - c
    min_slack = min(min_slack, slack)
    if slack < 0.4:
        problems.append(f"slide {n}: slack {slack:.2f}s < 0.4s")
    tail = rms_db(clip, ss=max(0.0, c - 0.08), t=0.08)
    if tail > -30:
        problems.append(f"slide {n}: tail RMS {tail:.1f} dB, possible hard cut")

transitions = [s['start'] for sec in secs['sections'] for s in sec['slides']][1:]
loud_seams = []
for t in transitions:
    before = rms_db(final, ss=max(0.0, t - 0.3), t=0.3)
    after = rms_db(final, ss=t, t=0.3)
    if before > -45 or after > -45:
        loud_seams.append((round(t, 2), round(before, 1), round(after, 1)))

print('slides', len(rows), 'transitions', len(transitions))
print('min slack (s):', round(min_slack, 3))
print('tail problems:', [p for p in problems if 'tail' in p] or 'none')
print('slack problems:', [p for p in problems if 'slack' in p] or 'none')
print('seams with sound in the 0.3s either side:', loud_seams or 'none')
