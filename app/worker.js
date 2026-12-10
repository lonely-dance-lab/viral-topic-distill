// 爆款选题工作台 · Cloudflare Worker
// 静态页面由 assets 提供；这里只负责把 /api/* 转发给 api.monid.ai。
// Key 由用户在页面里填写，随请求头带过来，只做转发，不保存、不记录。

const API = 'https://api.monid.ai';

const json = (obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });

async function forward(method, path, key, body) {
  const r = await fetch(API + path, {
    method,
    headers: { authorization: `Bearer ${key}`, 'content-type': 'application/json', 'user-agent': 'viral-topic-workbench/1.0' },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await r.text();
  return new Response(text, { status: r.status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (!url.pathname.startsWith('/api/')) return env.ASSETS.fetch(req);

    // 只接受本站页面发来的请求
    const origin = req.headers.get('origin');
    if (origin && new URL(origin).host !== url.host) return json({ error: 'forbidden' }, 403);

    const key = (req.headers.get('x-monid-key') || '').trim();
    if (!key || key.length > 400) return json({ error: '缺少 Key' }, 400);

    // 开始一次调用：{ provider, endpoint, input }
    if (url.pathname === '/api/start' && req.method === 'POST') {
      let b;
      try { b = await req.json(); } catch { return json({ error: 'bad json' }, 400); }
      if (typeof b?.provider !== 'string' || typeof b?.endpoint !== 'string') return json({ error: 'bad request' }, 400);
      const body = { provider: b.provider, endpoint: b.endpoint };
      if (b.input) body.input = b.input;
      return forward('POST', '/v1/run', key, body);
    }
    // 查询调用状态
    const m = url.pathname.match(/^\/api\/runs\/([A-Za-z0-9_-]{6,64})$/);
    if (m && req.method === 'GET') return forward('GET', `/v1/runs/${m[1]}`, key);
    // 余额
    if (url.pathname === '/api/balance' && req.method === 'GET') return forward('GET', '/v1/wallet/balance', key);
    // 结果太大时 Monid 给的下载链接，只允许 sfs.monid.ai
    if (url.pathname === '/api/file' && req.method === 'GET') {
      let u;
      try { u = new URL(url.searchParams.get('u') || ''); } catch { return json({ error: 'bad url' }, 400); }
      const h = u.hostname;
      if (u.protocol !== 'https:' || !(h === 'sfs.monid.ai' || (h.startsWith('sfs.') && h.endsWith('.monid.ai')))) return json({ error: 'forbidden' }, 403);
      const r = await fetch(u.toString());
      return new Response(r.body, { status: r.status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' } });
    }
    return json({ error: 'not found' }, 404);
  },
};
