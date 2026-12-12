// 나의 티켓북 — KOPIS 중계 서버 (Cloudflare Worker)
//
// 하는 일
//  1) 앱이 보낸 공연 검색·상세 요청에 KOPIS 인증키를 붙여 대신 받아 옵니다. (키는 앱에 들어가지 않음)
//  2) 브라우저가 읽을 수 있게 CORS 헤더를 붙입니다.
//  3) KOPIS 포스터 이미지를 https로 전달해 앨범 표지로 저장할 수 있게 합니다.
//
// 설정 (Workers → 이 Worker → Settings → Variables and Secrets)
//  KOPIS_KEY       (Secret)  KOPIS에서 받은 서비스키
//  ALLOWED_ORIGIN  (Text, 선택) 앱 주소의 도메인. 기본값 https://orgio98.github.io

const PARAMS = ['stdate', 'eddate', 'cpage', 'rows', 'shprfnm', 'shcate', 'prfstate', 'signgucode'];

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const allow = env.ALLOWED_ORIGIN || 'https://orgio98.github.io';
    const cors = { 'Access-Control-Allow-Origin': allow, 'Vary': 'Origin' };

    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: { ...cors, 'Access-Control-Allow-Methods': 'GET', 'Access-Control-Max-Age': '86400' } });
    }
    if (request.method !== 'GET') return new Response('GET only', { status: 405, headers: cors });

    // 포스터 이미지 (KOPIS 주소만)
    if (url.pathname === '/poster') {
      let target;
      try { target = new URL(url.searchParams.get('u') || ''); } catch { return new Response('bad url', { status: 400, headers: cors }); }
      if (!/(^|\.)kopis\.or\.kr$/i.test(target.hostname)) return new Response('forbidden', { status: 403, headers: cors });
      const r = await fetchEither(target);
      return new Response(r.body, { status: r.status, headers: { ...cors, 'Content-Type': r.headers.get('Content-Type') || 'image/jpeg', 'Cache-Control': 'public, max-age=604800' } });
    }

    // 공연 목록·상세 (앱에서 온 요청만)
    if (request.headers.get('Origin') !== allow) return new Response('forbidden origin', { status: 403, headers: cors });
    if (!/^\/pblprfr(\/PF[0-9A-Za-z]+)?$/.test(url.pathname)) return new Response('not found', { status: 404, headers: cors });
    if (!env.KOPIS_KEY) return new Response('KOPIS_KEY is not set', { status: 500, headers: cors });

    const target = new URL('https://www.kopis.or.kr/openApi/restful' + url.pathname);
    for (const k of PARAMS) { const v = url.searchParams.get(k); if (v) target.searchParams.set(k, v); }
    target.searchParams.set('service', env.KOPIS_KEY);
    const r = await fetchEither(target, 3600);
    return new Response(await r.text(), { status: r.status, headers: { ...cors, 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, max-age=600' } });
  }
};

// https로 먼저 시도하고, 안 되면 http로 다시 시도
async function fetchEither(target, ttl = 604800) {
  const opt = { cf: { cacheTtl: ttl, cacheEverything: true }, headers: { 'User-Agent': 'ticketbook-worker' } };
  try {
    const u = new URL(target); u.protocol = 'https:';
    const r = await fetch(u.toString(), opt);
    if (r.ok) return r;
  } catch (e) { /* http로 재시도 */ }
  const u = new URL(target); u.protocol = 'http:';
  return fetch(u.toString(), opt);
}
