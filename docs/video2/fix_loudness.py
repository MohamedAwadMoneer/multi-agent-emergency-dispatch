import subprocess, re, json, os
def measure(path):
    r = subprocess.run(['ffmpeg','-hide_banner','-i',path,'-af','loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json','-f','null','-'], capture_output=True, text=True)
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', r.stderr, re.S)
    return float(json.loads(m.group(0))['input_i'])
gain = 0.0
for i in range(4):
    cur = measure('ambulance_v2_teaching_narrated.mp4')
    print('iteration', i, 'measured', cur, 'gain so far', round(gain, 2), flush=True)
    if abs(cur + 16.0) <= 0.15:
        print('in tolerance', flush=True); break
    gain += (-16.0 - cur)
    subprocess.run(['ffmpeg','-y','-v','error','-i','narration_full.wav','-af',f'volume={gain:.2f}dB',
                    '-ar','24000','-c:a','aac','-b:a','128k','narration_fixed.m4a'], check=True)
    subprocess.run(['ffmpeg','-y','-v','error','-i','ambulance_v2_teaching_silent.mp4','-i','narration_fixed.m4a',
                    '-c','copy','-shortest','-movflags','+faststart','ambulance_v2_teaching_narrated.mp4'], check=True)
