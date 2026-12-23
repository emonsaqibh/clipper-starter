// For test_live.py: the live site's functions on this Mac, with a made-up store in place of Upstash. Prints its address.
import http from 'node:http';
import {pathToFileURL} from 'node:url';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';

const site = process.argv[2], kept = new Map(), ends = new Map(), lines = new Set(), log = [];
const run = ([c, k, ...a]) => {
  if(ends.get(k) < Date.now()){ kept.delete(k); ends.delete(k); }
  if(c === 'SET'){ kept.set(k, a[0]); if(a[1] === 'EX') ends.set(k, Date.now() + a[2] * 1000); return 'OK'; }
  if(c === 'GET') return kept.get(k) ?? null;
  if(c === 'MGET') return [k, ...a].map(x => kept.get(x) ?? null);
  if(c === 'MSET'){ const l = [k, ...a]; for(let i = 0; i < l.length; i += 2) kept.set(l[i], l[i + 1]); return 'OK'; }
  if(c === 'RPUSH'){ kept.set(k, [...(kept.get(k) || []), ...a]); return kept.get(k).length; }
  if(c === 'LPOP'){ const l = kept.get(k) || [], out = l.splice(0, a[0]); if(!l.length) kept.delete(k); return out.length ? out : null; }
  if(c === 'LREM'){ const l = kept.get(k) || [], i = l.indexOf(a[1]); if(i >= 0) l.splice(i, 1); return +(i >= 0); }
  if(c === 'DEL') return +kept.delete(k);
  if(c === 'INCR'){ kept.set(k, +(kept.get(k) || 0) + 1); return kept.get(k); }
  if(c === 'EXPIRE'){ if(!ends.has(k)) ends.set(k, Date.now() + a[0] * 1000); return 1; }
  if(c === 'PUBLISH'){ let n = 0; for(const [r, ch] of lines) if(ch === k){ r.write(`data: message,${k},${a[0]}\n\n`); n++; } return n; }
  throw new Error('unknown ' + c);
};
const all = async req => { let b = ''; for await (const x of req) b += x; return b; };
const listen = s => new Promise(ok => s.listen(0, '127.0.0.1', () => ok(`http://127.0.0.1:${s.address().port}`)));
const store = await listen(http.createServer(async (req, res) => {
  if(req.headers.authorization !== 'Bearer store') return res.writeHead(401).end('{}');
  if(req.url.startsWith('/subscribe/')){ res.writeHead(200, {'Content-Type': 'text/event-stream'}); const ch = decodeURIComponent(req.url.split('/')[2]), it = [res, ch]; lines.add(it); res.write(`data: subscribe,${ch},1\n\n`); return req.on('close', () => lines.delete(it)); }
  const body = await all(req); log.push(body); res.end(JSON.stringify(JSON.parse(body).map(c => { try { return {result: run(c)}; } catch(e){ return {error: e.message}; } })));
}));

const api = {};
for(const f of ['login', 'push', 'part', 'stream', 'order', 'orders', 'say']) api['/api/' + f] = await import(pathToFileURL(`${site}/api/${f}.js`));
const at = await listen(http.createServer(async (req, res) => {
  const path = req.url.split('?')[0];
  if(path === '/test/ready'){ Object.assign(process.env, {KV_REST_API_URL: store, KV_REST_API_TOKEN: 'store', LIVE_PASSWORD: 'a long test password', LIVE_PUSH_TOKEN: 'mac'}); return res.end(); }
  if(path === '/test/log') return res.end(log.join('\n'));
  if(path === '/test/query'){                    // the page's own filtering, to compare with the dashboard's
    const w = {fetch: () => {}, location: {origin: '', href: ''}}; const {list, asks, now} = JSON.parse(await all(req));
    vm.runInNewContext(await readFile(`${site}/public/live.js`, 'utf8'), {window: w, document: {}, location: w.location, URL, Response, Blob, Date, console});
    return res.end(JSON.stringify(asks.map(p => w.ClipperLive.query(list, p, now))));
  }
  const go = api[path]?.[req.method]; if(!go) return res.writeHead(404).end();
  const gone = new AbortController(); res.on('close', () => gone.abort());
  const body = ['POST', 'PUT'].includes(req.method) ? await all(req) : undefined;
  const r = await go(new Request(at + req.url, {method: req.method, headers: {'x-real-ip': req.headers['x-test-ip'] || '1.1.1.1', ...req.headers}, body, signal: gone.signal}));
  res.writeHead(r.status, Object.fromEntries(r.headers));
  try { for await (const x of r.body || []) res.write(x); } catch(e){}
  res.end();
}));
console.log(at);
process.stdin.resume(); process.stdin.on('end', () => process.exit(0));      // ends together with the test
