import csv, io, json, os, re, hashlib, datetime, urllib.request
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation

ROLES = {
 'owner': ('기업 대표', ['employees','contracts','review','approve','issue','leave','migration','audit','roles']),
 'hr': ('인사 관리자', ['employees','contracts','issue','leave','audit']),
 'legal': ('노무 검토자', ['review','audit']),
 'manager': ('부서 관리자', ['leave']),
 'finance': ('재무 담당자', ['audit']),
 'employee': ('근로자', []),
 'migration': ('데이터 이전 담당자', ['migration','audit']),
 'auditor': ('감사 담당자', ['audit']),
 'viewer': ('읽기 전용 사용자', [])}
# Demo identities, intentionally not authentication.
SELF='E1003'; DEPT='개발팀'
SCHEMA = [
 '''CREATE TABLE IF NOT EXISTS employee (id VARCHAR(40) PRIMARY KEY, name VARCHAR(100) NOT NULL, dept VARCHAR(100) NOT NULL, kind VARCHAR(40) NOT NULL, email VARCHAR(150) NOT NULL, source VARCHAR(30) NOT NULL)''',
 '''CREATE TABLE IF NOT EXISTS contract (id VARCHAR(40) PRIMARY KEY, employee_id VARCHAR(40) NOT NULL REFERENCES employee(id), status VARCHAR(30) NOT NULL, payload TEXT NOT NULL, document TEXT NOT NULL, mode VARCHAR(30) NOT NULL, created VARCHAR(30) NOT NULL)''',
 '''CREATE TABLE IF NOT EXISTS work_item (id VARCHAR(40) PRIMARY KEY, employee_id VARCHAR(40) NOT NULL REFERENCES employee(id), kind VARCHAR(30) NOT NULL, day VARCHAR(20) NOT NULL, detail TEXT NOT NULL, status VARCHAR(30) NOT NULL)''',
 '''CREATE TABLE IF NOT EXISTS audit_log (id VARCHAR(40) PRIMARY KEY, actor VARCHAR(30) NOT NULL, action VARCHAR(80) NOT NULL, detail TEXT NOT NULL, created VARCHAR(30) NOT NULL)''',
 '''CREATE TABLE IF NOT EXISTS migration_run (id VARCHAR(64) PRIMARY KEY, total INTEGER NOT NULL, inserted INTEGER NOT NULL, skipped INTEGER NOT NULL, created VARCHAR(30) NOT NULL)''']
SEED=[('E1001','김서현','인사팀','정규직','seohyun@example.test','demo'),('E1002','박지훈','개발팀','정규직','jihoon@example.test','demo'),('E1003','이도윤','개발팀','계약직','doyun@example.test','demo'),('E1004','최유나','재무팀','정규직','yuna@example.test','demo'),('E1005','정민재','영업팀','단시간','minjae@example.test','demo'),('E1006','한소희','운영팀','정규직','sohee@example.test','demo')]
SAMPLE='legacy_id,name,department,employment_type,email\n101,오지민,인사팀,정규직,jimin@example.test\n102,윤태호,개발팀,계약직,taeho@example.test\n103,서하늘,운영팀,단시간,haneul@example.test\n'
class Error(Exception):
 def __init__(self,msg,status=400): super().__init__(msg); self.status=status

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')
def uid(): return __import__('uuid').uuid4().hex[:12].upper()
def j(x): return json.dumps(x,ensure_ascii=False)
def rows(db,sql,args=()):
 c=db.execute(sql,args); return [dict(zip([x[0] for x in c.description],r)) for r in c.fetchall()]
def one(db,sql,args=()): return next(iter(rows(db,sql,args)),None)
def log(db,role,action,detail): db.execute('INSERT INTO audit_log VALUES (?,?,?,?,?)',(uid(),role,action,detail,now()))
def init(db):
 for s in SCHEMA: db.execute(s)
 from enterprise import init6
 init6(db)
 from advanced import init10
 init10(db)
 for e in SEED: db.execute('INSERT INTO employee VALUES (?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING',e)
 if not one(db,'SELECT id FROM contract LIMIT 1'):
  for i,eid,status in [(1,'E1001','review'),(2,'E1002','approved'),(3,'E1003','issued')]:
   e=employee(db,eid); p,doc,mode=generate({**DEMO_TERMS,'company':'노벤 기업(가상)','start':'2026-12-01','end':'2027-11-30' if i==3 else '', 'salary':3400000,'hours':40,'place':'부산 본사','duties':e['dept']+' 업무','schedule':'월~금 09:00~18:00, 휴게 12:00~13:00','payday':'매월 25일 계좌이체','holiday':'주휴일 일요일 등 검토 후 확정','leave':'관계 법령 및 취업규칙에 따름'},e,use_llm=False)
   db.execute('INSERT INTO contract VALUES (?,?,?,?,?,?,?)',('DEMO-C'+str(i),eid,status,j(p),doc,mode,now()))
  db.execute('INSERT INTO work_item VALUES (?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING',('DEMO-W1','E1003','휴가','2027-01-08','개인 일정 (가상)','pending'))
  log(db,'owner','데모 데이터 초기화','직원 6명 / 계약 3건 / 업무 신청 1건')

