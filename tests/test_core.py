import unittest,sqlite3
from core import init,handle,Error,SAMPLE,DEMO_TERMS
class CoreTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:'); self.db.execute('PRAGMA foreign_keys=ON'); init(self.db)
 def tearDown(self): self.db.close()
 def call(self,role,path,data=None):
  with self.db: return handle(self.db,role,path,data or {})
 def contract(self,employee='E1001',**kwargs):
  return {**DEMO_TERMS,'employee_id':employee,'company':'Demo','start':'2027-01-01','salary':3000000,'hours':40,'place':'HQ','duties':'Work','schedule':'Mon-Fri','payday':'25th','holiday':'Sunday','leave':'Policy',**kwargs}
 def test_standard_template(self):
  cid=self.call('hr','contract/generate',self.contract())['id']
  c=next(x for x in self.call('owner','snapshot')['contracts'] if x['id']==cid)
  self.assertIn('표준근로계약서(기간의 정함이 없는 경우)',c['document'])
  self.assertIn('11. 기타',c['document']); self.assertIn('(서명)',c['document'])
  self.assertNotIn('검토 참고',c['document'])
 def test_fixed_template(self):
  cid=self.call('hr','contract/generate',self.contract('E1003',end='2027-12-31'))['id']
  c=next(x for x in self.call('owner','snapshot')['contracts'] if x['id']==cid)
  self.assertIn('기간의 정함이 있는 경우',c['document'])
 def test_schedule_mismatch(self):
  with self.assertRaises(Error): self.call('hr','contract/generate',self.contract(hours=35))
 def test_short_time_blocked(self):
  with self.assertRaises(Error): self.call('hr','contract/generate',self.contract('E1005'))
 def test_missing_party(self):
  with self.assertRaises(Error): self.call('hr','contract/generate',self.contract(representative=''))
 def approved_contract(self):
  cid=self.call('hr','contract/generate',self.contract('E1003',end='2027-12-31'))['id']
  for role,action,status in [('hr','submit','review'),('legal','review','reviewed'),('owner','approve','approved')]:
   self.assertEqual(self.call(role,'contract/transition',{'id':cid,'action':action})['status'],status)
  c=next(x for x in self.call('owner','snapshot')['contracts'] if x['id']==cid)
  return {'id':cid,'document_hash':c['document_hash'],'strokes':[[[20,30],[70,80],[130,40]]],'consent':True}
 def test_contract_flow(self):
  req=self.approved_contract(); cid=req['id']
  with self.assertRaises(Error): self.call('hr','contract/transition',{'id':cid,'action':'issue'})
  self.call('owner','contract/sign',{**req,'side':'employer'})
  self.assertTrue(self.call('employee','contract/sign',{**req,'side':'worker'})['complete'])
  self.assertEqual(self.call('hr','contract/transition',{'id':cid,'action':'issue'})['status'],'issued')
  c=next(x for x in self.call('employee','snapshot')['contracts'] if x['id']==cid)
  self.assertEqual(c['payload']['signatures']['worker']['strokes'],req['strokes'])
 def test_signature_rules(self):
  req=self.approved_contract()
  for role,extra in [('employee',{'side':'employer'}),('owner',{'side':'worker'}),('employee',{'side':'worker'}),('owner',{'side':'employer','consent':False}),('owner',{'side':'employer','strokes':[[[0,0]]]}),('owner',{'side':'employer','document_hash':'wrong'}),('owner',{'side':'employer','strokes':[[[0,0],[999,12]]]})]:
   with self.assertRaises(Error): self.call(role,'contract/sign',{**req,**extra})
  self.call('owner','contract/sign',{**req,'side':'employer'})
  with self.assertRaises(Error): self.call('owner','contract/sign',{**req,'side':'employer'})
  with self.assertRaises(Error): self.call('hr','contract/transition',{'id':req['id'],'action':'issue'})
 def test_signature_other_employee_denied(self):
  c=next(x for x in self.call('owner','snapshot')['contracts'] if x['id']=='DEMO-C2')
  req={'id':c['id'],'document_hash':c['document_hash'],'strokes':[[[10,20],[80,90]]],'consent':True}
  self.call('owner','contract/sign',{**req,'side':'employer'})
  with self.assertRaises(Error) as ctx: self.call('employee','contract/sign',{**req,'side':'worker'})
  self.assertEqual(ctx.exception.status,403)
 def test_demo_selected_employee(self):
  cid=self.call('hr','contract/generate',self.contract('E1001'))['id']
  for action in ('submit','review','approve'): self.call('owner','contract/transition',{'id':cid,'action':action})
  c=next(x for x in self.call('owner','snapshot')['contracts'] if x['id']==cid)
  req={'id':cid,'document_hash':c['document_hash'],'strokes':[[[20,30],[70,80]]],'consent':True}
  self.call('owner','contract/sign',{**req,'side':'employer'})
  with self.assertRaises(Error): self.call('employee','contract/sign',{**req,'side':'worker'})
  with self.db:
   s=handle(self.db,'employee','snapshot',{},'E1001')
   self.assertEqual([e['id'] for e in s['employees']],['E1001'])
   self.assertTrue(handle(self.db,'employee','contract/sign',{**req,'side':'worker'},'E1001')['complete'])
 def test_cannot_skip_review(self):
  cid=self.call('hr','contract/generate',self.contract())['id']
  with self.assertRaises(Error): self.call('owner','contract/transition',{'id':cid,'action':'approve'})
 def test_fixed_term_validation(self):
  with self.assertRaises(Error): self.call('hr','contract/generate',self.contract('E1003'))
 def test_numeric_validation(self):
  with self.assertRaises(Error): self.call('hr','contract/generate',self.contract(hours='NaN'))
 def test_employee_scope(self):
  s=self.call('employee','snapshot'); self.assertEqual([e['id'] for e in s['employees']],['E1003']); self.assertTrue(all(c['status'] in ('approved','issued') for c in s['contracts']))
 def test_role_denied(self):
  with self.assertRaises(Error) as ctx: self.call('employee','contract/generate',self.contract())
  self.assertEqual(ctx.exception.status,403)
 def test_migration_idempotent(self):
  p=self.call('migration','migration/preview',{'csv':SAMPLE}); self.assertEqual(p['ready'],3)
  self.call('migration','migration/commit',{'csv':SAMPLE,'digest':p['digest']})
  p2=self.call('migration','migration/preview',{'csv':SAMPLE}); self.assertEqual(p2['skip'],3)
  self.assertTrue(self.call('migration','migration/commit',{'csv':SAMPLE,'digest':p['digest']})['already'])
 def test_migration_errors_block(self):
  csv=SAMPLE+SAMPLE.splitlines()[1]+'\n'; p=self.call('owner','migration/preview',{'csv':csv}); self.assertEqual(p['errors'],1)
  with self.assertRaises(Error): self.call('owner','migration/commit',{'csv':csv,'digest':p['digest']})
  self.assertEqual(len(self.call('owner','snapshot')['employees']),6)
 def test_migration_changed_hash(self):
  p=self.call('owner','migration/preview',{'csv':SAMPLE})
  with self.assertRaises(Error): self.call('owner','migration/commit',{'csv':SAMPLE.replace('오지민','김지민'),'digest':p['digest']})
 def test_work_scope(self):
  wid=self.call('employee','work/create',{'employee_id':'E1001','kind':'휴가','day':'2027-01-04','detail':'test'})['id']; self.assertEqual(self.call('manager','work/decide',{'id':wid,'decision':'approved'})['status'],'approved')
  other=self.call('hr','work/create',{'employee_id':'E1001','kind':'휴가','day':'2027-01-04','detail':'test'})['id']
  with self.assertRaises(Error): self.call('manager','work/decide',{'id':other,'decision':'approved'})
if __name__=='__main__': unittest.main()
