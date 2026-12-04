import { $, $$, esc, ICON, spinner, copyText, sleep } from './util.js';
import { wallet, switchNetwork } from './wallet.js';
import { explorerTx } from './config.js';

/* ---------- toasts ---------- */
let toastHost;
export function toast(msg, type = 'info', ms = 5200) {
  toastHost ??= document.body.appendChild(Object.assign(document.createElement('div'), { className: 'toasts', role: 'status' }));
  const el = document.createElement('div'); el.className = `toast ${type}`; el.innerHTML = `<div>${msg}</div>`;
  toastHost.appendChild(el);
  setTimeout(() => { el.style.transition = '.3s'; el.style.opacity = '0'; el.style.transform = 'translateX(30px)'; setTimeout(() => el.remove(), 320); }, ms);
}

/* ---------- modal ---------- */
export function modal(html, { wide = false, dismissible = true, onClose } = {}) {
  const ov = document.createElement('div'); ov.className = 'overlay';
  ov.innerHTML = `<div class="modal ${wide ? 'wide' : ''}" role="dialog" aria-modal="true">${dismissible ? '<button class="modal-x" aria-label="Close">×</button>' : ''}<div class="modal-body">${html}</div></div>`;
  document.body.appendChild(ov); document.body.style.overflow = 'hidden';
  const close = () => { ov.remove(); if (!$('.overlay')) document.body.style.overflow = ''; onClose?.(); };
  if (dismissible) {
    $('.modal-x', ov).onclick = close;
    ov.addEventListener('mousedown', (e) => { if (e.target === ov) close(); });
    const esc_ = (e) => { if (e.key === 'Escape') { close(); document.removeEventListener('keydown', esc_); } };
    document.addEventListener('keydown', esc_);
  }
  return { el: ov, body: $('.modal-body', ov), close };
}

/* ---------- button helpers ---------- */
export async function withLoading(btn, fn) {
  if (!btn) return fn();
  btn.classList.add('is-loading'); btn.disabled = true;
  try { return await fn(); } finally { btn.classList.remove('is-loading'); btn.disabled = false; }
}
export function wireGlobal() {
  document.addEventListener('click', async (e) => {
    const b = e.target.closest('.btn'); if (b && !b.classList.contains('ghost')) {
      const r = b.getBoundingClientRect(); const s = Math.max(r.width, r.height);
      const rp = document.createElement('span'); rp.className = 'ripple';
      Object.assign(rp.style, { width: s + 'px', height: s + 'px', left: e.clientX - r.left - s / 2 + 'px', top: e.clientY - r.top - s / 2 + 'px' });
      b.appendChild(rp); setTimeout(() => rp.remove(), 650);
    }
    const c = e.target.closest('[data-copy]'); if (c) {
      e.preventDefault(); if (await copyText(c.dataset.copy)) { const old = c.innerHTML; c.innerHTML = ICON.check; setTimeout(() => (c.innerHTML = old), 1100); }
    }
  });
  const io = 'IntersectionObserver' in window ? new IntersectionObserver((es) => es.forEach((en) => { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } }), { threshold: 0.12 }) : null;
  const scan = () => $$('.reveal:not(.in)').forEach((el) => (io ? io.observe(el) : el.classList.add('in')));
  scan(); new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
}
export function topbar(on) {
  let t = $('.topbar'); if (!t) t = document.body.appendChild(Object.assign(document.createElement('div'), { className: 'topbar' }));
  if (on) { t.style.opacity = 1; t.style.width = '70%'; } else { t.style.width = '100%'; setTimeout(() => { t.style.opacity = 0; t.style.width = '0'; }, 350); }
}

/* ---------- status badges ---------- */
export const statusBadge = (s, live = false) => `<span class="badge ${esc(s)} ${live ? 'live' : ''}">${esc(s)}</span>`;

/* ---------- wallet gate ---------- */
export async function ensureReady() {
  if (wallet.status !== 'connected') { document.dispatchEvent(new CustomEvent('chorus:connect')); throw new Error('Connect your wallet to continue.'); }
  if (wallet.chainId !== (await import('./config.js')).CHAIN.id) await switchNetwork();
}

