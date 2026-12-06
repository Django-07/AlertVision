"""Compare integrated photo output with original source saved from the ZIP."""
import io
import os
from pathlib import Path
import unittest

BASE = Path(__file__).resolve().parent
os.chdir(BASE)
import cv2
import torch
torch.set_num_threads(4)


class PhotoPreservationTests(unittest.TestCase):
    def test_both_models_return_identical_images(self):
        original_path = BASE.parent / 'docs/history/app-original.py.txt'
        namespace = {'__name__': 'original_alertvision', '__file__': str(original_path)}
        exec(compile(original_path.read_text(encoding='utf-8'), str(original_path), 'exec'), namespace)
        original = namespace['app'].test_client()
        from app import app
        integrated = app.test_client()
        image = cv2.resize(cv2.imread(str(BASE / 'net/test_imgs/0.jpg')), (96, 64))
        ok, encoded = cv2.imencode('.png', image)
        self.assertTrue(ok)
        for model in ('dcp', 'ffa'):
            results = []
            for client in (original, integrated):
                response = client.post('/dehaze', data={
                    'type': 'image', 'model': model,
                    'file': (io.BytesIO(encoded.tobytes()), 'regression_' + model + '.png')})
                self.assertTrue(response.content_type.startswith('image/'), response.data[:200])
                results.append(response.data)
                response.close()
            self.assertEqual(results[0], results[1], model + ' photo output changed')


if __name__ == '__main__':
    unittest.main(verbosity=2)
