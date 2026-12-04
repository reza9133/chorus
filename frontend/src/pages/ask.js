import { initLayout } from '../layout.js';
import { $, esc, fmtGEN, parseGEN, slug, nowSec, fmtDate, ICON, wei } from '../util.js';
import { LIMITS } from '../config.js';
import { wallet, onWallet } from '../wallet.js';
import { tx, views } from '../contract.js';
import { runTx, toast } from '../ui.js';
import { qHref } from '../qcard.js';

initLayout({ page: 'ask' });
const COMMIT = [['10 minutes', 600], ['30 minutes', 1800], ['1 hour', 3600], ['6 hours', 21600], ['24 hours', 86400], ['3 days', 259200]];
const REVEAL = [['10 minutes', 600], ['30 minutes', 1800], ['1 hour', 3600], ['6 hours', 21600], ['24 hours', 86400], ['3 days', 259200], ['7 days', 604800]];
$('#cwin').innerHTML = COMMIT.map(([l, s], i) => `<option value="${s}" ${i === 2 ? 'selected' : ''}>${l}</option>`).join('');
$('#rwin').innerHTML = REVEAL.map(([l, s], i) => `<option value="${s}" ${i === 2 ? 'selected' : ''}>${l}</option>`).join('');
$('#qid').value = slug();
$('#regen').onclick = () => { $('#qid').value = slug(); plan(); };
const EXAMPLES = ['What is the capital city of Australia?', 'In which year did the Berlin Wall fall?', 'What is the chemical symbol for gold?', 'Which planet in the Solar System has the most moons confirmed so far?'];
let ex = 0; $('#example').onclick = () => { $('#text').value = EXAMPLES[ex++ % EXAMPLES.length]; plan(); };

let credit = null;
async function loadCredit() {
  if (wallet.status !== 'connected') { credit = null; return plan(); }
  try { credit = await views.credit(wallet.account, { fresh: true }); } catch { credit = null; } plan();
}
onWallet(loadCredit); loadCredit();

function read() {
  return { id: $('#qid').value.trim(), text: $('#text').value.replace(/\s+/g, ' ').trim(), reward: parseGEN($('#reward').value), stake: parseGEN($('#stake').value),
    min: Number($('#min').value), max: Number($('#max').value), cwin: Number($('#cwin').value), rwin: Number($('#rwin').value) };
}
function validate(v) {
  const e = [];
  if (!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/.test(v.id)) e.push(['qid', 'Question id: use letters, digits, _ . - (max 64), starting with a letter or digit.']);
  if ([...v.text].length < LIMITS.minQuestion || [...v.text].length > LIMITS.maxQuestion) e.push(['text', `Question must be ${LIMITS.minQuestion}–${LIMITS.maxQuestion} characters.`]);
  if (v.reward === null || v.reward < LIMITS.minRewardWei) e.push(['reward', 'Reward must be at least 0.0001 GEN.']);
  if (v.stake === null || v.stake < LIMITS.minStakeWei) e.push(['stake', 'Stake must be at least 0.0001 GEN.']);
  if (!Number.isInteger(v.min) || !Number.isInteger(v.max) || v.min < 3 || v.min > v.max || v.max > 12) e.push(['min', 'Reporter limits: 3 ≤ minimum ≤ maximum ≤ 12.']);
  return e;
}
function plan() {
  $('#tcount').textContent = `${[...$('#text').value].length} / 400`; $('#tcount').classList.toggle('over', [...$('#text').value].length > 400);
  const v = read(); const t0 = nowSec(); const cb = t0 + v.cwin + 90, rb = cb + v.rwin;
  const need = v.reward !== null && credit !== null ? (v.reward > credit ? v.reward - credit : 0n) : null;
  $('#plan').innerHTML = `<div><dt>Reward escrowed</dt><dd>${v.reward !== null ? fmtGEN(v.reward, 6) : '—'} GEN</dd></div><div><dt>Your credit</dt><dd>${credit === null ? (wallet.status === 'connected' ? '…' : 'Connect wallet') : fmtGEN(credit, 6) + ' GEN'}</dd></div>
    <div><dt>Commit closes</dt><dd>${fmtDate(cb)}</dd></div><div><dt>Reveal closes</dt><dd>${fmtDate(rb)}</dd></div>`;
  $('#credit-note').innerHTML = need && need > 0n
    ? `<div class="alert info">${ICON.info}<div>You need <b>${fmtGEN(need, 6)} GEN</b> more credit. Chorus will first ask your wallet to deposit it, then open the question.</div></div>`
    : credit !== null ? `<div class="alert ok">${ICON.check.replace('<svg', '<svg width="18" height="18"')}<div>Your credit covers the reward.</div></div>` : '';
  const errs = validate(v);
  document.querySelectorAll('.invalid').forEach((x) => x.classList.remove('invalid'));
  errs.forEach(([id]) => $('#' + id)?.classList.add('invalid'));
  return errs;
}
['#text', '#qid', '#reward', '#stake', '#min', '#max', '#cwin', '#rwin'].forEach((s) => $(s).addEventListener('input', plan));
plan();

$('#form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const errs = plan(); $('#errors').innerHTML = errs.length ? `<div class="alert err">${ICON.warn}<div><b>Check the form</b>${errs.map(([, m]) => `<p>${esc(m)}</p>`).join('')}</div></div>` : '';
  if (errs.length) return;
  const v = read(); const btn = $('#submit');
  try {
    btn.classList.add('is-loading');
    // 1) top up credit if needed
    const have = await (async () => { try { return await views.credit(wallet.account, { fresh: true }); } catch { return credit ?? 0n; } })().catch(() => 0n);
    if (wallet.status === 'connected' && v.reward > have) {
      const r = await runTx({ title: 'Deposit credit', intro: `Your ledger credit must cover the reward. Depositing <b>${fmtGEN(v.reward - have, 6)} GEN</b>.`, call: (o) => tx.deposit(v.reward - have, o) });
      if (!r.ok) return;
    }
    // 2) open the question (validators run the suitability gate)
    const commitBy = nowSec() + v.cwin + 90; // 90 s of slack: the gate runs before the windows are checked
    const p = { id: v.id, text: v.text, reward: v.reward, stake: v.stake, min: v.min, max: v.max, commitBy, revealBy: commitBy + v.rwin };
    const r = await runTx({ title: 'Opening your question', intro: 'GenLayer validators now read your question and agree on a suitability verdict.', aiNote: 'Validators run the suitability gate on your question. Only a “clear” verdict (confidence ≥ 70) opens it; otherwise the call reverts and nothing is locked. This can take a minute or two.', call: (o) => tx.open(p, o) });
    if (r.ok) { toast('Question opened.', 'ok'); location.href = qHref(wallet.account, v.id); }
  } catch (e) { if (!/Connect your wallet/.test(e.message)) toast(esc(e.message), 'err'); }
  finally { btn.classList.remove('is-loading'); }
});
