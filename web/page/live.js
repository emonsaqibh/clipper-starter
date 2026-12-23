/* The web copy of the dashboard. Runs before app.js and answers its requests: the snapshot comes over /api/stream, every other
   part is fetched once per version and kept, so tables filter and page here without asking again. What a person does goes to the Mac
   as an order (/api/order), and the Mac's answer comes back. */
(() => {
  const quiet = () => (Live.meta && Live.meta.next || 300) + 60;      // the Mac says when it speaks again at the latest; after this it counts as away
  const OFF = 'Control from the live site is off. On the Mac run: bash scripts/live.sh control on';
  const web = window.fetch.bind(window), Native = window.EventSource;
  const Live = window.ClipperLive = {meta: null, kept: {}, skew: 0, turns: {}, lock: '', answers: new Set(), onchange: null};
  const leave = () => location.replace('login.html');

  const unzip = async z => {
    const bytes = Uint8Array.from(atob(z), c => c.charCodeAt(0));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
  };
  Live.part = name => {
    const v = Live.meta && Live.meta.v && Live.meta.v[name], was = Live.kept[name];
    if(was && v && was.v === v) return was.data;
    const data = web('/api/part?name=' + name, {cache: 'no-store'}).then(async r => {
      if(r.status === 401){ leave(); throw new Error('Sign in again.'); }
      const d = await r.json().catch(() => ({}));
      if(!r.ok) throw new Error(d.error || `The server answered ${r.status}.`);
      return JSON.parse(await unzip(d.z));
    });
    Live.kept[name] = {v, data};
    data.catch(() => { if(Live.kept[name] && Live.kept[name].data === data) delete Live.kept[name]; });
    return data;
  };

  // the same filtering as query_list in dashboard/server.py (tests/test_live.py compares them)
  const DHAKA = 6 * 3600, DAY = 86400;
  const day = s => { const t = /^\d{4}-\d\d-\d\d$/.test(s) ? Date.parse(s + 'T00:00:00Z') / 1000 : NaN; if(isNaN(t)) throw 0; return t - DHAKA; };
  const span = (range, a, b, now) => {
    if(range === 'today') return [Math.floor((Math.floor(now) + DHAKA) / DAY) * DAY - DHAKA, Infinity];
    const n = {'24h': 1, '7d': 7, '30d': 30}[range]; if(n) return [now - n * DAY, Infinity];
    if(range === 'custom') try { return [a ? day(a) : -Infinity, b ? day(b) + DAY : Infinity]; } catch(e){ return null; }
    return null;
  };
  const whole = (s, other) => /^\s*[+-]?\d+\s*$/.test(s || '') ? parseInt(s, 10) : other;
  Live.query = (lst, p, now) => {
    if('data' in lst) return {v: lst.v, data: lst.data};
    let items = lst.items;
    for(const [k, v] of Object.entries(p)) if(k.startsWith('f.') && v !== '') items = items.filter(x => String(x._f[k.slice(2)] ?? '') === v);
    const win = span(p.range || 'all', p.from || '', p.to || '', now), q = (p.q || '').trim().toLowerCase();
    const base = items.filter(x => (!win || (x._t && win[0] <= x._t && x._t < win[1])) && (!q || x._q.includes(q)));
    const counts = {all: base.length};
    for(const x of base) for(const s of x._s) counts[s] = (counts[s] || 0) + 1;
    const seg = p.seg || 'all', rows = seg === 'all' ? base : base.filter(x => x._s.includes(seg));
    const size = Math.min(100, Math.max(1, whole(p.size, 25))), pages = Math.max(1, Math.ceil(rows.length / size));
    let page = whole(p.page, 1) || 1;
    if(p.focus){ const i = rows.findIndex(x => x._k === p.focus); if(i >= 0) page = Math.floor(i / size) + 1; }
    page = Math.min(Math.max(1, page), pages);
    const out = rows.slice((page - 1) * size, page * size).map(x => Object.fromEntries(Object.entries(x).filter(([k]) => k[0] !== '_' || k === '_k')));
    return {v: lst.v, items: out, total: items.length, count: rows.length, counts, page, pages, size};
  };

  const answer = (code, data) => new Response(JSON.stringify(data), {status: code, headers: {'Content-Type': 'application/json'}});

  // ---- what a person does: sent to the Mac; when the Mac wants a yes, the same words are shown here and the password is asked
  const raw = async d => {
    let r; try { r = await web('/api/order', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(d)}); }
    catch(e){ return {code: 504, data: {error: 'The live site did not answer. Are you online?'}}; }
    if(r.status === 401){ leave(); return {code: 401, data: {error: 'Sign in again.'}}; }
    const x = await r.json().catch(() => ({error: `The server answered ${r.status}.`}));
    if(x.v && Live.meta) Live.meta.v = x.v;
    return {code: r.status, data: 'answer' in x ? x.answer : x, password: x.password};
  };
  const el = (tag, o = {}, ...kids) => { const e = Object.assign(document.createElement(tag), o); e.append(...kids); return e; };
  const ask = (confirm, again) => new Promise(done => {
    const pw = el('input', {type: 'password', className: 'inp', autocomplete: 'current-password', required: true, id: 'lvPw'}), bad = el('p', {className: 'lv-bad'}); bad.setAttribute('role', 'alert');
    const no = el('button', {type: 'button', className: 'btn', textContent: 'Cancel'}), yes = el('button', {className: 'btn solid', textContent: 'Confirm'});
    const form = el('form', {}, el('h2', {textContent: confirm.what, id: 'lvH'}), ...confirm.lines.map(t => el('p', {textContent: t})),
      el('label', {textContent: 'Your password for this site', htmlFor: 'lvPw'}), pw, bad, el('div', {className: 'lv-b'}, no, yes));
    const box = el('dialog', {className: 'lv'}, form); box.setAttribute('aria-labelledby', 'lvH'); document.body.append(box);
    let busy = false; const end = r => { box.close(); box.remove(); done(r); };
    no.onclick = () => end({code: 409, data: {error: 'Not changed: you did not confirm it.'}});
    box.oncancel = e => { e.preventDefault(); if(!busy) no.onclick(); };
    form.onsubmit = async e => {
      e.preventDefault(); if(busy) return; busy = yes.disabled = no.disabled = true; bad.textContent = '';
      const r = await again(pw.value); busy = yes.disabled = no.disabled = false;
      if(!r.password && r.code !== 429) return end(r);
      bad.textContent = r.data.error; pw.value = ''; pw.focus();
    };
    box.showModal(); pw.focus();
  });
  Live.order = async (area, what, body) => {
    const d = {area, what, body}; let r = await raw(d);
    for(let i = 0; r.code === 428 && i < 3; i++){ const c = r.data.confirm; r = await ask(c, password => raw({...d, yes: c.mark, password})); }
    if(r.data && r.data.lock) Live.lock = r.data.lock;
    return r;
  };
  // a key or code is locked here, so that only the Mac can read it
  Live.seal = async text => {
    if(!Live.lock) throw new Error('Load the page again, then save the key once more.');
    const k = await crypto.subtle.importKey('spki', Uint8Array.from(atob(Live.lock), c => c.charCodeAt(0)), {name: 'RSA-OAEP', hash: 'SHA-256'}, false, ['encrypt']);
    const bytes = new TextEncoder().encode(text), out = [];
    for(let i = 0; i < bytes.length; i += 300) out.push(btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.encrypt({name: 'RSA-OAEP'}, k, bytes.slice(i, i + 300))))));
    return out;
  };

  window.fetch = async (url, o = {}) => {
    const u = new URL(url, location.href);
    if(u.origin !== location.origin || !u.pathname.startsWith('/api/')) return web(url, o);
    const p = Object.fromEntries(u.searchParams), at = u.pathname, act = at.match(/^\/api\/(chat|settings|studio)\/([a-z-]+)$/);
    try {
      if((o.method || 'GET') !== 'GET'){
        if(!act) return answer(404, {error: 'That is not possible.'});
        const body = JSON.parse(o.body || '{}');
        if(act[1] === 'settings') for(const k of ['value', 'code']) if(typeof body[k] === 'string' && ['key', 'login-code'].includes(act[2])) body[k] = await Live.seal(body[k]);
        const r = await Live.order(act[1], act[2], body); return answer(r.code, r.data);
      }
      if(at === '/api/list') return ['events', 'runs', 'usage'].includes(p.name) ? answer(200, Live.query(await Live.part(p.name), p, Date.now() / 1000 + Live.skew)) : answer(404, {error: 'No such list.'});
      if(at === '/api/settings'){ const r = await Live.order('settings', 'view', {}); return answer(r.code, r.data); }
      if(at === '/api/chat'){ const c = await Live.part('chat'); return c ? answer(200, c) : answer(403, {error: OFF}); }
      if(at === '/api/chat/thread'){
        const all = await Live.part('threads'), now = Live.turns[p.id];
        if(!all) return answer(403, {error: OFF});
        if(!Object.hasOwn(all, p.id)) return answer(404, {error: 'This conversation no longer exists.'});
        const t = all[p.id], mine = !['telegram', 'orders'].includes(p.id);
        return answer(200, {...t, live: now ? now.turn : t.busy && mine ? {state: 'working', text: '', steps: [], started: Date.now() / 1000} : null});
      }
      if(at === '/api/studio') return answer(200, await Live.part('studio'));
      if(at === '/api/studio/analytics') return answer(200, await Live.part('analytics'));
      if(at === '/api/studio/video'){
        const all = await Live.part('videos');
        return Object.hasOwn(all, p.id) ? answer(200, all[p.id]) : answer(404, {error: 'This video does not exist.'});
      }
    } catch(e){ return answer(502, {error: e.message}); }
    return answer(404, {error: 'That is not possible.'});
  };

  // what app.js opens for /api/chat/live: one answer while it is being written. The Mac says something every 10 s meanwhile.
  class Answer {
    constructor(id){ this.id = id; this.readyState = 1; this.heard = Date.now(); Live.answers.add(this);
      setTimeout(() => { const t = Live.turns[id]; if(t) this.tell(t.turn); });
      this.timer = setInterval(() => { if(Date.now() - this.heard > 40000) this.tell({state: 'done'}); }, 5000); }
    tell(turn){ this.heard = Date.now(); if(this.readyState === 1 && this.onmessage) this.onmessage({data: JSON.stringify(turn)}); }
    close(){ this.readyState = 2; clearInterval(this.timer); Live.answers.delete(this); }
  }
  Live.said = ({id, turn, v}) => {
    if(v && Live.meta) Live.meta.v = v;
    if(turn.state === 'done') delete Live.turns[id]; else Live.turns[id] = {turn};
    for(const a of [...Live.answers]) if(a.id === id) a.tell(turn);
  };

  // what app.js opens for /api/stream: it reconnects without a word, and says so only when the Mac or the line is really gone
  class Stream {
    constructor(){ this.readyState = 0; this.heard = 0; this.lost = 0; this.down = false; this.queue = Promise.resolve(); this.open();
      this.timer = setInterval(() => this.check(), 5000);
      document.addEventListener('visibilitychange', this.seen = () => document.hidden ? this.sleep() : this.open()); }
    open(){
      if(this.es || this.readyState === 2) return; clearTimeout(this.nap);
      const es = this.es = new Native('/api/stream');
      es.onopen = () => { this.lost = 0; };
      es.onmessage = e => { this.queue = this.queue.then(() => this.take(JSON.parse(e.data))).catch(x => console.error(x)); };
      es.onerror = () => {
        this.lost = this.lost || Date.now();
        if(es.readyState !== 2) return;
        es.close(); this.es = null;             // refused: signed out, or not set up
        web('/api/part?name=snapshot', {cache: 'no-store'}).then(r => r.status === 401 ? leave() : 0).catch(() => 0).finally(() => setTimeout(() => { if(!document.hidden) this.open(); }, 3000));
      };
    }
    // a hidden tab lets go of the line after a minute, so it costs nothing
    sleep(){ clearTimeout(this.nap); this.nap = setTimeout(() => { if(Live.answers.size) return this.sleep(); if(document.hidden && this.es){ this.es.close(); this.es = null; } }, 60000); }
    async take(d){
      if(this.readyState === 2) return;
      if(d.live) return Live.said(d.live);
      const was = Live.meta && Live.meta.v || {}; Live.meta = d.meta; if(was.threads !== d.meta.v.threads && Live.onchange) Live.onchange(); this.heard = d.meta.at;
      if(d.z){ this.last = await unzip(d.z); const t = JSON.parse(this.last).now; if(this.last && Date.now() / 1000 - t < 5) Live.skew = t - Date.now() / 1000; }
      if(!this.check() || !(d.z || this.again)) return;
      this.again = false; if(this.last && this.onmessage) this.onmessage({data: this.last});
    }
    check(){
      const away = this.heard && Date.now() / 1000 - this.heard > quiet(), cut = this.lost && Date.now() - this.lost > 6000;
      const down = !document.hidden && !!(away || cut);
      if(down && !this.down){ this.again = true; if(away && this.last && this.onmessage) this.onmessage({data: this.last}); this.onerror && this.onerror(); }
      if(!down && this.down && this.onopen) this.onopen();
      this.down = down; return !down;
    }
    close(){ this.readyState = 2; clearInterval(this.timer); clearTimeout(this.nap); document.removeEventListener('visibilitychange', this.seen); if(this.es) this.es.close(); this.es = null; }
  }
  window.EventSource = function(url){ const m = String(url).match(/^\/api\/chat\/live\?id=(.+)$/); return m ? new Answer(decodeURIComponent(m[1])) : new Stream(); };
})();
