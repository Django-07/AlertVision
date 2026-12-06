> Integration note: this report records earlier validation. The complete AlertVision project now starts through backend/app.py on port 8000. Its startup wiring and current README were intentionally updated; their earlier exact-checksum claims refer to the prior version. See INTEGRATION_VERIFICATION.md for current checks.

# Fast FFA verification — 2 November 2026

## Actual result on your clip

Your 3.25-second uploaded video was processed with the same trained FFA model,
using the new Classroom demo preset, in **37.86 seconds** on this Windows laptop.
This is measured processing time, including inspection and encoding, after the
model was loaded. It excludes initial application startup and upload time.

| Property | Input | Classroom demo output |
| --- | --- | --- |
| Resolution | 1280 × 720 | 160 × 90 |
| Frame rate | approximately 23.43 fps | 6 fps |
| Frame count | 76 | 20 |
| Duration | 3.25 seconds | approximately 3.33 seconds |
| Audio | Present | Present |

The small duration difference is less than one output frame and comes from converting
to a fixed 6 fps cadence. The clip is not deliberately shortened, and its audio is retained.
The separately delivered `FastFFA-Your-Video.mp4` is this real result. Your personal clip
is not included inside the project ZIP.

The included three-second skyline sample also completed with real FFA in **31.41 seconds**,
producing 18 frames at 160 × 90 and 6 fps with audio. Its result is included as
`demo/ffa-classroom-demo.mp4` for an offline presentation backup.

These results meet the requested two-to-three-minute demonstration target for the
tested short clips. They are not a guarantee for every clip or workload.

## What changed

Frames are sampled down in FFmpeg before neural-network inference. Small FFA frames
use one model call instead of multiple overlapping tiles. The checkpoint and network
architecture are the original ones; there is no substitute algorithm or fake output.
High-resolution settings still use bounded tiles. CPU thread settings are changed
only while holding the video/photo inference lock and restored immediately afterward.

| Preset | Maximum landscape dimensions | Maximum frame rate |
| --- | --- | --- |
| Classroom demo | 160 × 90 | 6 fps |
| Fast FFA | 320 × 180 | 10 fps |
| Standard | 640 × 360 | 15 fps |
| Balanced | 854 × 480 | Source rate |
| HD | 1280 × 720 | Source rate |
| Original | Source dimensions, rounded to even values | Source rate |

Portrait limits rotate. No preset increases source dimensions or frame rate.
Lower resolution means less detail; fewer frames mean less smooth movement.
Choosing a larger preset can increase processing time substantially.

## CPU measurement

Measured warm single-frame FFA inference (seconds, one sample per setting):

| Size | 1 CPU thread | 2 threads | 4 threads |
| --- | ---: | ---: | ---: |
| 160 × 90 | 3.24 | 2.91 | 1.98 |
| 320 × 180 | 12.80 | 9.07 | 5.72 |

Four threads were selected as the default on this machine. The prior default was
already four threads here, so the principal speed improvement comes from fewer,
smaller frames and avoiding unnecessary tiling. Measurements vary with CPU load and
temperature; the larger Fast FFA option is not guaranteed to finish within two minutes.

The previous Balanced job's saved log recorded approximately 36.64 seconds for its
first frame before cancellation. That was a partial old run, not a measured full-clip
baseline; no completed old-versus-new speedup ratio is claimed.

## Validation

- All **10 video integration tests** passed: original video flows, actual FFA,
  pre-inference frame sampling, tiny clips, audio/timing, invalid files, cancellation,
  range downloads and CPU thread restoration after model errors.
- Separate photo regression passed: DCP and FFA image outputs remained byte-identical.
- Original `app.py`, `model.py`, `utils.py`, requirements, model checkpoint and README
  still match the user's original ZIP exactly.
- TypeScript and Vite production build passed; compiled UI is included.
- Browser test passed: selecting FFA automatically chose Classroom demo, the full
  upload/process flow completed in approximately 31 seconds, and the three-second
  output played to its end without a browser media error.

The tested environment uses Python 3.11, CPU PyTorch 2.12.0 and bundled FFmpeg 7.1.
No GPU or new model training was used. Large-file transport remains the prior
1 GiB implementation; its earlier 553 MB test is documented in `VERIFICATION.md`.

These measurements were made before the final integration. The same Fast FFA video
implementation is now included in the main AlertVision project. Use the current
`START_HERE.md`: start `backend/app.py` or the launcher and open port 8000.

