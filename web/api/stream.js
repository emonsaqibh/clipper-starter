// The open line to the page. The store tells this function the moment the Mac sends something, so nothing is polled.
import {json, messages, META, notReady, part, redis, signedIn, subscribe, WATCH} from '../lib.js';

const LIFE = 285_000, WATCH_EVERY = 40_000;      // Vercel ends a function after 300 s; the page opens a new line by itself

export async function GET(request){
  const closed = notReady(); if(closed) return closed;
  if(!signedIn(request)) return json(401, {error: 'Sign in first.'});
  const stop = new AbortController(), enc = new TextEncoder();
  request.signal?.addEventListener('abort', () => stop.abort());
  let timers = [];
  const body = new ReadableStream({
    async start(out){
      const send = text => { try { out.enqueue(enc.encode(text)); } catch(e){ stop.abort(); } };
      const watching = () => redis(['SET', WATCH, '1', 'EX', 60]).catch(() => {});
      timers = [setTimeout(() => stop.abort(), LIFE), setInterval(() => { send(': ping\n\n'); watching(); }, WATCH_EVERY)];
      try {
        send('retry: 400\n\n');
        // listen first, then read, so nothing falls in between
        const [line, [[meta, z]]] = await Promise.all([subscribe(stop.signal), redis(['MGET', META, part('snapshot')]), watching()]);
        if(meta) send(`data: ${JSON.stringify({meta: JSON.parse(meta), z})}\n\n`);
        for await (const m of messages(line)) send(`data: ${m}\n\n`);       // {meta, z} from api/push.js, or {live} from api/say.js
      } catch(e){ /* closed, or the store went away: the page connects again */ }
      timers.forEach(clearTimeout); try { out.close(); } catch(e){}
    },
    cancel(){ timers.forEach(clearTimeout); stop.abort(); },
  });
  return new Response(body, {headers: {'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store, no-transform', 'X-Accel-Buffering': 'no'}});
}
