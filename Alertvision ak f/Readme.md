# AlertVision

AlertVision removes haze from images and videos using Dark Channel Prior (DCP) and the trained Feature Fusion Attention (FFA) model. This is the original AlertVision project with video processing, the updated interface and Fast FFA integrated into its normal application.

## Start

Extract `AlertVision-Complete.zip`, open its **AlertVision** folder in Windows File Explorer, and double-click **Start-AlertVision.cmd**. Keep the black window open. The application opens at **http://127.0.0.1:8000**.

The compiled interface is included, so normal startup does not need npm. If setup is required, run `Setup-AlertVision.cmd` once. Read [START_HERE.md](START_HERE.md) for simple instructions.

## Existing development workflow

The usual `backend/app.py` entry point now includes all features. With a ready Python environment:

```powershell
cd backend
.\.venv\Scripts\python.exe app.py
```

If the environment is already activated, `python app.py` works. Open http://127.0.0.1:8000 to use the included interface.

For frontend development, use a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

The development interface uses http://127.0.0.1:5173 and forwards processing requests to backend port 8000. Run `npm run build` after frontend edits to refresh the compiled interface.

## Features

- Original DCP and FFA photo processing and original trained weights.
- Video uploads saved to disk and processed frame by frame in a background job.
- Broad FFmpeg-supported input formats and MP4 output with supported audio.
- Progress, measured estimates, cancellation, playback and download.
- Default 1 GiB video allowance, including 500 MB files.
- Updated comparison interface and six speed/quality settings.

| Setting | Maximum landscape size | Maximum frame rate |
| --- | --- | --- |
| Classroom demo | 160 × 90 | 6 fps |
| Fast FFA / Fast | 320 × 180 | 10 fps |
| Standard | 640 × 360 | 15 fps |
| Balanced | 854 × 480 | Source rate |
| HD | 1280 × 720 | Source rate |
| Original resolution | Source dimensions | Source rate |

For a presentation, choose **Video → FFA → Classroom demo** and a three- to five-second clip. The user's 3.25-second clip took about 38 seconds in the earlier benchmark on this computer. That is a measured example, not a guarantee for every video. Lower resolution and frame rate trade detail and smooth movement for speed.

## Project structure

```text
AlertVision/
  backend/          Main application, original models and video processing
  frontend/         React source and compiled interface
  demo/             Example input and demonstration outputs
  scripts/          Startup and optional setup helpers
  docs/history/     Original application and README for comparison
  Start-AlertVision.cmd
  Setup-AlertVision.cmd
```

`backend/app.py` is now the integrated entry point. The original image algorithms in `backend/model.py` and `backend/utils.py` and the checkpoint are retained. The uploaded original ZIP remains a backup; the complete ZIP contains the updated source in the original AlertVision structure.

See [CHANGELOG_UPGRADE.md](CHANGELOG_UPGRADE.md) for the change map, [FAST_FFA_BENCHMARK.md](FAST_FFA_BENCHMARK.md) for earlier measurements, and `INTEGRATION_VERIFICATION.md` for current integration checks.
