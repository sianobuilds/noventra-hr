import { DurableObject } from 'cloudflare:workers';
function failure(message,status,code){return Response.json({error:message,code},{status,headers:{'Cache-Control':'no-store'}});}
async function apiResponse(response){
  const headers=new Headers(response.headers);
  const raw=await response.text();
  if(response.status===401) {headers.delete('content-length');headers.delete('content-encoding');headers.set('content-type','application/json; charset=utf-8');return new Response(JSON.stringify({error:'데모 인증 필요',code:'AUTH_REQUIRED'}),{status:401,headers});}
  try {const value=JSON.parse(raw);if(!value||typeof value!=='object')throw Error('invalid');}
  catch {console.error('ERP invalid API response',response.status,raw.length);return failure('백엔드에서 정상 JSON을 반환하지 않았습니다. 원본 HTTP '+response.status,502,'INVALID_UPSTREAM_JSON');}
  headers.delete('content-length');headers.delete('content-encoding');headers.delete('transfer-encoding');headers.set('content-type','application/json; charset=utf-8');headers.set('cache-control','no-store');
  return new Response(raw,{status:response.status,headers});
}
const REQUIRED=['DATABASE_URL','DEMO_ACCESS_PASSWORD','DJANGO_SECRET_KEY'];
export class NoventraContainer extends DurableObject {
  starting;
  async ready() {
    const c=this.ctx.container;
    if (!c.running) {
      const db=new URL(this.env.DATABASE_URL);
      if (!['postgresql:','postgres:'].includes(db.protocol)) throw new Error('PostgreSQL required');
      c.start({image:c.images.base,instance:'standard-1',enableInternet:true,env:{
        POSTGRES_HOST:db.hostname,POSTGRES_PORT:db.port||'5432',POSTGRES_DB:decodeURIComponent(db.pathname.slice(1)),POSTGRES_USER:decodeURIComponent(db.username),POSTGRES_PASSWORD:decodeURIComponent(db.password),PGSSLMODE:'require',
        DEMO_ACCESS_USER:'reviewer',DEMO_ACCESS_PASSWORD:this.env.DEMO_ACCESS_PASSWORD,DJANGO_SECRET_KEY:this.env.DJANGO_SECRET_KEY,DEPLOYMENT:'aws',ALLOWED_HOSTS:'container,localhost,127.0.0.1',OPENAI_API_KEY:this.env.OPENAI_API_KEY||''
      }});
    }
    await c.setInactivityTimeout(120000);
    const port=c.getTcpPort(8080);
    for(let i=0;i<120;i++) {
      try { const r=await port.fetch('http://container/health',{signal:AbortSignal.timeout(1000)}); await r.body?.cancel(); if(r.ok)return; }catch{}
      await scheduler.wait(500);
    }
    throw new Error('ERP startup failed');
  }
  async fetch(request) {
    if(REQUIRED.some(k=>!this.env[k])||this.env.DEMO_ACCESS_PASSWORD.length<16) return failure('서버 배포 환경변수 또는 비밀번호가 설정되지 않았습니다.',503,'MISSING_SECRETS');
    const incoming=new URL(request.url);
    const origin=request.headers.get('Origin');
    if(request.method==='POST'&&origin&&origin!==incoming.origin) return failure('Cross-origin request denied',403,'ORIGIN_DENIED');
    try {
      this.starting ??= this.ready().finally(()=>{this.starting=undefined});
      await this.starting;
      const url=new URL(request.url); url.protocol='http:';url.host='container';
      const forwarded=new Request(url,request);forwarded.headers.delete('host');forwarded.headers.delete('x-forwarded-proto');forwarded.headers.set('x-forwarded-proto','https');
      if(origin) forwarded.headers.set('Origin','http://container');
      const result=await this.ctx.container.getTcpPort(8080).fetch(forwarded);
      return incoming.pathname.startsWith('/api/') ? await apiResponse(result) : result;
    }catch(e){console.error('ERP request failed',e?.name);return failure('ERP 컨테이너 또는 PostgreSQL 연결 실패. Cloudflare 서버 로그를 확인하세요.',503,'CONTAINER_UNAVAILABLE');}
  }
}
export default {fetch(request,env){return env.ERP.getByName('noventra-singleton').fetch(request);}};
