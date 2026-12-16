import sqlite3,unittest
from core import init,handle,Error,DEMO_TERMS
from erp import SQL_SAMPLE,DEFAULT_MAP,parse_sql,extract
class ERPTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:'); self.db.execute('PRAGMA foreign_keys=ON'); init(self.db); self.db.commit()
 def tearDown(self): self.db.close()
 def call(self,path,data,role='owner'):
  with self.db: return handle(self.db,role,path,data)
 def test_sql_preview_commit(self):
  req={'sql':SQL_SAMPLE,'mapping':DEFAULT_MAP}; p=self.call('migration/sql-preview',req)
  self.assertEqual((p['ready'],p['errors']), (3,0)); self.assertEqual(p['schemas']['legacy_staff']['rows'],3)
  r=self.call('migration/sql-commit',{**req,'source_digest':p['source_digest']}); self.assertTrue(r['committed']); self.assertEqual(self.call('migration/sql-preview',req)['skip'],3)
 def test_sql_no_execution(self):
  with self.assertRaises(Error): self.call('migration/sql-preview',{'sql':SQL_SAMPLE+'\nDROP TABLE employee;','mapping':DEFAULT_MAP})
  self.assertEqual(self.db.execute('SELECT count(*) FROM employee').fetchone()[0],6)
 def test_sql_stale(self):
  req={'sql':SQL_SAMPLE,'mapping':DEFAULT_MAP}; p=self.call('migration/sql-preview',req)
  with self.assertRaises(Error): self.call('migration/sql-commit',{**req,'sql':SQL_SAMPLE+'\n','source_digest':p['source_digest']})
 def test_sql_permissions(self):
  with self.assertRaises(Error): self.call('migration/sql-preview',{'sql':SQL_SAMPLE,'mapping':DEFAULT_MAP},'employee')
 def test_extract(self):
  r=self.call('contract/extract',{'text':'개시일: 2027-01-01\n월급 340만원, 주 40시간\n근무 09:00~18:00, 휴게 12:00~13:00\n근무장소: 부산 본사; 업무내용: 경영지원'})
  self.assertEqual(r['fields']['salary'],'3400000'); self.assertEqual(r['fields']['hours'],'40'); self.assertEqual(r['fields']['duties'],'경영지원'); self.assertTrue(r['references'])
 def test_contract_check(self):
  d={**DEMO_TERMS,'employee_id':'E1001','company':'가상','start':'2027-01-01','salary':3400000,'hours':40,'place':'HQ','duties':'Work'}
  self.assertTrue(self.call('contract/check',d)['valid']); self.assertFalse(self.call('contract/check',{**d,'hours':35})['valid'])
if __name__=='__main__': unittest.main()
