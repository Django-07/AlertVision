# AlertVision — integrated change map

The original AlertVision project now contains video processing, the updated interface and the latest Fast FFA presets. The archive is `AlertVision-Complete.zip`, containing the project folder **AlertVision**.

## Main application integration

`backend/app.py` is the entry point for the whole application. Running `python app.py` starts the original photo route, video job API and compiled frontend on port **8000**. Startup wiring in app.py has therefore intentionally changed; the original image-processing function is retained. Its original source is preserved in `docs/history/app-original.py.txt`.

`backend/model.py`, `backend/utils.py` and the checkpoint remain the original versions. No model retraining or replacement was introduced. The original README is in `docs/history/Readme-original.md`.

## Added features and files

| File | Purpose |
| --- | --- |
| `backend/application.py` | Integrates video jobs, the existing photo route and the built interface. |
| `backend/video_api.py` | Upload, progress, cancellation, health, playback and download routes. |
| `backend/video_service.py` | FFmpeg inspection, sequential processing, audio/video output and six presets. |
| `backend/job_manager.py` | Background queue, persistent status, temporary folders and retention. |
| `backend/tools/ffmpeg.exe` | Bundled Windows video tool. |
| `backend/requirements-upgrade.txt` | Optional Windows setup dependencies; original requirements retained as history. |
| `frontend/src/App.tsx` and styles | Comparison interface, upload, errors, progress, downloads and speed controls. |
| `frontend/vite.config.ts` | Original development ports: frontend 5173 and backend 8000. |
| `Start-AlertVision.cmd` and scripts | One-click startup through app.py. |
| `Setup-AlertVision.cmd` and scripts | Optional Python setup in this project. |

Uploads are saved to disk and processed frame by frame instead of extracting every frame into PNGs. Each job gets its own folder. MP4 results include supported audio. Processing errors appear as messages instead of blank players. Video-only colour clipping prevents false colours from numeric wrapping; original photo calculations are retained.

## Fast FFA

Six presets are available: Classroom demo (90p / up to 6 fps), Fast (180p / up to 10 fps), Standard (360p / up to 15 fps), Balanced (480p / source rate), HD (720p / source rate), and Original resolution.

Frames are sampled before inference. Small frames use one model call; larger frames retain bounded tiles. Temporary video CPU settings are restored under the shared inference lock. Classroom demo is selected automatically for FFA videos.

The earlier user clip finished in about 38 seconds with Classroom demo. This measured short-clip example is not a guarantee for every file or computer.

## Verification and history

`INTEGRATION_VERIFICATION.md` records the current merged-project checks. `FAST_FFA_BENCHMARK.md` and its measurements preserve the earlier speed tests. `VERIFICATION.md` preserves the earlier 553 MB test.

`ORIGINAL_CHECKSUMS.json` contains hashes from the original archive, not a claim that current app.py and README are unchanged. Both startup integration and documentation were intentionally updated. The original uploaded ZIP remains a backup.

The default video allowance is 1 GiB. Codec support, storage, 8K pixel-count and 240 fps guards still apply. Duration is retained within output-frame rounding. Only the first video/audio tracks are copied. Scene-dependent quality and flicker remain model limitations.
