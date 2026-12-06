"""Checks for the original app.py entry point with all features integrated."""
import io
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import time
import types
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parent
os.chdir(BASE)
import torch
torch.set_num_threads(4)
from app import app, video_processor
from application import configure_application
from video_service import ffmpeg_executable


class IntegratedApplicationTests(unittest.TestCase):
    def test_interface_and_all_presets_available_from_original_app(self):
        client = app.test_client()
        home = client.get('/')
        self.assertEqual(home.status_code, 200)
        self.assertIn(b'AlertVision', home.data)
        home.close()
        health = client.get('/api/health').json
        self.assertTrue(health['video_ready'])
        self.assertEqual(set(health['video_presets']),
                         {'demo', 'fast', 'standard', 'balanced', 'hd', 'original'})
        manager = app.extensions['alertvision']['manager']
        configure_application(app, video_processor)
        self.assertIs(manager, app.extensions['alertvision']['manager'])
        import run_upgrade
        self.assertIs(run_upgrade.app, app)

    def test_actual_ffa_job_via_integrated_api(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'clip.mp4'
            subprocess.run([ffmpeg_executable(), '-hide_banner', '-loglevel', 'error', '-y',
                            '-f', 'lavfi', '-i', 'testsrc2=size=64x64:rate=24:duration=0.5',
                            '-f', 'lavfi', '-i', 'sine=frequency=440:duration=0.5',
                            '-c:v', 'libx264', '-c:a', 'aac', '-shortest', str(source)], check=True)
            client = app.test_client()
            response = client.post('/api/videos', data={
                'model': 'ffa', 'quality': 'demo',
                'file': (io.BytesIO(source.read_bytes()), 'integration-demo.mp4')})
            self.assertEqual(response.status_code, 202, response.json)
            key = response.json['id']
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                job = client.get('/api/jobs/' + key).json
                if job['status'] in ('completed', 'failed', 'cancelled'):
                    break
                time.sleep(.1)
            self.assertEqual(job['status'], 'completed', job)
            self.assertEqual(job['processed_frames'], 3)
            self.assertEqual(job['output_fps'], 6)
            self.assertTrue(job['output_metadata']['has_audio'])
            partial = client.get(job['result_url'], headers={'Range': 'bytes=0-99'})
            self.assertEqual(partial.status_code, 206)
            self.assertEqual(len(partial.data), 100)
            partial.close()

    def test_python_app_entry_uses_integrated_server_on_original_port(self):
        calls = []
        fake_waitress = types.SimpleNamespace(serve=lambda instance, **kwargs: calls.append((instance, kwargs)))
        with patch.dict('sys.modules', {'waitress': fake_waitress}), patch.dict(os.environ):
            os.environ.pop('ALERTVISION_PORT', None)
            runpy.run_path(str(BASE / 'app.py'), run_name='__main__')
        self.assertEqual(len(calls), 1)
        instance, options = calls[0]
        self.assertEqual(options['port'], 8000)
        self.assertIn('alertvision', instance.extensions)
        self.assertEqual(instance.test_client().get('/api/health').status_code, 200)


if __name__ == '__main__':
    unittest.main(verbosity=2)
