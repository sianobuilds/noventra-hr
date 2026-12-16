import sqlite3, unittest, copy
from core import init,handle,Error,DEMO_TERMS,one
from advanced import SAMPLE
class AdvancedTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:'); self.db.execute('PRAGMA foreign_keys=ON'); init(self.db)
 def tearDown(self): self.db.close()
 def call(self,action,d=None,role='owner'): return handle(self.db,role,'advanced/'+action,d or {})
 def test_three_tables_rollback(self):
  p=self.call('migration-preview',{'data':SAMPLE}); self.assertEqual(p['ready'],3); self.assertFalse(p['errors']); r=self.call('migration-commit',{'data':SAMPLE,'digest':p['digest']}); self.assertEqual(r['verified'],3); self.assertEqual(self.call('migration-preview',{'data':SAMPLE})['skipped'],3); self.assertEqual(self.call('migration-rollback',{'id':r['id']})['removed'],3); self.assertIsNone(one(self.db,'SELECT * FROM employee WHERE id=?',('L-901',)))
 def test_migration_stale_and_fk(self):
  p=self.call('migration-preview',{'data':SAMPLE}); d=copy.deepcopy(SAMPLE); d['employees'][0]['name']='변경';
  with self.assertRaises(Error): self.call('migration-commit',{'data':d,'digest':p['digest']})
  d=copy.deepcopy(SAMPLE); d['attendance'][0]['legacy_id']='999'; self.assertTrue(self.call('migration-preview',{'data':d})['errors'])
 def test_rollback_protect_modified(self):
  p=self.call('migration-preview',{'data':SAMPLE}); r=self.call('migration-commit',{'data':SAMPLE,'digest':p['digest']}); self.db.execute("UPDATE employee SET name='변경' WHERE id='L-901'")
  with self.assertRaises(Error): self.call('migration-rollback',{'id':r['id']})
  self.assertIsNotNone(one(self.db,'SELECT * FROM staff_profile WHERE employee_id=?',('L-901',)))
 def test_rollback_protect_dependencies(self):
  p=self.call('migration-preview',{'data':SAMPLE}); r=self.call('migration-commit',{'data':SAMPLE,'digest':p['digest']}); self.db.execute("INSERT INTO work_item VALUES ('W1','L-901','휴가','2027-01-01','가상','pending')")
  with self.assertRaises(Error): self.call('migration-rollback',{'id':r['id']})
 def test_workflow(self):
  stages=self.call('workflow-suggest',{'text':'근로계약 검토'})['stages']; self.assertEqual(stages,['hr','legal','owner']); w=self.call('workflow-save',{'title':'계약 검토','stages':stages}); c=self.call('workflow-start',{'id':w['id'],'title':'신규 업무'});
  with self.assertRaises(Error): self.call('workflow-step',{'id':c['id'],'decision':'approve'},'owner')
  for r in stages: result=self.call('workflow-step',{'id':c['id'],'decision':'approve'},r)
  self.assertEqual(result['status'],'approved'); self.assertEqual(len(self.call('overview')['cases'][0]['history']),3)
 def test_workflow_invalid(self):
  with self.assertRaises(Error): self.call('workflow-save',{'title':'잘못된 단계','stages':['owner','hr']})
  with self.assertRaises(Error): self.call('workflow-save',{'title':'설계','stages':['hr','owner']},'hr')
 def test_knowledge(self):
  handle(self.db,'owner','enterprise/document',{'title':'장비대여 규정','category':'내부규정','body':'장비대여 승인서는 총무팀에서 검토한다.'}); r=self.call('knowledge',{'text':'장비대여 승인서'}); self.assertTrue(any('장비대여' in x['title'] for x in r['references'])); self.assertEqual(r['mode'],'local')
 def test_compare(self):
  a=one(self.db,'SELECT * FROM contract WHERE id=?',('DEMO-C3',)); import json
  f=json.loads(a['payload']); f.update(employee_id='E1003',salary=3500000); b=handle(self.db,'owner','contract/generate',f); r=self.call('compare',{'before':a['id'],'after':b['id']}); self.assertTrue(any(x['field']=='salary' for x in r['changes'])); self.assertTrue(r['diff']);
  with self.assertRaises(Error): self.call('compare',{'before':'DEMO-C1','after':b['id']})
 def test_scope(self):
  r=self.call('assistant',{'text':'계약 현황'},'employee'); self.assertEqual(r['stats']['조회 가능 직원'],1); self.assertEqual(self.call('overview',role='employee')['events'],[])
  with self.assertRaises(Error): self.call('migration-preview',{'data':SAMPLE},'employee')
 def test_reject(self):
  w=self.call('workflow-save',{'title':'업무','stages':['hr','owner']}); c=self.call('workflow-start',{'id':w['id'],'title':'업무'}); self.assertEqual(self.call('workflow-step',{'id':c['id'],'decision':'reject'},'hr')['status'],'rejected')
if __name__=='__main__': unittest.main()
