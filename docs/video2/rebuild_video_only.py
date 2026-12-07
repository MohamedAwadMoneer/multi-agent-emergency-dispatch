"""Re-render the video from the corrected slides, keeping the existing audio stream byte-identical."""
import json, os, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
AUD = os.path.join(HERE, 'audio')
FPS, GAP = 25, 0.5
seg_v = os.path.join(HERE, 'segs_v2'); os.makedirs(seg_v, exist_ok=True)
slides = json.load(open(os.path.join(HERE, 'manifest.json'), encoding='utf-8'))
durs = {d['slide']: d['dur'] for d in json.load(open(os.path.join(AUD, 'durations.json')))}

def probe(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                        '-of', 'default=nw=1:nk=1', p], capture_output=True, text=True, check=True)
    return float(r.stdout.strip())

vl, t = [], 0.0
for row in slides:
    n = row['index']
    slot = round((probe(os.path.join(AUD, f'slide-{n:02d}.mp3')) + GAP) * FPS) / FPS
    frames = int(round(slot * FPS))
    seg = os.path.join(seg_v, f'v-{n:03d}.mp4')
    if not os.path.exists(seg):
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-loop', '1', '-i', row['file'],
                        '-frames:v', str(frames), '-r', str(FPS), '-c:v', 'libx264',
                        '-preset', 'ultrafast', '-crf', '20', '-pix_fmt', 'yuv420p', seg], check=True)
    vl.append(f"file '{seg}'")
    t += slot
open(os.path.join(HERE, 'vlist2.txt'), 'w').write('\n'.join(vl) + '\n')

silent = os.path.join(HERE, 'video_only.mp4')
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'concat', '-safe', '0', '-i',
                os.path.join(HERE, 'vlist2.txt'), '-c', 'copy', silent], check=True)
old = os.path.join(HERE, 'ambulance_v2_teaching_narrated.mp4')
new = os.path.join(HERE, 'ambulance_v2_teaching_narrated_new.mp4')
subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', silent, '-i', old, '-map', '0:v', '-map', '1:a',
                '-c', 'copy', '-shortest', '-movflags', '+faststart', new], check=True)
print('planned total', round(t, 3), 's')
