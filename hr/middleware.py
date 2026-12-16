import base64, binascii, hmac, os
from django.http import HttpResponse, JsonResponse
from urllib.parse import urlsplit

class DemoAccessMiddleware:
    """Optional shared access gate, not per-user identity or production authentication."""
    def __init__(self,get_response): self.get_response=get_response
    def __call__(self,request):
        if request.path=='/health': return self.get_response(request)
        user=os.getenv('DEMO_ACCESS_USER',''); password=os.getenv('DEMO_ACCESS_PASSWORD','')
        if os.getenv('DEPLOYMENT')=='aws' and (not user or len(password)<16): return HttpResponse('Demo access not configured',status=503)
        if user or password:
            ok=False
            try:
                scheme,token=request.headers.get('Authorization','').split(' ',1)
                actual=base64.b64decode(token,validate=True).decode('utf-8')
                ok=scheme.lower()=='basic' and hmac.compare_digest(actual.encode(),(user+':'+password).encode())
            except (ValueError,UnicodeError,binascii.Error): pass
            if not ok:
                r=HttpResponse('Demo access required',status=401); r['WWW-Authenticate']='Basic realm="NOVENTRA demonstration", charset="UTF-8"'; return r
        if request.method=='POST':
            origin=request.headers.get('Origin')
            if origin and urlsplit(origin).netloc!=request.get_host(): return JsonResponse({'error':'Cross-origin request denied'},status=403)
        r=self.get_response(request); r['Cache-Control']='no-store'; r['X-Content-Type-Options']='nosniff'; r['Referrer-Policy']='no-referrer'; return r