def require(role,action):
 if action not in ROLES[role][1]: raise Error('이 역할에는 해당 작업 권한이 없습니다.',403)
def valid_date(x):
 try: return datetime.date.fromisoformat(str(x))
 except (ValueError,TypeError): raise Error('날짜 형식을 확인하세요.')
def employee(db,eid):
 e=one(db,'SELECT * FROM employee WHERE id=?',(eid,))
 if not e: raise Error('직원을 찾을 수 없습니다.',404)
 return e

def scoped(role,e,actor_id=SELF):
 return role not in ('employee','manager') or (e['id']==actor_id if role=='employee' else e['dept']==DEPT)
def check_scope(role,e,actor_id=SELF):
 if not scoped(role,e,actor_id): raise Error('해당 직원에 접근할 수 없습니다.',403)

def snapshot(db,role,actor_id=SELF):
 es=[e for e in rows(db,'SELECT * FROM employee ORDER BY id') if scoped(role,e,actor_id)]
 ids={e['id'] for e in es}; contracts=[]
 if role in ('owner','hr','legal','auditor','employee'):
  for c in rows(db,'SELECT * FROM contract ORDER BY created DESC,id'):
   if c['employee_id'] in ids and (role!='employee' or c['status'] in ('approved','issued')):
    c['payload']=json.loads(c['payload']); c['document_hash']=document_hash(c); contracts.append(c)
 works=[w for w in rows(db,'SELECT * FROM work_item ORDER BY day DESC,id') if w['employee_id'] in ids] if role in ('owner','hr','manager','employee','auditor') else []
 # Limit employee PII for read-only, audit, finance and migration roles.
 if role not in ('owner','hr','legal','employee','manager'): es=[{**e,'email':'—'} for e in es]
 if role not in ('owner','hr','migration'): runs=[]
 else: runs=rows(db,'SELECT * FROM migration_run ORDER BY created DESC')
 from enterprise import snapshot6,PERMS
 extra=snapshot6(db,role,ids)
 return {**extra,'role':role,'actor_id':actor_id if role=='employee' else None,'roles':{k:{'name':v[0],'permissions':v[1]+PERMS.get(k,[])} for k,v in ROLES.items()},'employees':es,'contracts':contracts,'work':works,'runs':runs,'audit':rows(db,'SELECT * FROM audit_log ORDER BY created DESC LIMIT 100') if 'audit' in ROLES[role][1] else [],'sample':SAMPLE if 'migration' in ROLES[role][1] else ''}

# Fictitious data for seed records and automated tests, not production defaults.
DEMO_TERMS={'representative':'홍길동 (가상)','company_address':'부산시 가상주소 1','company_phone':'000-0000-0000','worker_address':'가상주소 2','worker_phone':'000-0000-0000','signed_date':'2026-12-16','work_start':'09:00','work_end':'18:00','break_start':'12:00','break_end':'13:00','work_days':'월, 화, 수, 목, 금','weekly_holiday':'일요일','wage_unit':'월','bonus':'없음','allowances':'없음','pay_day':'매월 25일 (휴일이면 전일 지급)','pay_method':'근로자 명의 계좌 입금','insurance':'고용보험, 산재보험, 국민연금, 건강보험'}

