import json, os, subprocess, shutil
BASE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(BASE, 'shots')
OUT = os.path.join(BASE, 'out')
os.makedirs(OUT, exist_ok=True)
FPS = 25
blocks = json.load(open(os.path.join(BASE, 'narration.json'), encoding='utf-8'))

clips, rows, total = [], [], 0.0
for i, b in enumerate(blocks):
    words = len(b['text'].split())
    dur = max(12, round(words / 2.3 + 2.2))
    frames = dur * FPS
    step = 0.05 / frames
    if i % 2 == 0:
        z = f"min(1+{step:.8f}*on,1.06)"
    else:
        z = f"max(1.06-{step:.8f}*on,1.0)"
    vf = (f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d=1:s=1920x1080:fps={FPS},format=yuv420p")
    clip = os.path.join(OUT, f"clip_{b['shot']}.mp4")
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-loop', '1', '-framerate', str(FPS),
           '-t', str(dur), '-i', os.path.join(SHOTS, f"{b['shot']}.png"),
           '-vf', vf, '-c:v', 'libx264', '-preset', 'medium', '-crf', '20',
           '-pix_fmt', 'yuv420p', '-r', str(FPS), clip]
    subprocess.run(cmd, check=True)
    clips.append(clip)
    total += dur
    rows.append((b['shot'], b['title'], words, dur))

lst = os.path.join(OUT, 'concat.txt')
with open(lst, 'w') as f:
    for c in clips:
        f.write(f"file '{c}'\n")
final = os.path.join(BASE, 'ui_tour_silent.mp4')
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0',
                '-i', lst, '-c', 'copy', '-movflags', '+faststart', final], check=True)
probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                        'format=duration,size', '-of', 'json', final],
                       capture_output=True, text=True, check=True)
info = json.loads(probe.stdout)['format']
print(f"{'shot':4} {'title':38} {'words':>5} {'sec':>4}")
for r in rows:
    print(f"{r[0]:4} {r[1]:38} {r[2]:5} {r[3]:4}")
print(f"planned total: {total:.0f}s = {int(total//60)}:{int(total%60):02d}")
print(f"file: {final}  duration {float(info['duration']):.1f}s  size {int(info['size'])/1e6:.1f} MB")
json.dump({'rows': rows, 'total': total, 'file': final,
           'duration': float(info['duration']), 'bytes': int(info['size'])},
          open(os.path.join(BASE, 'build.json'), 'w'), ensure_ascii=False, indent=1)
