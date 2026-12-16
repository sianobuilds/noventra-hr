import json,os,urllib.request
base=os.getenv('BASE_URL','http://127.0.0.1:8080')
req=urllib.request.Request(base+'/api/ai/legal',data=json.dumps({'text':'근로계약서 임금 교부'}).encode(),headers={'Content-Type':'application/json','X-Demo-Role':'owner'})
with urllib.request.urlopen(req,timeout=30) as r: out=json.load(r)
assert out['retrieval']=='pgvector-local',out
assert any(x['id']=='LAW-17' for x in out['references']),out
print('PostgreSQL pgvector retrieval passed')
