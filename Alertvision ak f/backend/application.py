"""Shared application wiring for the original AlertVision entry point."""
import os
from pathlib import Path
import threading

from flask import jsonify, request, send_from_directory
from job_manager import JobManager
from video_api import create_video_api
from video_service import VideoService

BASE = Path(__file__).resolve().parent
DIST = BASE.parent / "frontend" / "dist"


def configure_application(app, video_processor):
    """Attach video jobs and the interface once, keeping image calculations intact."""
    if "alertvision" in app.extensions:
        return app

    class VideoRequest(app.request_class):
        @property
        def max_content_length(self):
            if self.path == "/api/videos":
                return int(os.getenv("ALERTVISION_MAX_UPLOAD_MB", "1024")) * 1024 * 1024 + 1024 * 1024
            return super().max_content_length

    app.request_class = VideoRequest
    image_lock = threading.Lock()
    inference_lock = threading.RLock()
    original_dehaze = app.view_functions["dehaze"]

    def preserved_dehaze():
        with image_lock, inference_lock:
            return original_dehaze()

    app.view_functions["dehaze"] = preserved_dehaze
    manager = JobManager(VideoService(video_processor, inference_lock))
    app.register_blueprint(create_video_api(manager))
    app.extensions["alertvision"] = {"manager": manager, "inference_lock": inference_lock}

    @app.after_request
    def local_headers(response):
        origin = request.headers.get("Origin")
        if origin in ("http://localhost:5173", "http://127.0.0.1:5173",
                      "http://localhost:8000", "http://127.0.0.1:8000"):
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Headers"] = "Content-Type, Range"
            response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            response.headers.add("Vary", "Origin")
        if request.path.startswith("/api/jobs/") and not request.path.endswith("/result"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    @app.get("/<path:path>")
    def frontend(path=""):
        if path.startswith("api/"):
            return jsonify(error="Endpoint not found."), 404
        if not (DIST / "index.html").exists():
            return "Interface build missing. Extract the complete AlertVision ZIP or run npm run build in frontend.", 503
        if path and (DIST / path).is_file():
            return send_from_directory(DIST, path)
        return send_from_directory(DIST, "index.html")

    return app


def serve_application(app):
    port = int(os.getenv("ALERTVISION_PORT", "8000"))
    print(f"AlertVision: http://127.0.0.1:{port}", flush=True)
    try:
        from waitress import serve
    except ImportError:
        app.run(host="127.0.0.1", port=port, debug=False, threaded=True, use_reloader=False)
    else:
        serve(app, host="127.0.0.1", port=port, threads=6,
              max_request_body_size=2 * 1024 ** 3, channel_timeout=3600)
