from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parent
class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  if urlsplit(self.path).path not in ['/','/review_disagreements.html']:self.send_error(404);return
  body=(ROOT/'review_disagreements.html').read_bytes();self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
 def log_message(self,*args):pass
server=HTTPServer(('127.0.0.1',0),Handler)
print(f'http://127.0.0.1:{server.server_port}/review_disagreements.html?qa=1',flush=True)
server.serve_forever()
