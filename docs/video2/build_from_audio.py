"""Rebuild the teaching video to the recorded narration.

Slide N stays on screen for its clip's measured duration plus a fixed gap,
quantised to whole 25 fps frames.  Each clip is padded with silence to exactly
that slot, so the audio timeline and the video timeline are identical and no
speech is ever stretched or cut.
"""
import json, os, subprocess, math

HERE = os.path.dirname(os.path.abspath(__file__))
AUD = os.path.join(HERE, 'audio')
FPS, GAP, SR = 25, 0.5, 24000
seg_v = os.path.join(HERE, 'segs_v'); seg_a = os.path.join(HERE, 'segs_a')
os.makedirs(seg_v, exist_ok=True); os.makedirs(seg_a, exist_ok=True)

durs = {d['slide']: d['dur'] for d in json.load(open(os.path.join(AUD, 'durations.json')))}
man = {m['slide']: m for m in json.load(open(os.path.join(AUD, 'manifest.json')))}
slides = json.load(open(os.path.join(HERE, 'manifest.json'), encoding='utf-8'))

def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', path], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())

vl, al, sections, t, slack_min = [], [], [], 0.0, 99.0
cur = None
for row in slides:
    n = row['index']
    clip = os.path.join(AUD, f'slide-{n:02d}.mp3')
    measured = probe(clip)
    slot = round((measured + GAP) * FPS) / FPS
    frames = int(round(slot * FPS))
    slack = slot - measured
    slack_min = min(slack_min, slack)

    vs = os.path.join(seg_v, f'v-{n:03d}.mp4')
    if not os.path.exists(vs):
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-i', row['file'],
                        '-frames:v', str(frames), '-r', str(FPS), '-c:v', 'libx264',
                        '-preset', 'ultrafast', '-crf', '20', '-pix_fmt', 'yuv420p', vs], check=True)
    as_ = os.path.join(seg_a, f'a-{n:03d}.wav')
    if not os.path.exists(as_):
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', clip,
                        '-af', f'apad=whole_dur={slot:.3f}', '-t', f'{slot:.3f}',
                        '-ar', str(SR), '-ac', '1', '-c:a', 'pcm_s16le', as_], check=True)
    vl.append(f"file '{vs}'"); al.append(f"file '{as_}'")

    ch = man[n]['chapter']
    if cur is None or ch != cur['chapter']:
        if cur: cur['end'] = round(t, 3)
        cur = {'chapter': ch, 'start': round(t, 3), 'end': None, 'slides': []}
        sections.append(cur)
    cur['slides'].append({'index': n, 'start': round(t, 3), 'duration': round(slot, 3),
                          'clip_seconds': round(measured, 3), 'gap': round(slack, 3)})
    t += slot
if cur: cur['end'] = round(t, 3)
for s in sections: s['duration'] = round(s['end'] - s['start'], 3)

open(os.path.join(HERE, 'vlist.txt'), 'w').write('\n'.join(vl) + '\n')
open(os.path.join(HERE, 'alist.txt'), 'w').write('\n'.join(al) + '\n')

silent = os.path.join(HERE, 'ambulance_v2_teaching_silent.mp4')
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i',
                os.path.join(HERE, 'vlist.txt'), '-c', 'copy', '-movflags', '+faststart', silent], check=True)
joined = os.path.join(HERE, 'narration_full.wav')
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i',
                os.path.join(HERE, 'alist.txt'), '-c', 'copy', joined], check=True)
nar = os.path.join(HERE, 'narration_full.m4a')
# Two-pass loudnorm: measure the whole track, then apply the measured values so
# the result lands on -16 LUFS instead of somewhere near it.
import re
r = subprocess.run(['ffmpeg', '-hide_banner', '-i', joined, '-af',
                    'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'],
                   capture_output=True, text=True)
m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', r.stderr, re.S)
d = json.loads(m.group(0))
af = (f"loudnorm=I=-16:TP=-1.5:LRA=11:measured_I={d['input_i']}:measured_TP={d['input_tp']}"
      f":measured_LRA={d['input_lra']}:measured_thresh={d['input_thresh']}"
      f":offset={d['target_offset']}:linear=true")
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', joined, '-af', af, '-ar', str(SR),
                '-c:a', 'aac', '-b:a', '128k', nar], check=True)
print('loudnorm measured', d['input_i'], '-> target -16')
final = os.path.join(HERE, 'ambulance_v2_teaching_narrated.mp4')
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', silent, '-i', nar,
                '-c', 'copy', '-movflags', '+faststart', final], check=True)

json.dump({'total_seconds': round(t, 3), 'fps': FPS, 'gap_seconds': GAP,
           'sections': sections},
          open(os.path.join(HERE, 'sections.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('slides', len(slides), 'total', round(t, 3), 's =', round(t / 60, 2), 'min')
print('min slack per slide (s):', round(slack_min, 3))
for s in sections:
    print(f"{s['chapter']:<34} {s['start']:>8.2f} → {s['end']:>8.2f}  ({s['duration']/60:.2f} min)")
