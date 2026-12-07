# Walkthrough video (silent, sectioned)

`ambulance_v2_walkthrough_silent.mp4` — 1920x1080, 5:30, recorded from the real
app in Chrome (CDP screencast, 1,704 captured frames).

| # | Section | Starts | Length | On screen |
| --- | --- | --- | --- | --- |
| 1 | الخريطة واللوحة | 0:00 | 24s | full dashboard on the Mansoura map |
| 2 | إدخال الحالة | 0:24 | 30s | patient intake card |
| 3 | وكيل التصنيف | 0:54 | 48s | triage card + BDI panel, ICU/CRITICAL |
| 4 | تصعيد السن | 1:42 | 23s | minor case at 70: MEDIUM -> HIGH |
| 5 | الإرسال و Contract Net | 2:05 | 50s | dispatch, utility comparison |
| 6 | ACO والعوائق | 2:55 | 63s | stepping, reroute, obstacles |
| 7 | سجل FIPA | 3:58 | 36s | the message log |
| 8 | الأرقام | 4:34 | 37s | performance tab and the measured numbers |
| 9 | الخاتمة | 5:11 | 19s | final dashboard |

Machine-readable timings: `sections.json`.
Arabic narration script, one block per section with its start and length:
`narration_ar.md`, and the same text as subtitles: `narration_ar.srt`.

## Adding the narration

1. Generate one audio file per section (or one continuous track cut to the
   timings above). Arabic, Egyptian, ~1.9 words per second fits the sections.
2. Mux with the silent video:

```bash
ffmpeg -i ambulance_v2_walkthrough_silent.mp4 -i narration.wav \
       -c:v copy -c:a aac -b:a 128k -shortest ambulance_v2_walkthrough.mp4
```

3. Burn in the subtitles if wanted:

```bash
ffmpeg -i ambulance_v2_walkthrough.mp4 -vf "subtitles=narration_ar.srt:force_style='FontName=Arial,FontSize=20'" \
       -c:a copy ambulance_v2_walkthrough_subs.mp4
```

The recording is time-compressed 4x at capture and stretched back here, so the
static holds look identical to a real-time recording; the moving moments run at
a quarter speed, which reads well with narration over them.
