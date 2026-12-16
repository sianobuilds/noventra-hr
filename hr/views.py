import json,mimetypes,os,logging
from pathlib import Path
from django.db import connection,transaction
from django.http import JsonResponse,HttpResponse
from core import handle,Error
ROOT=Path(__file__).resolve().parent.parent/'web'
class Adapter:
 def __init__(self,cursor): self.cursor=cursor; self.vector_enabled=connection.vendor=='postgresql'
 def execute(self,sql,args=()): self.cursor.execute(sql.replace('?','%s'),args); return self.cursor
def asset(request,name): return HttpResponse((ROOT/name).read_bytes(),content_type=mimetypes.guess_type(name)[0])
def index(request): return asset(request,'index.html')
def health(request):
 with connection.cursor() as c: c.execute('SELECT 1')
 return JsonResponse({'status':'ok'})
def api(request,action):
 if os.getenv('ENABLE_DEMO_API','1')!='1': return JsonResponse({'error':'Demo API disabled'},status=403)
 if request.method!=('GET' if action=='snapshot' else 'POST'): return JsonResponse({'error':'Method not allowed'},status=405)
 try:
  if int(request.META.get('CONTENT_LENGTH') or 0)>6000000: return JsonResponse({'error':'Request too large'},status=413)
  if request.method=='POST' and request.content_type!='application/json': return JsonResponse({'error':'JSON required'},status=415)
  data=json.loads(request.body) if request.method=='POST' else {}
  if not isinstance(data,dict): raise ValueError()
  with transaction.atomic(), connection.cursor() as c:
   if connection.vendor=='postgresql': c.execute('SELECT pg_advisory_xact_lock(819246)')
   out=handle(Adapter(c),request.headers.get('X-Demo-Role','owner'),action,data,request.headers.get('X-Demo-Employee','E1003'))
  return JsonResponse(out,json_dumps_params={'ensure_ascii':False})
 except Error as e: return JsonResponse({'error':str(e)},status=e.status)
 except (ValueError,TypeError): return JsonResponse({'error':'Invalid JSON'},status=400)
 except Exception:
  logging.getLogger(__name__).exception('ERP API failed: %s',action)
  return JsonResponse({'error':'ERP 서버 처리 실패. 서버 로그를 확인하세요.'},status=500)

