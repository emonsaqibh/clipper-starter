// POST {password} signs in, DELETE signs out.
import {cookie, isPassword, json, noCookie, notReady, tries} from '../lib.js';

export async function POST(request){
  const closed = notReady(); if(closed) return closed;
  if((request.headers.get('content-type') || '').split(';')[0] !== 'application/json') return json(400, {error: 'That could not be read.'});
  let t; try { t = await tries(request); } catch(e){ return json(503, {error: 'The live site cannot be reached now. Try again soon.'}); }
  if(t.tooMany) return json(429, {error: 'Too many tries. Wait 15 minutes.'});
  const {password} = await request.json().catch(() => ({})) || {};
  if(!isPassword(password)) return json(401, {error: 'That password is not right.'});
  await t.right();
  return json(200, {ok: true}, {'Set-Cookie': cookie()});
}
export const DELETE = () => json(200, {ok: true}, {'Set-Cookie': noCookie});
