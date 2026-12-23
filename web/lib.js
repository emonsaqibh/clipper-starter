// Shared by the functions in api/: the store (Upstash Redis over HTTPS), the password and the sign-in cookie. No packages.
import {createHash, createHmac, timingSafeEqual} from 'node:crypto';

export const PARTS = ['snapshot', 'events', 'runs', 'usage', 'studio', 'analytics', 'videos', 'chat', 'threads'];
export const CHANNEL = 'clipper:live', META = 'clipper:meta', WATCH = 'clipper:watch', ORDERS = 'clipper:orders';
export const replyTo = id => 'clipper:reply:' + id;
export const part = name => 'clipper:part:' + name;
const DAYS = 30, COOKIE = '__Host-clipper';

const env = () => ({url: process.env.KV_REST_API_URL, token: process.env.KV_REST_API_TOKEN,
  password: process.env.LIVE_PASSWORD, push: process.env.LIVE_PUSH_TOKEN});

export const json = (code, data, headers = {}) => new Response(JSON.stringify(data),
  {status: code, headers: {'Content-Type': 'application/json', 'Cache-Control': 'no-store', ...headers}});

// Nothing is answered until every setting is there, so a half-finished setup is closed, not open.
export function notReady(){
  const e = env();
  return e.url && e.token && e.password && e.push ? null : json(503, {error: 'The live site is not set up yet.'});
}

const digest = s => createHash('sha256').update(String(s)).digest();
export const same = (a, b) => timingSafeEqual(digest(a), digest(b));

// ---- the store
export async function redis(...commands){
  const {url, token} = env();
  const r = await fetch(url + '/pipeline', {method: 'POST', headers: {Authorization: 'Bearer ' + token}, body: JSON.stringify(commands)});
  if(!r.ok) throw new Error('store ' + r.status);
  return (await r.json()).map(x => { if(x.error) throw new Error(x.error); return x.result; });
}
export function subscribe(signal, channel = CHANNEL){
  const {url, token} = env();
  return fetch(`${url}/subscribe/${channel}`, {headers: {Authorization: 'Bearer ' + token, Accept: 'text/event-stream'}, signal});
}

// the messages of an open subscription; `ready` is called once the store listens
export async function* messages(line, ready = () => {}){
  if(!line.ok) throw new Error('store ' + line.status);
  let rest = ''; const text = new TextDecoder();
  for await (const chunk of line.body){
    rest += text.decode(chunk, {stream: true});
    const lines = rest.split('\n'); rest = lines.pop();
    for(const l of lines){
      if(/^data: ?subscribe,/.test(l)) await ready();
      const m = l.match(/^data: ?message,[^,]+,(.*)$/); if(m) yield m[1];
    }
  }
}

// ---- wrong passwords: ten from one address, then 15 minutes of waiting
export async function tries(request){
  const who = 'clipper:tries:' + (request.headers.get('x-real-ip') || 'unknown');
  const [n] = await redis(['INCR', who], ['EXPIRE', who, 900, 'NX']);
  return {tooMany: n > 10, right: () => redis(['DEL', who]).catch(() => {})};
}

// ---- signing in: the cookie says until when, signed with both secrets, so a new password signs everybody out
const sign = until => createHmac('sha256', env().password + '\n' + env().push).update('clipper|' + until).digest('base64url');
export const signOrder = o => createHmac('sha256', env().push).update(o).digest('hex');
export const isPassword = p => typeof p === 'string' && same(p, env().password);
export const isMac = request => same(request.headers.get('authorization') || '', 'Bearer ' + env().push);
export function cookie(){
  const until = Math.floor(Date.now() / 1000) + DAYS * 86400;
  return `${COOKIE}=${until}.${sign(until)}; Path=/; Max-Age=${DAYS * 86400}; HttpOnly; Secure; SameSite=Strict`;
}
export const noCookie = `${COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict`;
export function signedIn(request){
  const m = (request.headers.get('cookie') || '').match(new RegExp(`(?:^|;\\s*)${COOKIE}=(\\d+)\\.([\\w-]+)`));
  return !!m && +m[1] > Date.now() / 1000 && same(m[2], sign(+m[1]));
}