def generate(data,e,use_llm=True):
 kind=e['kind']; start=valid_date(data.get('start')); end=data.get('end',''); enddate=valid_date(end) if end else None
 if kind=='단시간': raise Error('단시간근로자는 근로일별 근로시간을 명시하는 전용 서식이 필요합니다. 현재 데모에서는 생성하지 않습니다.')
 if kind=='계약직' and not enddate: raise Error('계약직은 계약 종료일이 필요합니다.')
 if kind=='정규직' and enddate: raise Error('기간의 정함이 없는 계약은 종료일을 입력하지 않습니다.')
 if enddate and enddate<start: raise Error('종료일이 시작일보다 빠릅니다.')
 try:
  salary=int(data.get('salary','')); hours=Decimal(str(data.get('hours','')))
  if not hours.is_finite() or salary<=0 or not 0<hours<=40: raise ValueError()
 except (ValueError,TypeError,InvalidOperation): raise Error('임금은 양의 정수, 주 소정근로시간은 0 초과 40 이하로 입력하세요(데모 범위).')
 names=('company','place','duties','representative','company_address','company_phone','worker_address','worker_phone','work_start','work_end','break_start','break_end','work_days','weekly_holiday','wage_unit','bonus','allowances','pay_day','pay_method','insurance')
 f={k:str(data.get(k,'')).strip() for k in names}
 if any(not v or len(v)>200 or '\n' in v or '\r' in v for v in f.values()): raise Error('표준근로계약서 필수 입력값을 확인하세요. 상여금·수당이 없으면 없음을 입력하세요.')
 signed=valid_date(data.get('signed_date'))
 if f['wage_unit'] not in ('월','일','시간') or f['pay_method'] not in ('근로자 명의 계좌 입금','근로자에게 직접 지급'): raise Error('임금 단위 및 지급방법을 확인하세요.')
 allowed_insurance={'고용보험','산재보험','국민연금','건강보험'}
 insurers={x.strip() for x in f['insurance'].split(',')}
 if insurers!={'없음'} and not insurers<=allowed_insurance: raise Error('사회보험 항목을 확인하세요.')
 try:
  def mins(k):
   t=datetime.time.fromisoformat(f[k]); return t.hour*60+t.minute
  ws,we,bs,be=[mins(k) for k in ('work_start','work_end','break_start','break_end')]
  if not ws<=bs<be<=we: raise ValueError()
  duration=we-ws-(be-bs)
  if duration<=0 or duration>480 or (duration>=480 and be-bs<60) or (duration>=240 and be-bs<30): raise ValueError()
  days=[d.strip() for d in f['work_days'].split(',')]; allowed_days=set('월화수목금토일')
  if not set(days)<=allowed_days or len(set(days))!=len(days) or Decimal(duration*len(days))/60!=hours: raise ValueError()
  if f['weekly_holiday'] not in [d+'요일' for d in allowed_days-set(days)]: raise ValueError()
 except (ValueError,TypeError): raise Error('근무일(월, 화 등), 근무·휴게시간, 주 소정근로시간 및 주휴일이 일치해야 합니다. 주간 고정근무만 지원합니다.')
 payload={**f,'start':str(start),'end':str(enddate) if enddate else '','salary':salary,'hours':str(hours),'kind':kind,'signed_date':str(signed),'template_version':'standard-demo-v2'}
 title='표준근로계약서(기간의 정함이 '+('있는' if enddate else '없는')+' 경우)'
 boxes='   '.join(('☑' if n in insurers else '□')+' '+n for n in ('고용보험','산재보험','국민연금','건강보험'))
 lines=[title,f"{f['company']} (이하 ‘사업주’라 함)과(와) {e['name']} (이하 ‘근로자’라 함)은 다음과 같이 근로계약을 체결한다.",
  f"1. {'근로계약기간' if enddate else '근로 개시일'} : {start} {'부터 '+str(enddate)+'까지' if enddate else '부터'}",
  f"2. 근무 장소 : {f['place']}",f"3. 업무의 내용 : {f['duties']}",
  f"4. 소정근로시간 : {f['work_start']}부터 {f['work_end']}까지 (휴게시간 : {f['break_start']}~{f['break_end']}) / 주 {hours}시간",
  f"5. 근무일/휴일 : 매주 {len(days)}일 ({f['work_days']}) 근무, 주휴일 매주 {f['weekly_holiday']}",
  '6. 임금',f"   - {f['wage_unit']}급 : {salary:,}원",f"   - 상여금 : {f['bonus']}",f"   - 기타급여(제수당 등) : {f['allowances']}",f"   - 임금지급일 : {f['pay_day']}",f"   - 지급방법 : {f['pay_method']}",
  '7. 연차유급휴가','   - 연차유급휴가는 근로기준법에서 정하는 바에 따라 부여함',
  '8. 사회보험 적용여부(해당란에 체크)','   '+boxes,
  '9. 근로계약서 교부','   - 사업주는 근로계약을 체결함과 동시에 계약서 사본을 근로자의 요구와 관계없이 근로자에게 교부함(근로기준법 제17조 이행)',
  '10. 근로계약, 취업규칙 등의 성실한 이행의무','   - 사업주와 근로자는 근로계약, 취업규칙, 단체협약을 지키고 성실하게 이행하여야 함',
  '11. 기타','   - 이 계약에 정함이 없는 사항은 근로기준법령에 의함','',str(signed),'',
  f"(사업주) 사업체명 : {f['company']}    (전화 : {f['company_phone']})",f"          주소 : {f['company_address']}",f"          대표자 : {f['representative']}                  (서명)",
  f"(근로자) 주소 : {f['worker_address']}",f"          연락처 : {f['worker_phone']}",f"          성명 : {e['name']}                  (서명)"]
 mode='template'; key=os.getenv('OPENAI_API_KEY'); model=os.getenv('OPENAI_MODEL')
 payload['review_notes']='임금 구성·보험 적용·휴가 등 실제 법적 적합성은 별도 검토가 필요합니다.'
 if use_llm and key and model:
  prompt='한국 근로계약 검토 시 사람이 확인해야 하는 일반적인 체크포인트를 3개 이내로 작성. 법적 보장이나 구체적인 금액·법조문은 생성하지 말 것. 계약 유형: '+kind
  req=urllib.request.Request('https://api.openai.com/v1/chat/completions',data=j({'model':model,'messages':[{'role':'user','content':prompt}]}).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
  try:
   with urllib.request.urlopen(req,timeout=15) as r: extra=json.load(r)['choices'][0]['message']['content']
   payload['review_notes']+='\n'+str(extra)[:2000]; mode='llm-assisted'
  except Exception: mode='template-fallback'
 return payload,'\n'.join(lines),mode

def preview(db,raw):
 if not isinstance(raw,str) or len(raw)>200000: raise Error('CSV 텍스트는 200KB 이하만 허용합니다.')
 rd=csv.DictReader(io.StringIO(raw.lstrip('\ufeff'))); need=['legacy_id','name','department','employment_type','email']
 if rd.fieldnames!=need: raise Error('CSV 헤더 순서가 일치하지 않습니다: '+','.join(need))
 results=[]; seen=set()
 for i,r in enumerate(rd,2):
  if i>1002: raise Error('데모에서는 최대 1,000행까지 처리합니다.')
  v=[(r.get(k) or '').strip() for k in need]; lid,name,dept,kind,email=v; eid='L-'+lid; reason=''; state='ready'
  if not re.fullmatch(r'[A-Za-z0-9_-]{1,32}',lid) or not name or len(name)>100 or not dept or len(dept)>100 or kind not in ('정규직','계약직','단시간') or len(email)>150 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or None in r: reason='필수값/형식/고용형태 오류'; state='error'
  elif eid in seen: reason='CSV 내부 ID 중복'; state='error'
  else:
   old=one(db,'SELECT * FROM employee WHERE id=?',(eid,))
   if old:
    if (old['name'],old['dept'],old['kind'],old['email'],old['source'])==(name,dept,kind,email,'legacy'): state='skip'; reason='동일 데이터 이미 이전됨'
    else: state='error'; reason='기존 ID와 데이터 불일치'
  seen.add(eid); results.append({'row':i,'id':eid,'name':name,'dept':dept,'kind':kind,'email':email,'state':state,'reason':reason})
 if not results: raise Error('이전할 데이터가 없습니다.')
 return {'total':len(results),'ready':sum(x['state']=='ready' for x in results),'skip':sum(x['state']=='skip' for x in results),'errors':sum(x['state']=='error' for x in results),'digest':hashlib.sha256(raw.encode()).hexdigest(),'rows':results}

def document_hash(c):
 return hashlib.sha256(c['document'].encode('utf-8')).hexdigest()

def signature_strokes(value):
 # Integer coordinates in a fixed 600 x 180 viewBox; never accept raw SVG or HTML.
 if not isinstance(value,list) or not 1<=len(value)<=80: raise Error('서명을 직접 그려주세요.')
 total=0; distance=0
 for stroke in value:
  if not isinstance(stroke,list) or not stroke: raise Error('서명 데이터 형식 오류')
  total+=len(stroke)
  if total>2500: raise Error('서명이 너무 복잡합니다. 다시 작성하세요.')
  for point in stroke:
   if not isinstance(point,list) or len(point)!=2 or any(type(v) is not int for v in point) or not 0<=point[0]<=600 or not 0<=point[1]<=180: raise Error('서명 좌표 오류')
  distance+=sum(abs(a[0]-b[0])+abs(a[1]-b[1]) for a,b in zip(stroke,stroke[1:]))
 if distance<15: raise Error('서명을 직접 그려주세요.')
 return value

def signature_complete(c,payload):
 sig=payload.get('signatures',{}); digest=document_hash(c)
 return all(sig.get(side,{}).get('document_hash')==digest for side in ('employer','worker'))

def handle(db,role,path,data,actor_id=SELF):
 if role not in ROLES: raise Error('지원하지 않는 역할',403)
 if role=='employee': employee(db,actor_id)
 if path=='snapshot': return snapshot(db,role,actor_id)
 if path.startswith('advanced/'):
  from advanced import handle10
  return handle10(db,role,path,data,actor_id)
 if path.startswith('ai/'):
  from intelligence import handle7
  return handle7(db,role,path,data,actor_id)
 if path.startswith('enterprise/'):
  from enterprise import handle6
  return handle6(db,role,path,data,actor_id)
 if path in ('contract/extract','contract/check'):
  require(role,'contracts')
  from erp import extract,contract_check
  return extract(data.get('text')) if path.endswith('extract') else contract_check(db,data)
 if path in ('migration/sql-preview','migration/sql-commit'):
  require(role,'migration')
  from erp import parse_sql
  raw=data.get('sql'); mapping=data.get('mapping'); converted,schemas=parse_sql(raw,mapping)
  digest=hashlib.sha256(j([raw,sorted(mapping.items())]).encode()).hexdigest()
  p=preview(db,converted)
  if path.endswith('preview'): return {**p,'source_digest':digest,'schemas':schemas}
  if digest!=data.get('source_digest'): raise Error('SQL 또는 매핑 변경 후 다시 검증하세요.',409)
  result=handle(db,role,'migration/commit',{'csv':converted,'digest':p['digest']},actor_id)
  return {**result,'source_digest':digest,'schemas':schemas}
 if path=='employee/create':
  require(role,'employees'); name=str(data.get('name','')).strip(); dept=str(data.get('dept','')).strip(); kind=data.get('kind'); email=str(data.get('email','')).strip()
  if not name or len(name)>100 or not dept or len(dept)>100 or kind not in ('정규직','계약직','단시간') or len(email)>150 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email): raise Error('직원 정보를 확인하세요.')
  eid='E-'+uid(); db.execute('INSERT INTO employee VALUES (?,?,?,?,?,?)',(eid,name,dept,kind,email,'manual')); log(db,role,'직원 등록',eid); return {'id':eid}
 if path=='contract/generate':
  require(role,'contracts'); e=employee(db,data.get('employee_id')); payload,doc,mode=generate(data,e); cid='C-'+uid(); db.execute('INSERT INTO contract VALUES (?,?,?,?,?,?,?)',(cid,e['id'],'draft',j(payload),doc,mode,now())); log(db,role,'계약 초안 생성',cid+' / '+mode); return {'id':cid,'mode':mode}
 if path=='contract/sign':
  side=data.get('side')
  if (side=='employer' and role!='owner') or (side=='worker' and role!='employee') or side not in ('employer','worker'): raise Error('해당 서명 권한이 없습니다.',403)
  c=one(db,'SELECT * FROM contract WHERE id=?',(data.get('id'),))
  if not c: raise Error('계약서를 찾을 수 없습니다.',404)
  if side=='worker' and c['employee_id']!=actor_id: raise Error('본인 계약만 서명할 수 있습니다.',403)
  payload=json.loads(c['payload'])
  if c['status']!='approved' or not payload.get('template_version'): raise Error('승인 완료된 표준 계약서만 서명할 수 있습니다.',409)
  digest=document_hash(c)
  if data.get('document_hash')!=digest: raise Error('문서가 변경되었습니다. 다시 확인하세요.',409)
  signatures=payload.setdefault('signatures',{})
  if side in signatures: raise Error('이미 서명한 계약서는 다시 서명할 수 없습니다.',409)
  if side=='worker' and signatures.get('employer',{}).get('document_hash')!=digest: raise Error('사업주 서명이 먼저 필요합니다.',409)
  if data.get('consent') is not True: raise Error('계약 내용 확인 및 서명 동의가 필요합니다.')
  strokes=signature_strokes(data.get('strokes'))
  signatures[side]={'strokes':strokes,'document_hash':digest,'signed_at':now(),'actor':role,'employee_id':c['employee_id'] if side=='worker' else None,'consent':True}
  db.execute('UPDATE contract SET payload=? WHERE id=?',(j(payload),c['id']))
  log(db,role,'전자서명(모의) 등록',c['id']+' / '+side+' / '+digest[:12]); return {'side':side,'signed_at':signatures[side]['signed_at'],'complete':signature_complete(c,payload)}
 if path=='contract/transition':
  c=one(db,'SELECT * FROM contract WHERE id=?',(data.get('id'),));
  if not c: raise Error('계약서를 찾을 수 없습니다.',404)
  action=data.get('action'); transitions={'submit':('draft','review','contracts'),'review':('review','reviewed','review'),'approve':('reviewed','approved','approve'),'issue':('approved','issued','issue'),'return':('review','draft','review')}
  if action not in transitions: raise Error('알 수 없는 작업')
  src,dst,perm=transitions[action]; require(role,perm)
  if c['status']!=src: raise Error('현재 상태에서 수행할 수 없습니다.',409)
  if action=='issue' and not signature_complete(c,json.loads(c['payload'])): raise Error('사업주와 근로자 양측 서명이 완료되어야 교부할 수 있습니다.',409)
  cur=db.execute('UPDATE contract SET status=? WHERE id=? AND status=?',(dst,c['id'],src))
  if cur.rowcount!=1: raise Error('상태가 변경되었습니다. 다시 조회하세요.',409)
  log(db,role,'계약 상태 변경',c['id']+' '+src+' → '+dst); return {'status':dst}
 if path=='work/create':
  if role not in ('employee','owner','hr','manager'): raise Error('신청 권한 없음',403)
  eid=actor_id if role=='employee' else data.get('employee_id'); e=employee(db,eid); check_scope(role,e,actor_id); kind=data.get('kind'); day=valid_date(data.get('day')); detail=str(data.get('detail','')).strip()
  if kind not in ('휴가','근태 정정') or not detail or len(detail)>500: raise Error('유형과 사유를 입력하세요.')
  wid='W-'+uid(); db.execute('INSERT INTO work_item VALUES (?,?,?,?,?,?)',(wid,eid,kind,str(day),detail,'pending')); log(db,role,'업무 신청',wid); return {'id':wid}
 if path=='work/decide':
  require(role,'leave'); w=one(db,'SELECT * FROM work_item WHERE id=?',(data.get('id'),));
  if not w: raise Error('신청을 찾을 수 없습니다.',404)
  check_scope(role,employee(db,w['employee_id'])); decision=data.get('decision')
  if w['status']!='pending' or decision not in ('approved','rejected'): raise Error('처리 가능한 상태가 아닙니다.',409)
  cur=db.execute('UPDATE work_item SET status=? WHERE id=? AND status=?',(decision,w['id'],'pending'))
  if cur.rowcount!=1: raise Error('이미 처리되었습니다.',409)
  log(db,role,'업무 승인 처리',w['id']+' '+decision); return {'status':decision}
 if path in ('migration/preview','migration/commit'):
  require(role,'migration'); p=preview(db,data.get('csv',''))
  if path.endswith('preview'): return p
  if p['digest']!=data.get('digest'): raise Error('CSV 변경 후 다시 검증하세요.',409)
  if p['errors']: raise Error('오류를 모두 해결한 후 이전하세요.',409)
  if one(db,'SELECT * FROM migration_run WHERE id=?',(p['digest'],)): return {**p,'already':True}
  for r in p['rows']:
   if r['state']=='ready': db.execute('INSERT INTO employee VALUES (?,?,?,?,?,?)',(r['id'],r['name'],r['dept'],r['kind'],r['email'],'legacy'))
  for r in p['rows']:
   actual=employee(db,r['id']); expected=(r['name'],r['dept'],r['kind'],r['email'],'legacy')
   if tuple(actual[k] for k in ('name','dept','kind','email','source'))!=expected: raise Error('이전 후 정합성 검증 실패',409)
  db.execute('INSERT INTO migration_run VALUES (?,?,?,?,?)',(p['digest'],p['total'],p['ready'],p['skip'],now())); log(db,role,'데이터 이전 완료',f"{p['total']}건 검증 / 신규 {p['ready']}건"); return {**p,'committed':True}
 raise Error('지원하지 않는 경로',404)
