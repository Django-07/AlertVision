"""New routes only. Legacy /dehaze image behavior remains in app.py."""
import os
from pathlib import Path
import shutil

from flask import Blueprint, jsonify, request, send_file
from werkzeug.exceptions import RequestEntityTooLarge

from video_service import PRESETS, ffmpeg_executable


def create_video_api(manager):
    api = Blueprint("video_upgrade", __name__)
    maximum = int(os.getenv("ALERTVISION_MAX_UPLOAD_MB", "1024")) * 1024 * 1024

    @api.get("/api/health")
    def health():
        try:
            ffmpeg_executable()
            ready, error = True, None
        except RuntimeError as exc:
            ready, error = False, str(exc)
        import torch
        return jsonify(service="AlertVision", status="ok", video_ready=ready, error=error, max_upload_bytes=maximum,
                       device="GPU" if torch.cuda.is_available() else "CPU",
                       video_presets=PRESETS,
                       retention_hours=manager.retention / 3600,
                       supported_formats=["MP4", "MOV", "MKV", "AVI", "WebM", "M4V", "WMV", "MPEG", "MPG", "TS", "MTS", "M2TS", "3GP", "FLV"])

    @api.post("/api/videos")
    def upload():
        folder = None
        try:
            ffmpeg_executable()
            # Apply the limit before multipart parsing; leave the image endpoint alone.
            if request.content_length and request.content_length > maximum + 1024 * 1024:
                return jsonify(error=f"Video exceeds the configured {maximum // (1024*1024)} MB upload limit."), 413
            model, quality = request.form.get("model", "dcp"), request.form.get("quality", "balanced")
            if model not in ("dcp", "ffa") or quality not in PRESETS:
                return jsonify(error="Choose DCP or FFA and a supported processing preset."), 400
            upload_file = request.files.get("file")
            if upload_file is None or not upload_file.filename:
                return jsonify(error="Please choose a video file."), 400
            required = (request.content_length or maximum) + 1024 ** 3
            if shutil.disk_usage(manager.root).free < required:
                return jsonify(error="Not enough free storage. Free at least the upload size plus 1 GB and try again."), 507
            key, folder = manager.new_folder()
            size = 0
            with open(folder / "input.video", "wb") as output:
                while True:
                    chunk = upload_file.stream.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > maximum:
                        raise RequestEntityTooLarge()
                    output.write(chunk)
            if not size:
                raise ValueError("The selected file is empty.")
            job = manager.submit(key, Path(upload_file.filename.replace("\\", "/")).name, model, quality, size)
            return jsonify(job), 202
        except RequestEntityTooLarge:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
            return jsonify(error=f"Video exceeds the configured {maximum // (1024*1024)} MB upload limit."), 413
        except (RuntimeError, ValueError) as exc:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
            return jsonify(error=str(exc)), 400
        except OSError:
            if folder:
                shutil.rmtree(folder, ignore_errors=True)
            return jsonify(error="The upload could not be saved. Check available storage and try again."), 507

    @api.get("/api/jobs/<key>")
    def status(key):
        job = manager.get(key)
        return (jsonify(job), 200) if job else (jsonify(error="Job not found or expired."), 404)

    @api.post("/api/jobs/<key>/cancel")
    def cancel(key):
        job = manager.cancel(key)
        return (jsonify(job), 200) if job else (jsonify(error="Job not found or expired."), 404)

    @api.get("/api/jobs/<key>/result")
    def result(key):
        job = manager.get(key)
        if not job:
            return jsonify(error="Job not found or expired."), 404
        if job["status"] != "completed":
            return jsonify(error="This video is not ready to download."), 409
        path = manager.root / key / "result.mp4"
        if not path.is_file():
            return jsonify(error="This result has expired. Please process the video again."), 410
        return send_file(path, mimetype="video/mp4", conditional=True,
                         as_attachment=request.args.get("download") == "1",
                         download_name="AlertVision-dehazed.mp4")

    return api
