// Something a signed-in person does on the page: {area, what, body}. It is signed, handed to the Mac, and the Mac's answer comes back.
// The Mac answers 428 when a change needs a yes; the page then sends it again with `yes` (what was shown) and the password.
import {randomUUID} from 'node:crypto';
import {isPassword, json, messages, notReady, ORDERS, redis, replyTo, signedIn, signOrder, subscribe, tries} from '../lib.js';

const WAIT = 45_000, MOST = 250_000;

export async function POST(request){
  const closed = notReady(); if(closed) return closed;
  if(!signedIn(request)) return json(401, {error: 'Sign in first.'});
  const host = request.headers.get('x-forwarded-host') || request.headers.get('host');
  let from = ''; try { from = new URL(request.headers.get('origin')).host; } catch(e){}
  if(from !== host || (request.headers.get('content-type') || '').split(';')[0] !== 'application/json') return json(403, {error: 'not allowed'});
  const text = await request.text();
  let d = null; try { d = text.length <= MOST ? JSON.parse(text) : null; } catch(e){}
  if(!d || !['chat', 'settings', 'studio'].includes(d.area) || !/^[a-z-]{2,20}$/.test(d.what) || !d.body || typeof d.body !== 'object') return json(400, {error: 'that could not be read'});
  const stop = new AbortController(), clock = setTimeout(() => stop.abort(), WAIT);
  request.signal?.addEventListener('abort', () => stop.abort());
  const id = randomUUID(); let sent = '';
  try {
    if(d.yes !== undefined){
      const t = await tries(request);
      if(t.tooMany) return json(429, {error: 'Too many tries. Wait 15 minutes.'});
      if(!isPassword(d.password)) return json(403, {error: 'That password is not right.', password: true});
      await t.right();
    }
    const o = JSON.stringify({id, at: Date.now() / 1000, area: d.area, what: d.what, body: d.body, yes: typeof d.yes === 'string' ? d.yes : ''});
    const order = JSON.stringify({o, sig: signOrder(o)});
    const line = await subscribe(stop.signal, replyTo(id));
    const go = async () => { sent = order; await redis(['RPUSH', ORDERS, order], ['EXPIRE', ORDERS, 60], ['PUBLISH', ORDERS, '1']); };
    for await (const m of messages(line, go)){
      const r = JSON.parse(m); sent = '';
      return json(Number.isInteger(r.code) && r.code >= 200 && r.code < 600 ? r.code : 502, r.data);
    }
  } catch(e){ if(!stop.signal.aborted) return json(502, {error: 'The store did not answer. Try again.'}); }
  finally { clearTimeout(clock); stop.abort(); if(sent) await redis(['LREM', ORDERS, 1, sent]).catch(() => {}); }      // never carried out later
  return json(504, {error: 'Your Mac did not answer. Is it on and awake?'});
}
