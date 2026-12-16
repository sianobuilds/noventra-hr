import sqlite3, unittest, os, base64
from unittest.mock import patch
from core import init,handle,Error
from erp import SQL_SAMPLE
from intelligence import retrieve, LAW, clean_fields
class IntelligenceTests(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:'); init(self.db); self.db.commit()
 def tearDown(self): self.db.close()
 def call(self,task,data=None,role='owner'):
  with self.db: return handle(self.db,role,'ai/'+task,data or {})
 def test_contract(self):
  r=self.call('contract',{'text':'개시일: 2027-01-01\n월급 340만원, 주 40시간'}); self.assertEqual(r['fields']['salary'],'3400000'); self.assertTrue(r['references']); self.assertEqual(r['mode'],'local')
 def test_mapping(self):
  r=self.call('mapping',{'schema':SQL_SAMPLE},'migration'); self.assertEqual(r['mapping']['name'],'full_name'); self.assertFalse(r['missing']); self.assertEqual(self.db.execute('select count(*) from employee').fetchone()[0],6)
 def test_mapping_bad(self):
  with self.assertRaises(Error): self.call('mapping',{'schema':'abc,abc'})
 def test_law(self):
  r=self.call('legal',{'text':'근로계약서 서면 교부 임금'},'legal'); self.assertIn('LAW-17',r['answer']); self.assertTrue(all(x['source'].startswith('https://www.law.go.kr/') for x in r['references']))
 def test_no_results(self): self.assertFalse(self.call('legal',{'text':'zzzzzz'})['references'])
 def test_document_text(self): self.assertEqual(self.call('document',{'text':'가상 문서\n월급 320만원'})['fields']['salary'],'3200000')
 def test_document_reject(self):
  with self.assertRaises(Error): self.call('document',{'file':base64.b64encode(b'not an image').decode()})
 def test_workflow(self):
  r=self.call('workflow',{'text':'휴가 신청'},'employee'); self.assertEqual(r['category'],'복무관리'); self.assertEqual(self.db.execute('select count(*) from approval').fetchone()[0],0)
 def test_analytics_scope(self):
  r=self.call('analytics',{},'manager'); self.assertEqual(r['stats']['인력'],2); self.assertEqual(set(r['departments']),{'개발팀'}); self.assertEqual(r['stats']['급여 기록'],0)
 def test_permissions(self):
  for task in ['mapping','analytics','contract','legal','document']:
   with self.assertRaises(Error) as e: self.call(task,{},'employee')
   self.assertEqual(e.exception.status,403)
 def test_consent(self):
  with self.assertRaises(Error): self.call('contract',{'text':'월급 300만원','use_llm':True})
  with patch.dict(os.environ,{'OPENAI_API_KEY':'','OPENAI_MODEL':''}): self.assertEqual(self.call('contract',{'text':'월급 300만원','use_llm':True,'synthetic_consent':True})['mode'],'local-no-key')
 def test_llm_validated(self):
  with patch('intelligence.gateway',return_value=({'fields':{'salary':999,'start':'bad','work_start':'25:00','duties':'시설관리','extra':'no'}},'llm')):
   r=self.call('contract',{'text':'월급 300만원'}); self.assertEqual(r['fields'],{'salary':'3000000','wage_unit':'월','duties':'시설관리'})
 def test_audit_no_content(self):
  self.call('workflow',{'text':'비밀 가상 텍스트 휴가'}); r=self.db.execute("select detail from audit_log where action='ai/workflow'").fetchone(); self.assertNotIn('비밀',r[0])
if __name__=='__main__': unittest.main()
