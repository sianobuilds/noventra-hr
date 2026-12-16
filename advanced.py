"""V10 local ERP extension. Demo identities and sample legal sources only."""
import json, hashlib, re, datetime, time, difflib
from pathlib import Path
from core import Error, rows, one, log, now, uid, snapshot, ROLES
from enterprise import clock
from intelligence import LAW, retrieve, gateway, bounded
SCHEMA10=[
 'CREATE TABLE IF NOT EXISTS workflow_design (id VARCHAR(40) PRIMARY KEY, title VARCHAR(150) NOT NULL, stages TEXT NOT NULL, created VARCHAR(40) NOT NULL)',
 'CREATE TABLE IF NOT EXISTS workflow_case (id VARCHAR(40) PRIMARY KEY, design_id VARCHAR(40) NOT NULL REFERENCES workflow_design(id), title VARCHAR(150) NOT NULL, stages TEXT NOT NULL, step INTEGER NOT NULL, status VARCHAR(20) NOT NULL, history TEXT NOT NULL, created VARCHAR(40) NOT NULL)',
 'CREATE TABLE IF NOT EXISTS migration_batch (id VARCHAR(64) PRIMARY KEY, manifest TEXT NOT NULL, status VARCHAR(20) NOT NULL, created VARCHAR(40) NOT NULL)',
 'CREATE TABLE IF NOT EXISTS ops_event (id VARCHAR(40) PRIMARY KEY, route VARCHAR(100) NOT NULL, duration_ms INTEGER NOT NULL, status INTEGER NOT NULL, created VARCHAR(40) NOT NULL)']
SAMPLE={"employees":[{"legacy_id":"901","name":"서지우","department":"경영지원팀","employment_type":"정규직","email":"jiwoo@example.test"}],"profiles":[{"legacy_id":"901","position":"주임","joined":"2026-12-01","state":"재직","note":"가상 자료"}],"attendance":[{"legacy_id":"901","day":"2026-12-16","start_at":"09:00","end_at":"18:00","break_min":60}]}
TABLES={'employee':('id','name','dept','kind','email','source'),'staff_profile':('employee_id','position','joined','state','note'),'attendance':('id','employee_id','day','start_at','end_at','break_min','minutes')}
STAGES={'hr','legal','manager','finance','owner'}

def init10(db):
 for s in SCHEMA10: db.execute(s)
