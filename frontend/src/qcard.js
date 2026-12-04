import { esc, fmtGEN, fmtDuration, nowSec, wei, short } from './util.js';
import { phaseOf } from './contract.js';
import { statusBadge } from './ui.js';

export const qHref = (asker, id) => `question.html?asker=${encodeURIComponent(asker)}&id=${encodeURIComponent(id)}`;

export function qCard(q) {
  const now = nowSec(); const ph = phaseOf(q, now);
  const live = q.status === 'open';
  const when = ph.until ? `<span>${ph.key === 'commit' ? 'Commit closes' : ph.key === 'reveal' ? 'Reveal closes' : 'Adjudication until'} in <b class="countdown" data-until="${ph.until}">${fmtDuration(ph.until - now)}</b></span>` : '';
  return `<a class="card hover q-card reveal" href="${qHref(q.asker, q.question_id)}">
    <div><div class="q-top">${statusBadge(q.status, live)}${live ? `<span class="badge neutral">${esc(ph.label)}</span>` : q.settlement ? `<span class="badge neutral">${esc(q.settlement.replace(/_/g, ' '))}</span>` : ''}</div>
      <h4>${esc(q.text)}</h4>
      <div class="q-meta"><span>Reporters <b>${q.report_count}/${q.max_reporters}</b> · revealed <b>${q.revealed_count}</b></span><span>Stake <b>${fmtGEN(wei(q.stake_wei), 5)} GEN</b></span>${when}<span class="mono">${esc(short(q.asker, 6, 4))} / ${esc(q.question_id)}</span></div>
      ${q.status === 'resolved' && q.ruling ? `<div class="q-ruling"><b>Ruling:</b> ${esc(q.ruling)}</div>` : ''}</div>
    <div class="q-side"><small>Reward</small><div class="reward">${fmtGEN(wei(q.reward_wei), 5)}</div><small>GEN</small></div></a>`;
}
/** Keeps every `.countdown[data-until]` ticking. */
export function tickCountdowns() {
  setInterval(() => document.querySelectorAll('.countdown[data-until]').forEach((el) => { el.textContent = fmtDuration(Number(el.dataset.until) - nowSec()); }), 1000);
}
