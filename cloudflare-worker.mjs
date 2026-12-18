const UPSTREAM = 'https://noventra-hr-api.onrender.com';

function failure(message, status, code) {
  return Response.json({error: message, code}, {
    status, headers: {'Cache-Control': 'no-store'}
  });
}

export default {
  async fetch(request, env) {
    const incoming = new URL(request.url);
    const isApi = incoming.pathname.startsWith('/api/') || incoming.pathname === '/health';
    if (!env.BACKEND_PASSWORD) return failure('서버 연결 설정이 누락되었습니다.', 503, 'MISSING_SECRET');
    if (!['GET', 'HEAD', 'POST'].includes(request.method)) return failure('Method not allowed', 405, 'METHOD_NOT_ALLOWED');
    const origin = request.headers.get('Origin');
    if (request.method === 'POST' && origin && origin !== incoming.origin) {
      return failure('Cross-origin request denied', 403, 'ORIGIN_DENIED');
    }
    const target = new URL(UPSTREAM);
    target.pathname = incoming.pathname;
    target.search = incoming.search;
    const headers = new Headers(request.headers);
    for (const key of ['host','authorization','cookie','content-length','x-forwarded-host','x-forwarded-proto','cf-access-jwt-assertion','accept-encoding']) headers.delete(key);
    headers.set('Accept-Encoding', 'identity');
    headers.set('Authorization', 'Basic ' + btoa('worker:' + env.BACKEND_PASSWORD));
    if (origin) headers.set('Origin', target.origin);
    try {
      const response = await fetch(target, {
        method: request.method,
        headers,
        body: request.method === 'POST' ? request.body : undefined,
        redirect: 'manual',
        cf: {cacheEverything: false, cacheTtl: 0}
      });
      if (response.status === 401) return failure('백엔드 인증 설정을 확인하세요.', 502, 'UPSTREAM_AUTH');
      const out = new Headers(response.headers);
      for (const key of ['www-authenticate','set-cookie','content-length','transfer-encoding']) out.delete(key);
      out.set('Cache-Control', 'no-store');
      out.set('X-Content-Type-Options', 'nosniff');
      const location = out.get('Location');
      if (location) {
        const redirected = new URL(location, target);
        if (redirected.origin !== target.origin) return failure('Unexpected upstream redirect', 502, 'UPSTREAM_REDIRECT');
        out.set('Location', redirected.pathname + redirected.search + redirected.hash);
      }
      if (isApi && request.method !== 'HEAD') {
        const raw = await response.text();
        try { JSON.parse(raw); }
        catch { return failure('무료 서버가 시작 중이거나 일시적으로 응답하지 않습니다. 잠시 후 다시 시도하세요.', 503, 'UPSTREAM_STARTING'); }
        out.delete('Content-Encoding');
        out.set('Content-Type', 'application/json; charset=utf-8');
        return new Response(raw, {status: response.status, headers: out});
      }
      return new Response(response.body, {status: response.status, headers: out});
    } catch (error) {
      console.error('NOVENTRA upstream connection failed', error.name);
      return failure('무료 서버 연결 중입니다. 잠시 후 다시 시도하세요.', 503, 'UPSTREAM_UNAVAILABLE');
    }
  }
};
