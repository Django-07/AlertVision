# AlertVision integration verification — 2 November 2026

This delivery combines the original `AlertVision-AK.zip` project with all working
video, interface and Fast FFA additions. The archive contains one top-level
`AlertVision` folder and uses the original `backend` / `frontend` structure.

## Normal startup is integrated

- `backend/app.py` now configures the video API, background jobs and compiled interface.
- `python app.py` starts the complete application on port **8000** by default.
- `Start-AlertVision.cmd` runs that same `app.py` entry point.
- Frontend development uses port **5173** and proxies requests to port **8000**.
- `run_upgrade.py` is only a compatibility alias to the same application.
- There is no separate model or alternate Fast FFA project required at runtime.

`backend/application.py` contains the startup wiring. This avoids circular imports
and loading the checkpoint twice during normal startup. Configuration is idempotent:
calling it again reuses the existing worker rather than creating another one.

## Preserved original behavior

- `backend/model.py`, `backend/utils.py`, original `requirements.txt`, and the trained
  checkpoint match the supplied original ZIP exactly.
- The original `dehaze()` function in `app.py` has the same Python syntax tree as the
  original. Only resource-location and application-startup wiring were added around it.
- The photo-preservation test executes the saved original source and compares its
  actual DCP and FFA JPEG responses against the integrated application. Both matched
  byte-for-byte on the test image.
- Original application source and README are preserved in `docs/history/` for comparison.
- `app.py` and the current README intentionally differ from the original because they
  now start and document the complete project. `ORIGINAL_CHECKSUMS.json` records this
  accurately; no claim is made that those two entire files are unchanged.

## Checks performed on this integrated copy

**14 automated tests passed:**

1. Three application integration tests: compiled UI and all six presets are served
   by the imported original entry point; a real FFA demo job completes through its
   API with audio and range playback; running app.py as the main module invokes the
   configured server on port 8000. The last test replaces the network server call
   to inspect its arguments without interfering with an existing running app.
2. One photo-preservation test covering both DCP and FFA outputs.
3. Ten video tests covering model inference, frame sampling before inference,
   duration/audio, tiny clips, colour clipping, cancellation, error handling, range
   responses and restoration of CPU thread settings.

The frontend TypeScript/Vite production build passed. The three Windows PowerShell
launcher/setup/helper scripts passed syntax checks. The complete archive is checked
for corruption and required files after creation. The bundled interface is the same
working Fast FFA UI; only its development-server connection was changed for integration.

## Included features

Original image processing; new comparison interface; disk-backed video uploads;
background processing; progress/estimates; cancellation; audio; MP4 playback/download;
bundled FFmpeg; 1 GiB default upload allowance; all six presets including Classroom demo,
Fast FFA, Standard, Balanced, HD and Original resolution.

The earlier measured Fast FFA result on the user's 3.25-second clip was about38 seconds
with Classroom demo (160×90, 6 fps). See `FAST_FFA_BENCHMARK.md` for conditions and the
detail/motion trade-off. That performance figure is retained from the preceding working
version; it is not a new timing measurement or a guarantee for arbitrary videos.

## Files omitted from the ZIP

Machine-specific virtual environments, node_modules, caches, and temporary runtime
jobs are excluded. Source files, model weights, FFmpeg, built frontend, scripts and
demonstrations are included. The launcher can reuse the existing working Python
environment; the optional setup script can create one for this project.

The original uploaded ZIP and the existing Downloads project were not overwritten.
This ZIP is the complete updated version of that same project.
