import unittest,sqlite3,math
from unittest.mock import patch
from rag import search,local_vector
from intelligence import LAW
class RagTest(unittest.TestCase):
 def test_unit_vector(self): self.assertAlmostEqual(sum(v*v for v in local_vector('근로계약 임금')),1)
 def test_search(self):
  refs,mode=search(sqlite3.connect(':memory:'),'근로계약서 임금 교부',LAW); self.assertEqual(mode,'local-vector'); self.assertIn('LAW-17',[x['id'] for x in refs])
 def test_private(self):
  with patch('rag.embeddings') as f:
   search(None,'장비 대여',LAW+[{'id':'DOC-1','title':'장비','text':'대여'}],{'use_llm':True,'synthetic_consent':True}); f.assert_not_called()
 def test_optin(self):
  with patch('rag.embeddings') as f:
   search(None,'근로계약',LAW,{'use_llm':True}); f.assert_not_called()
 def test_semantic(self):
  with patch('rag.embeddings',return_value=[[1,0],[1,0],[0,1],[0,1]]):
   refs,mode=search(None,'근로계약',LAW,{'use_llm':True,'synthetic_consent':True}); self.assertEqual(mode,'openai-embedding'); self.assertEqual(refs[0]['id'],'LAW-17')
