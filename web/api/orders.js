// For the Mac only. ?peek: does somebody have the page open? Otherwise an open line that brings every order at once.
import {isMac, json, messages, notReady, ORDERS, redis, subscribe, WATCH} from '../lib.js';

const LIFE = 285_000;

export async function GET(request){
  const closed = notReady(); if(closed) return closed;
  if(!isMac(request)) return json(401, {error: 'not allowed'});
  if(new URL(request.url, 'http://x').searchParams.has('peek')){
    try { return json(200, {watched: !!(await redis(['GET', WATCH]))[0]}); } catch(e){ return json(502, {error: 'the store did not answer'}); }
  }
  const stop = new AbortController(), enc = new TextEncoder(); let timers = [];
  request.signal?.addEventListener('abort', () => stop.abort());
  return new Response(new ReadableStream({
    async start(out){
      const send = t => { try { out.enqueue(enc.encode(t)); } catch(e){ stop.abort(); } };
      const take = async () => { for(const o of (await redis(['LPOP', ORDERS, 20]))[0] || []) send(`data: ${o}\n\n`); };
      timers = [setTimeout(() => stop.abort(), LIFE), setInterval(() => send(': ping\n\n'), 15_000)];
      try { send(': here\n\n'); for await (const _ of messages(await subscribe(stop.signal, ORDERS), take)) await take(); } catch(e){ /* the Mac opens a new line */ }
      timers.forEach(clearTimeout); try { out.close(); } catch(e){}
    },
    cancel(){ timers.forEach(clearTimeout); stop.abort(); },
  }), {headers: {'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store, no-transform'}});
}
