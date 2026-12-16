"""V6 demo modules. All records are local synthetic data; payroll is illustrative."""
import re, datetime, hashlib
from decimal import Decimal
from core import Error, rows, one, log, now, uid, employee, check_scope, scoped, valid_date

SCHEMA6=[
 'CREATE TABLE IF NOT EXISTS staff_profile (employee_id VARCHAR(40) PRIMARY KEY REFERENCES employee(id), position VARCHAR(80) NOT NULL, joined VARCHAR(20) NOT NULL, state VARCHAR(20) NOT NULL, note TEXT NOT NULL)',
 'CREATE TABLE IF NOT EXISTS attendance (id VARCHAR(40) PRIMARY KEY, employee_id VARCHAR(40) NOT NULL REFERENCES employee(id), day VARCHAR(20) NOT NULL, start_at VARCHAR(10) NOT NULL, end_at VARCHAR(10) NOT NULL, break_min INTEGER NOT NULL, minutes INTEGER NOT NULL, UNIQUE(employee_id,day))',
 'CREATE TABLE IF NOT EXISTS payroll (id VARCHAR(40) PRIMARY KEY, employee_id VARCHAR(40) NOT NULL REFERENCES employee(id), month VARCHAR(7) NOT NULL, base BIGINT NOT NULL, allowance BIGINT NOT NULL, deduction BIGINT NOT NULL, net BIGINT NOT NULL, status VARCHAR(20) NOT NULL, UNIQUE(employee_id,month))',
 'CREATE TABLE IF NOT EXISTS approval (id VARCHAR(40) PRIMARY KEY, employee_id VARCHAR(40) NOT NULL REFERENCES employee(id), title VARCHAR(150) NOT NULL, body TEXT NOT NULL, status VARCHAR(20) NOT NULL, created VARCHAR(40) NOT NULL)',
 'CREATE TABLE IF NOT EXISTS doc_record (id VARCHAR(40) PRIMARY KEY, title VARCHAR(150) NOT NULL, category VARCHAR(40) NOT NULL, created VARCHAR(40) NOT NULL)',
 'CREATE TABLE IF NOT EXISTS doc_version (doc_id VARCHAR(40) NOT NULL REFERENCES doc_record(id), version INTEGER NOT NULL, body TEXT NOT NULL, digest VARCHAR(64) NOT NULL, created VARCHAR(40) NOT NULL, PRIMARY KEY(doc_id,version))',
]
PERMS={'owner':['profile','attendance','payroll','payroll_approve','approval','approval_final','documents'], 'hr':['profile','attendance','approval','documents'], 'manager':['attendance','approval_review'], 'finance':['payroll'], 'employee':['approval'], 'auditor':[], 'legal':['documents_read'], 'migration':[], 'viewer':[]}

def init6(db):
 for sql in SCHEMA6: db.execute(sql)

def snapshot6(db,role,ids):
 def scoped_rows(table,order): return [x for x in rows(db,f'SELECT * FROM {table} ORDER BY {order}') if x['employee_id'] in ids]
 return {'profiles':scoped_rows('staff_profile','employee_id') if role in ('owner','hr','manager','employee') else [], 'attendance':scoped_rows('attendance','day DESC,id') if role in ('owner','hr','manager','employee','auditor') else [], 'payroll':scoped_rows('payroll','month DESC,id') if role in ('owner','finance','employee') else [], 'approvals':scoped_rows('approval','created DESC,id') if role in ('owner','hr','manager','employee','auditor') else [], 'documents':rows(db,'SELECT * FROM doc_record ORDER BY created DESC') if role in ('owner','hr','legal','auditor') else [], 'versions':rows(db,'SELECT * FROM doc_version ORDER BY version DESC') if role in ('owner','hr','legal','auditor') else []}

def text(d,k,n=150):
 v=str(d.get(k,'')).strip()
 if not v or len(v)>n: raise Error(f'{k} 항목을 확인하세요.')
 return v

def integer(d,k,maxval):
 v=str(d.get(k,''))
 if not re.fullmatch(r'\d{1,12}',v) or int(v)>maxval: raise Error(f'{k} 숫자 범위를 확인하세요.')
 return int(v)

def clock(v):
 if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',str(v)): raise Error('시간 형식을 확인하세요.')
 h,m=map(int,v.split(':')); return h*60+m

