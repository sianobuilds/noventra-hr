const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync('web/app.js','utf8');
const start=source.indexOf('const contractPaperStyle='),end=source.indexOf('function contracts()');
const context=vm.createContext({role:'owner',actorId:'E1003',esc:x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))});
vm.runInContext(source.slice(start,end),context);
const c={id:'C-test',status:'approved',employee_id:'E1003',document_hash:'abc',document:'표준근로계약서\n1. 근로 개시일 : 2027-01-01\n2026-12-16\n(사업주) 사업체명 : 테스트\n          주소 : 부산\n          대표자 : 홍길동 (서명)\n(근로자) 주소 : 서울\n          연락처 : 000\n          성명 : 이도윤 (서명)',payload:{template_version:'standard-demo-v2',signatures:{}}};
const sig={document_hash:'abc',strokes:[[[20,30],[70,80],[130,40]]],signed_at:'2026-12-16T12:00:00Z'};
let html=context.contractPaper(c,true);assert.match(html,/sign:C-test:employer/);assert.match(html,/sign:C-test:worker/);assert.match(html,/사업주 서명 후 진행/);c.status='draft';assert.match(context.contractPaper(c,true),/검토·승인 후 서명하기/);c.status='approved';
c.payload.signatures.employer=sig;context.role='employee';html=context.contractPaper(c,true);assert.match(html,/sign:C-test:worker/);assert.equal((html.match(/<svg/g)||[]).length,1);
c.payload.signatures.worker={...sig,strokes:[[[40,60],[80,30],[160,90]]]};html=context.contractHTML(c);assert.equal((html.match(/<svg/g)||[]).length,2);assert.match(html,/20,30 70,80 130,40/);assert.match(html,/40,60 80,30 160,90/);assert.doesNotMatch(html,/<button/);assert.match(html,/양측 서명 완료/);assert.match(html,/2026\. 12\. 16/);
c.payload.signatures.worker.document_hash='different';assert.equal((context.contractHTML(c).match(/<svg/g)||[]).length,1);console.log('Contract rendering / role / export / hash: passed');
;(async()=>{
 const draft={...c,status:'draft',employee_id:'E1001',payload:{template_version:'standard-demo-v2',signatures:{}}};
 context.role='owner';context.actorId='E1003';context.busy=false;context.selected=null;context.data={contracts:[draft]};context.window={confirm:()=>true};context.toast=x=>{throw Error(x)};context.emp=()=> '김서현';context.refresh=async()=>{};let actions=[],opened=[];context.api=async(path,body)=>{actions.push(body.action);draft.status={submit:'review',review:'reviewed',approve:'approved'}[body.action]};context.openSign=(doc,side)=>opened.push([doc.id,side]);await context.beginSign(draft,'employer');assert.deepEqual(actions,['submit','review','approve']);assert.deepEqual(opened,[[draft.id,'employer']]);draft.payload.signatures.employer=sig;await context.beginSign(draft,'worker');assert.equal(context.role,'employee');assert.equal(context.actorId,'E1001');assert.deepEqual(opened.at(-1),[draft.id,'worker']);console.log('Draft signature entry / approval / selected employee switch: passed');
})().catch(e=>{console.error(e);process.exitCode=1});
