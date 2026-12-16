"""One command, isolated temporary database, no changes to user's stored records."""
import json,os,socket,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as temp:
    env=os.environ.copy(); env['PYTHONPATH']=str(ROOT); env['DEMO_DB']=str(Path(temp)/'verify.sqlite3'); env.pop('OPENAI_API_KEY',None); env.pop('OPENAI_MODEL',None); env.pop('OPENAI_EMBEDDING_MODEL',None)
    env['NO_PROXY']='127.0.0.1,localhost'; env['no_proxy']=env['NO_PROXY']
    subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_*.py','-q'],cwd=ROOT,env=env,check=True)
    with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    env['PORT']=str(port); base=env['BASE_URL']=f'http://127.0.0.1:{port}'
    with open(Path(temp)/'server.log','w+') as log:
        proc=subprocess.Popen([sys.executable,'serve.py'],cwd=ROOT,env=env,stdout=log,stderr=log)
        try:
            for _ in range(40):
                try:
                    with urllib.request.urlopen(base+'/health',timeout=1) as r: assert r.status==200
                    break
                except OSError: time.sleep(.25)
            else: raise RuntimeError('Server unavailable')
            subprocess.run([sys.executable,'tests/http_smoke.py'],cwd=ROOT,env=env,check=True)
            def post(path,data):
                req=urllib.request.Request(base+'/api/'+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','X-Demo-Role':'owner'})
                with urllib.request.urlopen(req,timeout=20) as r: return json.load(r)
            result=post('ai/legal',{'text':'근로계약서 임금 교부'}); assert result['retrieval']=='local-vector' and any(x['id']=='LAW-17' for x in result['references'])
            result=post('advanced/knowledge',{'text':'근로계약 임금 휴일'}); assert result['references'] and result['retrieval']=='local-vector'
            print('Local vector HTTP checks passed')
        finally:
            proc.terminate(); proc.wait(timeout=5)
print('All isolated local checks passed; existing database untouched.')