def handle6(db,role,path,d,actor):
 def permit(p):
  if p not in PERMS.get(role,[]): raise Error('업무 권한이 없습니다.',403)
 def target():
  e=employee(db,actor if role=='employee' else d.get('employee_id')); check_scope(role,e,actor); return e['id']
 def record(table):
  r=one(db,f'SELECT * FROM {table} WHERE id=?',(d.get('id'),))
  if not r: raise Error('기록이 없습니다.',404)
  if 'employee_id' in r: check_scope(role,employee(db,r['employee_id']),actor)
  return r
 if path=='enterprise/profile':
  permit('profile'); eid=target(); pos=text(d,'position',80); joined=str(valid_date(d.get('joined'))); state=d.get('state'); note=str(d.get('note','')).strip()
  if state not in ('재직','휴직','퇴직') or len(note)>2000: raise Error('인사 상태 및 메모를 확인하세요.')
  db.execute('INSERT INTO staff_profile VALUES (?,?,?,?,?) ON CONFLICT(employee_id) DO UPDATE SET position=excluded.position,joined=excluded.joined,state=excluded.state,note=excluded.note',(eid,pos,joined,state,note)); rid=eid
 elif path=='enterprise/attendance':
  permit('attendance'); eid=target(); day=str(valid_date(d.get('day'))); start=d.get('start_at'); end=d.get('end_at'); br=integer(d,'break_min',720); minutes=clock(end)-clock(start)-br
  if minutes<=0: raise Error('종료시간과 휴게시간을 확인하세요. 당일 근무만 지원합니다.')
  if one(db,'SELECT id FROM attendance WHERE employee_id=? AND day=?',(eid,day)): raise Error('이미 등록된 일자입니다.',409)
  rid='A-'+uid(); db.execute('INSERT INTO attendance VALUES (?,?,?,?,?,?,?)',(rid,eid,day,start,end,br,minutes))
 elif path=='enterprise/payroll':
  permit('payroll'); eid=target(); month=d.get('month','')
  if not re.fullmatch(r'\d{4}-(?:0[1-9]|1[0-2])',month): raise Error('귀속월을 확인하세요.')
  base,extra,ded=[integer(d,k,1000000000) for k in ('base','allowance','deduction')]; net=base+extra-ded
  if net<0 or base<=0: raise Error('기본급 및 공제 금액을 확인하세요.')
  if one(db,'SELECT id FROM payroll WHERE employee_id=? AND month=?',(eid,month)): raise Error('이미 등록된 귀속월입니다.',409)
  rid='P-'+uid(); db.execute('INSERT INTO payroll VALUES (?,?,?,?,?,?,?,?)',(rid,eid,month,base,extra,ded,net,'draft'))
 elif path=='enterprise/payroll-approve':
  permit('payroll_approve'); r=record('payroll'); rid=r['id']
  if r['status']!='draft': raise Error('이미 확정된 급여입니다.',409)
  db.execute('UPDATE payroll SET status=? WHERE id=?',('approved',rid))
 elif path=='enterprise/approval':
  permit('approval'); eid=target(); title=text(d,'title'); body=text(d,'body',4000); rid='W-'+uid(); db.execute('INSERT INTO approval VALUES (?,?,?,?,?,?)',(rid,eid,title,body,'pending',now()))
 elif path=='enterprise/approval-step':
  r=record('approval'); rid=r['id']; stage=r['status']; decision=d.get('decision')
  if stage=='pending':
   if role!='owner': permit('approval_review')
  elif stage=='reviewed': permit('approval_final')
  else: raise Error('처리 완료된 결재입니다.',409)
  if decision not in ('approve','reject'): raise Error('결재 선택 오류')
  next_state='rejected' if decision=='reject' else ('reviewed' if stage=='pending' else 'approved'); db.execute('UPDATE approval SET status=? WHERE id=?',(next_state,rid))
 elif path in ('enterprise/document','enterprise/document-version'):
  permit('documents'); body=text(d,'body',12000); digest=hashlib.sha256(body.encode()).hexdigest()
  if path.endswith('version'):
   r=record('doc_record'); rid=r['id']; prev=one(db,'SELECT MAX(version) AS v FROM doc_version WHERE doc_id=?',(rid,)); version=prev['v']+1
  else:
   title=text(d,'title'); category=text(d,'category',40); rid='D-'+uid(); version=1; db.execute('INSERT INTO doc_record VALUES (?,?,?,?)',(rid,title,category,now()))
  db.execute('INSERT INTO doc_version VALUES (?,?,?,?,?)',(rid,version,body,digest,now()))
 else: raise Error('지원하지 않는 경로',404)
 log(db,role,path,rid); return {'id':rid}
