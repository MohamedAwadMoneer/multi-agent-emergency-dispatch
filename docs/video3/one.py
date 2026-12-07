import json, os, subprocess, sys
BASE = os.path.dirname(os.path.abspath(__file__))
blocks = json.load(open(os.path.join(BASE, 'narration.json'), encoding='utf-8'))
FPS = 25
for idx, b in enumerate(blocks):
    if b['shot'] not in sys.argv[1:]:
        continue
    words = len(b['text'].split())
    dur = max(12, round(words / 2.3 + 2.2))
    step = 0.05 / (dur * FPS)
    z = f"min(1+{step:.8f}*on,1.06)" if idx % 2 == 0 else f"max(1.06-{step:.8f}*on,1.0)"
    vf = (f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
          f":d=1:s=1920x1080:fps={FPS},format=yuv420p")
    subprocess.run(['ffmpeg','-y','-loglevel','error','-loop','1','-framerate',str(FPS),
                    '-t',str(dur),'-i',os.path.join(BASE,'shots',f"{b['shot']}.png"),
                    '-vf',vf,'-c:v','libx264','-preset','medium','-crf','20',
                    '-pix_fmt','yuv420p','-r',str(FPS),
                    os.path.join(BASE,'out',f"clip_{b['shot']}.mp4")], check=True)
    print('built', b['shot'], dur, 's')