def dump(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def digest(x): return hashlib.sha256(dump(x).encode()).hexdigest()
def permit(role,allowed):
 if role not in allowed: raise Error('해당 업무 권한이 없습니다.',403)
def strval(x,key,limit=100):
 v=x.get(key)
 if not isinstance(v,str) or not v.strip() or len(v)>limit: raise Error(key+' 항목 확인 필요')
 return v.strip()
def day(x):
 try: return str(datetime.date.fromisoformat(x))
 except (ValueError,TypeError): raise Error('날짜 형식 오류')
def existing(db,t,r):
 keys=TABLES[t]; return one(db,f'SELECT * FROM {t} WHERE {keys[0]}=?',(r[keys[0]],))
def plan(db,d):
 if not isinstance(d,dict) or set(d)-{'employees','profiles','attendance'} or not d: raise Error('employees / profiles / attendance 구조를 확인하세요.')
 manifest=[]; seen=set(); ids=set(); errors=[]
 for kind in ('employees','profiles','attendance'):
  group=d.get(kind,[])
  if not isinstance(group,list) or len(group)>500: raise Error('테이블별 최대 500개 배열 행을 지원합니다.')
  for i,x in enumerate(group,1):
   try:
    if not isinstance(x,dict): raise Error('행은 객체여야 합니다.')
    lid=strval(x,'legacy_id',32)
    if not re.fullmatch(r'[A-Za-z0-9_-]+',lid): raise Error('원본 ID 형식 오류')
    eid='L-'+lid
    if kind=='employees':
     t='employee'; r=dict(zip(TABLES[t],[eid,strval(x,'name'),strval(x,'department'),strval(x,'employment_type',40),strval(x,'email',150),'legacy']))
     if r['kind'] not in ('정규직','계약직','단시간') or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',r['email']): raise Error('고용형태 / 이메일 오류')
    else:
     if eid not in ids and not one(db,'SELECT id FROM employee WHERE id=? AND source=?',(eid,'legacy')): raise Error('원본 직원 외래키 누락')
     if kind=='profiles':
      t='staff_profile'; r=dict(zip(TABLES[t],[eid,strval(x,'position',80),day(x.get('joined')),strval(x,'state',20),str(x.get('note',''))[:2000]]))
      if r['state'] not in ('재직','휴직','퇴직'): raise Error('인사 상태 오류')
     else:
      t='attendance'; dt=day(x.get('day')); start=x.get('start_at'); end=x.get('end_at'); br=x.get('break_min');
      if type(br) is not int or not 0<=br<=720: raise Error('휴게시간 오류')
      mins=clock(end)-clock(start)-br
      if mins<=0: raise Error('근무시간 오류')
      r=dict(zip(TABLES[t],['MA-'+digest([eid,dt])[:24],eid,dt,start,end,br,mins])); old_day=one(db,'SELECT id FROM attendance WHERE employee_id=? AND day=?',(eid,dt))
      if old_day and old_day['id']!=r['id']: raise Error('기존 근태 일자와 중복')
    k=(t,r[TABLES[t][0]])
    if k in seen: raise Error('원본 내부 키 중복')
    seen.add(k); old=existing(db,t,r)
    if old is not None and old!=r: raise Error('기존 데이터와 충돌')
    if kind=='employees': ids.add(eid)
    manifest.append({'table':t,'row':r,'state':'skip' if old else 'ready'})
   except Error as e: errors.append({'table':kind,'line':i,'message':str(e)})
 if not manifest and not errors: raise Error('이전 대상이 없습니다.')
 return {'records':manifest,'errors':errors,'ready':sum(x['state']=='ready' for x in manifest),'skipped':sum(x['state']=='skip' for x in manifest),'digest':digest([d,manifest,errors])}
def rollback(db,batch):
 m=json.loads(batch['manifest']); keys={(x['table'],x['row'][TABLES[x['table']][0]]) for x in m}
 for x in m:
  t,r=x['table'],x['row'];
  if existing(db,t,r)!=r: raise Error('이전 후 수정/삭제된 데이터가 있어 롤백할 수 없습니다.',409)
  if t=='employee':
   for child in ('contract','work_item','payroll','approval','attendance','staff_profile'):
    for childrow in rows(db,f'SELECT * FROM {child} WHERE employee_id=?',(r['id'],)):
     pk=childrow.get('id',childrow.get('employee_id'))
     if (child,pk) not in keys: raise Error('후속 업무 기록이 있어 롤백할 수 없습니다.',409)
 for x in reversed(m):
  t,r=x['table'],x['row']; k=TABLES[t][0]; db.execute(f'DELETE FROM {t} WHERE {k}=?',(r[k],))
 db.execute('UPDATE migration_batch SET status=? WHERE id=?',('rolled_back',batch['id']))
 return len(m)
def design_stages(v):
 if not isinstance(v,list) or not 1<=len(v)<=5 or any(not isinstance(x,str) or x not in STAGES for x in v) or len(set(v))!=len(v) or v[-1]!='owner': raise Error('중복 없는 1~5단계, 마지막 단계는 기업 대표로 설정하세요.')
 return v

def handle10(db,role,path,d,actor):
 action=path.split('/',1)[1]; start=time.monotonic()
 if action=='compare':
  permit(role,{'owner','hr','legal','auditor','employee'}); s=snapshot(db,role,actor); cs={x['id']:x for x in s['contracts']}; a=cs.get(d.get('before')); b=cs.get(d.get('after'))
  if not a or not b or a['id']==b['id'] or a['employee_id']!=b['employee_id']: raise Error('동일 직원의 서로 다른 계약서 2건을 선택하세요.')
  fields=['start','end','kind','salary','wage_unit','hours','place','duties','work_start','work_end','break_start','break_end','work_days','weekly_holiday','bonus','allowances','pay_day','pay_method']
  changes=[{'field':k,'before':a['payload'].get(k,''),'after':b['payload'].get(k,''),'review':k in ('salary','hours','end','wage_unit','work_days','weekly_holiday')} for k in fields if a['payload'].get(k)!=b['payload'].get(k)]
  out={'changes':changes,'diff':list(difflib.unified_diff(a['document'].splitlines(),b['document'].splitlines(),fromfile=a['id'],tofile=b['id'],lineterm='')),'mode':'deterministic','references':retrieve('임금 근로시간 계약기간 휴일',LAW) if changes else []}
 elif action=='knowledge':
  permit(role,{'owner','hr','legal','auditor'}); q=bounded(d,'text',3000); from rag import search,public_corpus; docs=public_corpus(LAW)
  for x in rows(db,'SELECT d.id,d.title,v.version,v.body FROM doc_record d JOIN doc_version v ON d.id=v.doc_id WHERE v.version=(SELECT MAX(v2.version) FROM doc_version v2 WHERE v2.doc_id=d.id)'):
   for i in range(0,len(x['body']),900): docs.append({'id':x['id']+'-v'+str(x['version'])+'-'+str(i//900+1),'title':x['title'],'text':x['body'][i:i+900],'version':'v'+str(x['version']),'source':'내부 문서관리','keywords':''})
  refs,retrieval=search(db,q,docs,d); answer='\n'.join('['+r['id']+'] '+r['text'] for r in refs) or '검색 근거 없음'; mode='local'
  # Internal documents stay on device. LLM is enabled only for sample-law-only retrieval.
  if refs and all(r['id'].startswith('LAW-') for r in refs):
   model,mode=gateway(d,'Answer only from supplied snippets; cite IDs; no legal certification.',{'question':q,'references':refs}); answer=str(model.get('answer',answer))[:6000] if model else answer
  out={'references':refs,'answer':answer,'indexed':len(docs),'mode':mode,'retrieval':retrieval}
 elif action=='workflow-suggest':
  permit(role,{'owner','hr'}); q=bounded(d,'text',3000); stages=['hr','owner'];
  if any(k in q for k in ('급여','지출','정산','예산')): stages=['finance','owner']
  elif any(k in q for k in ('계약','노무','법령')): stages=['hr','legal','owner']
  elif any(k in q for k in ('휴가','근태','복무')): stages=['manager','owner']
  model,mode=gateway(d,'Recommend stages from hr, legal, manager, finance, owner. Unique stages, owner last. JSON {"stages": [...]} only.',{'request':q})
  if model:
   try: stages=design_stages(model.get('stages'))
   except Error: mode='local-invalid-model'
  out={'stages':stages,'mode':mode}
 elif action=='workflow-save':
  permit(role,{'owner'}); title=bounded(d,'title',150); stages=design_stages(d.get('stages')); rid='WF-'+uid(); db.execute('INSERT INTO workflow_design VALUES (?,?,?,?)',(rid,title,dump(stages),now())); out={'id':rid}
 elif action=='workflow-start':
  permit(role,{'owner','hr'}); wf=one(db,'SELECT * FROM workflow_design WHERE id=?',(d.get('id'),));
  if not wf: raise Error('결재 설계가 없습니다.',404)
  rid='WC-'+uid(); db.execute('INSERT INTO workflow_case VALUES (?,?,?,?,?,?,?,?)',(rid,wf['id'],bounded(d,'title',150),wf['stages'],0,'pending','[]',now())); out={'id':rid}
 elif action=='workflow-step':
  c=one(db,'SELECT * FROM workflow_case WHERE id=?',(d.get('id'),));
  if not c or c['status']!='pending': raise Error('처리 가능한 결재가 없습니다.',409)
  stages=json.loads(c['stages']); permit(role,{stages[c['step']]}); decision=d.get('decision')
  if decision not in ('approve','reject'): raise Error('결재 선택 오류')
  history=json.loads(c['history'])+[{'role':role,'decision':decision,'at':now()}]; step=c['step']+(decision=='approve'); status='rejected' if decision=='reject' else 'approved' if step==len(stages) else 'pending'; db.execute('UPDATE workflow_case SET step=?,status=?,history=? WHERE id=?',(step,status,dump(history),c['id'])); out={'status':status}
 elif action in ('migration-preview','migration-commit'):
  permit(role,{'owner','migration'}); p=plan(db,d.get('data'))
  if action.endswith('commit'):
   if p['errors'] or p['digest']!=d.get('digest') or not p['ready']: raise Error('오류 없는 최신 사전검증 및 신규 데이터가 필요합니다.',409)
   manifest=[x for x in p['records'] if x['state']=='ready']; rid=uid();
   for x in manifest:
    t,r=x['table'],x['row']; db.execute(f'INSERT INTO {t} ({",".join(TABLES[t])}) VALUES ({",".join("?" for _ in TABLES[t])})',tuple(r[k] for k in TABLES[t]));
    if existing(db,t,r)!=r: raise Error('이전 정합성 오류',409)
   db.execute('INSERT INTO migration_batch VALUES (?,?,?,?)',(rid,dump(manifest),'committed',now())); p.update({'id':rid,'verified':len(manifest)})
  out=p
 elif action=='migration-rollback':
  permit(role,{'owner','migration'}); b=one(db,'SELECT * FROM migration_batch WHERE id=?',(d.get('id'),));
  if not b or b['status']!='committed': raise Error('롤백 가능한 배치가 없습니다.',409)
  out={'removed':rollback(db,b)}
 elif action=='assistant':
  permit(role,{'owner','hr','legal','manager','finance','employee','auditor'}); q=bounded(d,'text',3000); s=snapshot(db,role,actor); today=datetime.date.today(); exp=[]
  for c in s['contracts']:
   end=c['payload'].get('end');
   if end and 0<=(datetime.date.fromisoformat(end)-today).days<=30: exp.append(c['id'])
  stats={'조회 가능 직원':len(s['employees']),'계약 검토 대기':sum(c['status'] in ('review','reviewed') for c in s['contracts']),'30일 이내 계약 만료':len(exp),'휴가·업무 대기':sum(w['status']=='pending' for w in s['work']),'전자결재 대기':sum(w['status'] in ('pending','reviewed') for w in s['approvals'])};
  if any(k in q for k in ('계약','만료','서명')): target='contracts'
  elif any(k in q for k in ('휴가','근태')): target='work'
  elif '급여' in q: target='payroll'
  elif '결재' in q: target='approvals'
  else: target='home'
  model,mode=gateway(d,'Summarize these counts only; suggest human review; no writes or employment decisions. JSON {"answer":"..."}.',{'question':q,'stats':stats}); out={'stats':stats,'answer':str(model.get('answer',''))[:4000] if model else '\n'.join(f'{k}: {v}건' for k,v in stats.items()),'target':target,'mode':mode}
 elif action=='overview':
  permit(role,set(ROLES)); cases=[]; designs=[]; batches=[]; events=[]
  if role in STAGES:
   designs=rows(db,'SELECT * FROM workflow_design ORDER BY created DESC') if role in ('owner','hr') else []
   for c in rows(db,'SELECT * FROM workflow_case ORDER BY created DESC'):
    c['stages']=json.loads(c['stages']); c['history']=json.loads(c['history']);
    if role in ('owner','hr') or role in c['stages']: cases.append(c)
  for wf in designs: wf['stages']=json.loads(wf['stages'])
  if role in ('owner','migration'): batches=[{k:v for k,v in b.items() if k!='manifest'}|{'count':len(json.loads(b['manifest']))} for b in rows(db,'SELECT * FROM migration_batch ORDER BY created DESC')]
  if role in ('owner','auditor'): events=rows(db,'SELECT * FROM ops_event ORDER BY created DESC LIMIT 100')
  out={'designs':designs,'cases':cases,'batches':batches,'events':events,'sample':SAMPLE if role in ('owner','migration') else {},'templates':[{'title':'기간의 정함이 없는 계약','status':'기존 서식 지원'},{'title':'기간제 근로계약','status':'기존 서식 지원'},{'title':'단시간근로자 전용','status':'별도 서식 검증 필요'}]}
  if role in ('owner','auditor'):
   p=Path(__file__).with_name('quality_report.json'); out['quality']=json.loads(p.read_text()) if p.exists() else {'status':'미검증'}
  return out
 else: raise Error('지원하지 않는 경로',404)
 log(db,role,'advanced/'+action,'처리 완료'); db.execute('INSERT INTO ops_event VALUES (?,?,?,?,?)',(uid(),action,round((time.monotonic()-start)*1000),200,now())); return out
