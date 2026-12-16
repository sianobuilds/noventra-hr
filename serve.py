import json, sqlite3, os, mimetypes
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from core import init,handle,Error
ROOT=Path(__file__).parent
DB=os.getenv('DEMO_DB',str(ROOT/'demo.sqlite3'))
def connect():
 c=sqlite3.connect(DB,timeout=15); c.execute('PRAGMA foreign_keys=ON'); return c
with connect() as c: init(c)
class Handler(BaseHTTPRequestHandler):
 def send_json(self,data,status=200):
  b=json.dumps(data,ensure_ascii=False).encode(); self.send_response(status); self.send_header('Content-Type','application/json; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
 def api(self,data):
  try:
   with connect() as c:
    c.execute('BEGIN IMMEDIATE'); out=handle(c,self.headers.get('X-Demo-Role','owner'),self.path.removeprefix('/api/'),data,self.headers.get('X-Demo-Employee','E1003'))
   self.send_json(out)
  except Error as e: self.send_json({'error':str(e)},e.status)
  except Exception as e: self.log_error('%s',e); self.send_json({'error':'서버 처리 오류'},500)
 def do_GET(self):
  if self.path=='/health': return self.send_json({'status':'ok'})
  if self.path=='/api/snapshot': return self.api({})
  p={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}.get(self.path.split('?')[0]);
  if not p: self.send_error(404); return
  b=(ROOT/'web'/p).read_bytes(); self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(p)[0]+'; charset=utf-8'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
 def do_POST(self):
  if not self.path.startswith('/api/'): self.send_error(404); return
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<=6000000: raise ValueError()
   data=json.loads(self.rfile.read(n)); assert isinstance(data,dict)
  except Exception: return self.send_json({'error':'잘못된 요청'},400)
  self.api(data)
if __name__=='__main__':
 port=int(os.getenv('PORT','8080')); print(f'NOVENTRA HR http://127.0.0.1:{port}',flush=True); ThreadingHTTPServer(('127.0.0.1',port),Handler).serve_forever()
