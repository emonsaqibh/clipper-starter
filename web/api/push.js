// The Mac sends what changed: {meta: {at, v: {part: version}}, set: {part: gzip as base64}}. Only the Mac has the key.
// Three commands each time, whatever changed: the free store counts them.
import {CHANNEL, isMac, json, META, notReady, PARTS, part, redis, WATCH} from '../lib.js';

export async function POST(request){
  const closed = notReady(); if(closed) return closed;
  if(!isMac(request)) return json(401, {error: 'not allowed'});
  const d = await request.json().catch(() => null), set = d && d.set || {};
  if(!d || !d.meta || typeof d.meta.at !== 'number' || Object.entries(set).some(([k, z]) => !PARTS.includes(k) || typeof z !== 'string'))
    return json(400, {error: 'that could not be read'});
  const meta = JSON.stringify(d.meta);
  try {
    const out = await redis(['MSET', ...Object.entries(set).flatMap(([k, z]) => [part(k), z]), META, meta],
      ['PUBLISH', CHANNEL, JSON.stringify({meta: d.meta, z: set.snapshot})], ['GET', WATCH]);
    return json(200, {ok: true, watched: !!out.at(-1)});
  } catch(e){ return json(502, {error: 'the store did not answer'}); }
}
