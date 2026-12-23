// One part of what the Mac sent, still zipped: the page unzips it.
import {json, notReady, PARTS, part, redis, signedIn} from '../lib.js';

export async function GET(request){
  const closed = notReady(); if(closed) return closed;
  if(!signedIn(request)) return json(401, {error: 'Sign in first.'});
  const name = new URL(request.url, 'http://x').searchParams.get('name');
  if(!PARTS.includes(name)) return json(404, {error: 'No such part.'});
  try {
    const [z] = await redis(['GET', part(name)]);
    return z ? json(200, {z}) : json(404, {error: 'The Mac has not sent this yet.'});
  } catch(e){ return json(502, {error: 'The store did not answer.'}); }
}
