import sqlite3,unittest
from core import init,handle,Error
class EnterpriseTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:');self.db.execute('PRAGMA foreign_keys=ON');init(self.db);self.db.commit()
 def tearDown(self): self.db.close()
 def call(self,p,d=None,r='owner',actor='E1003'):
  with self.db:return handle(self.db,r,p,d or {},actor)
 def test_profile(self):
  d={'employee_id':'E1001','position':'주임','joined':'2026-12-01','state':'재직','note':'가상'}
  self.call('enterprise/profile',d,'hr');self.call('enterprise/profile',{**d,'state':'휴직'},'hr');self.assertEqual(self.call('snapshot')['profiles'][0]['state'],'휴직');self.assertEqual(self.call('snapshot',r='employee')['profiles'],[])
 def test_attendance(self):
  d={'employee_id':'E1003','day':'2026-12-16','start_at':'09:00','end_at':'18:00','break_min':'60'}
  self.call('enterprise/attendance',d,'manager');self.assertEqual(self.call('snapshot',r='employee')['attendance'][0]['minutes'],480)
  with self.assertRaises(Error):self.call('enterprise/attendance',d)
  with self.assertRaises(Error):self.call('enterprise/attendance',{**d,'employee_id':'E1001'},'manager')
  with self.assertRaises(Error):self.call('enterprise/attendance',{**d,'day':'2026-12-17','break_min':'600'})
 def test_payroll(self):
  d={'employee_id':'E1003','month':'2026-12','base':'3400000','allowance':'200000','deduction':'300000'}
  p=self.call('enterprise/payroll',d,'finance');self.assertEqual(self.call('snapshot')['payroll'][0]['net'],3300000)
  with self.assertRaises(Error):self.call('enterprise/payroll-approve',p,'finance')
  self.call('enterprise/payroll-approve',p);self.assertEqual(self.call('snapshot',r='employee')['payroll'][0]['status'],'approved');self.assertEqual(self.call('snapshot',r='hr')['payroll'],[])
  with self.assertRaises(Error):self.call('enterprise/payroll',d)
 def test_approval(self):
  a=self.call('enterprise/approval',{'title':'업무 기안','body':'가상','employee_id':'E1001'},'employee');self.assertEqual(self.call('snapshot')['approvals'][0]['employee_id'],'E1003')
  with self.assertRaises(Error):self.call('enterprise/approval-step',{**a,'decision':'approve'},'employee')
  self.call('enterprise/approval-step',{**a,'decision':'approve'},'manager');self.assertEqual(self.call('snapshot')['approvals'][0]['status'],'reviewed');self.call('enterprise/approval-step',{**a,'decision':'approve'});self.assertEqual(self.call('snapshot')['approvals'][0]['status'],'approved')
 def test_documents(self):
  d=self.call('enterprise/document',{'title':'업무 지침','category':'내부규정','body':'초판'},'hr');self.call('enterprise/document-version',{**d,'body':'개정판'},'hr');s=self.call('snapshot');self.assertEqual([x['version'] for x in s['versions']],[2,1]);self.assertNotEqual(s['versions'][0]['digest'],s['versions'][1]['digest']);self.assertEqual(self.call('snapshot',r='employee')['versions'],[])
 def test_upgrade_preserves_contracts(self):
  before=self.call('snapshot')['contracts'];init(self.db);self.assertEqual(before,self.call('snapshot')['contracts'])
if __name__=='__main__':unittest.main()
