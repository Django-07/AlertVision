"""Integration checks: real decoding/encoding, audio, timing and API lifecycle.

Run with the upgrade Python environment: python test_video_upgrade.py
"""
import io
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time
import unittest
import numpy as np

os.environ.setdefault("OMP_NUM_THREADS", "4")
from flask import Flask
from job_manager import JobManager
from video_api import create_video_api
from video_service import PRESETS, Cancelled, VideoService, ffmpeg_executable, inspect_video, video_options


class VideoIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="alertvision-tests-")
        cls.root = Path(cls.temp.name)
        cls.ffmpeg = ffmpeg_executable()
        cls.input = cls.root / "input.mov"
        subprocess.run([cls.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc2=size=160x96:rate=12:duration=0.5",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=0.5", "-c:v", "libx264",
                        "-c:a", "aac", "-shortest", str(cls.input)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_dcp_audio_duration_and_decoding(self):
        folder = self.root / "direct"
        folder.mkdir()
        result = folder / "result.mp4"
        updates = []
        VideoService(None).process(self.input, result, "dcp", "original", threading.Event(), lambda **data: updates.append(data))
        metadata = inspect_video(result)
        self.assertEqual((metadata["width"], metadata["height"]), (160, 96))
        self.assertAlmostEqual(metadata["fps"], 12, places=2)
        self.assertAlmostEqual(metadata["duration"], 0.5, delta=0.09)
        self.assertTrue(metadata["has_audio"])
        self.assertEqual(updates[-1]["processed_frames"], 6)

    def test_speed_presets_drop_frames_before_inference(self):
        class CountingService(VideoService):
            def __init__(self):
                super().__init__(None)
                self.frames = []
            def _process_frame(self, frame, model, cancel):
                self.frames.append(frame.shape)
                return frame
        for preset, expected_frames, expected_fps in [("demo", 3, 6), ("fast", 5, 10), ("standard", 6, 12)]:
            with self.subTest(preset=preset):
                folder = self.root / ("rate-" + preset)
                folder.mkdir()
                service = CountingService()
                service.process(self.input, folder / "result.mp4", "ffa", preset, threading.Event(), lambda **data: None)
                metadata = inspect_video(folder / "result.mp4")
                self.assertEqual(len(service.frames), expected_frames)
                self.assertAlmostEqual(metadata["fps"], expected_fps, places=2)
                self.assertAlmostEqual(metadata["duration"], .5, delta=1 / expected_fps)
                self.assertTrue(metadata["has_audio"])
        # Portrait frames retain the same detail budget; no preset upscales.
        self.assertEqual(video_options(dict(width=1080, height=1920, fps=30), "fast"), (180, 320, 10))
        self.assertEqual(video_options(dict(width=80, height=40, fps=4), "demo"), (80, 40, 4))

    def test_tiny_clip_still_produces_a_frame(self):
        folder = self.root / "tiny"
        folder.mkdir()
        source = folder / "tiny.mp4"
        subprocess.run([self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                        "-i", "testsrc2=size=64x64:rate=30", "-frames:v", "1", "-c:v", "libx264", str(source)], check=True)
        updates = []
        VideoService(None).process(source, folder / "result.mp4", "dcp", "demo", threading.Event(), lambda **data: updates.append(data))
        self.assertEqual(updates[-1]["processed_frames"], 1)
        self.assertLessEqual(inspect_video(folder / "result.mp4")["duration"], .2)

    def test_api_success_invalid_file_and_range(self):
        manager = JobManager(VideoService(None), self.root / "jobs")
        app = Flask("integration-test")
        app.register_blueprint(create_video_api(manager))
        client = app.test_client()
        self.assertTrue(client.get("/api/health").json["video_ready"])
        self.assertEqual(set(client.get("/api/health").json["video_presets"]), set(PRESETS))
        rejected = client.post("/api/videos", data={"quality": "invented", "file": (io.BytesIO(b"x"), "x.mp4")})
        self.assertEqual(rejected.status_code, 400)
        missing = client.post("/api/videos", data={"model": "dcp"})
        self.assertEqual(missing.status_code, 400)
        with self.input.open("rb") as video:
            response = client.post("/api/videos", data={"file": (video, "test.mov"), "model": "dcp", "quality": "balanced"})
        self.assertEqual(response.status_code, 202, response.json)
        key = response.json["id"]
        job = self.wait_job(client, key)
        self.assertEqual(job["status"], "completed", job)
        partial = client.get(job["result_url"], headers={"Range": "bytes=0-99"})
        self.assertEqual(partial.status_code, 206)
        self.assertEqual(len(partial.data), 100)
        partial.close()
        download = client.get(job["result_url"] + "?download=1")
        self.assertIn("attachment", download.headers["Content-Disposition"])
        download.close()
        invalid = client.post("/api/videos", data={"file": (io.BytesIO(b"not a movie"), "bad.mp4"), "model": "dcp"})
        self.assertEqual(invalid.status_code, 202)
        failed = self.wait_job(client, invalid.json["id"])
        self.assertEqual(failed["status"], "failed")
        self.assertTrue(failed["error"])
        self.assertEqual(client.get(f"/api/jobs/{failed['id']}/result").status_code, 409)

    def test_queued_and_running_cancellation(self):
        class BlockingService:
            def process(self, source, target, model, quality, cancel, update):
                while not cancel.wait(.05):
                    pass
                raise Cancelled()
        manager = JobManager(BlockingService(), self.root / "cancel-jobs")
        app = Flask("cancellation-test")
        app.register_blueprint(create_video_api(manager))
        client = app.test_client()
        ids = []
        for _ in range(2):
            response = client.post("/api/videos", data={"file": (io.BytesIO(b"placeholder"), "cancel.mp4")})
            self.assertEqual(response.status_code, 202)
            ids.append(response.json["id"])
        for key in reversed(ids):
            self.assertEqual(client.post(f"/api/jobs/{key}/cancel").status_code, 200)
        for key in ids:
            self.assertEqual(self.wait_job(client, key)["status"], "cancelled")
        manager.queue.join()

    def test_real_ffa_checkpoint(self):
        import torch
        from model import VideoProcessor
        torch.set_num_threads(4)
        processor = VideoProcessor(str(Path(__file__).resolve().parent / "net" / "trained_models" / "its_train.pk"))
        folder = self.root / "ffa"
        folder.mkdir()
        source, target = folder / "input.mp4", folder / "result.mp4"
        subprocess.run([self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                        "-i", "testsrc2=size=64x64:rate=24:duration=0.125", "-c:v", "libx264", str(source)], check=True)
        updates = []
        VideoService(processor).process(source, target, "ffa", "balanced", threading.Event(), lambda **data: updates.append(data))
        metadata = inspect_video(target)
        self.assertFalse(metadata["has_audio"])
        self.assertEqual(updates[-1]["processed_frames"], 3)
        self.assertAlmostEqual(metadata["duration"], .125, delta=.01)

    def test_real_ffa_demo_and_cpu_threads_restored(self):
        import torch
        from model import VideoProcessor
        processor = VideoProcessor(str(Path(__file__).resolve().parent / "net" / "trained_models" / "its_train.pk"))
        folder = self.root / "ffa-demo"
        folder.mkdir()
        source, target = folder / "input.mp4", folder / "result.mp4"
        subprocess.run([self.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                        "-i", "testsrc2=size=160x90:rate=24:duration=1", "-c:v", "libx264", str(source)], check=True)
        threads_before = torch.get_num_threads()
        updates = []
        VideoService(processor).process(source, target, "ffa", "demo", threading.Event(), lambda **data: updates.append(data))
        self.assertEqual(torch.get_num_threads(), threads_before)
        self.assertEqual(updates[-1]["processed_frames"], 6)
        metadata = inspect_video(target)
        self.assertAlmostEqual(metadata["fps"], 6, places=2)
        self.assertAlmostEqual(metadata["duration"], 1, delta=.05)

    def test_cpu_threads_restored_when_model_fails(self):
        import torch
        from types import SimpleNamespace
        class FailingNet(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.anchor = torch.nn.Parameter(torch.zeros(1))
            def forward(self, frame):
                raise RuntimeError("Simulated model failure")
        before = torch.get_num_threads()
        try:
            torch.set_num_threads(3)
            service = VideoService(SimpleNamespace(net=FailingNet()))
            with self.assertRaisesRegex(RuntimeError, "Simulated model failure"):
                service._process_frame(np.zeros((32, 32, 3), dtype=np.uint8), "ffa", threading.Event())
            self.assertEqual(torch.get_num_threads(), 3)
        finally:
            torch.set_num_threads(before)

    def test_real_decoder_encoder_cancellation(self):
        entered = threading.Event()
        class PausingService(VideoService):
            def _process_frame(self, frame, model, cancel):
                entered.set()
                cancel.wait(5)
                if cancel.is_set():
                    raise Cancelled()
                return frame
        folder = self.root / "real-cancel"
        folder.mkdir()
        cancel, errors = threading.Event(), []
        def execute():
            try:
                PausingService(None).process(self.input, folder / "result.mp4", "dcp", "balanced", cancel, lambda **data: None)
            except Exception as exc:
                errors.append(exc)
        worker = threading.Thread(target=execute)
        worker.start()
        self.assertTrue(entered.wait(10), "Decoder did not produce a frame")
        cancel.set()
        worker.join(5)
        self.assertFalse(worker.is_alive(), "Video pipeline did not release its subprocesses")
        self.assertIsInstance(errors[0], Cancelled)

    def test_dcp_black_and_saturated_colours_do_not_wrap(self):
        service = VideoService(None)
        cancel = threading.Event()
        with np.errstate(all="raise"):
            black = service._process_frame(np.zeros((64, 64, 3), dtype=np.uint8), "dcp", cancel)
        self.assertFalse(black.any(), "A black video frame must stay black without division by zero")
        saturated = np.full((64, 64, 3), [255, 64, 128], dtype=np.uint8)
        output = service._process_frame(saturated, "dcp", cancel)
        # For this constant frame the existing atmospheric estimate is 0.75*I;
        # the recovered value is 3.25*I. Bright channels must saturate at 255,
        # while the middle channel remains approximately 64*3.25 = 208.
        self.assertTrue(np.all(output[:, :, 0] == 255))
        self.assertTrue(np.all(output[:, :, 2] == 255))
        self.assertTrue(np.all(np.abs(output[:, :, 1].astype(int) - 208) <= 1))
        self.assertEqual(output.dtype, np.uint8)

    @staticmethod
    def wait_job(client, key):
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            job = client.get(f"/api/jobs/{key}").json
            if job["status"] in ("completed", "failed", "cancelled"):
                return job
            time.sleep(.05)
        raise AssertionError("Job did not finish within 60 seconds")


if __name__ == "__main__":
    unittest.main(verbosity=2)
