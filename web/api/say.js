// What the Mac says in between: its answer to an order ({reply: {id, code, data}}) or a chat answer being written ({live: {id, turn}}).
import {CHANNEL, isMac, json, notReady, redis, replyTo} from '../lib.js';

export async function POST(request){
  const closed = notReady(); if(closed) return closed;
  if(!isMac(request)) return json(401, {error: 'not allowed'});
  const d = await request.json().catch(() => null) || {};
  const to = d.reply && /^[0-9a-f-]{36}$/.test(d.reply.id) ? [replyTo(d.reply.id), d.reply] : d.live && typeof d.live.id === 'string' ? [CHANNEL, {live: d.live}] : null;
  if(!to) return json(400, {error: 'that could not be read'});
  try { await redis(['PUBLISH', to[0], JSON.stringify(to[1])]); return json(200, {ok: true}); } catch(e){ return json(502, {error: 'the store did not answer'}); }
}
