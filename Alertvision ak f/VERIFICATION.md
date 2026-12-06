> Integration note: this report records earlier validation. The complete AlertVision project now starts through backend/app.py on port 8000. Its startup wiring and current README were intentionally updated; their earlier exact-checksum claims refer to the prior version. See INTEGRATION_VERIFICATION.md for current checks.

# Verification report — 2 November 2026

This report is retained from the earlier AlertVision-Upgrade delivery. It describes
that version's checks. For the Fast FFA presets and the new measurements, see
`FAST_FFA_BENCHMARK.md`.

## Preservation

SHA-256 comparison against the supplied AlertVision-AK.zip confirmed exact equality for:
`backend/app.py`, `backend/model.py`, `backend/utils.py`, `backend/requirements.txt`,
`backend/net/trained_models/its_train.pk`, and `Readme.md`.
The original Downloads project and original ZIP were not edited.

`backend/test_photo_preservation.py` passed: both DCP and FFA returned identical JPEG
bytes through the original route and through the upgraded route, using the same
96×64 test image and CPU environment. This checks preservation, not accuracy on
every possible image. Original photo colour conversion is intentionally retained.

## Video checks

All six integration tests in `backend/test_video_upgrade.py` passed on the final code:

- Actual DCP processing of a MOV with audio: 6 frames, 12 fps, 0.5 seconds retained.
- Successful uploads, invalid-file failure, downloadable results and HTTP 206 range playback.
- Queued and running cancellation.
- Actual FFmpeg decoder/encoder subprocess cancellation and cleanup.
- Actual FFA checkpoint processing: 3 frames at 64×64 and 24 fps, with no audio.
- Black and saturated DCP frames: division protection and colour clipping prevent wraparound.

A separate variable-rate clip check converted 2.00 seconds to approximately 1.99 seconds
with audio. Variable frame timing is normalized to a constant rate; exact original
presentation timestamps are not retained.

## Large-file test

A real, generated uncompressed AVI was uploaded through the running HTTP server:

| Property | Measured result |
| --- | --- |
| Upload size | 553,569,702 bytes (553.6 MB / approximately 527.9 MiB) |
| Source | 1280×720, 30 fps, 200 frames, approximately 6.67 seconds, audio present |
| Method | DCP, Balanced |
| Output | H.264 MP4, 852×480, 30 fps, 200 frames, audio retained |
| Upload + processing + result checks | Approximately 26.5 seconds on this computer |
| Processing stage | Approximately 23.8 seconds |
| Download and seek | HTTP 200 attachment and HTTP 206 range checks passed |

This proves handling of a file over 500 MB in the tested configuration. It is a short
uncompressed test pattern, not a long compressed movie or an FFA performance benchmark.
It does not imply that all 500 MB recordings finish in that time. The large temporary
source is excluded from the delivery ZIP to keep the project practical to share.

## Browser and startup checks

- TypeScript compilation and Vite production build passed.
- Start-AlertVision.cmd successfully found the existing Python environment and started port 8001.
- Browser loaded the compiled frontend and displayed a processed photo at its original dimensions.
- A supplied sample video completed through the actual UI with metadata and playable output.
- The included three-second demo completed through the UI. The output video reached its end
  at 3.0 seconds with no browser media error, and the download endpoint worked.
- Completed video status restored after a page reload and application restart.
- At a 390-pixel mobile viewport the page had no horizontal overflow; controls stacked correctly.
- The default browser viewport was restored after that check.

## Included demonstration

`demo/hazy-demo.mp4` is a three-second, 640×360, 12 fps demonstration made by looping
the short skyline sample supplied in the original ZIP. `demo/dehazed-demo.mp4` is its
actual DCP output from the upgraded server. It is useful as an offline presentation
backup. No claim of independent real-world accuracy evaluation is made.

## Environment and limitations

Tested on this Windows computer with its existing Python 3.11 environment,
PyTorch 2.12.0+cpu, OpenCV 4.13.0 and bundled FFmpeg 7.1. CUDA was unavailable.
The optional fresh-machine installer was syntax-checked but not run; it pins the
original image dependency versions and needs internet access. Node dependencies
are not required to run the included compiled interface.

Default video allowance is 1 GiB. Supported codecs, disk space, 8K pixel-count and
240 fps guards still apply. Large FFA runs, every possible format, multi-hour jobs,
GPU operation and perceptual quality across arbitrary scenes were not exhaustively tested.
FFA tiles and frame-independent processing can introduce seams or flicker. The video
path clips invalid colours independently of the unchanged photo pipeline.

To rerun automated checks with a ready Python environment, run each file separately:
`python backend/test_video_upgrade.py` and `python backend/test_photo_preservation.py`.

