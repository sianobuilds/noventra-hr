"""Live opt-in smoke test; no real employee data or secret output."""
import os,sys
from intelligence import gateway
from rag import embeddings
if not os.getenv('OPENAI_API_KEY') or not os.getenv('OPENAI_MODEL'):
    raise SystemExit('Set OPENAI_API_KEY and OPENAI_MODEL in the terminal first.')
result,mode=gateway({'use_llm':True,'synthetic_consent':True},'Return JSON {"ok":true}.',{'test':'synthetic NOVENTRA smoke test'})
print('Chat completion:',mode)
if mode!='llm' or result.get('ok') is not True: sys.exit(1)
if os.getenv('OPENAI_EMBEDDING_MODEL'):
    result=embeddings(['가상 근로계약 시연'])
    print('Embedding:',len(result[0]),'dimensions')
else: print('Embedding API: not configured')
