"""Disk-backed, bounded-memory video processing. Existing image code is untouched."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time

import cv2
import numpy as np

BASE = Path(__file__).resolve().parent
CREATE_FLAGS = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

# Limits refer to a landscape bounding box; rotate it for portrait recordings.
PRESETS = {
    "demo": {"label": "Classroom demo", "width": 160, "height": 90, "fps": 6},
    "fast": {"label": "Fast FFA", "width": 320, "height": 180, "fps": 10},
    "standard": {"label": "Standard", "width": 640, "height": 360, "fps": 15},
    "balanced": {"label": "Balanced", "width": 854, "height": 480, "fps": None},
    "hd": {"label": "HD", "width": 1280, "height": 720, "fps": None},
    "original": {"label": "Original resolution", "width": None, "height": None, "fps": None},
}


def video_options(metadata, quality):
    if quality not in PRESETS:
        raise ValueError("Choose a supported processing preset.")
    preset = PRESETS[quality]
    width, height = metadata["width"], metadata["height"]
    scale = 1.0
    if preset["width"]:
        limit_width, limit_height = preset["width"], preset["height"]
        if height > width:
            limit_width, limit_height = limit_height, limit_width
        scale = min(1.0, limit_width / width, limit_height / height)
    width, height = max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)
    fps = min(metadata["fps"], preset["fps"]) if preset["fps"] else metadata["fps"]
    return width, height, fps


class Cancelled(Exception):
    pass


def ffmpeg_executable():
    candidates = [os.getenv("FFMPEG_EXE"), str(BASE / "tools" / "ffmpeg.exe"), shutil.which("ffmpeg")]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(candidate)
    try:
        import imageio_ffmpeg
        candidate = imageio_ffmpeg.get_ffmpeg_exe()
        if Path(candidate).is_file():
            return candidate
    except (ImportError, RuntimeError):
        pass
    raise RuntimeError("FFmpeg is missing. Run Setup-AlertVision.cmd, or place ffmpeg.exe in backend/tools.")


def _run(command, timeout=30):
    return subprocess.run(command, capture_output=True, text=True, errors="replace",
                          timeout=timeout, creationflags=CREATE_FLAGS)


def _rate(value):
    try:
        numerator, denominator = str(value).split("/")
        return float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        return 0


def inspect_video(path, executable=None):
    executable = executable or ffmpeg_executable()
    sibling = Path(executable).with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
    probe = os.getenv("FFPROBE_EXE") or (str(sibling) if sibling.is_file() else shutil.which("ffprobe"))
    if probe:
        result = _run([probe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
        if result.returncode:
            raise ValueError("The video could not be read. It may be damaged or use an unsupported encoding.")
        data = json.loads(result.stdout)
        videos = [s for s in data.get("streams", []) if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")]
        if not videos:
            raise ValueError("This file contains no playable video track.")
        video = videos[0]
        fps = _rate(video.get("avg_frame_rate")) or _rate(video.get("r_frame_rate"))
        duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
        width, height = int(video["width"]), int(video["height"])
        rotation = int(float(video.get("tags", {}).get("rotate", 0)))
        for side in video.get("side_data_list", []):
            rotation = int(float(side.get("rotation", rotation)))
        if abs(rotation) % 180 == 90:
            width, height = height, width
        has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    else:
        # OpenCV exposes rotation-adjusted dimensions; FFmpeg reports audio presence.
        cap = cv2.VideoCapture(str(path))
        width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        cap.release()
        report = _run([executable, "-hide_banner", "-i", str(path)], timeout=30).stderr
        has_audio = "Audio:" in report
        duration = count / fps if fps > 0 else 0
        length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", report)
        if length:
            duration = int(length.group(1)) * 3600 + int(length.group(2)) * 60 + float(length.group(3))
        if width <= 0 or height <= 0 or fps <= 0:
            # FFmpeg supports more formats than the OpenCV build.
            stream = next((line for line in report.splitlines() if "Video:" in line and "attached pic" not in line), "")
            size = re.search(r"\b(\d{2,6})x(\d{2,6})\b", stream)
            frame_rate = re.search(r"([\d.]+) fps", stream)
            length = re.search(r"Duration: (\d+):(\d+):([\d.]+)", report)
            if not size or not frame_rate or not length:
                raise ValueError("Cannot inspect this video. The recording may be damaged or unsupported.")
            width, height = map(int, size.groups())
            fps = float(frame_rate.group(1))
            duration = int(length.group(1)) * 3600 + int(length.group(2)) * 60 + float(length.group(3))
            rotation = re.search(r"rotation of (-?[\d.]+) degrees", report)
            if rotation and abs(round(float(rotation.group(1)))) % 180 == 90:
                width, height = height, width
    if not all(math.isfinite(v) and v > 0 for v in [width, height, fps, duration]):
        raise ValueError("This video has invalid dimensions, frame rate, or duration.")
    if fps > 240 or width * height > 7680 * 4320:
        raise ValueError("This recording exceeds the supported 8K / 240 fps processing range. Export a smaller copy first.")
    return dict(width=width, height=height, fps=fps, duration=duration, has_audio=has_audio)


class VideoService:
    def __init__(self, ffa_processor, inference_lock=None):
        self.ffa_processor = ffa_processor
        self.inference_lock = inference_lock or threading.Lock()

    def _ffa_tile(self, frame):
        """Same network/normalization as images; video values are safely clipped."""
        import torch
        device = next(self.ffa_processor.net.parameters()).device
        value = torch.from_numpy(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB).copy()).permute(2, 0, 1).float().div_(255)
        mean = torch.tensor([0.64, 0.6, 0.58])[:, None, None]
        std = torch.tensor([0.14, 0.15, 0.152])[:, None, None]
        value = ((value - mean) / std).unsqueeze(0).to(device)
        with torch.inference_mode():
            output = self.ffa_processor.net(value).clamp(0, 1)
        rgb = output[0].permute(1, 2, 0).cpu().numpy()
        return cv2.cvtColor((rgb * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)

    def _process_frame(self, frame, model, cancel):
        if model == "dcp":
            from utils import DarkChannel, AtmLight, TransmissionEstimate, TransmissionRefine, Recover
            # Keep the existing DCP calculations, but clamp video values before
            # conversion: uint8 otherwise wraps bright/negative values into
            # unrelated colours. The photo functions in utils.py stay untouched.
            value = frame.astype(np.float64) / 255.0
            dark = DarkChannel(value, 15)
            atmosphere = np.maximum(AtmLight(value, dark), 1e-6)
            estimate = TransmissionEstimate(value, atmosphere, 15)
            transmission = TransmissionRefine(frame, estimate)
            recovered = Recover(value, transmission, atmosphere, 0.1)
            recovered = np.nan_to_num(recovered, nan=0.0, posinf=1.0, neginf=0.0)
            return (np.clip(recovered, 0.0, 1.0) * 255.0).astype(np.uint8)
        import torch
        # Thread settings are process-global. Hold the same lock as the photo
        # endpoint while temporarily tuning a VIDEO frame, then restore them.
        # This also restores settings if inference raises or is cancelled.
        with self.inference_lock:
            previous_threads = torch.get_num_threads()
            is_cpu = next(self.ffa_processor.net.parameters()).device.type == "cpu"
            requested_threads = max(1, min(32, int(os.getenv("ALERTVISION_FFA_THREADS", "4"))))
            try:
                if is_cpu and previous_threads != requested_threads:
                    torch.set_num_threads(requested_threads)
                return self._process_ffa_frame(frame, cancel)
            finally:
                if is_cpu and torch.get_num_threads() != previous_threads:
                    torch.set_num_threads(previous_threads)

    def _process_ffa_frame(self, frame, cancel):
        if cancel.is_set():
            raise Cancelled()
        height, width = frame.shape[:2]
        # Fast presets fit one small forward pass, avoiding duplicated context
        # work and tile edges. The same trained network is used in every mode.
        if max(height, width) <= 320 and min(height, width) <= 180:
            return self._ffa_tile(frame)
        # Context around tiles controls peak GPU/RAM use for high-resolution video.
        # Attention is evaluated locally, so tiled output can differ from full-frame inference.
        height, width = frame.shape[:2]
        tile, context = 256, 32
        result = np.empty_like(frame)
        for y in range(0, height, tile):
            for x in range(0, width, tile):
                if cancel.is_set():
                    raise Cancelled()
                left, top = max(0, x - context), max(0, y - context)
                right, bottom = min(width, x + tile + context), min(height, y + tile + context)
                processed = self._ffa_tile(frame[top:bottom, left:right])
                h, w = min(tile, height - y), min(tile, width - x)
                result[y:y+h, x:x+w] = processed[y-top:y-top+h, x-left:x-left+w]
        return result

    def process(self, input_path, output_path, model, quality, cancel, update):
        executable = ffmpeg_executable()
        metadata = inspect_video(input_path, executable)
        width, height, fps = video_options(metadata, quality)
        reduced_rate = fps < metadata["fps"]
        total = max(1, math.ceil(metadata["duration"] * fps - 1e-6))
        update(metadata=metadata, output_width=width, output_height=height, output_fps=fps,
               preset_label=PRESETS[quality]["label"], total_frames=total, stage="Measuring processing speed",
               eta_seconds=None)
        folder = Path(output_path).parent
        silent = folder / "processed-silent.mp4"
        active, active_lock = [], threading.Lock()
        monitor_done = threading.Event()

        def spawn(command, **kwargs):
            process = subprocess.Popen(command, creationflags=CREATE_FLAGS, **kwargs)
            with active_lock:
                active.append(process)
            return process

        def stop_processes():
            with active_lock:
                for process in active:
                    if process.poll() is None:
                        process.kill()

        def monitor():
            while not monitor_done.wait(.2):
                if cancel.is_set():
                    stop_processes()
                    return

        watcher = threading.Thread(target=monitor, daemon=True)
        watcher.start()
        started = time.monotonic()
        try:
            with open(folder / "decode.log", "wb") as decode_log, open(folder / "encode.log", "wb") as encode_log:
                # Drop frames in FFmpeg BEFORE they reach the expensive model.
                # eof_action=pass retains a frame even for a very short clip.
                filters = f"scale={width}:{height},setsar=1"
                timing = ["-r", f"{fps:.9f}", "-fps_mode", "cfr"]
                if reduced_rate:
                    filters = f"fps={fps:.9f}:start_time=0:round=near:eof_action=pass," + filters
                    timing = ["-fps_mode", "passthrough", "-frames:v", str(total)]
                decode = spawn([executable, "-hide_banner", "-loglevel", "error", "-xerror", "-nostdin", "-i", str(input_path),
                                "-map", "0:V:0", "-an", "-sn", "-vf", filters, *timing,
                                "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"], stdout=subprocess.PIPE, stderr=decode_log)
                encode = spawn([executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-f", "rawvideo",
                                "-pix_fmt", "bgr24", "-s", f"{width}x{height}", "-r", f"{fps:.9f}", "-i", "pipe:0",
                                "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(silent)],
                               stdin=subprocess.PIPE, stderr=encode_log, stdout=subprocess.DEVNULL)
                count, frame_size = 0, width * height * 3
                while True:
                    if cancel.is_set():
                        raise Cancelled()
                    raw = decode.stdout.read(frame_size)
                    if not raw:
                        break
                    if len(raw) != frame_size:
                        raise RuntimeError("The decoder returned an incomplete video frame.")
                    if count % 30 == 0 and shutil.disk_usage(folder).free < 256 * 1024 ** 2:
                        raise RuntimeError("Disk space is running low. Free some storage and try again.")
                    frame = np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3)
                    processed = self._process_frame(frame, model, cancel)
                    if cancel.is_set():
                        raise Cancelled()
                    encode.stdin.write(np.ascontiguousarray(processed).tobytes())
                    count += 1
                    elapsed = time.monotonic() - started
                    update(processed_frames=count, total_frames=max(total, count), progress=min(95, count / total * 95),
                           stage="Dehazing frames" if count >= 3 else "Measuring processing speed",
                           elapsed_seconds=elapsed, eta_seconds=max(0, total-count) * elapsed / count if count >= 3 else None)
                decode.stdout.close()
                encode.stdin.close()
                if decode.wait(timeout=30) or encode.wait(timeout=120):
                    raise RuntimeError("Video decoding or encoding failed. See this job's decode.log and encode.log.")
                if count == 0:
                    raise ValueError("No video frames could be decoded from this file.")
            if cancel.is_set():
                raise Cancelled()
            update(stage="Saving video and audio", progress=97, eta_seconds=None)
            # First audio track is retained and converted to AAC for browser playback.
            command = [executable, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(silent),
                       "-i", str(input_path), "-map", "0:v:0", "-map", "1:a:0?", "-c:v", "copy", "-c:a", "aac",
                       "-b:a", "192k", "-t", f"{min(metadata['duration'], count/fps):.9f}", "-movflags", "+faststart", str(output_path)]
            with open(folder / "mux.log", "wb") as mux_log:
                mux = spawn(command, stderr=mux_log, stdout=subprocess.DEVNULL)
                if mux.wait() != 0:
                    raise RuntimeError("The final video could not be saved. See this job's mux.log.")
            if cancel.is_set():
                raise Cancelled()
            update(stage="Checking completed video", progress=99)
            result = inspect_video(output_path, executable)
            if Path(output_path).stat().st_size < 1024:
                raise RuntimeError("The output video is empty or incomplete.")
            # Decode a real output frame before exposing a successful result.
            validation = _run([executable, "-v", "error", "-i", str(output_path), "-frames:v", "1", "-f", "null", "-"], timeout=30)
            if validation.returncode:
                raise RuntimeError("The saved video failed playback validation.")
            update(output_metadata=result, processed_frames=count, total_frames=count,
                   elapsed_seconds=time.monotonic()-started, eta_seconds=0)
        except (BrokenPipeError, OSError) as exc:
            if cancel.is_set():
                raise Cancelled() from exc
            raise RuntimeError("Video processing stopped unexpectedly. Check free disk space and the job logs.") from exc
        finally:
            monitor_done.set()
            stop_processes()
            with active_lock:
                for process in active:
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
                    for stream in [process.stdin, process.stdout]:
                        if stream:
                            try:
                                stream.close()
                            except OSError:
                                pass
            if silent.exists():
                silent.unlink()
