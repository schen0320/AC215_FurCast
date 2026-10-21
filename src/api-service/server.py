"""Local MS2 demo: serve the UI and invoke the frozen photo model offline."""
import argparse
import io
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from PIL import Image, UnidentifiedImageError

ROOT = Path(__file__).resolve().parents[2]
MODEL = Path(os.environ.get('PAWPULARITY_MODEL_DIR', ROOT/'results/pawpularity/experiments/baseline_v1'))
LOCK = threading.Lock()
MAX_BYTES = 8*1024*1024

class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, kind='application/json'):
        if isinstance(body, dict):
            body = json.dumps(body, allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/':
            return self.send(200, (ROOT/'src/frontend-app/index.html').read_bytes(), 'text/html; charset=utf-8')
        if self.path in ('/health', '/api/metrics'):
            if not all((MODEL/n).is_file() for n in ('encoder.pt','head.npz','metrics.json')):
                return self.send(503, {'error':'Restore the Pawpularity baseline with DVC before starting the demo.'})
            report = json.loads((MODEL/'metrics.json').read_text())
            return self.send(200, {'status':'ready', 'model':'Frozen EfficientNet-B0 + Ridge',
                'metrics':report['selected_validation'], 'test_evaluated':False,
                'meaning':'Photo/profile engagement, not adoption probability or LOS.'})
        return self.send(404, {'error':'Not found'})

    def do_POST(self):
        if self.path != '/api/assess':
            return self.send(404, {'error':'Not found'})
        if self.headers.get('Content-Type') not in ('image/jpeg','image/png'):
            return self.send(415, {'error':'Choose a JPEG or PNG image.'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            return self.send(400, {'error':'Invalid content length.'})
        if not 0 < size <= MAX_BYTES:
            return self.send(413, {'error':'Maximum image size is 8 MB.'})
        if not LOCK.acquire(blocking=False):
            return self.send(429, {'error':'One assessment is running. Please try again shortly.'})
        try:
            self.connection.settimeout(20)
            body = self.rfile.read(size)
            with Image.open(io.BytesIO(body)) as im:
                if im.format not in ('JPEG','PNG') or im.width*im.height > 20_000_000:
                    return self.send(400, {'error':'Use a JPEG/PNG below 20 megapixels.'})
                im.verify()
            with tempfile.TemporaryDirectory() as tmp:
                photo = Path(tmp)/'input.jpg'; photo.write_bytes(body)
                result = subprocess.run([sys.executable,
                    str(ROOT/'src/model-deploy/pawpularity/predict.py'),
                    '--artifacts',str(MODEL),'--image',str(photo),'--threads','2'],
                    text=True, capture_output=True, timeout=300)
                if result.returncode:
                    return self.send(503, {'error':'Model inference failed. Check the restored model hashes and server logs.'})
                self.send(200, json.loads(result.stdout))
        except (ValueError, OSError, UnidentifiedImageError, Image.DecompressionBombError):
            self.send(400, {'error':'Invalid or unreadable image.'})
        except subprocess.TimeoutExpired:
            self.send(504, {'error':'Assessment timed out.'})
        finally:
            LOCK.release()

if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--host', default='127.0.0.1')
    p.add_argument('--port', type=int, default=8080)
    a = p.parse_args()
    print(f'FurCast demo listening on {a.host}:{a.port}', flush=True)
    ThreadingHTTPServer((a.host,a.port), Handler).serve_forever()
