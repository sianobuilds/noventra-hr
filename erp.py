"""Restricted, offline ERP demo utilities. Never execute imported SQL."""
import csv, io, re, json, hashlib

SQL_SAMPLE="""-- Synthetic legacy PHP employee export (MySQL-style)
INSERT INTO `legacy_staff` (`staff_no`,`full_name`,`team`,`employment`,`email_address`) VALUES
('201','강유진','경영지원팀','정규직','yujin@example.test'),
('202','조현우','사업관리팀','계약직','hyunwoo@example.test'),
('203','문지아','정보화팀','단시간','jia@example.test');"""
DEFAULT_MAP={'legacy_id':'staff_no','name':'full_name','department':'team','employment_type':'employment','email':'email_address'}
TOKEN=re.compile(r"\s+|--[^\n]*|#[^\n]*|/\*[\s\S]*?\*/|'(?:''|\\.|[^'\\])*'|`[A-Za-z_][A-Za-z0-9_]*`|[A-Za-z_][A-Za-z0-9_]*|[+-]?\d+(?:\.\d+)?|[(),;]",re.M)

def parse_sql(raw, mapping):
 from core import Error
 if not isinstance(raw,str) or not raw.strip() or len(raw)>180000: raise Error('SQL은 180KB 이하의 INSERT 전용 텍스트여야 합니다.')
 if not isinstance(mapping,dict) or set(mapping)!=set(DEFAULT_MAP) or any(not isinstance(v,str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',v) for v in mapping.values()) or len(set(mapping.values()))!=5: raise Error('서로 다른 원본 컬럼 5개를 지정하세요.')
 tokens=[]; pos=0
 while pos<len(raw):
  m=TOKEN.match(raw,pos)
  if not m: raise Error('지원하지 않는 SQL 구문: 문자 위치 '+str(pos+1))
  t=m.group(); pos=m.end()
  if not t.isspace() and not t.startswith(('--','#','/*')): tokens.append(t)
 i=0; records=[]; schemas={}
 def take(expected=None):
  nonlocal i
  if i>=len(tokens): raise Error('SQL 구문이 완결되지 않았습니다.')
  t=tokens[i]; i+=1
  if expected and t.upper()!=expected: raise Error('SQL 구문 오류: '+expected+' 필요')
  return t
 def ident():
  t=take().strip('`')
  if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',t): raise Error('SQL 컬럼 또는 테이블 이름 오류')
  return t
 def value():
  t=take()
  if t.startswith("'"):
   return re.sub(r"\\(.)",lambda m:{'n':'\n','r':'\r','t':'\t','0':'\x00'}.get(m.group(1),m.group(1)),t[1:-1].replace("''","'"))
  if t.upper()=='NULL': return ''
  if re.fullmatch(r'[+-]?\d+(?:\.\d+)?',t): return t
  raise Error('문자열, 숫자, NULL 리터럴만 허용합니다.')
 while i<len(tokens):
  take('INSERT'); take('INTO'); name=ident(); take('('); cols=[ident()]
  while i<len(tokens) and tokens[i]==',': take(','); cols.append(ident())
  take(')'); take('VALUES')
  if len(cols)!=len(set(cols)) or not set(mapping.values())<=set(cols): raise Error('매핑 컬럼 누락 또는 중복: '+name)
  if name in schemas and schemas[name]['columns']!=cols: raise Error('동일 테이블의 컬럼 구성이 다릅니다.')
  schemas.setdefault(name,{'columns':cols,'rows':0})
  while True:
   take('('); vals=[value()]
   while i<len(tokens) and tokens[i]==',': take(','); vals.append(value())
   take(')')
   if len(vals)!=len(cols): raise Error('컬럼과 데이터 개수가 일치하지 않습니다.')
   record=dict(zip(cols,vals)); records.append({k:record[mapping[k]] for k in DEFAULT_MAP}); schemas[name]['rows']+=1
   if len(records)>1000: raise Error('최대 1,000행을 지원합니다.')
   if i<len(tokens) and tokens[i]==',': take(','); continue
   break
  if i<len(tokens): take(';')
 if len(schemas)!=1 or not records: raise Error('한 번에 직원 테이블 1종만 이전할 수 있습니다.')
 out=io.StringIO(); w=csv.DictWriter(out,fieldnames=list(DEFAULT_MAP),lineterminator='\n'); w.writeheader(); w.writerows(records)
 return out.getvalue(),schemas

# Sample knowledge index based on contract form sections, not a verified legal corpus.
REFERENCES=[('FORM-01','1·2·3항 / 계약기간·근무장소·업무','개시일 종료일 계약직 정규직 기간 장소 업무','계약기간과 장소, 업무를 확정하고 계약 유형에 맞는 서식을 선택합니다.'),('FORM-02','4·5항 / 근로시간·근무일·휴일','근무 시간 휴게 주휴 휴일 출근 퇴근','근무 시작·종료, 휴게시간, 근무일, 주 소정근로시간의 일치 여부를 확인합니다.'),('FORM-03','6항 / 임금','월급 일급 시급 임금 급여 상여 수당 지급','임금 단위, 금액, 상여금, 수당, 지급일 및 지급방법을 구분해 작성합니다.'),('FORM-04','7·8항 / 휴가·보험','연차 휴가 보험 사회보험','연차와 보험 적용 여부를 담당자가 검토합니다.'),('FORM-05','9·10·11항 / 교부·기타','교부 서명 서면 계약서 규칙','양측 확인 및 서명, 계약서 교부 이력을 관리합니다.')]

def retrieve(query):
 q=query.lower(); ranked=[]
 for rid,title,words,body in REFERENCES:
  score=sum(w in q for w in words.split()); ranked.append((score,rid,title,body))
 return [{'id':rid,'title':title,'text':body,'source':'시연용 표준근로계약서 항목 인덱스','score':score} for score,rid,title,body in sorted(ranked,key=lambda x:-x[0]) if score][:4]

def extract(text):
 from core import Error
 if not isinstance(text,str) or not text.strip() or len(text)>3000: raise Error('계약 조건을 3,000자 이하로 입력하세요.')
 fields={}; notes=[]
 # Conservative extraction: leave unspecified conditions untouched for human review.
 for k,pattern in {'start':r'(?:개시일|입사일|시작일)\s*[:：]?\s*(\d{4}-\d{2}-\d{2})','end':r'(?:종료일|만료일)\s*[:：]?\s*(\d{4}-\d{2}-\d{2})','hours':r'주\s*(\d+(?:\.\d+)?)\s*시간','place':r'(?:근무장소|근무 장소)\s*[:：]\s*([^\n;]+)','duties':r'(?:업무내용|업무 내용|담당업무)\s*[:：]\s*([^\n;]+)'}.items():
  m=re.search(pattern,text); 
  if m: fields[k]=m.group(1).strip()
 m=re.search(r'(월급|일급|시급)\s*[:：]?\s*([\d,]+)\s*(만원|원)',text)
 if m: fields['wage_unit']={'월급':'월','일급':'일','시급':'시간'}[m.group(1)]; fields['salary']=str(int(m.group(2).replace(',',''))*(10000 if m.group(3)=='만원' else 1))
 for k,pat in [('work',r'근무\s*[:：]?\s*(\d{2}:\d{2})\s*[~–-]\s*(\d{2}:\d{2})'),('break',r'휴게\s*[:：]?\s*(\d{2}:\d{2})\s*[~–-]\s*(\d{2}:\d{2})')]:
  m=re.search(pat,text)
  if m: fields[k+'_start'],fields[k+'_end']=m.groups()
 if not fields: notes.append('자동 추출된 필드가 없습니다. 날짜·금액·시간을 명시하세요.')
 return {'fields':fields,'references':retrieve(text),'notes':notes,'mode':'offline-pattern','unfilled':[k for k in ('start','hours','salary','place','duties','work_start','work_end','break_start','break_end') if k not in fields]}

def contract_check(db,data):
 from core import generate, employee, Error
 e=employee(db,data.get('employee_id')); checks=[]
 try:
  p,doc,_=generate(data,e,use_llm=False); checks.append({'status':'pass','label':'표준서식 및 구조 검증','detail':'필수 필드, 날짜, 근로일/근로시간·휴게 및 임금 형식 검증 통과'})
 except Error as ex: checks.append({'status':'error','label':'입력값 검증','detail':str(ex)})
 checks.extend([{'status':'review','label':'법정 임금·수당','detail':'적용 연도 및 사업장 조건별 법정 기준은 검증되지 않았습니다.'},{'status':'review','label':'휴가·사회보험·교부','detail':'사업장 및 근로자별 적용 여부, 실제 본인인증 및 교부는 담당자 확인이 필요합니다.'}])
 return {'checks':checks,'references':retrieve('계약직 근무 시간 휴게 임금 보험 교부'),'valid':not any(x['status']=='error' for x in checks),'mode':'deterministic-demo'}
