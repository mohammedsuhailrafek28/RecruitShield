from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
from engine import assess
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != '/': self.send_error(404); return
        data=Path(__file__).with_name('index.html').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        if self.path!='/assess': self.send_error(404); return
        try:
            n=int(self.headers.get('Content-Length',0)); assert 0<n<=200000
            case=json.loads(self.rfile.read(n)); result=assess(case); data=json.dumps(result).encode()
        except (ValueError,TypeError,AttributeError,AssertionError): self.send_error(400); return
        self.send_response(200); self.send_header('Content-Type','application/json'); self.end_headers(); self.wfile.write(data)
if __name__=='__main__':
    print('RecruitShield: http://127.0.0.1:8765'); ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
