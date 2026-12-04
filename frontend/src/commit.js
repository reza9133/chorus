// Client-side mirror of the contract's answer commitment (scripts/chorus_tools.py).
// Everything runs locally: the answer and salt never leave the browser before the reveal.
const COMMITMENT_DOMAIN = 'chorus-answer-v1';
// Python's str.split() whitespace set (the contract collapses whitespace with it).
const PY_WS = /[\t\n\v\f\r\x1c-\x1f \x85\xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+/;
const INVISIBLE = /[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff9-\ufffb]/g;
const CONTROL = /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g;

export const normalizeAnswer = (t) => String(t).replace(/\x00/g, ' ').split(PY_WS).filter(Boolean).join(' ');
export const codepoints = (s) => [...s].length;
export const visible = (s) => s.replace(INVISIBLE, '').replace(CONTROL, ' ').trim().length > 0;
export const SALT_RE = /^[A-Za-z0-9_.~-]{16,64}$/;

export function newSalt() {
  const b = crypto.getRandomValues(new Uint8Array(32));
  let s = ''; for (const x of b) s += String.fromCharCode(x);
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}
const enc = new TextEncoder();
export const questionKey = (asker, id) => `${asker.toLowerCase()}:${id}`;

export async function commitment(asker, questionId, reporter, answer, salt) {
  if (!SALT_RE.test(salt)) throw new Error('Salt must be 16-64 characters from [A-Za-z0-9_.~-].');
  const normalized = normalizeAnswer(answer);
  if (!normalized || codepoints(normalized) > 240 || !visible(normalized)) throw new Error('Answer must be 1-240 visible characters.');
  if (!crypto?.subtle) throw new Error('Secure context required: open the site over HTTPS (or localhost).');
  const fields = [COMMITMENT_DOMAIN, questionKey(asker, questionId), reporter.toLowerCase(), normalized, salt].map((f) => enc.encode(f));
  const total = fields.reduce((n, f) => n + 4 + f.length, 0);
  const buf = new Uint8Array(total); let o = 0;
  for (const f of fields) { new DataView(buf.buffer).setUint32(o, f.length, false); o += 4; buf.set(f, o); o += f.length; }
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', buf));
  return '0x' + [...digest].map((x) => x.toString(16).padStart(2, '0')).join('');
}
