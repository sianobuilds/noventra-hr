import { DurableObject } from 'cloudflare:workers';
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
    if(REQUIRED.some(k=>!this.env[k])||this.env.DEMO_ACCESS_PASSWORD.length<16) return new Response('Deployment secrets not configured',{status:503});
    const incoming=new URL(request.url);
    const origin=request.headers.get('Origin');
    if(request.method==='POST'&&origin&&origin!==incoming.origin) return new Response('Cross-origin request denied',{status:403});
    try {
      this.starting ??= this.ready().finally(()=>{this.starting=undefined});
      await this.starting;
      const url=new URL(request.url); url.protocol='http:';url.host='container';
      const forwarded=new Request(url,request);forwarded.headers.delete('host');forwarded.headers.delete('x-forwarded-proto');forwarded.headers.set('x-forwarded-proto','https');
      if(origin) forwarded.headers.set('Origin','http://container');
      return await this.ctx.container.getTcpPort(8080).fetch(forwarded);
    }catch(e){console.error('ERP request failed',e?.name);return new Response('ERP unavailable; check container and database configuration',{status:503});}
  }
}
export default {fetch(request,env){return env.ERP.getByName('noventra-singleton').fetch(request);}};
