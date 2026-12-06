"""One video worker, persistent job metadata, cancellation and retention."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import queue
import re
import shutil
import threading
import time
import uuid

from video_service import Cancelled


class JobManager:
    def __init__(self, service, root=None):
        self.service = service
        self.root = Path(root or Path(__file__).resolve().parent / "runtime" / "jobs")
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.jobs, self.cancels, self.last_save = {}, {}, {}
        self.pending = set()
        self.queue = queue.Queue()
        self.retention = int(os.getenv("ALERTVISION_RETENTION_HOURS", "24")) * 3600
        for path in self.root.glob("*/status.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                if data.get("id") != path.parent.name or not re.fullmatch(r"[a-f0-9]{32}", data.get("id", "")):
                    continue
                if data["status"] in ("queued", "processing"):
                    data.update(status="failed", stage="Interrupted", finished_at=time.time(),
                                error="The application restarted during this job. Please upload the video again.")
                    for name in ["input.video", "processed-silent.mp4", "result.mp4"]:
                        (path.parent / name).unlink(missing_ok=True)
                self.jobs[data["id"]] = data
                self._save(data)
            except (OSError, ValueError, KeyError):
                continue
        self.cleanup()
        threading.Thread(target=self._worker, daemon=True, name="alertvision-video-worker").start()

    def cleanup(self):
        with self.lock:
            expired = [key for key, job in self.jobs.items() if key not in self.pending and job["status"] not in ("queued", "processing") and time.time() - job.get("finished_at", job["created_at"]) > self.retention]
            for key in expired:
                shutil.rmtree(self.root / key, ignore_errors=True)
                self.jobs.pop(key, None)
                self.cancels.pop(key, None)
            for folder in self.root.iterdir():
                if (folder.is_dir() and re.fullmatch(r"[a-f0-9]{32}", folder.name)
                        and folder.name not in self.jobs and time.time()-folder.stat().st_mtime > self.retention):
                    shutil.rmtree(folder, ignore_errors=True)

    def new_folder(self):
        self.cleanup()
        with self.lock:
            pending = sum(job["status"] in ("queued", "processing") for job in self.jobs.values())
            if pending >= 4:
                raise ValueError("Four videos are already queued. Wait for one to finish before uploading another.")
        key = uuid.uuid4().hex
        folder = self.root / key
        folder.mkdir()
        return key, folder

    def submit(self, key, filename, model, quality, size):
        data = dict(id=key, filename=filename, model=model, quality=quality, upload_bytes=size,
                    status="queued", stage="Waiting to process", progress=0, processed_frames=0,
                    total_frames=0, elapsed_seconds=0, eta_seconds=None, metadata=None,
                    error=None, result_url=None, created_at=time.time())
        with self.lock:
            self.jobs[key] = data
            self.cancels[key] = threading.Event()
            self.pending.add(key)
            self._save(data)
            self.queue.put(key)
        return dict(data)

    def _save(self, data):
        folder = self.root / data["id"]
        temporary = folder / "status.tmp"
        try:
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temporary.replace(folder / "status.json")
        except OSError:
            logging.exception("Could not persist job %s; status remains available in memory", data["id"])
        self.last_save[data["id"]] = time.monotonic()

    def update(self, key, **changes):
        with self.lock:
            data = self.jobs[key]
            data.update(changes)
            if changes.get("status") in ("completed", "failed", "cancelled"):
                data["finished_at"] = time.time()
            if "status" in changes or time.monotonic()-self.last_save.get(key, 0) > 1:
                self._save(data)

    def get(self, key):
        with self.lock:
            job = self.jobs.get(key)
            return dict(job) if job else None

    def cancel(self, key):
        with self.lock:
            job = self.jobs.get(key)
            if job is None:
                return None
            if job["status"] in ("queued", "processing"):
                self.cancels[key].set()
                if job["status"] == "queued":
                    self.update(key, status="cancelled", stage="Cancelled", eta_seconds=None)
                else:
                    self.update(key, stage="Cancelling after the current operation")
            return dict(job)

    def _worker(self):
        while True:
            key = self.queue.get()
            folder = self.root / key
            try:
                job = self.get(key)
                cancel = self.cancels[key]
                if cancel.is_set():
                    raise Cancelled()
                self.update(key, status="processing", stage="Inspecting video")
                self.service.process(folder / "input.video", folder / "result.mp4", job["model"], job["quality"],
                                     cancel, lambda **changes: self.update(key, **changes))
                if cancel.is_set():
                    raise Cancelled()
                self.update(key, status="completed", stage="Ready to play", progress=100,
                            result_url=f"/api/jobs/{key}/result", error=None, eta_seconds=0)
            except Cancelled:
                self.update(key, status="cancelled", stage="Cancelled", eta_seconds=None)
            except Exception as exc:
                self.update(key, status="failed", stage="Processing failed", error=str(exc), eta_seconds=None)
            finally:
                names = ["input.video", "processed-silent.mp4"]
                job = self.get(key)
                if not job or job["status"] != "completed":
                    names.append("result.mp4")
                for name in names:
                    try:
                        (folder / name).unlink(missing_ok=True)
                    except OSError:
                        logging.exception("Could not remove job temporary file %s", folder / name)
                with self.lock:
                    self.pending.discard(key)
                self.queue.task_done()
