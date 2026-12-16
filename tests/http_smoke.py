import json,os,urllib.request,urllib.error,unittest
from core import DEMO_TERMS
BASE=os.getenv('BASE_URL','http://127.0.0.1:8080')
def call(path,role='owner',body=None):
 r=urllib.request.Request(BASE+'/api/'+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json','X-Demo-Role':role})
 try:
  with urllib.request.urlopen(r) as res: return res.status,json.load(res)
 except urllib.error.HTTPError as e: return e.code,json.load(e)
class HTTPTest(unittest.TestCase):
 def test_full_flow(self):
  self.assertEqual(urllib.request.urlopen(BASE).status,200)
  st,s=call('snapshot'); self.assertEqual(st,200); self.assertEqual(len(s['roles']),9)
  self.assertEqual(call('snapshot','employee')[1]['employees'][0]['id'],'E1003')
  form={**DEMO_TERMS,'employee_id':'E1003','end':'2027-12-31','company':'Sample','start':'2027-01-01','salary':3200000,'hours':40,'place':'HQ','duties':'Work','schedule':'Mon-Fri','payday':'25th','holiday':'Sunday','leave':'Policy'}
  self.assertEqual(call('contract/generate','employee',form)[0],403)
  st,out=call('contract/generate','hr',form); self.assertEqual(st,200); cid=out['id']
  for role,a,s in [('hr','submit','review'),('legal','review','reviewed'),('owner','approve','approved')]: self.assertEqual(call('contract/transition',role,{'id':cid,'action':a}),(200,{'status':s}))
  c=next(c for c in call('snapshot')[1]['contracts'] if c['id']==cid)
  req={'id':cid,'document_hash':c['document_hash'],'strokes':[[[20,30],[70,80],[130,40]]],'consent':True}
  self.assertEqual(call('contract/transition','hr',{'id':cid,'action':'issue'})[0],409)
  self.assertEqual(call('contract/sign','owner',{**req,'side':'employer'})[0],200)
  self.assertTrue(call('contract/sign','employee',{**req,'side':'worker'})[1]['complete'])
  self.assertEqual(call('contract/transition','hr',{'id':cid,'action':'issue'}),(200,{'status':'issued'}))
  raw=call('snapshot','migration')[1]['sample']; st,p=call('migration/preview','migration',{'csv':raw}); self.assertEqual(st,200); self.assertEqual(p['errors'],0)
  self.assertEqual(call('migration/commit','migration',{'csv':raw,'digest':p['digest']})[0],200)
  self.assertEqual(call('migration/preview','migration',{'csv':raw})[1]['skip'],3)
  self.assertEqual(len(call('snapshot','owner')[1]['employees']),9)
  st,w=call('work/create','employee',{'kind':'휴가','day':'2027-01-06','detail':'test'}); self.assertEqual(st,200)
  self.assertEqual(call('work/decide','manager',{'id':w['id'],'decision':'approved'}),(200,{'status':'approved'}))
if __name__=='__main__': unittest.main(verbosity=2)
