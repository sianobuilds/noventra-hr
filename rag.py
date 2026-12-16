"""Local vector retrieval + optional OpenAI embeddings for explicitly synthetic queries.
No internal documents are sent to the external embedding endpoint.
"""
import hashlib, json, math, os, re, urllib.request
from pathlib import Path
DIM=256

def local_vector(text):
    words=re.findall(r'\w+',text.lower()); vec=[0.0]*DIM
    for w in words:
        for t in [w]+[w[i:i+2] for i in range(len(w)-1)]:
            h=int.from_bytes(hashlib.blake2b(t.encode(),digest_size=4).digest(),'big'); vec[h%DIM]+=1
    norm=math.sqrt(sum(x*x for x in vec)) or 1
    return [x/norm for x in vec]

def dot(a,b): return sum(x*y for x,y in zip(a,b))
def vecstr(v): return '['+','.join(format(x,'.8g') for x in v)+']'
def public_corpus(base):
    # Optional curator-reviewed JSON; never silently substitutes generated legal text.
    path=os.getenv('NOVENTRA_LAW_CORPUS')
    if not path: return list(base)
    raw=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(raw,list) or len(raw)>5000: raise ValueError('Invalid law corpus')
    out={x['id']:x for x in base}
    for d in raw:
        if not isinstance(d,dict) or not all(isinstance(d.get(k),str) and d[k].strip() for k in ('id','title','text','source','version')) or not d['id'].startswith('LAW-') or not d['source'].startswith('https://www.law.go.kr/') or len(d['text'])>8000: raise ValueError('Invalid law corpus record')
        out[d['id']]={k:d[k] for k in ('id','title','text','source','version')}|{'keywords':str(d.get('keywords',''))}
    return list(out.values())

def embeddings(texts):
    key=os.getenv('OPENAI_API_KEY'); model=os.getenv('OPENAI_EMBEDDING_MODEL')
    if not key or not model: return None
    req=urllib.request.Request('https://api.openai.com/v1/embeddings',data=json.dumps({'model':model,'input':texts}).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=30) as r: raw=json.load(r)['data']
    raw=sorted(raw,key=lambda x:x['index']); vectors=[x['embedding'] for x in raw]
    if len(vectors)!=len(texts) or len({len(v) for v in vectors})!=1 or any(not v or any(not isinstance(x,(float,int)) or not math.isfinite(x) for x in v) for v in vectors): raise ValueError('Invalid embeddings')
    return [[x/(math.sqrt(sum(y*y for y in v)) or 1) for x in v] for v in vectors]

def search(db,q,docs,request=None):
    request=request or {}; docs=list(docs); mode='local-vector'; query=local_vector(q)
    texts=[d['title']+' '+d['text']+' '+d.get('keywords','') for d in docs]
    vectors=[local_vector(t) for t in texts]
    # PostgreSQL persistent vector cache; current document IDs/content hashes restrict results.
    if getattr(db,'vector_enabled',False) and docs:
        keys=[]
        for d,t,v in zip(docs,texts,vectors):
            k=hashlib.sha256(('local-v1:'+d['id']+':'+t).encode()).hexdigest(); keys.append(k)
            db.execute('INSERT INTO rag_vector (id,embedding) VALUES (?,CAST(? AS vector)) ON CONFLICT (id) DO NOTHING',(k,vecstr(v)))
        marks=','.join('?' for _ in keys)
        rows=db.execute(f'SELECT id,1-(embedding <=> CAST(? AS vector)) AS score FROM rag_vector WHERE id IN ({marks}) ORDER BY score DESC LIMIT 8',(vecstr(query),*keys)).fetchall()
        scores={k:float(s or 0) for k,s in rows}; ranked=[(scores.get(k,0),d) for k,d in zip(keys,docs)]; mode='pgvector-local'
    else: ranked=[(dot(query,v),d) for d,v in zip(docs,vectors)]
    # External semantic retrieval is only allowed for a small public-law-only corpus.
    if docs and len(docs)<=32 and request.get('use_llm') is True and request.get('synthetic_consent') is True and all(d['id'].startswith('LAW-') for d in docs):
        try:
            v=embeddings([q]+texts)
            if v: ranked=[(dot(v[0],x),d) for d,x in zip(docs,v[1:])]; mode='openai-embedding'
        except Exception: mode+='-embedding-fallback'
    return [{**d,'score':round(s,3)} for s,d in sorted(ranked,key=lambda p:-p[0])[:4] if s>0.08],mode
