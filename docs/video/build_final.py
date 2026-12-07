# -*- coding: utf-8 -*-
"""Cuts the silent walkthrough into sections, fits each section to its Arabic
narration, and concatenates the result.

Rules (from the brief): narration is never re-timed or pitch-shifted; a section
whose video is longer than its audio is sped up, capped at 2x (the capture was
time-compressed, so its motion is already slow); any remainder is a held last
frame, never a cut into the action.
"""
import json, os, subprocess

SILENT = 'ambulance_v2_walkthrough_silent.mp4'
AUDIO = {
    1: '/downloads/speech-20261206-223245-ce021a2e.wav',
    2: '/downloads/speech-20261206-223244-92605992.wav',
    3: '/downloads/speech-20261206-223246 (1)-b9e01cd6.wav',
    4: '/downloads/speech-20261206-223244 (1)-19028a3a.wav',
    5: '/downloads/speech-20261206-223246-0cd4e58d.wav',
    6: '/downloads/speech-20261206-223249-4521c046.wav',
    7: '/downloads/speech-20261206-223309-8416e5ec.wav',
    8: '/downloads/speech-20261206-223325-4ee3b77b.wav',
    9: '/downloads/speech-20261206-223335-3f38983a.wav',
}
MAX_SPEED = 2.0
sections = json.load(open('sections.json'))


def audio_dur(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'csv=p=0', path], capture_output=True, text=True).stdout
    return float(out.strip())


parts = []
rows = []
for s in sections:
    idx = int(s['id'])
    a = audio_dur(AUDIO[idx])
    v = s['duration']
    speed = min(MAX_SPEED, max(1.0, v / a))
    seg = v / speed
    pad = max(0.0, a - seg)
    out = f'sec_{idx}.mp4'
    cmd = [
        'ffmpeg', '-y', '-loglevel', 'error',
        '-ss', f"{s['start']:.3f}", '-t', f"{v:.3f}", '-i', SILENT,
        '-i', AUDIO[idx],
        '-filter_complex',
        (f"[0:v]setpts=(PTS-STARTPTS)/{speed:.4f},fps=25,"
         f"tpad=stop_mode=clone:stop_duration={pad:.3f},format=yuv420p[v];"
         f"[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[a]"),
        '-map', '[v]', '-map', '[a]',
        '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '26',
        '-c:a', 'aac', '-b:a', '128k', '-shortest', out,
    ]
    subprocess.run(cmd, check=True)
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                '-of', 'csv=p=0', out], capture_output=True, text=True).stdout.strip())
    parts.append(out)
    rows.append((idx, s['title'], v, a, speed, pad, dur))
    print(f"sec {idx}: video {v:.1f}s audio {a:.1f}s speed {speed:.2f} pad {pad:.2f} -> {dur:.1f}s")

with open('concat_final.txt', 'w') as handle:
    for part in parts:
        handle.write(f"file '{os.path.abspath(part)}'\n")

subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0',
                '-i', 'concat_final.txt', '-c', 'copy', '-movflags', '+faststart',
                'ambulance_v2_walkthrough.mp4'], check=True)
total = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                              '-of', 'csv=p=0', 'ambulance_v2_walkthrough.mp4'],
                             capture_output=True, text=True).stdout.strip())
print(f"FINAL {total:.1f}s")
json.dump([{'section': r[0], 'title': r[1], 'video_s': r[2], 'audio_s': r[3],
            'speed': round(r[4], 2), 'freeze_pad_s': round(r[5], 2), 'out_s': round(r[6], 2)}
           for r in rows], open('mux_report.json', 'w'), ensure_ascii=False, indent=2)