/* ---------- transaction runner with animated progress ---------- */
const STEPS = [
  ['fees', 'Preparing transaction', 'Estimating the Consensus v0.6 fees for this call.'],
  ['sign', 'Confirm in your wallet', 'Review the transaction and sign it.'],
  ['consensus', 'Validators reach consensus', 'The leader executes the call and independent validators verify it.'],
  ['done', 'Done', ''],
];
/**
 * runTx({ title, intro, aiNote, call }) -> result of call(opts) or throws.
 * `call` receives { account, provider, onStep } and must return { hash, ok, reason, undetermined }.
 */
export async function runTx({ title, intro = '', aiNote = '', call }) {
  await ensureReady();
  const m = modal(`<h3>${esc(title)}</h3>${intro ? `<p class="muted">${intro}</p>` : ''}
    <div class="tx-hero" id="txhero">${spinner('lg')}</div>
    <ul class="steps">${STEPS.map(([k, t, d]) => `<li data-k="${k}"><span class="dot">${k === 'done' ? '' : ''}</span><div><b>${t}</b><small>${k === 'consensus' && aiNote ? esc(aiNote) : d}</small></div></li>`).join('')}</ul>
    <div class="hash" id="txhash"></div><div id="txout" style="margin-top:16px"></div>`, { dismissible: false });
  const set = (k, state) => { const li = $(`li[data-k="${k}"]`, m.el); if (li) { li.className = state; const d = $('.dot', li); d.innerHTML = state === 'done' ? ICON.check : state === 'fail' ? ICON.x : ''; } };
  const order = STEPS.map((s) => s[0]);
  const onStep = (k, hash) => {
    order.forEach((o, i) => { if (i < order.indexOf(k)) set(o, 'done'); });
    set(k, 'active');
    if (hash) $('#txhash', m.el).innerHTML = `Transaction <a href="${explorerTx(hash)}" target="_blank" rel="noopener">${esc(hash.slice(0, 18))}…${esc(hash.slice(-6))} ${ICON.ext.replace('<svg', '<svg width="12" height="12"')}</a>`;
  };
  onStep('fees');
  try {
    const res = await call({ account: wallet.account, provider: wallet.provider, onStep });
    order.forEach((o) => set(o, res.ok ? 'done' : o === 'consensus' ? 'fail' : 'done'));
    if (res.hash) $('#txhash', m.el).innerHTML = `Transaction <a href="${explorerTx(res.hash)}" target="_blank" rel="noopener">${esc(res.hash.slice(0, 18))}…${esc(res.hash.slice(-6))}</a>`;
    $('#txhero', m.el).innerHTML = `<div class="rings ${res.ok ? '' : 'bad'}"><div class="tick">${res.ok ? ICON.check : ICON.x}</div></div>`;
    $('#txout', m.el).innerHTML = (res.ok ? '' : `<div class="alert ${res.undetermined ? 'warn' : 'err'}">${ICON.warn}<div><b>${res.undetermined ? 'No consensus this time' : 'The contract rejected this call'}</b><p>${esc(res.reason)}</p></div></div>`) + `<div class="btn-row"><button class="btn ${res.ok ? 'primary' : ''}" id="txclose">${res.ok ? 'Continue' : 'Close'}</button></div>`;
    await new Promise((r) => { $('#txclose', m.el).onclick = r; });
    m.close(); return res;
  } catch (e) {
    $('#txhero', m.el).innerHTML = `<div class="rings bad"><div class="tick">${ICON.x}</div></div>`;
    $$('.steps li.active', m.el).forEach((li) => (li.className = 'fail'));
    $('#txout', m.el).innerHTML = `<div class="alert err">${ICON.warn}<div><b>Could not complete</b><p>${esc(e.message || e)}</p></div></div><div class="btn-row"><button class="btn" id="txclose">Close</button></div>`;
    await new Promise((r) => { $('#txclose', m.el).onclick = r; });
    m.close(); throw e;
  }
}
export const sleepUi = sleep;
