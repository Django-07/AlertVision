# Start AlertVision

This is your original AlertVision project with all working additions merged into it, including Fast FFA and Classroom demo.

## The easiest way

1. Stop any older backend using port 8000: go to its black terminal window and press **Ctrl+C**.
2. Extract the **entire** `AlertVision-Complete.zip`. Keep the original ZIP as a backup. Open the **AlertVision** folder inside.
3. In **Windows File Explorer**, double-click **Start-AlertVision.cmd**.
4. Wait while the model loads. Keep the black window open.
5. If the browser does not open, enter **http://127.0.0.1:8000** in Chrome.

If clicking Start-AlertVision.cmd in VS Code shows its code, it has only been opened for reading. Right-click it in VS Code, choose **Reveal in File Explorer**, and double-click it in that Windows folder. You do not need to edit it.

Alternatively, open a VS Code terminal at the AlertVision project root and run:

```powershell
.\Start-AlertVision.cmd
```

One launcher starts the complete application. The frontend is already built.

## Fast FFA demonstration

1. Select **Video** and choose a short clip.
2. Select **Feature Fusion Attention (FFA)**.
3. In **Video speed & quality**, select **Classroom demo**.
4. Click **Dehaze video**.
5. When complete, play the result or click **Download MP4**.

Classroom demo processes at up to **160 × 90 and 6 fps**. It retains the full clip, subject to rounding within one output frame, and supported audio. It has less detail and less smooth movement; that is how it runs faster.

The earlier benchmark processed your 3.25-second clip in about **38 seconds** on this computer. Speed varies with clip length, hardware and other work running on the laptop.

For an example use `demo/hazy-demo.mp4`. The FFA backup is `demo/ffa-classroom-demo.mp4`; `demo/dehazed-demo.mp4` is the DCP backup.

## Video speed choices

| Setting | Maximum landscape dimensions | Frame rate |
| --- | --- | --- |
| Classroom demo | 160 × 90 | Up to 6 fps |
| Fast FFA / Fast | 320 × 180 | Up to 10 fps |
| Standard | 640 × 360 | Up to 15 fps |
| Balanced | 854 × 480 | Source rate |
| HD | 1280 × 720 | Source rate |
| Original resolution | Source dimensions | Source rate |

Smaller inputs are not enlarged. Portrait limits rotate. Higher settings can take substantially longer on CPU. There is no two-minute guarantee for long videos or every computer.

## Photos and videos

Photos continue to use the original DCP/FFA image processing and trained weights. Supported photos outside RESIDE can be uploaded; improvement depends on the scene. Dehazing does not generally fix blur, noise or overexposure.

Default video allowance is **1 GiB**. The earlier implementation passed a 553 MB uncompressed AVI test; that was a short clip, not a long-video speed benchmark. Disk space, memory and processing time still matter.

Common formats include MP4, MOV, MKV, AVI, WebM and supported camera formats. The codec inside the file must be supported by FFmpeg. Damaged or encrypted files cannot be guaranteed. Some files can be processed even when the browser cannot preview them.

The result contains the first video and first supported audio track. Extra tracks and subtitles are not copied. Variable-rate recordings become constant-rate videos. Inputs above 240 fps or 33,177,600 pixels per frame are rejected. MP4 dimensions are rounded down to even values. Frame-independent processing can produce flicker; large FFA frames can show tile-processing effects.

Completed results are kept for 24 hours by default and removed during a later cleanup. Download files you want to keep. Local files are in `backend/runtime/jobs`; processing does not upload them to a cloud service. Closing the server interrupts unfinished jobs. Page refresh can reconnect while it runs.

## Setup, if needed

If the launcher says **No ready Python environment was found**, double-click **Setup-AlertVision.cmd** once. It needs internet and creates `backend/.venv` in this project. Downloads can take several minutes. Then start again.

The launcher can reuse the existing working environment at `Downloads/AlertVision/backend/.venv` without installing into it. If Python is missing, install 64-bit Python 3.11 from python.org, then run setup.

## Your usual development commands

The normal main file now starts all features. From `backend`, with your Python environment activated, run **`python app.py`**. Use port **8000**.

For frontend editing, run **`npm install`** and **`npm run dev`** in a second terminal inside `frontend`. It uses port **5173**, connecting to backend 8000. Run **`npm run build`** after edits to refresh the one-click interface.

## Troubleshooting

- **Port 8000 already in use:** stop the previous backend with Ctrl+C, then start this project. Refreshing an older running server does not load new code.
- **Browser did not open:** manually open http://127.0.0.1:8000 after startup.
- **FFmpeg missing:** keep `backend/tools` with the project, or run setup for the fallback.
- **Video too slow:** use FFA + Classroom demo and a short clip for your presentation.
- **Processing fails:** read the visible error, check storage, and verify the source plays in a desktop player.

Advanced settings are `ALERTVISION_MAX_UPLOAD_MB`, `ALERTVISION_RETENTION_HOURS`, `ALERTVISION_FFA_THREADS`, `FFMPEG_EXE`, and `ALERTVISION_PYTHON`. The launcher uses port 8000.

Read `INTEGRATION_VERIFICATION.md` for current checks. `VERIFICATION.md` and `FAST_FFA_BENCHMARK.md` preserve earlier evidence; their old startup instructions and app.py checksum statements are historical.
